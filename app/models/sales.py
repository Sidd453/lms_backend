"""
Sales pipeline models:
  Lead → Quotation → ProformaInvoice → FinalInvoice → Payment(s) → Receipt

All four documents have admin-editable unique IDs:
  Quotation:        Q-2026-005
  ProformaInvoice:  PI-2026-004
  FinalInvoice:     INV-2026-004   (auto-generated from the PI when Final Invoice is created)
  Payment Receipt:  RCP-INV-2026-004-0001
"""
from datetime import datetime
from app.extensions import db


# ─────────────────────────────────────────────────────
# QUOTATION
# ─────────────────────────────────────────────────────
class Quotation(db.Model):
    __tablename__ = 'quotations'

    id = db.Column(db.Integer, primary_key=True)
    quote_id = db.Column(db.String(30), unique=True, nullable=False, index=True)

    # Optional link back to the originating lead
    lead_id = db.Column(db.Integer, db.ForeignKey('leads.id'), nullable=True)
    lead = db.relationship('Lead')

    # Client snapshot (copied from lead at creation time so edits don't propagate)
    company = db.Column(db.String(200), nullable=False)
    contact = db.Column(db.String(160), nullable=True)
    phone = db.Column(db.String(30), nullable=True)
    email = db.Column(db.String(160), nullable=True)

    # What's being quoted
    service = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.Numeric(14, 2), nullable=False)  # base amount (excl. GST)

    # GST — simple single-percentage model for quotations
    gst_percent = db.Column(db.Numeric(5, 2), default=18)

    # Quotation lifecycle
    status = db.Column(db.String(20), default='Sent', nullable=False)
    # Values: Sent | Negotiating | Accepted | Rejected
    issue_date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    valid_until = db.Column(db.Date, nullable=True)

    notes = db.Column(db.Text, nullable=True)

    created_by_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    created_by = db.relationship('Employee')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<Quotation {self.quote_id} {self.company} ₹{self.amount}>'


# ─────────────────────────────────────────────────────
# PROFORMA INVOICE
# ─────────────────────────────────────────────────────
class ProformaInvoice(db.Model):
    """
    Supports three independent tax toggles (CGST, SGST, IGST) — admin picks
    any combination. Also supports optional discount (flat amount or %).
    """
    __tablename__ = 'proforma_invoices'

    id = db.Column(db.Integer, primary_key=True)
    pi_number = db.Column(db.String(30), unique=True, nullable=False, index=True)

    # Optional reference to the quotation it was created from
    quotation_id = db.Column(db.Integer, db.ForeignKey('quotations.id'), nullable=True)
    quotation = db.relationship('Quotation')

    # Client snapshot
    company = db.Column(db.String(200), nullable=False)
    contact = db.Column(db.String(160), nullable=True)
    phone = db.Column(db.String(30), nullable=True)
    email = db.Column(db.String(160), nullable=True)

    service = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.Numeric(14, 2), nullable=False)  # base amount excl. GST

    # ── Tax toggles (each independent) ───────────────
    cgst_enabled = db.Column(db.Boolean, default=False, nullable=False)
    cgst_percent = db.Column(db.Numeric(5, 2), default=0)
    sgst_enabled = db.Column(db.Boolean, default=False, nullable=False)
    sgst_percent = db.Column(db.Numeric(5, 2), default=0)
    igst_enabled = db.Column(db.Boolean, default=False, nullable=False)
    igst_percent = db.Column(db.Numeric(5, 2), default=0)

    # ── Optional discount ────────────────────────────
    discount_enabled = db.Column(db.Boolean, default=False, nullable=False)
    discount_type = db.Column(db.String(10), default='flat')   # 'flat' | 'percent'
    discount_value = db.Column(db.Numeric(12, 2), default=0)

    # ── Dates & status ───────────────────────────────
    issue_date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    valid_until = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(30), default='Awaiting Payment', nullable=False)
    # Values: Awaiting Payment | Partially Paid | Paid | Overdue

    notes = db.Column(db.Text, nullable=True)

    created_by_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    created_by = db.relationship('Employee')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Reverse — a PI eventually has one Final Invoice
    final_invoice = db.relationship('FinalInvoice', back_populates='proforma',
                                     uselist=False, cascade='all, delete-orphan')

    def __repr__(self):
        return f'<ProformaInvoice {self.pi_number} {self.company}>'


# ─────────────────────────────────────────────────────
# FINAL TAX INVOICE
# ─────────────────────────────────────────────────────
class FinalInvoice(db.Model):
    """
    Auto-generated from Proforma Invoice when the client confirms.
    Has its own unique invoice number (INV-2026-004) which is editable by admin.
    """
    __tablename__ = 'final_invoices'

    id = db.Column(db.Integer, primary_key=True)
    invoice_number = db.Column(db.String(30), unique=True, nullable=False, index=True)

    proforma_id = db.Column(db.Integer,
                             db.ForeignKey('proforma_invoices.id', ondelete='CASCADE'),
                             unique=True, nullable=False)
    proforma = db.relationship('ProformaInvoice', back_populates='final_invoice')

    issue_date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Payments made against this invoice
    payments = db.relationship('Payment', back_populates='invoice',
                                cascade='all, delete-orphan', lazy='dynamic')

    def __repr__(self):
        return f'<FinalInvoice {self.invoice_number}>'


# ─────────────────────────────────────────────────────
# PAYMENT + RECEIPT
# ─────────────────────────────────────────────────────
class Payment(db.Model):
    """
    One row per payment made against a Final Invoice (installments supported).
    `receipt_no` is the human-readable receipt number (RCP-INV-2026-004-0001).
    Mode-specific fields (utr, upi_id, cheque_no, bank_name) are all stored
    here but only the relevant ones are populated depending on `mode`.
    """
    __tablename__ = 'payments'

    id = db.Column(db.Integer, primary_key=True)
    receipt_no = db.Column(db.String(60), unique=True, nullable=False, index=True)

    invoice_id = db.Column(db.Integer,
                            db.ForeignKey('final_invoices.id', ondelete='CASCADE'),
                            nullable=False)
    invoice = db.relationship('FinalInvoice', back_populates='payments')

    # ── Payment date+time (both required) ────────────
    payment_date = db.Column(db.Date, nullable=False)
    payment_time = db.Column(db.Time, nullable=False)

    amount = db.Column(db.Numeric(14, 2), nullable=False)

    # Values: 'NEFT / RTGS' | 'IMPS' | 'UPI' | 'Cheque' | 'Cash'
    #       | 'Credit Card' | 'Debit Card' | 'Bank Transfer' | 'Other'
    mode = db.Column(db.String(30), nullable=False)

    # ── Mode-specific fields (only relevant ones populated) ──
    utr = db.Column(db.String(60), nullable=True)         # NEFT/RTGS/IMPS/UPI txn id
    upi_id = db.Column(db.String(120), nullable=True)     # UPI VPA
    cheque_no = db.Column(db.String(40), nullable=True)
    bank_name = db.Column(db.String(120), nullable=True)
    card_last4 = db.Column(db.String(4), nullable=True)

    notes = db.Column(db.Text, nullable=True)

    created_by_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    created_by = db.relationship('Employee')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<Payment {self.receipt_no} ₹{self.amount} via {self.mode}>'
