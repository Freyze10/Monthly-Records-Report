"""Builds the report workbooks in memory (BytesIO); nothing is written to disk."""
import datetime
from io import BytesIO

import openpyxl
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from db.schema import BATCH_FORMULA, DATE_COLUMNS, EXPORT_LAYOUT

DATE_FORMAT = "MM/DD/YYYY"


def build_workbook_bytes(report_key, sheet_name, rows):
    """Return the .xlsx file content for one report."""
    layout = EXPORT_LAYOUT[report_key]
    columns = [col for col, _ in layout]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name

    ws.append([header for _, header in layout])
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")

    # "# batch get number" = first word of the "# per batch" note (same formula as before)
    note_letter = get_column_letter(columns.index("batch_note") + 1) if "batch_note" in columns else None

    widths = [len(header) for _, header in layout]
    for row_no, row in enumerate(rows, start=2):
        values = []
        for col in columns:
            if col == BATCH_FORMULA:
                values.append(f'=IFERROR(LEFT({note_letter}{row_no},FIND(" ",{note_letter}{row_no})-1), 0)')
            else:
                values.append(row[col])
        ws.append(values)
        for idx, col in enumerate(columns):
            value = values[idx]
            if col in DATE_COLUMNS and isinstance(value, datetime.date):
                ws.cell(row=row_no, column=idx + 1).number_format = DATE_FORMAT
            if col != BATCH_FORMULA and row_no < 500:
                widths[idx] = max(widths[idx], len(str(value)) if value is not None else 0)

    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = min(width + 2, 60)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
