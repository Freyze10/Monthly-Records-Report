-- ============================================================================
-- Setup notes for db_sales_prod_report (run in pgAdmin / psql)
-- ============================================================================

-- 1) Create the database once (connect to the default "postgres" database first).
--    The app creates all the tables by itself the first time it starts.
-- CREATE DATABASE db_sales_prod_report;


-- 2) Give a user their department (sign-up creates the account without one,
--    and they cannot log in until this is done). Allowed: 'Prod', 'Sales', 'Admin'.
-- UPDATE users SET department = 'Admin' WHERE LOWER(username) = LOWER('freyze');

-- See all accounts:
-- SELECT id, username, full_name, department FROM users ORDER BY id;


-- 3) After importing the old container data into formula_records, production_records
--    and sales_records, run this ONCE to build the customer list (and each customer's
--    process, taken from the latest sales row) so the app does not ask about
--    customers it already knows. Rename/merge spellings afterwards by editing the
--    customers table and adding rows to customer_aliases.
INSERT INTO customers (name, process)
SELECT n.name,
       (SELECT TRIM(s.customer_process)
          FROM sales_records s
         WHERE UPPER(regexp_replace(TRIM(s.customer_name), '\s+', ' ', 'g')) = UPPER(n.name)
           AND COALESCE(TRIM(s.customer_process), '') <> ''
         ORDER BY s.dr_date DESC NULLS LAST, s.id DESC
         LIMIT 1)
  FROM (
        SELECT DISTINCT ON (UPPER(nm)) nm AS name
          FROM (
                SELECT regexp_replace(TRIM(customer_name), '\s+', ' ', 'g') AS nm FROM sales_records
                UNION
                SELECT regexp_replace(TRIM(customer_name), '\s+', ' ', 'g') FROM production_records
                UNION
                SELECT regexp_replace(TRIM(customer_name), '\s+', ' ', 'g') FROM formula_records
               ) x
         WHERE nm <> ''
         ORDER BY UPPER(nm), nm
       ) n
ON CONFLICT DO NOTHING;
