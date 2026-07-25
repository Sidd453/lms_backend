"""
Marshmallow schemas for master data (Settings page):
  - LeadStatus, LeadSource, Product, Tag, CompanyProfile
"""
from marshmallow import Schema, fields, validate


# ──────────────────────── LEAD STATUS ──────────────────────
class LeadStatusSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True, validate=validate.Length(min=1, max=80))
    color = fields.Str(load_default='#3B82F6', validate=validate.Length(max=20))
    sort_order = fields.Int(load_default=0)
    created_at = fields.DateTime(dump_only=True)


# ──────────────────────── LEAD SOURCE ──────────────────────
class LeadSourceSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True, validate=validate.Length(min=1, max=80))
    sort_order = fields.Int(load_default=0)
    created_at = fields.DateTime(dump_only=True)


# ──────────────────────── PRODUCT ──────────────────────────
class ProductSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True, validate=validate.Length(min=1, max=160))
    description = fields.Str(allow_none=True, load_default=None)
    unit_price = fields.Decimal(as_string=True, load_default=0)
    gst_percent = fields.Decimal(as_string=True, load_default=18)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)


# ──────────────────────── TAG ──────────────────────────────
class TagSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True, validate=validate.Length(min=1, max=80))
    emoji = fields.Str(allow_none=True, load_default=None,
                       validate=validate.Length(max=10))
    bg_color = fields.Str(load_default='#F1F5F9', validate=validate.Length(max=20))
    text_color = fields.Str(load_default='#475569', validate=validate.Length(max=20))
    created_at = fields.DateTime(dump_only=True)


# ──────────────────────── COMPANY PROFILE ──────────────────
class CompanyProfileSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True, validate=validate.Length(min=1, max=200))
    gst_number = fields.Str(allow_none=True, load_default=None,
                            validate=validate.Length(max=30))
    phone = fields.Str(allow_none=True, load_default=None,
                       validate=validate.Length(max=30))
    email = fields.Str(allow_none=True, load_default=None,
                       validate=validate.Length(max=160))
    address = fields.Str(allow_none=True, load_default=None)
    bank_name = fields.Str(allow_none=True, load_default=None,
                           validate=validate.Length(max=120))
    account_number = fields.Str(allow_none=True, load_default=None,
                                validate=validate.Length(max=50))
    ifsc_code = fields.Str(allow_none=True, load_default=None,
                           validate=validate.Length(max=20))
    account_holder = fields.Str(allow_none=True, load_default=None,
                                validate=validate.Length(max=120))
    updated_at = fields.DateTime(dump_only=True)
