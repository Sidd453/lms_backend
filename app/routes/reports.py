"""
Reports & Analytics endpoints — scoped by role.
Admin: all data. Manager: own + team. Employee: own only.
"""
import calendar
from datetime import date, timedelta
 
from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity
from sqlalchemy import func
 
from app.extensions import db
from app.models import Lead, Followup, Employee, Payment, Quotation
from app.utils.decorators import require_permission
from app.utils.responses import success_response
from app.utils.team_scope import apply_lead_scope, apply_followup_scope, get_visible_employee_ids
 
reports_bp = Blueprint('reports', __name__)
 
 
def _get_emp():
    emp_id = get_jwt_identity()
    return Employee.query.get(emp_id) if emp_id else None
 
 
# ── GET /api/reports/summary ──────────────────────────────────────
@reports_bp.route('/summary', methods=['GET'])
@require_permission('reports')
def summary():
    emp = _get_emp()
    from_date = request.args.get('from_date')
    to_date   = request.args.get('to_date')
 
    q = apply_lead_scope(Lead.query, emp)
    if from_date:
        q = q.filter(Lead.created_at >= from_date)
    if to_date:
        q = q.filter(Lead.created_at <= to_date + ' 23:59:59')
 
    total    = q.count()
    won      = q.filter(Lead.status == 'Won').count()
    lost     = q.filter(Lead.status == 'Lost').count()
    win_rate = round(won / total * 100, 1) if total else 0
 
    revenue = float(db.session.query(func.sum(Payment.amount)).scalar() or 0)
 
    today = date.today()
    fq = apply_followup_scope(
        Followup.query.join(Lead).filter(
            Followup.next_date != None,
            Followup.next_date < today,
        ), emp
    )
    overdue = fq.count()
 
    return success_response(data={
        'total_leads':       total,
        'won':               won,
        'lost':              lost,
        'win_rate':          win_rate,
        'revenue':           revenue,
        'overdue_followups': overdue,
    })
 
 
# ── GET /api/reports/leads-by-status ─────────────────────────────
@reports_bp.route('/leads-by-status', methods=['GET'])
@require_permission('reports')
def leads_by_status():
    emp = _get_emp()
    scope, ids = get_visible_employee_ids(emp)
    q = db.session.query(Lead.status, func.count(Lead.id)).group_by(Lead.status)
    if scope == 'team':
        q = q.filter(Lead.assigned_to_id.in_(ids))
    elif scope == 'own':
        q = q.filter(Lead.assigned_to_id == emp.id)
    return success_response(data=[{'status': r[0], 'count': r[1]} for r in q.all()])
 
 
# ── GET /api/reports/leads-by-source ─────────────────────────────
@reports_bp.route('/leads-by-source', methods=['GET'])
@require_permission('reports')
def leads_by_source():
    emp = _get_emp()
    scope, ids = get_visible_employee_ids(emp)
    q = db.session.query(Lead.source, func.count(Lead.id)).group_by(Lead.source)
    if scope == 'team':
        q = q.filter(Lead.assigned_to_id.in_(ids))
    elif scope == 'own':
        q = q.filter(Lead.assigned_to_id == emp.id)
    return success_response(data=[{'source': r[0] or 'Unknown', 'count': r[1]} for r in q.all()])
 
 
# ── GET /api/reports/leads-by-employee ───────────────────────────
@reports_bp.route('/leads-by-employee', methods=['GET'])
@require_permission('reports')
def leads_by_employee():
    emp = _get_emp()
    scope, ids = get_visible_employee_ids(emp)
 
    q = (db.session.query(Employee.name, func.count(Lead.id))
         .outerjoin(Lead, Lead.assigned_to_id == Employee.id)
         .group_by(Employee.id, Employee.name))
    if scope == 'team':
        q = q.filter(Employee.id.in_(ids))
    elif scope == 'own':
        q = q.filter(Employee.id == emp.id)
 
    return success_response(data=[{'employee': r[0], 'count': r[1]} for r in q.all()])
 
 
# ── GET /api/reports/conversion-funnel ───────────────────────────
@reports_bp.route('/conversion-funnel', methods=['GET'])
@require_permission('reports')
def conversion_funnel():
    emp = _get_emp()
    base = apply_lead_scope(Lead.query, emp)
    total = base.count()
 
    stages = [
        ('Total Leads',         base.count()),
        ('Called / Contacted',  base.filter(Lead.status.in_(
            ['Called','Follow-up','Quoted','Negotiating','Won','Lost'])).count()),
        ('Interested',          base.filter(Lead.status.in_(
            ['Follow-up','Quoted','Negotiating','Won'])).count()),
        ('Quotation Sent',      base.filter(Lead.status.in_(
            ['Quoted','Negotiating','Won'])).count()),
        ('Negotiating',         base.filter(Lead.status.in_(
            ['Negotiating','Won'])).count()),
        ('Deal Won ✅',           base.filter(Lead.status == 'Won').count()),
    ]
    return success_response(data=[{
        'label': s[0], 'value': s[1],
        'pct':   round(s[1] / total * 100, 1) if total else 0,
    } for s in stages])
 
 
# ── GET /api/reports/revenue-monthly ─────────────────────────────
@reports_bp.route('/revenue-monthly', methods=['GET'])
@require_permission('reports')
def revenue_monthly():
    emp = _get_emp()
    scope, ids = get_visible_employee_ids(emp)
    today = date.today()
    result = []
    for i in range(5, -1, -1):
        first = (today.replace(day=1) - timedelta(days=i * 28)).replace(day=1)
        yr, mo = first.year, first.month
 
        rev = float(db.session.query(func.sum(Payment.amount)).filter(
            func.extract('year',  Payment.payment_date) == yr,
            func.extract('month', Payment.payment_date) == mo,
        ).scalar() or 0)
 
        lq = Lead.query.filter(
            func.extract('year',  Lead.created_at) == yr,
            func.extract('month', Lead.created_at) == mo,
        )
        if scope == 'team':
            lq = lq.filter(Lead.assigned_to_id.in_(ids))
        elif scope == 'own':
            lq = lq.filter(Lead.assigned_to_id == emp.id)
 
        result.append({
            'label':   calendar.month_abbr[mo],
            'revenue': rev,
            'leads':   lq.count(),
            'won':     lq.filter(Lead.status == 'Won').count(),
        })
    return success_response(data=result)
 
 
# ── GET /api/reports/employee-performance ────────────────────────
@reports_bp.route('/employee-performance', methods=['GET'])
@require_permission('reports')
def employee_performance():
    emp = _get_emp()
    scope, ids = get_visible_employee_ids(emp)
 
    # Admin sees all; manager sees only their team; employee sees only self
    if scope == 'all':
        emps = Employee.query.filter_by(status='Active').all()
    elif scope == 'team':
        emps = Employee.query.filter(Employee.id.in_(ids), Employee.status == 'Active').all()
    else:
        emps = [emp] if emp else []
 
    result = []
    for e in emps:
        total   = Lead.query.filter(Lead.assigned_to_id == e.id).count()
        won     = Lead.query.filter(Lead.assigned_to_id == e.id, Lead.status == 'Won').count()
        lost    = Lead.query.filter(Lead.assigned_to_id == e.id, Lead.status == 'Lost').count()
        calls   = Followup.query.join(Lead).filter(Lead.assigned_to_id == e.id).count()
        win_pct = round(won / total * 100, 1) if total else 0
        result.append({
            'id':       e.id,
            'name':     e.name,
            'role':     e.role.name if e.role else None,
            'role_level': e.role.access_level if e.role else None,
            'total':    total,
            'won':      won,
            'lost':     lost,
            'calls':    calls,
            'win_pct':  win_pct,
        })
    return success_response(data=result)
 
 
# ── GET /api/reports/lead-aging ───────────────────────────────────
@reports_bp.route('/lead-aging', methods=['GET'])
@require_permission('reports')
def lead_aging():
    emp = _get_emp()
    today = date.today()
    q = apply_lead_scope(
        Lead.query.filter(Lead.status.notin_(['Won', 'Lost'])),
        emp
    )
    leads = q.order_by(Lead.created_at.asc()).limit(20).all()
    return success_response(data=[{
        'id':       l.id,
        'company':  l.company,
        'status':   l.status,
        'days':     (today - l.created_at.date()).days if l.created_at else 0,
        'assigned': l.assigned_to.name if l.assigned_to else '—',
    } for l in leads])
 
 
# ── GET /api/reports/payment-modes ───────────────────────────────
@reports_bp.route('/payment-modes', methods=['GET'])
@require_permission('reports')
def payment_modes():
    rows = (db.session.query(Payment.mode, func.count(Payment.id), func.sum(Payment.amount))
            .group_by(Payment.mode).all())
    return success_response(data=[{
        'mode':   r[0] or 'Unknown',
        'count':  r[1],
        'amount': float(r[2] or 0),
    } for r in rows])
 