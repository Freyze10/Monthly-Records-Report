"""Audit trail: write entries, search them (Admin only) and export them to Excel."""
import sys

import openpyxl
from openpyxl.styles import Alignment, Font

from db.database import get_connection

HEADERS = ["Timestamp", "Username", "Action", "Details", "Department"]


def log(action, details="", user_id=None):
    log_many(user_id, [(action, details)])


def log_many(user_id, entries):
    """Write several entries with one connection. Never raises: auditing must not break the app."""
    if not entries:
        return
    try:
        conn = get_connection()
        try:
            with conn, conn.cursor() as cur:
                for action, details in entries:
                    cur.execute(
                        "INSERT INTO audit_trail (user_id, action, details) VALUES (%s, %s, %s)",
                        (user_id, action[:50], details),
                    )
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001
        print(f"Audit log failed: {exc}", file=sys.stderr)


def require_admin(user):
    if not user or user.get("department") != "Admin":
        raise PermissionError("Only the Admin department can view the audit trail.")


def _like(text):
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


_WHERE = """
    WHERE (%(q)s = '' OR a.action ILIKE %(p)s OR a.details ILIKE %(p)s
           OR u.username ILIKE %(p)s OR u.department ILIKE %(p)s
           OR TO_CHAR(a.timestamp, 'YYYY-MM-DD HH24:MI:SS') ILIKE %(p)s)
"""


def search(user, text="", limit=500, before=None, with_total=True):
    """Return (rows, total_matches); newest first.

    limit=None returns every match. `before=(timestamp, id)` returns only entries older than that
    one (used to load the next chunk while scrolling). The total is only counted when with_total.
    Each row: (timestamp, username, action, details, department, id).
    """
    require_admin(user)
    text = (text or "").strip()
    params = {"q": text, "p": _like(text), "limit": limit}
    base = "FROM audit_trail a LEFT JOIN users u ON u.id = a.user_id " + _WHERE
    older_than = ""
    if before is not None:
        params["b_ts"], params["b_id"] = before
        older_than = " AND (a.timestamp, a.id) < (%(b_ts)s, %(b_id)s)"
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            total = None
            if with_total:
                cur.execute("SELECT COUNT(*) " + base, params)
                total = cur.fetchone()[0]
            sql = (
                "SELECT a.timestamp, COALESCE(u.username, ''), a.action, "
                "COALESCE(a.details, ''), COALESCE(u.department, ''), a.id "
                + base + older_than + " ORDER BY a.timestamp DESC, a.id DESC"
            )
            if limit is not None:
                sql += " LIMIT %(limit)s"
            cur.execute(sql, params)
            rows = cur.fetchall()
    finally:
        conn.close()
    return rows, total


def export_xlsx(rows, path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "audit_trail"
    ws.append(HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    for ts, username, action, details, department, *_ in rows:
        ws.append([ts.strftime("%Y-%m-%d %H:%M:%S"), username, action, details, department])
    for col, width in zip("ABCDE", (20, 18, 24, 80, 14)):
        ws.column_dimensions[col].width = width
    wb.save(path)
