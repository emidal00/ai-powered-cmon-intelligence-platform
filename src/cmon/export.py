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


# ---- Filtered exports (D-9): an export holds exactly what the filtered screen shows, and says so. ----
# Parameter -> label. The page (portal.html) applies the same rules with the same names and wording.
GAP_FILTERS = {"class": "classification", "type": "type", "confidence": "confidence"}
NOISE_FILTERS = {"source": "source", "severity": "severity", "application": "application"}
GAP_CLASSES = ("CONFIRMED_GAP", "POTENTIAL_GAP", "INSUFFICIENT_EVIDENCE", "MISSING_KNOWLEDGE")
CONFIDENCES = ("HIGH", "MEDIUM", "LOW")


def check_params(query: Mapping[str, str], allowed: Iterable[str]) -> None:
    """ValueError (the route answers 400) for any parameter the CSV route does not understand: a filter is
    never ignored silently."""
    extra = sorted(set(query) - set(allowed))
    if extra:
        raise ValueError(f"unknown parameter(s) for this export: {', '.join(extra)}; "
                         f"allowed: {', '.join(sorted(allowed))}")


def gap_filter(findings: Iterable[Mapping[str, Any]], params: Mapping[str, str]) -> list[Mapping[str, Any]]:
    cls, typ, conf = (params.get(k) or "" for k in ("class", "type", "confidence"))
    if cls and cls not in GAP_CLASSES:
        raise ValueError(f"class must be one of {', '.join(GAP_CLASSES)}")
    if conf and conf not in CONFIDENCES:
        raise ValueError(f"confidence must be one of {', '.join(CONFIDENCES)}")
    return [f for f in findings if (not cls or f.get("assessment_class") == cls) and (not typ or f.get("type") == typ)
            and (not conf or f.get("confidence") == conf)]


def noise_filter(findings: Iterable[Mapping[str, Any]], params: Mapping[str, str],
                 group_severity: Mapping[str, str]) -> list[Mapping[str, Any]]:
    """source: in scope.sources; application: in scope.application_ids (UNMAPPED = none mapped);
    severity: a group of the finding has a lead alert of that severity."""
    src, sev, app = (params.get(k) or "" for k in ("source", "severity", "application"))
    out = []
    for f in findings:
        sc = f.get("scope") or {}
        apps = sc.get("application_ids") or []
        if src and src not in (sc.get("sources") or []):
            continue
        if app and not (app in apps or (app == "UNMAPPED" and not apps)):
            continue
        if sev and sev not in {group_severity.get(g) for g in sc.get("group_ids") or []}:
            continue
        out.append(f)
    return out


def filter_comment(params: Mapping[str, str], labels: Mapping[str, str], shown: int, total: int,
                   noun: str = "findings") -> str:
    """'filter: classification=CONFIRMED_GAP type=all confidence=all; 3 of 28 findings', or
    'filter: none; 28 of 28 findings'. Space-separated, so the comment row needs no CSV quoting."""
    on = any(params.get(k) for k in labels)
    text = " ".join(f"{lab}={params.get(k) or 'all'}" for k, lab in labels.items()) if on else "none"
    return f"filter: {text}; {shown} of {total} {noun}"
