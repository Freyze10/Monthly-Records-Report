from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ExtractResult:
    """New records found in the DBF files for one report."""
    rows: list = field(default_factory=list)   # dicts keyed by database column name
    last_key: Optional[int] = None             # highest key already in the database (None = table empty)
    message: str = ""                          # why nothing was found (DBF missing, etc.)
    warning: str = ""                          # something the user should confirm before continuing
