"""Progressive analysis by knowledge level (P2-3): display-only additions to the Situations view.

Standard library only, no network, no model. Everything here reads a finished
:class:`cmon.intelligence.CountryReport` and adds lines for the page. It never changes a
group, a situation, a recommendation, a review tier or a trigger.

Two additions:

- **Knowledge basis.** The report and each situation say which knowledge was used
  (catalogue, dictionaries, source registry, aliases) and which is missing. With no
  catalogue the line reads ``KNOWLEDGE_NONE``.
- **Occurred at the same time (no known relationship).** For each situation, the alerts of
  *other* situations in the same report (one country) within the correlation window of one
  of its alerts, where at least one of the two resources has no catalogue entry. Labelled
  TIME ONLY, confidence LOW, and never linked (R7.11, R8.7 stay). A pair of two catalogued
  resources is left out: the catalogue has already decided that pair.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Iterable

KNOWLEDGE_NONE = ("Knowledge used: none — application context, dependencies, root cause and business impact "
                  "need the catalogue")
FROM_ALERTS = ("From the alerts alone: duplicates, groups, episodes, flapping, recurrence watch and time-only "
               "co-occurrence (confidence LOW, never linked)")
TIME_ONLY_HEADING = "Occurred at the same time (no known relationship)"
TIME_ONLY_LINE = "No dependency is known between these; not linked."
TIME_ONLY_LABEL = "TIME ONLY"
TIME_ONLY_CONFIDENCE = "LOW"
MISSING_CATALOGUE = ("Catalogue (applications, components and dependencies): application context, "
                     "architecture-aware correlation, probable root cause and business impact stay UNKNOWN")
MISSING_DICTIONARY = ("Alert dictionary: conditions are matched on title words (BASE vocabulary), "
                      "not on defined conditions")
MISSING_SOURCES = ("Source registry: monitoring availability stays UNKNOWN and recoveries cannot be validated")
_KNOWLEDGE_PREFIXES = ("catalogue ", "dictionary ", "sources ", "aliases ")


def _has_catalogue(report: Any) -> bool:
    return any(v.startswith("catalogue ") and not v.startswith("catalogue none") for v in report.reference_versions)


def _groups_by_id(report: Any) -> dict[str, Any]:
    return {g.group_id: g for g in report.groups}


def unmapped_resources(report: Any) -> list[str]:
    """Resources with no catalogue entry: every resource without a catalogue, else those whose
    Affected applications line is the UNKNOWN "MAP" statement (intelligence._affected_applications)."""
    resources = sorted({g.resource_id for g in report.groups})
    if not _has_catalogue(report):
        return resources
    out: set[str] = set()
    for a in report.assessments:
        for st in a.affected_applications:
            if st.code == "MAP" and st.label.value == "UNKNOWN":
                rid = st.text.split(": not in catalogue", 1)[0]
                if rid in resources:
                    out.add(rid)
    return sorted(out)


def knowledge_basis(report: Any) -> dict[str, Any]:
    """The report-level knowledge statement: level, line, knowledge used and missing knowledge."""
    used = [v for v in report.reference_versions
            if v.startswith(_KNOWLEDGE_PREFIXES) and not v.startswith("catalogue none")]
    unmapped = unmapped_resources(report)
    missing: list[str] = []
    if not _has_catalogue(report):
        missing.append(MISSING_CATALOGUE)
    elif unmapped:
        missing.append(f"Catalogue entries for {len(unmapped)} resource(s): {', '.join(unmapped)} — application, "
                       f"dependencies, root cause and impact UNKNOWN for them; never linked by topology")
    if not any(v.startswith("dictionary ") for v in used):
        missing.append(MISSING_DICTIONARY)
    if not any(v.startswith("sources ") for v in used):
        missing.append(MISSING_SOURCES)
    level = "none" if not _has_catalogue(report) else ("full" if not missing else "partial")
    line = KNOWLEDGE_NONE if level == "none" else "Knowledge used: " + "; ".join(used)
    return {"level": level, "line": line, "used": used, "missing": missing, "from_alerts": FROM_ALERTS,
            "unmapped_resources": unmapped}


def _situation_knowledge(report: Any, a: Any, unmapped: set[str], groups: dict[str, Any]) -> dict[str, Any]:
    resources = sorted({groups[g].resource_id for g in a.situation.group_ids if g in groups})
    if not _has_catalogue(report):
        return {"line": KNOWLEDGE_NONE, "mapped": [], "unmapped": resources}
    cat = next(v for v in report.reference_versions if v.startswith("catalogue "))
    mapped = [r for r in resources if r not in unmapped]
    off = [r for r in resources if r in unmapped]
    parts = [f"Knowledge used: {cat} for {', '.join(mapped)}" if mapped else f"Knowledge used: {cat} (no resource "
             f"of this situation is in it)"]
    if off:
        parts.append(f"no catalogue entry for {', '.join(off)}: application, dependencies, root cause and impact "
                     f"UNKNOWN for them")
    return {"line": "; ".join(parts), "mapped": mapped, "unmapped": off}


def _window(report: Any) -> timedelta:
    cfg = getattr(report, "correlation_config", None)
    return getattr(cfg, "correlation_window", None) or timedelta(minutes=10)


def _alerts_of(a: Any, groups: dict[str, Any]) -> list[tuple[Any, str]]:
    return sorted(((al, groups[g].resource_id) for g in a.situation.group_ids if g in groups
                   for al in groups[g].alerts), key=lambda x: (x[0].timestamp, x[0].alert_id))


def time_only(report: Any) -> dict[str, list[dict[str, Any]]]:
    """Per situation key, the other situations' alerts that occurred within the correlation window
    of one of its alerts, where at least one of the two resources is not in the catalogue.
    Deterministic (sorted by situation key, then time and alert ID); one country by construction."""
    groups = _groups_by_id(report)
    unmapped = set(unmapped_resources(report))
    w = _window(report)
    members = {a.situation.situation_key: _alerts_of(a, groups) for a in report.assessments}
    out: dict[str, list[dict[str, Any]]] = {}
    for key in sorted(members):
        mine = members[key]
        rows = []
        for other in sorted(members):
            if other == key:
                continue
            hits = [(t, tr) for t, tr in members[other]
                    if any(abs(t.timestamp - s.timestamp) <= w and (sr in unmapped or tr in unmapped)
                           for s, sr in mine)]
            if not hits:
                continue
            ids = [t.alert_id for t, _ in hits]
            res = sorted({tr for _, tr in hits})
            first, last = hits[0][0].timestamp, hits[-1][0].timestamp
            span = first.strftime("%H:%M:%S") + ("" if first == last else "-" + last.strftime("%H:%M:%S"))
            rows.append({"situation_key": other, "alert_ids": ids, "resource_ids": res,
                         "label": TIME_ONLY_LABEL, "confidence": TIME_ONLY_CONFIDENCE,
                         "text": f"{other}: {len(ids)} alert(s) on {', '.join(res)} at {span}, within "
                                 f"{int(w.total_seconds() // 60)} min of this situation ({', '.join(ids)})"})
        out[key] = rows
    return out


def enrich_view(view: dict[str, Any], report: Any, display_only: bool = False) -> dict[str, Any]:
    """A copy of ``situations_view(report)`` with the knowledge basis and the time-only lists.
    ``display_only``: the store is not report-backed (raw-alert datasets), so the page shows the
    analysis but opens records from the briefing as before."""
    groups = _groups_by_id(report)
    unmapped = set(unmapped_resources(report))
    by_key = {a.situation.situation_key: a for a in report.assessments}
    tonly = time_only(report)
    sits = []
    for s in view["situations"]:
        a = by_key[s["situation_key"]]
        sits.append({**s, "knowledge": _situation_knowledge(report, a, unmapped, groups),
                     "time_only": {"heading": TIME_ONLY_HEADING, "line": TIME_ONLY_LINE,
                                   "empty": f"None within the {int(_window(report).total_seconds() // 60)} min "
                                            f"correlation window.",
                                   "items": tonly.get(s["situation_key"], [])}})
    out = {**view, "situations": sits, "knowledge": knowledge_basis(report)}
    if display_only:
        out["display_only"] = True
    return out


def briefing_alerts(items: Iterable[Any]) -> list[Any]:
    """Every alert of a briefing, once (the input of a display-only analysis)."""
    seen: dict[str, Any] = {}
    for it in items:
        for al in it.group.alerts:
            seen.setdefault(al.alert_id, al)
    return list(seen.values())
