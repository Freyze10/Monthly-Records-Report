"""Formula report: TBL_FORMULA01 (header) + TBL_FORMULA02 (lines), joined on t_uid."""
import os

from db.config import DBF_PATH_SERVER
from utils.dbf_utils import open_table, truthy, to_int, to_date, num, text
from reports.base import ExtractResult


def extract_new(last_uid):
    """Return formula lines whose t_uid is higher than the last one saved in the database."""
    f1 = os.path.join(DBF_PATH_SERVER, "TBL_FORMULA01.dbf")
    f2 = os.path.join(DBF_PATH_SERVER, "TBL_FORMULA02.dbf")
    result = ExtractResult(last_key=last_uid)
    if not (os.path.exists(f1) and os.path.exists(f2)):
        result.message = "DBF files not found"
        return result

    headers = {}
    for rec in open_table(f1):
        if truthy(rec.get("t_deleted")):
            continue
        uid = to_int(rec.get("t_uid"))
        if uid is None or (last_uid is not None and uid <= last_uid):
            continue
        headers[uid] = {
            "date": to_date(rec.get("t_cmdate")),
            "customer": text(rec.get("t_customer")),
            "prodcode": text(rec.get("t_prodcode")),
        }
    if not headers:
        result.message = "No new records"
        return result

    # Warn when the UID sequence has holes (same check as the old program).
    uids = sorted(headers)
    start = last_uid + 1 if last_uid is not None else uids[0]
    missing = sorted(set(range(start, uids[-1] + 1)) - set(uids))
    if missing:
        shown = ", ".join(str(u) for u in missing[:10])
        result.warning = (
            f"Formula: gaps detected in the UID sequence ({start} to {uids[-1]}).\n"
            f"Missing {len(missing)} UIDs, including: {shown}{'...' if len(missing) > 10 else ''}\n\n"
            "Continue anyway?"
        )

    for rec in open_table(f2):
        if truthy(rec.get("t_deleted")):
            continue
        uid = to_int(rec.get("t_uid"))
        head = headers.get(uid)
        if head is None:
            continue
        result.rows.append({
            "formula_uid": uid,
            "formula_date": head["date"],
            "customer_name": head["customer"],
            "product_code": head["prodcode"],
            "material_code": text(rec.get("t_matcode")),
            "concentration": num(rec.get("t_con")),
            "is_deleted": False,
        })
    if not result.rows:
        result.message = "No new records"
    return result
