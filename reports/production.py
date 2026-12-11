"""Production report: TBL_PROD01 (header) + TBL_PROD02 (lines), joined on t_prodid."""
import os

from db.config import DBF_PATH_SERVER
from utils.dbf_utils import open_table, truthy, to_int, to_date, num, text
from reports.base import ExtractResult


def extract_new(date_from, date_to, existing_keys):
    """Production lines dated inside the range whose t_prodid is not in the database yet."""
    f1 = os.path.join(DBF_PATH_SERVER, "TBL_PROD01.dbf")
    f2 = os.path.join(DBF_PATH_SERVER, "TBL_PROD02.dbf")
    result = ExtractResult()
    if not (os.path.exists(f1) and os.path.exists(f2)):
        result.message = "DBF files not found"
        return result

    headers = {}
    for rec in open_table(f1):
        if truthy(rec.get("t_deleted")):
            continue
        pid = to_int(rec.get("t_prodid"))
        rd = to_date(rec.get("t_cdate"))
        if pid is None or rd is None or not (date_from <= rd <= date_to) or pid in existing_keys:
            continue
        headers[pid] = {
            "customer": text(rec.get("t_customer")),
            "prodcode": text(rec.get("t_prodcode")),
            "dosage": num(rec.get("t_ld")),
            "date": rd,
            "note": text(rec.get("t_note")),
            "qty_batch": num(rec.get("t_qtybatch")),
        }
    if not headers:
        result.message = "No new records"
        return result

    for rec in open_table(f2):
        if truthy(rec.get("t_deleted")):
            continue
        pid = to_int(rec.get("t_prodid"))
        head = headers.get(pid)
        if head is None:
            continue
        result.rows.append({
            "production_id": pid,
            "production_id_02": pid,
            "customer_name": head["customer"],
            "product_code": head["prodcode"],
            "dosage": head["dosage"],
            "sequence_no": to_int(rec.get("t_seq")) or 0,
            "material_code": text(rec.get("t_matcode")),
            "weight": num(rec.get("t_wt")),
            "is_deleted": False,
            "production_date": head["date"],
            "batch_note": head["note"],
            "qty_per_batch": head["qty_batch"],
        })
    if not result.rows:
        result.message = "No new records"
    return result
