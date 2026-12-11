"""The report flow, independent of the screens:
collect records for a date range -> resolve customer names -> build the Excel files -> save new records."""
from db.repository import (fetch_rows_in_range, find_saved_keys, get_existing_keys,
                           get_process_options, insert_rows)
from reports import REPORT_ORDER, REPORTS
from services.customers import (apply_names, clean_name, find_unresolved, load_index,
                                save_decisions)
from utils.excel_export import build_workbook_bytes


def collect_new_records(conn, report_keys, date_from, date_to, progress=None):
    """For each report: the records already saved for the date range (existing_rows) plus the
    DBF records in the range that are not in the database yet (rows)."""
    results = {}
    for key in REPORT_ORDER:
        if key not in report_keys:
            continue
        report = REPORTS[key]
        if progress:
            progress(f"Reading {report.label} records...")
        existing_keys = get_existing_keys(conn, report.table, report.key_column)
        result = report.extract(date_from, date_to, existing_keys)
        result.existing_rows = fetch_rows_in_range(
            conn, report.table, report.date_column, report.key_column, date_from, date_to)
        results[key] = result
    return results


def resolve_customers(conn, results, ask_user):
    """Make every customer name uniform (saved and new records alike).

    ask_user(items, index, process_options) shows the dialog and returns the decisions,
    or None if the user cancelled. Returns the decisions saved ([] if nothing was asked),
    or None when cancelled. The process is only asked for customers of NEW sales records.
    """
    all_names, sales_names = set(), set()
    for key, result in results.items():
        for row in result.rows + result.existing_rows:
            name = clean_name(row["customer_name"])
            if name:
                all_names.add(name)
        if key == "sales":
            for row in result.rows:
                name = clean_name(row["customer_name"])
                if name:
                    sales_names.add(name)

    index = load_index(conn)
    items = find_unresolved(all_names, sales_names, index)
    decisions = []
    if items:
        decisions = ask_user(items, index, get_process_options(conn))
        if decisions is None:
            return None
        save_decisions(conn, decisions)
        index = load_index(conn)
    apply_names(results, index)
    return decisions


def report_rows(key, result):
    """Saved + new records of one report, in key order."""
    key_column = REPORTS[key].key_column
    rows = result.existing_rows + result.rows
    rows.sort(key=lambda r: r[key_column] if r[key_column] is not None else -1)
    return rows


def build_attachments(results):
    """[(file name, xlsx bytes)] for every report that has rows."""
    attachments = []
    for key in REPORT_ORDER:
        result = results.get(key)
        if result is None:
            continue
        rows = report_rows(key, result)
        if rows:
            report = REPORTS[key]
            attachments.append((report.file_name, build_workbook_bytes(key, report.sheet_name, rows)))
    return attachments


def save_records(conn, results):
    """Insert only the NEW rows into their tables (no commit). Returns {report key: new row count}."""
    return {key: insert_rows(conn, REPORTS[key].table, result.rows)
            for key, result in results.items()}


def row_counts(results):
    """{report key: (total rows in the report, how many of them are new)}"""
    return {key: (len(result.rows) + len(result.existing_rows), len(result.rows))
            for key, result in results.items()}


def lock_and_find_conflicts(conn, results):
    """Run just before saving: lock the tables that will get new rows (so two senders cannot save
    at the same moment) and report new records somebody else saved since Generate.

    Returns {report key: [keys already saved]} - empty when it is safe to continue.
    """
    with conn.cursor() as cur:
        cur.execute("SET LOCAL lock_timeout = '30s'")
        for key, result in results.items():
            if result.rows:
                cur.execute(f"LOCK TABLE {REPORTS[key].table} IN SHARE ROW EXCLUSIVE MODE")
    conflicts = {}
    for key, result in results.items():
        if not result.rows:
            continue
        report = REPORTS[key]
        keys = {row[report.key_column] for row in result.rows}
        saved = find_saved_keys(conn, report.table, report.key_column, keys)
        if saved:
            conflicts[key] = sorted(saved)
    return conflicts
