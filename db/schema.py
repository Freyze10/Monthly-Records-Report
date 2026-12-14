"""Database schema (readable column names) and the layout of the emailed Excel files.

The record tables mirror the tabs of the old CONTAINER.xlsx (F-RAW, PROD-DATA, SALES).
Each record table has its own serial primary key `id`; the business keys
(formula_uid, production_id, dr_number) are NOT unique on purpose.
"""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id          SERIAL PRIMARY KEY,
    username    VARCHAR(50)  NOT NULL,
    password    VARCHAR(100) NOT NULL,
    full_name   VARCHAR(100) NOT NULL,
    department  VARCHAR(10)  CHECK (department IN ('Prod', 'Sales', 'Admin'))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_users_username ON users (LOWER(username));

CREATE TABLE IF NOT EXISTS audit_trail (
    id         SERIAL PRIMARY KEY,
    timestamp  TIMESTAMP NOT NULL DEFAULT NOW(),
    user_id    INTEGER REFERENCES users (id) ON DELETE SET NULL,
    action     VARCHAR(50) NOT NULL,
    details    TEXT
);
CREATE INDEX IF NOT EXISTS ix_audit_trail_timestamp ON audit_trail (timestamp DESC);
CREATE INDEX IF NOT EXISTS ix_audit_trail_paging ON audit_trail (timestamp DESC, id DESC);

CREATE TABLE IF NOT EXISTS customers (
    id       SERIAL PRIMARY KEY,
    name     TEXT NOT NULL,
    process  TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_customers_name ON customers (UPPER(name));

CREATE TABLE IF NOT EXISTS customer_aliases (
    id           SERIAL PRIMARY KEY,
    alias_name   TEXT NOT NULL,
    customer_id  INTEGER NOT NULL REFERENCES customers (id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_customer_aliases_name ON customer_aliases (UPPER(alias_name));

-- F-RAW
CREATE TABLE IF NOT EXISTS formula_records (
    id             SERIAL PRIMARY KEY,
    formula_uid    BIGINT,
    formula_date   DATE,
    customer_name  TEXT,
    product_code   TEXT,
    material_code  TEXT,
    concentration  DOUBLE PRECISION,
    is_deleted     BOOLEAN DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS ix_formula_records_uid ON formula_records (formula_uid);

-- PROD-DATA
CREATE TABLE IF NOT EXISTS production_records (
    id               SERIAL PRIMARY KEY,
    production_id    BIGINT,
    production_id_02 BIGINT,
    customer_name    TEXT,
    product_code     TEXT,
    dosage           DOUBLE PRECISION,
    sequence_no      INTEGER,
    material_code    TEXT,
    weight           DOUBLE PRECISION,
    is_deleted       BOOLEAN DEFAULT FALSE,
    production_date  DATE,
    batch_note       TEXT,
    qty_per_batch    DOUBLE PRECISION
);
CREATE INDEX IF NOT EXISTS ix_production_records_id ON production_records (production_id);

-- existing databases created before production_id_02 existed: add it and copy production_id into it
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                    WHERE table_schema = current_schema()
                      AND table_name = 'production_records'
                      AND column_name = 'production_id_02') THEN
        ALTER TABLE production_records ADD COLUMN production_id_02 BIGINT;
        UPDATE production_records SET production_id_02 = production_id;
    END IF;
END $$;

-- SALES
CREATE TABLE IF NOT EXISTS sales_records (
    id                SERIAL PRIMARY KEY,
    dr_number         BIGINT,
    dr_date           DATE,
    customer_name     TEXT,
    quantity          DOUBLE PRECISION,
    product_code      TEXT,
    price_per_kg      DOUBLE PRECISION,
    total_amount      DOUBLE PRECISION,
    is_cancelled      BOOLEAN DEFAULT FALSE,
    sequence_no       INTEGER,
    salesman          TEXT,
    customer_process  TEXT
);
CREATE INDEX IF NOT EXISTS ix_sales_records_dr ON sales_records (dr_number);
"""

# Columns written by the app for each record table (everything except the serial id).
TABLE_COLUMNS = {
    "formula_records": [
        "formula_uid", "formula_date", "customer_name", "product_code",
        "material_code", "concentration", "is_deleted",
    ],
    "production_records": [
        "production_id", "production_id_02", "customer_name", "product_code", "dosage", "sequence_no",
        "material_code", "weight", "is_deleted", "production_date", "batch_note",
        "qty_per_batch",
    ],
    "sales_records": [
        "dr_number", "dr_date", "customer_name", "quantity", "product_code",
        "price_per_kg", "total_amount", "is_cancelled", "sequence_no", "salesman",
        "customer_process",
    ],
}

# Marker for the computed "# batch get number" column in the production file.
BATCH_FORMULA = "__batch_formula__"

# Emailed Excel layout: (database column, header in the Excel file) in column order.
# Headers are the same as the container tabs.
EXPORT_LAYOUT = {
    "formula": [
        ("formula_uid", "F1_t_uid"),
        ("formula_date", "t_date"),
        ("customer_name", "t_customer"),
        ("product_code", "t_prodcode"),
        ("material_code", "t_matcode"),
        ("concentration", "t_con"),
        ("is_deleted", "F1_t_deleted"),
    ],
    "production": [
        ("production_id", "prod-1_t_prodid"),
        ("production_id_02", "prod-02_t_prodid"),
        ("customer_name", "t_customer"),
        ("product_code", "t_prodcode"),
        ("dosage", "t_dosage"),
        ("sequence_no", "t_seq"),
        ("material_code", "t_matcode"),
        ("weight", "t_wt"),
        ("is_deleted", "t_deleted"),
        ("production_date", "t_proddate"),
        ("batch_note", "# per batch"),
        (BATCH_FORMULA, "# batch get number"),
        ("qty_per_batch", "t_qtybatch"),
    ],
    "sales": [
        ("dr_number", "DR NUMBER"),
        ("dr_date", "DR DATE"),
        ("customer_name", "CUSTOMER"),
        ("quantity", "QTY"),
        ("product_code", "PRODCODE"),
        ("price_per_kg", "PRICE PER KG"),
        ("total_amount", "TOTAL"),
        ("is_cancelled", "CANCELLED"),
        ("sequence_no", "T_SEQ"),
        ("salesman", "SALESMAN"),
        ("customer_process", "CUSTOMER PROCESS"),
    ],
}

DATE_COLUMNS = {"formula_date", "production_date", "dr_date"}
