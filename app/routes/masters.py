"""
Master data endpoints — Lead Statuses, Lead Sources, Products, Tags.
Frontend page: settings.html

Endpoints:
  # Lead Statuses
  GET/POST        /api/masters/statuses
  PUT/DELETE      /api/masters/statuses/<id>

  # Lead Sources
  GET/POST        /api/masters/sources
  PUT/DELETE      /api/masters/sources/<id>

  # Products / Services
  GET/POST        /api/masters/products
  PUT/DELETE      /api/masters/products/<id>

  # Tags
  GET/POST        /api/masters/tags
  PUT/DELETE      /api/masters/tags/<id>
"""
from flask import Blueprint, request
from marshmallow import ValidationError

from app.extensions import db
from app.models import LeadStatus, LeadSource, Product, Tag
from app.schemas.masters_schema import (
    LeadStatusSchema, LeadSourceSchema, ProductSchema, TagSchema,
)
from flask_jwt_extended import jwt_required
from app.utils.decorators import admin_required, require_permission
from app.utils.responses import success_response, error_response


masters_bp = Blueprint('masters', __name__)


# ══════════════════════════════════════════════════════════════
# LEAD STATUSES
# ══════════════════════════════════════════════════════════════
@masters_bp.route('/statuses', methods=['GET'])
@jwt_required()
def list_statuses():
    rows = LeadStatus.query.order_by(LeadStatus.sort_order, LeadStatus.id).all()
    return success_response(data=LeadStatusSchema(many=True).dump(rows))


@masters_bp.route('/statuses', methods=['POST'])
@admin_required
def create_status():
    try:
        data = LeadStatusSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    if LeadStatus.query.filter_by(name=data['name']).first():
        return error_response(f'Status "{data["name"]}" already exists.', 409)

    row = LeadStatus(
        name=data['name'],
        color=data.get('color') or '#3B82F6',
        sort_order=data.get('sort_order', 0),
    )
    db.session.add(row)
    db.session.commit()
    return success_response(
        data=LeadStatusSchema().dump(row),
        message=f'Status "{row.name}" added',
        status_code=201,
    )


@masters_bp.route('/statuses/<int:row_id>', methods=['PUT'])
@admin_required
def update_status(row_id):
    row = LeadStatus.query.get(row_id)
    if not row:
        return error_response('Status not found', 404)

    try:
        data = LeadStatusSchema(partial=True).load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    if 'name' in data and data['name'] != row.name:
        if LeadStatus.query.filter(
            LeadStatus.name == data['name'], LeadStatus.id != row.id
        ).first():
            return error_response(f'Status "{data["name"]}" already exists.', 409)
        row.name = data['name']
    if 'color' in data:
        row.color = data['color']
    if 'sort_order' in data:
        row.sort_order = data['sort_order']

    db.session.commit()
    return success_response(
        data=LeadStatusSchema().dump(row),
        message=f'Status "{row.name}" updated',
    )


@masters_bp.route('/statuses/<int:row_id>', methods=['DELETE'])
@admin_required
def delete_status(row_id):
    row = LeadStatus.query.get(row_id)
    if not row:
        return error_response('Status not found', 404)
    name = row.name
    db.session.delete(row)
    db.session.commit()
    return success_response(message=f'Status "{name}" deleted')


# ══════════════════════════════════════════════════════════════
# LEAD SOURCES
# ══════════════════════════════════════════════════════════════
@masters_bp.route('/sources', methods=['GET'])
@jwt_required()
def list_sources():
    rows = LeadSource.query.order_by(LeadSource.sort_order, LeadSource.id).all()
    return success_response(data=LeadSourceSchema(many=True).dump(rows))


@masters_bp.route('/sources', methods=['POST'])
@admin_required
def create_source():
    try:
        data = LeadSourceSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    if LeadSource.query.filter_by(name=data['name']).first():
        return error_response(f'Source "{data["name"]}" already exists.', 409)

    row = LeadSource(name=data['name'], sort_order=data.get('sort_order', 0))
    db.session.add(row)
    db.session.commit()
    return success_response(
        data=LeadSourceSchema().dump(row),
        message=f'Source "{row.name}" added',
        status_code=201,
    )


@masters_bp.route('/sources/<int:row_id>', methods=['PUT'])
@admin_required
def update_source(row_id):
    row = LeadSource.query.get(row_id)
    if not row:
        return error_response('Source not found', 404)

    try:
        data = LeadSourceSchema(partial=True).load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    if 'name' in data and data['name'] != row.name:
        if LeadSource.query.filter(
            LeadSource.name == data['name'], LeadSource.id != row.id
        ).first():
            return error_response(f'Source "{data["name"]}" already exists.', 409)
        row.name = data['name']
    if 'sort_order' in data:
        row.sort_order = data['sort_order']

    db.session.commit()
    return success_response(
        data=LeadSourceSchema().dump(row),
        message=f'Source "{row.name}" updated',
    )


@masters_bp.route('/sources/<int:row_id>', methods=['DELETE'])
@admin_required
def delete_source(row_id):
    row = LeadSource.query.get(row_id)
    if not row:
        return error_response('Source not found', 404)
    name = row.name
    db.session.delete(row)
    db.session.commit()
    return success_response(message=f'Source "{name}" deleted')


# ══════════════════════════════════════════════════════════════
# PRODUCTS / SERVICES
# ══════════════════════════════════════════════════════════════
@masters_bp.route('/products', methods=['GET'])
@jwt_required()
def list_products():
    rows = Product.query.order_by(Product.id).all()
    return success_response(data=ProductSchema(many=True).dump(rows))


@masters_bp.route('/products', methods=['POST'])
@admin_required
def create_product():
    try:
        data = ProductSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    row = Product(
        name=data['name'],
        description=data.get('description'),
        unit_price=data.get('unit_price') or 0,
        gst_percent=data.get('gst_percent') or 18,
    )
    db.session.add(row)
    db.session.commit()
    return success_response(
        data=ProductSchema().dump(row),
        message=f'Product "{row.name}" added',
        status_code=201,
    )


@masters_bp.route('/products/<int:row_id>', methods=['PUT'])
@admin_required
def update_product(row_id):
    row = Product.query.get(row_id)
    if not row:
        return error_response('Product not found', 404)

    try:
        data = ProductSchema(partial=True).load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    if 'name' in data:
        row.name = data['name']
    if 'description' in data:
        row.description = data['description']
    if 'unit_price' in data:
        row.unit_price = data['unit_price']
    if 'gst_percent' in data:
        row.gst_percent = data['gst_percent']

    db.session.commit()
    return success_response(
        data=ProductSchema().dump(row),
        message=f'Product "{row.name}" updated',
    )


@masters_bp.route('/products/<int:row_id>', methods=['DELETE'])
@admin_required
def delete_product(row_id):
    row = Product.query.get(row_id)
    if not row:
        return error_response('Product not found', 404)
    name = row.name
    db.session.delete(row)
    db.session.commit()
    return success_response(message=f'Product "{name}" deleted')


# ══════════════════════════════════════════════════════════════
# TAGS
# ══════════════════════════════════════════════════════════════
@masters_bp.route('/tags', methods=['GET'])
@jwt_required()
def list_tags():
    rows = Tag.query.order_by(Tag.id).all()
    return success_response(data=TagSchema(many=True).dump(rows))


@masters_bp.route('/tags', methods=['POST'])
@admin_required
def create_tag():
    try:
        data = TagSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    if Tag.query.filter_by(name=data['name']).first():
        return error_response(f'Tag "{data["name"]}" already exists.', 409)

    row = Tag(
        name=data['name'],
        emoji=data.get('emoji'),
        bg_color=data.get('bg_color') or '#F1F5F9',
        text_color=data.get('text_color') or '#475569',
    )
    db.session.add(row)
    db.session.commit()
    return success_response(
        data=TagSchema().dump(row),
        message=f'Tag "{row.name}" added',
        status_code=201,
    )


@masters_bp.route('/tags/<int:row_id>', methods=['PUT'])
@admin_required
def update_tag(row_id):
    row = Tag.query.get(row_id)
    if not row:
        return error_response('Tag not found', 404)

    try:
        data = TagSchema(partial=True).load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    if 'name' in data and data['name'] != row.name:
        if Tag.query.filter(Tag.name == data['name'], Tag.id != row.id).first():
            return error_response(f'Tag "{data["name"]}" already exists.', 409)
        row.name = data['name']
    if 'emoji' in data:
        row.emoji = data['emoji']
    if 'bg_color' in data:
        row.bg_color = data['bg_color']
    if 'text_color' in data:
        row.text_color = data['text_color']

    db.session.commit()
    return success_response(
        data=TagSchema().dump(row),
        message=f'Tag "{row.name}" updated',
    )


@masters_bp.route('/tags/<int:row_id>', methods=['DELETE'])
@admin_required
def delete_tag(row_id):
    row = Tag.query.get(row_id)
    if not row:
        return error_response('Tag not found', 404)
    name = row.name
    db.session.delete(row)
    db.session.commit()
    return success_response(message=f'Tag "{name}" deleted')
