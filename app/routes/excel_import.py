"""
Excel Import endpoints.
Frontend sends parsed rows (already read by SheetJS in browser).
  POST /api/import/upload   → validate & preview (dry-run, no DB write)
  POST /api/import/commit   → bulk-create leads + record ImportBatch
  GET  /api/import/history  → list past import batches
  GET  /api/import/<id>     → batch detail
  DELETE /api/import/<id>   → rollback batch (admin only)
"""
import re
from datetime import date, datetime

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Lead, Employee, ImportBatch
from app.utils.decorators import require_permission
from app.utils.responses import success_response, error_response
from app.utils.id_generators import generate_lead_id

excel_import_bp = Blueprint('excel_import', __name__)

# Maps standard DB field → all possible import column keys the admin might use
FIELD_ALIASES = {
    'company': ['company','company_name','firm','organization','business','business_name','firm_name','co_name','account','name_of_company','companyname'],
    'contact': ['contact','contact_person','contact_name','name','person','full_name','client','client_name','owner','proprietor','contact_person_name'],
    'phone':   ['phone','phone_number','mobile','mobile_number','contact_number','cell','telephone','number','mob','ph','mobile_no','phone_no','tel'],
    'email':   ['email','email_address','mail','e_mail','email_id','emailid','email id','e mail','email address','company_email','contact_email'],
    'city':    ['city','location','city_location','area','district','town','tehsil','city_name'],
    'pincode': ['pincode','pin_code','zip','zip_code','postal_code','pin','postal'],
    'address': ['address','full_address','office_address','addr','street','address1'],
    'source':  ['source','lead_source','source_name','how_did_you_know','channel','lead_source_name'],
    'product': [
        'product','product_service','service','interest','product_interest',
        'requirement','product_requirement','service_requirement',
        'product_service_interest','product_service_requirement',
        'services','products','item','items','category',
        'product_name','service_name','requirement_detail',
    ],
    'status':  ['status','lead_status','stage','lead_stage'],
    'notes':   ['notes','remark','remarks','comment','comments','note','description','details','additional_notes'],
    'website': ['website','url','web','website_url','site','web_address','company_website','companywebsite','company_url','firm_website','org_website'],
}


def _resolve(row, db_field):
    """Get value from row for a db_field, trying all aliases. Case-insensitive."""
    aliases = FIELD_ALIASES.get(db_field, [db_field])
    # Build a lowercase key map once
    row_lower = {k.lower().strip().replace(' ', '_').replace('-', '_'): v for k, v in row.items()}
    for alias in aliases:
        val = row_lower.get(alias, '')
        if val and str(val).strip():
            return str(val).strip()
    return ''


def _clean(val, mode='text'):
    """Strip unwanted characters from imported cell values."""
    v = str(val or '').strip()
    if mode == 'phone':
        return re.sub(r'[^0-9]', '', v)[:10]
    if mode == 'pincode':
        return re.sub(r'[^0-9]', '', v)[:6]
    if mode == 'name':
        return re.sub(r'[^a-zA-Z\u0900-\u097F\s.\-\']', '', v).strip()
    # General: strip leading/trailing slashes, backslashes, commas
    v = re.sub(r'^[/\\,\s]+', '', v)
    v = re.sub(r'[/\\,\s]+$', '', v)
    v = re.sub(r'\s{2,}', ' ', v)
    return v.strip()


def _get_emp():
    emp_id = get_jwt_identity()
    return Employee.query.get(emp_id) if emp_id else None


# Secondary-field aliases — phone2, product2 etc.
SECONDARY_ALIASES = {
    'phone2':   ['phone2','mobile2','mobile_number2','contact_number2','alternate_phone',
                 'alternate_mobile','alt_phone','alt_mobile','phone_2','mobile_2',
                 'second_phone','secondary_phone','other_phone','whatsapp'],
    'product2': ['product2','product_service2','service2','interest2','product_interest2',
                 'requirement2','product_requirement2','product_2','service_2',
                 'second_product','additional_product','other_product'],
    'contact2': ['contact2','contact_person2','alternate_contact','alt_contact',
                 'second_contact','contact_2'],
    'email2':   ['email2','email_address2','alternate_email','alt_email','email_2'],
}

# All standard DB field aliases (flat set — used to detect unmapped columns)
_ALL_STANDARD = set()
for _aliases in FIELD_ALIASES.values():
    _ALL_STANDARD.update(_aliases)
for _aliases in SECONDARY_ALIASES.values():
    _ALL_STANDARD.update(_aliases)
_ALL_STANDARD.update(['enter_date','date','lead_date','status','lead_status','stage'])


def _resolve_secondary(row, key):
    """Resolve a secondary field (phone2, product2 etc) from row."""
    aliases = SECONDARY_ALIASES.get(key, [key])
    row_lower = {k.lower().strip().replace(' ','_').replace('-','_'): v for k, v in row.items()}
    for alias in aliases:
        val = row_lower.get(alias, '')
        if val and str(val).strip():
            return str(val).strip()
    return ''


def _build_extra(row_data, primary_phone):
    """
    Build the extra JSON dict:
    - phone2, product2, contact2, email2 from secondary aliases
    - Any remaining unmapped columns that have a value
    """
    extra = {}
    row_lower = {k.lower().strip().replace(' ','_').replace('-','_'): v for k, v in row_data.items()}

    # Secondary named fields
    for sec_key in ('phone2', 'product2', 'contact2', 'email2'):
        val = _resolve_secondary(row_data, sec_key)
        if val:
            if sec_key == 'phone2':
                val = re.sub(r'[^0-9]', '', val)[:10]
            val = _clean(val, 'text')
            if val and val != primary_phone:
                extra[sec_key] = val

    # Catch ALL remaining columns not in standard/secondary aliases
    for orig_key, orig_val in row_data.items():
        if not orig_val or not str(orig_val).strip():
            continue
        norm = orig_key.lower().strip().replace(' ','_').replace('-','_')
        if norm not in _ALL_STANDARD:
            cleaned = _clean(str(orig_val).strip(), 'text')
            if cleaned:
                # Use original column name as label
                extra[orig_key] = cleaned

    return extra


def _build_lead(row_data, emp_id=None):
    status = (_resolve(row_data, 'status') or 'New').strip()
    VALID_STATUSES = ['New','Called','Follow-up','Quoted','Negotiating','Won','Lost']
    if status not in VALID_STATUSES:
        status = 'New'

    enter_date = None
    raw_date = _resolve(row_data, 'enter_date') or ''
    if raw_date:
        for fmt in ('%d-%m-%Y', '%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y'):
            try:
                enter_date = datetime.strptime(str(raw_date).strip(), fmt).date()
                break
            except ValueError:
                pass

    primary_phone = _clean(_resolve(row_data, 'phone'), 'phone')[:10]
    extra = _build_extra(row_data, primary_phone)

    return dict(
        lead_id       = generate_lead_id(),
        company       = _clean(_resolve(row_data, 'company'), 'text')[:200],
        contact       = _clean(_resolve(row_data, 'contact'), 'name')[:160],
        phone         = primary_phone,
        email         = _clean(_resolve(row_data, 'email'), 'text')[:160] or None,
        website       = _clean(_resolve(row_data, 'website'), 'text')[:200] or None,
        city          = _clean(_resolve(row_data, 'city'), 'name')[:120] or None,
        pincode       = _clean(_resolve(row_data, 'pincode'), 'pincode')[:20] or None,
        address       = _clean(_resolve(row_data, 'address'), 'text') or None,
        source        = _clean(_resolve(row_data, 'source'), 'text')[:80] or None,
        product       = _clean(_resolve(row_data, 'product'), 'text')[:200] or None,
        status        = status,
        enter_date    = enter_date or date.today(),
        notes         = _clean(_resolve(row_data, 'notes'), 'text') or None,
        created_by_id = emp_id,
        extra         = extra,
    )


# ═══════════════════════════════════════
# POST /api/import/upload  (dry-run / preview)
# ═══════════════════════════════════════
@excel_import_bp.route('/upload', methods=['POST'])
@require_permission('import_leads')
def upload_preview():
    body = request.get_json() or {}
    rows = body.get('rows', [])
    file_name = body.get('file_name', 'unknown.xlsx')

    if not rows:
        return error_response('No rows provided', 400)

    errors = []
    valid  = []
    for i, row in enumerate(rows[:5000], start=1):
        company = _resolve(row, 'company')
        if not company:
            errors.append({'row': i, 'reason': 'Missing company name'})
        else:
            valid.append(row)

    return success_response(data={
        'file_name':   file_name,
        'total_rows':  len(rows),
        'valid_rows':  len(valid),
        'error_rows':  len(errors),
        'preview':     rows[:5],
        'errors':      errors[:20],
    })


# ═══════════════════════════════════════
# POST /api/import/commit
# ═══════════════════════════════════════
@excel_import_bp.route('/commit', methods=['POST'])
@require_permission('import_leads')
def commit_import():
    emp = _get_emp()
    body = request.get_json() or {}

    file_name     = body.get('file_name', 'import.xlsx')
    rows          = body.get('rows', [])
    field_mapping = body.get('field_mapping', {})
    assignments   = body.get('assignments', [])

    if not rows:
        return error_response('No rows to import', 400)

    assign_map = []
    for a in assignments:
        eid = a.get('employee_id')
        cnt = int(a.get('count') or 0)
        assign_map.extend([eid] * cnt)
    while len(assign_map) < len(rows):
        assign_map.append(None)

    batch = ImportBatch(
        file_name      = file_name,
        total_rows     = len(rows),
        status         = 'processing',
        field_mapping  = field_mapping,
        uploaded_by_id = emp.id if emp else None,
    )
    db.session.add(batch)
    db.session.flush()

    imported  = 0
    skipped   = 0
    error_log = []

    for i, row in enumerate(rows):
        try:
            company = _resolve(row, 'company')
            if not company:
                skipped += 1
                error_log.append({'row': i + 1, 'reason': 'Missing company name'})
                continue

            kwargs = _build_lead(row, emp_id=emp.id if emp else None)

            emp_id_for_lead = assign_map[i] if i < len(assign_map) else None
            if emp_id_for_lead:
                kwargs['assigned_to_id'] = int(emp_id_for_lead)
                kwargs['allocated_at']   = datetime.utcnow()
                kwargs['allocated_by_id'] = emp.id if emp else None

            lead = Lead(**kwargs)
            db.session.add(lead)
            imported += 1

            # Commit in batches of 100 to avoid lock timeout
            if imported % 100 == 0:
                db.session.commit()

        except Exception as ex:
            db.session.rollback()
            skipped += 1
            error_log.append({'row': i + 1, 'reason': str(ex)[:120]})

    batch.imported_rows = imported
    batch.skipped_rows  = skipped
    batch.error_rows    = len(error_log)
    batch.status        = 'completed'
    batch.error_log     = error_log[:100]

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        db.session.add(batch)
        db.session.commit()

    return success_response(
        message=f'{imported} leads imported, {skipped} skipped.',
        data={
            'batch_id':    batch.id,
            'imported':    imported,
            'skipped':     skipped,
            'error_count': len(error_log),
            'errors':      error_log[:10],
        },
        status_code=201,
    )


# ═══════════════════════════════════════
# GET /api/import/history
# ═══════════════════════════════════════
@excel_import_bp.route('/history', methods=['GET'])
@require_permission('import_leads')
def history():
    batches = ImportBatch.query.order_by(ImportBatch.created_at.desc()).limit(50).all()
    return success_response(data=[{
        'id':            b.id,
        'file_name':     b.file_name,
        'total_rows':    b.total_rows,
        'imported_rows': b.imported_rows,
        'skipped_rows':  b.skipped_rows,
        'error_rows':    b.error_rows,
        'status':        b.status,
        'uploaded_by':   b.uploaded_by.name if b.uploaded_by else '—',
        'created_at':    b.created_at.isoformat() if b.created_at else None,
    } for b in batches])


# ═══════════════════════════════════════
# GET /api/import/<id>
# ═══════════════════════════════════════
@excel_import_bp.route('/<int:batch_id>', methods=['GET'])
@require_permission('import_leads')
def batch_detail(batch_id):
    b = ImportBatch.query.get(batch_id)
    if not b:
        return error_response('Batch not found', 404)
    return success_response(data={
        'id':            b.id,
        'file_name':     b.file_name,
        'total_rows':    b.total_rows,
        'imported_rows': b.imported_rows,
        'skipped_rows':  b.skipped_rows,
        'error_rows':    b.error_rows,
        'status':        b.status,
        'field_mapping': b.field_mapping,
        'error_log':     b.error_log or [],
        'uploaded_by':   b.uploaded_by.name if b.uploaded_by else '—',
        'created_at':    b.created_at.isoformat() if b.created_at else None,
    })


# ═══════════════════════════════════════
# DELETE /api/import/<id>  (admin rollback)
# ═══════════════════════════════════════
@excel_import_bp.route('/<int:batch_id>', methods=['DELETE'])
@require_permission('import_leads')
def rollback_batch(batch_id):
    emp = _get_emp()
    is_admin = emp and emp.role and emp.role.access_level == 'full'
    if not is_admin:
        return error_response('Admin only', 403)
    b = ImportBatch.query.get(batch_id)
    if not b:
        return error_response('Batch not found', 404)
    db.session.delete(b)
    db.session.commit()
    return success_response(message='Batch record deleted')
