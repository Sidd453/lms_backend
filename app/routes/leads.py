"""
Leads endpoints.

Frontend pages: lead-list.html, lead-add.html, lead-detail.html, lead-edit.html

Endpoints:
  GET    /api/leads                      → list (filters: status, source, assigned_to,
                                              allocated flag, search, date range)
  POST   /api/leads                      → create lead (auto-generates LD-YYYY-NNNN)
  GET    /api/leads/next-id              → preview next auto-generated lead ID
  GET    /api/leads/stats                → { total, allocated, unallocated }
  GET    /api/leads/my-leads             → current user's own leads + upcoming followups
  POST   /api/leads/bulk-allocate        → admin: assign leads to employee/manager
                                           manager: sub-allocate from their pool to team
  POST   /api/leads/bulk-delete          → delete many leads (admin only)
  GET    /api/leads/<id>                 → lead detail (with tags + nested user info)
  PUT    /api/leads/<id>                 → update lead
  DELETE /api/leads/<id>                 → delete lead (admin only)
  GET    /api/leads/<id>/activities      → timeline for the lead

Allocation rules
----------------
  Admin (full):
    - bulk-allocate sets `assigned_to_id`  (permanent admin-level owner)
    - Admin can allocate to themselves → appears in admin's My Leads
    - Admin sees ALL leads and ALL allocations (who admin gave what, and
      which team member the manager further distributed to)

  Manager:
    - bulk-allocate sets `sub_allocated_to_id` only, on leads that are
      already assigned_to the manager (assigned_to_id == manager.id)
    - Manager's own lead count (assigned_to_id == manager.id) NEVER decreases
    - Manager can sub-allocate same lead to a team member; both see it
    - Admin still sees the original assigned_to (manager) AND sub_allocated_to

  Employee:
    - Cannot allocate
    - My Leads = leads where assigned_to_id == me
                 OR sub_allocated_to_id == me
"""
from datetime import datetime, date

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from marshmallow import ValidationError
from sqlalchemy import or_

from app.extensions import db
from app.models import Lead, Employee, Tag, Activity, Followup
from app.schemas.lead_schema import (
    LeadSchema,
    LeadCreateSchema,
    LeadUpdateSchema,
    LeadBulkAllocateSchema,
    LeadBulkDeleteSchema,
    ActivitySchema,
)
from app.utils.decorators import admin_required, require_permission
from app.utils.id_generators import generate_lead_id
from app.utils.responses import success_response, error_response


leads_bp = Blueprint('leads', __name__)


# ══════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════
def _get_current_employee():
    """Return the currently-authenticated Employee (or None)."""
    emp_id = get_jwt_identity()
    if not emp_id:
        return None
    return Employee.query.get(emp_id)


def _log_activity(entity_type, entity_id, action, description, icon=None,
                  meta=None, actor_id=None):
    """Write one timeline/audit row. Never throws — best-effort."""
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


def _dump_lead_with_counts(lead):
    """Serialize a lead including its followup_count."""
    data = LeadSchema().dump(lead)
    try:
        data['followup_count'] = lead.followups.count()
    except Exception:
        data['followup_count'] = 0
    return data


def _next_followup_for_lead(lead_id):
    """
    Return the nearest upcoming followup (next_date >= today) for a lead,
    as a dict with {id, next_date, next_time, status, notes}, or None.
    """
    today = date.today()
    fu = (Followup.query
          .filter(
              Followup.lead_id == lead_id,
              Followup.next_date.isnot(None),
              Followup.next_date >= today,
          )
          .order_by(Followup.next_date.asc(), Followup.next_time.asc())
          .first())
    if not fu:
        return None
    return {
        'id': fu.id,
        'next_date': fu.next_date.isoformat() if fu.next_date else None,
        'next_time': fu.next_time.strftime('%H:%M') if fu.next_time else None,
        'status': fu.status,
        'notes': fu.notes,
    }


# ══════════════════════════════════════════════════════════════
# GET /api/leads  — list with filters
# ══════════════════════════════════════════════════════════════
@leads_bp.route('', methods=['GET'])
@require_permission('all_leads')
def list_leads():
    q = Lead.query

    # ── Role-based scope ───────────────────────────────────
    emp = _get_current_employee()
    from app.utils.team_scope import apply_lead_scope
    q = apply_lead_scope(q, emp)

    # ── Search ─────────────────────────────────────────────
    search = (request.args.get('search') or '').strip()
    if search:
        like = f'%{search}%'
        q = q.filter(or_(
            Lead.company.ilike(like),
            Lead.contact.ilike(like),
            Lead.phone.ilike(like),
            Lead.email.ilike(like),
        ))

    # ── Explicit filters ───────────────────────────────────
    status = request.args.get('status')
    if status:
        q = q.filter(Lead.status == status)

    source = request.args.get('source')
    if source:
        q = q.filter(Lead.source == source)

    assigned_to = request.args.get('assigned_to')
    if assigned_to:
        try:
            q = q.filter(Lead.assigned_to_id == int(assigned_to))
        except ValueError:
            pass

    allocated = (request.args.get('allocated') or '').lower()
    if allocated == 'yes':
        q = q.filter(Lead.assigned_to_id.isnot(None))
    elif allocated == 'no':
        q = q.filter(Lead.assigned_to_id.is_(None))

    # Manager: filter leads not yet sub-allocated to team
    not_sub_alloc = (request.args.get('not_sub_allocated') or '').lower()
    if not_sub_alloc == 'yes':
        q = q.filter(Lead.sub_allocated_to_id.is_(None))

    date_from = request.args.get('date_from')
    date_to = request.args.get('date_to')
    if date_from:
        q = q.filter(Lead.enter_date >= date_from)
    if date_to:
        q = q.filter(Lead.enter_date <= date_to)

    city = (request.args.get('city') or '').strip()
    if city:
        q = q.filter(Lead.city.ilike(f'%{city}%'))

    q = q.order_by(Lead.created_at.desc(), Lead.id.desc())

    # ── Pagination ─────────────────────────────────────────
    try:
        page     = max(1, int(request.args.get('page', 1)))
        per_page = min(10000, max(10, int(request.args.get('per_page', 50))))
    except ValueError:
        page, per_page = 1, 50

    total  = q.count()
    offset = (page - 1) * per_page
    rows   = q.offset(offset).limit(per_page).all()

    return success_response(data=[_dump_lead_with_counts(l) for l in rows], meta={
        'total':    total,
        'page':     page,
        'per_page': per_page,
        'pages':    max(1, -(-total // per_page)),
    })


# ══════════════════════════════════════════════════════════════
# GET /api/leads/my-leads
# ══════════════════════════════════════════════════════════════
@leads_bp.route('/my-leads', methods=['GET'])
@jwt_required()
def my_leads():
    """
    Returns leads that belong to the currently logged-in user, regardless of role.

    A lead belongs to you if:
      - assigned_to_id == your id   (admin allocated directly to you)
      OR
      - sub_allocated_to_id == your id  (your manager distributed it to you)

    Each lead also includes `next_followup` — the nearest scheduled follow-up
    (next_date >= today), so the frontend can show "when to call next".

    Admin can use ?employee_id=<id> to peek at any user's My Leads view.
    """
    current_emp = _get_current_employee()
    if not current_emp:
        return error_response('Employee not found', 404)

    # Admin can optionally view any employee's my-leads
    target_id = current_emp.id
    employee_id_param = request.args.get('employee_id')
    if employee_id_param and current_emp.role and current_emp.role.access_level == 'full':
        try:
            target_id = int(employee_id_param)
        except ValueError:
            pass

    # Manager My Leads = only leads NOT yet sub-allocated to team
    is_manager = (current_emp.role and current_emp.role.access_level == 'manager')
    if is_manager and target_id == current_emp.id:
        q = Lead.query.filter(
            or_(
                Lead.assigned_to_id == target_id,
                Lead.created_by_id == target_id,
            ),
            or_(
                Lead.sub_allocated_to_id.is_(None),
                Lead.created_by_id == target_id,
            ),
        )
    else:
        q = Lead.query.filter(
            or_(
                Lead.assigned_to_id == target_id,
                Lead.sub_allocated_to_id == target_id,
                Lead.created_by_id == target_id,
            )
        )

    # Optional filters
    status = request.args.get('status')
    if status:
        q = q.filter(Lead.status == status)

    search = (request.args.get('search') or '').strip()
    if search:
        like = f'%{search}%'
        q = q.filter(or_(
            Lead.company.ilike(like),
            Lead.contact.ilike(like),
            Lead.phone.ilike(like),
        ))

    # upcoming followup filter: only leads that have a scheduled followup
    only_with_followup = (request.args.get('has_followup') or '').lower() == 'yes'

    q = q.order_by(db.func.isnull(Lead.allocated_at).asc(), Lead.allocated_at.desc(), Lead.created_at.desc())

    # Pagination
    try:
        page     = max(1, int(request.args.get('page', 1)))
        per_page = min(10000, max(10, int(request.args.get('per_page', 50))))
    except ValueError:
        page, per_page = 1, 50

    all_rows = q.all()

    # Attach next_followup to each lead
    result = []
    for lead in all_rows:
        nf = _next_followup_for_lead(lead.id)
        if only_with_followup and nf is None:
            continue
        data = _dump_lead_with_counts(lead)
        data['next_followup'] = nf
        # Show which type of allocation this is for this user
        if lead.sub_allocated_to_id == target_id:
            data['my_lead_type'] = 'sub_allocated'
        else:
            data['my_lead_type'] = 'direct'
        result.append(data)

    total = len(result)
    offset = (page - 1) * per_page
    paged  = result[offset: offset + per_page]

    return success_response(data=paged, meta={
        'total':    total,
        'page':     page,
        'per_page': per_page,
        'pages':    max(1, -(-total // per_page)),
    })


# ══════════════════════════════════════════════════════════════
# GET /api/leads/next-id
# ══════════════════════════════════════════════════════════════
@leads_bp.route('/next-id', methods=['GET'])
@require_permission('add_lead')
def next_lead_id():
    return success_response(data={'lead_id': generate_lead_id()})


# ══════════════════════════════════════════════════════════════
# GET /api/leads/stats
# ══════════════════════════════════════════════════════════════
@leads_bp.route('/stats', methods=['GET'])
@require_permission('all_leads')
def lead_stats():
    emp = _get_current_employee()
    from app.utils.team_scope import apply_lead_scope
    q = apply_lead_scope(Lead.query, emp)
    total = q.count()
    allocated = q.filter(Lead.assigned_to_id.isnot(None)).count()
    unallocated = total - allocated
    by_status = {}
    for status, count in q.with_entities(Lead.status, db.func.count(Lead.id)).group_by(Lead.status).all():
        by_status[status or 'New'] = count
    return success_response(data={
        'total': total,
        'allocated': allocated,
        'unallocated': unallocated,
        'by_status': by_status,
    })


# ══════════════════════════════════════════════════════════════
# POST /api/leads  — create
# ══════════════════════════════════════════════════════════════
@leads_bp.route('', methods=['POST'])
@require_permission('add_lead')
def create_lead():
    try:
        data = LeadCreateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    emp = _get_current_employee()

    lead_id = (data.get('lead_id') or '').strip() or generate_lead_id()
    if Lead.query.filter_by(lead_id=lead_id).first():
        return error_response(f'Lead ID "{lead_id}" already exists.', 409)

    lead = Lead(
        lead_id=lead_id,
        source=data.get('source') or None,
        company=data.get('company') or '',
        contact=data.get('contact') or '',
        phone=data.get('phone') or '',
        email=data.get('email') or None,
        website=data.get('website') or None,
        city=data.get('city') or None,
        pincode=data.get('pincode') or None,
        address=data.get('address') or None,
        status=data.get('status') or 'New',
        product=data.get('product') or None,
        enter_date=date.today(),
        notes=data.get('notes') or None,
        created_by_id=emp.id if emp else None,
    )

    tag_ids = data.get('tag_ids') or []
    if tag_ids:
        lead.tags = Tag.query.filter(Tag.id.in_(tag_ids)).all()

    db.session.add(lead)
    db.session.flush()

    _log_activity(
        entity_type='lead',
        entity_id=lead.id,
        action='created',
        icon='🆕',
        description=f'Lead created: {lead.company}',
        actor_id=emp.id if emp else None,
    )
    db.session.commit()

    return success_response(
        data=_dump_lead_with_counts(lead),
        message=f'Lead {lead.lead_id} created successfully',
        status_code=201,
    )


# ══════════════════════════════════════════════════════════════
# GET /api/leads/<id>
# ══════════════════════════════════════════════════════════════
@leads_bp.route('/<int:lead_id>', methods=['GET'])
@require_permission('all_leads')
def get_lead(lead_id):
    lead = Lead.query.get(lead_id)
    if not lead:
        return error_response('Lead not found', 404)

    emp = _get_current_employee()
    if (emp and emp.role and emp.role.access_level == 'employee'):
        # Employee can see leads directly assigned to them OR sub-allocated to them
        if (lead.assigned_to_id != emp.id
                and lead.sub_allocated_to_id != emp.id
                and lead.created_by_id != emp.id):
            return error_response('You do not have access to this lead.', 403)

    return success_response(data=_dump_lead_with_counts(lead))


# ══════════════════════════════════════════════════════════════
# PUT /api/leads/<id>
# ══════════════════════════════════════════════════════════════
@leads_bp.route('/<int:lead_id>', methods=['PUT'])
@require_permission('all_leads')
def update_lead(lead_id):
    lead = Lead.query.get(lead_id)
    if not lead:
        return error_response('Lead not found', 404)

    emp = _get_current_employee()

    if (emp and emp.role and emp.role.access_level == 'employee'):
        if (lead.assigned_to_id != emp.id
                and lead.sub_allocated_to_id != emp.id
                and lead.created_by_id != emp.id):
            return error_response('You do not have access to this lead.', 403)

    try:
        data = LeadUpdateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    edit_reason = (data.pop('edit_reason', '') or '').strip()
    tag_ids = data.pop('tag_ids', None)

    is_employee = emp and emp.role and emp.role.access_level == 'employee'
    if is_employee and 'assigned_to_id' in data:
        data.pop('assigned_to_id')
        data.pop('allocated_at', None)
        data.pop('allocated_by_id', None)

    changes = {}
    mutable_fields = (
        'lead_id', 'source', 'company', 'contact', 'phone', 'email',
        'website', 'city', 'pincode', 'address', 'status', 'product',
        'enter_date', 'notes',
    )
    for field in mutable_fields:
        if field not in data:
            continue
        new_val = data[field]
        old_val = getattr(lead, field)
        if isinstance(new_val, str) and new_val == '':
            new_val = None
        if field == 'lead_id' and new_val and new_val != old_val:
            if Lead.query.filter(Lead.id != lead.id, Lead.lead_id == new_val).first():
                return error_response(f'Lead ID "{new_val}" already in use.', 409)
        if new_val != old_val:
            changes[field] = {'old': str(old_val) if old_val is not None else '',
                              'new': str(new_val) if new_val is not None else ''}
            setattr(lead, field, new_val)

    if tag_ids is not None:
        lead.tags = Tag.query.filter(Tag.id.in_(tag_ids)).all() if tag_ids else []
        changes['tags'] = {'count': len(tag_ids)}

    if 'status' in changes:
        _log_activity(
            entity_type='lead',
            entity_id=lead.id,
            action='status_changed',
            icon='🔄',
            description=f'Status changed: {changes["status"]["old"] or "—"} → {changes["status"]["new"]}',
            meta={'old': changes['status']['old'], 'new': changes['status']['new']},
            actor_id=emp.id if emp else None,
        )

    if changes or edit_reason:
        desc = f'Lead updated ({len(changes)} field{"s" if len(changes)!=1 else ""})'
        if edit_reason:
            desc = f'{desc} — {edit_reason}'
        _log_activity(
            entity_type='lead',
            entity_id=lead.id,
            action='updated',
            icon='✏️',
            description=desc,
            meta={'changes': changes, 'reason': edit_reason or None},
            actor_id=emp.id if emp else None,
        )

    db.session.commit()
    return success_response(
        data=_dump_lead_with_counts(lead),
        message='Lead updated successfully',
    )


# ══════════════════════════════════════════════════════════════
# DELETE /api/leads/<id>
# ══════════════════════════════════════════════════════════════
@leads_bp.route('/<int:lead_id>', methods=['DELETE'])
@admin_required
def delete_lead(lead_id):
    lead = Lead.query.get(lead_id)
    if not lead:
        return error_response('Lead not found', 404)
    emp = _get_current_employee()
    _log_activity(
        entity_type='lead',
        entity_id=lead.id,
        action='deleted',
        icon='🗑',
        description=f'Lead deleted: {lead.company} ({lead.lead_id})',
        actor_id=emp.id if emp else None,
    )
    db.session.delete(lead)
    db.session.commit()
    return success_response(message='Lead deleted successfully')


# ══════════════════════════════════════════════════════════════
# POST /api/leads/bulk-allocate
# ══════════════════════════════════════════════════════════════
@leads_bp.route('/bulk-allocate', methods=['POST'])
@require_permission('all_leads')
def bulk_allocate():
    """
    TWO allocation levels depending on who is calling:

    ADMIN (access_level == 'full'):
      → Sets `assigned_to_id` on selected leads.
      → Can allocate to any active employee or manager, including themselves.
      → This is the permanent admin-level allocation.

    MANAGER (access_level == 'manager'):
      → Sets `sub_allocated_to_id` on selected leads.
      → Can only sub-allocate leads that are ALREADY assigned to them
        (assigned_to_id == manager.id).
      → `assigned_to_id` is NEVER changed → manager's count stays intact.
      → Can only allocate to their direct team members (manager_id == manager.id).

    EMPLOYEE:
      → Cannot allocate. Returns 403.
    """
    try:
        data = LeadBulkAllocateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    emp = _get_current_employee()
    if not emp or not emp.role:
        return error_response('Authenticated employee not found.', 403)

    access = emp.role.access_level
    if access not in ('full', 'manager'):
        return error_response('Only admins or managers can allocate leads.', 403)

    assignee_id = data['assigned_to_id']
    assignee = Employee.query.get(assignee_id)
    if not assignee or assignee.status != 'Active':
        return error_response('Target employee not found or inactive.', 404)

    lead_ids = data['lead_ids']
    now = datetime.utcnow()

    # ── ADMIN ALLOCATION ─────────────────────────────────────
    if access == 'full':
        leads = Lead.query.filter(Lead.id.in_(lead_ids)).all()
        if not leads:
            return error_response('No matching leads found.', 404)

        for l in leads:
            l.assigned_to_id  = assignee.id
            l.allocated_at    = now
            l.allocated_by_id = emp.id
            # If admin re-allocates, clear any previous sub-allocation
            # so the new owner's manager can re-distribute fresh.
            l.sub_allocated_to_id  = None
            l.sub_allocated_at     = None
            l.sub_allocated_by_id  = None

        _log_activity(
            entity_type='lead',
            entity_id=0,
            action='admin_allocated',
            icon='📋',
            description=(
                f'Admin allocated {len(leads)} lead(s) to {assignee.name}'
                + (f' — {data.get("note","")}' if data.get('note') else '')
            ),
            meta={
                'lead_ids': lead_ids,
                'assignee_id': assignee.id,
                'assignee_name': assignee.name,
                'note': data.get('note') or None,
            },
            actor_id=emp.id,
        )
        db.session.commit()
        return success_response(
            data={'count': len(leads), 'assignee': {'id': assignee.id, 'name': assignee.name}},
            message=f'{len(leads)} lead(s) allocated to {assignee.name}',
        )

    # ── MANAGER SUB-ALLOCATION ───────────────────────────────
    # Manager can only sub-allocate leads assigned to themselves
    leads = Lead.query.filter(
        Lead.id.in_(lead_ids),
        Lead.assigned_to_id == emp.id,  # must be manager's own leads
    ).all()

    if not leads:
        return error_response(
            'No matching leads found. Managers can only sub-allocate leads '
            'that are assigned to them by admin.',
            404,
        )

    # Target must be a direct team member of this manager
    if assignee.manager_id != emp.id and assignee.id != emp.id:
        return error_response(
            f'{assignee.name} is not in your team. '
            'You can only sub-allocate to your direct team members.',
            403,
        )

    for l in leads:
        # assigned_to_id stays as manager — manager's count does NOT change
        l.sub_allocated_to_id  = assignee.id
        l.sub_allocated_at     = now
        l.sub_allocated_by_id  = emp.id

    _log_activity(
        entity_type='lead',
        entity_id=0,
        action='manager_sub_allocated',
        icon='🔀',
        description=(
            f'Manager {emp.name} sub-allocated {len(leads)} lead(s) to {assignee.name}'
            + (f' — {data.get("note","")}' if data.get('note') else '')
        ),
        meta={
            'lead_ids': [l.id for l in leads],
            'manager_id': emp.id,
            'manager_name': emp.name,
            'assignee_id': assignee.id,
            'assignee_name': assignee.name,
            'note': data.get('note') or None,
        },
        actor_id=emp.id,
    )
    db.session.commit()
    return success_response(
        data={'count': len(leads), 'assignee': {'id': assignee.id, 'name': assignee.name}},
        message=f'{len(leads)} lead(s) sub-allocated to {assignee.name} (your count stays unchanged)',
    )


# ══════════════════════════════════════════════════════════════
# POST /api/leads/bulk-delete
# ══════════════════════════════════════════════════════════════
@leads_bp.route('/bulk-delete', methods=['POST'])
@admin_required
def bulk_delete():
    emp = _get_current_employee()
    body = request.get_json() or {}

    if body.get('delete_all'):
        count = Lead.query.count()
        Lead.query.delete(synchronize_session=False)
        _log_activity(
            entity_type='lead', entity_id=0, action='bulk_deleted', icon='🗑',
            description=f'ALL {count} leads deleted by admin',
            meta={'delete_all': True, 'count': count},
            actor_id=emp.id if emp else None,
        )
        db.session.commit()
        return success_response(data={'count': count}, message=f'All {count} leads deleted')

    try:
        data = LeadBulkDeleteSchema().load(body)
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    lead_ids = data['lead_ids']
    leads_to_del = Lead.query.filter(Lead.id.in_(lead_ids)).all()
    count = len(leads_to_del)
    companies = [l.company for l in leads_to_del]

    for l in leads_to_del:
        db.session.delete(l)

    _log_activity(
        entity_type='lead', entity_id=0, action='bulk_deleted', icon='🗑',
        description=f'{count} leads deleted',
        meta={'lead_ids': lead_ids, 'companies': companies},
        actor_id=emp.id if emp else None,
    )
    db.session.commit()
    return success_response(
        data={'count': count},
        message=f'{count} lead{"s" if count!=1 else ""} deleted',
    )


# ══════════════════════════════════════════════════════════════
# GET /api/leads/<id>/activities  — timeline
# ══════════════════════════════════════════════════════════════
@leads_bp.route('/<int:lead_id>/activities', methods=['GET'])
@require_permission('all_leads')
def lead_activities(lead_id):
    lead = Lead.query.get(lead_id)
    if not lead:
        return error_response('Lead not found', 404)
    rows = (Activity.query
            .filter(Activity.entity_type == 'lead',
                    Activity.entity_id == lead.id)
            .order_by(Activity.created_at.desc())
            .all())
    return success_response(data=ActivitySchema(many=True).dump(rows))
