"""CSV export (contracts 7.4): RFC 4180, UTF-8, fixed column order from the cmon.finding/1 schema,
lists joined with ';', a formula-injection guard, and the country and window in the first comment row."""
from __future__ import annotations

import csv as _csv
import io
from collections.abc import Iterable, Mapping
from typing import Any

FINDING_COLUMNS = ("finding_id", "finding_key", "module", "type", "country", "title", "confidence", "method",
                   "assessment_class", "application_ids", "resource_ids", "sources", "group_ids", "rule_ids",
                   "recommendation", "action_kind", "evidence_refs", "knowledge_basis")
_RISKY = ("=", "+", "-", "@", "\t", "\r")


def guard(value: Any) -> str:
    """One cell as text: lists joined with ';'; a leading = + - @ tab or CR gets a ' prefix."""
    if value is None:
        s = ""
    elif isinstance(value, (list, tuple)):
        s = ";".join("" if v is None else str(v) for v in value)
    else:
        s = str(value)
    return "'" + s if s.startswith(_RISKY) else s


def _row(f: Mapping[str, Any]) -> list[str]:
    sc, rec = f.get("scope") or {}, f.get("recommendation") or {}
    vals = {**f, **{k: sc.get(k, []) for k in ("application_ids", "resource_ids", "sources", "group_ids", "rule_ids")},
            "recommendation": rec.get("text"), "action_kind": rec.get("action_kind"),
            "evidence_refs": [e.get("ref") for e in f.get("evidence") or ()]}
    return [guard(vals.get(c)) for c in FINDING_COLUMNS]


def rows_csv(header: Iterable[str], rows: Iterable[Iterable[Any]], comment: str | None = None) -> str:
    buf = io.StringIO()
    w = _csv.writer(buf, lineterminator="\r\n", quoting=_csv.QUOTE_MINIMAL)
    if comment is not None:
        w.writerow([guard("# " + comment)])
    w.writerow([guard(h) for h in header])
    for r in rows:
        w.writerow([guard(v) for v in r])
    return buf.getvalue()


def window_comment(country: str, window: Mapping[str, Any] | None) -> str:
    if not window:
        return f"country {country}; window: entire dataset"
    return f"country {country}; window {window.get('preset') or 'custom'} {window.get('from')} to {window.get('to')}"


def csv(findings: Iterable[Mapping[str, Any]], country: str = "", window: Mapping[str, Any] | None = None) -> str:
    """Findings as CSV, in the given (JSON) order."""
    return rows_csv(FINDING_COLUMNS, (_row(f) for f in findings), window_comment(country, window))


def breakdown_csv(b: Mapping[str, Any], country: str = "", window: Mapping[str, Any] | None = None) -> str:
    """Every breakdown row, one line per (dimension, key)."""
    head = ("dimension", "key", "problem_alerts", "problem_groups", "duplicates", "recovery_alerts", "reduction", "additive")
    rows = [(dim, r["key"], r["problem_alerts"], r["problem_groups"], r["duplicates"], r["recovery_alerts"],
             r["reduction"], d["additive"]) for dim, d in b["dimensions"].items() for r in d["rows"]]
    return rows_csv(head, rows, window_comment(country, window))
