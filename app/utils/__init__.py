"""
Shared utility helpers — decorators, ID generators, response helpers.
"""
from app.utils.responses import success_response, error_response
from app.utils.decorators import require_permission, admin_required, role_required
from app.utils.id_generators import (
    generate_employee_uid,
    generate_lead_id,
    generate_quotation_id,
    generate_pi_number,
    generate_invoice_number,
    generate_receipt_no,
)

__all__ = [
    'success_response', 'error_response',
    'require_permission', 'admin_required', 'role_required',
    'generate_employee_uid', 'generate_lead_id', 'generate_quotation_id',
    'generate_pi_number', 'generate_invoice_number', 'generate_receipt_no',
]
