"""
Marshmallow schemas for the Lead model.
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


class _LeadTagSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str()
    emoji = fields.Str()
    bg_color = fields.Str()
    text_color = fields.Str()


class _LeadEmployeeSchema(Schema):
    id = fields.Int(dump_only=True)
    uid = fields.Str()
    name = fields.Str()
    email = fields.Str()


# ══════════════════════════════════════════════════════════════
# LEAD — full detail (dump)
# ══════════════════════════════════════════════════════════════
class LeadSchema(Schema):
    """Full lead representation — used by GET /api/leads/<id> and list rows."""
    id = fields.Int(dump_only=True)
    lead_id = fields.Str()
    source = fields.Str(allow_none=True)
    company = fields.Str()
    contact = fields.Str()
    phone = fields.Str()
    email = fields.Str(allow_none=True)
    website = fields.Str(allow_none=True)
    city = fields.Str(allow_none=True)
    pincode = fields.Str(allow_none=True)
    address = fields.Str(allow_none=True)
    status = fields.Str()
    product = fields.Str(allow_none=True)
    enter_date = fields.Date(allow_none=True)
    notes = fields.Str(allow_none=True)

    # ── Admin-level allocation ───────────────────────
    assigned_to = fields.Nested(_LeadEmployeeSchema, allow_none=True, dump_only=True)
    allocated_at = UTCDateTime(allow_none=True, dump_only=True)
    allocated_by = fields.Nested(_LeadEmployeeSchema, allow_none=True, dump_only=True)

    # ── Manager-level sub-allocation ─────────────────
    # Shows which team member the manager gave this lead to.
    # Admin can see both levels. Employee sees only what concerns them.
    sub_allocated_to = fields.Nested(_LeadEmployeeSchema, allow_none=True, dump_only=True)
    sub_allocated_at = UTCDateTime(allow_none=True, dump_only=True)
    sub_allocated_by = fields.Nested(_LeadEmployeeSchema, allow_none=True, dump_only=True)

    created_by = fields.Nested(_LeadEmployeeSchema, allow_none=True, dump_only=True)
    created_at = UTCDateTime(dump_only=True)
    updated_at = UTCDateTime(dump_only=True)

    tags = fields.List(fields.Nested(_LeadTagSchema), dump_only=True)
    extra = fields.Dict(dump_only=True)

    followup_count = fields.Int(dump_only=True)


# ══════════════════════════════════════════════════════════════
# LEAD CREATE (POST)
# ══════════════════════════════════════════════════════════════
class LeadCreateSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    lead_id = fields.Str(load_default=None, allow_none=True)
    source = fields.Str(load_default='', allow_none=True, validate=validate.Length(max=80))
    company = fields.Str(load_default='', allow_none=True, validate=validate.Length(max=200))
    contact = fields.Str(load_default='', allow_none=True, validate=validate.Length(max=160))
    phone = fields.Str(load_default='', allow_none=True, validate=validate.Length(max=30))
    email = fields.Str(load_default='', allow_none=True, validate=validate.Length(max=160))
    website = fields.Str(load_default='', allow_none=True, validate=validate.Length(max=200))
    city = fields.Str(load_default='', allow_none=True, validate=validate.Length(max=120))
    pincode = fields.Str(load_default='', allow_none=True, validate=validate.Length(max=20))
    address = fields.Str(load_default='', allow_none=True)

    status = fields.Str(load_default='New', allow_none=True, validate=validate.Length(max=40))
    product = fields.Str(load_default='', allow_none=True, validate=validate.Length(max=200))
    enter_date = fields.Date(load_default=None)
    notes = fields.Str(load_default='', allow_none=True, validate=validate.Length(max=2000))

    tag_ids = fields.List(fields.Int(), load_default=[])


# ══════════════════════════════════════════════════════════════
# LEAD UPDATE (PUT)
# ══════════════════════════════════════════════════════════════
class LeadUpdateSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    lead_id = fields.Str(validate=validate.Length(max=30))
    source = fields.Str(validate=validate.Length(max=80))
    company = fields.Str(validate=validate.Length(max=200))
    contact = fields.Str(validate=validate.Length(max=160))
    phone = fields.Str(validate=validate.Length(max=30))
    email = fields.Str(validate=validate.Length(max=160))
    website = fields.Str(validate=validate.Length(max=200))
    city = fields.Str(validate=validate.Length(max=120))
    pincode = fields.Str(validate=validate.Length(max=20))
    address = fields.Str()

    status = fields.Str(validate=validate.Length(max=40))
    product = fields.Str(validate=validate.Length(max=200))
    enter_date = fields.Date(allow_none=True)
    notes = fields.Str(validate=validate.Length(max=2000))

    tag_ids = fields.List(fields.Int())
    edit_reason = fields.Str(validate=validate.Length(max=500))


# ══════════════════════════════════════════════════════════════
# BULK ALLOCATE
# ══════════════════════════════════════════════════════════════
class LeadBulkAllocateSchema(Schema):
    lead_ids = fields.List(fields.Int(), required=True,
                            validate=validate.Length(min=1))
    assigned_to_id = fields.Int(required=True)
    note = fields.Str(load_default='', validate=validate.Length(max=300))


class LeadBulkDeleteSchema(Schema):
    lead_ids = fields.List(fields.Int(), required=True,
                            validate=validate.Length(min=1))


# ══════════════════════════════════════════════════════════════
# ACTIVITY (for lead-detail timeline)
# ══════════════════════════════════════════════════════════════
class ActivitySchema(Schema):
    id = fields.Int(dump_only=True)
    entity_type = fields.Str()
    entity_id = fields.Int()
    action = fields.Str()
    icon = fields.Str(allow_none=True)
    description = fields.Str()
    meta = fields.Dict(allow_none=True)
    actor = fields.Nested(_LeadEmployeeSchema, allow_none=True, dump_only=True)
    created_at = UTCDateTime(dump_only=True)
