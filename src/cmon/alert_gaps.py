"""Alert Gap Analysis v1 (WS2; contracts.md section 7; Abd's ws2-alert-gaps-spec.md G-1..G-20).

``assess(defined_alerts, report, kb, window)`` -> ``cmon.alert-gaps/1``: Defined Alerts against the Knowledge
Base and the alerts observed in an analysis window. Finding types: COVERAGE_MISSING, COMPONENT_UNMONITORED,
RULE_DUPLICATE, RULE_CONFLICT, THRESHOLD_SUSPECT, RULE_SILENT, BLIND_SPOT, ENHANCEMENT, each a ``cmon.finding/1``
with exactly one assessment class (MISSING_KNOWLEDGE, INSUFFICIENT_EVIDENCE, POTENTIAL_GAP, CONFIRMED_GAP, first
that applies wins), evidence with versions, confidence, affected application and component, potential impact
(from knowledge only), a recommendation and the missing information.

* Recommendations only; nothing changes monitoring configuration, alerts, groups, situations, tiers or the ledger.
* Knowledge comes only from ``kb.kb_view`` / ``kb.build_enrichment``; alerts, episodes and M-items only from the
  ``analyse()`` report, filtered to the window here.
* Matching follows the MI ladder (BR 10.4): ML-1 (source + rule ID, HIGH), ML-2 (source + resource + condition,
  exactly one, MEDIUM), ML-A (several qualify: not matched, candidates listed), ML-0 (none). A definition that names
  no source can only match at "ML-2s" (resource + condition, LOW). ML-3 (title tokens) is not used in v1.
* Silence is never "ineffective". Silence alone gives one INSUFFICIENT_EVIDENCE summary per source ("not proven to
  work"). Related alerts raise a rule to POTENTIAL_GAP at most. CONFIRMED_GAP for a silent rule needs the rule's own
  trigger validated against telemetry in the window: metric, operator and threshold, duration, and readings on the
  rule's target meeting it for the full duration (Owner, 2026-12-24).
* No history prerequisite: a short window says what it cannot show.

Standard library only; deterministic; no network; no clock.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping

from cmon import findings as fx
from cmon.gcpause import paused
from cmon.models import Severity

SCHEMA = "cmon.alert-gaps/1"
RULE_VERSION = "alert-gaps v1"
TYPES = ("BLIND_SPOT", "COMPONENT_UNMONITORED", "COVERAGE_MISSING", "ENHANCEMENT", "RULE_CONFLICT",
         "RULE_DUPLICATE", "RULE_SILENT", "THRESHOLD_SUSPECT")
CLASSES = ("MISSING_KNOWLEDGE", "INSUFFICIENT_EVIDENCE", "POTENTIAL_GAP", "CONFIRMED_GAP")  # precedence order
CLASS_CONFIDENCE = {"MISSING_KNOWLEDGE": "LOW", "INSUFFICIENT_EVIDENCE": "LOW", "POTENTIAL_GAP": "MEDIUM",
                    "CONFIRMED_GAP": "HIGH"}
UNMAPPED = "UNMAPPED"
NO_CATALOGUE = "UNKNOWN (no catalogue)"
PRESETS = {"15m": timedelta(minutes=15), "30m": timedelta(minutes=30), "1h": timedelta(hours=1),
           "2h": timedelta(hours=2), "24h": timedelta(hours=24)}
OPERATIONAL_DEFAULT = "2h"
_RANK = {"TIER1": 3, "TIER2": 2, "TIER3": 1}


@dataclass(frozen=True)
class GapConfig:
    """Defaults from the spec and Adam's confirmation (2026-12-24); every value is echoed in the response."""
    max_hops: int = 2                      # MC-2 blind spots
    peer_share: float = 0.75               # MC-1 peer variant (not run in v1)
    cofire_seconds: int = 60               # MC-7 behavioural duplicate
    cofire_share: float = 0.80
    min_episodes: int = 5                  # MC-6 and MC-7: episodes inside the window
    noisy_per_day: float = 20.0            # MC-6 rate part, only when the window is at least 1 day
    transient_share: float = 0.50          # MC-6 share of episodes recovered within transient_max
    transient_max_minutes: int = 15
    percent_max: Decimal = Decimal(100)    # a percent metric cannot exceed this

    def echo(self) -> dict:
        return {"max_hops": self.max_hops, "peer_share": self.peer_share, "cofire_seconds": self.cofire_seconds,
                "cofire_share": self.cofire_share, "min_episodes": self.min_episodes,
                "noisy_per_day": self.noisy_per_day, "transient_share": self.transient_share,
                "transient_max_minutes": self.transient_max_minutes}


# --------------------------------------------------------------------------------------
# Window (contracts 3.6); local until cmon.window lands, same semantics
# --------------------------------------------------------------------------------------


def _ts(text: Any) -> datetime:
    if isinstance(text, datetime):
        dt = text
    else:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"{text!r} needs a time zone (UTC, ending in Z)")
    return dt.astimezone(timezone.utc)


def _z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_window(query: Mapping[str, str] | str | None, as_of: datetime, *, mode: str = "operational",
                 earliest: datetime | None = None) -> dict:
    """The window echo, parsed by ``cmon.window`` (the same presets, boundaries and error messages as
    /api/noise; ``WindowError`` is a ValueError, so routes answer 400). No window: the mode default
    (operational: ``window.default_query``, the last 2 h before ``as_of``; uploaded: the whole dataset)."""
    from cmon import window as W
    if isinstance(query, str):
        query = {"window": query}
    q = {k: v for k, v in (query or {}).items() if k in ("window", "from", "to", "as_of") and v is not None}
    full = q.get("window") == "full" and not ("from" in q or "to" in q)  # the whole dataset, as PortalData.noise
    if W.wants_window(q) and not full:
        return {**W.parse_window(q, as_of).to_dict(), "defaulted": False}
    if full or mode == W.UPLOADED:
        start = earliest if earliest is not None and earliest < as_of else as_of - timedelta(seconds=1)
        return {**W.AnalysisWindow(start.astimezone(timezone.utc), as_of.astimezone(timezone.utc)).to_dict(),
                "kind": "full", "defaulted": not full,
                "note": "whole dataset (window=full)" if full else "whole dataset (uploaded mode)"}
    return {**W.parse_window(W.default_query(mode), as_of).to_dict(), "defaulted": True}


def _dur(td: timedelta) -> str:
    mins = int(td.total_seconds() // 60)
    if mins >= 1440 and mins % 1440 == 0:
        return f"{mins // 1440} d"
    if mins >= 60 and mins % 60 == 0:
        return f"{mins // 60} h"
    return f"{mins} min"


def _dec(v: Any) -> Decimal | None:
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


# --------------------------------------------------------------------------------------
# Knowledge context (cmon.kb/1 only)
# --------------------------------------------------------------------------------------


class _KB:
    def __init__(self, kb: dict | None) -> None:
        self.kb = kb or {}
        self.country = self.kb.get("country")
        self.ref = self.kb.get("catalogue_ref")
        self.apps = {a["application_id"]: a for a in self.kb.get("applications", [])}
        self.comps = {c["resource_id"]: c for c in self.kb.get("components", [])}
        self.providers: dict[str, list[str]] = {}
        for e in self.kb.get("edges", []):
            if e["status"] == "DOCUMENTED":
                self.providers.setdefault(e["from"], []).append(e["to"])

    def resolve(self, name: Any) -> str | None:
        if not isinstance(name, str) or not name or name == "UNKNOWN":
            return None
        if name in self.comps:
            return name
        short = name.split(".", 1)[0]
        return short if short in self.comps else None

    def affected(self, rid: str | None) -> dict:
        if not self.ref:
            return {"application": NO_CATALOGUE, "component": rid or NO_CATALOGUE}
        c = self.comps.get(rid or "")
        apps = sorted(c["application_ids"]) if c else []
        return {"application": ";".join(apps) if apps else UNMAPPED, "component": rid if c else UNMAPPED}

    def apps_of(self, rid: str | None) -> list[str]:
        c = self.comps.get(rid or "")
        return sorted(c["application_ids"]) if c else []

    def impact(self, rids: Iterable[str]) -> dict:
        apps = sorted({a for r in rids for a in self.apps_of(r) if a in self.apps})
        if not apps:
            return {"label": "UNKNOWN", "text": "Potential impact UNKNOWN: no documented application mapping",
                    "refs": [], "customer_impact": "UNKNOWN"}
        parts = []
        for aid in apps:
            a = self.apps[aid]
            svc = f", services {', '.join(a['services'])}" if a.get("services") else ""
            parts.append(f"{a['name']} ({aid}, {a['criticality']}, "
                         f"{'customer-facing not documented' if isinstance(a['customer_facing'], str) else 'customer-facing' if a['customer_facing'] else 'not customer-facing'}{svc})")
        return {"label": "potential (from knowledge)", "text": "Potential (from knowledge): " + "; ".join(parts),
                "refs": [f"{aid}@{self.ref}" for aid in apps], "customer_impact": "UNKNOWN"}

    def criticality(self, rid: str) -> int:
        return max((_RANK.get(self.apps[a]["criticality"], 0) for a in self.apps_of(rid) if a in self.apps), default=0)


def _rule_text(r: dict) -> str:
    thr = r.get("threshold")
    if isinstance(thr, dict):
        cond = f"{thr['operator']} {thr['value']}" + (f" for {thr['duration_minutes']} min"
                                                      if thr.get("duration_minutes") else " (duration missing)")
    else:
        cond = "threshold not parseable"
    state = {True: "enabled", False: "disabled"}.get(r.get("enabled"), "enabled UNKNOWN")
    return (f"{r['tool_rule_id']}: {r.get('metric')} {cond} on {r.get('target') or 'no target'}, {r.get('severity')}, "
            f"{state}, source {r.get('source') or 'not stated'}")


def _rule_ev(it: dict) -> dict:
    p = it["provenance"]
    return fx.evidence("rule", it["record"]["tool_rule_id"],
                       version=f"{p['mapping_id'] if 'mapping_id' in p else p.get('ref')} v{p.get('version', '')}"
                               f" ({p.get('source_document') or p.get('document')} "
                               f"{p.get('source_document_version') or p.get('document_version')}, {p['row_ref']})",
                       text=_rule_text(it["record"]), refs=[it["record"]["tool_rule_id"]], code="RULE")


def _alerts_ev(alerts: list, text: str, *, full: bool = False) -> dict:
    """Alert evidence; ``full`` keeps every alert ID in ``refs`` (grouped findings lose nothing)."""
    ids = sorted({a.alert_id for a in alerts})
    return fx.evidence("alert", ";".join(ids[:12]) + (f" (+{len(ids) - 12})" if len(ids) > 12 else ""),
                       text=text, refs=ids if full else ids[:50], code="ALERTS")


def _kb_ev(kb: _KB, rid: str, text: str) -> dict:
    return fx.evidence("kb", f"{rid}@{kb.ref}", version=kb.ref or "no catalogue", text=text, refs=[rid], code="KB")


# --------------------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------------------


def _items(defined_alerts: Any) -> list[dict] | None:
    """IntakeResult, a list of {"record","provenance"} items, or None."""
    if defined_alerts is None:
        return None
    if hasattr(defined_alerts, "loaded"):
        m = defined_alerts.mapping
        h = m.header
        return [{"record": dict(r.record), "provenance": {
            "mapping_id": m.mapping_id, "version": h["version"], "source_document": h["source_document"],
            "source_document_version": h["source_document_version"], "row_ref": r.row_ref, "status": h["status"],
            "unread": list(r.provenance.get("unread", []))}}
            for r in defined_alerts.loaded]
    return [{"record": dict(it["record"]), "provenance": dict(it["provenance"])} for it in defined_alerts]


def _telemetry(doc: Any, start: datetime, end: datetime) -> dict:
    """Telemetry as a list of readings, or ``{"source", "version", "interval_seconds", "readings", "reporting"}``.
    Returns the in-window series per (resource_id, metric), the named source and version, the stated sample
    interval (None when not stated) and any tool-reporting evidence (heartbeat-like rows)."""
    meta = doc if isinstance(doc, Mapping) else {"readings": list(doc or ())}
    series: dict[tuple[str, str], list] = {}
    for t in meta.get("readings") or ():
        ts, v = _ts(t["timestamp"]), _dec(t["value"])
        if v is not None and start <= ts <= end:
            series.setdefault((t["resource_id"], t["metric"]), []).append((ts, v))
    iv = meta.get("interval_seconds")
    reporting = [(r["source"], r["resource_id"], _ts(r["timestamp"]),
                  timedelta(minutes=float(r["interval_minutes"])) if r.get("interval_minutes") else None)
                 for r in meta.get("reporting") or ()]
    return {"series": {k: sorted(v) for k, v in series.items()}, "source": meta.get("source"),
            "version": meta.get("version"), "interval": timedelta(seconds=float(iv)) if iv else None,
            "reporting": reporting}


def _validate_trigger(r: dict, readings: list, interval: timedelta | None = None) -> tuple[Any, str, Any]:
    """Spec section 1, condition 1. Status None (cannot be validated), False (condition not met for the
    duration), "boundary" (met for at least the duration but less than duration + one sample interval, or
    2 x duration when the interval is not stated) or True. Also returns the longest run (start, end)."""
    thr = r.get("threshold")
    if not isinstance(thr, dict) or not thr.get("operator") or _dec(thr.get("value")) is None:
        return None, f"{r['tool_rule_id']}: threshold and operator not declared in a parseable form", None
    if not thr.get("duration_minutes"):
        return None, f"{r['tool_rule_id']}: duration missing (no \"for N min\"), so the trigger cannot be validated", None
    if not readings:
        return None, f"{r['tool_rule_id']}: no telemetry for {r.get('metric')} on {r.get('target')} in the window", None
    value, dur = _dec(thr["value"]), timedelta(minutes=int(thr["duration_minutes"]))
    need = dur + interval if interval else dur * 2
    test = {"gt": value.__lt__, "ge": value.__le__, "lt": value.__gt__, "le": value.__ge__}[thr["operator"]]
    best, start = None, None
    for t, x in readings:
        if test(x):
            start = start or t
            if best is None or t - start > best[1] - best[0]:
                best = (start, t)
        else:
            start = None
    if best is None or best[1] - best[0] < dur:
        return False, (f"{r['tool_rule_id']}: telemetry in the window never met {thr['operator']} {thr['value']} for "
                       f"{_dur(dur)}"), best
    span = best[1] - best[0]
    text = (f"{r.get('metric')} on {r.get('target')} met {thr['operator']} {thr['value']} from {_z(best[0])} to "
            f"{_z(best[1])} ({_dur(span)} observed; needs {_dur(need)}: duration {_dur(dur)} + "
            + (f"one sample interval {_dur(interval)})" if interval else "sample interval not stated, so 2 x the "
                                                                            "duration)"))
    return (True if span >= need else "boundary"), text, best


# --------------------------------------------------------------------------------------
# The assessment
# --------------------------------------------------------------------------------------


# S3 performance: the shared, reference-counted pause (cmon.gcpause), safe across server threads.
_gc_paused = paused


@_gc_paused
def assess(defined_alerts: Any, report: Any, kb: dict | None, window: Any = None, *, as_of: datetime | None = None,
           telemetry: Iterable[Mapping[str, Any]] | None = None, heartbeats: Iterable[Any] = (),
           mode: str = "operational", config: GapConfig = GapConfig(), excluded_outside_window: int = 0,
           dataset_alerts: Iterable[Any] | None = None, source_intervals: Mapping[str, Any] | None = None) -> dict:
    """``cmon.alert-gaps/1`` for one country.

    ``defined_alerts``: an intake result of a Defined Alerts mapping, its loaded items, or None (absent).
    ``report``: the ``analyse()`` CountryReport (alerts outside the window are ignored here). ``kb``: ``kb_view``
    output. ``window``: a preset ("2h"), a query mapping, or a window echo; default per ``mode``.
    ``telemetry``: optional metric readings ``{"resource_id", "metric", "value", "timestamp"}``."""
    K = _KB(kb)
    country = K.country or getattr(report, "country", None) or "XX"
    base = as_of or getattr(report, "as_of", None) or datetime(1970, 1, 1, tzinfo=timezone.utc)
    groups_all = list(report.groups) if report is not None else []
    if isinstance(window, dict) and "from" in window and "as_of" in window and "window" not in window:
        win = dict(window)
    else:
        earliest = min((a.timestamp for g in groups_all for a in g.alerts), default=None)
        win = parse_window(window, _ts(base), mode=mode, earliest=earliest)
    start, end = _ts(win["from"]), _ts(win["to"])
    span = end - start
    span_text = _dur(span)
    in_win = lambda t: start <= t <= end  # noqa: E731
    alerts = [(a, g) for g in groups_all for a in g.alerts if in_win(a.timestamp)]
    excluded = excluded_outside_window + sum(1 for g in groups_all for a in g.alerts if not in_win(a.timestamp))
    problem = [(a, g) for a, g in alerts if not g.is_recovery]
    problem_by_res: dict[str, list] = {}  # indexes (S3 performance): per-rule scans become lookups
    for a, g in problem:
        problem_by_res.setdefault(a.resource_id, []).append((a, g))
    beats = [h for h in heartbeats if in_win(h.timestamp)]
    tele = _telemetry(telemetry, start, end)
    items = _items(defined_alerts)
    has_defs, has_cat = items is not None, bool(K.ref)
    basis = "FULL" if has_defs and has_cat else "PARTIAL" if has_defs or has_cat else "NONE"
    defs = sorted(items or [], key=lambda it: it["record"]["tool_rule_id"])
    enabled = [it for it in defs if it["record"].get("enabled") is True]
    tgt = {it["record"]["tool_rule_id"]: K.resolve(it["record"].get("target")) for it in defs}
    exported = sorted({it["record"]["source"] for it in defs if it["record"].get("source") not in (None, "UNKNOWN")})
    out: list[dict] = []
    keys: set[str] = set()
    subjects: set[tuple[str, str]] = set()

    def add(kind: str, cls: str, title: str, ev: list[dict], rec: str, action: str, missing: list[str], *,
            rid: str | None = None, rids: Iterable[str] = (), rule_ids: Iterable[str] = (),
            sources: Iterable[str] = (), group_ids: Iterable[str] = (), subtype: str = "", mc: str = "",
            confidence: str | None = None, method: str = "RULE-BASED", context: str | None = None,
            counts: dict | None = None) -> None:
        assert kind in TYPES and cls in CLASSES
        conf = confidence or CLASS_CONFIDENCE[cls]
        if context and cls == "POTENTIAL_GAP":
            conf = "LOW"  # MI-4-B3: operational context may explain it
        resources = sorted({r for r in [rid, *rids] if r})
        apps = sorted({a for r in resources for a in K.apps_of(r)})
        f = fx.make_finding(
            module="alert-gaps", type_=kind, country=country,
            scope_={"application_ids": apps, "resource_ids": resources, "sources": [s for s in sources if s],
                    "rule_ids": list(rule_ids), "group_ids": list(group_ids)},
            title=title, evidence_=ev, method=method, confidence=conf,
            recommendation_=fx.recommendation(rec, action), window={k: win[k] for k in ("preset", "from", "to", "as_of")},
            knowledge_basis=basis, rule_version=RULE_VERSION, assessment_class=cls,
            subtype=subtype or None, mc=mc or None, affected=K.affected(rid or (resources[0] if resources else None)),
            potential_impact=K.impact(resources), missing_information=list(missing),
            operational_context=context, **({"counts": counts} if counts else {}))
        if f["finding_key"] in keys:  # same type and scope as an earlier finding: keep keys unique (subtype added)
            k = fx.finding_key(kind, country, f["scope"], f"{RULE_VERSION}|{subtype}")
            f["finding_key"], f["finding_id"] = k, f"{k}-{f['finding_id'].rsplit('-', 1)[1]}"
        keys.add(f["finding_key"])
        out.append(f)

    # --- matching ladder ----------------------------------------------------------------------------------
    by_rid: dict[tuple[str, str], list[str]] = {}
    by_cond: dict[tuple[str | None, str, str], list[str]] = {}
    for it in enabled:
        r = it["record"]
        src = r.get("source") if r.get("source") not in (None, "UNKNOWN") else None
        if src:
            by_rid.setdefault((src, r["tool_rule_id"]), []).append(r["tool_rule_id"])
        t, c = tgt[r["tool_rule_id"]] or r.get("target"), r.get("condition_id")
        if t and c and c != "UNKNOWN":
            by_cond.setdefault((src, t, c), []).append(r["tool_rule_id"])
    match: dict[str, tuple[str, list[str]]] = {}
    for a, g in alerts:
        hit = by_rid.get((a.source, a.attribute("tool_rule_id") or ""), [])
        if len(hit) == 1:
            match[a.alert_id] = ("ML-1", hit)
            continue
        cond = g.condition_id
        c1 = sorted(set(by_cond.get((a.source, a.resource_id, cond), []))) if cond else []
        c2 = sorted(set(by_cond.get((None, a.resource_id, cond), []))) if cond and not c1 else []
        cands, lvl = (c1, "ML-2") if c1 else (c2, "ML-2s")
        match[a.alert_id] = (lvl, cands) if len(cands) == 1 else ("ML-A", cands) if cands else ("ML-0", [])
    fired: dict[str, list] = {}
    ambiguous: dict[str, list] = {}
    for a, g in alerts:
        lvl, ids = match[a.alert_id]
        if lvl in ("ML-1", "ML-2", "ML-2s"):
            fired.setdefault(ids[0], []).append((a, g))
        elif lvl == "ML-A":
            for i in ids:
                ambiguous.setdefault(i, []).append(a)
    covered = {tgt[it["record"]["tool_rule_id"]] for it in enabled if tgt[it["record"]["tool_rule_id"]]}
    # Abd G-A: an ML-0 problem alert with an enabled rule from the same source on the same target, where the link
    # cannot be made because the alert has no dictionary condition or the rule's condition is unknown. Those rules
    # are not silent (MC-4) and the alerts are "could not be linked", never "no definition".
    by_src_tgt: dict[tuple[str, str], list[dict]] = {}
    for it in enabled:
        r = it["record"]
        if r.get("source") not in (None, "UNKNOWN"):
            for key in {tgt[r["tool_rule_id"]], r.get("target")} - {None, "", "UNKNOWN"}:
                by_src_tgt.setdefault((r["source"], key), []).append(it)
    unlinked: dict[str, list[str]] = {}
    for a, g in alerts:
        if match[a.alert_id][0] != "ML-0" or g.is_recovery:
            continue
        cands = by_src_tgt.get((a.source, K.resolve(a.resource_id) or a.resource_id), [])
        ids = sorted({it["record"]["tool_rule_id"] for it in cands if g.condition_id is None
                      or it["record"].get("condition_id") in (None, "UNKNOWN")})
        if ids:
            unlinked[a.alert_id] = ids
    unlinked_rules = {i for ids in unlinked.values() for i in ids}
    unlinked_at: dict[str, list] = {}  # rule -> the unlinked same-source same-target alerts that may be its own
    for a, _ in alerts:
        for i in unlinked.get(a.alert_id, ()):
            unlinked_at.setdefault(i, []).append(a)

    def maybe_its_alert(rid_rule: str, run: tuple | None) -> str | None:
        """Nour D-11, Abd R-5 (TELEMETRY-4): an unlinked same-source alert on the same target whose timestamp is
        inside [breach start, breach end + 5 min] leaves condition 4 unproven, never failed. Outside that span, or
        with no telemetry breach, it says nothing about the rule."""
        if not run:
            return None
        xs = [a for a in unlinked_at.get(rid_rule, ()) if run[0] <= a.timestamp <= run[1] + timedelta(minutes=5)]
        if not xs:
            return None
        return (f"an unlinked {', '.join(sorted({a.source for a in xs}))} alert on the same target may be its "
                f"alert (no tool rule ID): supply tool rule IDs or an alert dictionary to confirm")
    reporting = {a.source for a, _ in alerts} | {h.source for h in beats}

    # "Relevant tools exported" (Abd, 2026-12-24): alerts anywhere in the supplied data, not only the window
    seen_on: dict[str, dict[str, list[str]]] = {}
    if isinstance(dataset_alerts, GapHistory):  # O5-gaps: per-resource summary built once, not a scan per request
        for raw, by_src in dataset_alerts.seen.items():  # shared lists, copied only when two names resolve alike
            mine = seen_on.setdefault(K.resolve(raw) or raw, {})
            for src_, ids in by_src.items():
                mine[src_] = ids if src_ not in mine else [*mine[src_], *ids]
    else:
        for a in (dataset_alerts if dataset_alerts is not None else [x for g in groups_all for x in g.alerts]):
            if a.country == country or not K.country:
                key = K.resolve(a.resource_id) or a.resource_id
                seen_on.setdefault(key, {}).setdefault(a.source, []).append(a.alert_id)

    def coverage_class(rid: str, tools: list[str]) -> tuple[str, list[str], list[dict]]:
        """CONFIRMED only when every relevant tool (monitored_by, tools alerting on it, tools alerting on
        same-category components) is exported and nothing in the data alerted on the component."""
        cat = (K.comps.get(rid) or {}).get("category")
        peers = {s_ for r_, by in seen_on.items() if r_ != rid and cat and (K.comps.get(r_) or {}).get("category")
                 == cat for s_ in by}
        own = seen_on.get(rid, {})
        relevant = sorted(set(tools) | set(own) | peers)
        missing = [f"Defined Alerts for {t} not supplied" for t in relevant if t not in exported]
        ev = []
        for src_, ids in sorted(own.items()):
            ids = sorted(ids)
            ev.append(fx.evidence("alert", ";".join(ids), text=f"{src_} sent {len(ids)} alert(s) on {rid} in the "
                                  f"supplied data", refs=ids, code="ALERTS"))
            if src_ in exported:
                missing.append(f"export out of date: {src_} alerts on {rid} ({', '.join(ids)}) but the {src_} "
                               f"export has no enabled definition on it")
        if own and not missing:
            missing.append(f"{rid} sends alerts, so it is not unmonitored")
        return ("MISSING_KNOWLEDGE" if missing else "CONFIRMED_GAP"), missing, ev

    # --- BLIND_SPOT (MC-2): providers within max_hops of a monitored component with 0 enabled definitions -------
    if has_defs and has_cat:
        hop: dict[str, tuple[int, str]] = {}
        for m in sorted(covered):
            frontier, seen = [m], {m}
            for d in range(1, config.max_hops + 1):
                nxt = []
                for x in frontier:
                    for p in sorted(K.providers.get(x, [])):
                        if p not in seen:
                            seen.add(p)
                            nxt.append(p)
                            if p not in covered and (p not in hop or d < hop[p][0]):
                                hop[p] = (d, m)
                frontier = nxt
        for p, (d, via) in sorted(hop.items(), key=lambda kv: (kv[1][0], -K.criticality(kv[0]), kv[0])):
            cls, miss, aev = coverage_class(p, K.comps[p].get("monitored_by") or [])
            add("BLIND_SPOT", cls, f"{p}, a provider of {via} at {d} hop(s), has no enabled Defined Alert",
                [_kb_ev(K, p, f"{p} is a documented provider of {via} at {d} hop(s) in {K.ref}"),
                 _kb_ev(K, via, f"{via} has enabled definitions, so it is monitored")] + aev,
                (f"Add monitoring for {p}: a fault there is not seen while {via} alerts" if via in seen_on else
                 f"Add monitoring for {p}: a fault there would not be seen; dependents: "
                 f"{', '.join(sorted(d for d, ps in K.providers.items() if p in ps))}")  # Abd B-5
                if cls == "CONFIRMED_GAP"
                else f"Supply or refresh the Defined Alerts export covering {p}, then re-run", "add_monitoring",
                miss, rid=p, mc="MC-2", subtype=f"hop_{d}")
            subjects.add(("component", p))
    elif not has_defs and report is not None:
        seen_text = set()
        for asm in report.assessments:  # incident-time M2, reused as is
            for s in asm.missing_information:
                if s.code == "M2" and s.text not in seen_text:
                    seen_text.add(s.text)
                    rid = K.resolve(s.text.split(",", 1)[0])
                    add("BLIND_SPOT", "POTENTIAL_GAP" if "is not monitored" in s.text else "INSUFFICIENT_EVIDENCE",
                        s.text, [fx.evidence("group", asm.situation.situation_key, text=s.text, refs=list(s.refs),
                                             code="M2", label="UNKNOWN")],
                        "Add monitoring or a heartbeat for this provider", "add_monitoring",
                        ["no Defined Alerts loaded: provider coverage judged from the catalogue only"], rid=rid,
                        mc="M2", subtype="incident_m2")
                    if rid:
                        subjects.add(("component", rid))

    # --- COMPONENT_UNMONITORED (MC-1) and COVERAGE_MISSING (MC-3) -----------------------------------------------
    if has_cat:
        defs_by_tgt: dict[str, list[dict]] = {}  # O5-gaps: one pass over the rules, not one per component
        for it in defs:
            defs_by_tgt.setdefault(tgt[it["record"]["tool_rule_id"]], []).append(it)
        for rid, c in sorted(K.comps.items()):
            if ("component", rid) in subjects:
                continue  # one finding per subject: BLIND_SPOT wins
            tools = c.get("monitored_by") or []
            mine = [it for it in defs_by_tgt.get(rid, ()) if it["record"].get("enabled") is True]
            disabled = [it for it in defs_by_tgt.get(rid, ()) if it["record"].get("enabled") is not True]
            if not has_defs:
                if rid in seen_on:
                    continue  # it sends alerts: observed, never reported unmonitored
                if not tools:
                    add("COMPONENT_UNMONITORED", "POTENTIAL_GAP", f"{rid} names no monitoring source and raised no "
                        f"alert in the supplied data",
                        [_kb_ev(K, rid, f"monitored_by is empty in {K.ref}")],
                        f"Define monitoring for {rid}", "add_monitoring",
                        ["no Defined Alerts loaded: rule coverage cannot be checked"], rid=rid, mc="MC-1")
                else:  # Nour D-6: monitored_by names tools, no alert and no export: say what is missing
                    add("COMPONENT_UNMONITORED", "MISSING_KNOWLEDGE", f"{rid} raised no alert in the supplied data; "
                        f"monitoring by {', '.join(tools)} cannot be checked without their Defined Alerts",
                        [_kb_ev(K, rid, f"monitored_by {', '.join(tools)} in {K.ref}")],
                        f"Supply the Defined Alerts for {', '.join(tools)} to check {rid}'s coverage", "add_monitoring",
                        [f"Defined Alerts for {t} not supplied" for t in tools], rid=rid, mc="MC-1",
                        sources=tools)
                continue
            if not mine:
                cls, miss, aev = coverage_class(rid, tools)
                ev = [_kb_ev(K, rid, f"{rid} ({c['category']}, {c['role']}), monitored_by "
                                     f"{', '.join(tools) or 'empty'}; {len(exported)} tool(s) exported: "
                                     f"{', '.join(exported) or 'none'}")]
                ev += [_rule_ev(it) for it in disabled] + aev
                add("COMPONENT_UNMONITORED", cls, f"{rid} has no enabled Defined Alert" +
                    (f" (only disabled: {', '.join(it['record']['tool_rule_id'] for it in disabled)})" if disabled
                     else ""), ev,
                    f"Define monitoring for {rid} ({c['category']}, role {c['role']})" if cls == "CONFIRMED_GAP"
                    else f"Supply or refresh the Defined Alerts export covering {rid}, then re-run", "add_monitoring",
                    miss, rid=rid, mc="MC-1",
                    rule_ids=[it["record"]["tool_rule_id"] for it in disabled])
                continue
            have = {it["record"].get("source") for it in mine}
            for t in (tools if exported else ()):  # definitions that name no source cannot be attributed to a tool
                if t in have:
                    continue
                cls, miss, aev = coverage_class(rid, tools)
                add("COVERAGE_MISSING", cls, f"{rid}: {t} is in monitored_by but has no enabled Defined Alert on it",
                    [_kb_ev(K, rid, f"monitored_by {', '.join(tools)} in {K.ref}")] + [_rule_ev(it) for it in mine]
                    + aev, f"Add the {t} rules for {rid}, or remove {t} from its monitored_by", "add_monitoring",
                    miss, rid=rid, mc="MC-3", sources=[t])

    # --- Catalogue contradicts observations (Abd G-D): MISSING_KNOWLEDGE, never a gap; alerts keep their category ----
    if has_cat:
        obs: dict[str, list] = {}
        for a, _ in alerts:
            rid = K.resolve(a.resource_id)
            if rid:
                obs.setdefault(rid, []).append(a)
        for rid, xs in sorted(obs.items()):
            c = K.comps[rid]
            tools = c.get("monitored_by") or []
            cats = sorted({x.category.value for x in xs} - {c["category"]})
            if cats:
                odd = [x for x in xs if x.category.value != c["category"]]
                srcs = sorted({x.source for x in odd})
                add("ENHANCEMENT", "MISSING_KNOWLEDGE",
                    f"{rid}: the catalogue says {c['category']} ({c['role']}) but {', '.join(srcs)} alerted on it as "
                    f"{', '.join(cats)}; the catalogue may be stale",
                    [_kb_ev(K, rid, f"{rid} category {c['category']}, role {c['role']}, monitored_by "
                                    f"{', '.join(tools) or 'empty'} in {K.ref}"),
                     _alerts_ev(odd, f"{len(odd)} alert(s) with category {', '.join(cats)}; each alert keeps its own "
                                     f"category", full=True)],
                    f"Review the catalogue entry for {rid} (category, role and monitored_by)", "review",
                    [f"catalogue category {c['category']} contradicts the alerts' category {', '.join(cats)}"] +
                    [f"{t} alerts on {rid} but is not in its monitored_by" for t in srcs if t not in tools],
                    rid=rid, sources=srcs, subtype="catalogue_category_mismatch", mc="KB-CONTRADICTION")
            elif not tools:
                srcs = sorted({x.source for x in xs})
                add("ENHANCEMENT", "MISSING_KNOWLEDGE",
                    f"{rid}: {', '.join(srcs)} observed alerting, but the catalogue's monitored_by is empty; the "
                    f"catalogue may be stale",
                    [_kb_ev(K, rid, f"{rid} monitored_by is empty in {K.ref}"),
                     _alerts_ev(xs, f"{len(xs)} alert(s) from {', '.join(srcs)}", full=True)],
                    f"Review the catalogue entry for {rid}: add {', '.join(srcs)} to its monitored_by if it monitors "
                    f"the component", "review", [f"{t} observed but not in monitored_by" for t in srcs],
                    rid=rid, sources=srcs, subtype="catalogue_monitored_by_empty", mc="KB-CONTRADICTION")

    # --- Defined Alert fields that could not be read (Abd G-E, R-4): one MISSING_KNOWLEDGE finding per rule -------
    if has_defs:
        for it in defs:
            r = it["record"]
            unread = {u["field"]: u for u in it["provenance"].get("unread", ()) if u["field"] in ("threshold", "enabled")}
            if not unread:
                continue
            rid_rule = r["tool_rule_id"]
            lines, cols = [], []
            if "threshold" in unread:
                u = unread["threshold"]
                v = str(u["value"])
                desc = "empty" if not v.strip() else "unparseable" if any(ch.isdigit() for ch in v) or \
                    any(op in v for op in "<>=") else "non-numeric"
                cols.append(u["column"])
                lines.append(f"'{u['column']}' {desc}" + (f" ({v!r})" if v.strip() else "") +
                             ": threshold and duration unknown; no threshold, conflict, duplicate or silent-rule "
                             "conclusion is drawn from this rule")
                same = sorted(o["record"]["tool_rule_id"] for o in enabled if o is not it
                              and (tgt[o["record"]["tool_rule_id"]] or o["record"].get("target"))
                              == (tgt[rid_rule] or r.get("target")) and o["record"].get("metric") == r.get("metric"))
                if same:
                    lines.append(f"{rid_rule} threshold unknown; cannot compare with {', '.join(same)} (same target "
                                 f"and metric)")
            if "enabled" in unread:
                u = unread["enabled"]
                v = str(u["value"])
                cols.append(u["column"])
                lines.append(f"'{u['column']}' " + (f"value {v!r} not recognised" if v.strip() else "blank") +
                             ": whether the rule is enabled is unknown; it is not counted as enabled or disabled")
            add("ENHANCEMENT", "MISSING_KNOWLEDGE",
                f"{rid_rule}: {' and '.join(repr(c) for c in cols)} could not be read; the rule is not assessed",
                [_rule_ev(it)], f"Correct {' and '.join(repr(c) for c in cols)} of {rid_rule} in the Defined Alerts "
                                f"export", "review", lines, rid=tgt[rid_rule], rule_ids=[rid_rule],
                sources=[r["source"]] if r.get("source") not in (None, "UNKNOWN") else [],
                subtype="definition_incomplete", mc="DEF-FIELD")

    # --- RULE_DUPLICATE and RULE_CONFLICT (MC-7, MC-8) ---------------------------------------------------------
    if has_defs:
        by_tm: dict[tuple[str, str], list[dict]] = {}
        for it in enabled:
            r = it["record"]
            t = tgt[r["tool_rule_id"]] or r.get("target")
            if t and r.get("metric"):
                by_tm.setdefault((t, r["metric"]), []).append(it)
        for (t, metric), group in sorted(by_tm.items()):
            _same_target(add, K, group, t, metric)
        if has_cat:
            _peers(add, K, enabled, tgt)

    # --- THRESHOLD_SUSPECT (MC-6, and an impossible threshold on a percent metric) -----------------------------
    episodes = [e for e in (report.episodes if report is not None else ()) if in_win(e.first_problem_at)]
    calls = _call_groups(report)
    # Performance (S3): episode positions per problem group, so each rule's episodes are a lookup, not a scan of
    # every episode; the positions are sorted, so the episodes keep their order.
    ep_at: dict[str, list[int]] = {}
    for i, e in enumerate(episodes):
        for gid in e.problem_group_ids:
            ep_at.setdefault(gid, []).append(i)
    mc6_ran = False
    if has_defs:
        for it in enabled:
            r = it["record"]
            impossible = _impossible(r)
            if impossible:
                stated = r.get("unit") == "percent"
                add("THRESHOLD_SUSPECT", "CONFIRMED_GAP" if stated else "INSUFFICIENT_EVIDENCE",
                    f"{r['tool_rule_id']}: can never fire as configured ({impossible})" if stated else
                    f"{r['tool_rule_id']}: may never fire as configured ({impossible}, if the metric is a percentage)",
                    [_rule_ev(it)],
                    f"Review the threshold of {r['tool_rule_id']} with its owner; no new value is proposed", "review",
                    [] if stated else [f"{r['tool_rule_id']}: no unit stated for {r.get('metric')}"],
                    rid=tgt[r["tool_rule_id"]], rule_ids=[r["tool_rule_id"]], subtype="cannot_fire", mc="MC-6")
            if r.get("threshold_type") == "dynamic":
                continue
            gids = {g.group_id for a, g in fired.get(r["tool_rule_id"], []) if not g.is_recovery}
            eps = [episodes[i] for i in sorted({i for gid in gids for i in ep_at.get(gid, ())})]
            if len(eps) < config.min_episodes:
                continue
            mc6_ran = True
            n_alerts = sum(1 for a, g in fired[r["tool_rule_id"]] if not g.is_recovery)
            quick = [e for e in eps if e.recovery_at and e.recovery_at - e.first_problem_at
                     <= timedelta(minutes=config.transient_max_minutes)]
            rate = n_alerts / (span.total_seconds() / 86400)
            by_rate = span >= timedelta(days=1) and rate > config.noisy_per_day
            by_transient = len(quick) / len(eps) >= config.transient_share
            if not (by_rate or by_transient):
                continue
            called = sorted({k for k, gs in calls.items() if gs & gids})
            lvls = sorted({match[a.alert_id][0] for a, _ in fired[r["tool_rule_id"]]})
            add("THRESHOLD_SUSPECT", "POTENTIAL_GAP",
                f"{r['tool_rule_id']}: {len(eps)} episodes in {span_text}, {len(quick)} recovered within "
                f"{config.transient_max_minutes} min" + (f", {rate:.1f} alerts/day" if span >= timedelta(days=1) else ""),
                [_rule_ev(it), _alerts_ev([a for a, _ in fired[r["tool_rule_id"]]], f"matched at {'/'.join(lvls)}")]
                + [fx.evidence("group", k, text="situation recommended CALL", code="CALL") for k in called],
                (f"Review the definition of {r['tool_rule_id']}: related situations were CALLs" if called else
                 f"Review the threshold of {r['tool_rule_id']}; no value is proposed"),
                "review" if called else "tune", [] if lvls == ["ML-1"] else ["matches are inferred (ML-2), not by "
                                                                                 "rule ID"],
                rid=tgt[r["tool_rule_id"]], rule_ids=[r["tool_rule_id"]], method="STATISTICAL",
                subtype="review_definition" if called else "review_threshold", mc="MC-6",
                confidence="LOW" if any(x != "ML-1" for x in lvls) and "ML-2" not in lvls else None,
                group_ids=sorted(gids), context=r.get("operational_context"))

    # --- RULE_SILENT (MC-4, MC-5; Owner's trigger validation) --------------------------------------------------
    not_reporting = _not_reporting(report, start, end)
    summary: dict[str, list[dict]] = {}
    if has_defs:
        for it in enabled:
            r = it["record"]
            rid_rule, t = r["tool_rule_id"], tgt[r["tool_rule_id"]]
            if rid_rule in fired or rid_rule in ambiguous:
                continue  # fired, or an ML-A candidate: not silent (MC-4). Unlinked candidates stay (Nour D-11)
            src = r.get("source") if r.get("source") not in (None, "UNKNOWN") else None
            if t is None and not has_cat:
                continue  # Abd G-C: no catalogue, so no orphan finding; the capability line says so
            if t is None:
                add("ENHANCEMENT", "MISSING_KNOWLEDGE", f"{rid_rule}: target {r.get('target') or 'missing'} is not a "
                    f"catalogue component (orphan)", [_rule_ev(it)],
                    f"Map the target of {rid_rule} to a catalogue component, or review the rule for retirement",
                    "review", [f"no catalogue component for {r.get('target')!r}" if r.get("target")
                               else "the rule has no target"], rule_ids=[rid_rule], subtype="orphan_rule", mc="MC-9")
                continue
            if _impossible(r):
                continue  # can never fire as configured: THRESHOLD_SUSPECT already says so, not silence
            if src and (src, t) in not_reporting:  # M3 is per source and resource: only the rule's own target
                summary.setdefault(f"not_reporting:{src}", []).append(it)
                continue
            cond = r.get("condition_id") if r.get("condition_id") != "UNKNOWN" else None
            related_pairs = [(a, g) for a, g in problem_by_res.get(t, ()) if a.source != src and (
                (cond and g.condition_id == cond) or (r.get("check_type") == "availability"
                                                      and g.condition_id == "host_unreachable"))]
            related = [a for a, _ in related_pairs]
            met, why, run = _validate_trigger(r, tele["series"].get((t, r.get("metric")), []), tele["interval"])
            tool_ok = src in reporting if src else None
            interval = _dec(r.get("expected_interval"))
            by_interval = interval is not None and interval > 0 and span >= timedelta(minutes=float(interval) * 2) \
                and tool_ok
            proofs, missing = [], []
            if met in (True, "boundary"):
                proofs, missing = _silent_proofs(r, t, src, met, why, run, tele, alerts, beats, source_intervals, end)
            else:
                missing.append(why)
                if tool_ok is None:
                    missing.append(f"{rid_rule}: the rule's source is not stated, so tool reporting cannot be checked")
                elif not tool_ok:
                    missing.append(f"{src} sent no alert or heartbeat in the window")
            maybe = maybe_its_alert(rid_rule, run) if met in (True, "boundary") else None
            if maybe:  # condition 4 unproven: drop its proof, say why (never CONFIRMED while a candidate exists)
                proofs = [p_ for p_ in proofs if p_["statement"]["code"] != "TELEMETRY-4"]
                missing.append(f"{rid_rule}: condition 4 unproven: {maybe}")
            confirmed = met in (True, "boundary") and not missing
            if met in (True, "boundary") and tele["interval"] is None:
                # stated even when 2 x the duration was shown (CONFIRMED is still allowed then, spec section 1)
                missing.append(f"{rid_rule}: telemetry sample interval not stated for {t}/{r.get('metric')}; "
                               f"2 x the duration was required")
            if confirmed:
                cls, sub = "CONFIRMED_GAP", "trigger_validated"
            elif met in (True, "boundary"):
                cls, sub = "POTENTIAL_GAP", "telemetry_unproven"
            elif (related and tool_ok) or by_interval:
                cls, sub = "POTENTIAL_GAP", "mc5_related_failure" if related else "expected_interval"
            else:
                summary.setdefault(src or "source not stated", []).append(it)
                continue
            ev = [_rule_ev(it)] + proofs
            if related:
                ev.append(_alerts_ev(related, f"{len(related)} alert(s) from other sources on {t} for the condition "
                                              f"the rule covers: supporting evidence only"))
            tref = f"telemetry {tele['source'] or 'unnamed source'} {tele['version'] or 'unversioned'}"
            add("RULE_SILENT", cls, f"{rid_rule}: " + (
                f"did not alert although its condition was met per {tref}" if cls == "CONFIRMED_GAP" else
                f"condition met per telemetry; no alert linked; {maybe}" if maybe else
                f"no alerts observed in window ({span_text}); telemetry suggests its condition was met, not proven"
                if met in (True, "boundary") else
                f"no alerts observed in window ({span_text}) while "
                f"{', '.join(sorted({g.condition_id or '?' for _, g in related_pairs}))} was reported on "
                f"{t}" if related else f"no alerts observed in window ({span_text})"), ev,
                f"Check {rid_rule} against {t}'s readings and its tool's evaluation" if cls == "CONFIRMED_GAP" else
                f"Investigate whether {rid_rule} evaluates as defined; not proven to work, not proven ineffective",
                "investigate", missing, rid=t, rule_ids=[rid_rule], sources=[src or ""], subtype=sub,
                mc="MC-5" if related and met not in (True, "boundary") else "MC-4",
                context=r.get("operational_context"))
        for key, group in sorted(summary.items()):
            ids = [it["record"]["tool_rule_id"] for it in group]
            notes = sorted({_validate_trigger(it["record"], [])[1] for it in group
                            if not isinstance(it["record"].get("threshold"), dict)
                            or not it["record"]["threshold"].get("duration_minutes")})
            if key.startswith("not_reporting:"):
                src = key.split(":", 1)[1]
                texts = sorted({not_reporting[(src, tgt[i])] for i in ids})
                add("RULE_SILENT", "INSUFFICIENT_EVIDENCE", "; ".join(texts),
                    [_rule_ev(it) for it in group], f"Check the {src} feed; its {len(ids)} rule(s) are not assessed",
                    "investigate", texts + notes + _telemetry_needed(group, tgt, tele), rule_ids=ids, sources=[src],
                    subtype="tool_not_reporting", mc="MC-4",
                    rids=[tgt[i] for i in ids if tgt[i]])
                continue
            add("RULE_SILENT", "INSUFFICIENT_EVIDENCE",
                f"{key}: {len(ids)} enabled rule(s) had no alert in this {span_text} window; silence alone does not "
                f"show a rule is ineffective; not proven to work, not assessed",
                [_rule_ev(it) for it in group],
                "No action from this window alone; re-check over a longer range, or document each rule's expected "
                "interval", "review",
                [f"silence over {span_text} is not evidence about rules for rare or daily conditions"] + notes +
                _telemetry_needed(group, tgt, tele) +
                ["no expected_interval documented" if not any(it["record"].get("expected_interval") for it in group)
                 else "expected_interval not covered twice by the window"],
                rule_ids=ids, sources=[] if key == "source not stated" else [key], subtype="silence_summary",
                mc="MC-4", rids=sorted({tgt[i] for i in ids if tgt[i]}))

    # --- ENHANCEMENT: MC-10 alerts without a definition, ML-A ambiguity ---------------------------------------
    if has_defs:
        unmatched: dict[tuple[str, str], list] = {}
        amb: dict[tuple[str, str], tuple[list, set]] = {}
        for a, g in alerts:
            lvl, ids = match[a.alert_id]
            if lvl == "ML-0" and not g.is_recovery and a.alert_id not in unlinked:  # Abd G-B: no recoveries
                unmatched.setdefault((a.source, a.resource_id), []).append((a, g))
            elif lvl == "ML-A":
                cur = amb.setdefault((a.source, a.resource_id), ([], set()))
                cur[0].append(a)
                cur[1].update(ids)
        # One finding per source and condition (Owner: group the missing-knowledge findings); the resources and
        # every alert ID stay inside it: one evidence item per resource, with all of its alert IDs.
        by_cond: dict[tuple[str, str], list] = {}
        for (src, rid), xs in unmatched.items():
            for a, g in xs:
                by_cond.setdefault((src, g.condition_id or f"\"{a.title}\""), []).append((a, g))
        for (src, cond), xs in sorted(by_cond.items()):
            per: dict[str, list] = {}
            for a, g in xs:
                per.setdefault(a.resource_id, []).append((a, g))
            rids = sorted(per)
            mapped = {r: K.resolve(r) for r in rids}
            conds = {g.condition_id for _, g in xs}
            disabled = sorted({it["record"]["tool_rule_id"] for it in defs if it["record"].get("enabled") is not True
                               and tgt[it["record"]["tool_rule_id"]] in set(mapped.values())
                               and it["record"].get("condition_id") in conds})
            on = ", ".join(rids[:5]) + (f" and {len(rids) - 5} more" if len(rids) > 5 else "")
            missing = [f"Defined Alerts for {src} not supplied" if src not in exported else
                       f"no enabled definition from {src} for {cond} on {on}"]
            if disabled:
                missing.append(f"disabled definition(s) {', '.join(disabled)} cover this condition; the export may be "
                               f"out of date")
            if has_cat:
                missing += [f"{r} is not in the catalogue" for r in rids if mapped[r] is None]
            crit = any(a.severity >= Severity.CRITICAL for a, _ in xs)
            ev = [_alerts_ev([a for a, _ in per[r]], f"{r}: {len(per[r])} alert(s), no definition qualifies" +
                             ("; a CRITICAL alert keeps its Rule 1 CALL" if any(
                                 a.severity >= Severity.CRITICAL for a, _ in per[r]) else ""), full=True)
                  for r in rids]
            resolved = sorted({mapped[r] or r for r in rids})
            add("ENHANCEMENT", "MISSING_KNOWLEDGE",
                f"{len(xs)} alert(s) from {src} ({cond}) on {len(rids)} resource(s) match no Defined Alert (ML-0): {on}",
                ev, f"Add the {src} definition for {cond} to the Defined Alerts export"
                    + (f" (covers {len(rids)} resources)" if len(rids) > 1 else f" on {rids[0]}"),
                "add_monitoring", missing, rid=resolved[0] if len(resolved) == 1 else None, rids=resolved,
                sources=[src], rule_ids=disabled, group_ids=sorted({g.group_id for _, g in xs}),
                subtype="alert_without_definition", mc="MC-10", counts={
                    "condition": cond, "alerts": len(xs), "resources": len(rids),
                    "per_resource": {r: len(per[r]) for r in rids}, "critical": crit})
            if len(resolved) > 1:
                apps = sorted({x for r in resolved for x in K.apps_of(r)})
                out[-1]["affected"] = {"application": ";".join(apps) if apps else
                                       (UNMAPPED if K.ref else NO_CATALOGUE), "component": ";".join(resolved)}
        links: dict[tuple[str, str], list] = {}
        for a, g in alerts:
            if a.alert_id in unlinked:
                links.setdefault((a.source, g.condition_id or f"\"{a.title}\""), []).append((a, g))
        for (src, cond), xs in sorted(links.items()):
            rules = sorted({i for a, _ in xs for i in unlinked[a.alert_id]})
            rids = sorted({a.resource_id for a, _ in xs})
            on = ", ".join(rids[:5]) + (f" and {len(rids) - 5} more" if len(rids) > 5 else "")
            resolved = sorted({K.resolve(r) or r for r in rids})
            add("ENHANCEMENT", "INSUFFICIENT_EVIDENCE",
                f"{len(xs)} alert(s) from {src} ({cond}) on {on} could not be linked to {', '.join(rules)} (same "
                f"source and target): alerts carry no tool rule ID and no dictionary condition; link not inferred "
                f"from titles",
                [_alerts_ev([a for a, _ in xs], f"{len(xs)} alert(s); candidate rules {', '.join(rules)}", full=True)]
                + [_rule_ev(next(it for it in defs if it["record"]["tool_rule_id"] == c)) for c in rules],
                "Supply tool rule IDs in the feed or an alert dictionary, so these alerts can be linked to their rules; "
                "if no listed rule applies, add the definition",
                "review", ["the alerts carry no tool_rule_id (ML-1)"] +
                ([f"no alert dictionary condition for {cond}"] if any(g.condition_id is None for _, g in xs) else []) +
                [f"{c}: condition unknown in the Defined Alerts" for c in rules
                 if next(it for it in defs if it["record"]["tool_rule_id"] == c)["record"].get("condition_id")
                 in (None, "UNKNOWN")] +
                [f"{c}: threshold and operator not declared in a parseable form" for c in rules
                 if not isinstance(next(it for it in defs if it["record"]["tool_rule_id"] == c)["record"]
                                   .get("threshold"), dict)],
                rid=resolved[0] if len(resolved) == 1 else None, rids=resolved, sources=[src], rule_ids=rules,
                group_ids=sorted({g.group_id for _, g in xs}), subtype="alert_not_linked", mc="MC-4",
                counts={"condition": cond, "alerts": len(xs), "resources": len(rids)})
        for (src, rid), (xs, cands) in sorted(amb.items()):
            add("ENHANCEMENT", "INSUFFICIENT_EVIDENCE", f"{len(xs)} alert(s) from {src} on {rid} match "
                f"{len(cands)} definitions (ML-A); none is picked",
                [_alerts_ev(xs, "ambiguous match; candidates listed")] +
                [_rule_ev(next(it for it in defs if it["record"]["tool_rule_id"] == c)) for c in sorted(cands)],
                f"Carry the rule ID on {src} alerts, or consolidate {', '.join(sorted(cands))}", "consolidate",
                ["the alerts carry no tool_rule_id (ML-1)"], rid=K.resolve(rid) or rid, sources=[src],
                rule_ids=sorted(cands), subtype="ambiguous_match", mc="ML-A")

    findings = list(fx.sort_findings(out))
    caps = _capabilities(has_defs, has_cat, bool(alerts), span, mc6_ran, kb, exported)
    missing_knowledge = []
    if not has_defs:
        missing_knowledge.append({"label": "UNKNOWN", "text": "No Defined Alerts loaded: coverage, duplicate, "
                                  "conflict, threshold and silent-rule analysis need Defined Alerts", "refs": [],
                                  "code": "MK-DA"})
    if not has_cat:
        missing_knowledge.append({"label": "UNKNOWN", "text": f"No approved catalogue for {country}: coverage, "
                                  f"blind spots and peers are unavailable", "refs": [], "code": "MK-CAT"})
    if has_defs and has_cat:  # Abd ruling (b): a rule whose tool monitored_by omits is coverage, not a gap
        for it in enabled:
            r, t = it["record"], tgt[it["record"]["tool_rule_id"]]
            src = r.get("source") if r.get("source") not in (None, "UNKNOWN") else None
            tools = (K.comps.get(t) or {}).get("monitored_by") or [] if t else None
            if t and (not tools or (src and src not in tools)):
                missing_knowledge.append({
                    "label": "UNKNOWN", "confidence": "LOW", "code": "MK-MONITORED-BY", "refs": [r["tool_rule_id"], t],
                    "text": f"{t}: Defined Alert {r['tool_rule_id']}" + (f" from {src}" if src else "") +
                            f" exists, but the catalogue's monitored_by ({', '.join(tools) or 'empty'}) does not name "
                            f"{'that tool' if src else 'any tool'}; update the catalogue (knowledge owner)"})
    enr = (kb or {}).get("enrichment") or {}
    for a in enr.get("assets_not_in_catalogue", []):  # MC-14
        missing_knowledge.append({"label": "UNKNOWN", "text": f"Asset {a['inventory_id']} ({a['hostname']}) is in the "
                                  f"inventory but not in the catalogue (MC-14)", "refs": [a["inventory_id"]],
                                  "code": "MC-14"})
    by_type = {t: sum(1 for f in findings if f["type"] == t) for t in TYPES}
    by_class = {c: sum(1 for f in findings if f["assessment_class"] == c) for c in CLASSES}
    by_app: dict[str, int] = {}
    by_comp: dict[str, int] = {}
    for f in findings:
        by_app[f["affected"]["application"]] = by_app.get(f["affected"]["application"], 0) + 1
        by_comp[f["affected"]["component"]] = by_comp.get(f["affected"]["component"], 0) + 1
    levels = {k: 0 for k in ("ML-1", "ML-2", "ML-2s", "ML-A", "ML-0")}
    for a, _ in alerts:
        if has_defs:
            levels[match[a.alert_id][0]] += 1
    return {
        "schema": SCHEMA, "country": country, "read_only": True, "window": win,
        "excluded_outside_window": excluded, "knowledge_basis": basis,
        "knowledge": {"catalogue_ref": K.ref, "versions": list((kb or {}).get("versions", [])),
                      "defined_alerts": sorted({f"{it['provenance'].get('mapping_id')} v"
                                                f"{it['provenance'].get('version')}" for it in defs}),
                      "exported_tools": exported},
        "parameters": config.echo(),
        "summary": {"findings": len(findings), "by_type": by_type, "by_class": by_class,
                    "by_confidence": {c: sum(1 for f in findings if f["confidence"] == c) for c in ("HIGH", "MEDIUM",
                                                                                                       "LOW")},
                    "definitions": len(defs), "definitions_enabled": len(enabled), "definitions_fired": len(fired),
                    "alerts_in_window": len(alerts), "problem_alerts": len(problem),
                    "match_levels": levels if has_defs else None,
                    "ml0_not_linked": len(unlinked) if has_defs else None,
                    "ml0_recoveries_excluded": sum(1 for a, g in alerts if g.is_recovery
                                                   and match.get(a.alert_id, ("",))[0] == "ML-0") if has_defs else None, "components": len(K.comps),
                    "components_with_definition": len(covered & set(K.comps))},
        "breakdowns": {"by_application": dict(sorted(by_app.items())), "by_component": dict(sorted(by_comp.items()))},
        "findings": findings, "missing_knowledge": missing_knowledge, "capabilities": caps,
        "missing_knowledge_groups": _mk_groups(findings, K, seen_on),
        "coverage": _coverage(K, covered, findings, alerts) if has_cat else None,
        "limits": [f"Analysis window starts at {win['from']}; earlier events are not included",
                   f"Silence over {span_text} is not evidence that a rule is ineffective"],
        "method_note": "RULE-BASED unless a finding says STATISTICAL. Recommendations only: nothing changes "
                       "monitoring configuration, alerts or decisions. Confirmed means confirmed from the supplied "
                       "data.",
    }


LAYERS = ("application", "database", "middleware", "network", "server", "storage")
NO_TOOL = "No monitoring tool named"
ORPHAN_EXPORT = "Defined Alerts export (orphan rules)"
INCOMPLETE_EXPORT = "Defined Alerts export (unreadable fields)"


def _mk_groups(findings: list[dict], K: _KB, seen_on: Mapping[str, Mapping[str, list]]) -> list[dict]:
    """Lara's ``missing_knowledge_groups`` (HANDOFF-components.md): the MISSING_KNOWLEDGE findings grouped by tool or
    export. Groups only reference findings (``finding_keys``); ``findings[]`` keeps every row. The tool is
    ``scope.sources[0]``; otherwise a tool that alerted on the component, then one in its monitored_by; a tool only
    inferred from peers is not named, so such a finding goes under "No monitoring tool named"."""
    groups: dict[tuple[str, str], dict] = {}
    for f in findings:
        if f["assessment_class"] != "MISSING_KNOWLEDGE":
            continue
        sub = f.get("subtype") or ""
        if sub == "orphan_rule":
            kind, tool = "EXPORT", ORPHAN_EXPORT
        elif sub == "definition_incomplete":
            kind, tool = "EXPORT", INCOMPLETE_EXPORT
        elif f["scope"]["sources"]:
            kind, tool = "TOOL", f["scope"]["sources"][0]
        else:
            rids = f["scope"]["resource_ids"]
            named = sorted({t for r in rids for t in seen_on.get(r, {})}) or \
                sorted({t for r in rids for t in (K.comps.get(r) or {}).get("monitored_by") or []})
            kind, tool = ("TOOL", named[0]) if named else ("NONE", NO_TOOL)
        g = groups.setdefault((kind, tool), {"tool": tool, "kind": kind, "finding_keys": [], "components": set(),
                                             "conditions": {}})
        g["finding_keys"].append(f["finding_key"])
        g["components"].update(f["scope"]["resource_ids"])
        cond = sub if sub in ("alert_without_definition", "orphan_rule", "definition_incomplete",
                              "catalogue_category_mismatch", "catalogue_monitored_by_empty") \
            or sub.startswith("hop_") else f["type"]
        g["conditions"][cond] = g["conditions"].get(cond, 0) + 1
    out = []
    for g in groups.values():
        comps = sorted(g["components"])
        on = ", ".join(comps[:5]) + (f" and {len(comps) - 5} more" if len(comps) > 5 else "")
        text = {"TOOL": f"Refresh the {g['tool']} Defined Alerts export and confirm the catalogue's monitored_by"
                        + (f" for {on}" if comps else ""),
                "EXPORT": "Correct the unreadable fields of these rules in the Defined Alerts export"
                          if g["tool"] == INCOMPLETE_EXPORT else
                          "Map each orphan rule's target to a catalogue component, or review the rule for retirement",
                "NONE": f"Name the monitoring tool for {on or 'these findings'} in the catalogue (monitored_by), then "
                        f"supply its Defined Alerts"}[g["kind"]]
        out.append({**g, "components": comps, "conditions": dict(sorted(g["conditions"].items())),
                    "count": len(g["finding_keys"]),
                    "recommendation": {"text": text, "action_kind": "review", "automatic": False}})
    return sorted(out, key=lambda g: (-g["count"], g["tool"]))


def _coverage(K: _KB, covered: set, findings: list[dict], alerts: list) -> dict:
    """Coverage heatmap (Lara): applications x layers; each cell lists its catalogued components, how many have an
    enabled Defined Alert, and the window's findings on them by class. Configuration, so it renders on an empty
    window too; alerting resources outside the catalogue go to ``unmapped``."""
    by_res: dict[str, list[dict]] = {}
    for f in findings:
        for r in f["scope"]["resource_ids"]:
            by_res.setdefault(r, []).append(f)
    rows = []
    for aid in sorted({a for c in K.comps.values() for a in c["application_ids"]} | set(K.apps)):
        cells = {}
        for layer in LAYERS:
            comps = sorted(r for r, c in K.comps.items() if aid in c["application_ids"] and c["category"] == layer)
            seen, counts = set(), {}
            for r in comps:
                for f in by_res.get(r, []):
                    if f["finding_key"] not in seen:
                        seen.add(f["finding_key"])
                        counts[f["assessment_class"]] = counts.get(f["assessment_class"], 0) + 1
            cells[layer] = {"components": comps, "with_definition": sum(1 for r in comps if r in covered),
                            "findings": dict(sorted(counts.items()))}
        rows.append({"application_id": aid, "cells": cells})
    unmapped = [a for a, _ in alerts if K.resolve(a.resource_id) is None]
    return {"layers": list(LAYERS), "rows": rows,
            "unmapped": {"components": sorted({a.resource_id for a in unmapped}), "alerts": len(unmapped)}}


def _telemetry_needed(group: list[dict], tgt: dict, tele: dict) -> list[str]:
    """Contracts 7.3: one item per rule target and metric saying which telemetry would let the rule be assessed."""
    out = []
    by_key: dict[tuple[str, str], list[str]] = {}  # one pass, not one scan of the group per key (O5-gaps)
    for it in group:
        r = it["record"]
        by_key.setdefault((tgt[r["tool_rule_id"]] or r.get("target") or "no target", r.get("metric") or "no metric"),
                          []).append(r["tool_rule_id"])
    for key, rules in sorted(by_key.items()):
        rules = sorted(rules)
        have = key in tele["series"]
        out.append(f"telemetry for {key[0]}/{key[1]} " + ("in the window does not show the condition for the "
                   "required span" if have else "not supplied") + f" ({', '.join(rules)})")
    return out


def _silent_proofs(r, t, src, met, why, run, tele, alerts, beats, intervals, win_end):
    """Spec section 1 conditions 1-4 for a silent rule whose telemetry shows its condition. Returns the evidence
    items (one per proven condition, codes TELEMETRY-1..4) and what could not be shown."""
    rid, proofs, missing = r["tool_rule_id"], [], []
    ref = f"telemetry:{t}:{r.get('metric')}"
    # Contracts 7.3 (Adam): each missing telemetry fact is its own item
    if not tele["source"]:
        missing.append(f"{rid}: condition 1: telemetry source not named for {t}/{r.get('metric')}")
    if not tele["version"]:
        missing.append(f"{rid}: condition 1: telemetry version not stated for {t}/{r.get('metric')}")
    if met is True and tele["source"] and tele["version"]:
        proofs.append(fx.evidence("alert", ref, text=f"1. {why}; source {tele['source']} {tele['version']}",
                                  code="TELEMETRY-1"))
    elif met is not True:
        missing.append(f"{rid}: condition 1 shown only at the boundary (at least the duration, less than the required "
                       f"span): {why}")
    if r.get("enabled") is True and not r.get("schedule") and r.get("threshold_type") != "dynamic":
        proofs.append(fx.evidence("rule", rid, version="definition", text="2. enabled, no suppression schedule "
                                  "declared, static threshold", code="TELEMETRY-2"))
    else:
        missing.append(f"{rid}: condition 2: " + (f"suppression schedule '{r['schedule']}' declared, not evaluated"
                                                  if r.get("schedule") else "not enabled with a static threshold"))
    iv = (intervals or {}).get(src) if src else None
    reports = sorted({a.timestamp for a, _ in alerts if a.source == src and a.resource_id == t}
                     | {h.timestamp for h in beats if h.source == src and h.resource_id == t}
                     | {ts for s_, r_, ts, _ in tele["reporting"] if s_ == src and r_ == t})
    if iv is None:
        iv = next((i for s_, r_, _, i in tele["reporting"] if s_ == src and r_ == t and i), None)
    readings = [ts for ts, _ in tele["series"].get((t, r.get("metric")), []) if run and run[0] <= ts <= run[1]]
    if not src:
        missing.append(f"{rid}: condition 3: the rule's source is not stated, so tool reporting cannot be shown")
    elif iv is None:
        missing.append(f"{rid}: condition 3: {src}'s reporting interval is unknown, so reporting during the breach "
                       f"cannot be shown")
    elif readings and all(any(abs(x - ts) <= 2 * iv for x in reports) for ts in readings):
        proofs.append(fx.evidence("heartbeat", f"{src}:{t}", text=f"3. {src} reported on {t} within 2 x its "
                                  f"{_dur(iv)} interval throughout the breach", code="TELEMETRY-3"))
    else:
        missing.append(f"{rid}: condition 3: no {src} heartbeat or alert on {t} within 2 x {_dur(iv)} during "
                       f"the breach")
    grace = run[1] + timedelta(minutes=5) if run else None
    if grace and grace <= win_end:
        proofs.append(fx.evidence("rule", rid, version="match ladder", text=f"4. no alert matched {rid} at any "
                                  f"ladder level (ML-1, ML-2, ML-A) from {_z(run[0])} to {_z(grace)}",
                                  code="TELEMETRY-4"))
    else:
        missing.append(f"{rid}: condition 4: the window ends before the breach end + 5 min evaluation grace")
    return proofs, missing


def _impossible(r: dict) -> str | None:
    """Abd ruling (a), spec section 2: an operator and value a percent metric can never satisfy. The unit comes from
    the declared VM-UNIT map; a metric named like a percentage with no stated unit is reported lower."""
    thr = r.get("threshold")
    if not isinstance(thr, dict) or not thr.get("operator") or _dec(thr.get("value")) is None:
        return None
    if r.get("unit") != "percent" and not (r.get("unit") in (None, "UNKNOWN")
                                           and any(w in str(r.get("metric")) for w in ("pct", "percent"))):
        return None
    op, v = thr["operator"], _dec(thr["value"])
    hit = (op == "gt" and v >= 100) or (op == "ge" and v > 100) or (op == "lt" and v <= 0) or (op == "le" and v < 0)
    return f"{r.get('metric')} {op} {thr['value']} on a 0-100 % metric" if hit else None


def _same_target(add, K: _KB, group: list[dict], t: str, metric: str) -> None:
    for i in range(len(group)):
        for j in range(i + 1, len(group)):
            a, b = group[i], group[j]
            ra, rb = a["record"], b["record"]
            ta, tb = ra.get("threshold"), rb.get("threshold")
            if not isinstance(ta, dict) or not isinstance(tb, dict):
                continue
            ids = [ra["tool_rule_id"], rb["tool_rule_id"]]
            ev = [_rule_ev(a), _rule_ev(b)]
            sa, sb = Severity.parse(ra["severity"]), Severity.parse(rb["severity"])
            same = (ta["operator"], _dec(ta["value"])) == (tb["operator"], _dec(tb["value"]))
            ctx = ra.get("operational_context") or rb.get("operational_context")
            kw = dict(rid=K.resolve(t) or t, rule_ids=ids, sources=[ra.get("source") or "", rb.get("source") or ""],
                      context=ctx)
            if same and sa == sb:
                if ra.get("check_type") != rb.get("check_type") or ra.get("check_type") in (None, "UNKNOWN"):
                    continue  # a different (or unknown) check type is never a duplicate (MI-5-B2)
                add("RULE_DUPLICATE", "CONFIRMED_GAP", f"{ids[0]} and {ids[1]} define the same check on {t} "
                    f"({metric} {ta['operator']} {ta['value']}, {sa.name})", ev,
                    f"Keep one of {ids[0]} and {ids[1]}", "consolidate", [], subtype="structural", mc="MC-7", **kw)
            elif same:
                add("RULE_CONFLICT", "CONFIRMED_GAP", f"{ids[0]} ({sa.name}) and {ids[1]} ({sb.name}) fire on the "
                    f"same threshold on {t}", ev, f"Decide one severity for {metric} {ta['operator']} {ta['value']} "
                    f"on {t}", "consolidate", [], subtype="same_threshold_different_severity", mc="MC-8", **kw)
            elif (ta["operator"] in ("gt", "ge")) == (tb["operator"] in ("gt", "ge")):
                up = ta["operator"] in ("gt", "ge")
                a_stricter = _dec(ta["value"]) > _dec(tb["value"]) if up else _dec(ta["value"]) < _dec(tb["value"])
                (s_id, s_sev), (l_id, l_sev) = ((ids[0], sa), (ids[1], sb)) if a_stricter else ((ids[1], sb),
                                                                                                  (ids[0], sa))
                if s_sev < l_sev:
                    add("RULE_CONFLICT", "CONFIRMED_GAP", f"On {t}, the stricter {metric} threshold ({s_id}, "
                        f"{s_sev.name}) is less severe than the looser one ({l_id}, {l_sev.name})", ev,
                        f"Align the severities of {s_id} and {l_id}", "review", [], subtype="severity_inverted",
                        mc="MC-8", **kw)


def _peers(add, K: _KB, enabled: list[dict], tgt: dict) -> None:
    """MC-8 peers: same application, same role, same metric, different components; different applications are
    never compared. POTENTIAL (an owner judges)."""
    by_key: dict[tuple[str, str, str], list[dict]] = {}
    for it in enabled:
        r = it["record"]
        t = tgt[r["tool_rule_id"]]
        if not t or not isinstance(r.get("threshold"), dict):
            continue
        for aid in K.apps_of(t):
            by_key.setdefault((aid, K.comps[t]["role"], r["metric"]), []).append(it)
    done = set()
    for (aid, role, metric), group in sorted(by_key.items()):
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i]["record"], group[j]["record"]
                if tgt[a["tool_rule_id"]] == tgt[b["tool_rule_id"]]:
                    continue
                key = tuple(sorted((a["tool_rule_id"], b["tool_rule_id"])))
                if key in done:
                    continue
                ta, tb = a["threshold"], b["threshold"]
                if (ta["operator"], _dec(ta["value"])) == (tb["operator"], _dec(tb["value"])) \
                        and a["severity"] == b["severity"]:
                    continue
                done.add(key)
                ctx = a.get("operational_context") or b.get("operational_context")
                add("RULE_CONFLICT", "POTENTIAL_GAP",
                    f"{aid}: {role} peers {tgt[a['tool_rule_id']]} and {tgt[b['tool_rule_id']]} use different "
                    f"{metric} levels ({ta['operator']} {ta['value']} {a['severity']} vs {tb['operator']} "
                    f"{tb['value']} {b['severity']})", [_rule_ev(group[i]), _rule_ev(group[j])],
                    f"Confirm with the owner of {aid} whether the difference is intended", "review",
                    [] if ctx else ["no operational_context explains the difference"],
                    rid=tgt[a["tool_rule_id"]], rids=[tgt[b["tool_rule_id"]]], rule_ids=list(key),
                    subtype="peer_inconsistency", mc="MC-8", context=ctx)


def _call_groups(report: Any) -> dict[str, set[str]]:
    out = {}
    for a in (report.assessments if report is not None else ()):
        rec = getattr(a, "recommendation", None)
        name = getattr(rec, "name", None) or getattr(rec, "value", None) or str(rec)
        if "CALL" in str(name).upper():
            out[a.situation.situation_key] = set(getattr(a.situation, "group_ids", ()) or ())
    return out


def _not_reporting(report: Any, start: datetime, end: datetime) -> dict[tuple[str, str], str]:
    """(source, resource) pairs the report's M3 items say are not reporting (R1.17 wording: "<source> not
    reporting on <resource> since …"), when the report's as_of is in the window."""
    out: dict[tuple[str, str], str] = {}
    if report is None or not (start <= report.as_of <= end):
        return out
    for a in report.assessments:
        for s in a.missing_information:
            if s.code == "M3" and " not reporting on " in s.text:
                src, rest = s.text.split(" not reporting on ", 1)
                out.setdefault((src.strip(), rest.split(" ", 1)[0]), s.text)
    return out


def _capabilities(has_defs: bool, has_cat: bool, has_alerts: bool, span: timedelta, mc6_ran: bool, kb: Any,
                  exported: list[str]) -> list[dict]:
    needs_da, needs_cat = "needs Defined Alerts", "needs an approved catalogue"

    def cap(name: str, status: str, reason: str = "", checks: list | None = None) -> dict:
        return {"analysis": name, "status": status, "reason": reason, "checks": checks or []}
    short = span < timedelta(days=1)
    caps = [
        cap("BLIND_SPOT", "available" if has_defs and has_cat else "limited" if has_cat else "unavailable",
            "" if has_defs and has_cat else f"{needs_da}: only incident-time M2 items" if has_cat else needs_cat,
            [{"check": "MC-12", "status": "unavailable", "reason": "needs stated operating windows"}]),
        cap("COMPONENT_UNMONITORED", "available" if has_defs and has_cat else "limited" if has_cat else "unavailable",
            "" if has_defs and has_cat else f"{needs_da}: judged from monitored_by and alerts only" if has_cat
            else needs_cat),
        cap("COVERAGE_MISSING", "unavailable" if not (has_defs and has_cat and exported) else "limited",
            needs_da if not has_defs else needs_cat if not has_cat else
            "the Defined Alerts name no alert source, so per-tool coverage (MC-3) cannot be checked" if not exported
            else "peer variant (MC-1, 75 % share) not run in v1"),
        cap("ENHANCEMENT", "available" if has_defs and has_alerts else "limited" if has_defs or has_cat
            else "unavailable",
            "" if has_defs and has_alerts else "no alerts in the window: MC-10 needs observed alerts; MC-13 not run in "
                                               "v1" if has_defs else
            f"{needs_da}: catalogue contradictions only" if has_cat else needs_da,
            [] if has_cat else [{"check": "MC-9", "status": "unavailable",
                                 "reason": "orphan-rule check unavailable: no approved catalogue"}]),  # Abd G-C
        cap("RULE_CONFLICT", "available" if has_defs else "unavailable", "" if has_defs else needs_da,
            [{"check": "MC-11", "status": "unavailable", "reason": "needs severity standards"}]),
        cap("RULE_DUPLICATE", "limited" if has_defs else "unavailable",
            "behavioural co-firing (MC-7) not run in v1; structural duplicates only" if has_defs else needs_da),
        cap("RULE_SILENT", "unavailable" if not has_defs or not has_cat else "limited",
            needs_cat if has_defs and not has_cat else  # Nour D-5: targets cannot resolve, nothing is assessed
            (f"window of {_dur(span)}: silence alone stays INSUFFICIENT_EVIDENCE; CONFIRMED needs telemetry on the "
             f"rule's target" if short else "CONFIRMED needs telemetry on the rule's target")
            + ("" if exported else "; definitions name no source, so tool reporting cannot be checked")
            if has_defs else needs_da),
        cap("THRESHOLD_SUSPECT", "unavailable" if not has_defs else "available" if mc6_ran and not short else "limited",
            needs_da if not has_defs else "" if mc6_ran and not short else
            ("rate part needs a window of at least 1 day" if short else "") +
            ("" if mc6_ran else ("; " if short else "") + "fewer than 5 matched episodes in the window")),
    ]
    return sorted(caps, key=lambda c: c["analysis"])


# --------------------------------------------------------------------------------------
# One-call helpers (route, previews) and CSV
# --------------------------------------------------------------------------------------


class GapHistory:
    """O5-gaps: one country's stored alerts and heartbeats, time-sorted once, with the only whole-dataset facts the
    gap analysis reads (count, earliest alert, which sources alerted on which resource). An operational request
    then reads the window by bisection; the cost no longer grows with stored history. Built from a CountryIndex
    (:meth:`of`, reusing its sorted lists and cached on it) or from plain lists. The output is the same as passing
    the full lists to :func:`alert_gaps_for`."""

    def __init__(self, country: str, alerts: Iterable[Any], heartbeats: Iterable[Any] = (), *,
                 presorted: bool = False) -> None:
        import bisect
        self._bisect = bisect
        self.country = country
        a = [x for x in alerts if x.country == country]
        h = [x for x in heartbeats if x.country == country]
        self.alerts = a if presorted else sorted(a, key=lambda x: (x.timestamp, x.alert_id))
        self.heartbeats = h if presorted else sorted(h, key=lambda x: x.timestamp)
        self.times = [x.timestamp for x in self.alerts]
        self.beat_times = [x.timestamp for x in self.heartbeats]
        self.total = len(self.alerts)
        self.earliest = self.times[0] if self.times else None
        seen: dict[str, dict[str, list[str]]] = {}
        for x in self.alerts:
            seen.setdefault(x.resource_id, {}).setdefault(x.source, []).append(x.alert_id)
        self.seen = seen

    @classmethod
    def of(cls, index: Any, country: str) -> "GapHistory":
        """The GapHistory of a web CountryIndex (time-sorted alerts and heartbeats), cached on the index."""
        hit = getattr(index, "_gap_history", None)
        if hit is None or hit.country != country:
            hit = cls(country, index.alerts, index.heartbeats, presorted=True)
            index._gap_history = hit
        return hit

    def window(self, start: datetime, end: datetime) -> tuple[list[Any], list[Any]]:
        b = self._bisect
        return (self.alerts[b.bisect_left(self.times, start):b.bisect_right(self.times, end)],
                self.heartbeats[b.bisect_left(self.beat_times, start):b.bisect_right(self.beat_times, end)])


def alert_gaps_for(country: str, reference: Any, alerts: Iterable[Any], heartbeats: Iterable[Any], as_of: datetime,
                   query: Mapping[str, str] | str | None = None, *, mode: str = "operational", defined_alerts: Any = None,
                   location: Any = None, inventory: Any = None, telemetry: Any = None,
                   config: GapConfig = GapConfig()) -> dict:
    """Window -> analyse() over the in-window alerts -> kb_view(enrichment) -> assess. ``alerts`` may be a
    :class:`GapHistory` (``heartbeats`` is then ignored): only the window is read (O5-gaps)."""
    from cmon.intelligence import analyse
    from cmon.kb import build_enrichment, kb_view
    from cmon import window as W
    hist = alerts if isinstance(alerts, GapHistory) and alerts.country == country else None
    if hist is None:
        alerts = [a for a in (alerts.alerts if isinstance(alerts, GapHistory) else alerts) if a.country == country]
        heartbeats = [h for h in heartbeats if h.country == country]
        earliest, total = min((a.timestamp for a in alerts), default=None), len(alerts)
    else:
        earliest, total = hist.earliest, hist.total
    win = parse_window(query, as_of, mode=mode, earliest=earliest)
    start, end = _ts(win["from"]), _ts(win["to"])
    if hist is None:
        kept, beats, echo = W.apply(alerts, heartbeats, W.AnalysisWindow(start, end, win["preset"]), as_of)
    else:
        kept, beats = hist.window(start, end)
        echo = W.AnalysisWindow(start, end, win["preset"]).to_dict(total, len(kept))
    win = {**echo, "kind": win["kind"], "note": win["note"], "defaulted": win["defaulted"]}
    w_as_of = _ts(win["as_of"])
    reports = analyse(kept, beats, reference={country: reference}, as_of={country: w_as_of},
                      coverage_start={country: start}) if kept else {}
    da_result = defined_alerts if hasattr(defined_alerts, "mapping") else None  # plain items: no enrichment
    enr = build_enrichment(country, w_as_of, inventory=inventory, location=location, defined_alerts=da_result) \
        if any(x is not None for x in (inventory, location, da_result)) else None
    kb = kb_view(reference, alert_resources=sorted({a.resource_id for a in kept}), enrichment=enr)
    return assess(defined_alerts, reports.get(country), kb, win, as_of=w_as_of, telemetry=telemetry,
                  heartbeats=beats, mode=mode, config=config, excluded_outside_window=total - len(kept),
                  dataset_alerts=alerts if hist is None else hist, source_intervals=_intervals(reference))


def _intervals(reference: Any) -> dict[str, timedelta]:
    """Expected reporting interval per source from the reference source registry (cmon.sources/1)."""
    out = {}
    reg = getattr(reference, "sources", None)
    for sid, info in dict(getattr(reg, "sources", None) or {}).items():
        iv = getattr(info, "expected_reporting_interval", None)
        if iv:
            out[sid] = iv
    return out


def sample_alert_gaps(country: str, query: Mapping[str, str] | str | None = None, *, snapshot: str = "T2",
                      variant: str = "base", telemetry: Any = None, mode: str | None = None) -> dict:
    """Mobile Banking with the bundled Defined Alerts and location samples of ``country``. The default window
    follows the variant's declared mode (``cmon.window.SCENARIO_MODES``, as /api/noise): operational is the
    last 2 h, uploaded (V-IMPACT-HI/LO) the whole dataset."""
    from cmon.window import scenario_mode
    if mode is None:
        try:
            mode = scenario_mode("mobile", variant)
        except KeyError:  # contracts 3.6: declared, never guessed
            raise ValueError(f"dataset 'mobile' variant {variant!r} declares no mode (operational or uploaded); "
                             f"pass window=<preset> or from= and to=") from None
    from cmon.mobile_scenario import load_bundle
    from cmon.reference import empty_reference
    b = load_bundle(snapshot, variant)
    found = {k: v for k, v in intake_sources(country).items() if k != "telemetry"}
    ref = (b.reference or {}).get(country) or empty_reference(country)
    if country not in b.as_of:
        raise ValueError(f"no data for country {country}")
    return alert_gaps_for(country, ref, b.alerts, b.heartbeats, b.as_of[country], query, mode=mode,
                          telemetry=sample_telemetry(country) if telemetry is None else telemetry, **found)


NEEDS_INTAKE = "needs a catalogue, Defined Alerts or telemetry supplied through Intake"


def intake_sources(country: str) -> dict:
    """What Intake supplies for ``country`` today: the bundled Defined Alerts and location samples (normalised by
    their declared mappings) and the telemetry document. Empty for a country with no Intake sources (e.g. JO)."""
    from cmon.intake import intake_samples, load_mapping, normalise
    found: dict[str, Any] = {}
    for s in intake_samples(country)["samples"]:
        m = load_mapping(s["mapping"])
        key = {"defined_alerts": "defined_alerts", "location_mapping": "location", "inventory": "inventory"}.get(m.kind)
        if key:  # inventory at P1 (the default phase): assets only, lifecycle and EOL stay hidden
            found[key] = normalise(m, s["rows"], s["title"])
    tele = sample_telemetry(country)
    if tele:
        found["telemetry"] = tele
    return found


def raw_alert_gaps(country: str, alerts: Iterable[Any], heartbeats: Iterable[Any], as_of: datetime | None,
                   query: Mapping[str, str] | str | None = None, *, reference: Any = None, mode: str = "uploaded",
                   sources: Mapping[str, Any] | None = None) -> dict:
    """Gap analysis for a raw uploaded alert set. ``as_of`` is the caller's reference time (the web layer passes
    the one /api/noise uses: the last alert of the upload). Runs whenever a catalogue (``reference``), Defined
    Alerts or telemetry are supplied for this dataset (``sources``: an explicit Intake load, e.g.
    :func:`intake_sources` for the scenario it belongs to); otherwise a valid payload with no findings and every
    capability "unavailable", with the reason. Nothing is supplied by default (Tala D-12): the bundled samples
    describe the mobile scenario's components, not an upload's."""
    from cmon.reference import empty_reference
    if not (isinstance(alerts, GapHistory) and alerts.country == country):  # a GapHistory is read by window only
        alerts = [a for a in (alerts.alerts if isinstance(alerts, GapHistory) else alerts) if a.country == country]
        heartbeats = [h for h in heartbeats if h.country == country]
    srcs = dict(sources or {})
    has_cat = getattr(reference, "catalogue", None) is not None
    if as_of is not None and (has_cat or srcs.get("defined_alerts") is not None or srcs.get("telemetry")):
        return {**alert_gaps_for(country, reference if has_cat else empty_reference(country), alerts, heartbeats,
                                 as_of, query, mode=mode, defined_alerts=srcs.get("defined_alerts"),
                                 location=srcs.get("location"), telemetry=srcs.get("telemetry") or []),
                "available": True}
    return unavailable(country, alerts, as_of, query, mode=mode)


def unavailable(country: str, alerts: list, as_of: datetime | None, query: Any = None, *,
                mode: str = "uploaded") -> dict:
    """``cmon.alert-gaps/1`` when nothing to compare against was supplied: no findings, every capability
    unavailable with its reason. The window is still parsed, so a bad window is still a 400."""
    from cmon import window as W
    win, excluded = None, 0
    hist = alerts if isinstance(alerts, GapHistory) else None
    total = hist.total if hist else len(alerts)
    if as_of is not None:
        win = parse_window(query, as_of, mode=mode, earliest=hist.earliest if hist else
                           min((a.timestamp for a in alerts), default=None))
        start, end = _ts(win["from"]), _ts(win["to"])
        aw = W.AnalysisWindow(start, end, win["preset"])
        if hist:
            kept = hist.window(start, end)[0]
            echo = aw.to_dict(total, len(kept))
        else:
            kept, _, echo = W.apply(alerts, (), aw, as_of)
        win = {**echo, "kind": win["kind"], "note": win["note"], "defaulted": win["defaulted"]}
        excluded = total - len(kept)
    elif query:
        parse_window(query, datetime(1970, 1, 1, tzinfo=timezone.utc))  # same validation and messages
    reason = (f"No catalogue, Defined Alerts or telemetry are supplied for {country}, so alert gap analysis cannot "
              f"run on this dataset. Load them through Intake to enable it.")
    return {
        "schema": SCHEMA, "country": country, "read_only": True, "available": False, "reason": reason,
        "window": win, "excluded_outside_window": excluded, "knowledge_basis": "NONE",
        "knowledge": {"catalogue_ref": None, "versions": [], "defined_alerts": [], "exported_tools": []},
        "parameters": GapConfig().echo(),
        "summary": {"findings": 0, "by_type": {t: 0 for t in TYPES}, "by_class": {c: 0 for c in CLASSES},
                    "by_confidence": {"HIGH": 0, "MEDIUM": 0, "LOW": 0}, "definitions": 0, "definitions_enabled": 0,
                    "definitions_fired": 0, "alerts_in_window": total - excluded, "problem_alerts": None,
                    "match_levels": None, "components": 0, "components_with_definition": 0},
        "breakdowns": {"by_application": {}, "by_component": {}}, "findings": [],
        "missing_knowledge": [
            {"label": "UNKNOWN", "text": "No Defined Alerts loaded: coverage, duplicate, conflict, threshold and "
                                         "silent-rule analysis need Defined Alerts", "refs": [], "code": "MK-DA"},
            {"label": "UNKNOWN", "text": f"No approved catalogue for {country}: coverage, blind spots and peers are "
                                         f"unavailable", "refs": [], "code": "MK-CAT"}],
        "capabilities": [{"analysis": t, "status": "unavailable", "reason": NEEDS_INTAKE, "checks": []}
                         for t in TYPES],
        "limits": [reason],
        "method_note": "Recommendations only: nothing changes monitoring configuration, alerts or decisions.",
    }


def sample_telemetry(country: str) -> dict | list:
    """Bundled synthetic metric readings document (fixtures/intake/<country>/sources/SynthMetrics_readings.json), or []."""
    import json
    from importlib import resources
    f = resources.files("cmon").joinpath("fixtures", "intake", country, "sources", "SynthMetrics_readings.json")
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []


GAP_COLUMNS = ("subtype", "affected_application", "affected_component", "potential_impact", "missing_information")


def to_csv(payload: dict, comment_extra: str | None = None) -> str:
    """CSV through ``cmon.export`` (contracts 7.4): the cmon.finding/1 columns in their fixed order, then the
    alert-gap columns; the same formula-injection guard and the same country/window comment row as
    /api/noise.csv."""
    from cmon import export
    rows = (export._row(f) + [f.get("subtype"), f["affected"]["application"], f["affected"]["component"],
                              f["potential_impact"]["text"], f["missing_information"]]
            for f in payload["findings"])
    return export.rows_csv(export.FINDING_COLUMNS + GAP_COLUMNS, rows,
                           export.window_comment(payload["country"], payload["window"])
                           + (f"; {comment_extra}" if comment_extra else ""))
