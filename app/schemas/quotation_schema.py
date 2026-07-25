"""
Marshmallow schemas for Quotation.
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


class _QEmployeeSchema(Schema):
    id = fields.Int(dump_only=True)
    uid = fields.Str()
    name = fields.Str()


class _QLeadSchema(Schema):
    id = fields.Int(dump_only=True)
    lead_id = fields.Str()
    company = fields.Str()


class QuotationSchema(Schema):
    id = fields.Int(dump_only=True)
    quote_id = fields.Str()
    lead_id = fields.Int(allow_none=True)
    lead = fields.Nested(_QLeadSchema, allow_none=True, dump_only=True)

    company = fields.Str()
    contact = fields.Str(allow_none=True)
    phone = fields.Str(allow_none=True)
    email = fields.Str(allow_none=True)

    service = fields.Str()
    amount = fields.Decimal(as_string=True, places=2)
    gst_percent = fields.Decimal(as_string=True, places=2)

    status = fields.Str()
    issue_date = fields.Date()
    valid_until = fields.Date(allow_none=True)
    notes = fields.Str(allow_none=True)

    created_by = fields.Nested(_QEmployeeSchema, allow_none=True, dump_only=True)
    created_at = UTCDateTime(dump_only=True)
    updated_at = UTCDateTime(dump_only=True)

    # Derived
    gst_amount = fields.Decimal(as_string=True, places=2, dump_only=True)
    total_amount = fields.Decimal(as_string=True, places=2, dump_only=True)


class QuotationCreateSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    quote_id = fields.Str(load_default=None)
    lead_id = fields.Int(load_default=None)

    company = fields.Str(required=True, validate=validate.Length(min=1, max=200))
    contact = fields.Str(load_default='', validate=validate.Length(max=160))
    phone = fields.Str(load_default='', validate=validate.Length(max=30))
    email = fields.Str(load_default='', validate=validate.Length(max=160))

    service = fields.Str(required=True, validate=validate.Length(min=1, max=200))
    amount = fields.Decimal(required=True, as_string=True, places=2)
    gst_percent = fields.Decimal(load_default=18, as_string=True, places=2)

    status = fields.Str(load_default='Sent', validate=validate.Length(max=20))
    issue_date = fields.Date(load_default=None)
    valid_until = fields.Date(load_default=None)
    notes = fields.Str(load_default='', validate=validate.Length(max=2000))


class QuotationUpdateSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    quote_id = fields.Str(validate=validate.Length(max=30))
    company = fields.Str(validate=validate.Length(min=1, max=200))
    contact = fields.Str(validate=validate.Length(max=160))
    phone = fields.Str(validate=validate.Length(max=30))
    email = fields.Str(validate=validate.Length(max=160))
    service = fields.Str(validate=validate.Length(min=1, max=200))
    amount = fields.Decimal(as_string=True, places=2)
    gst_percent = fields.Decimal(as_string=True, places=2)
    status = fields.Str(validate=validate.Length(max=20))
    issue_date = fields.Date()
    valid_until = fields.Date(allow_none=True)
    notes = fields.Str(validate=validate.Length(max=2000))
