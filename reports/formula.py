"""Formula report: TBL_FORMULA01 (header) + TBL_FORMULA02 (lines), joined on t_uid."""
import os

from db.config import DBF_PATH_SERVER
from utils.dbf_utils import open_table, truthy, to_int, to_date, num, text
from reports.base import ExtractResult


def extract_new(date_from, date_to, existing_keys):
    """Formula lines dated inside the range whose t_uid is not in the database yet."""
    f1 = os.path.join(DBF_PATH_SERVER, "TBL_FORMULA01.dbf")
    f2 = os.path.join(DBF_PATH_SERVER, "TBL_FORMULA02.dbf")
    result = ExtractResult()
    if not (os.path.exists(f1) and os.path.exists(f2)):
        result.message = "DBF files not found"
        return result

    headers = {}          # new headers only
    in_range = set()      # every (non-deleted) UID dated inside the range, saved or new
    for rec in open_table(f1):
        if truthy(rec.get("t_deleted")):
            continue
        uid = to_int(rec.get("t_uid"))
        rd = to_date(rec.get("t_cmdate"))
        if uid is None or rd is None or not (date_from <= rd <= date_to):
            continue
        in_range.add(uid)
        if uid in existing_keys:
            continue
        headers[uid] = {
            "date": rd,
            "customer": text(rec.get("t_customer")),
            "prodcode": text(rec.get("t_prodcode")),
        }
    if not headers:
        result.message = "No new records"
        return result

    # Warn when the new UIDs have holes in their sequence (same check as the old program).
    new_uids = sorted(headers)
    missing = [u for u in range(new_uids[0], new_uids[-1] + 1) if u not in in_range]
    if missing:
        shown = ", ".join(str(u) for u in missing[:10])
        result.warning = (
            f"Formula: gaps detected in the UID sequence ({new_uids[0]} to {new_uids[-1]}).\n"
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
