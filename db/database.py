"""PostgreSQL connection helpers."""
import psycopg2

from db.config import DB_CONFIG
from db.schema import SCHEMA_SQL


def get_connection():
    return psycopg2.connect(**DB_CONFIG)


def init_schema():
    """Create the tables if they do not exist yet (the database itself must already exist)."""
    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
    finally:
        conn.close()
