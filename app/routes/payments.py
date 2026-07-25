"""
Payments + Receipts endpoints.
"""
from datetime import date, datetime

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity
from marshmallow import ValidationError

from app.extensions import db
from app.models import Payment, FinalInvoice, Employee
from app.schemas.invoice_schema import PaymentSchema, PaymentCreateSchema
from app.utils.decorators import require_permission
from app.utils.responses import success_response, error_response
from app.utils.id_generators import generate_receipt_no


payments_bp = Blueprint('payments', __name__)


def _get_current_employee():
    emp_id = get_jwt_identity()
    return Employee.query.get(emp_id) if emp_id else None


# ══════════════════════════════════════════════════════
# GET /api/payments
# ══════════════════════════════════════════════════════
@payments_bp.route('', methods=['GET'])
@require_permission('invoices')
def list_payments():
    q = Payment.query
    inv_id = request.args.get('invoice_id')
    if inv_id:
        try:
            q = q.filter(Payment.invoice_id == int(inv_id))
        except ValueError:
            pass
    mode = request.args.get('mode')
    if mode:
        q = q.filter(Payment.mode == mode)
    d_from = request.args.get('date_from')
    d_to = request.args.get('date_to')
    if d_from: q = q.filter(Payment.payment_date >= d_from)
    if d_to:   q = q.filter(Payment.payment_date <= d_to)
    q = q.order_by(Payment.payment_date.desc(), Payment.id.desc())
    return success_response(data=PaymentSchema(many=True).dump(q.all()))


# ══════════════════════════════════════════════════════
# POST /api/payments
# ══════════════════════════════════════════════════════
@payments_bp.route('', methods=['POST'])
@require_permission('invoices')
def create_payment():
    try:
        data = PaymentCreateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    inv = FinalInvoice.query.get(data['invoice_id'])
    if not inv:
        return error_response('Invoice not found', 404)

    receipt_no = data.get('receipt_no')
    if receipt_no:
        if Payment.query.filter_by(receipt_no=receipt_no).first():
            return error_response(f'Receipt number "{receipt_no}" already exists', 409)
    else:
        receipt_no = generate_receipt_no(inv.invoice_number)

    emp = _get_current_employee()
    pay = Payment(
        receipt_no=receipt_no,
        invoice_id=inv.id,
        payment_date=data.get('payment_date') or date.today(),
        payment_time=data.get('payment_time') or datetime.utcnow().time().replace(microsecond=0),
        amount=data['amount'],
        mode=data['mode'],
        utr=data.get('utr') or None,
        upi_id=data.get('upi_id') or None,
        cheque_no=data.get('cheque_no') or None,
        bank_name=data.get('bank_name') or None,
        card_last4=data.get('card_last4') or None,
        notes=data.get('notes') or '',
        created_by_id=emp.id if emp else None,
    )
    db.session.add(pay)
    db.session.flush()  # get pay.id

    # ── Auto-mark lead as Won when any payment is recorded ────
    try:
        from app.models import Lead
        lead = None
        pi = inv.proforma
        if pi:
            # Try quotation → lead
            if pi.quotation and pi.quotation.lead_id:
                lead = Lead.query.get(pi.quotation.lead_id)
            # Try direct lead_id on quotation
            elif pi.lead_id:
                lead = Lead.query.get(pi.lead_id)
        if lead and lead.status != 'Won':
            lead.status = 'Won'
    except Exception:
        pass

    db.session.commit()
    return success_response(data=PaymentSchema().dump(pay),
                            message='Payment recorded',
                            status_code=201)


@payments_bp.route('/<int:pid>', methods=['GET'])
@require_permission('invoices')
def get_payment(pid):
    p = Payment.query.get(pid)
    if not p:
        return error_response('Payment not found', 404)
    return success_response(data=PaymentSchema().dump(p))


@payments_bp.route('/<int:pid>', methods=['DELETE'])
@require_permission('invoices')
def delete_payment(pid):
    p = Payment.query.get(pid)
    if not p:
        return error_response('Payment not found', 404)
    db.session.delete(p)
    db.session.commit()
    return success_response(message='Payment deleted')
