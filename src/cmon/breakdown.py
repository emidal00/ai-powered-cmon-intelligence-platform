"""Noise breakdowns (contracts 7.3, WS1 spec section 2): counts by country, application, component,
source, severity and category, from the groups ``analyse()`` already formed. Nothing is regrouped.

Per row: P problem alerts, G problem groups, D = P - G duplicates collapsed, R recovery alerts, and the
number of findings of each noise type whose scope touches the row.

- A group counts in G under its **lead alert's** value; each alert counts in P and R under its own
  value. So D = P - G holds per row and every dimension sums exactly to the totals.
- A value the data does not give goes to ``UNMAPPED``; nothing is dropped.
- Application and component need the Knowledge Base: with none, every row is ``UNMAPPED``. A resource in several
  applications counts in each, so that dimension is marked ``additive: false``.
Standard library only; deterministic (rows sorted by key)."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

SCHEMA = "cmon.breakdown/1"
UNMAPPED = "UNMAPPED"
DIMENSIONS = ("country", "application", "component", "source", "severity", "category")
COUNTS = ("problem_alerts", "problem_groups", "duplicates", "recovery_alerts")
NOISE_TYPES = ("DUPLICATE", "REPETITIVE", "STORM", "FLAPPING", "SELF_RECOVERED", "FALSE_POSITIVE_CANDIDATE")


def _apps_by_resource(kb: Mapping[str, Any] | None) -> dict[str, list[str]] | None:
    """None when no Knowledge Base is given (application and component then read UNMAPPED)."""
    if not kb or not kb.get("available", True):
        return None
    return {c["resource_id"]: sorted(c.get("application_ids") or []) for c in kb.get("components", ())}


def _value(dim: str, alert: Any, apps: dict[str, list[str]]) -> list[str]:
    if dim == "country":
        return [alert.country or UNMAPPED]
    if dim == "application":
        return (apps or {}).get(alert.resource_id) or [UNMAPPED]
    if dim == "component":  # a catalogued component needs the KB (Adam's ruling): UNMAPPED without it
        return [alert.resource_id or UNMAPPED] if apps is not None else [UNMAPPED]
    if dim == "source":
        return [alert.source or UNMAPPED]
    if dim == "severity":
        return [alert.severity.name if alert.severity is not None else UNMAPPED]
    return [alert.category.value if alert.category is not None else UNMAPPED]


def _row(key: str) -> dict[str, Any]:
    return {"key": key, **{c: 0 for c in COUNTS}, "findings": {t: 0 for t in NOISE_TYPES}}


def aggregate(findings: Iterable[Mapping[str, Any]], groups: Iterable[Any], kb: Mapping[str, Any] | None = None) -> dict:
    """``{schema, knowledge, totals, dimensions: {dim: {additive, note, rows}}}``. ``groups`` are the
    report's AlertGroups; ``kb`` is ``kb_view`` output or None; ``findings`` are cmon.finding/1 dicts."""
    groups = list(groups)
    findings = list(findings)
    apps = _apps_by_resource(kb)
    by_group = {g.group_id: g for g in groups}
    totals = {c: 0 for c in COUNTS}
    for g in groups:
        if g.is_recovery:
            totals["recovery_alerts"] += len(g.alerts)
        else:
            totals["problem_alerts"] += len(g.alerts)
            totals["problem_groups"] += 1
    totals["duplicates"] = totals["problem_alerts"] - totals["problem_groups"]
    out: dict[str, Any] = {}
    for dim in DIMENSIONS:
        rows: dict[str, dict[str, Any]] = {}
        for g in groups:
            for a in g.alerts:
                for v in _value(dim, a, apps):
                    r = rows.setdefault(v, _row(v))
                    r["recovery_alerts" if g.is_recovery else "problem_alerts"] += 1
            if not g.is_recovery:
                for v in _value(dim, g.lead_alert, apps):
                    rows.setdefault(v, _row(v))["problem_groups"] += 1
        for f in findings:
            if f.get("type") not in NOISE_TYPES:
                continue
            hit: set[str] = set()
            for gid in (f.get("scope") or {}).get("group_ids", ()):
                if gid in by_group:
                    hit.update(_value(dim, by_group[gid].lead_alert, apps))
            if not hit:  # a finding scoped by resource only
                for rid in (f.get("scope") or {}).get("resource_ids", ()):
                    lead = next((g.lead_alert for g in groups if g.resource_id == rid), None)
                    if lead is not None:
                        hit.update(_value(dim, lead, apps))
            for v in hit:
                rows.setdefault(v, _row(v))["findings"][f["type"]] += 1
        for r in rows.values():
            r["duplicates"] = r["problem_alerts"] - r["problem_groups"]
            r["reduction"] = round(1 - r["problem_groups"] / r["problem_alerts"], 3) if r["problem_alerts"] else "n/a"
        additive = dim != "application"
        note = ("" if additive else
                ("needs the Knowledge Base catalogue: every row is UNMAPPED" if apps is None else
                 "a resource in several applications counts in each: overlapping, not additive"))
        out[dim] = {"additive": additive, "note": note, "rows": sorted(rows.values(), key=lambda r: r["key"])}
    return {"schema": SCHEMA, "knowledge": "NONE" if apps is None else "KB", "totals": totals, "dimensions": out,
            "method": "RULE-BASED", "attribution": "groups by lead alert; alerts by their own value"}


def check_sums(b: Mapping[str, Any]) -> list[str]:
    """The additive dimensions whose rows do not sum to the totals (empty when all reconcile)."""
    bad = []
    for dim, d in b["dimensions"].items():
        if d["additive"] and any(sum(r[c] for r in d["rows"]) != b["totals"][c] for c in COUNTS):
            bad.append(dim)
    return bad
