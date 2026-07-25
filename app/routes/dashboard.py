"""
Dashboard endpoints — live, role-aware data.
Manager sees own leads + team members' leads.
"""
import calendar
from datetime import date, timedelta

from flask import Blueprint
from flask_jwt_extended import get_jwt_identity
from sqlalchemy import func

from app.extensions import db
from app.models import Lead, Followup, Employee, Payment
from app.utils.decorators import require_permission
from app.utils.responses import success_response
from app.utils.team_scope import apply_lead_scope, apply_followup_scope, get_visible_employee_ids

dashboard_bp = Blueprint('dashboard', __name__)


def _get_emp():
    emp_id = get_jwt_identity()
    return Employee.query.get(emp_id) if emp_id else None


# ── GET /api/dashboard/summary ───────────────────────────────────
@dashboard_bp.route('/summary', methods=['GET'])
@require_permission('dashboard')
def summary():
    emp = _get_emp()
    q = apply_lead_scope(Lead.query, emp)

    total_leads = q.count()
    new_leads   = q.filter(Lead.status == 'New').count()
    won_leads   = q.filter(Lead.status == 'Won').count()

    today = date.today()
    fq = Followup.query.join(Lead).filter(Followup.next_date == today)
    fq = apply_followup_scope(fq, emp)
    todays_fu = fq.count()

    revenue = float(db.session.query(func.sum(Payment.amount)).scalar() or 0)

    return success_response(data={
        'total_leads':      total_leads,
        'new_leads':        new_leads,
        'won_leads':        won_leads,
        'todays_followups': todays_fu,
        'revenue':          revenue,
    })


# ── GET /api/dashboard/status-breakdown ──────────────────────────
@dashboard_bp.route('/status-breakdown', methods=['GET'])
@require_permission('dashboard')
def status_breakdown():
    emp = _get_emp()
    scope, ids = get_visible_employee_ids(emp)

    q = db.session.query(Lead.status, func.count(Lead.id)).group_by(Lead.status)
    if scope == 'team':
        q = q.filter(Lead.assigned_to_id.in_(ids))
    elif scope == 'own':
        q = q.filter(Lead.assigned_to_id == emp.id)

    return success_response(data=[{'status': r[0], 'count': r[1]} for r in q.all()])


# ── GET /api/dashboard/recent-leads ──────────────────────────────
@dashboard_bp.route('/recent-leads', methods=['GET'])
@require_permission('dashboard')
def recent_leads():
    emp = _get_emp()
    q = apply_lead_scope(Lead.query, emp)
    leads = q.order_by(Lead.created_at.desc()).limit(7).all()

    return success_response(data=[{
        'id':          l.id,
        'lead_id':     l.lead_id,
        'company':     l.company,
        'contact':     l.contact,
        'status':      l.status,
        'assigned_to': l.assigned_to.name if l.assigned_to else None,
    } for l in leads])


# ── GET /api/dashboard/todays-followups ──────────────────────────
@dashboard_bp.route('/todays-followups', methods=['GET'])
@require_permission('dashboard')
def todays_followups():
    emp = _get_emp()
    today = date.today()

    fq = Followup.query.join(Lead).filter(Followup.next_date == today)
    fq = apply_followup_scope(fq, emp)

    return success_response(data=[{
        'id':        f.id,
        'lead_id':   f.lead.id if f.lead else None,
        'company':   f.lead.company if f.lead else '—',
        'contact':   f.lead.contact if f.lead else '',
        'phone':     f.lead.phone if f.lead else '',
        'next_time': str(f.next_time or ''),
        'next_date': str(f.next_date or ''),
        'status':    f.status,
    } for f in fq.order_by(Followup.next_time).limit(10).all()])


# ── GET /api/dashboard/monthly-trend ─────────────────────────────
@dashboard_bp.route('/monthly-trend', methods=['GET'])
@require_permission('dashboard')
def monthly_trend():
    emp = _get_emp()
    scope, ids = get_visible_employee_ids(emp)
    today = date.today()

    result = []
    for i in range(5, -1, -1):
        first = (today.replace(day=1) - timedelta(days=i * 28)).replace(day=1)
        yr, mo = first.year, first.month

        q = Lead.query.filter(
            func.extract('year',  Lead.created_at) == yr,
            func.extract('month', Lead.created_at) == mo,
        )
        if scope == 'team':
            q = q.filter(Lead.assigned_to_id.in_(ids))
        elif scope == 'own':
            q = q.filter(Lead.assigned_to_id == emp.id)

        result.append({
            'label': calendar.month_abbr[mo],
            'total': q.count(),
            'won':   q.filter(Lead.status == 'Won').count(),
        })
    return success_response(data=result)


# ── GET /api/dashboard/team-allocation ────────────────────────────
@dashboard_bp.route('/team-allocation', methods=['GET'])
@require_permission('dashboard')
def team_allocation():
    """Manager sees: each team member, their lead count, won count, allocated_by info."""
    emp = _get_emp()
    scope, ids = get_visible_employee_ids(emp)

    if scope == 'all':
        # Admin — all employees
        members = Employee.query.filter_by(status='Active').all()
    elif scope == 'team':
        members = Employee.query.filter(Employee.id.in_(ids), Employee.status == 'Active').all()
    else:
        members = [emp] if emp else []

    result = []
    for m in members:
        total = Lead.query.filter(Lead.assigned_to_id == m.id).count()
        won   = Lead.query.filter(Lead.assigned_to_id == m.id, Lead.status == 'Won').count()
        result.append({
            'id':         m.id,
            'name':       m.name,
            'uid':        m.uid,
            'role':       m.role.name if m.role else '',
            'total_leads': total,
            'won_leads':   won,
            'win_pct':     round(won / total * 100, 1) if total else 0,
        })

    return success_response(data=result)
