"""CSV export helpers for values originating in public source documents."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Mapping, Sequence
from typing import Any


_FORMULA_PREFIXES = ("=", "+", "-", "@")
_CONTROL_PREFIXES = ("\t", "\r", "\n")


def safe_csv_cell(value: Any) -> Any:
    """Neutralize spreadsheet formulas in untrusted string cells.

    Numeric values remain numeric. String cells with formula prefixes after
    common leading whitespace, or leading spreadsheet control characters,
    receive an apostrophe so spreadsheet applications treat them as text.
    """
    if not isinstance(value, str):
        return value
    if value.startswith(_CONTROL_PREFIXES) or value.lstrip(" \t\r\n").startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def opportunities_to_csv(
    items: Iterable[Mapping[str, Any]], fields: Sequence[str]
) -> str:
    """Serialize opportunity rows while neutralizing untrusted text cells."""
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(fields), extrasaction="ignore")
    writer.writeheader()
    for item in items:
        writer.writerow({field: safe_csv_cell(item.get(field)) for field in fields})
    return stream.getvalue()
