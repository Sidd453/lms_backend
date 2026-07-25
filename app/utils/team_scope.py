"""
Shared helper: get the list of employee IDs a user can see leads for,
based on their role.
 
  Admin (full)  → all leads (no filter)
  Manager       → own ID + all direct team member IDs (manager_id == this manager)
  Employee      → only own ID
"""
from app.models import Employee
 
 
def get_visible_employee_ids(emp):
    """
    Returns (scope_type, id_list)
      scope_type: 'all' | 'team' | 'own'
      id_list: list of employee ids (only used for 'team' and 'own')
    """
    if emp is None:
        return 'all', []
 
    access = emp.role.access_level if emp.role else 'employee'
 
    if access == 'full':
        return 'all', []
 
    if access == 'manager':
        # Own ID + all employees who report to this manager
        team_ids = [m.id for m in Employee.query.filter_by(
            manager_id=emp.id, status='Active').all()]
        return 'team', [emp.id] + team_ids
 
    # employee
    return 'own', [emp.id]
 
 
def apply_lead_scope(query, emp):
    """
    Apply role-based scope filter to a Lead query.
 
    Admin  : sees all leads.
    Manager: sees leads where assigned_to_id is manager or any team member
             (i.e. leads admin allocated to this manager/team).
             Also sees leads created/imported by them or their team.
    Employee: sees leads where:
               - assigned_to_id == emp.id  (admin directly gave to them), OR
               - sub_allocated_to_id == emp.id  (manager gave from their pool)
               - created_by_id == emp.id (manually added/imported by them)
    """
    from app.models import Lead
    from sqlalchemy import or_
    scope, ids = get_visible_employee_ids(emp)
    if scope == 'all':
        return query
    if scope == 'team':
        # Manager sees:
        # 1. Leads assigned_to_id in their team (admin allocated to manager or team)
        # 2. Leads sub_allocated_to any team member (manager distributed to team)
        return query.filter(
            or_(
                Lead.assigned_to_id.in_(ids),
                Lead.sub_allocated_to_id.in_(ids),
                Lead.created_by_id.in_(ids),
            )
        )
    # Employee: own assigned leads OR sub-allocated leads
    return query.filter(
        or_(
            Lead.assigned_to_id == emp.id,
            Lead.sub_allocated_to_id == emp.id,
            Lead.created_by_id == emp.id,
        )
    )
 
 
def apply_followup_scope(query, emp):
    """
    Apply role-based scope filter to a Followup query (via Lead join).
    Must be called after .join(Lead, Followup.lead_id == Lead.id).
    """
    from app.models import Lead
    from sqlalchemy import or_
    scope, ids = get_visible_employee_ids(emp)
    if scope == 'all':
        return query
    if scope == 'team':
        return query.filter(
            or_(
                Lead.assigned_to_id.in_(ids),
                Lead.sub_allocated_to_id.in_(ids),
                Lead.created_by_id.in_(ids),
            )
        )
    # Employee: followups for their own leads OR sub-allocated leads
    return query.filter(
        or_(
            Lead.assigned_to_id == emp.id,
            Lead.sub_allocated_to_id == emp.id,
            Lead.created_by_id == emp.id,
        )
    )
 
