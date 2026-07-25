"""
Import every model class here so:
  1. Alembic auto-migration can discover them.
  2. Other code can do `from app.models import Lead, Employee` etc.
"""
from app.models.user import Role, Employee, ImportField
from app.models.masters import (
    LeadStatus, LeadSource, Product, Tag, CompanyProfile,
)
from app.models.lead import Lead, Followup, lead_tags, followup_tags
from app.models.sales import (
    Quotation, ProformaInvoice, FinalInvoice, Payment,
)
from app.models.system import (
    PasswordResetOTP, Activity, ImportBatch, JWTBlacklist,
)

__all__ = [
    # Users & auth
    'Role', 'Employee', 'ImportField',
    # Masters
    'LeadStatus', 'LeadSource', 'Product', 'Tag', 'CompanyProfile',
    # Leads
    'Lead', 'Followup', 'lead_tags', 'followup_tags',
    # Sales
    'Quotation', 'ProformaInvoice', 'FinalInvoice', 'Payment',
    # System
    'PasswordResetOTP', 'Activity', 'ImportBatch', 'JWTBlacklist',
]
