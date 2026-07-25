"""
Flask application factory.

Usage:
    from app import create_app
    app = create_app()

Also serves the static frontend (HTML/CSS/JS) from the `frontend/` folder
at the project root — so both API and UI live in one project.
"""
import os
from flask import Flask, jsonify, send_from_directory, redirect
from config import get_config
from app.extensions import db, migrate, jwt, ma, cors, mail


# Project root (one level above this file's parent — i.e. /lms_backend/)
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
FRONTEND_DIR = os.path.join(BASE_DIR, 'frontend')


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure a Flask app instance."""
    app = Flask(
        __name__,
        static_folder=FRONTEND_DIR,      # serve frontend/ as static
        static_url_path='',              # serve from root URL
    )
    app.config.from_object(get_config(config_name))

    # ── Initialize extensions ────────────────────────
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    ma.init_app(app)
    mail.init_app(app)
    ma.init_app(app)
    cors.init_app(
        app,
        resources={r'/api/*': {'origins': app.config.get('CORS_ORIGINS', '*')}},
        supports_credentials=True,
    )

    # Make sure models are imported so Flask-Migrate can see them
    from app import models  # noqa: F401

    # ── JWT callbacks ────────────────────────────────
    @jwt.token_in_blocklist_loader
    def _is_token_revoked(_jwt_header, jwt_payload) -> bool:
        """Check if a token's JTI is in the DB blacklist (used on logout)."""
        from app.models import JWTBlacklist
        jti = jwt_payload.get('jti')
        if not jti:
            return False
        return JWTBlacklist.query.filter_by(jti=jti).first() is not None

    @jwt.unauthorized_loader
    def _missing_token_response(reason):
        return jsonify(success=False, message=f'Missing or invalid token: {reason}'), 401

    @jwt.invalid_token_loader
    def _invalid_token_response(reason):
        return jsonify(success=False, message=f'Invalid token: {reason}'), 422

    @jwt.expired_token_loader
    def _expired_token_response(_jwt_header, _jwt_payload):
        return jsonify(success=False, message='Token has expired'), 401

    @jwt.revoked_token_loader
    def _revoked_token_response(_jwt_header, _jwt_payload):
        return jsonify(success=False, message='Token has been revoked'), 401

    # ── Register blueprints (API routes) ─────────────
    from app.routes.auth import auth_bp
    from app.routes.roles import roles_bp
    from app.routes.employees import employees_bp
    from app.routes.masters import masters_bp
    from app.routes.company_profile import company_profile_bp
    from app.routes.import_fields import import_fields_bp
    from app.routes.leads import leads_bp
    from app.routes.followups import followups_bp
    from app.routes.quotations import quotations_bp
    from app.routes.proforma import proforma_bp
    from app.routes.final_invoices import final_invoices_bp
    from app.routes.payments import payments_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.reports import reports_bp
    from app.routes.excel_import import excel_import_bp

    app.register_blueprint(auth_bp,            url_prefix='/api/auth')
    app.register_blueprint(roles_bp,           url_prefix='/api/roles')
    app.register_blueprint(employees_bp,       url_prefix='/api/employees')
    app.register_blueprint(masters_bp,         url_prefix='/api/masters')
    app.register_blueprint(company_profile_bp, url_prefix='/api/company')
    app.register_blueprint(import_fields_bp,   url_prefix='/api/import-fields')
    app.register_blueprint(leads_bp,           url_prefix='/api/leads')
    app.register_blueprint(followups_bp,       url_prefix='/api/followups')
    app.register_blueprint(quotations_bp,      url_prefix='/api/quotations')
    app.register_blueprint(proforma_bp,        url_prefix='/api/proforma')
    app.register_blueprint(final_invoices_bp,  url_prefix='/api/invoices')
    app.register_blueprint(payments_bp,        url_prefix='/api/payments')
    app.register_blueprint(dashboard_bp,       url_prefix='/api/dashboard')
    app.register_blueprint(reports_bp,         url_prefix='/api/reports')
    app.register_blueprint(excel_import_bp,    url_prefix='/api/import')

    # ── Health check API ─────────────────────────────
    @app.route('/api/health', methods=['GET'])
    def health_check():
        return jsonify(
            success=True,
            message='LMS Backend is running 🚀',
            version='0.4.0',
            phase='Phase 4 — Dashboard, Reports, Excel Import (live data)',
        )

    # ── Frontend routes ──────────────────────────────
    @app.route('/')
    def _root():
        return redirect('/pages/index.html')

    @app.route('/pages/<path:filename>')
    def _serve_page(filename):
        return send_from_directory(os.path.join(FRONTEND_DIR, 'pages'), filename)

    @app.route('/css/<path:filename>')
    def _serve_css(filename):
        return send_from_directory(os.path.join(FRONTEND_DIR, 'css'), filename)

    @app.route('/js/<path:filename>')
    def _serve_js(filename):
        return send_from_directory(os.path.join(FRONTEND_DIR, 'js'), filename)

    # ── Global error handlers ────────────────────────
    @app.errorhandler(404)
    def _not_found(_e):
        return jsonify(success=False, message='Resource not found'), 404

    @app.errorhandler(405)
    def _method_not_allowed(_e):
        return jsonify(success=False, message='Method not allowed for this endpoint'), 405

    @app.errorhandler(500)
    def _server_error(_e):
        return jsonify(success=False, message='Internal server error'), 500

    # ── Auto-migrate new columns safely ─────────────────
    from sqlalchemy import text
    with app.app_context():
        try:
            with db.engine.connect() as conn:
                conn.execute(text('ALTER TABLE employees ADD COLUMN manager_id INTEGER REFERENCES employees(id)'))
                conn.commit()
        except Exception:
            pass  # Column already exists — ignore

    return app
