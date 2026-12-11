"""The report flow, independent of the screens:
collect new records -> resolve customer names -> build the Excel files -> save the records."""
from db.repository import get_last_key, get_process_options, insert_rows
from reports import REPORT_ORDER, REPORTS
from services.customers import (apply_names, clean_name, find_unresolved, load_index,
                                save_decisions)
from utils.excel_export import build_workbook_bytes


def collect_new_records(conn, report_keys, progress=None):
    """Read the DBF files and keep only the records after the last ID saved in the database."""
    results = {}
    for key in REPORT_ORDER:
        if key not in report_keys:
            continue
        report = REPORTS[key]
        if progress:
            progress(f"Reading {report.label} records...")
        last_key = get_last_key(conn, report.table, report.key_column)
        results[key] = report.extract(last_key)
    return results


def resolve_customers(conn, results, ask_user):
    """Make every customer name correct.

    ask_user(items, index, process_options) shows the dialog and returns the decisions,
    or None if the user cancelled. Returns the decisions saved ([] if nothing was asked),
    or None when cancelled.
    """
    all_names, sales_names = set(), set()
    for key, result in results.items():
        for row in result.rows:
            name = clean_name(row["customer_name"])
            if name:
                all_names.add(name)
                if key == "sales":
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


def build_attachments(results):
    """[(file name, xlsx bytes)] for every report that has rows."""
    attachments = []
    for key in REPORT_ORDER:
        result = results.get(key)
        if result and result.rows:
            report = REPORTS[key]
            attachments.append((report.file_name,
                                build_workbook_bytes(key, report.sheet_name, result.rows)))
    return attachments


def save_records(conn, results):
    """Insert the rows into their tables (no commit). Returns {report key: row count}."""
    return {key: insert_rows(conn, REPORTS[key].table, result.rows)
            for key, result in results.items()}
