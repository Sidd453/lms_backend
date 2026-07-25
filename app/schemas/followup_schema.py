"""
Marshmallow schemas for the Followup model.
"""
from marshmallow import Schema, fields, validate, validates_schema, ValidationError, EXCLUDE
 
 
# ══════════════════════════════════════════════════════════════
# Custom UTC datetime (same logic as lead_schema)
# ══════════════════════════════════════════════════════════════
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
 
 
# ══════════════════════════════════════════════════════════════
# Nested helpers
# ══════════════════════════════════════════════════════════════
class _FuTagSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str()
    emoji = fields.Str()
    bg_color = fields.Str()
    text_color = fields.Str()
 
 
class _FuEmployeeSchema(Schema):
    id = fields.Int(dump_only=True)
    uid = fields.Str()
    name = fields.Str()
    email = fields.Str()
 
 
class _FuLeadSchema(Schema):
    """Minimal lead info shown in follow-up list."""
    id = fields.Int(dump_only=True)
    lead_id = fields.Str()
    company = fields.Str()
    contact = fields.Str()
    phone = fields.Str()
    email = fields.Str(allow_none=True)
    status = fields.Str()
    assigned_to = fields.Nested(_FuEmployeeSchema, allow_none=True, dump_only=True)
 
 
# ══════════════════════════════════════════════════════════════
# FOLLOWUP DUMP (GET)
# ══════════════════════════════════════════════════════════════
class FollowupSchema(Schema):
    id = fields.Int(dump_only=True)
    lead_id = fields.Int()                              # DB id of lead
    date = fields.Date()
    time = fields.Time(allow_none=True)
    status = fields.Str()
    notes = fields.Str()
    next_date = fields.Date(allow_none=True)
    next_time = fields.Time(allow_none=True)
 
    # Nested details
    lead = fields.Nested(_FuLeadSchema, dump_only=True)
    tags = fields.List(fields.Nested(_FuTagSchema), dump_only=True)
    created_by = fields.Nested(_FuEmployeeSchema, allow_none=True, dump_only=True)
 
    created_at = UTCDateTime(dump_only=True)
    updated_at = UTCDateTime(dump_only=True)
 
    # Derived
    is_overdue = fields.Bool(dump_only=True)
    num = fields.Int(dump_only=True)  # sequential number within this lead
 
 
# ══════════════════════════════════════════════════════════════
# FOLLOWUP CREATE (POST)
# ══════════════════════════════════════════════════════════════
class FollowupCreateSchema(Schema):
    class Meta:
        unknown = EXCLUDE
 
    lead_id = fields.Int(required=True)
    date = fields.Date(load_default=None)        # auto = today if None
    time = fields.Time(load_default=None)
    status = fields.Str(required=True, validate=validate.Length(min=1, max=80))
    notes = fields.Str(load_default='', validate=validate.Length(max=2000))
    next_date = fields.Date(load_default=None)
    next_time = fields.Time(load_default=None)
    tag_ids = fields.List(fields.Int(), load_default=[])
    # Accept tag labels too ("🔥 Hot Lead") and match by name
    tag_labels = fields.List(fields.Str(), load_default=[])
 
 
 
 
# ══════════════════════════════════════════════════════════════
# FOLLOWUP UPDATE (PUT)
# ══════════════════════════════════════════════════════════════
class FollowupUpdateSchema(Schema):
    class Meta:
        unknown = EXCLUDE
 
    date = fields.Date()
    time = fields.Time(allow_none=True)
    status = fields.Str(validate=validate.Length(min=1, max=80))
    notes = fields.Str(validate=validate.Length(min=1, max=2000))
    next_date = fields.Date(allow_none=True)
    next_time = fields.Time(allow_none=True)
    tag_ids = fields.List(fields.Int())
    tag_labels = fields.List(fields.Str())
 