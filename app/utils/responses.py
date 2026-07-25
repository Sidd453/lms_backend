"""
Standardised JSON response helpers so every API endpoint returns a
consistent shape that the frontend can easily handle.

Success shape:
    { "success": true, "message": "...", "data": ... }

Error shape:
    { "success": false, "message": "...", "errors": {...} }
"""
from flask import jsonify


def success_response(data=None, message='OK', status_code=200, meta=None):
    """Return a successful JSON response."""
    body = {'success': True, 'message': message}
    if data is not None:
        body['data'] = data
    if meta is not None:
        body['meta'] = meta
    return jsonify(body), status_code



def error_response(message='Something went wrong', status_code=400, errors=None):
    """Return an error JSON response."""
    body = {'success': False, 'message': message}
    if errors is not None:
        body['errors'] = errors
    return jsonify(body), status_code
