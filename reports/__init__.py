"""Registry of the three reports."""
from dataclasses import dataclass
from typing import Callable

from reports import formula, production, sales


@dataclass(frozen=True)
class ReportDef:
    key: str
    label: str
    file_name: str          # attachment name
    sheet_name: str
    table: str              # database table holding the records
    key_column: str         # business key used to tell which records are already saved
    date_column: str        # date used by the Date From / Date To range
    extract: Callable       # extract(date_from, date_to, existing_keys) -> ExtractResult


REPORTS = {
    "formula": ReportDef("formula", "Formula", "prod_formula.xlsx", "prod_formula",
                         "formula_records", "formula_uid", "formula_date", formula.extract_new),
    "production": ReportDef("production", "Production", "prod_data.xlsx", "prod_data",
                            "production_records", "production_id", "production_date",
                            production.extract_new),
    "sales": ReportDef("sales", "Sales", "sales_data.xlsx", "sales_data",
                       "sales_records", "dr_number", "dr_date", sales.extract_new),
}
REPORT_ORDER = ["formula", "production", "sales"]
