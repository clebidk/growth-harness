"""Import a Search Console performance CSV export for general-search pages."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from growth_harness.textutil import mentions_brand

_KEY_COLUMNS = ("top queries", "query", "top pages", "page")


def _number(value: str) -> float:
    return float(value.replace(",", "").replace("%", "").strip() or 0)


def import_search_console(path: Path, brand: dict[str, Any] | None = None) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = {name.strip().lower(): name for name in reader.fieldnames or []}
        key = next((name for name in _KEY_COLUMNS if name in fields), None)
        missing = [name for name in ("clicks", "impressions", "position") if name not in fields]
        if key is None or missing:
            raise ValueError(f"not a Search Console export; columns found: {reader.fieldnames}")
        kind = "page" if "page" in key else "query"
        rows = []
        for raw in reader:
            label = raw[fields[key]].strip()
            row = {
                kind: label,
                "clicks": int(_number(raw[fields["clicks"]])),
                "impressions": int(_number(raw[fields["impressions"]])),
                "position": _number(raw[fields["position"]]),
            }
            if kind == "query" and brand:
                row["branded"] = mentions_brand(label, brand)
            rows.append(row)
    totals: dict[str, Any] = {
        "clicks": sum(row["clicks"] for row in rows),
        "impressions": sum(row["impressions"] for row in rows),
    }
    if kind == "query" and brand:
        totals["non_branded_clicks"] = sum(row["clicks"] for row in rows if not row["branded"])
        totals["non_branded_impressions"] = sum(row["impressions"] for row in rows if not row["branded"])
    return {"kind": kind, "rows": rows, "totals": totals}
