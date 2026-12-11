"""Shared database queries used by the report workflow."""
import os

from psycopg2.extras import execute_values

from db.config import PROCESS_LIST_FILE
from db.schema import TABLE_COLUMNS

DEFAULT_PROCESSES = [
    "Injection Molding", "Blow Moulding", "Sheet Extrusion", "Blown Film Extrusion",
    "Laminated Film Extrusion", "Compression Molding", "Compounding", "Others",
]


def get_last_key(conn, table, column):
    """Highest business key already saved for a report (None when the table is empty)."""
    with conn.cursor() as cur:
        cur.execute(f"SELECT MAX({column}) FROM {table}")
        value = cur.fetchone()[0]
    return None if value is None else int(value)


def insert_rows(conn, table, rows):
    """Insert report rows (dicts keyed by column name). Does not commit."""
    if not rows:
        return 0
    columns = TABLE_COLUMNS[table]
    values = [tuple(row[c] for c in columns) for row in rows]
    with conn.cursor() as cur:
        execute_values(cur, f"INSERT INTO {table} ({', '.join(columns)}) VALUES %s",
                       values, page_size=1000)
    return len(values)


def get_process_options(conn):
    """Customer process choices: the text file first, then any process already used in the database."""
    options = []
    if os.path.exists(PROCESS_LIST_FILE):
        with open(PROCESS_LIST_FILE, "r", encoding="utf-8-sig") as f:
            options = [line.strip() for line in f if line.strip()]
    else:
        options = list(DEFAULT_PROCESSES)

    with conn.cursor() as cur:
        cur.execute(
            "SELECT TRIM(process) FROM customers WHERE COALESCE(TRIM(process), '') <> '' "
            "UNION SELECT TRIM(customer_process) FROM sales_records "
            "WHERE COALESCE(TRIM(customer_process), '') <> ''"
        )
        from_db = sorted(r[0] for r in cur.fetchall())

    seen, result = set(), []
    for name in options + from_db:
        key = name.upper()
        if key not in seen:
            seen.add(key)
            result.append(name)
    return result
