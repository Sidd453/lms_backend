"""
Marshmallow schemas for FinalInvoice and Payment.
"""
from marshmallow import Schema, fields, validate, EXCLUDE


class UTCDateTime(fields.DateTime):
    def _serialize(self, value, attr, obj, **kwargs):
        if value is None:
            return None
        iso = value.isoformat()
        if iso.endswith('+00:00'):
            iso = iso[:-6] + 'Z'
        elif 'T' in iso and not (iso.endswith('Z') or '+' in iso.split('T')[1] or '-' in iso.split('T')[1][1:]):
            iso = iso + 'Z'
        return iso


class _EmpSchema(Schema):
    id = fields.Int(dump_only=True)
    uid = fields.Str()
    name = fields.Str()


class _ProformaRefSchema(Schema):
    id = fields.Int(dump_only=True)
    pi_number = fields.Str()
    company = fields.Str()
    service = fields.Str()
    amount = fields.Decimal(as_string=True, places=2)


# ── Final Invoice ────────────────────────────────────
class FinalInvoiceSchema(Schema):
    id = fields.Int(dump_only=True)
    invoice_number = fields.Str()
    proforma_id = fields.Int()
    proforma = fields.Nested(_ProformaRefSchema, allow_none=True, dump_only=True)

    issue_date = fields.Date()
    created_at = UTCDateTime(dump_only=True)
    updated_at = UTCDateTime(dump_only=True)

    # Computed
    total_amount = fields.Decimal(as_string=True, places=2, dump_only=True)
    paid_amount = fields.Decimal(as_string=True, places=2, dump_only=True)
    balance = fields.Decimal(as_string=True, places=2, dump_only=True)
    payment_status = fields.Str(dump_only=True)
    payment_count = fields.Int(dump_only=True)


class FinalInvoiceCreateSchema(Schema):
    class Meta:
        unknown = EXCLUDE
    invoice_number = fields.Str(load_default=None)
    proforma_id = fields.Int(required=True)
    issue_date = fields.Date(load_default=None)


class FinalInvoiceUpdateSchema(Schema):
    class Meta:
        unknown = EXCLUDE
    invoice_number = fields.Str(validate=validate.Length(max=30))
    issue_date = fields.Date()


# ── Payment ──────────────────────────────────────────
class _InvoiceRefSchema(Schema):
    id = fields.Int(dump_only=True)
    invoice_number = fields.Str()


class PaymentSchema(Schema):
    id = fields.Int(dump_only=True)
    receipt_no = fields.Str()
    invoice_id = fields.Int()
    invoice = fields.Nested(_InvoiceRefSchema, allow_none=True, dump_only=True)

    payment_date = fields.Date()
    payment_time = fields.Time()
    amount = fields.Decimal(as_string=True, places=2)
    mode = fields.Str()

    utr = fields.Str(allow_none=True)
    upi_id = fields.Str(allow_none=True)
    cheque_no = fields.Str(allow_none=True)
    bank_name = fields.Str(allow_none=True)
    card_last4 = fields.Str(allow_none=True)

    notes = fields.Str(allow_none=True)
    created_by = fields.Nested(_EmpSchema, allow_none=True, dump_only=True)
    created_at = UTCDateTime(dump_only=True)


class PaymentCreateSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    invoice_id = fields.Int(required=True)
    receipt_no = fields.Str(load_default=None)
    payment_date = fields.Date(load_default=None)
    payment_time = fields.Time(load_default=None)
    amount = fields.Decimal(required=True, as_string=True, places=2)
    mode = fields.Str(required=True, validate=validate.Length(min=1, max=30))

    utr = fields.Str(load_default='', validate=validate.Length(max=60))
    upi_id = fields.Str(load_default='', validate=validate.Length(max=120))
    cheque_no = fields.Str(load_default='', validate=validate.Length(max=40))
    bank_name = fields.Str(load_default='', validate=validate.Length(max=120))
    card_last4 = fields.Str(load_default='', validate=validate.Length(max=4))
    notes = fields.Str(load_default='', validate=validate.Length(max=1000))
