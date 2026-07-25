"""
Marshmallow schemas for ProformaInvoice.
"""
from marshmallow import Schema, fields, validate, validates_schema, ValidationError, EXCLUDE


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


class _PiEmployeeSchema(Schema):
    id = fields.Int(dump_only=True)
    uid = fields.Str()
    name = fields.Str()


class _PiQuotationSchema(Schema):
    id = fields.Int(dump_only=True)
    quote_id = fields.Str()


class ProformaSchema(Schema):
    id = fields.Int(dump_only=True)
    pi_number = fields.Str()
    quotation_id = fields.Int(allow_none=True)
    quotation = fields.Nested(_PiQuotationSchema, allow_none=True, dump_only=True)

    company = fields.Str()
    contact = fields.Str(allow_none=True)
    phone = fields.Str(allow_none=True)
    email = fields.Str(allow_none=True)

    service = fields.Str()
    amount = fields.Decimal(as_string=True, places=2)

    cgst_enabled = fields.Bool()
    cgst_percent = fields.Decimal(as_string=True, places=2)
    sgst_enabled = fields.Bool()
    sgst_percent = fields.Decimal(as_string=True, places=2)
    igst_enabled = fields.Bool()
    igst_percent = fields.Decimal(as_string=True, places=2)

    discount_enabled = fields.Bool()
    discount_type = fields.Str()
    discount_value = fields.Decimal(as_string=True, places=2)

    issue_date = fields.Date()
    valid_until = fields.Date()
    status = fields.Str()
    notes = fields.Str(allow_none=True)

    created_by = fields.Nested(_PiEmployeeSchema, allow_none=True, dump_only=True)
    created_at = UTCDateTime(dump_only=True)
    updated_at = UTCDateTime(dump_only=True)

    # Computed
    cgst_amount = fields.Decimal(as_string=True, places=2, dump_only=True)
    sgst_amount = fields.Decimal(as_string=True, places=2, dump_only=True)
    igst_amount = fields.Decimal(as_string=True, places=2, dump_only=True)
    discount_amount = fields.Decimal(as_string=True, places=2, dump_only=True)
    subtotal = fields.Decimal(as_string=True, places=2, dump_only=True)
    total_amount = fields.Decimal(as_string=True, places=2, dump_only=True)
    has_final_invoice = fields.Bool(dump_only=True)


class ProformaCreateSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    pi_number = fields.Str(load_default=None)
    quotation_id = fields.Int(load_default=None)

    company = fields.Str(required=True, validate=validate.Length(min=1, max=200))
    contact = fields.Str(load_default='', validate=validate.Length(max=160))
    phone = fields.Str(load_default='', validate=validate.Length(max=30))
    email = fields.Str(load_default='', validate=validate.Length(max=160))

    service = fields.Str(required=True, validate=validate.Length(min=1, max=200))
    amount = fields.Decimal(required=True, as_string=True, places=2)

    cgst_enabled = fields.Bool(load_default=False)
    cgst_percent = fields.Decimal(load_default=0, as_string=True, places=2)
    sgst_enabled = fields.Bool(load_default=False)
    sgst_percent = fields.Decimal(load_default=0, as_string=True, places=2)
    igst_enabled = fields.Bool(load_default=False)
    igst_percent = fields.Decimal(load_default=0, as_string=True, places=2)

    discount_enabled = fields.Bool(load_default=False)
    discount_type = fields.Str(load_default='flat', validate=validate.OneOf(['flat', 'percent']))
    discount_value = fields.Decimal(load_default=0, as_string=True, places=2)

    issue_date = fields.Date(load_default=None)
    valid_until = fields.Date(required=True)
    status = fields.Str(load_default='Awaiting Payment', validate=validate.Length(max=30))
    notes = fields.Str(load_default='', validate=validate.Length(max=2000))


class ProformaUpdateSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    pi_number = fields.Str(validate=validate.Length(max=30))
    company = fields.Str(validate=validate.Length(min=1, max=200))
    contact = fields.Str(validate=validate.Length(max=160))
    phone = fields.Str(validate=validate.Length(max=30))
    email = fields.Str(validate=validate.Length(max=160))
    service = fields.Str(validate=validate.Length(min=1, max=200))
    amount = fields.Decimal(as_string=True, places=2)
    cgst_enabled = fields.Bool()
    cgst_percent = fields.Decimal(as_string=True, places=2)
    sgst_enabled = fields.Bool()
    sgst_percent = fields.Decimal(as_string=True, places=2)
    igst_enabled = fields.Bool()
    igst_percent = fields.Decimal(as_string=True, places=2)
    discount_enabled = fields.Bool()
    discount_type = fields.Str(validate=validate.OneOf(['flat', 'percent']))
    discount_value = fields.Decimal(as_string=True, places=2)
    issue_date = fields.Date()
    valid_until = fields.Date()
    status = fields.Str(validate=validate.Length(max=30))
    notes = fields.Str(validate=validate.Length(max=2000))
