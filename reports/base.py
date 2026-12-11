from dataclasses import dataclass, field


@dataclass
class ExtractResult:
    """Records of one report for the chosen date range."""
    rows: list = field(default_factory=list)            # NEW records: in the range, not yet in the database
    existing_rows: list = field(default_factory=list)   # records already saved in the database for the range
    message: str = ""                                   # why nothing new was found (DBF missing, etc.)
    warning: str = ""                                   # something the user should confirm before continuing
