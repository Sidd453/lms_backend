"""
Final Tax Invoices endpoints.
Auto-generated from Proforma Invoices.
"""
from datetime import date
from decimal import Decimal

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity
from marshmallow import ValidationError
from sqlalchemy import or_

from app.extensions import db
from app.models import FinalInvoice, ProformaInvoice, Payment, Employee
from app.schemas.invoice_schema import (
    FinalInvoiceSchema, FinalInvoiceCreateSchema, FinalInvoiceUpdateSchema,
)
from app.schemas.proforma_schema import ProformaSchema
from flask_jwt_extended import jwt_required
from app.utils.decorators import require_permission
from app.utils.responses import success_response, error_response
from app.utils.id_generators import generate_invoice_number


final_invoices_bp = Blueprint('final_invoices', __name__)


def _get_current_employee():
    emp_id = get_jwt_identity()
    return Employee.query.get(emp_id) if emp_id else None


def _compute_invoice_amounts(inv):
    """Use proforma's total as invoice total; compute paid & balance."""
    pi = inv.proforma
    # Inline compute proforma total so we don't hit circular imports
    base = Decimal(str(pi.amount or 0))
    disc = Decimal(0)
    if pi.discount_enabled:
        dv = Decimal(str(pi.discount_value or 0))
        disc = (base * dv / Decimal(100)).quantize(Decimal('0.01')) if pi.discount_type == 'percent' else dv.quantize(Decimal('0.01'))
    subtotal = (base - disc).quantize(Decimal('0.01'))
    if subtotal < 0: subtotal = Decimal('0.00')
    cgst = (subtotal * Decimal(str(pi.cgst_percent or 0)) / 100).quantize(Decimal('0.01')) if pi.cgst_enabled else Decimal(0)
    sgst = (subtotal * Decimal(str(pi.sgst_percent or 0)) / 100).quantize(Decimal('0.01')) if pi.sgst_enabled else Decimal(0)
    igst = (subtotal * Decimal(str(pi.igst_percent or 0)) / 100).quantize(Decimal('0.01')) if pi.igst_enabled else Decimal(0)
    total = (subtotal + cgst + sgst + igst).quantize(Decimal('0.01'))

    # Sum payments
    pay_sum = Decimal(0)
    pay_count = 0
    for p in inv.payments.all():
        pay_sum += Decimal(str(p.amount or 0))
        pay_count += 1
    pay_sum = pay_sum.quantize(Decimal('0.01'))
    balance = (total - pay_sum).quantize(Decimal('0.01'))

    if pay_count == 0:
        status = 'Pending'
    elif balance <= Decimal('0.00'):
        status = 'Paid'
    else:
        status = 'Partial'
    return {
        'total_amount': str(total),
        'paid_amount': str(pay_sum),
        'balance': str(balance),
        'payment_status': status,
        'payment_count': pay_count,
    }


def _dump(inv):
    data = FinalInvoiceSchema().dump(inv)
    data.update(_compute_invoice_amounts(inv))
    return data


# ══════════════════════════════════════════════════════
# GET /api/invoices
# ══════════════════════════════════════════════════════
@final_invoices_bp.route('', methods=['GET'])
@jwt_required()
def list_invoices():
    q = FinalInvoice.query.join(ProformaInvoice,
                                 FinalInvoice.proforma_id == ProformaInvoice.id)

    search = (request.args.get('search') or '').strip()
    if search:
        like = f'%{search}%'
        q = q.filter(or_(
            FinalInvoice.invoice_number.ilike(like),
            ProformaInvoice.company.ilike(like),
            ProformaInvoice.pi_number.ilike(like),
        ))

    d_from = request.args.get('date_from')
    d_to = request.args.get('date_to')
    if d_from: q = q.filter(FinalInvoice.issue_date >= d_from)
    if d_to:   q = q.filter(FinalInvoice.issue_date <= d_to)

    q = q.order_by(FinalInvoice.issue_date.desc(), FinalInvoice.id.desc())
    rows = q.all()

    # Optional payment_status filter (post-computation)
    want_status = request.args.get('payment_status')
    if want_status:
        result = []
        for r in rows:
            dump = _dump(r)
            if dump.get('payment_status') == want_status:
                result.append(dump)
        return success_response(data=result)

    return success_response(data=[_dump(r) for r in rows])


@final_invoices_bp.route('/stats', methods=['GET'])
@jwt_required()
def invoice_stats():
    rows = FinalInvoice.query.all()
    total = len(rows)
    received_amt = Decimal(0)
    pending_amt = Decimal(0)
    paid_count = 0
    pending_count = 0
    partial_count = 0
    for r in rows:
        info = _compute_invoice_amounts(r)
        received_amt += Decimal(info['paid_amount'])
        pending_amt += Decimal(info['balance'])
        if info['payment_status'] == 'Paid': paid_count += 1
        elif info['payment_status'] == 'Partial': partial_count += 1
        else: pending_count += 1
    return success_response(data={
        'total': total,
        'paid': paid_count,
        'partial': partial_count,
        'pending': pending_count,
        'received_amount': str(received_amt.quantize(Decimal('0.01'))),
        'pending_amount': str(pending_amt.quantize(Decimal('0.01'))),
    })


@final_invoices_bp.route('/next-id', methods=['GET'])
@jwt_required()
def next_invoice_id():
    return success_response(data={'invoice_number': generate_invoice_number()})


@final_invoices_bp.route('/<int:iid>', methods=['GET'])
@jwt_required()
def get_invoice(iid):
    inv = FinalInvoice.query.get(iid)
    if not inv:
        return error_response('Invoice not found', 404)
    data = _dump(inv)
    # Include full proforma info + payments list
    from app.routes.proforma import _compute_amounts
    pi = inv.proforma
    pi_data = ProformaSchema().dump(pi)
    pi_data.update(_compute_amounts(pi))
    data['proforma_detail'] = pi_data
    from app.schemas.invoice_schema import PaymentSchema
    data['payments'] = PaymentSchema(many=True).dump(inv.payments.all())
    return success_response(data=data)


@final_invoices_bp.route('', methods=['POST'])
@require_permission('invoices')
def create_invoice():
    try:
        data = FinalInvoiceCreateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    pi = ProformaInvoice.query.get(data['proforma_id'])
    if not pi:
        return error_response('Proforma invoice not found', 404)
    if pi.final_invoice:
        return error_response('Final invoice already exists for this proforma', 409)

    inv_num = data.get('invoice_number')
    if inv_num:
        if FinalInvoice.query.filter_by(invoice_number=inv_num).first():
            return error_response(f'Invoice number "{inv_num}" already exists', 409)
    else:
        inv_num = generate_invoice_number()

    inv = FinalInvoice(
        invoice_number=inv_num,
        proforma_id=pi.id,
        issue_date=data.get('issue_date') or date.today(),
    )
    db.session.add(inv)
    db.session.commit()
    return success_response(data=_dump(inv), message='Final invoice created',
                            status_code=201)


@final_invoices_bp.route('/<int:iid>', methods=['PUT'])
@require_permission('invoices')
def update_invoice(iid):
    inv = FinalInvoice.query.get(iid)
    if not inv:
        return error_response('Invoice not found', 404)

    try:
        data = FinalInvoiceUpdateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    new_num = data.get('invoice_number')
    if new_num and new_num != inv.invoice_number:
        if FinalInvoice.query.filter(
            FinalInvoice.invoice_number == new_num,
            FinalInvoice.id != iid).first():
            return error_response(f'Invoice number "{new_num}" already exists', 409)

    for f in ('invoice_number', 'issue_date'):
        if f in data:
            setattr(inv, f, data[f])
    db.session.commit()
    return success_response(data=_dump(inv), message='Invoice updated')


@final_invoices_bp.route('/<int:iid>', methods=['DELETE'])
@require_permission('invoices')
def delete_invoice(iid):
    inv = FinalInvoice.query.get(iid)
    if not inv:
        return error_response('Invoice not found', 404)
    db.session.delete(inv)
    db.session.commit()
    return success_response(message='Invoice deleted')
