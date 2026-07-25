"""
Quotations endpoints.
"""
from datetime import date
from decimal import Decimal

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity
from marshmallow import ValidationError
from sqlalchemy import or_

from app.extensions import db
from app.models import Quotation, Lead, Employee, Activity
from app.schemas.quotation_schema import (
    QuotationSchema, QuotationCreateSchema, QuotationUpdateSchema,
)
from app.utils.decorators import require_permission
from app.utils.responses import success_response, error_response
from app.utils.id_generators import generate_quotation_id


quotations_bp = Blueprint('quotations', __name__)


# ── Helpers ──────────────────────────────────────────
def _get_current_employee():
    emp_id = get_jwt_identity()
    return Employee.query.get(emp_id) if emp_id else None


def _log_activity(entity_type, entity_id, action, description, icon=None,
                  meta=None, actor_id=None):
    try:
        act = Activity(
            entity_type=entity_type, entity_id=entity_id,
            action=action, icon=icon,
            description=description, meta=meta,
            actor_id=actor_id,
        )
        db.session.add(act)
    except Exception:
        pass


def _dump(q):
    data = QuotationSchema().dump(q)
    # Compute totals
    base = Decimal(str(q.amount or 0))
    gst_pct = Decimal(str(q.gst_percent or 0))
    gst_amt = (base * gst_pct / Decimal(100)).quantize(Decimal('0.01'))
    total = (base + gst_amt).quantize(Decimal('0.01'))
    data['gst_amount'] = str(gst_amt)
    data['total_amount'] = str(total)
    return data


# ══════════════════════════════════════════════════════
# GET /api/quotations
# ══════════════════════════════════════════════════════
@quotations_bp.route('', methods=['GET'])
@require_permission('quotations')
def list_quotations():
    emp = _get_current_employee()
    q = Quotation.query

    # Scope: employees only see their own leads' quotations
    if emp and emp.role and emp.role.access_level == 'employee':
        q = (q.outerjoin(Lead, Quotation.lead_id == Lead.id)
              .filter(or_(Lead.assigned_to_id == emp.id,
                          Quotation.created_by_id == emp.id)))

    # Filters
    status = request.args.get('status')
    if status:
        q = q.filter(Quotation.status == status)

    search = (request.args.get('search') or '').strip()
    if search:
        like = f'%{search}%'
        q = q.filter(or_(
            Quotation.company.ilike(like),
            Quotation.quote_id.ilike(like),
            Quotation.service.ilike(like),
        ))

    d_from = request.args.get('date_from')
    d_to = request.args.get('date_to')
    if d_from:
        q = q.filter(Quotation.issue_date >= d_from)
    if d_to:
        q = q.filter(Quotation.issue_date <= d_to)

    q = q.order_by(Quotation.issue_date.desc(), Quotation.id.desc())
    rows = q.all()
    return success_response(data=[_dump(r) for r in rows])


# ══════════════════════════════════════════════════════
# GET /api/quotations/stats
# ══════════════════════════════════════════════════════
@quotations_bp.route('/stats', methods=['GET'])
@require_permission('quotations')
def quotation_stats():
    emp = _get_current_employee()
    q = Quotation.query
    if emp and emp.role and emp.role.access_level == 'employee':
        q = (q.outerjoin(Lead, Quotation.lead_id == Lead.id)
              .filter(or_(Lead.assigned_to_id == emp.id,
                          Quotation.created_by_id == emp.id)))
    total = q.count()
    by_status = {}
    for s in ['Sent', 'Negotiating', 'Accepted', 'Rejected']:
        by_status[s.lower()] = q.filter(Quotation.status == s).count()
    return success_response(data={
        'total': total,
        **by_status,
    })


# ══════════════════════════════════════════════════════
# GET /api/quotations/next-id
# ══════════════════════════════════════════════════════
@quotations_bp.route('/next-id', methods=['GET'])
@require_permission('quotations')
def next_quote_id():
    return success_response(data={'quote_id': generate_quotation_id()})


# ══════════════════════════════════════════════════════
# GET /api/quotations/lead/<lead_id>
# ══════════════════════════════════════════════════════
@quotations_bp.route('/lead/<int:lead_id>', methods=['GET'])
@require_permission('quotations')
def list_for_lead(lead_id):
    rows = (Quotation.query
            .filter(Quotation.lead_id == lead_id)
            .order_by(Quotation.issue_date.desc(), Quotation.id.desc())
            .all())
    return success_response(data=[_dump(r) for r in rows])


# ══════════════════════════════════════════════════════
# GET /api/quotations/<id>
# ══════════════════════════════════════════════════════
@quotations_bp.route('/<int:qid>', methods=['GET'])
@require_permission('quotations')
def get_quotation(qid):
    q = Quotation.query.get(qid)
    if not q:
        return error_response('Quotation not found', 404)
    return success_response(data=_dump(q))


# ══════════════════════════════════════════════════════
# POST /api/quotations
# ══════════════════════════════════════════════════════
@quotations_bp.route('', methods=['POST'])
@require_permission('quotations')
def create_quotation():
    try:
        data = QuotationCreateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    # Generate or validate quote_id
    quote_id = data.get('quote_id')
    if quote_id:
        if Quotation.query.filter_by(quote_id=quote_id).first():
            return error_response(f'Quotation ID "{quote_id}" already exists', 409)
    else:
        quote_id = generate_quotation_id()

    # lead_id is mandatory — quotation must be linked to an existing lead
    if not data.get('lead_id'):
        return error_response('A lead must be selected to create a quotation.', 400)

    lead_obj = Lead.query.get(data['lead_id'])
    if not lead_obj:
        return error_response('Lead not found', 404)
    # Block action on unassigned leads
    if not lead_obj.assigned_to_id:
        return error_response(
            'This lead is unassigned. Please allocate it to an employee first before creating a quotation.',
            400
        )

    emp = _get_current_employee()
    q = Quotation(
        quote_id=quote_id,
        lead_id=data.get('lead_id'),
        company=data['company'],
        contact=data.get('contact') or '',
        phone=data.get('phone') or '',
        email=data.get('email') or '',
        service=data['service'],
        amount=data['amount'],
        gst_percent=data.get('gst_percent', 18),
        status=data.get('status', 'Sent'),
        issue_date=data.get('issue_date') or date.today(),
        valid_until=data.get('valid_until'),
        notes=data.get('notes') or '',
        created_by_id=emp.id if emp else None,
    )
    db.session.add(q)
    db.session.flush()

    if lead_obj:
        _log_activity(
            entity_type='lead', entity_id=lead_obj.id,
            action='quotation_created', icon='📄',
            description=f'Quotation {quote_id} created — ₹{q.amount}',
            meta={'quote_id': quote_id, 'quotation_db_id': q.id},
            actor_id=emp.id if emp else None,
        )
    db.session.commit()
    return success_response(data=_dump(q), message='Quotation created',
                            status_code=201)


# ══════════════════════════════════════════════════════
# PUT /api/quotations/<id>
# ══════════════════════════════════════════════════════
@quotations_bp.route('/<int:qid>', methods=['PUT'])
@require_permission('quotations')
def update_quotation(qid):
    q = Quotation.query.get(qid)
    if not q:
        return error_response('Quotation not found', 404)

    try:
        data = QuotationUpdateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    # Quote_id uniqueness
    new_quote_id = data.get('quote_id')
    if new_quote_id and new_quote_id != q.quote_id:
        exists = Quotation.query.filter(
            Quotation.quote_id == new_quote_id,
            Quotation.id != qid
        ).first()
        if exists:
            return error_response(f'Quotation ID "{new_quote_id}" already exists', 409)

    old_status = q.status
    for f in ('quote_id', 'company', 'contact', 'phone', 'email', 'service',
              'amount', 'gst_percent', 'status', 'issue_date', 'valid_until', 'notes'):
        if f in data:
            setattr(q, f, data[f])

    emp = _get_current_employee()
    if q.lead_id and data.get('status') and data['status'] != old_status:
        _log_activity(
            entity_type='lead', entity_id=q.lead_id,
            action='quotation_status_changed', icon='📄',
            description=f'Quotation {q.quote_id} status: {old_status} → {q.status}',
            meta={'quote_id': q.quote_id},
            actor_id=emp.id if emp else None,
        )
    db.session.commit()
    return success_response(data=_dump(q), message='Quotation updated')


# ══════════════════════════════════════════════════════
# DELETE /api/quotations/<id>
# ══════════════════════════════════════════════════════
@quotations_bp.route('/<int:qid>', methods=['DELETE'])
@require_permission('quotations')
def delete_quotation(qid):
    q = Quotation.query.get(qid)
    if not q:
        return error_response('Quotation not found', 404)

    emp = _get_current_employee()
    is_admin = emp and emp.role and emp.role.access_level == 'full'
    if not is_admin and q.lead_id:
        lead = Lead.query.get(q.lead_id)
        if lead and lead.assigned_to_id != (emp.id if emp else None):
            return error_response('Access denied', 403)

    if q.lead_id:
        _log_activity(
            entity_type='lead', entity_id=q.lead_id,
            action='quotation_deleted', icon='🗑',
            description=f'Quotation {q.quote_id} deleted',
            actor_id=emp.id if emp else None,
        )
    db.session.delete(q)
    db.session.commit()
    return success_response(message='Quotation deleted')
