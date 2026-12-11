"""One-time transfer of CONTAINER.xlsx into PostgreSQL.

Copies the tabs PROD-DATA, F-RAW and SALES into production_records, formula_records and
sales_records (the other tabs are ignored). Columns are matched by their header names, text is
trimmed, and everything is done in one transaction: if anything fails, nothing is imported.

Usage (from the project folder):
    python tools/import_container.py "C:\\path\\to\\CONTAINER.xlsx"
    python tools/import_container.py "C:\\path\\to\\CONTAINER.xlsx" --replace    # wipe the 3 record tables first
"""
import argparse
import datetime
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openpyxl                                   # noqa: E402
from psycopg2.extras import execute_values        # noqa: E402

from db.database import get_connection, init_schema                     # noqa: E402
from db.schema import BATCH_FORMULA, DATE_COLUMNS, EXPORT_LAYOUT, TABLE_COLUMNS   # noqa: E402

DEFAULT_PATH = r"C:\Users\Brant\Documents\CONTAINER.xlsx"

# (report key, container tab, database table, key column, date column)
TABS = [
    ("formula", "F-RAW", "formula_records", "formula_uid", "formula_date"),
    ("production", "PROD-DATA", "production_records", "production_id", "production_date"),
    ("sales", "SALES", "sales_records", "dr_number", "dr_date"),
]

INT_COLUMNS = {"formula_uid", "production_id", "production_id_02", "sequence_no", "dr_number"}
FLOAT_COLUMNS = {"concentration", "dosage", "weight", "qty_per_batch",
                 "quantity", "price_per_kg", "total_amount"}
BOOL_COLUMNS = {"is_deleted", "is_cancelled"}
TRUE_VALUES = {"T", "Y", "YES", "TRUE", "1"}
BATCH_SIZE = 5000


class Problems:
    """Counts values that could not be converted (they are stored as blank / 0)."""
    def __init__(self):
        self.counts = {}

    def add(self, column):
        self.counts[column] = self.counts.get(column, 0) + 1


def convert(column, value, problems):
    if column in DATE_COLUMNS:
        if isinstance(value, datetime.datetime):
            return value.date()
        if isinstance(value, datetime.date):
            return value
        if isinstance(value, str) and value.strip():
            for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d/%m/%Y"):
                try:
                    return datetime.datetime.strptime(value.strip(), fmt).date()
                except ValueError:
                    pass
        if value is not None:
            problems.add(column)
        return None
    if column in BOOL_COLUMNS:
        if isinstance(value, bool):
            return value
        if value is None:
            return False
        if isinstance(value, (int, float)):
            return value != 0
        return str(value).strip().upper() in TRUE_VALUES
    if column in INT_COLUMNS:
        if value is None or value == "":
            return None if column in ("formula_uid", "production_id", "production_id_02", "dr_number") else 0
        try:
            return int(float(str(value).replace(",", "").strip()))
        except ValueError:
            problems.add(column)
            return None if column in ("formula_uid", "production_id", "production_id_02", "dr_number") else 0
    if column in FLOAT_COLUMNS:
        if value is None or value == "":
            return 0.0
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
        try:
            return float(str(value).replace(",", "").strip())
        except ValueError:
            problems.add(column)
            return 0.0
    return "" if value is None else str(value).strip()


def find_sheet(wb, name):
    for sheet in wb.sheetnames:
        if sheet.strip().upper() == name.upper():
            return wb[sheet]
    raise SystemExit(f"Tab '{name}' was not found in the workbook. Tabs: {', '.join(wb.sheetnames)}")


def column_positions(header, report_key, table, tab):
    """[(position in the sheet, database column)] matched by header name."""
    wanted = {h.strip().lower(): col for col, h in EXPORT_LAYOUT[report_key] if col != BATCH_FORMULA}
    positions, found = [], set()
    for pos, h in enumerate(header):
        col = wanted.get((str(h).strip().lower() if h is not None else ""))
        if col and col not in found:
            positions.append((pos, col))
            found.add(col)
    missing = [h for col, h in EXPORT_LAYOUT[report_key] if col != BATCH_FORMULA and col not in found]
    if missing:
        raise SystemExit(f"Tab '{tab}' is missing column(s): {', '.join(missing)}")
    return positions


def flush(cur, table, columns, batch):
    if batch:
        execute_values(cur, f"INSERT INTO {table} ({', '.join(columns)}) VALUES %s", batch,
                       page_size=BATCH_SIZE)
        batch.clear()


def import_tab(cur, wb, report_key, tab, table, key_column):
    sheet = find_sheet(wb, tab)
    rows = sheet.iter_rows(values_only=True)
    header = next(rows)
    positions = column_positions(header, report_key, table, tab)
    columns = TABLE_COLUMNS[table]
    problems = Problems()
    batch, read, imported, no_key = [], 0, 0, 0
    started = time.time()
    for row in rows:
        if row is None or all(v is None for v in row):
            continue
        read += 1
        values = {col: convert(col, row[pos] if pos < len(row) else None, problems)
                  for pos, col in positions}
        if values.get(key_column) is None:
            no_key += 1
            continue
        batch.append(tuple(values.get(c) for c in columns))
        imported += 1
        if len(batch) >= BATCH_SIZE:
            flush(cur, table, columns, batch)
            print(f"   {tab}: {imported:,} rows...", end="\r", flush=True)
    flush(cur, table, columns, batch)
    print(f"   {tab}: {imported:,} of {read:,} rows imported in {time.time() - started:.0f}s"
          + " " * 20)
    if no_key:
        print(f"   !  {no_key:,} row(s) skipped because {key_column} was empty")
    if problems.counts:
        detail = ", ".join(f"{c}: {n}" for c, n in problems.counts.items())
        print(f"   !  values that could not be converted (stored as blank/0): {detail}")
    return imported


def main(argv=None):
    parser = argparse.ArgumentParser(description="Transfer CONTAINER.xlsx into PostgreSQL.")
    parser.add_argument("path", nargs="?", default=DEFAULT_PATH, help="path of CONTAINER.xlsx")
    parser.add_argument("--replace", action="store_true",
                        help="delete everything in the 3 record tables first")
    parser.add_argument("--yes", action="store_true", help="do not ask for confirmation with --replace")
    args = parser.parse_args(argv)

    if not os.path.exists(args.path):
        raise SystemExit(f"File not found: {args.path}")

    init_schema()
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            existing = {}
            for _, _, table, _, _ in TABS:
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                existing[table] = cur.fetchone()[0]
            if any(existing.values()):
                summary = ", ".join(f"{t}: {n:,}" for t, n in existing.items())
                if not args.replace:
                    raise SystemExit(
                        f"The record tables already contain data ({summary}).\n"
                        "Importing again would create duplicates. Use --replace to wipe them first.")
                if not args.yes and input(
                        f"This will DELETE all rows in the 3 record tables ({summary}).\n"
                        "Type YES to continue: ").strip() != "YES":
                    raise SystemExit("Cancelled.")
                cur.execute("TRUNCATE formula_records, production_records, sales_records "
                            "RESTART IDENTITY")

            print(f"Reading {args.path} ...")
            wb = openpyxl.load_workbook(args.path, read_only=True, data_only=True)
            totals = {}
            for report_key, tab, table, key_column, _ in TABS:
                totals[table] = import_tab(cur, wb, report_key, tab, table, key_column)
            wb.close()

            print("\nChecking what was saved:")
            for _, _, table, key_column, date_column in TABS:
                cur.execute(f"SELECT COUNT(*), MIN({key_column}), MAX({key_column}), "
                            f"MIN({date_column}), MAX({date_column}) FROM {table}")
                count, kmin, kmax, dmin, dmax = cur.fetchone()
                status = "OK" if count == totals[table] else "MISMATCH"
                print(f"   {table}: {count:,} rows | {key_column} {kmin} to {kmax} | {dmin} to {dmax} [{status}]")
                if count != totals[table]:
                    raise SystemExit("Row count mismatch - nothing was saved.")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()

    print("\nDone. The container data is now in the database.")
    print("Customer names were imported as they are (trimmed). The app will ask you to confirm them\n"
          "the first time they appear in a report range. (Optional: the seed query in sql/setup.sql\n"
          "marks every imported name as already correct instead.)")


if __name__ == "__main__":
    main()
