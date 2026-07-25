-- ═══════════════════════════════════════════════════════════════════
-- LMS CRM — Phase 3 (Settings) SQL migration
--
-- Safe to run multiple times: every statement uses IF NOT EXISTS
-- and every ALTER is guarded against re-running.
--
-- Run this AFTER running:
--     python -m flask db upgrade     (creates Phase-1/2 tables via Alembic)
--   OR, if you're managing the schema by hand, this script is self-contained
--   and can be used standalone — each CREATE is idempotent.
--
-- Target: MySQL 8+ with utf8mb4.
-- ═══════════════════════════════════════════════════════════════════

-- Pick your DB (adjust if your DB name differs)
-- USE lms_crm;

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 1;


-- ──────────────────────── ROLES ─────────────────────────────────
CREATE TABLE IF NOT EXISTS roles (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(80)  NOT NULL UNIQUE,
  access_level  VARCHAR(20)  NOT NULL DEFAULT 'employee',
  locked        TINYINT(1)   NOT NULL DEFAULT 0,
  permissions   JSON         NOT NULL,
  created_at    DATETIME     DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME     DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ──────────────────────── EMPLOYEES ─────────────────────────────
CREATE TABLE IF NOT EXISTS employees (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  uid            VARCHAR(30)  NOT NULL UNIQUE,
  name           VARCHAR(120) NOT NULL,
  email          VARCHAR(160) NOT NULL UNIQUE,
  phone          VARCHAR(20)  NULL,
  password_hash  VARCHAR(255) NOT NULL,
  role_id        INT          NOT NULL,
  status         VARCHAR(20)  NOT NULL DEFAULT 'Active',
  joined_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  created_at     DATETIME     DEFAULT CURRENT_TIMESTAMP,
  updated_at     DATETIME     DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_emp_uid   (uid),
  INDEX idx_emp_email (email),
  CONSTRAINT fk_emp_role FOREIGN KEY (role_id) REFERENCES roles(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ──────────────────────── LEAD STATUSES (Settings tab) ──────────
CREATE TABLE IF NOT EXISTS lead_statuses (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  name        VARCHAR(80) NOT NULL UNIQUE,
  color       VARCHAR(20) DEFAULT '#3B82F6',
  sort_order  INT         DEFAULT 0,
  created_at  DATETIME    DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ──────────────────────── LEAD SOURCES (Settings tab) ───────────
CREATE TABLE IF NOT EXISTS lead_sources (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  name        VARCHAR(80) NOT NULL UNIQUE,
  sort_order  INT         DEFAULT 0,
  created_at  DATETIME    DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ──────────────────────── PRODUCTS (Settings tab) ───────────────
CREATE TABLE IF NOT EXISTS products (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  name         VARCHAR(160)  NOT NULL,
  description  TEXT          NULL,
  unit_price   DECIMAL(12,2) DEFAULT 0,
  gst_percent  DECIMAL(5,2)  DEFAULT 18,
  created_at   DATETIME      DEFAULT CURRENT_TIMESTAMP,
  updated_at   DATETIME      DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ──────────────────────── TAGS (Settings tab) ───────────────────
CREATE TABLE IF NOT EXISTS tags (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  name        VARCHAR(80) NOT NULL UNIQUE,
  emoji       VARCHAR(10) NULL,
  bg_color    VARCHAR(20) DEFAULT '#F1F5F9',
  text_color  VARCHAR(20) DEFAULT '#475569',
  created_at  DATETIME    DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ──────────────────────── COMPANY PROFILE (Settings tab) ────────
-- Singleton: only ever one row, but we still use an AUTO_INCREMENT PK.
CREATE TABLE IF NOT EXISTS company_profile (
  id              INT AUTO_INCREMENT PRIMARY KEY,
  name            VARCHAR(200)  NOT NULL DEFAULT 'My Company Pvt Ltd',
  gst_number      VARCHAR(30)   NULL,
  phone           VARCHAR(30)   NULL,
  email           VARCHAR(160)  NULL,
  address         TEXT          NULL,
  bank_name       VARCHAR(120)  NULL,
  account_number  VARCHAR(50)   NULL,
  ifsc_code       VARCHAR(20)   NULL,
  account_holder  VARCHAR(120)  NULL,
  updated_at      DATETIME      DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ──────────────────────── IMPORT LEAD FIELDS (Settings tab) ─────
CREATE TABLE IF NOT EXISTS import_fields (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  `key`       VARCHAR(80)  NOT NULL UNIQUE,
  label       VARCHAR(120) NOT NULL,
  required    TINYINT(1)   NOT NULL DEFAULT 0,
  sort_order  INT          NOT NULL DEFAULT 0,
  created_at  DATETIME     DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ──────────────────────── JWT BLACKLIST (for logout) ────────────
CREATE TABLE IF NOT EXISTS jwt_blacklist (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  jti          VARCHAR(120) NOT NULL UNIQUE,
  token_type   VARCHAR(10)  NOT NULL,
  employee_id  INT          NULL,
  revoked_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  expires_at   DATETIME     NOT NULL,
  INDEX idx_blk_jti     (jti),
  INDEX idx_blk_emp     (employee_id),
  INDEX idx_blk_expires (expires_at),
  CONSTRAINT fk_blk_emp FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ──────────────────────── PASSWORD RESET OTPs ───────────────────
CREATE TABLE IF NOT EXISTS password_reset_otps (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  employee_id  INT          NOT NULL,
  email        VARCHAR(160) NOT NULL,
  otp_hash     VARCHAR(255) NOT NULL,
  expires_at   DATETIME     NOT NULL,
  used         TINYINT(1)   NOT NULL DEFAULT 0,
  used_at      DATETIME     NULL,
  ip_address   VARCHAR(45)  NULL,
  created_at   DATETIME     DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_otp_emp     (employee_id),
  INDEX idx_otp_email   (email),
  INDEX idx_otp_expires (expires_at),
  CONSTRAINT fk_otp_emp FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ═══════════════════════════════════════════════════════════════════
-- SEED — built-in Admin role (required so create_admin.py can run).
-- Only inserted if the roles table is currently empty.
-- ═══════════════════════════════════════════════════════════════════
INSERT INTO roles (name, access_level, locked, permissions)
SELECT 'Admin', 'full', 1, JSON_OBJECT(
  'dashboard',         true,
  'all_leads',         true,
  'add_lead',          true,
  'followups',         true,
  'quotations',        true,
  'proforma_invoices', true,
  'final_invoices',    true,
  'import_leads',      true,
  'reports',           true,
  'employees',         true,
  'settings',          true
)
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE name = 'Admin');


-- ═══════════════════════════════════════════════════════════════════
-- SEED — company_profile singleton (required so the Settings page
-- has a row to edit on first run; otherwise backend auto-creates on GET).
-- ═══════════════════════════════════════════════════════════════════
INSERT INTO company_profile (name)
SELECT 'My Company Pvt Ltd'
WHERE NOT EXISTS (SELECT 1 FROM company_profile);


-- Done.
-- Settings tables: roles, employees, lead_statuses, lead_sources,
-- products, tags, company_profile, import_fields
-- Plus support tables: jwt_blacklist, password_reset_otps
-- ═══════════════════════════════════════════════════════════════════
