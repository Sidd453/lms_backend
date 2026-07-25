"""
Entry point for running the Flask development server.

Run with:
    python run.py
or:
    flask run
"""
from app import create_app
from app.extensions import db
from app.models import (
    Role, Employee, ImportField,
    LeadStatus, LeadSource, Product, Tag, CompanyProfile,
    Lead, Followup,
    Quotation, ProformaInvoice, FinalInvoice, Payment,
    PasswordResetOTP, Activity, ImportBatch, JWTBlacklist,
)

app = create_app()


@app.shell_context_processor
def _make_shell_context():
    """Objects auto-imported when you run `flask shell`."""
    return {
        'db': db,
        # Users
        'Role': Role, 'Employee': Employee, 'ImportField': ImportField,
        # Masters
        'LeadStatus': LeadStatus, 'LeadSource': LeadSource,
        'Product': Product, 'Tag': Tag, 'CompanyProfile': CompanyProfile,
        # Leads
        'Lead': Lead, 'Followup': Followup,
        # Sales
        'Quotation': Quotation, 'ProformaInvoice': ProformaInvoice,
        'FinalInvoice': FinalInvoice, 'Payment': Payment,
        # System
        'PasswordResetOTP': PasswordResetOTP, 'Activity': Activity,
        'ImportBatch': ImportBatch, 'JWTBlacklist': JWTBlacklist,
    }


if __name__ == '__main__':
   app.run(host='0.0.0.0', port=5001, debug=True)
