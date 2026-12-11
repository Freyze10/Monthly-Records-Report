"""Small helpers for reading the legacy DBF tables."""
import datetime

from dbfread import DBF

TRUE_VALUES = {"T", "Y", "YES", "TRUE", "1"}


def open_table(path):
    return DBF(path, lowernames=True, char_decode_errors="ignore")


def truthy(value):
    """One shared rule for DBF flags such as deleted / cancelled."""
    if value is True:
        return True
    if value is None or value is False:
        return False
    return str(value).strip().upper() in TRUE_VALUES


def first_value(record, keys):
    """Return the first field that exists in the record (field names vary between tables)."""
    for key in keys:
        if key in record:
            return record[key]
    return None


def to_int(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(float(str(value).strip()))
    except (ValueError, TypeError):
        return None


def to_date(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    return None


def num(value, default=0.0):
    if value is None or isinstance(value, bool):
        return default
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def text(value):
    return "" if value is None else str(value).strip()
