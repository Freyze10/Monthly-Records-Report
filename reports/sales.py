"""Sales report: tbl_delivery01 (header) + tbl_delivery02 (lines), joined on t_drnum."""
import os

from db.config import DBF_PATH_SALES
from utils.dbf_utils import open_table, truthy, first_value, to_int, to_date, num, text
from reports.base import ExtractResult

DATE_FIELDS = ["t_billingdate", "t_billingd", "t_date"]
TOTAL_FIELDS = ["t_extension", "t_extensio", "t_total"]
CANCEL_FIELDS = ["t_cancelled", "t_cancelle", "t_cancel", "cancelled"]


def extract_new(date_from, date_to, existing_keys):
    """Delivery lines billed inside the range whose DR number is not in the database yet.

    customer_process is left empty here; it is filled in after the customer names are resolved.
    """
    f1 = os.path.join(DBF_PATH_SALES, "tbl_delivery01.dbf")
    f2 = os.path.join(DBF_PATH_SALES, "tbl_delivery02.dbf")
    result = ExtractResult()
    if not (os.path.exists(f1) and os.path.exists(f2)):
        result.message = "DBF files not found"
        return result

    headers = {}
    for rec in open_table(f1):
        dr = to_int(rec.get("t_drnum"))
        rd = to_date(first_value(rec, DATE_FIELDS))
        if dr is None or rd is None or not (date_from <= rd <= date_to) or dr in existing_keys:
            continue
        headers[dr] = {
            "date": rd,
            "customer": text(rec.get("t_customer")),
            "salesman": text(rec.get("t_salesp")),
            "cancelled": truthy(first_value(rec, CANCEL_FIELDS)),
        }
    if not headers:
        result.message = "No new records"
        return result

    for rec in open_table(f2):
        if truthy(rec.get("t_deleted")):
            continue
        dr = to_int(rec.get("t_drnum"))
        head = headers.get(dr)
        if head is None:
            continue
        result.rows.append({
            "dr_number": dr,
            "dr_date": head["date"],
            "customer_name": head["customer"],
            "quantity": num(rec.get("t_qty")),
            "product_code": text(rec.get("t_prodcode")),
            "price_per_kg": num(rec.get("t_price")),
            "total_amount": num(first_value(rec, TOTAL_FIELDS)),
            "is_cancelled": head["cancelled"],
            "sequence_no": to_int(rec.get("t_seq")) or 0,
            "salesman": head["salesman"],
            "customer_process": "",
        })
    if not result.rows:
        result.message = "No new records"
    return result
