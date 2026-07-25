"""
Follow-ups endpoints.
 
Frontend pages: followup.html (My Follow-ups), lead-detail.html (per-lead timeline),
                lead-list.html (Add Follow-up modal).
 
Endpoints:
  GET    /api/followups                 → list (tab filters + search + date range)
  POST   /api/followups                 → add follow-up (and bump lead followup count)
  GET    /api/followups/<id>            → single follow-up
  PUT    /api/followups/<id>            → update follow-up
  DELETE /api/followups/<id>            → delete follow-up
  GET    /api/followups/lead/<lead_id>  → all follow-ups for one lead (detail timeline)
  GET    /api/followups/stats           → { total, today, tomorrow, overdue, upcoming }
"""
from datetime import date, datetime, timedelta
 
from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity
from marshmallow import ValidationError
from sqlalchemy import or_, func
 
from app.extensions import db
from app.models import Followup, Lead, Employee, Tag, Activity
from app.schemas.followup_schema import (
    FollowupSchema,
    FollowupCreateSchema,
    FollowupUpdateSchema,
)
from app.utils.decorators import require_permission, admin_required
from app.utils.responses import success_response, error_response
from app.utils.team_scope import apply_followup_scope, get_visible_employee_ids
 
 
followups_bp = Blueprint('followups', __name__)
 
 
# ══════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════
def _get_current_employee():
    emp_id = get_jwt_identity()
    return Employee.query.get(emp_id) if emp_id else None
 
 
def _log_activity(entity_type, entity_id, action, description, icon=None,
                  meta=None, actor_id=None):
    try:
        act = Activity(
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            icon=icon,
            description=description,
            meta=meta,
            actor_id=actor_id,
        )
        db.session.add(act)
    except Exception:
        pass
 
 
def _resolve_tags(tag_ids=None, tag_labels=None):
    """Return list of Tag rows from IDs OR names/labels."""
    tags = []
    seen_ids = set()
    if tag_ids:
        for t in Tag.query.filter(Tag.id.in_(tag_ids)).all():
            if t.id not in seen_ids:
                tags.append(t); seen_ids.add(t.id)
    if tag_labels:
        # Try matching by full label (with emoji prefix) or plain name
        for label in tag_labels:
            label = (label or '').strip()
            if not label:
                continue
            # Strip emoji prefix if "🔥 Name"
            plain = label
            if ' ' in label:
                parts = label.split(' ', 1)
                if parts[0] and not parts[0][0].isalnum():
                    plain = parts[1]
            row = (Tag.query
                   .filter(or_(Tag.name == label, Tag.name == plain))
                   .first())
            if row and row.id not in seen_ids:
                tags.append(row); seen_ids.add(row.id)
    return tags
 
 
def _compute_followup_num(fu):
    """Sequential number of this followup within its lead (oldest = 1)."""
    try:
        count = (Followup.query
                 .filter(Followup.lead_id == fu.lead_id,
                         Followup.created_at < fu.created_at)
                 .count())
        return count + 1
    except Exception:
        return 1
 
 
def _dump_followup(fu, include_num=True):
    """Serialize followup with is_overdue + num populated."""
    data = FollowupSchema().dump(fu)
    # is_overdue = next_date is in the past and no newer follow-up exists after
    today = date.today()
    is_overdue = False
    if fu.next_date and fu.next_date < today:
        # overdue if no follow-up recorded on/after this next_date
        newer = (Followup.query
                 .filter(Followup.lead_id == fu.lead_id,
                         Followup.date >= fu.next_date,
                         Followup.id != fu.id)
                 .first())
        is_overdue = newer is None
    data['is_overdue'] = is_overdue
    if include_num:
        data['num'] = _compute_followup_num(fu)
    return data
 
 
# ══════════════════════════════════════════════════════════════
# GET /api/followups
# ══════════════════════════════════════════════════════════════
@followups_bp.route('', methods=['GET'])
@require_permission('followups')
def list_followups():
    emp = _get_current_employee()
    q = Followup.query.join(Lead, Followup.lead_id == Lead.id)
 
    # Scope: employees only see their own leads' follow-ups
    q = apply_followup_scope(q, emp)
 
    # Tab filter: today | tomorrow | overdue | upcoming | all
    tab = (request.args.get('tab') or '').lower()
 
    # Use client's local "today" if provided (to handle server UTC vs client IST
    # timezone mismatch). Falls back to server date if missing/invalid.
    client_today_str = request.args.get('client_today')
    try:
        today = date.fromisoformat(client_today_str) if client_today_str else date.today()
    except (ValueError, TypeError):
        today = date.today()
    tomorrow = today + timedelta(days=1)
 
    if tab == 'today':
        q = q.filter(Followup.next_date == today)
    elif tab == 'tomorrow':
        q = q.filter(Followup.next_date == tomorrow)
    elif tab == 'overdue':
        q = q.filter(Followup.next_date < today)
    elif tab == 'upcoming':
        q = q.filter(Followup.next_date >= today)
    # else 'all' / empty: no tab filter
 
    # Assigned-to filter (employee id)
    assigned = request.args.get('assigned_to')
    if assigned:
        try:
            q = q.filter(Lead.assigned_to_id == int(assigned))
        except ValueError:
            pass
 
    # Search (company/contact/phone of the lead)
    search = (request.args.get('search') or '').strip()
    if search:
        like = f'%{search}%'
        q = q.filter(or_(
            Lead.company.ilike(like),
            Lead.contact.ilike(like),
            Lead.phone.ilike(like),
        ))
 
    # Date range on next_date
    d_from = request.args.get('date_from')
    d_to = request.args.get('date_to')
    if d_from:
        q = q.filter(Followup.next_date >= d_from)
    if d_to:
        q = q.filter(Followup.next_date <= d_to)
 
    # MySQL does not support "NULLS LAST" — use (col IS NULL) trick which works
    # on MySQL, SQLite and PostgreSQL. NULL next_date rows go to the bottom.
    q = q.order_by((Followup.next_date.is_(None)).asc(),
                   Followup.next_date.asc(),
                   Followup.date.desc(),
                   Followup.id.desc())
    rows = q.all()
    return success_response(data=[_dump_followup(f, include_num=False) for f in rows])
 
 
# ══════════════════════════════════════════════════════════════
# GET /api/followups/stats
# ══════════════════════════════════════════════════════════════
@followups_bp.route('/stats', methods=['GET'])
@require_permission('followups')
def followup_stats():
    emp = _get_current_employee()
    q = Followup.query.join(Lead, Followup.lead_id == Lead.id)
    q = apply_followup_scope(q, emp)
 
    # Use client's local date if provided (timezone safety)
    client_today_str = request.args.get('client_today')
    try:
        today = date.fromisoformat(client_today_str) if client_today_str else date.today()
    except (ValueError, TypeError):
        today = date.today()
    tomorrow = today + timedelta(days=1)
 
    total = q.count()
    today_count = q.filter(Followup.next_date == today).count()
    tomorrow_count = q.filter(Followup.next_date == tomorrow).count()
    overdue_count = q.filter(Followup.next_date < today).count()
 
    return success_response(data={
        'total': total,
        'today': today_count,
        'tomorrow': tomorrow_count,
        'overdue': overdue_count,
        'upcoming': today_count + tomorrow_count,
    })
 
 
# ══════════════════════════════════════════════════════════════
# GET /api/followups/lead/<lead_id>
# ══════════════════════════════════════════════════════════════
@followups_bp.route('/lead/<int:lead_id>', methods=['GET'])
@require_permission('followups')
def list_for_lead(lead_id):
    lead = Lead.query.get(lead_id)
    if not lead:
        return error_response('Lead not found', 404)
    # Scope: employees only see their own lead
    emp = _get_current_employee()
    # Employee can only create followup on own lead; manager can for team; admin for all
    scope_ids = get_visible_employee_ids(emp)[1]
    access = emp.role.access_level if (emp and emp.role) else 'employee'
    if (emp and access == 'employee' and lead.assigned_to_id != emp.id):
        return error_response('You do not have access to this lead.', 403)
 
    rows = (Followup.query
            .filter(Followup.lead_id == lead_id)
            .order_by(Followup.date.desc(), Followup.id.desc())
            .all())
    # Pre-compute num once based on ascending order
    asc_rows = sorted(rows, key=lambda r: (r.created_at or datetime.min, r.id))
    num_map = {r.id: i + 1 for i, r in enumerate(asc_rows)}
    result = []
    for r in rows:
        d = _dump_followup(r, include_num=False)
        d['num'] = num_map.get(r.id, 1)
        result.append(d)
    return success_response(data=result)
 
 
# ══════════════════════════════════════════════════════════════
# POST /api/followups
# ══════════════════════════════════════════════════════════════
@followups_bp.route('', methods=['POST'])
@require_permission('followups')
def create_followup():
    try:
        data = FollowupCreateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)
 
    lead = Lead.query.get(data['lead_id'])
    if not lead:
        return error_response('Lead not found', 404)
 
    emp = _get_current_employee()
 
    # Block any action on unassigned leads — allocate first
    if not lead.assigned_to_id:
        return error_response(
            'This lead is unassigned. Please allocate it to an employee first before adding a follow-up.',
            400
        )
 
    # Scope: employees can only add follow-ups to their own leads
    _access2 = emp.role.access_level if (emp and emp.role) else 'employee'
    _sids2 = get_visible_employee_ids(emp)[1]
    if (emp and _access2 == 'employee'
            and lead.assigned_to_id != emp.id
            and lead.sub_allocated_to_id != emp.id):
        return error_response('You do not have access to this lead.', 403)
 
    fu = Followup(
        lead_id=lead.id,
        date=data.get('date') or date.today(),
        time=data.get('time'),
        status=data['status'],
        notes=data['notes'],
        next_date=data.get('next_date'),
        next_time=data.get('next_time'),
        created_by_id=emp.id if emp else None,
    )
 
    # Tags
    tags = _resolve_tags(data.get('tag_ids'), data.get('tag_labels'))
    if tags:
        fu.tags = tags
 
    db.session.add(fu)
    db.session.flush()
 
    # Activity log on the lead
    _log_activity(
        entity_type='lead',
        entity_id=lead.id,
        action='followup_added',
        icon='📞',
        description=f'Follow-up added — {data["status"]}',
        meta={
            'followup_id': fu.id,
            'status': data['status'],
            'next_date': str(data.get('next_date')) if data.get('next_date') else None,
        },
        actor_id=emp.id if emp else None,
    )
    db.session.commit()
 
    return success_response(
        data=_dump_followup(fu),
        message='Follow-up added successfully',
        status_code=201,
    )
 
 
# ══════════════════════════════════════════════════════════════
# GET /api/followups/<id>
# ══════════════════════════════════════════════════════════════
@followups_bp.route('/<int:fu_id>', methods=['GET'])
@require_permission('followups')
def get_followup(fu_id):
    fu = Followup.query.get(fu_id)
    if not fu:
        return error_response('Follow-up not found', 404)
    emp = _get_current_employee()
    if (emp and emp.role and emp.role.access_level == 'employee'
            and fu.lead.assigned_to_id != emp.id):
        return error_response('Access denied', 403)
    return success_response(data=_dump_followup(fu))
 
 
# ══════════════════════════════════════════════════════════════
# PUT /api/followups/<id>
# ══════════════════════════════════════════════════════════════
@followups_bp.route('/<int:fu_id>', methods=['PUT'])
@require_permission('followups')
def update_followup(fu_id):
    fu = Followup.query.get(fu_id)
    if not fu:
        return error_response('Follow-up not found', 404)
 
    emp = _get_current_employee()
    if (emp and emp.role and emp.role.access_level == 'employee'
            and fu.lead.assigned_to_id != emp.id):
        return error_response('Access denied', 403)
 
    try:
        data = FollowupUpdateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)
 
    tag_ids = data.pop('tag_ids', None)
    tag_labels = data.pop('tag_labels', None)
 
    old_status = fu.status
    old_notes  = fu.notes or ''
 
    for field in ('date', 'time', 'status', 'notes', 'next_date', 'next_time'):
        if field in data:
            setattr(fu, field, data[field])
 
    if tag_ids is not None or tag_labels is not None:
        fu.tags = _resolve_tags(tag_ids, tag_labels)
 
    # Log detailed history entry for every update
    actor_name = emp.name if emp else 'System'
    _log_activity(
        entity_type='lead',
        entity_id=fu.lead_id,
        action='followup_updated',
        icon='📞',
        description=f'Follow-up updated by {actor_name} — Status: {fu.status}',
        meta={
            'followup_id': fu.id,
            'status':      fu.status,
            'notes':       fu.notes,
            'next_date':   str(fu.next_date) if fu.next_date else None,
            'next_time':   str(fu.next_time) if fu.next_time else None,
            'prev_status': old_status,
        },
        actor_id=emp.id if emp else None,
    )
    db.session.commit()
    return success_response(data=_dump_followup(fu), message='Follow-up updated')
 
 
# ══════════════════════════════════════════════════════════════
# DELETE /api/followups/<id>
# ══════════════════════════════════════════════════════════════
@followups_bp.route('/<int:fu_id>', methods=['DELETE'])
@require_permission('followups')
def delete_followup(fu_id):
    fu = Followup.query.get(fu_id)
    if not fu:
        return error_response('Follow-up not found', 404)
 
    emp = _get_current_employee()
    # Employees can only delete their own leads' follow-ups; admins always allowed
    is_admin = emp and emp.role and emp.role.access_level == 'full'
    if (not is_admin and emp and emp.role
            and fu.lead.assigned_to_id != emp.id):
        return error_response('Access denied', 403)
 
    _log_activity(
        entity_type='lead',
        entity_id=fu.lead_id,
        action='followup_deleted',
        icon='🗑',
        description=f'Follow-up deleted — was "{fu.status}"',
        meta={'followup_id': fu.id},
        actor_id=emp.id if emp else None,
    )
    db.session.delete(fu)
    db.session.commit()
    return success_response(message='Follow-up deleted')
 
 
# ══════════════════════════════════════════════════════════════
# GET /api/followups/<id>/history  — update history for one followup
# ══════════════════════════════════════════════════════════════
@followups_bp.route('/<int:fu_id>/history', methods=['GET'])
@require_permission('followups')
def followup_history(fu_id):
    from app.models.system import Activity
    fu = Followup.query.get(fu_id)
    if not fu:
        return error_response('Follow-up not found', 404)
 
    rows = (Activity.query
            .filter(
                Activity.entity_type == 'lead',
                Activity.entity_id   == fu.lead_id,
                Activity.action      == 'followup_updated',
            )
            .order_by(Activity.created_at.desc())
            .limit(50).all())
 
    # Filter in Python for this specific followup_id
    rows = [r for r in rows if (r.meta or {}).get('followup_id') == fu_id]
 
    return success_response(data=[{
        'id':          r.id,
        'status':      (r.meta or {}).get('status', '—'),
        'notes':       (r.meta or {}).get('notes', '—'),
        'next_date':   (r.meta or {}).get('next_date'),
        'actor':       r.actor.name if r.actor else 'System',
        'created_at':  r.created_at.strftime('%d %b %Y, %I:%M %p') if r.created_at else '',
    } for r in rows])
 