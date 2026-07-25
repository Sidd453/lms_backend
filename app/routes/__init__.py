"""
Flask blueprints (REST API routes) for the LMS backend.

Each file here defines a Blueprint for one logical area of the app,
matching the frontend pages:

  auth.py              → /api/auth/*        (login, logout, refresh, forgot-password, OTP)
  roles.py             → /api/roles/*       (Settings → Role Management)
  employees.py         → /api/employees/*   (Employees page)
  import_fields.py     → /api/import-fields (Settings → Import Lead Fields)
  masters.py           → /api/masters/*     (statuses, sources, products, tags)
  company_profile.py   → /api/company       (Settings → Company Profile)
  leads.py             → /api/leads/*       (All Leads / Add Lead / Detail / Edit)
  followups.py         → /api/followups/*   (Follow-up forms)
  quotations.py        → /api/quotations/*
  proforma.py          → /api/proforma/*
  final_invoices.py    → /api/invoices/*
  payments.py          → /api/payments/*
  excel_import.py      → /api/import/*      (Excel upload + mapping)
  dashboard.py         → /api/dashboard/*   (stats)
  reports.py           → /api/reports/*

Phase 2 onwards — these files will be populated with actual endpoints.
"""
