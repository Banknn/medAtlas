"""A date recorded with a stated precision, never a fake exact day.

A year-only birth date is stored as the first day of that year *together with* its precision
(docs/DATA-MODEL.md section 4, rule 6), so it can never be mistaken for January 1st.
"""

import re
from dataclasses import dataclass
from datetime import date
from typing import Literal, get_args

Precision = Literal["year", "month", "day"]
PRECISIONS: tuple[str, ...] = get_args(Precision)

_FORMATS: dict[str, str] = {
    "year": r"[0-9]{4}",
    "month": r"[0-9]{4}-[0-9]{2}",
    "day": r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
}


@dataclass(frozen=True)
class PartialDate:
    """A date known only to `precision`. `start` is the first day of the period it names."""

    start: date
    precision: Precision

    @classmethod
    def parse(cls, value: str, precision: Precision) -> "PartialDate":
        """Parse `YYYY`, `YYYY-MM`, or `YYYY-MM-DD` as `precision` says. Raises ValueError."""
        if not re.fullmatch(_FORMATS[precision], value):
            raise ValueError(f"expected a {precision}-precision date")
        parts = [int(part) for part in value.split("-")]
        month = parts[1] if len(parts) > 1 else 1
        day = parts[2] if len(parts) > 2 else 1
        return cls(start=date(parts[0], month, day), precision=precision)

    def to_text(self) -> str:
        if self.precision == "year":
            return f"{self.start.year:04d}"
        if self.precision == "month":
            return f"{self.start.year:04d}-{self.start.month:02d}"
        return self.start.isoformat()
