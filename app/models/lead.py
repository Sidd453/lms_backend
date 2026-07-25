"""
Lead and Follow-up models.
"""
from datetime import datetime
from app.extensions import db


# ── Association table: Lead ↔ Tag (many-to-many) ───────
lead_tags = db.Table(
    'lead_tags',
    db.Column('lead_id', db.Integer, db.ForeignKey('leads.id', ondelete='CASCADE'), primary_key=True),
    db.Column('tag_id',  db.Integer, db.ForeignKey('tags.id',  ondelete='CASCADE'), primary_key=True),
)

# ── Association table: Followup ↔ Tag ──────────────────
followup_tags = db.Table(
    'followup_tags',
    db.Column('followup_id', db.Integer, db.ForeignKey('followups.id', ondelete='CASCADE'), primary_key=True),
    db.Column('tag_id',      db.Integer, db.ForeignKey('tags.id',      ondelete='CASCADE'), primary_key=True),
)


class Lead(db.Model):
    """
    Mirrors all fields from the "Add New Lead" form.
    `lead_id` is the human-readable ID (LD-2026-0011).

    Allocation has TWO levels:
      1. Admin-level  : assigned_to_id     — set by admin (permanent owner)
      2. Manager-level: sub_allocated_to_id — set by manager distributing to
                        their team member. Does NOT change assigned_to_id,
                        so admin's allocation count never decreases.
    """
    __tablename__ = 'leads'

    id = db.Column(db.Integer, primary_key=True)
    lead_id = db.Column(db.String(30), unique=True, nullable=False, index=True)

    # ── Basic info ────────────────────────────────────
    source = db.Column(db.String(80), nullable=True)
    company = db.Column(db.String(200), nullable=False)
    contact = db.Column(db.String(160), nullable=False)
    phone = db.Column(db.String(30), nullable=False, index=True)
    email = db.Column(db.String(160), nullable=True)
    website = db.Column(db.String(200), nullable=True)
    city = db.Column(db.String(120), nullable=True)
    pincode = db.Column(db.String(20), nullable=True)
    address = db.Column(db.Text, nullable=True)

    # ── Classification ───────────────────────────────
    status = db.Column(db.String(40), default='New', nullable=False)
    product = db.Column(db.String(200), nullable=True)
    enter_date = db.Column(db.Date, nullable=True)
    notes = db.Column(db.Text, nullable=True)

    # ── Admin-level Allocation ───────────────────────
    # Set ONLY by admin. Permanent owner of the lead.
    # Manager's lead count = leads where assigned_to_id == manager.id
    # This NEVER changes when manager sub-allocates to team.
    assigned_to_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    assigned_to = db.relationship('Employee', foreign_keys=[assigned_to_id])
    allocated_at = db.Column(db.DateTime, nullable=True)
    allocated_by_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    allocated_by = db.relationship('Employee', foreign_keys=[allocated_by_id])

    # ── Manager-level Sub-Allocation ─────────────────
    # Set by manager when distributing their leads to a team member.
    # assigned_to_id stays unchanged → manager count stays intact.
    # Employee sees this lead in "My Leads" via sub_allocated_to_id.
    sub_allocated_to_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    sub_allocated_to = db.relationship('Employee', foreign_keys=[sub_allocated_to_id])
    sub_allocated_at = db.Column(db.DateTime, nullable=True)
    sub_allocated_by_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    sub_allocated_by = db.relationship('Employee', foreign_keys=[sub_allocated_by_id])

    # ── Audit ────────────────────────────────────────
    created_by_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    created_by = db.relationship('Employee', foreign_keys=[created_by_id])
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    extra = db.Column(db.JSON, nullable=False, default=dict)

    # ── Relationships ────────────────────────────────
    tags = db.relationship('Tag', secondary=lead_tags, lazy='select',
                            backref=db.backref('leads', lazy='dynamic'))
    followups = db.relationship('Followup', back_populates='lead',
                                 cascade='all, delete-orphan', lazy='dynamic')

    def __repr__(self):
        return f'<Lead {self.lead_id} {self.company}>'


class Followup(db.Model):
    """
    A single follow-up event logged against a lead.
    """
    __tablename__ = 'followups'

    id = db.Column(db.Integer, primary_key=True)

    lead_id = db.Column(db.Integer, db.ForeignKey('leads.id', ondelete='CASCADE'), nullable=False)
    lead = db.relationship('Lead', back_populates='followups')

    date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    time = db.Column(db.Time, nullable=True)

    status = db.Column(db.String(80), nullable=False)
    notes = db.Column(db.Text, nullable=False)

    next_date = db.Column(db.Date, nullable=True)
    next_time = db.Column(db.Time, nullable=True)

    created_by_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    created_by = db.relationship('Employee', foreign_keys=[created_by_id])
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tags = db.relationship('Tag', secondary=followup_tags, lazy='select',
                            backref=db.backref('followups', lazy='dynamic'))

    def __repr__(self):
        return f'<Followup lead={self.lead_id} date={self.date}>'
