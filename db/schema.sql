-- =============================================================================
-- SLS Food Testing Lab — Database Schema
-- Customer Test Request system
-- =============================================================================
-- Permanent customer master + per-request intake records.
-- GST number is the unique business key when provided (optional).
-- =============================================================================

-- ---------------------------------------------------------------------------
-- customers  (PERMANENT master data)
-- ---------------------------------------------------------------------------
-- Holds identity details that are reused across many test requests.
-- Upserted by gst_number when a form is submitted.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS customers (
    id              SERIAL PRIMARY KEY,
    customer_name   TEXT        NOT NULL,          -- Company / customer name
    address         TEXT,                          -- Full postal address
    contact_person  TEXT,                          -- Name of contact person
    contact_number  TEXT,                          -- Phone / mobile
    email           TEXT,                          -- Email ID
    gst_number      TEXT,                          -- GSTIN — unique when set (active rows)
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_customers_gst_active
    ON customers (gst_number)
    WHERE is_active = TRUE AND gst_number IS NOT NULL;

-- Fast lookup by GST or partial name search
CREATE INDEX IF NOT EXISTS idx_customers_gst
    ON customers (gst_number);

CREATE INDEX IF NOT EXISTS idx_customers_name
    ON customers (customer_name);

-- Up to 5 contact persons per customer (name + email each)
CREATE TABLE IF NOT EXISTS customer_contacts (
    id              SERIAL PRIMARY KEY,
    customer_id     INTEGER     NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    position        INTEGER     NOT NULL CHECK (position BETWEEN 1 AND 5),
    contact_name    TEXT        NOT NULL DEFAULT '',
    email           TEXT,
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (customer_id, position)
);

CREATE INDEX IF NOT EXISTS idx_customer_contacts_customer
    ON customer_contacts (customer_id);

-- ---------------------------------------------------------------------------
-- test_requests  (one row per Customer Test Request form)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS test_requests (
    id                  SERIAL PRIMARY KEY,
    customer_id         INTEGER     NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,

    request_date        DATE,                      -- Form "Date"
    lab_code            TEXT,                      -- Form "Lab Code"

    number_of_samples   INTEGER,                   -- Count of samples received
    sampling_by_lab     BOOLEAN,                   -- Sampling Done by Laboratory
    storage_temperature TEXT,                      -- e.g. Ambient / 2-8°C
    test_method_spec    TEXT,                      -- Method / specification to follow
    decision_rule       BOOLEAN,                   -- Decision Rule required?
    service_type        TEXT,                      -- 'Urgent' | 'Regular'
    delivery_mode       TEXT,                      -- Collect | Courier | Email/Whatsapp
    payment_details     TEXT,                      -- Advance / amount / remarks
    sample_description  TEXT,                      -- Free-text description block
    snapshot_customer_name   TEXT,
    snapshot_address         TEXT,
    snapshot_contact_person  TEXT,
    snapshot_contact_number  TEXT,
    snapshot_email           TEXT,
    snapshot_gst_number      TEXT,
    snapshot_contacts_json   TEXT,
    is_active           BOOLEAN     NOT NULL DEFAULT TRUE,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Existing databases already have test_requests; add snapshot columns only when missing.
ALTER TABLE test_requests
    ADD COLUMN IF NOT EXISTS snapshot_customer_name TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_address TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_contact_person TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_contact_number TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_email TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_gst_number TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_contacts_json TEXT;

CREATE INDEX IF NOT EXISTS idx_test_requests_customer
    ON test_requests (customer_id);

CREATE INDEX IF NOT EXISTS idx_test_requests_date
    ON test_requests (request_date);

-- ---------------------------------------------------------------------------
-- sample_test_packages  (versioned test sets per product name + package type)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sample_test_packages (
    id                  SERIAL PRIMARY KEY,
    sample_product_name TEXT        NOT NULL,
    package_type        TEXT        NOT NULL
                        CHECK (package_type IN (
                            'fssai', 'nutrition_only', 'basic_nutrition', 'detailed_nutrition'
                        )),
    category            TEXT        NOT NULL DEFAULT 'food'
                        CHECK (category IN ('food', 'water', 'cattle_feed_fertilizer', 'micro')),
    current_version_no  INTEGER     NOT NULL DEFAULT 1
                        CHECK (current_version_no >= 1),
    is_active           BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_sample_test_packages_unique_active
    ON sample_test_packages (
        lower(trim(sample_product_name)),
        category
    )
    WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_sample_test_packages_active
    ON sample_test_packages (is_active, lower(trim(sample_product_name)));

CREATE TABLE IF NOT EXISTS sample_test_package_tests (
    package_id  INTEGER NOT NULL
                REFERENCES sample_test_packages(id) ON DELETE CASCADE,
    test_key    TEXT    NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    logo_scope  TEXT    NOT NULL DEFAULT 'with_logo'
                CHECK (logo_scope IN ('with_logo', 'without_logo')),
    PRIMARY KEY (package_id, test_key)
);

CREATE INDEX IF NOT EXISTS idx_sample_test_package_tests_order
    ON sample_test_package_tests (package_id, sort_order);

-- ---------------------------------------------------------------------------
-- catalog_test_specs  (built-in test method / limits / units — Admin-editable)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS catalog_test_specs (
    test_key            TEXT PRIMARY KEY,
    category            TEXT        NOT NULL
                        CHECK (category IN ('food', 'water', 'micro', 'cattle_feed_fertilizer')),
    test_name           TEXT        NOT NULL,
    method_of_analysis  TEXT        NOT NULL DEFAULT '',
    limits_text         TEXT,
    limits_desirable    TEXT,
    limits_permissible  TEXT,
    default_unit        TEXT        NOT NULL DEFAULT '',
    unit_editable       BOOLEAN     NOT NULL DEFAULT FALSE,
    sort_order          INTEGER     NOT NULL DEFAULT 0,
    is_active           BOOLEAN     NOT NULL DEFAULT TRUE,
    current_version_no  INTEGER     NOT NULL DEFAULT 1
                        CHECK (current_version_no >= 1),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_catalog_test_specs_category
    ON catalog_test_specs (category, sort_order);

-- ---------------------------------------------------------------------------
-- custom_formulas  (Admin-defined tests merged into runtime catalog)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS custom_formulas (
    id                  SERIAL PRIMARY KEY,
    test_key            TEXT        NOT NULL,
    name                TEXT        NOT NULL,
    method              TEXT        NOT NULL DEFAULT '',
    unit                TEXT        NOT NULL DEFAULT '',
    category            TEXT        NOT NULL
                        CHECK (category IN ('food', 'water', 'cattle_feed_fertilizer', 'micro')),
    package_type        TEXT
                        CHECK (
                            package_type IS NULL
                            OR package_type IN (
                                'fssai', 'nutrition_only', 'basic_nutrition', 'detailed_nutrition'
                            )
                        ),
    formula_display     TEXT        NOT NULL,
    expression          TEXT        NOT NULL DEFAULT '',
    formula_kind        TEXT        NOT NULL DEFAULT 'expression'
                        CHECK (formula_kind IN ('expression', 'single_value', 'status')),
    version_label       TEXT        NOT NULL DEFAULT 'Default',
    base_test_key       TEXT        NOT NULL,
    use_dry_basis       BOOLEAN     NOT NULL DEFAULT FALSE,
    moisture_input_key  TEXT,
    current_version_no  INTEGER     NOT NULL DEFAULT 1
                        CHECK (current_version_no >= 1),
    is_active           BOOLEAN     NOT NULL DEFAULT FALSE,
    is_validated        BOOLEAN     NOT NULL DEFAULT FALSE,
    validation_trials_json TEXT     NOT NULL DEFAULT '[]',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_custom_formulas_base_version_active
    ON custom_formulas (base_test_key, lower(trim(version_label)))
    WHERE is_active = TRUE AND is_validated = TRUE;

CREATE INDEX IF NOT EXISTS idx_custom_formulas_scope
    ON custom_formulas (category, package_type, is_active);

CREATE INDEX IF NOT EXISTS idx_custom_formulas_active
    ON custom_formulas (is_active, category);

CREATE TABLE IF NOT EXISTS custom_formula_inputs (
    id              SERIAL PRIMARY KEY,
    formula_id      INTEGER     NOT NULL
                    REFERENCES custom_formulas(id) ON DELETE CASCADE,
    field_key       TEXT        NOT NULL,
    label           TEXT        NOT NULL,
    unit            TEXT        NOT NULL DEFAULT '',
    required        BOOLEAN     NOT NULL DEFAULT TRUE,
    field_type      TEXT        NOT NULL DEFAULT 'number'
                    CHECK (field_type IN ('number', 'text', 'choice')),
    choices_json    TEXT        NOT NULL DEFAULT '[]',
    sort_order      INTEGER     NOT NULL DEFAULT 0,
    source_test_key TEXT        NOT NULL DEFAULT '',
    UNIQUE (formula_id, field_key)
);

CREATE INDEX IF NOT EXISTS idx_custom_formula_inputs_order
    ON custom_formula_inputs (formula_id, sort_order);

-- ---------------------------------------------------------------------------
-- users  (login credentials; roles via user_roles junction — up to 2 per user)
-- ---------------------------------------------------------------------------
-- Created before request_samples, which references users(id).
-- Seeded default admin (username admin; password from ADMIN_PASSWORD in .env) via seed_admin.py.
-- New staff: must_change_password = TRUE until they change it at the desk.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id                   SERIAL PRIMARY KEY,
    username             TEXT        NOT NULL UNIQUE,
    password_hash        TEXT        NOT NULL,
    full_name            TEXT,
    is_active            BOOLEAN     NOT NULL DEFAULT TRUE,
    must_change_password BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_username
    ON users (username);

CREATE TABLE IF NOT EXISTS user_roles (
    user_id     INTEGER     NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    role        TEXT        NOT NULL
                CHECK (role IN ('admin', 'reception', 'analyst', 'reviewer')),
    PRIMARY KEY (user_id, role)
);

CREATE INDEX IF NOT EXISTS idx_user_roles_role
    ON user_roles (role);

-- ---------------------------------------------------------------------------
-- reception_intake_drafts  (unsaved New sample registration, one per user)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reception_intake_drafts (
    user_id     INTEGER     PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    draft_json  JSONB       NOT NULL DEFAULT '{}'::jsonb,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- request_samples  (rows in the "Sample Description" table)
-- Sample code is derived from the lab code. The same code may be used again.
-- Rows are retained for 50 days (expires_at); cleanup script deletes expired.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS request_samples (
    id                  SERIAL PRIMARY KEY,
    request_id          INTEGER NOT NULL REFERENCES test_requests(id) ON DELETE CASCADE,
    sr_no               INTEGER NOT NULL,              -- Serial number on the form
    sample_name         TEXT,                          -- Name of sample
    batch_code          TEXT,                          -- Code / batch no.
    quantity            TEXT,                          -- Sample qty. (kept as text for units)
    parameters          TEXT,                          -- Parameters column on CTR form

    -- Analyst workflow fields
    sample_code         TEXT        NOT NULL,        -- e.g. SLS-260717-0001
    category            TEXT        NOT NULL DEFAULT 'food'
                        CHECK (category IN ('food', 'water', 'cattle_feed_fertilizer', 'micro')),
    tests_to_perform    TEXT,                          -- Display names of selected tests
    tests_json          TEXT,                          -- JSON list of catalog test_keys
    tests_inactive_json TEXT        NOT NULL DEFAULT '[]',
    status              TEXT        NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'in_progress', 'completed', 'reported')),
    analyst_remarks     TEXT,
    assigned_analyst_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    assigned_micro_analyst_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    protocol_no         TEXT,                          -- Reception-entered; synced to sample_protocols
    report_format       TEXT        NOT NULL DEFAULT 'with_logo'
                        CHECK (report_format IN ('with_logo', 'without_logo', 'both')),
    tests_with_logo_json TEXT,
    tests_without_logo_json TEXT,
    package_id          INTEGER REFERENCES sample_test_packages(id) ON DELETE SET NULL,
    package_version_no  INTEGER,
    package_type        TEXT
                        CHECK (
                            package_type IS NULL
                            OR package_type IN (
                                'fssai', 'nutrition_only', 'basic_nutrition', 'detailed_nutrition'
                            )
                        ),
    -- Reception sample verification checklist (printed on last CTR page per sample)
    verify_review_date          DATE,
    verify_lab_code             TEXT,
    verify_sample_condition     TEXT,
    verify_qty_checked          BOOLEAN,
    verify_chemical_available     BOOLEAN,
    verify_methods_available    BOOLEAN,
    verify_methods_informed     BOOLEAN,
    verify_tat_informed         BOOLEAN,
    verify_ready_to_issue       BOOLEAN,
    verify_conformity_statement BOOLEAN,
    verify_sample_code          TEXT,
    storage_temperature         TEXT,
    sampling_by_lab             BOOLEAN,
    decision_rule               BOOLEAN,
    service_type                TEXT,
    delivery_mode               TEXT,
    test_method_spec            TEXT,
    mfg_date                    DATE,
    best_before                 DATE,
    sampling_date               DATE,
    sampling_location           TEXT,
    sampling_method             TEXT,
    sample_drawn_by             TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at          TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '50 days'),
    is_active           BOOLEAN     NOT NULL DEFAULT TRUE
);

ALTER TABLE request_samples
    ADD COLUMN IF NOT EXISTS tests_inactive_json TEXT NOT NULL DEFAULT '[]';

CREATE INDEX IF NOT EXISTS idx_request_samples_request
    ON request_samples (request_id);

CREATE INDEX IF NOT EXISTS idx_request_samples_code
    ON request_samples (sample_code);

CREATE INDEX IF NOT EXISTS idx_request_samples_status
    ON request_samples (status);

CREATE INDEX IF NOT EXISTS idx_request_samples_expires
    ON request_samples (expires_at);

CREATE INDEX IF NOT EXISTS idx_request_samples_category
    ON request_samples (category);

CREATE INDEX IF NOT EXISTS idx_request_samples_assigned_analyst
    ON request_samples (assigned_analyst_id, status, expires_at);

CREATE INDEX IF NOT EXISTS idx_request_samples_assigned_micro_analyst
    ON request_samples (assigned_micro_analyst_id, status, expires_at);

CREATE INDEX IF NOT EXISTS idx_request_samples_package
    ON request_samples (package_id);

-- ---------------------------------------------------------------------------
-- water_sample_parameters  (Potability, or the text typed for Other)
-- One row per water sample. Food samples are not stored here.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS water_sample_parameters (
    id               SERIAL PRIMARY KEY,
    sample_id        INTEGER     NOT NULL UNIQUE
                     REFERENCES request_samples(id) ON DELETE CASCADE,
    parameter_label  TEXT        NOT NULL,
    is_other         BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_water_sample_parameters_label
    ON water_sample_parameters (parameter_label);

-- JSON array of shared catalog test_keys, e.g. ["moisture","total_ash"]
-- Category filters which catalog tests Reception can assign.
-- Existing DBs: see scripts/migrate_protocol.sql and scripts/migrate_category.sql

-- ---------------------------------------------------------------------------
-- sample_protocols  (header page — same 2-row layout for ANY sample)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sample_protocols (
    id                  SERIAL PRIMARY KEY,
    sample_id           INTEGER     NOT NULL UNIQUE
                        REFERENCES request_samples(id) ON DELETE CASCADE,
    protocol_no         TEXT,
    issued_to           TEXT,
    issued_by           TEXT,
    sample_received_on  DATE,
    date_of_analysis    DATE,
    date_of_analysis_from DATE,
    date_of_analysis_to   DATE,
    appearance_text     TEXT,
    protocol_disclaimer_text TEXT,
    reference_filename  TEXT,
    reference_docx      BYTEA,
    report_reference_filename TEXT,
    report_reference_docx BYTEA,
    is_active           BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- appearance_master  (Analyst appearance dropdown)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS appearance_master (
    id              SERIAL PRIMARY KEY,
    appearance_text TEXT        NOT NULL,
    normalized_key  TEXT        NOT NULL,
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_appearance_master_normalized
    ON appearance_master (normalized_key)
    WHERE is_active = TRUE;

-- ---------------------------------------------------------------------------
-- sample_condition_master  (Sample condition dropdown)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sample_condition_master (
    id              SERIAL PRIMARY KEY,
    condition_text  TEXT        NOT NULL,
    normalized_key  TEXT        NOT NULL,
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_sample_condition_master_normalized
    ON sample_condition_master (normalized_key)
    WHERE is_active = TRUE;

-- ---------------------------------------------------------------------------
-- parameter_master  (sample Parameters dropdown: FSSAI, nutrition, and custom words)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS parameter_master (
    id              SERIAL PRIMARY KEY,
    parameter_text  TEXT        NOT NULL,
    normalized_key  TEXT        NOT NULL,
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_parameter_master_normalized
    ON parameter_master (normalized_key)
    WHERE is_active = TRUE;

-- ---------------------------------------------------------------------------
-- sample_test_results  (one row per shared-library test on a sample)
-- test_key e.g. moisture — same worksheet/formula for every product name.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sample_test_results (
    id                  SERIAL PRIMARY KEY,
    sample_id           INTEGER     NOT NULL
                        REFERENCES request_samples(id) ON DELETE CASCADE,
    test_key            TEXT        NOT NULL,
    test_name           TEXT        NOT NULL,
    method              TEXT,
    unit                TEXT,
    inputs_json         TEXT,
    result_value        TEXT,
    result_numeric      DOUBLE PRECISION,
    formula_id          INTEGER
                        REFERENCES custom_formulas(id) ON DELETE SET NULL,
    calculated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    is_active           BOOLEAN     NOT NULL DEFAULT TRUE,
    UNIQUE (sample_id, test_key)
);

CREATE INDEX IF NOT EXISTS idx_sample_test_results_sample
    ON sample_test_results (sample_id);

-- ---------------------------------------------------------------------------
-- test_methods  (methods reception has saved for a catalog test)
-- Shown the next time that test is selected on any sample.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS test_methods (
    id           SERIAL PRIMARY KEY,
    test_key     TEXT        NOT NULL,
    method_text  TEXT        NOT NULL,
    is_active    BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_test_methods_active_text
    ON test_methods (test_key, lower(trim(method_text)))
    WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_test_methods_key
    ON test_methods (test_key, is_active);

-- ---------------------------------------------------------------------------
-- test_specifications  (specification lines a reviewer has saved for a test)
-- The reviewer picks one of the active lines when making a food report.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS test_specifications (
    id                   SERIAL PRIMARY KEY,
    test_key             TEXT        NOT NULL,
    specification_text   TEXT        NOT NULL,
    is_active            BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_test_specifications_active_text
    ON test_specifications (test_key, lower(trim(specification_text)))
    WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_test_specifications_key
    ON test_specifications (test_key, is_active);

-- Method reception chose for this sample (blank allowed). Snapshot, not a live link.
CREATE TABLE IF NOT EXISTS request_sample_test_methods (
    sample_id    INTEGER NOT NULL
                 REFERENCES request_samples(id) ON DELETE CASCADE,
    test_key     TEXT    NOT NULL,
    method_text  TEXT    NOT NULL DEFAULT '',
    PRIMARY KEY (sample_id, test_key)
);

-- Named tests reception registered that are not in the catalog yet.
CREATE TABLE IF NOT EXISTS sample_pending_tests (
    id               SERIAL PRIMARY KEY,
    sample_id        INTEGER NOT NULL
                     REFERENCES request_samples(id) ON DELETE CASCADE,
    test_name        TEXT    NOT NULL,
    method_text      TEXT    NOT NULL DEFAULT '',
    remark_text      TEXT    NOT NULL DEFAULT '',
    status           TEXT    NOT NULL DEFAULT 'pending_customization'
                     CHECK (status IN ('pending_customization', 'customized')),
    linked_test_key  TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sample_pending_tests_sample
    ON sample_pending_tests (sample_id, status);

-- In-app notice for admin (CTR save and when the analyst opens the sample).
CREATE TABLE IF NOT EXISTS admin_notifications (
    id               SERIAL PRIMARY KEY,
    sample_id        INTEGER
                     REFERENCES request_samples(id) ON DELETE CASCADE,
    pending_test_id  INTEGER
                     REFERENCES sample_pending_tests(id) ON DELETE CASCADE,
    message          TEXT        NOT NULL,
    source           TEXT        NOT NULL
                     CHECK (source IN ('ctr', 'analyst')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    read_at          TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_admin_notifications_pending_source
    ON admin_notifications (pending_test_id, source);

CREATE INDEX IF NOT EXISTS idx_admin_notifications_unread
    ON admin_notifications (read_at, created_at DESC);

-- ---------------------------------------------------------------------------
-- test_parameters  (parameter names reception has saved for a catalog test)
-- One active name on a test is the default applied to a new sample.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS test_parameters (
    id              SERIAL PRIMARY KEY,
    test_key        TEXT        NOT NULL,
    parameter_text  TEXT        NOT NULL,
    is_default      BOOLEAN     NOT NULL DEFAULT FALSE,
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_test_parameters_active_text
    ON test_parameters (test_key, lower(trim(parameter_text)))
    WHERE is_active = TRUE;

CREATE UNIQUE INDEX IF NOT EXISTS idx_test_parameters_one_default
    ON test_parameters (test_key)
    WHERE is_active = TRUE AND is_default = TRUE;

CREATE INDEX IF NOT EXISTS idx_test_parameters_key
    ON test_parameters (test_key, is_active);

-- Optional remark reception typed for this sample and test. Not a product default.
CREATE TABLE IF NOT EXISTS request_sample_test_remarks (
    sample_id    INTEGER NOT NULL
                 REFERENCES request_samples(id) ON DELETE CASCADE,
    test_key     TEXT    NOT NULL,
    remark_text  TEXT    NOT NULL DEFAULT '',
    PRIMARY KEY (sample_id, test_key)
);

-- Parameter name reception chose for this sample. Snapshot, not a live link.
CREATE TABLE IF NOT EXISTS request_sample_test_parameters (
    sample_id       INTEGER NOT NULL
                    REFERENCES request_samples(id) ON DELETE CASCADE,
    test_key        TEXT    NOT NULL,
    parameter_text  TEXT    NOT NULL DEFAULT '',
    PRIMARY KEY (sample_id, test_key)
);

-- Notice for reception when the analyst changes a sample's parameter name.
CREATE TABLE IF NOT EXISTS reception_notifications (
    id           SERIAL PRIMARY KEY,
    sample_id    INTEGER
                 REFERENCES request_samples(id) ON DELETE CASCADE,
    test_key     TEXT        NOT NULL,
    message      TEXT        NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    read_at      TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_reception_notifications_unread_test
    ON reception_notifications (sample_id, test_key)
    WHERE read_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_reception_notifications_unread
    ON reception_notifications (read_at, created_at DESC);

-- ---------------------------------------------------------------------------
-- audit_log  (who / when / what for every meaningful write)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_log (
    id           BIGSERIAL PRIMARY KEY,
    occurred_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    user_id      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    user_name    TEXT NOT NULL,
    action       TEXT NOT NULL,
    entity_table TEXT NOT NULL,
    entity_id    TEXT,
    details      TEXT,
    edit_reason  TEXT
);

CREATE INDEX IF NOT EXISTS idx_audit_log_occurred_at
    ON audit_log (occurred_at DESC);

-- ---------------------------------------------------------------------------
-- entity_versions  (immutable snapshot before each edit)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS entity_versions (
    id              BIGSERIAL PRIMARY KEY,
    entity_table    TEXT        NOT NULL,
    entity_id       TEXT        NOT NULL,
    version_no      INTEGER     NOT NULL,
    snapshot_json   TEXT        NOT NULL,
    edit_reason     TEXT        NOT NULL,
    user_id         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    user_name       TEXT        NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (entity_table, entity_id, version_no)
);

CREATE INDEX IF NOT EXISTS idx_entity_versions_entity
    ON entity_versions (entity_table, entity_id, version_no DESC);

CREATE INDEX IF NOT EXISTS idx_entity_versions_created_at
    ON entity_versions (created_at DESC);

-- ---------------------------------------------------------------------------
-- sample_categories  (builtin plus admin-defined sample categories)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sample_categories (
    category_key  TEXT        PRIMARY KEY,
    label         TEXT        NOT NULL,
    is_builtin    BOOLEAN     NOT NULL DEFAULT FALSE,
    is_active     BOOLEAN     NOT NULL DEFAULT TRUE,
    sort_order    INTEGER     NOT NULL DEFAULT 100,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO sample_categories (category_key, label, is_builtin, is_active, sort_order)
VALUES
    ('food', 'Food', TRUE, TRUE, 10),
    ('water', 'Water', TRUE, TRUE, 20),
    ('cattle_feed_fertilizer', 'Cattle Feed / Fertilizer', TRUE, TRUE, 30),
    ('micro', 'Micro', TRUE, TRUE, 40)
ON CONFLICT (category_key) DO NOTHING;

-- ---------------------------------------------------------------------------
-- formula_layouts  (Word observation block for a formula version or inbuilt test)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS formula_layouts (
    id          SERIAL PRIMARY KEY,
    formula_id  INTEGER UNIQUE
                REFERENCES custom_formulas(id) ON DELETE CASCADE,
    test_key    TEXT,
    filename    TEXT        NOT NULL DEFAULT '',
    docx        BYTEA       NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT formula_layouts_target_check CHECK (
        (formula_id IS NOT NULL AND test_key IS NULL)
        OR (formula_id IS NULL AND test_key IS NOT NULL)
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_formula_layouts_inbuilt_test
    ON formula_layouts (test_key)
    WHERE formula_id IS NULL;

-- ---------------------------------------------------------------------------
-- reviewer_report_drafts  (final-report fields kept across browser sessions)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reviewer_report_drafts (
    sample_code   TEXT        PRIMARY KEY,
    draft_json    JSONB       NOT NULL DEFAULT '{}'::jsonb,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_reviewer_report_drafts_updated
    ON reviewer_report_drafts (updated_at);

-- ---------------------------------------------------------------------------
-- Auto-update customers.updated_at / users.updated_at on any change
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_customers_updated_at ON customers;
CREATE TRIGGER trg_customers_updated_at
    BEFORE UPDATE ON customers
    FOR EACH ROW
    EXECUTE PROCEDURE set_updated_at();

DROP TRIGGER IF EXISTS trg_users_updated_at ON users;
CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE PROCEDURE set_updated_at();
