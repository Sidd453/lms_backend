"""
Master data models (managed from Settings page tabs):
  - LeadStatus    (Settings → Lead Statuses)
  - LeadSource    (Settings → Lead Sources)
  - Product       (Settings → Products / Services)
  - Tag           (Settings → Tags)
  - CompanyProfile (Settings → Company Profile — singleton)
"""
from datetime import datetime
from app.extensions import db


class LeadStatus(db.Model):
    __tablename__ = 'lead_statuses'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    color = db.Column(db.String(20), default='#3B82F6')   # hex color
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<LeadStatus {self.name}>'


class LeadSource(db.Model):
    __tablename__ = 'lead_sources'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<LeadSource {self.name}>'


class Product(db.Model):
    __tablename__ = 'products'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=True)
    unit_price = db.Column(db.Numeric(12, 2), default=0)
    gst_percent = db.Column(db.Numeric(5, 2), default=18)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<Product {self.name} ₹{self.unit_price}>'


class Tag(db.Model):
    """
    Tags used on leads + follow-ups (Settings → Tags).
    `emoji` is a single display emoji; `bg_color` + `text_color` define the chip colors.
    """
    __tablename__ = 'tags'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    emoji = db.Column(db.String(10), nullable=True)
    bg_color = db.Column(db.String(20), default='#F1F5F9')
    text_color = db.Column(db.String(20), default='#475569')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Tag {self.emoji or ""} {self.name}>'


class CompanyProfile(db.Model):
    """
    Singleton — there's only one company profile per deployment.
    Matches Settings → Company Profile tab.
    """
    __tablename__ = 'company_profile'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False, default='My Company Pvt Ltd')
    gst_number = db.Column(db.String(30), nullable=True)
    phone = db.Column(db.String(30), nullable=True)
    email = db.Column(db.String(160), nullable=True)
    address = db.Column(db.Text, nullable=True)

    bank_name = db.Column(db.String(120), nullable=True)
    account_number = db.Column(db.String(50), nullable=True)
    ifsc_code = db.Column(db.String(20), nullable=True)
    account_holder = db.Column(db.String(120), nullable=True)

    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<CompanyProfile {self.name}>'
