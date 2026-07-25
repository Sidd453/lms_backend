"""
Proforma Invoices endpoints.
"""
from datetime import date
from decimal import Decimal

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity
from marshmallow import ValidationError
from sqlalchemy import or_

from app.extensions import db
from app.models import ProformaInvoice, Quotation, Employee
from app.schemas.proforma_schema import (
    ProformaSchema, ProformaCreateSchema, ProformaUpdateSchema,
)
from flask_jwt_extended import jwt_required
from app.utils.decorators import require_permission
from app.utils.responses import success_response, error_response
from app.utils.id_generators import generate_pi_number


proforma_bp = Blueprint('proforma', __name__)


def _get_current_employee():
    emp_id = get_jwt_identity()
    return Employee.query.get(emp_id) if emp_id else None


def _compute_amounts(pi):
    base = Decimal(str(pi.amount or 0))
    # Discount
    disc_amt = Decimal(0)
    if pi.discount_enabled:
        dv = Decimal(str(pi.discount_value or 0))
        if pi.discount_type == 'percent':
            disc_amt = (base * dv / Decimal(100)).quantize(Decimal('0.01'))
        else:
            disc_amt = dv.quantize(Decimal('0.01'))
    subtotal = (base - disc_amt).quantize(Decimal('0.01'))
    if subtotal < 0:
        subtotal = Decimal('0.00')
    # GST
    cgst_amt = Decimal(0)
    sgst_amt = Decimal(0)
    igst_amt = Decimal(0)
    if pi.cgst_enabled:
        cgst_amt = (subtotal * Decimal(str(pi.cgst_percent or 0)) / Decimal(100)).quantize(Decimal('0.01'))
    if pi.sgst_enabled:
        sgst_amt = (subtotal * Decimal(str(pi.sgst_percent or 0)) / Decimal(100)).quantize(Decimal('0.01'))
    if pi.igst_enabled:
        igst_amt = (subtotal * Decimal(str(pi.igst_percent or 0)) / Decimal(100)).quantize(Decimal('0.01'))
    total = (subtotal + cgst_amt + sgst_amt + igst_amt).quantize(Decimal('0.01'))
    return {
        'discount_amount': str(disc_amt),
        'subtotal': str(subtotal),
        'cgst_amount': str(cgst_amt),
        'sgst_amount': str(sgst_amt),
        'igst_amount': str(igst_amt),
        'total_amount': str(total),
    }


def _dump(pi):
    data = ProformaSchema().dump(pi)
    data.update(_compute_amounts(pi))
    data['has_final_invoice'] = pi.final_invoice is not None
    return data


# ══════════════════════════════════════════════════════
# GET /api/proforma
# ══════════════════════════════════════════════════════
@proforma_bp.route('', methods=['GET'])
@jwt_required()
def list_proforma():
    q = ProformaInvoice.query
    status = request.args.get('status')
    if status:
        q = q.filter(ProformaInvoice.status == status)
    search = (request.args.get('search') or '').strip()
    if search:
        like = f'%{search}%'
        q = q.filter(or_(
            ProformaInvoice.company.ilike(like),
            ProformaInvoice.pi_number.ilike(like),
            ProformaInvoice.service.ilike(like),
        ))
    d_from = request.args.get('date_from')
    d_to = request.args.get('date_to')
    if d_from: q = q.filter(ProformaInvoice.issue_date >= d_from)
    if d_to:   q = q.filter(ProformaInvoice.issue_date <= d_to)
    q = q.order_by(ProformaInvoice.issue_date.desc(), ProformaInvoice.id.desc())
    return success_response(data=[_dump(r) for r in q.all()])


@proforma_bp.route('/stats', methods=['GET'])
@jwt_required()
def proforma_stats():
    q = ProformaInvoice.query
    total = q.count()
    awaiting = q.filter(ProformaInvoice.status == 'Awaiting Payment').count()
    partial = q.filter(ProformaInvoice.status == 'Partially Paid').count()
    paid = q.filter(ProformaInvoice.status == 'Paid').count()
    overdue = q.filter(ProformaInvoice.status == 'Overdue').count()
    return success_response(data={
        'total': total, 'awaiting': awaiting, 'partial': partial,
        'paid': paid, 'overdue': overdue,
    })


@proforma_bp.route('/next-id', methods=['GET'])
@jwt_required()
def next_pi_id():
    return success_response(data={'pi_number': generate_pi_number()})


@proforma_bp.route('/<int:pid>', methods=['GET'])
@jwt_required()
def get_proforma(pid):
    pi = ProformaInvoice.query.get(pid)
    if not pi:
        return error_response('Proforma invoice not found', 404)
    return success_response(data=_dump(pi))


@proforma_bp.route('', methods=['POST'])
@require_permission('proforma')
def create_proforma():
    try:
        data = ProformaCreateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    pi_number = data.get('pi_number')
    if pi_number:
        if ProformaInvoice.query.filter_by(pi_number=pi_number).first():
            return error_response(f'PI number "{pi_number}" already exists', 409)
    else:
        pi_number = generate_pi_number()

    if data.get('quotation_id'):
        q_obj = Quotation.query.get(data['quotation_id'])
        if not q_obj:
            return error_response('Quotation not found', 404)
        if q_obj.status != 'Accepted':
            return error_response(
                f'Only Accepted quotations can be converted to Proforma Invoice. '
                f'This quotation status is "{q_obj.status}".',
                400
            )

    emp = _get_current_employee()
    pi = ProformaInvoice(
        pi_number=pi_number,
        quotation_id=data.get('quotation_id'),
        company=data['company'],
        contact=data.get('contact') or '',
        phone=data.get('phone') or '',
        email=data.get('email') or '',
        service=data['service'],
        amount=data['amount'],
        cgst_enabled=data.get('cgst_enabled', False),
        cgst_percent=data.get('cgst_percent', 0),
        sgst_enabled=data.get('sgst_enabled', False),
        sgst_percent=data.get('sgst_percent', 0),
        igst_enabled=data.get('igst_enabled', False),
        igst_percent=data.get('igst_percent', 0),
        discount_enabled=data.get('discount_enabled', False),
        discount_type=data.get('discount_type', 'flat'),
        discount_value=data.get('discount_value', 0),
        issue_date=data.get('issue_date') or date.today(),
        valid_until=data['valid_until'],
        status=data.get('status', 'Awaiting Payment'),
        notes=data.get('notes') or '',
        created_by_id=emp.id if emp else None,
    )
    db.session.add(pi)
    db.session.commit()
    return success_response(data=_dump(pi), message='Proforma invoice created',
                            status_code=201)


@proforma_bp.route('/<int:pid>', methods=['PUT'])
@require_permission('proforma')
def update_proforma(pid):
    pi = ProformaInvoice.query.get(pid)
    if not pi:
        return error_response('Proforma invoice not found', 404)

    try:
        data = ProformaUpdateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    new_pi = data.get('pi_number')
    if new_pi and new_pi != pi.pi_number:
        if ProformaInvoice.query.filter(
            ProformaInvoice.pi_number == new_pi,
            ProformaInvoice.id != pid).first():
            return error_response(f'PI number "{new_pi}" already exists', 409)

    for f in ('pi_number', 'company', 'contact', 'phone', 'email', 'service',
              'amount', 'cgst_enabled', 'cgst_percent', 'sgst_enabled',
              'sgst_percent', 'igst_enabled', 'igst_percent',
              'discount_enabled', 'discount_type', 'discount_value',
              'issue_date', 'valid_until', 'status', 'notes'):
        if f in data:
            setattr(pi, f, data[f])

    db.session.commit()
    return success_response(data=_dump(pi), message='Proforma invoice updated')


@proforma_bp.route('/<int:pid>', methods=['DELETE'])
@require_permission('proforma')
def delete_proforma(pid):
    pi = ProformaInvoice.query.get(pid)
    if not pi:
        return error_response('Proforma invoice not found', 404)
    db.session.delete(pi)
    db.session.commit()
    return success_response(message='Proforma invoice deleted')
