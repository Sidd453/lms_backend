"""
Human-readable ID generators for all admin-editable unique IDs.

Matches the frontend formats:
  Employee UID:    EMP-2026-0001  → EMP-YYYY-NNNN
  Lead ID:         LD-2026-0011   → LD-YYYY-NNNN
  Quotation ID:    Q-2026-005     → Q-YYYY-NNN
  PI Number:       PI-2026-004    → PI-YYYY-NNN
  Invoice Number:  INV-2026-004   → INV-YYYY-NNN
  Receipt No:      RCP-INV-2026-004-0001 → RCP-{invoice_number}-NNNN
"""
import re
from datetime import datetime
from app.models import (
    Employee, Lead, Quotation, ProformaInvoice, FinalInvoice, Payment,
)


def _next_number_for(model, id_column, prefix: str, pad: int) -> str:
    """Find the highest trailing number for rows whose id starts with prefix."""
    max_num = 0
    rows = model.query.filter(id_column.like(f'{prefix}%')).all()
    for row in rows:
        val = getattr(row, id_column.key)
        m = re.search(r'(\d+)$', val or '')
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f'{prefix}{str(max_num + 1).zfill(pad)}'


def generate_employee_uid() -> str:
    """Generate next employee UID: EMP-YYYY-NNNN."""
    year = datetime.utcnow().year
    return _next_number_for(Employee, Employee.uid, f'EMP-{year}-', 4)


def generate_lead_id() -> str:
    """Generate next lead ID: LD-YYYY-NNNN."""
    year = datetime.utcnow().year
    return _next_number_for(Lead, Lead.lead_id, f'LD-{year}-', 4)


def generate_quotation_id() -> str:
    """Generate next quotation ID: Q-YYYY-NNN."""
    year = datetime.utcnow().year
    return _next_number_for(Quotation, Quotation.quote_id, f'Q-{year}-', 3)


def generate_pi_number() -> str:
    """Generate next Proforma Invoice number: PI-YYYY-NNN."""
    year = datetime.utcnow().year
    return _next_number_for(ProformaInvoice, ProformaInvoice.pi_number, f'PI-{year}-', 3)


def generate_invoice_number() -> str:
    """Generate next Final Invoice number: INV-YYYY-NNN."""
    year = datetime.utcnow().year
    return _next_number_for(FinalInvoice, FinalInvoice.invoice_number, f'INV-{year}-', 3)


def generate_receipt_no(invoice_number: str) -> str:
    """
    Generate next receipt number for a given invoice:
        RCP-{invoice_number}-NNNN
    e.g. RCP-INV-2026-004-0001
    """
    prefix = f'RCP-{invoice_number}-'
    return _next_number_for(Payment, Payment.receipt_no, prefix, 4)
