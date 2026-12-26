"""Per-country intelligence report: assembly, labels, explanation (interface I-11).

``analyse`` partitions alerts, heartbeats and ``as_of`` by country first, then,
for each country and with that country's reference data only, runs:

classification and grouping (``cmon.grouping``) -> briefing rules (``cmon.briefing``)
-> episode lifecycle (``cmon.lifecycle``) -> situations and ranking
(``cmon.correlation``) -> a labelled assessment per situation, missing
information, tier inputs and the review tier (``cmon.review``).

The report answers the nine sponsor demonstration points under nine fixed
headings (R9.11). Every line carries one label (correlation-strategy.md
section 8). Customer impact stays UNKNOWN unless a configured impact field on a
problem alert exceeds its threshold (R9.9). Suggested contacts are INFERRED and
CMON sends nothing. No network, no model, no clock: the same inputs and
``as_of`` give byte-identical output.
"""

from __future__ import annotations

import importlib
import math
import threading
from collections import OrderedDict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from types import MappingProxyType
from typing import Any, Iterable, Mapping, Sequence

from cmon.gcpause import paused
from cmon.acknowledgement import classes_for_group, classes_to_dict, resolve_profile, review_action_count
from cmon.correlation import (
    FORBIDDEN_PHRASES, NO_ALTERNATIVE, ROLE_ALTERNATIVE, ROLE_LEADING, ROLE_TEXT, ROOT_CAUSE_HEADING,
    CorrelationConfig, Situation, activity, build_situations, concurrent_unmapped_groups, feature_names, render_link,
)
from cmon import recovery_checks as rchecks
from cmon.labels import Label, Statement
from cmon.models import Alert, Heartbeat, Severity
from cmon.reference import (
    EDGE_CLASS, EDGE_CLASSES_VERSION, OWNERSHIP_MAX_AGE, UNKNOWN, ReferenceData, criticality_rank, empty_reference, impact_value_exceeds,
    ownership_status, parse_impact_value, ALIAS_ATTR_NAME, ALIAS_ATTR_REF, resolve_aliases,
)

ENVIRONMENT = "synthetic"
SYNTHETIC_TAG = "synthetic test result"
CMON_SENDS_NOTHING = "CMON sends nothing"

HEADINGS = (
    "What happened",
    "Related events",
    "Affected applications",
    ROOT_CAUSE_HEADING,
    "Supporting and conflicting evidence",
    "Recommendation",
    "Why this recommendation",
    "Missing information",
    "Recovery",
)

STATE_TEXT = {
    "DETECTED": "Problem detected",
    "ONGOING": "Problem ongoing",
    "RECOVERY_DETECTED": "Recovery reported, not yet confirmed",
    "RECOVERY_VALIDATED": "Recovery confirmed by evidence",
}

NO_GAPS = "No gaps detected against the configured checks."
M_ORDER = ("M1", "M1s", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9", "M10", "M11")
M3_FACTOR = 2

_CONFIG_NAMES = ("grouping", "briefing", "lifecycle", "correlation", "review", "intelligence")


@dataclass(frozen=True)
class IntelligenceConfig:
    """Parameters of the situation assessment itself (sprint plan 9.6.2 and 9.6.3)."""
    ownership_max_age: timedelta = OWNERSHIP_MAX_AGE  # SD-5 (R15.2)
    transient_max: timedelta = timedelta(minutes=10)  # SD-3 K2, inclusive
    recurrence_window: timedelta = timedelta(hours=24)  # SD-3 K3, inclusive
    graph_max_nodes: int = 60  # 9.10.2 G10
    # 9.10.4 PI-2 recurrence outlook (hidden from analysts until Lara's accuracy gate, SDN-11).
    forecast_min_history: timedelta = timedelta(days=7)
    forecast_min_events: int = 3
    forecast_horizon: timedelta = timedelta(hours=24)

    def __post_init__(self) -> None:
        for name in ("ownership_max_age", "transient_max", "recurrence_window", "forecast_min_history"):
            v = getattr(self, name)
            if not isinstance(v, timedelta) or v < timedelta(0):
                raise ValueError(f"{name} must be a non-negative timedelta")
        if not isinstance(self.graph_max_nodes, int) or self.graph_max_nodes < 1:
            raise ValueError("graph_max_nodes must be a positive integer")
        if not isinstance(self.forecast_min_events, int) or self.forecast_min_events < 1:
            raise ValueError("forecast_min_events must be a positive integer")
        if not isinstance(self.forecast_horizon, timedelta) or self.forecast_horizon <= timedelta(0):
            raise ValueError("forecast_horizon must be a positive timedelta")

    def describe(self) -> str:
        text = (f"ownership max age {self.ownership_max_age.days} days, transient_max {_dur(self.transient_max)}, "
                f"recurrence_window {_dur(self.recurrence_window)}")
        # PI-2 parameters only when one differs from its default, so default output stays byte-identical.
        if (self.forecast_min_history, self.forecast_min_events, self.forecast_horizon) != \
                (timedelta(days=7), 3, timedelta(hours=24)):
            text += (f", forecast_min_history {_span(self.forecast_min_history)}, forecast_min_events "
                     f"{self.forecast_min_events}, forecast_horizon {_hours(self.forecast_horizon)}")
        return text


# --------------------------------------------------------------------------------------
# Data classes
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SituationAssessment:
    situation: Situation
    recommendation: Any  # cmon.briefing.Recommendation
    what_happened: tuple[Statement, ...]
    affected_applications: tuple[Statement, ...]
    root_cause: tuple[Statement, ...]
    supporting: tuple[Statement, ...]
    conflicting: tuple[Statement, ...]
    recovery: tuple[Statement, ...]
    customer_impact: Statement
    recommendation_explanation: tuple[Statement, ...]
    missing_information: tuple[Statement, ...]
    review_tier: Any  # cmon.review.ReviewTier
    tier_reasons: tuple[Statement, ...]
    highlighted_alert_ids: tuple[str, ...]
    # Additive (not in I-11): the "Related events" lines and the tier input used.
    related_events: tuple[Statement, ...] = ()
    tier_input: Any = None
    # Additive (sprint-plan 9.5.1, trigger T2): structured form of customer_impact for the snapshot.
    customer_impact_detail: Mapping[str, Any] | None = None
    # Additive (sprint-plan 9.7.2): SD-8 thresholds resolved over the situation's applications.
    follow_up_thresholds: Any = None
    # Additive (SD-3, 9.6.2): the K0-K6 checklist when R14.1 applies, and the situation rule ID.
    recovery_checklist: Any = None  # cmon.recovery_checks.Checklist
    situation_rule: str = ""  # "Rule 1R" when the recovery checks turned CALL into MONITOR
    # Additive (W8e): structured affected applications, and the why / why not / what would change block.
    affected_application_details: tuple[Mapping[str, Any], ...] = ()
    explainability: Any = None  # Explainability
    # Additive (api-contracts 2.6, SD-5): structured form of the CONTACT lines; empty unless CALL.
    contacts: tuple[Mapping[str, Any], ...] = ()
    # Additive (api-contracts 2.3): mandatory_call resolved over the problem components, strictest wins.
    mandatory_call: bool | None = None
    # Additive (W8f): dependency graph of the situation for the dependency view.
    dependency_graph: Mapping[str, Any] | None = None
    # Additive (9.10.4): {recurrence_watch: [...], recurrence_outlook: [...]}; never changes a decision.
    forecast: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class Explainability:
    """W8e: why this recommendation, why not the adjacent ones, and what would change it.

    Built only from the existing rules (briefing Rules 1-4, Rule 1R) and the statements
    already in "Why this recommendation"; no new rule. Each item is a labelled Statement
    that cites its rule IDs; ``why_not`` pairs each item with the alternative it rules out.
    """
    recommendation: str
    rule: str
    why: tuple[Statement, ...]
    why_not: tuple[tuple[str, Statement], ...]
    what_would_change: tuple[Statement, ...]

    def to_dict(self) -> dict:
        return {"recommendation": self.recommendation, "rule": self.rule, "why": _stmts(self.why),
                "why_not": [{"alternative": alt, **s.to_dict()} for alt, s in self.why_not],
                "what_would_change": _stmts(self.what_would_change)}


@dataclass(frozen=True)
class CountryReport:
    country: str
    as_of: datetime
    environment: str
    reference_versions: tuple[str, ...]
    configs: Mapping[str, str]
    ignored_heartbeats: int
    groups: tuple[Any, ...]
    briefing: Any
    episodes: tuple[Any, ...]
    assessments: tuple[SituationAssessment, ...]
    totals: Mapping[str, int]
    # Additive (SD-7, 9.7.1): equivalence classes per group ID.
    classes: Mapping[str, tuple[Any, ...]] = MappingProxyType({})
    # Additive (9.10.3): the correlation configuration used (feature names, F7 tolerance).
    correlation_config: Any = None

    def situation(self, situation_key: str) -> SituationAssessment | None:
        """Look up a situation by its stable key (W5b-2: compare a record's groups with ``group_ids``)."""
        for a in self.assessments:
            if a.situation.situation_key == situation_key:
                return a
        return None


# --------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------


def _hms(dt: datetime) -> str:
    return dt.strftime("%H:%M:%S")


def _when(dt: datetime, as_of: datetime) -> str:
    """Time only on the as_of date (UTC); full ISO with Z on another date (O-10, W10b2-06)."""
    t = dt.astimezone(timezone.utc)
    if t.date() == as_of.astimezone(timezone.utc).date():
        return f"{t:%H:%M:%S}"
    return f"{t:%Y-%m-%dT%H:%M:%S}Z"


def _dur(td: timedelta) -> str:
    s = int(td.total_seconds())
    if s % 60 == 0:
        return f"{s // 60} min"
    return f"{s // 60} min {s % 60} s" if s >= 60 else f"{s} s"


def _is_recovery(g: Any) -> bool:
    return getattr(g, "kind", "problem") == "recovery"


def _first(g: Any) -> datetime:
    return min(a.timestamp for a in g.alerts)


def _sorted_alerts(g: Any) -> list[Alert]:
    return sorted(g.alerts, key=lambda a: (a.timestamp, a.alert_id))


def _state_name(state: Any) -> str:
    name = getattr(state, "name", None) or str(getattr(state, "value", state))
    return str(name).upper()


def _rec_label(rec: Any) -> str:
    return getattr(rec, "label", str(rec))


def _tier_value(tier: Any) -> str:
    return str(getattr(tier, "value", tier))


TIER_OPERATOR_TEXT = {"A": "Quick review", "B": "Key-evidence review", "C": "Full review"}  # R3.1, R3.18


def _tier_text(tier: Any) -> str:
    """Operator text for a review tier, e.g. "Full review (tier C)" (R3.1)."""
    v = _tier_value(tier)
    return f"{TIER_OPERATOR_TEXT.get(v, 'Review')} (tier {v})"


def _operator_label(label: Label) -> str:
    """R3.18 on-screen label; UNKNOWN reads "Unknown: <what is missing>"."""
    return "Unknown:" if label is Label.UNKNOWN else label.operator_text


def _exceeds(value: Decimal, threshold: float, comparison: str) -> bool:
    return impact_value_exceeds(value, threshold, comparison)


# --------------------------------------------------------------------------------------
# analyse
# --------------------------------------------------------------------------------------


# D-10 (performance): the noise and gap engines analyse the same window of the same inputs; the last results are
# kept and returned again for an exactly equal request (same alerts and heartbeats by value, the same reference
# objects, as_of, coverage start and configuration). Reports are frozen and never modified by their readers.
_ANALYSE_CACHE: "OrderedDict[tuple, dict[str, CountryReport]]" = OrderedDict()
_ANALYSE_CACHE_SIZE = 2
_ANALYSE_LOCK = threading.Lock()


def _analyse_key(alerts: list, heartbeats: list, reference: Any, as_of: Any, coverage: Any, configs: dict) -> tuple | None:
    try:
        key = (frozenset(alerts), len(alerts), frozenset(heartbeats), len(heartbeats),
               tuple(sorted((c, id(r)) for c, r in (reference or {}).items())),
               tuple(sorted((as_of or {}).items())), tuple(sorted((coverage or {}).items())),
               tuple(sorted(configs.items())))
        hash(key)
        return key
    except TypeError:  # an unhashable configuration or input: not cached
        return None


def analyse(alerts: Iterable[Alert], heartbeats: Iterable[Heartbeat] = (),
            reference: Mapping[str, ReferenceData] | None = None, as_of: Mapping[str, datetime] | None = None,
            *, coverage_start: Mapping[str, datetime] | None = None, **configs: Any) -> dict[str, CountryReport]:
    """One :class:`CountryReport` per country with alerts, in sorted country order.

    ``configs`` may name ``grouping``, ``briefing``, ``lifecycle``, ``correlation``
    and ``review`` configuration objects. ``as_of`` is per country; when absent,
    the country's latest alert time is used. The clock is never read.
    ``coverage_start`` is the optional per-country start of the supplied data (SD-3 K3,
    W6d-Q7); when absent, the country's earliest alert or heartbeat is used.

    Repeated identical requests return the cached reports (D-10).
    """
    alerts, heartbeats = list(alerts), list(heartbeats)
    key = _analyse_key(alerts, heartbeats, reference, as_of, coverage_start, configs)
    if key is not None:
        with _ANALYSE_LOCK:
            hit = _ANALYSE_CACHE.get(key)
            if hit is not None and all(hit[1].get(c) is r for c, r in (reference or {}).items()):
                _ANALYSE_CACHE.move_to_end(key)
                return dict(hit[0])
    out = _analyse(alerts, heartbeats, reference, as_of, coverage_start=coverage_start, **configs)
    if key is not None:
        with _ANALYSE_LOCK:
            _ANALYSE_CACHE[key] = (out, dict(reference or {}))  # holds the references, so their ids stay unique
            while len(_ANALYSE_CACHE) > _ANALYSE_CACHE_SIZE:
                _ANALYSE_CACHE.popitem(last=False)
    return dict(out)


@paused
def _analyse(alerts: Iterable[Alert], heartbeats: Iterable[Heartbeat] = (),
            reference: Mapping[str, ReferenceData] | None = None, as_of: Mapping[str, datetime] | None = None,
            *, coverage_start: Mapping[str, datetime] | None = None, **configs: Any) -> dict[str, CountryReport]:
    """One :class:`CountryReport` per country with alerts, in sorted country order.

    ``configs`` may name ``grouping``, ``briefing``, ``lifecycle``, ``correlation``
    and ``review`` configuration objects. ``as_of`` is per country; when absent,
    the country's latest alert time is used. The clock is never read.
    ``coverage_start`` is the optional per-country start of the supplied data (SD-3 K3,
    W6d-Q7); when absent, the country's earliest alert or heartbeat is used.
    """
    unknown = set(configs) - set(_CONFIG_NAMES)
    if unknown:
        raise TypeError(f"unknown configuration(s): {', '.join(sorted(unknown))}")
    alerts = list(alerts)
    heartbeats = list(heartbeats)
    seen: set[str] = set()
    for a in alerts:
        if a.alert_id in seen:
            raise ValueError(f"duplicate alert_id in input: {a.alert_id!r}")
        seen.add(a.alert_id)
    by_country: dict[str, list[Alert]] = {}
    for a in alerts:  # E0: partition first
        by_country.setdefault(a.country, []).append(a)
    hb_by_country: dict[str, list[Heartbeat]] = {}
    for h in heartbeats:
        hb_by_country.setdefault(h.country, []).append(h)
    as_of = dict(as_of or {})
    for country in as_of:
        if country not in by_country:
            raise ValueError(f"as_of given for {country}, which has no alerts")
    coverage = dict(coverage_start or {})
    for country in coverage:
        if country not in by_country:
            raise ValueError(f"coverage_start given for {country}, which has no alerts")
    return {country: _analyse_country(country, by_country[country], hb_by_country.get(country, []), reference,
                                      as_of.get(country), configs, coverage.get(country))
            for country in sorted(by_country)}


def _analyse_country(country: str, alerts: list[Alert], heartbeats: list[Heartbeat],
                     reference: Mapping[str, ReferenceData] | None, as_of: datetime | None,
                     configs: Mapping[str, Any], coverage_start: datetime | None = None) -> CountryReport:
    grouping = importlib.import_module("cmon.grouping")
    briefing_mod = importlib.import_module("cmon.briefing")
    lifecycle = importlib.import_module("cmon.lifecycle")
    review = importlib.import_module("cmon.review")

    alerts = sorted(alerts, key=lambda a: (a.timestamp, a.alert_id))
    if any(a.country != country for a in alerts) or any(h.country != country for h in heartbeats):
        raise ValueError(f"inputs from more than one country passed to the {country} analysis")
    latest = alerts[-1].timestamp
    if as_of is None:
        as_of = latest
    elif as_of < latest:
        raise ValueError(f"as_of {as_of.isoformat()} for {country} is earlier than its latest alert "
                         f"({alerts[-1].alert_id} at {latest.isoformat()})")
    used_hb = sorted((h for h in heartbeats if h.timestamp <= as_of),
                     key=lambda h: (h.country, h.resource_id, h.source, h.timestamp))
    ignored = sum(1 for h in heartbeats if h.timestamp > as_of)
    ref = (reference or {}).get(country) or empty_reference(country)
    if ref.country != country:
        raise ValueError(f"reference data for {ref.country} passed as {country}")
    alerts, used_hb = resolve_aliases(alerts, used_hb, ref)  # C2 (9.10.1): once, before grouping
    used_hb.sort(key=lambda h: (h.country, h.resource_id, h.source, h.timestamp))

    gcfg = configs.get("grouping") or grouping.GroupingConfig()
    bcfg = configs.get("briefing") or briefing_mod.BriefingConfig()
    lcfg = configs.get("lifecycle")
    ccfg = configs.get("correlation") or CorrelationConfig()
    rcfg = configs.get("review")
    icfg = configs.get("intelligence") or IntelligenceConfig()

    refmap = {country: ref} if reference is not None else None
    groups = list(grouping.group_alerts(alerts, gcfg, reference=refmap))
    if any(g.country != country for g in groups):
        raise ValueError("grouping returned a group from another country")
    brief = briefing_mod.build_briefing(groups, bcfg)
    episodes = list(lifecycle.build_episodes(groups, used_hb, ref, as_of, lcfg))
    situations = build_situations(groups, episodes, ref, as_of, ccfg, heartbeats=used_hb)

    items = {i.group.group_id: i for i in brief.items}
    gmap = {g.group_id: g for g in groups}
    emap = {e.episode_id: e for e in episodes}
    data_start = coverage_start if coverage_start is not None else \
        min([alerts[0].timestamp] + [h.timestamp for h in used_hb])
    ctx = _Ctx(country, ref, as_of, groups, gmap, episodes, used_hb, items, bcfg, ccfg, briefing_mod, review, rcfg,
               icfg, data_start)
    assessments = tuple(_assess(ctx, s, [gmap[g] for g in s.group_ids], [emap[e] for e in s.episode_ids])
                        for s in situations)

    classes = {g.group_id: classes_for_group(g, ref) for g in groups}
    problem_groups = [g for g in groups if not _is_recovery(g)]
    rec_groups = [g for g in groups if _is_recovery(g)]
    n_problem_alerts = sum(len(g.alerts) for g in problem_groups)
    totals = {
        "alerts": len(alerts),
        "problem_alerts": n_problem_alerts,
        "recovery_alerts": sum(len(g.alerts) for g in rec_groups),
        "groups": len(groups),
        "problem_groups": len(problem_groups),
        "recovery_groups": len(rec_groups),
        "duplicates": n_problem_alerts - len(problem_groups),
        "situations": len(situations),
        "correlated_situations": sum(1 for s in situations if len(s.episode_ids) > 1),
        "review_actions": sum(review_action_count(c) for c in classes.values()),
    }
    for rec in briefing_mod.Recommendation:
        totals[f"groups_{rec.value}"] = sum(1 for g in problem_groups if items[g.group_id].recommendation is rec)
        totals[f"situations_{rec.value}"] = sum(1 for a in assessments if a.recommendation is rec)
    cfgs = {
        "grouping": f"window {_dur(gcfg.window)}, similarity_threshold {gcfg.similarity_threshold}",
        "briefing": f"{briefing_mod.rule_set_version(bcfg)}: CALL at {bcfg.call_min_severity.name}, or "
                    f"{bcfg.corroborated_min_severity.name} from {bcfg.corroboration_min_sources} sources; MONITOR at "
                    f"{bcfg.monitor_min_severity.name}",
        "lifecycle": _describe(lcfg) if lcfg is not None else "defaults",
        "correlation": ccfg.describe(),
        "review": _describe(rcfg) if rcfg is not None else "defaults",
        "intelligence": icfg.describe(),
    }
    return CountryReport(country, as_of, ENVIRONMENT, ref.versions(), MappingProxyType(cfgs), ignored,
                         tuple(groups), brief, tuple(episodes), assessments, MappingProxyType(totals),
                         MappingProxyType(classes), ccfg)


def _describe(cfg: Any) -> str:
    parts = []
    for k, v in sorted(vars(cfg).items()):
        if isinstance(v, timedelta):
            v = _dur(v)
        elif hasattr(v, "name"):
            v = v.name
        parts.append(f"{k} {v}")
    return ", ".join(parts)


@dataclass
class _Ctx:
    country: str
    ref: ReferenceData
    as_of: datetime
    groups: list[Any]
    gmap: dict[str, Any]
    episodes: list[Any]
    heartbeats: list[Heartbeat]
    items: dict[str, Any]
    bcfg: Any
    ccfg: CorrelationConfig
    briefing_mod: Any
    review: Any
    rcfg: Any
    icfg: IntelligenceConfig
    data_start: datetime | None = None
    # PI-2: episode start times per (resource_id, condition_key), built on first use.
    episode_starts: dict | None = None
    # Performance: per-resource lookups over ctx.groups / ctx.heartbeats / ctx.episodes (_by_resource).
    resource_index: dict | None = None


def _by_resource(ctx: "_Ctx") -> dict:
    """Per-resource lookups built once per country: alert and heartbeat timestamps, alias names, the first
    group's category and the episodes, each in the order of ctx.groups / ctx.heartbeats / ctx.episodes."""
    if ctx.resource_index is None:
        alerts: dict[str, list[datetime]] = {}
        names: dict[str, set] = {}
        category: dict[str, Any] = {}
        for g in ctx.groups:
            category.setdefault(g.resource_id, g.category)
            for a in g.alerts:
                alerts.setdefault(a.resource_id, []).append(a.timestamp)
                if a.attribute(ALIAS_ATTR_NAME):
                    names.setdefault(g.resource_id, set()).add(
                        (a.source, a.attribute(ALIAS_ATTR_NAME), a.attribute(ALIAS_ATTR_REF)))
        beats: dict[str, list[datetime]] = {}
        for h in ctx.heartbeats:
            beats.setdefault(h.resource_id, []).append(h.timestamp)
        eps: dict[str, list[Any]] = {}
        for e in ctx.episodes:
            eps.setdefault(e.resource_id, []).append(e)
        ctx.resource_index = {"alerts": alerts, "beats": beats, "names": names, "category": category, "eps": eps}
    return ctx.resource_index


# --------------------------------------------------------------------------------------
# One situation
# --------------------------------------------------------------------------------------


def _assess(ctx: _Ctx, sit: Situation, groups: list[Any], episodes: list[Any]) -> SituationAssessment:
    groups = sorted(groups, key=lambda g: (_first(g), g.group_id))
    problem = [g for g in groups if not _is_recovery(g)]
    episodes = sorted(episodes, key=lambda e: (e.first_problem_at, e.episode_id))
    rec, driver = _situation_recommendation(ctx, problem)
    impact, impact_observed, impact_gaps, impact_detail = _customer_impact(ctx, problem)
    subjects: dict[Statement, set[str]] = {}
    missing = _missing_information(ctx, groups, problem, episodes, impact_gaps, subjects)
    supporting, conflicting = _evidence(sit)
    tier_input = _tier_input(ctx, sit, groups, episodes, rec, missing, impact_observed)
    checklist, rule2 = None, None
    if rchecks.applies(episodes):  # SD-3 (R14.1)
        checklist = _recovery_checklist(ctx, episodes, impact, impact_detail, tier_input, missing, subjects)
        rule2 = _rule2_group(ctx, problem)
    situation_rule = ""
    Rec = ctx.briefing_mod.Recommendation
    if checklist is not None and checklist.all_pass and rule2 is None and rec is Rec.CALL_ADMINISTRATOR \
            and ctx.items[driver.group_id].rule == 1:  # R14.2, R14.11: Rule 1 alone, all PASS -> MONITOR
        rec, situation_rule = Rec.MONITOR, rchecks.RULE_1R
        tier_input = replace(tier_input, recommendation=rec)
    tier, reasons = ctx.review.compute_tier(tier_input, ctx.rcfg)
    explanation = _explanation(ctx, sit, problem, episodes, rec, driver, checklist, rule2, situation_rule)
    thresholds = resolve_profile(
        ctx.ref.review_profiles,
        sorted({a for g in groups for a in ctx.ref.profile_applications(g.resource_id)})).follow_up
    return SituationAssessment(
        situation=sit, recommendation=rec, what_happened=_what_happened(groups),
        affected_applications=_affected_applications(ctx, groups), root_cause=_root_cause(sit),
        supporting=supporting, conflicting=conflicting, recovery=_recovery(ctx, groups, episodes),
        customer_impact=impact,
        recommendation_explanation=explanation,
        missing_information=missing, review_tier=tier, tier_reasons=tuple(reasons),
        highlighted_alert_ids=tuple(ctx.review.highlighted_alert_ids(groups)),
        related_events=_related_events(sit, episodes), tier_input=tier_input,
        customer_impact_detail=impact_detail,
        follow_up_thresholds=thresholds,
        recovery_checklist=checklist, situation_rule=situation_rule,
        affected_application_details=_application_details(ctx, groups),
        explainability=_explainability(ctx, problem, rec, driver, explanation, checklist, rule2, situation_rule),
        contacts=_contact_records(ctx, sit, driver) if rec is Rec.CALL_ADMINISTRATOR else (),
        mandatory_call=_mandatory_call(ctx, episodes, problem),
        dependency_graph=_dependency_graph(ctx, sit, groups, episodes),
        forecast=_forecast(ctx, groups, thresholds))


def _forecast(ctx: _Ctx, groups: list[Any], thresholds: Any) -> dict:
    """9.10.4. PI-1 recurrence watch (DERIVED, against the approved T8 threshold); the outlook (PI-2) is
    added separately and stays hidden from analysts until its accuracy gate passes (SDN-11)."""
    return {"recurrence_watch": _recurrence_watch(ctx, groups, thresholds),
            "recurrence_outlook": _recurrence_outlook(ctx, groups)}


FORECAST_METHOD = "P1-poisson v1"
NAIVE_RECENT_WINDOW = timedelta(days=7)
_FCAST_TAIL = "It changes no recommendation, tier or trigger."


def _hm(td: timedelta) -> str:
    m = max(int(td.total_seconds()) // 60, 0)
    return f"{m // 60} h {m % 60} min"


def _hours(td: timedelta) -> str:
    """A horizon in hours, as 9.10.4 states it ("24 h"); "h min" when not whole hours."""
    s = int(td.total_seconds())
    return f"{s // 3600} h" if s % 3600 == 0 else _hm(td)


def _span(td: timedelta) -> str:
    """A configured span in words: "7 days", "1 day", "36 h", else "h min"."""
    s = int(td.total_seconds())
    if s and s % 86400 == 0:
        return f"{s // 86400} day{'s' if s // 86400 != 1 else ''}"
    return f"{s // 3600} h" if s % 3600 == 0 else _hm(td)


def _episode_starts(ctx: _Ctx) -> dict[tuple[str, str], list[datetime]]:
    """Episode start times per (resource_id, condition_key); the key is that of the episode's first problem
    alert, the same key PI-1 and T8 use."""
    if ctx.episode_starts is None:
        out: dict[tuple[str, str], list[datetime]] = {}
        for e in ctx.episodes:
            index = _alert_index([ctx.gmap[g] for g in e.problem_group_ids if g in ctx.gmap])
            rows = [r for r in index if r["event_type"] == "problem"] or index
            if rows:
                out.setdefault((e.resource_id, rows[0]["condition_key"]), []).append(e.first_problem_at)
        ctx.episode_starts = {k: sorted(v) for k, v in out.items()}
    return ctx.episode_starts


def _recurrence_outlook(ctx: _Ctx, groups: list[Any]) -> list[dict]:
    """PI-2 (9.10.4): INFERRED forecast, not observed. Episodes of the key in [data_start, as_of] over the
    coverage hours give a Poisson rate; p = 1 - exp(-rate x horizon). Gated on history and episode count.
    Computed only; never in the analyst or executive views until Lara's accuracy gate passes (SDN-11)."""
    cfg = ctx.icfg
    start = ctx.data_start or ctx.as_of
    coverage = max(ctx.as_of - start, timedelta(0))
    hours = coverage.total_seconds() / 3600
    horizon_h = cfg.forecast_horizon.total_seconds() / 3600
    keys = sorted({(r["resource_id"], r["condition_key"]) for r in _alert_index(groups)
                   if r["event_type"] == "problem"})
    starts = _episode_starts(ctx)
    out = []
    for rid, key in keys:
        times = [t for t in starts.get((rid, key), []) if start <= t <= ctx.as_of]
        n = len(times)
        base = {"episodes": n, "coverage_hours": round(hours, 2)}
        lead = f"Forecast, not observed: {rid} {key}:"
        needs = []
        if coverage < cfg.forecast_min_history:
            needs.append(f"needs {_span(cfg.forecast_min_history)} of history; have {_hm(coverage)}")
        if n < cfg.forecast_min_events:
            needs.append(f"needs {cfg.forecast_min_events} episodes; have {n}")
        item = {"resource_id": rid, "condition_key": key, "horizon_hours": round(horizon_h, 2), "base_rate": base,
                "method": FORECAST_METHOD}
        if needs:
            out.append({**item, "status": "insufficient_history", "probability": None, "naive_recent": None,
                        "statement": Statement(Label.UNKNOWN, f"{lead} {'; '.join(needs)}. {_FCAST_TAIL}", (),
                                               "FCAST").to_dict()})
            continue
        p = 1 - math.exp(-(n / hours) * horizon_h)
        recent = sum(1 for t in times if t >= ctx.as_of - NAIVE_RECENT_WINDOW) >= 2
        text = (f"{lead} {n} episodes in {_hm(coverage)} of data; at that base rate the chance of another "
                f"episode in the next {round(horizon_h)} h is about {p:.2f} ({FORECAST_METHOD}, no seasonality). "
                f"{_FCAST_TAIL}")
        out.append({**item, "status": "forecast", "probability": round(p, 2), "naive_recent": recent,
                    "statement": Statement(Label.INFERRED, text, (FORECAST_METHOD, "SDN-11"), "FCAST").to_dict()})
    return out


def _recurrence_watch(ctx: _Ctx, groups: list[Any], th: Any) -> list[dict]:
    """PI-1: per (resource_id, condition_key) of the situation's problem alerts, the latest T8 window
    (anchored on the key's first alert, inclusive; the next alert outside it starts a new window)."""
    count_limit, minutes = th.recurrence_count, th.recurrence_window_minutes
    window = timedelta(minutes=minutes)
    prof = ", ".join(f"{pid} v{v}" for pid, v in th.profiles) or "RP-GLOBAL"
    keys: dict[tuple[str, str], list[datetime]] = {}
    for row in _alert_index(groups):
        if row["event_type"] != "problem":
            continue
        keys.setdefault((row["resource_id"], row["condition_key"]), []).append(datetime.fromisoformat(row["timestamp"]))
    out = []
    for (rid, key), times in sorted(keys.items()):
        anchor, n = None, 0
        for t in sorted(times):
            if anchor is None or t - anchor > window:
                anchor, n = t, 1
            else:
                n += 1
        end = anchor + window
        if n > count_limit:
            status = "exceeded"
        elif ctx.as_of > end:
            status = "window_closed"
        elif n == count_limit:
            status = "next_exceeds"
        else:
            status = "below"
        more = max(count_limit + 1 - n, 0)
        tail = "it is already exceeded" if n > count_limit else f"{more} more would exceed it"
        text = (f"{rid} {key}: {n} alerts since {_when(anchor, ctx.as_of)} (window to {_when(end, ctx.as_of)}); "
                f"more than {count_limit} in {minutes} min is a material recurrence after an approval ({prof}); "
                f"{tail}. This counts toward T8 only after an approval baseline.")
        out.append({"resource_id": rid, "condition_key": key, "count": n, "anchor_at": anchor.isoformat(),
                    "window_end": end.isoformat(), "threshold_count": count_limit, "window_minutes": minutes,
                    "profiles": [[pid, v] for pid, v in th.profiles], "status": status,
                    "statement": Statement(Label.DERIVED, text, ("T8", "SD-8", prof), "RWATCH").to_dict()})
    return out


_STATE_WEIGHT = {"ONGOING": 0, "DETECTED": 1, "RECOVERY_DETECTED": 2, "RECOVERY_VALIDATED": 3}


def _category_text(c: Any) -> str | None:
    return None if c is None else (c.value if hasattr(c, "value") else str(c))


def _dependency_graph(ctx: _Ctx, sit: Situation, groups: list[Any], episodes: list[Any]) -> dict:
    """W8f plus 9.10.2 (G1-G10): the situation's components, their one-hop catalogue neighbours, the
    concurrent unmapped resources (M1), components on impact paths, their applications and services.

    Dependency edges are the catalogue edges between nodes (``from`` depends on ``to``, same ``type``,
    with its C1 ``edge_class``). ``on_leading_path`` marks edges on a dependency path from a component the
    leading candidate explains to the leading candidate. Membership (``part_of``) and ``serves`` edges are
    not catalogue edges. Order: components, applications, services, each by ID; edges by (kind, from, to,
    type). Built only from this country's reference data; never states health.
    """
    ref, cat, cfg = ctx.ref, ctx.ref.catalogue, ctx.ccfg
    in_sit = sorted({g.resource_id for g in groups})
    mapped = [r for r in in_sit if ref.is_mapped(r)]
    context: dict[str, str] = {r: "in_situation" for r in in_sit}
    if cat is not None:
        for r in mapped:
            for n in sorted({d.to_id for d in cat.providers(r)} | {d.from_id for d in cat.dependants(r)}):
                context.setdefault(n, "neighbour")
    if len({e.resource_id for e in episodes if ref.is_mapped(e.resource_id)}) >= 2:  # same rule as M1
        for g in concurrent_unmapped_groups(activity(episodes), ctx.groups, ref, cfg):
            context.setdefault(g.resource_id, "concurrent_unmapped")
    roles = {c.resource_id: c for c in sit.candidates}
    lead = next((c for c in sit.candidates if c.role == ROLE_LEADING), None)
    details = _application_details(ctx, groups)
    app_ids = [row["application_id"] for row in details]
    services = [sv for sv in (cat.services() if cat is not None else ())
                if set(sv.application_ids) & set(app_ids)]
    paths = _impact_paths(cat, lead.resource_id if lead else None, app_ids, services) if cat is not None else []
    for p in paths:
        for n in p["nodes"]:
            if cat.component(n) is not None:
                context.setdefault(n, "impact_path")
    # G10: cap, dropping neighbour components with no alert, in descending ID order.
    own_eps = [e for e in episodes]
    unmapped_rids = {r for r, c in context.items() if c == "concurrent_unmapped"}
    unmapped_eps = [e for e in ctx.episodes if e.resource_id in unmapped_rids] if unmapped_rids else []
    states: dict[str, Any] = {}
    for e in own_eps + unmapped_eps:
        st = _state_name(e.state)
        cur = states.get(e.resource_id)
        if cur is None or _STATE_WEIGHT.get(st, 9) < _STATE_WEIGHT.get(_state_name(cur.state), 9):
            states[e.resource_id] = e
    total = len(context) + len(details) + len(services)
    omitted: list[str] = []
    for r in sorted((r for r, c in context.items() if c == "neighbour" and r not in states), reverse=True):
        if total - len(omitted) <= ctx.icfg.graph_max_nodes:
            break
        omitted.append(r)
    for r in omitted:
        del context[r]
    ids = sorted(context)
    start = min([e.first_problem_at for e in episodes] or [_first(g) for g in groups]) - cfg.correlation_window
    nodes = []
    for r in ids:
        comp = cat.component(r) if cat is not None else None
        c = roles.get(r)
        e = states.get(r)
        status = _state_name(e.state) if e is not None else ("RECOVERY_ONLY" if r in in_sit else "NO_ALERT")
        monitored = bool(comp.monitored_by) if comp is not None else None
        idx = _by_resource(ctx)
        heard = any(start <= t <= ctx.as_of for t in idx["beats"].get(r, ())) or \
            any(start <= t <= ctx.as_of for t in idx["alerts"].get(r, ()))
        names = sorted(idx["names"].get(r, ()))
        nodes.append({
            "id": r, "kind": "component", "name": comp.name if comp else r, "country": ctx.country,
            "category": comp.category.value if comp else _category_text(_by_resource(ctx)["category"].get(r)),
            "mapped": comp is not None, "in_situation": r in in_sit, "status": status,
            "criticality": cat.criticality_of(r) if comp else UNKNOWN,
            "effective_criticality": ref.effective_criticality(r),
            "candidate_role": c.role if c else None, "candidate_rank": c.rank if c else None,
            "monitored": monitored, "heard": heard,
            "status_reason": _status_reason(ctx, status, e, monitored, heard, start, cat).to_dict(),
            "context": context[r],
            "observed_names": [{"source": s_, "name": n_, "alias_ref": a_} for s_, n_, a_ in names],
            "layer": None})
    edges = []
    idset = set(ids)
    if cat is not None:
        explained = set(lead.explained) if lead else set()
        reach_from = explained | {p for e in explained for p in cat.transitive_providers(e)}
        for r in ids:
            if cat.component(r) is None:
                continue
            for d in cat.providers(r):
                if d.to_id not in idset:
                    continue
                on = lead is not None and (d.to_id == lead.resource_id
                                           or lead.resource_id in cat.transitive_providers(d.to_id)) \
                    and d.from_id in reach_from
                edges.append({"kind": "dependency", "from": d.from_id, "to": d.to_id, "type": d.type,
                              "on_leading_path": bool(on), "edge_class": EDGE_CLASS.get(d.type)})
    layers = _layers([n["id"] for n in nodes if n["mapped"]], [(e["from"], e["to"]) for e in edges])
    for n in nodes:
        n["layer"] = layers.get(n["id"])
    for row in details:
        nodes.append({"id": row["application_id"], "kind": "application", "name": row["name"],
                      "country": ctx.country, "criticality": row["criticality"],
                      "customer_facing": row["customer_facing"], "relation": row["relation"], "layer": 1})
    for sv in sorted(services, key=lambda x: x.service_id):
        nodes.append({"id": sv.service_id, "kind": "service", "name": sv.name, "country": ctx.country,
                      "customer_facing": bool(sv.customer_facing), "layer": 0})
        for aid in sorted(set(sv.application_ids) & set(app_ids)):
            edges.append({"kind": "serves", "from": aid, "to": sv.service_id, "type": "serves",
                          "on_leading_path": False, "edge_class": None})
    if cat is not None:
        for r in ids:
            for a in (cat.applications_of(r) if cat.component(r) else ()):
                if a.application_id in app_ids:
                    edges.append({"kind": "membership", "from": r, "to": a.application_id, "type": "part_of",
                                  "on_leading_path": False, "edge_class": None})
    edges.sort(key=lambda e: (e["kind"], e["from"], e["to"], e["type"]))
    return {"leading": lead.resource_id if lead else None, "nodes": nodes, "edges": edges,
            "affected_applications": app_ids,
            "graph_version": "1", "catalogue_ref": cat.ref if cat is not None else None,
            "edge_classes": EDGE_CLASSES_VERSION,
            "impact_paths": [{"from": p["from"], "to": p["to"], "nodes": p["nodes"],
                              "statement": Statement(Label.INFERRED, "Possible impact path (INFERRED, not observed): "
                                                     + " → ".join(p["nodes"]) + ". This never changes customer "
                                                     "impact.", (cat.ref,), "GPATH").to_dict()} for p in paths],
            "omitted": {"nodes": sorted(omitted),
                        "reason": (f"graph_max_nodes {ctx.icfg.graph_max_nodes}: neighbour components with no alert "
                                   f"omitted") if omitted else None}}


def _status_reason(ctx: _Ctx, status: str, e: Any, monitored: bool | None, heard: bool, start: datetime,
                   cat: Any) -> Statement:
    """9.10.2 G4: why a node has its status; never a health statement."""
    if status in ("DETECTED", "ONGOING") and e is not None:
        first = min((a for gid in e.problem_group_ids if gid in ctx.gmap for a in ctx.gmap[gid].alerts),
                    key=lambda a: (a.timestamp, a.alert_id), default=None)
        return Statement(Label.OBSERVED, f"Problem open since {_when(e.first_problem_at, ctx.as_of)}",
                         (first.alert_id,) if first else ("lifecycle rules",), "GSTATUS")
    if status == "RECOVERY_DETECTED" and e is not None:
        why = f": {e.blockers[0].text}" if e.blockers else ""
        return Statement(Label.OBSERVED, f"Recovery reported, not yet confirmed{why}",
                         tuple(e.recovery_alert_ids[:1]) or ("lifecycle rules",), "GSTATUS")
    if status == "RECOVERY_VALIDATED" and e is not None:
        # Q-U5 (9.10.2): name the evidence, recovery alerts first, then the episode's evidence_refs (R1.21).
        ids = tuple(dict.fromkeys((*e.recovery_alert_ids, *e.evidence_refs)))
        text = "Recovery confirmed by evidence" + (f": {', '.join(ids)}" if ids else "")
        refs = tuple(dict.fromkeys((*ids, *e.policy.policy_refs)))
        return Statement(Label.DERIVED, text, refs or ("lifecycle rules",), "GSTATUS")
    if status == "RECOVERY_ONLY":
        return Statement(Label.UNKNOWN, "Recovery with no matching problem (M11)", (), "GSTATUS")
    if monitored and heard:
        return Statement(Label.DERIVED, "No problem evidence (not a health statement)",
                         (cat.ref,) if cat is not None else ("M2 rule",), "GSTATUS")
    if not monitored:
        return Statement(Label.UNKNOWN, "not monitored", (), "GSTATUS")
    return Statement(Label.UNKNOWN, f"no alert or heartbeat since {_when(start, ctx.as_of)}", (), "GSTATUS")


def _layers(ids: list[str], edges: list[tuple[str, str]]) -> dict[str, int]:
    """9.10.2 G7: 2 + the longest chain from a component with no included dependant, cycles condensed."""
    out: dict[str, list[str]] = {i: [] for i in ids}
    for a, b in edges:
        if a in out and b in out:
            out[a].append(b)
    # Tarjan (recursive is fine: graphs are capped at graph_max_nodes).
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    comp_of: dict[str, int] = {}
    counter = [0]
    ncomp = [0]

    def visit(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in sorted(out[v]):
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            while True:
                w = stack.pop()
                on.discard(w)
                comp_of[w] = ncomp[0]
                if w == v:
                    break
            ncomp[0] += 1

    for v in sorted(ids):
        if v not in index:
            visit(v)
    succ: dict[int, set[int]] = {c: set() for c in range(ncomp[0])}
    preds: dict[int, set[int]] = {c: set() for c in range(ncomp[0])}
    for a in ids:
        for b in out[a]:
            ca, cb = comp_of[a], comp_of[b]
            if ca != cb:
                succ[ca].add(cb)
                preds[cb].add(ca)
    depth: dict[int, int] = {}

    def d(c: int) -> int:
        if c not in depth:
            depth[c] = 0 if not preds[c] else 1 + max(d(p) for p in preds[c])
        return depth[c]

    return {i: 2 + d(comp_of[i]) for i in ids}


def _impact_paths(cat: Any, leader: str | None, app_ids: list[str], services: list[Any]) -> list[dict]:
    """9.10.2 G9: shortest consumer path from the leader to a component of each affected application
    (BFS over dependants, sorted, no hop limit), continued to the application and its service."""
    if leader is None or cat.component(leader) is None:
        return []

    def chain(app_id: str) -> list[str] | None:
        prev: dict[str, str] = {}
        frontier, seen = [leader], {leader}
        while frontier:
            for node in frontier:
                if any(a.application_id == app_id for a in cat.applications_of(node)):
                    out = [node]
                    while out[-1] != leader:
                        out.append(prev[out[-1]])
                    return list(reversed(out))
            nxt = []
            for node in frontier:
                for dep in sorted(cat.dependants(node), key=lambda x: x.from_id):
                    if dep.from_id not in seen:
                        seen.add(dep.from_id)
                        prev[dep.from_id] = node
                        nxt.append(dep.from_id)
            frontier = nxt
        return None

    chains = {a: chain(a) for a in app_ids}
    out = []
    served: set[str] = set()
    for sv in sorted(services, key=lambda x: x.service_id):
        opts = sorted((chains[a] + [a] for a in sorted(set(sv.application_ids) & set(app_ids)) if chains[a]),
                      key=lambda ns: (len(ns), ns))
        served |= set(sv.application_ids)
        if opts:
            out.append({"from": leader, "to": sv.service_id, "nodes": opts[0] + [sv.service_id]})
    for a in app_ids:
        if a not in served and chains[a]:
            out.append({"from": leader, "to": a, "nodes": chains[a] + [a]})
    return out


def _mandatory_call(ctx: _Ctx, episodes: list[Any], problem: list[Any]) -> bool | None:
    """api-contracts 2.3: true if any application of a problem component states true, false only if every
    one states false, otherwise null (absent means UNKNOWN). Same per-application chain as K6."""
    pids = {g.group_id for g in problem}
    keys = {(e.resource_id, e.condition_id) for e in episodes if pids & set(e.problem_group_ids)}
    covered = {r for r, _ in keys}
    keys |= {(g.resource_id, None) for g in problem if g.resource_id not in covered}
    values = [m.value for r, c in sorted(keys, key=lambda k: (k[0], k[1] or "")) for m in ctx.ref.mandatory_call(r, c)]
    if not values:
        return None
    if any(v is True for v in values):
        return True
    return False if all(v is False for v in values) else None


_REASON_ENUM = {"missing": "missing", "incomplete": "incomplete", "too old": "too_old", "date after as_of": "future"}


def _ownership_dict(own: Any, comp: Any, as_of: datetime | None, max_age_days: int, cref: str) -> dict:
    """api-contracts 2.6 ``ownership``; status and reason use the contract enums (G-9: four reasons)."""
    v = comp.ownership_verification if comp is not None else None
    age = None
    if v is not None and v.verified_on is not None and as_of is not None:
        age = (as_of.astimezone(timezone.utc).date() - v.verified_on).days
    return {"status": own.status.replace(" ", "_"),
            "reason": _REASON_ENUM.get(own.reason) if own.status == "NOT VERIFIED" else None,
            "source": v.source if v else None,
            "verified_on": v.verified_on.isoformat() if v and v.verified_on else None,
            "verified_by_role": v.verified_by_role if v else None,
            "age_days": age, "max_age_days": max_age_days, "catalogue_ref": cref}


def _contact_targets(sit: Situation, driver: Any) -> list[tuple[str, str]]:
    ranked = [c for c in sit.candidates if c.role == ROLE_LEADING] + \
             [c for c in sit.candidates if c.role == ROLE_ALTERNATIVE]
    return [(c.resource_id, ROLE_TEXT[c.role]) for c in ranked] or [(driver.resource_id, "the CALL group")]


def _contact_records(ctx: _Ctx, sit: Situation, driver: Any) -> tuple[Mapping[str, Any], ...]:
    """Same targets and order as the CONTACT lines."""
    cat = ctx.ref.catalogue
    out = []
    for n, (rid, role) in enumerate(_contact_targets(sit, driver)):
        comp = cat.component(rid) if cat else None
        own = ownership_status(cat, rid, ctx.as_of, ctx.icfg.ownership_max_age)
        known = comp is not None and bool(comp.owner_team) and bool(comp.oncall_ref)
        out.append(MappingProxyType({
            "resource_id": rid, "role": role, "order": n, "label": "INFERRED" if known else "UNKNOWN",
            "owner_team": comp.owner_team if known else None, "oncall_ref": comp.oncall_ref if known else None,
            "ownership": MappingProxyType(_ownership_dict(own, comp, ctx.as_of, ctx.icfg.ownership_max_age.days,
                                                          cat.ref if cat else ""))}))
    return tuple(out)


def _application_details(ctx: _Ctx, groups: list[Any]) -> tuple[Mapping[str, Any], ...]:
    """W8e: the applications of the situation's components ("direct") and of their transitive
    dependants ("dependant"), as in the Affected applications heading; canonical-JSON safe."""
    ref, cat = ctx.ref, ctx.ref.catalogue
    if cat is None:
        return ()
    rows: dict[str, dict[str, Any]] = {}
    mapped = sorted({g.resource_id for g in groups if ref.is_mapped(g.resource_id)})
    for rid in mapped:
        for a in cat.applications_of(rid):
            r = rows.setdefault(a.application_id, {"app": a, "relation": "direct", "resources": set()})
            r["relation"] = "direct"
            r["resources"].add(rid)
    for rid in mapped:
        for d in sorted(cat.transitive_dependants(rid)):
            for a in cat.applications_of(d):
                r = rows.setdefault(a.application_id, {"app": a, "relation": "dependant", "resources": set()})
                if r["relation"] == "dependant":
                    r["resources"].add(rid)
    return tuple(MappingProxyType({
        "application_id": aid, "name": r["app"].name, "criticality": r["app"].criticality,
        "customer_facing": bool(r["app"].customer_facing), "relation": r["relation"],
        "resource_ids": tuple(sorted(r["resources"]))}) for aid, r in sorted(rows.items()))


def _explainability(ctx: _Ctx, problem: list[Any], rec: Any, driver: Any, explanation: tuple[Statement, ...],
                    checklist: Any, rule2: tuple[Any, str] | None, situation_rule: str) -> Explainability:
    """W8e: regroup the existing explanation lines and restate the adjacent rules; no new rule."""
    Rec = ctx.briefing_mod.Recommendation
    cfg = ctx.bcfg
    rule_set = ctx.briefing_mod.rule_set_version(cfg)
    by = lambda *codes: [s for s in explanation if s.code in codes]  # noqa: E731
    if driver is None:
        rule = "Rule 4"
    else:
        rule = situation_rule or f"Rule {ctx.items[driver.group_id].rule}"
    why = by("RULE", "GROUPRULE", "OTHERS", "RECSTATE") + (by("RCHECK") if situation_rule else [])
    why_not: list[tuple[str, Statement]] = []
    change: list[Statement] = by("CF", "ESC")
    top = max((a.severity for g in problem for a in g.alerts), default=None)
    ids = tuple(sorted({a for g in problem for a in _evidence_ids(g)}))

    def d(text: str, refs: tuple[str, ...], code: str) -> Statement:
        return Statement(Label.DERIVED, text, refs, code)

    not_call = d(f"Not CALL ADMINISTRATOR: no alert at {cfg.call_min_severity.name} (Rule 1) and no group with "
                 f"{cfg.corroborated_min_severity.name} or higher from {cfg.corroboration_min_sources} sources (Rule 2)",
                 ("Rule 1", "Rule 2", rule_set), "WHYNOT")
    if rec is Rec.CALL_ADMINISTRATOR:
        why_not += [(Rec.MONITOR.value, s) for s in by("LOWER")]
        if checklist is not None:
            why_not += [(Rec.MONITOR.value, s) for s in by("RETAIN")]
            if rule2 is None and ctx.items[driver.group_id].rule == 1:
                failed = ", ".join(c.code for c in checklist.not_passed)
                change.append(d(f"MONITOR under Rule 1R if {failed} passed (all of K0–K6) and no group met Rule 2",
                                (rchecks.RULE_1R, "Rule 1", "Rule 2", rule_set), "WHYCHANGE"))
        why_not.append((Rec.NO_ACTION.value, d(
            f"Not NO ACTION: problem alerts reach {top.name}, at or above the MONITOR threshold "
            f"{cfg.monitor_min_severity.name}; Rule 4 applies only below it", ("Rule 4", rule_set) + ids, "WHYNOT")))
    elif rec is Rec.MONITOR and situation_rule:
        why_not.append((Rec.CALL_ADMINISTRATOR.value, d(
            "Not CALL ADMINISTRATOR: Rule 1 fired, but all seven recovery checks passed and no group meets Rule 2",
            (rchecks.RULE_1R, "Rule 1", "Rule 2", rule_set), "WHYNOT")))
        why_not.append((Rec.NO_ACTION.value, d("Not NO ACTION: Rule 1R never gives NO ACTION",
                                               (rchecks.RULE_1R, rule_set), "WHYNOT")))
    elif rec is Rec.MONITOR:
        why_not.append((Rec.CALL_ADMINISTRATOR.value, not_call))
        why_not.append((Rec.NO_ACTION.value, d(
            f"Not NO ACTION: problem alert at {top.name}, at or above the MONITOR threshold "
            f"{cfg.monitor_min_severity.name} (Rule 3)", ("Rule 3", rule_set) + ids, "WHYNOT")))
    else:
        why_not.append((Rec.CALL_ADMINISTRATOR.value, not_call))  # EX-1: every other level
        why_not.append((Rec.MONITOR.value, d(
            f"Not MONITOR: no problem alert at {cfg.monitor_min_severity.name} or higher (Rule 3)",
            ("Rule 3", "Rule 4", rule_set) + ids, "WHYNOT")))
    return Explainability(rec.value, rule, tuple(why), tuple(why_not), tuple(change))


def _recovery_checklist(ctx: _Ctx, episodes: list[Any], impact: Statement, impact_detail: Mapping[str, Any],
                        tier_input: Any, missing: tuple[Statement, ...],
                        subjects: Mapping[Statement, set[str]]) -> Any:
    """SD-3 K0-K6 over the values this assessment already holds (sprint plan 9.6.2, 9.7.5)."""
    crit = rchecks.critical_episodes(episodes)
    crit_res = sorted({e.resource_id for e in crit})
    mandatory: dict[str, tuple[Any, ...]] = {}
    for e in crit:
        mandatory[e.resource_id] = tuple(dict.fromkeys(mandatory.get(e.resource_id, ())
                                                       + ctx.ref.mandatory_call(e.resource_id, e.condition_id)))
    return rchecks.evaluate(
        as_of=ctx.as_of, situation_episodes=episodes, country_episodes=ctx.episodes,
        criticality={r: ctx.ref.effective_criticality(r) for r in crit_res},
        impact_status=str(impact_detail.get("status", "")), impact_text=impact.text, impact_refs=tuple(impact.refs),
        signals=ctx.review.conflict_signals(tier_input),
        missing=[(s, frozenset(subjects.get(s, ()))) for s in missing], mandatory=mandatory,
        data_start=ctx.data_start, transient_max=ctx.icfg.transient_max,
        recurrence_window=ctx.icfg.recurrence_window)


def _rule2_group(ctx: _Ctx, problem: list[Any]) -> tuple[Any, str] | None:
    """R14.2: the first problem group that meets Rule 2 on its own (severities capped below the CALL threshold)."""
    cfg = ctx.bcfg
    cap = Severity(int(cfg.call_min_severity) - 1)
    for g in problem:
        r, rule, reason = ctx.briefing_mod.decide_alerts(tuple(g.alerts), cfg, cap)
        if r is ctx.briefing_mod.Recommendation.CALL_ADMINISTRATOR and rule == 2:
            return g, reason
    return None


def _situation_recommendation(ctx: _Ctx, problem: list[Any]):
    Rec = ctx.briefing_mod.Recommendation
    if not problem:
        return Rec.NO_ACTION, None
    best = min(problem, key=lambda g: (ctx.items[g.group_id].recommendation.priority, ctx.items[g.group_id].rule,
                                       _first(g), g.group_id))
    return ctx.items[best.group_id].recommendation, best


def _evidence_ids(g: Any) -> tuple[str, ...]:
    top = max(a.severity for a in g.alerts)
    return tuple(a.alert_id for a in _sorted_alerts(g) if a.severity == top)


# --- point 1: what happened ----------------------------------------------------------


def _alias_note(alerts: list[Alert]) -> str:
    """C2 (9.10.1): "; reported as <name> by <source> (alias <ref>)" per distinct (source, name), sorted."""
    seen = sorted({(a.source, a.attribute(ALIAS_ATTR_NAME), a.attribute(ALIAS_ATTR_REF)) for a in alerts
                   if a.attribute(ALIAS_ATTR_NAME)})
    return "".join(f"; reported as {n} by {s_} (alias {r})" for s_, n, r in seen)


def _what_happened(groups: list[Any]) -> tuple[Statement, ...]:
    problem = [g for g in groups if not _is_recovery(g)]
    rec = [g for g in groups if _is_recovery(g)]
    n_p = sum(len(g.alerts) for g in problem)
    n_r = sum(len(g.alerts) for g in rec)
    out = [Statement(Label.DERIVED, f"{len(groups)} group(s): {len(problem)} problem group(s) with {n_p} problem "
                                    f"alert(s) ({n_p - len(problem)} duplicate(s)), {len(rec)} recovery group(s) "
                                    f"with {n_r} recovery alert(s)", ("grouping rules",), "GROUPS")]
    for g in groups:
        alerts = _sorted_alerts(g)
        ids = tuple(a.alert_id for a in alerts)
        span = (_hms(alerts[0].timestamp) if len(alerts) == 1
                else f"{_hms(alerts[0].timestamp)}-{_hms(alerts[-1].timestamp)}")
        srcs = ", ".join(sorted({a.source for a in alerts}))
        if _is_recovery(g):
            linked = getattr(g, "linked_group_id", None)
            tail = f"recovers problem group {linked}" if linked else "Recovery without a matching problem in this input"
            out.append(Statement(Label.OBSERVED, f"{g.resource_id} ({g.category.value}), group {g.group_id}: "
                                                 f"{len(alerts)} recovery alert(s) from {srcs} at {span}, "
                                                 f"{g.lead_alert.title!r}; {tail}", ids, "GROUP"))
            continue
        out.append(Statement(Label.OBSERVED, f"{g.resource_id} ({g.category.value}), group {g.group_id}: {len(alerts)} "
                                             f"problem alert(s) from {srcs}, {span}, max {g.max_severity.name}; lead "
                                             f"{g.lead_alert.alert_id} {g.lead_alert.title!r}{_alias_note(alerts)}",
                             ids, "GROUP"))
        unclassified = [c.alert_id for c in getattr(g, "classifications", ())
                        if str(getattr(c.event_type, "value", c.event_type)) == "unclassified"]
        if unclassified:
            out.append(Statement(Label.DERIVED, f"{g.resource_id}: {', '.join(unclassified)} matched recovery wording "
                                                f"but is treated as a problem (UNCLASSIFIED, flagged)",
                                 tuple(unclassified), "UNCL"))
    return tuple(out)


# --- point 2: related events ---------------------------------------------------------


def spanning_links(sit: Situation, episodes: Iterable[Any]) -> tuple[tuple[str, Any], ...]:
    """The links that join each episode after the first (sprint-plan 9.3, W8-2); display only.

    Kruskal over the situation's links sorted by (hop count, later first-problem time of the pair,
    earlier first-problem time, the two episode IDs). The tree is rooted at the earliest episode of each
    connected part; each other episode gets the link to its parent. Returned as (episode_id, link) in the
    order (first_problem_at, episode_id) of the joined episode.
    """
    emap = {e.episode_id: e for e in episodes}

    def key(link: Any) -> tuple:
        fa, fb = emap[link.episode_a].first_problem_at, emap[link.episode_b].first_problem_at
        return (len(link.path), max(fa, fb), min(fa, fb), tuple(sorted((link.episode_a, link.episode_b))))

    parent = {eid: eid for l in sit.links for eid in (l.episode_a, l.episode_b)}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    adj: dict[str, list[tuple[str, Any]]] = {eid: [] for eid in parent}
    for link in sorted(sit.links, key=key):
        ra, rb = find(link.episode_a), find(link.episode_b)
        if ra != rb:
            parent[ra] = rb
            adj[link.episode_a].append((link.episode_b, link))
            adj[link.episode_b].append((link.episode_a, link))
    order = sorted(adj, key=lambda eid: (emap[eid].first_problem_at, eid))
    joined: dict[str, Any] = {}
    seen: set[str] = set()
    for root in order:
        if root in seen:
            continue
        seen.add(root)
        stack = [root]
        while stack:
            node = stack.pop()
            for other, link in sorted(adj[node], key=lambda x: x[0]):
                if other not in seen:
                    seen.add(other)
                    joined[other] = link
                    stack.append(other)
    return tuple((eid, joined[eid]) for eid in order if eid in joined)


def _related_events(sit: Situation, episodes: list[Any]) -> tuple[Statement, ...]:
    if not sit.links:
        return (Statement(Label.DERIVED, "No related events: no other episode is linked to this one under rules L1-L3",
                          ("correlation rules L1-L3",), "LINK"),)
    emap = {e.episode_id: e for e in episodes}
    out = []
    shown = spanning_links(sit, episodes)
    for _eid, link in shown:
        a, b = emap[link.episode_a], emap[link.episode_b]
        offset = b.first_problem_at - a.first_problem_at
        out.append(Statement(Label.DERIVED, f"{a.resource_id} and {b.resource_id}: {render_link(link)}; first problems "
                                            f"{_hms(a.first_problem_at)} and {_hms(b.first_problem_at)} "
                                            f"({_dur(abs(offset))} apart)", (link.catalogue_ref,), "LINK"))
    further = len(sit.links) - len(shown)
    if further:
        out.append(Statement(Label.DERIVED, f"{further} further links between these events (full list in the JSON "
                                            f"report)", (sit.links[0].catalogue_ref,), "LINKMORE"))
    out.append(Statement(Label.INFERRED, f"These {len(episodes)} episodes on "
                                         f"{len({e.resource_id for e in episodes})} components may be one operational "
                                         f"problem", (sit.links[0].catalogue_ref, "L1-L3"), "LINKED"))
    return tuple(out)


# --- point 3: affected applications and customer impact -------------------------------


def _affected_applications(ctx: _Ctx, groups: list[Any]) -> tuple[Statement, ...]:
    ref = ctx.ref
    cat = ref.catalogue
    out = []
    resources = sorted({g.resource_id for g in groups})
    affected_apps: dict[str, Any] = {}
    for rid in resources:
        if not ref.is_mapped(rid):
            version = cat.version_line if cat else f"none for {ctx.country}"
            out.append(Statement(Label.UNKNOWN, f"{rid}: not in catalogue {version}; application UNKNOWN, criticality "
                                                f"UNKNOWN", (), "MAP"))
            continue
        apps = cat.applications_of(rid)
        for a in apps:
            affected_apps[a.application_id] = a
        names = ", ".join(f"{a.name} ({a.application_id})" for a in apps) or "no application"
        out.append(Statement(Label.DERIVED, f"{rid} -> {names}; criticality {cat.criticality_of(rid)}, effective "
                                            f"{ref.effective_criticality(rid)} including dependants", (cat.ref,), "MAP"))
    if cat is None or not affected_apps and not any(ref.is_mapped(r) for r in resources):
        return tuple(out)
    maybe: dict[str, Any] = dict(affected_apps)
    for rid in resources:
        if ref.is_mapped(rid):
            for d in sorted(cat.transitive_dependants(rid)):
                for a in cat.applications_of(d):
                    maybe.setdefault(a.application_id, a)
    for aid in sorted(maybe):
        a = maybe[aid]
        facing = ("customer-facing not documented" if isinstance(a.customer_facing, str)  # KB Undocumented marker
                  else "customer-facing" if a.customer_facing else "not customer-facing")
        out.append(Statement(Label.INFERRED, f"{a.name}, {a.criticality}, {facing}, may be affected", (cat.ref,), "APP"))
    for s in cat.services():
        if set(s.application_ids) & set(maybe):
            out.append(Statement(Label.INFERRED, f"Business service {s.name} ({s.service_id}) may be affected",
                                 (cat.ref,), "SVC"))
    facing = [maybe[a] for a in sorted(maybe) if maybe[a].customer_facing]
    if facing:
        out.append(Statement(Label.INFERRED, f"Customer-facing application {', '.join(a.name for a in facing)} depends "
                                             f"on affected components; this note never changes customer impact",
                             (cat.ref,), "FACING"))
    return tuple(out)


def _impact_detail(status: str, field: str | None = None, alert_id: str | None = None,
                   observed: Sequence[tuple[Any, Any, Any, Any]] = ()) -> Mapping[str, Any]:
    """Structured customer impact for the snapshot (sprint-plan 9.5.1, T2); canonical-JSON safe."""
    obs = sorted({(app.application_id, f.field, a.alert_id, str(a.attribute(f.field)).strip(), f"{f.threshold:g}",
                   f.comparison, f.threshold_text) for app, f, a, _v in observed})
    keys = ("application_id", "field", "alert_id", "value", "threshold", "comparison", "threshold_text")
    return MappingProxyType({
        "label": "OBSERVED" if status == "observed" else "UNKNOWN", "field": field, "alert_id": alert_id,
        "status": status,
        "observed": tuple(MappingProxyType(dict(zip(keys, row))) for row in obs)})


def _customer_impact(ctx: _Ctx, problem: list[Any]) -> tuple[Statement, bool, dict[str, str], Mapping[str, Any]]:
    """R9.9. Returns (statement, observed, {customer-facing application without observed impact: reason}, detail)."""
    ref = ctx.ref
    cat = ref.catalogue
    mapped = [g for g in problem if ref.is_mapped(g.resource_id)]
    if cat is None or not mapped:
        return (Statement(Label.UNKNOWN, "Customer impact UNKNOWN: no problem alert on a catalogued component, so no "
                                         "customer-impact field applies", (), "IMPACT"), False, {},
                _impact_detail("unmapped"))
    apps: dict[str, Any] = {}
    for g in mapped:
        for a in cat.applications_of(g.resource_id):
            apps.setdefault(a.application_id, a)
    observed, low, not_numeric, unconfigured, configured = [], [], [], [], []
    gaps: dict[str, str] = {}
    for aid in sorted(apps):
        app = apps[aid]
        alerts = sorted((a for g in mapped if aid in {x.application_id for x in cat.applications_of(g.resource_id)}
                         for a in g.alerts), key=lambda a: (a.timestamp, a.alert_id))
        if not app.customer_impact_evidence_fields:
            unconfigured.append(app)
            if app.customer_facing:
                gaps[aid] = "none"
            continue
        app_obs = False
        for f in app.customer_impact_evidence_fields:
            configured.append((app, f))
            for a in alerts:
                raw = a.attribute(f.field)
                if raw is None:
                    continue
                v = parse_impact_value(raw)
                if v is None:
                    not_numeric.append((app, f, a, raw))
                elif _exceeds(v, f.threshold, f.comparison):
                    observed.append((app, f, a, v))
                    app_obs = True
                else:
                    low.append((app, f, a, v))
        if app.customer_facing and not app_obs:
            gaps[aid] = "configured"
    if observed:
        app, f, a, v = observed[0]
        return (Statement(Label.OBSERVED, f"Customer-impact evidence present for {app.name}: {f.field} = {v} on "
                                          f"{a.alert_id} (threshold {f.threshold_text})", (a.alert_id,), "IMPACT"),
                True, gaps, _impact_detail("observed", f.field, a.alert_id, observed))
    if low:
        app, f, a, v = low[0]
        return (Statement(Label.UNKNOWN, f"No impact observed in {f.field} ({a.alert_id}: {v}, threshold "
                                         f"{f.threshold_text}); overall customer impact UNKNOWN", (a.alert_id,),
                          "IMPACT"), False, gaps, _impact_detail("not_observed", f.field, a.alert_id))
    if not_numeric:
        app, f, a, raw = not_numeric[0]
        return (Statement(Label.UNKNOWN, f"{f.field} on {a.alert_id}: value not numeric ({raw!r}); overall customer "
                                         f"impact UNKNOWN", (a.alert_id,), "IMPACT"), False, gaps,
                _impact_detail("not_numeric", f.field, a.alert_id))
    if configured:
        fields_ = ", ".join(sorted({f.field for _, f in configured}))
        return (Statement(Label.UNKNOWN, f"Customer impact UNKNOWN: no {fields_} field on any problem alert in this "
                                         f"situation", (), "IMPACT"), False, gaps, _impact_detail("no_field"))
    names = ", ".join(a.name for a in unconfigured)
    return (Statement(Label.UNKNOWN, f"UNKNOWN: no customer-impact field configured for {names}", (), "IMPACT"),
            False, gaps, _impact_detail("not_configured"))


# --- points 4 and 5 ------------------------------------------------------------------


def _root_cause(sit: Situation) -> tuple[Statement, ...]:
    if not sit.candidates:  # sprint-plan 9.3: no ranking section; M1s says why
        return (Statement(Label.UNKNOWN, "No candidates ranked: no catalogued component in this situation (see Missing "
                                         "information)", (), "NORANK"),)
    if len(sit.candidates) == 1:  # sprint-plan 9.3: keyed on one candidate, not one episode
        return (sit.confidence,)
    out = [sit.confidence]
    for c in sit.candidates:
        feats = ", ".join(f"{f.code} {f.points:+d}" for f in c.features)
        out.append(Statement(Label.INFERRED, f"{c.rank}. {c.resource_id}: {ROLE_TEXT[c.role]}, probable-cause score "
                                             f"{c.score} ({feats})", sit.confidence.refs, "CAND"))
        out.extend(s for s in c.supporting if s.code == "ROLE")
    if len(sit.candidates) > 1 and not any(c.role == ROLE_ALTERNATIVE for c in sit.candidates):
        out.append(Statement(Label.INFERRED, NO_ALTERNATIVE, sit.confidence.refs, "NOALT"))
    if sit.sensitivity is not None:
        out.append(sit.sensitivity)
    if sit.shared_infrastructure is not None:
        out.append(sit.shared_infrastructure)
    if sit.long_running:
        out.append(Statement(Label.DERIVED, "Long-running situation (span above the configured maximum); not split "
                                            "automatically", ("max_situation_span",), "LONG"))
    return tuple(out)


def _evidence(sit: Situation) -> tuple[tuple[Statement, ...], tuple[Statement, ...]]:
    sup, con = [], []
    for c in sit.candidates:
        if c.role not in (ROLE_LEADING, ROLE_ALTERNATIVE):
            continue
        sup.extend(s for s in c.supporting if s.code != "ROLE")
        con.extend(c.conflicting)
    return tuple(sup), tuple(con)


# --- points 6 and 7 ------------------------------------------------------------------


def _explanation(ctx: _Ctx, sit: Situation, problem: list[Any], episodes: list[Any], rec: Any,
                 driver: Any, checklist: Any = None, rule2: tuple[Any, str] | None = None,
                 situation_rule: str = "") -> tuple[Statement, ...]:
    Rec = ctx.briefing_mod.Recommendation
    cfg = ctx.bcfg
    rule_set = ctx.briefing_mod.rule_set_version(cfg)
    if driver is None:
        return (Statement(Label.DERIVED, "NO ACTION: no problem alerts in this situation (recovery only)",
                          ("Rule 4", rule_set), "RULE"),)
    out: list[Statement] = []
    item = ctx.items[driver.group_id]
    if situation_rule == rchecks.RULE_1R:  # SD-3 (R14.11, W6d-Q15)
        ids = tuple(sorted({a for g in problem if ctx.items[g.group_id].rule == 1 for a in _evidence_ids(g)}))
        out.append(Statement(Label.DERIVED, "MONITOR: recovered CRITICAL, all recovery checks passed (K0–K6). Without "
                                            "these checks this would be CALL ADMINISTRATOR under Rule 1 "
                                            f"({', '.join(ids)}).", (rchecks.RULE_1R, rule_set) + ids, "RULE"))
        out.append(Statement(Label.DERIVED, f"Group: {_rec_label(item.recommendation)} (Rule {item.rule}). Situation: "
                                            f"MONITOR under Rule 1R (all recovery checks passed; see checklist).",
                             (driver.group_id, f"Rule {item.rule}", rchecks.RULE_1R), "GROUPRULE"))
    else:
        out.append(Statement(Label.DERIVED, f"{_rec_label(rec)} from group {driver.group_id} on {driver.resource_id}: "
                                            f"{item.reason}", (f"Rule {item.rule}", rule_set) + _evidence_ids(driver),
                             "RULE"))
    counts: dict[str, int] = {}
    for g in problem:
        if g.group_id != driver.group_id:
            label = _rec_label(ctx.items[g.group_id].recommendation)
            counts[label] = counts.get(label, 0) + 1
    if counts:
        parts = ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))
        out.append(Statement(Label.DERIVED, f"Other groups in this situation: {parts}; the situation takes the "
                                            f"strongest group recommendation", ("situation rule: strongest group",),
                             "OTHERS"))
    decide = ctx.briefing_mod.decide_alerts
    if situation_rule == rchecks.RULE_1R:
        out.extend(checklist.statements())
        out.extend(_recovery_limits(ctx))
        out.append(Statement(Label.DERIVED, "Any recovery check that stops passing makes this CALL ADMINISTRATOR "
                                            "again under Rule 1", (rchecks.RULE_1R, "Rule 1", rule_set), "ESC"))
    elif rec is Rec.CALL_ADMINISTRATOR:
        if item.rule == 1:
            cap = Severity(int(cfg.call_min_severity) - 1)
            alt = min((decide(tuple(g.alerts), cfg, cap) for g in problem), key=lambda t: (t[0].priority, t[1]))
            why = (f"no group has {cfg.corroborated_min_severity.name} or higher from "
                   f"{cfg.corroboration_min_sources} sources" if alt[0] is not Rec.CALL_ADMINISTRATOR else alt[2])
            out.append(Statement(Label.DERIVED, f"Without a {cfg.call_min_severity.name} alert this situation would be "
                                                f"{_rec_label(alt[0])}: {why}", (f"Rule {alt[1]}", rule_set), "CF"))
        else:
            out.append(Statement(Label.DERIVED, f"With one source fewer reporting {cfg.corroborated_min_severity.name} "
                                                f"or higher, group {driver.group_id} would be MONITOR",
                                 ("Rule 3", rule_set), "CF"))
        out.append(Statement(Label.DERIVED, "A lower recommendation does not apply: Rules 3 and 4 are checked only "
                                            "when Rules 1 and 2 do not fire", (f"Rule {item.rule}", rule_set), "LOWER"))
        driving = [e for e in episodes if driver.group_id in e.problem_group_ids]
        for e in driving:  # R9.8: recovery state next to a CALL, which stays CALL
            state = _state_name(e.state)
            if state in ("RECOVERY_DETECTED", "RECOVERY_VALIDATED") and e.recovery_at is not None:
                ids = tuple(e.recovery_alert_ids) or ("lifecycle rules",)
                out.append(Statement(Label.DERIVED, f"The episode that drove this CALL is {STATE_TEXT[state]} (recovery "
                                                    f"at {_when(e.recovery_at, ctx.as_of)}); the recommendation stays "
                                                    f"{_rec_label(rec)}", ids, "RECSTATE"))
        if checklist is not None:  # SD-3: the checklist is always shown (R14.13), then why CALL is kept (R14.12)
            out.extend(checklist.statements())
            out.extend(_recovery_limits(ctx))
            out.extend(_retained(ctx, checklist, rule2, item, rule_set))
    elif rec is Rec.MONITOR:
        watched = ", ".join(sorted({g.resource_id for g in problem
                                    if ctx.items[g.group_id].recommendation is Rec.MONITOR}))
        out.append(Statement(Label.DERIVED, f"Watching {watched}. It would become CALL ADMINISTRATOR with "
                                            f"{cfg.corroborated_min_severity.name} or higher from a second source on one "
                                            f"group, or any {cfg.call_min_severity.name} alert",
                             ("Rule 1", "Rule 2", rule_set), "ESC"))
        out.append(Statement(Label.DERIVED, f"Without an alert at {cfg.monitor_min_severity.name} or higher this "
                                            f"situation would be NO ACTION", ("Rule 4", rule_set), "CF"))
    else:
        out.append(Statement(Label.DERIVED, f"Nothing needs watching yet. Any problem alert at "
                                            f"{cfg.monitor_min_severity.name} or higher would make it MONITOR; "
                                            f"{cfg.corroborated_min_severity.name} or higher from "
                                            f"{cfg.corroboration_min_sources} sources, or any "
                                            f"{cfg.call_min_severity.name}, would make it CALL ADMINISTRATOR",
                             ("Rule 3", "Rule 1", "Rule 2", rule_set), "ESC"))
    for c in sit.candidates:  # why a ranked candidate's own group is lower (MB-7.2)
        if c.role not in (ROLE_LEADING, ROLE_ALTERNATIVE) or len(sit.candidates) == 1:
            continue
        for g in problem:
            it = ctx.items[g.group_id]
            if g.resource_id == c.resource_id and it.recommendation.priority > rec.priority:
                out.append(Statement(Label.DERIVED, f"{c.resource_id} ({ROLE_TEXT[c.role]}), group {g.group_id}, is "
                                                    f"only {_rec_label(it.recommendation)}: {it.reason}",
                                     (f"Rule {it.rule}", rule_set), "CANDREC"))
    if rec is Rec.CALL_ADMINISTRATOR:
        out.extend(_contacts(ctx, sit, driver))
    return tuple(out)


def _recovery_limits(ctx: _Ctx) -> list[Statement]:
    """R14.10 (W6e): the two stated limits, shown wherever the checklist appears."""
    w = ctx.icfg.recurrence_window.total_seconds() / 3600
    return [Statement(Label.DERIVED, "Limit: escalation policies held outside CMON are not checked; until policy "
                                     "owners set mandatory_call: false (R7.2), K6 is UNKNOWN and Rule 1R cannot give "
                                     "MONITOR", ("SD-3 recovery checks", "R7.2"), "RLIMIT"),
            Statement(Label.DERIVED, f"Limit: transient_max ({rchecks._minutes(ctx.icfg.transient_max)}) and the "
                                     f"{w:g} h K3 window are configurable defaults confirmed by policy owners (D8)",
                      ("SD-3 recovery checks", "D8"), "RLIMIT")]


def _retained(ctx: _Ctx, checklist: Any, rule2: tuple[Any, str] | None, item: Any,
              rule_set: str) -> list[Statement]:
    """R14.12 and W6d-Q3: one "CALL retained" line per check that did not pass, or the Rule 2 line."""
    if rule2 is not None:
        g, reason = rule2
        cfg = ctx.bcfg
        ids = [a.alert_id for a in _sorted_alerts(g) if a.severity >= cfg.corroborated_min_severity]
        return [Statement(Label.DERIVED, f"CALL retained: Rule 2 also applies ({reason.rstrip('.')}, {', '.join(ids)}); "
                                         f"recovery checks cannot change this recommendation.",
                          ("Rule 2", rule_set, *ids), "RETAIN")]
    if item.rule != 1:
        return []
    return [Statement(Label.DERIVED, f"CALL retained: {c.code} {c.outcome}: {c.reason}",
                      ("Rule 1", rule_set, *c.refs), "RETAIN") for c in checklist.not_passed]


def _contacts(ctx: _Ctx, sit: Situation, driver: Any) -> list[Statement]:
    """R9.3 and SD-5 (R15.5, R15.6): for the leading candidate, then the alternatives, one DERIVED line with the
    catalogue owner and its ownership status followed by one INFERRED contact line. CMON never sends anything."""
    cat = ctx.ref.catalogue
    ranked = [c for c in sit.candidates if c.role == ROLE_LEADING] + \
             [c for c in sit.candidates if c.role == ROLE_ALTERNATIVE]
    targets = [(c.resource_id, ROLE_TEXT[c.role]) for c in ranked] or [(driver.resource_id, "the CALL group")]
    out: list[Statement] = []
    for n, (rid, role) in enumerate(targets):
        head = "Suggested first contact" if n == 0 else "Suggested contact"
        comp = cat.component(rid) if cat else None
        own = ownership_status(cat, rid, ctx.as_of, ctx.icfg.ownership_max_age)
        if comp is None or not comp.owner_team or not comp.oncall_ref:
            why = "not in the catalogue" if comp is None else "owner_team or oncall_ref missing (M9)"
            out.append(Statement(Label.UNKNOWN, f"{head} for {rid} ({role}): contact UNKNOWN, {why}; "
                                                     f"{own.text}. {CMON_SENDS_NOTHING}.", (), "CONTACT"))
            continue
        team = f"{comp.owner_team} ({comp.oncall_ref})"
        out.append(Statement(Label.DERIVED, f"Owner of {rid} ({role}): {team} in {cat.ref}; {own.text}",
                                (cat.ref,), "OWNER"))
        out.append(Statement(Label.INFERRED, f"{head} (INFERRED from ranking): {team}; {own.text}. "
                                                  f"{CMON_SENDS_NOTHING}.", (cat.ref,), "CONTACT"))
    return out


# --- point 8: missing information ----------------------------------------------------


def _reports(ctx: _Ctx, source: str, resource: str) -> list[datetime]:
    pts = [h.timestamp for h in ctx.heartbeats
           if h.source == source and h.resource_id == resource and h.healthy is not False]
    pts += [a.timestamp for g in ctx.groups for a in g.alerts
            if a.source == source and a.resource_id == resource and a.timestamp <= ctx.as_of]
    return sorted(pts)


def _missing_information(ctx: _Ctx, groups: list[Any], problem: list[Any], episodes: list[Any],
                         impact_gaps: Mapping[str, str],
                         subjects: dict[Statement, set[str]] | None = None) -> tuple[Statement, ...]:
    """Points 8 (M1-M11). ``subjects``, when given, receives the components each item concerns (SD-3 K5)."""
    ref, cat, cfg = ctx.ref, ctx.ref.catalogue, ctx.ccfg
    out: list[Statement] = []
    about = subjects if subjects is not None else {}

    def add(st: Statement, *rids: str) -> None:
        out.append(st)
        about.setdefault(st, set()).update(rids)

    mapped_res = sorted({e.resource_id for e in episodes if ref.is_mapped(e.resource_id)})
    if len(mapped_res) >= 2:  # M1
        for g in concurrent_unmapped_groups(activity(episodes), ctx.groups, ref, cfg):
            aid = _sorted_alerts(g)[0].alert_id
            add(Statement(Label.UNKNOWN, f"{aid} on {g.resource_id} (not in the catalogue) could be relevant; it "
                                         f"can be neither linked nor ruled out; a catalogue entry would resolve "
                                         f"this", (aid,), "M1"), g.resource_id, *mapped_res)
    for rid in sorted({g.resource_id for g in groups if not ref.is_mapped(g.resource_id)}):  # M1s
        version = cat.version_line if cat else f"none for {ctx.country}"
        add(Statement(Label.UNKNOWN, f"{rid} is not in catalogue {version}; application and criticality "
                                     f"UNKNOWN; not correlated; a catalogue entry would resolve this", (), "M1s"), rid)
    if cat is not None and mapped_res:  # M2
        start = min(e.first_problem_at for e in episodes) - cfg.correlation_window
        affected = set(mapped_res)
        seen_p: set[str] = set()
        for rid in mapped_res:
            for d in cat.providers(rid):
                p = d.to_id
                if p in affected or p in seen_p:
                    continue
                seen_p.add(p)
                if not cat.component(p).monitored_by:
                    add(Statement(Label.UNKNOWN, f"{p}, a direct provider of {rid}, is not monitored "
                                                 f"(monitored_by is empty in {cat.ref}); its state is UNKNOWN",
                                  (), "M2"), p, *[r for r in mapped_res if any(d.to_id == p for d in cat.providers(r))])
                    continue
                heard = any(start <= h.timestamp <= ctx.as_of for h in ctx.heartbeats if h.resource_id == p) or \
                    any(start <= a.timestamp <= ctx.as_of for g in ctx.groups for a in g.alerts if a.resource_id == p)
                if not heard:
                    add(Statement(Label.UNKNOWN, f"{p}, a direct provider of {rid}, has no alert or heartbeat "
                                                 f"since {_when(start, ctx.as_of)}; its state is UNKNOWN", (), "M2"),
                        p, *[r for r in mapped_res if any(d.to_id == p for d in cat.providers(r))])
    for src, rid in sorted({(a.source, a.resource_id) for g in problem for a in g.alerts}):  # M3
        info = ref.source(src)
        if info is None or info.expected_reporting_interval is None:
            add(Statement(Label.UNKNOWN, f"Monitoring availability UNKNOWN for {src} (no expected reporting "
                                         f"interval in the source registry)", (), "M3"), rid)
            continue
        iv = info.expected_reporting_interval
        pts = _reports(ctx, src, rid)
        if not any(ctx.as_of - M3_FACTOR * iv <= t <= ctx.as_of for t in pts):
            last = _when(pts[-1], ctx.as_of) if pts else "never"
            add(Statement(Label.UNKNOWN, f"{src} not reporting on {rid} since {last} (expected every {_dur(iv)})",
                          (), "M3"), rid)
    for aid in sorted(impact_gaps):  # M4
        app = cat.application(aid)
        if impact_gaps[aid] == "none":
            text = f"No customer-impact field configured for {app.name}"
        else:
            fields_ = ", ".join(f.field for f in app.customer_impact_evidence_fields)
            text = (f"{app.name} is customer-facing and no problem alert on its components carries {fields_} above its "
                    f"threshold; customer impact UNKNOWN")
        out.append(Statement(Label.UNKNOWN, text, (), "M4"))
    for e in episodes:
        cond = f" {e.condition_id}" if e.condition_id else ""
        if e.recovery_at is None and e.max_severity >= Severity.WARNING \
                and ctx.as_of - e.last_problem_at >= e.policy.quiet_period:  # M5
            add(Statement(Label.UNKNOWN, f"No recovery reported for {e.resource_id}{cond} since its last problem "
                                         f"at {_when(e.last_problem_at, ctx.as_of)} (quiet period "
                                         f"{_dur(e.policy.quiet_period)})", (), "M5"), e.resource_id)
        if _state_name(e.state) == "RECOVERY_DETECTED":  # M6
            for b in e.blockers:
                out.append(Statement(Label.UNKNOWN, f"{e.resource_id}{cond}: {b.text}", b.refs, "M6"))
    if cat is not None:
        for e in episodes:
            if not ref.is_mapped(e.resource_id):
                continue
            apps = cat.applications_of(e.resource_id)
            no_dict = [a for a in apps if a.dictionary_id is None]
            for a in no_dict:  # M8
                out.append(Statement(Label.UNKNOWN, f"{a.name} ({a.application_id}) has no dictionary; the condition on "
                                                    f"{e.resource_id} cannot be matched", (), "M8"))
            if e.condition_id is None and apps and not no_dict:  # M7
                vocab = ref.vocabulary_for(e.resource_id)
                out.append(Statement(Label.UNKNOWN, f"The condition on {e.resource_id} matched no condition of "
                                                    f"{', '.join(vocab.provenance[1:])}; class unknown, hint neutral; "
                                                    f"a dictionary condition would resolve this", (), "M7"))
        for rid in mapped_res:  # M9
            comp = cat.component(rid)
            if not comp.owner_team or not comp.oncall_ref:
                gaps = " and ".join(n for n, v in (("owner_team", comp.owner_team), ("oncall_ref", comp.oncall_ref))
                                    if not v)
                out.append(Statement(Label.UNKNOWN, f"Who to contact for {rid} is UNKNOWN ({gaps} missing in "
                                                    f"{cat.ref})", (), "M9"))
        for cyc in cat.cycles():  # M10
            joined = sorted(cyc & set(mapped_res))
            if len(joined) >= 2:
                out.append(Statement(Label.UNKNOWN, f"A dependency cycle joins affected components {', '.join(joined)}; "
                                                    f"the topology cannot order them", (), "M10"))
    for g in groups:  # M11
        if _is_recovery(g) and getattr(g, "linked_group_id", None) is None:
            a = _sorted_alerts(g)[0]
            text = f"Recovery with no matching problem ({a.alert_id}, {g.resource_id}, {a.source})"
            nxt = [e.first_problem_at for e in episodes if e.resource_id == g.resource_id
                   and timedelta(0) < e.first_problem_at - a.timestamp <= cfg.lead_tolerance]
            if nxt:
                text += f"; it precedes a problem by {_dur(min(nxt) - a.timestamp)} (possible clock skew)"
            add(Statement(Label.UNKNOWN, text, (a.alert_id,), "M11"), g.resource_id)
    out = list(dict.fromkeys(out))
    out.sort(key=lambda s: (M_ORDER.index(s.code), s.text))
    return tuple(out)


# --- point 9: recovery ---------------------------------------------------------------


def _recovery(ctx: _Ctx, groups: list[Any], episodes: list[Any]) -> tuple[Statement, ...]:
    out = []
    for e in episodes:
        state = _state_name(e.state)
        text = STATE_TEXT.get(state, state)
        if getattr(e, "flapping", False):
            text += " (flapping)"
        cond = f" {e.condition_id}" if e.condition_id else ""
        pol = e.policy
        prov = "; ".join(f"{k.replace('_minutes', '')} from {v}" for k, v in pol.provenance
                         if k in ("quiet_period_minutes", "confirmation_required"))
        conf = "confirmation required" if pol.confirmation_required else "no confirmation required"
        out.append(Statement(Label.DERIVED, f"{e.resource_id}{cond}: {text}; quiet period {_dur(pol.quiet_period)}, "
                                            f"{conf} ({prov}); flap count {getattr(e, 'flap_count', 0)}",
                             tuple(pol.policy_refs) or ("lifecycle rules",), "STATE"))
        rec_alerts = [a for gid in e.recovery_group_ids if gid in ctx.gmap for a in ctx.gmap[gid].alerts]
        for a in sorted(rec_alerts, key=lambda a: (a.timestamp, a.alert_id)):
            out.append(Statement(Label.OBSERVED, f"Recovery: {a.alert_id} at {_hms(a.timestamp)} ({a.source}), linked to "
                                                 f"the {e.resource_id}{cond} problem", (a.alert_id,), "RECLINK"))
        if not rec_alerts:
            out.append(Statement(Label.UNKNOWN, f"{e.resource_id}{cond}: No recovery reported; silence is never treated "
                                                f"as recovery", (), "NOREC"))
        if state == "RECOVERY_DETECTED":
            for b in e.blockers:
                out.append(Statement(Label.UNKNOWN, f"{e.resource_id}{cond}: not yet confirmed: {b.text}", b.refs,
                                     "BLOCKER"))
        out.extend(getattr(e, "unhealthy_checks", ()))
    for g in groups:
        if _is_recovery(g) and getattr(g, "linked_group_id", None) is None:
            ids = tuple(a.alert_id for a in _sorted_alerts(g))
            out.append(Statement(Label.DERIVED, f"{g.resource_id}: Recovery without a matching problem in this input "
                                                f"({', '.join(ids)}); linked to no episode", ids, "UNLINKED"))
    return tuple(out)


# --- tier input ----------------------------------------------------------------------


def _tier_input(ctx: _Ctx, sit: Situation, groups: list[Any], episodes: list[Any], rec: Any,
                missing: tuple[Statement, ...], impact_observed: bool) -> Any:
    ref = ctx.ref
    cat = ref.catalogue
    resources = sorted({g.resource_id for g in groups})
    mapped = all(ref.is_mapped(r) for r in resources)
    if not mapped:
        crit = UNKNOWN
    else:
        crits = [ref.effective_criticality(r) for r in resources]
        crit = UNKNOWN if UNKNOWN in crits else max(crits, key=criticality_rank)
    mixed = []
    if cat is not None:
        for r in resources:
            own = [g for g in groups if g.resource_id == r and not _is_recovery(g)]
            if own and max(g.max_severity for g in own) >= Severity.MAJOR \
                    and len({a.criticality for a in cat.applications_of(r)}) >= 2:
                mixed.append(r)
    return ctx.review.TierInput(
        country=ctx.country, situation_key=sit.situation_key, groups=tuple(groups), episodes=tuple(episodes),
        recommendation=rec,
        group_recommendations=MappingProxyType({g.group_id: ctx.items[g.group_id].recommendation for g in groups}),
        effective_criticality=crit, mapped=mapped, single_episode=len(episodes) == 1,
        all_conditions_matched=bool(episodes) and all(e.condition_id is not None for e in episodes),
        mixed_criticality_components=tuple(mixed), missing_codes=frozenset(s.code for s in missing),
        customer_impact_observed=impact_observed, long_running=sit.long_running,
        shared_infrastructure=sit.shared_infrastructure is not None,
        leading_group_ids=_leading_group_ids(sit, groups))


def _leading_group_ids(sit: Situation, groups: list[Any]) -> tuple[str, ...]:
    """Problem groups on the leading candidate's component (conflict signal 3); empty without a leader."""
    leaders = {c.resource_id for c in sit.candidates if c.role == ROLE_LEADING}
    return tuple(sorted(g.group_id for g in groups if g.resource_id in leaders and not _is_recovery(g)))


# --------------------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------------------


def headed_statements(a: SituationAssessment) -> list[tuple[str, list[Statement]]]:
    """The nine headings (R9.11) in order, each with its labelled lines; never empty."""
    sit = a.situation
    evidence: list[Statement] = []
    for c in sit.candidates:
        if c.role not in (ROLE_LEADING, ROLE_ALTERNATIVE):
            continue
        sup = [s for s in c.supporting if s.code != "ROLE"]
        evidence.append(Statement(Label.INFERRED, f"{c.resource_id} ({ROLE_TEXT[c.role]}): {len(sup)} supporting, "
                                                  f"{len(c.conflicting)} conflicting", sit.confidence.refs, "EVID"))
        evidence.extend(sup)
        evidence.extend(c.conflicting or [Statement(Label.INFERRED, f"{c.resource_id}: no conflicting evidence found "
                                                                     f"under rules C1-C12", ("C1-C12",), "NOCON")])
    if not sit.candidates:
        evidence.append(Statement(Label.UNKNOWN, "No candidate to weigh: no catalogued component with a problem "
                                                 "episode in this situation", (), "EVID"))
    rec_line = Statement(Label.DERIVED, f"{_rec_label(a.recommendation)}; {_tier_text(a.review_tier)}",
                         (a.situation_rule or "situation rule: strongest group",), "REC")
    return [
        (HEADINGS[0], list(a.what_happened)),
        (HEADINGS[1], list(a.related_events)),
        (HEADINGS[2], list(a.affected_applications) + [a.customer_impact]),
        (HEADINGS[3], list(a.root_cause)),
        (HEADINGS[4], evidence),
        (HEADINGS[5], [rec_line] + list(a.tier_reasons)),
        (HEADINGS[6], list(a.recommendation_explanation)),
        (HEADINGS[7], list(a.missing_information) or [Statement(Label.DERIVED, NO_GAPS, ("M1-M11",), "NOGAPS")]),
        (HEADINGS[8], list(a.recovery) or [Statement(Label.DERIVED, "No episodes or recovery events in this situation",
                                                     ("lifecycle rules",), "STATE")]),
    ]


def render_report_text(report: CountryReport) -> str:
    t = report.totals
    lines = [f"CMON intelligence report: country {report.country}",
             f"as_of {report.as_of.isoformat()} | environment {report.environment} | no network, no model",
             "Reference data: " + "; ".join(report.reference_versions)]
    lines += [f"Config {k}: {report.configs[k]}" for k in sorted(report.configs)]
    lines.append(f"Heartbeats after as_of ignored: {report.ignored_heartbeats}")
    lines.append(f"Totals ({SYNTHETIC_TAG}, {report.country} only): {t['alerts']} alerts ({t['problem_alerts']} problem, "
                 f"{t['recovery_alerts']} recovery) -> {t['problem_groups']} problem groups, {t['recovery_groups']} "
                 f"recovery groups, {t['duplicates']} duplicates; {t['situations']} situations "
                 f"({t['correlated_situations']} correlated); problem groups CALL {t['groups_call_administrator']}, "
                 f"MONITOR {t['groups_monitor']}, NO ACTION {t['groups_no_action']}")
    if "review_actions" in t:
        lines.append(f"Review actions ({SYNTHETIC_TAG}; review actions, not time, not value): {t['review_actions']} "
                     f"for {t['alerts']} alerts")
    for n, a in enumerate(report.assessments, start=1):
        sit = a.situation
        lines += ["", "=" * 78,
                  f"Situation {n}: {sit.situation_key} ({sit.situation_id}) | {_rec_label(a.recommendation)} | "
                  f"{_tier_text(a.review_tier)} | {len(sit.group_ids)} group(s)",
                  f"Highlighted alerts: {', '.join(a.highlighted_alert_ids) or 'none'}"]
        for title, stmts in headed_statements(a):
            lines.append(f"-- {title}")
            lines += ["   " + s.render() for s in stmts]
            if title == HEADINGS[6] and a.explainability is not None:  # W8e block under "Why this recommendation"
                ex = a.explainability
                lines.append("  > Why, in short:")
                lines += ["     " + s.render() for s in ex.why]
                lines.append("  > Why not the next recommendation:")
                lines += [f"     {s.render()}" for _, s in ex.why_not]
                lines.append("  > What would change it:")
                lines += ["     " + s.render() for s in ex.what_would_change]
    return "\n".join(lines) + "\n"


def _stmts(xs: Iterable[Statement]) -> list[dict]:
    return [s.to_dict() for s in xs]


def _episode_dict(e: Any) -> dict:
    state = _state_name(e.state)
    return {
        "episode_id": e.episode_id, "resource_id": e.resource_id, "category": e.category.value,
        "condition_id": e.condition_id, "state": state, "state_text": STATE_TEXT.get(state, state),
        "problem_group_ids": list(e.problem_group_ids), "recovery_group_ids": list(e.recovery_group_ids),
        "first_problem_at": e.first_problem_at.isoformat(), "last_problem_at": e.last_problem_at.isoformat(),
        "max_severity": e.max_severity.name, "recovery_at": e.recovery_at.isoformat() if e.recovery_at else None,
        "flap_count": getattr(e, "flap_count", 0), "flapping": getattr(e, "flapping", False),
        "policy_refs": list(e.policy.policy_refs),
        "quiet_period_minutes": int(e.policy.quiet_period.total_seconds() // 60),
        "blockers": _stmts(e.blockers),
    }


def _group_dict(g: Any, items: Mapping[str, Any], classes: Mapping[str, Any] | None = None) -> dict:
    d = g.to_dict()
    d["classes"] = classes_to_dict((classes or {}).get(g.group_id, ()))
    d["kind"] = getattr(g, "kind", "problem")
    d["linked_group_id"] = getattr(g, "linked_group_id", None)
    it = items.get(g.group_id)
    if it is not None:
        d.update(recommendation=it.recommendation.value, rule=it.rule, reason=it.reason)
    return d


def assessment_snapshot(a: SituationAssessment, as_of: datetime | None = None, rule_set_version: str = "",
                        reference_versions: Sequence[str] = ()) -> dict:
    """JSON payload for the ledger's ``system_recommended`` / ``candidates_snapshot`` entries (I-12)."""
    sit = a.situation
    ti = a.tier_input
    groups = ti.groups if ti is not None else ()
    recs = ti.group_recommendations if ti is not None else {}
    return {
        "situation_key": sit.situation_key, "situation_id": sit.situation_id,
        "as_of": as_of.isoformat() if as_of else None,
        "recommendation": a.recommendation.value,
        "group_ids": list(sit.group_ids),
        "groups": [{"group_id": g.group_id, "recommendation": recs[g.group_id].value if g.group_id in recs else None,
                    "evidence_alert_ids": list(_evidence_ids(g))} for g in groups],
        "explanation": _stmts(a.recommendation_explanation),
        "rule_set_version": rule_set_version,
        "reference_versions": list(reference_versions),
        "tier": _tier_value(a.review_tier), "tier_reasons": _stmts(a.tier_reasons),
        "candidates": [{"resource_id": c.resource_id, "rank": c.rank, "score": c.score, "role": c.role}
                       for c in sit.candidates],
        "missing_codes": sorted({s.code for s in a.missing_information}),
        # Additive (sprint-plan 9.5.1): inputs for follow-up triggers T2, T5 and T4.
        "customer_impact": _impact_snapshot(a),
        "episode_states": [
            {"resource_id": e.resource_id, "condition_id": e.condition_id, "state": _state_name(e.state),
             "blockers": _stmts(e.blockers)}
            for e in sorted(ti.episodes if ti is not None else (),
                            key=lambda e: (e.resource_id, e.condition_id or "", e.first_problem_at, e.episode_id))],
        "conflict_signals": sorted({s.code for s in a.tier_reasons if s.code.startswith("SIG")}),
        # Additive (sprint-plan 9.6.6 Q1): every alert of the situation's groups, problem and recovery,
        # so precondition E can use new_alert_ids = current - baseline (late-delivered alerts count).
        "alert_ids": sorted({x.alert_id for g in groups for x in g.alerts}),
        # Additive (9.7.2): per-alert index for T8 recurrence, and the SD-8 thresholds with their profiles.
        "alert_index": _alert_index(groups),
        "follow_up_thresholds": (a.follow_up_thresholds.to_dict() if a.follow_up_thresholds is not None
                                 else None),
        # Additive (SD-3, 9.6.2): the K0-K6 outcomes when R14.1 applies, and "Rule 1R" when it changed the
        # situation recommendation (override direction is measured against this, R14.14).
        "recovery_checks": a.recovery_checklist.to_dict() if a.recovery_checklist is not None else None,
        "situation_rule": a.situation_rule or None,
        # Additive (W8e): previously derived in workflow._snapshot (same names and meaning).
        "max_severity": max((x.severity for g in groups if not _is_recovery(g) for x in g.alerts),
                            default=None).name if any(not _is_recovery(g) for g in groups) else None,
        "effective_criticality": ti.effective_criticality if ti is not None else None,
        # Application IDs (direct and dependant), the form followup._t6 compares; details alongside.
        "affected_applications": [r["application_id"] for r in a.affected_application_details],
        "mandatory_call": a.mandatory_call,
        "affected_application_details": [{**dict(r), "resource_ids": list(r["resource_ids"])}
                                         for r in a.affected_application_details],
    }


def _alert_index(groups: Iterable[Any]) -> list[dict]:
    rows = []
    for g in groups:
        cls_of = {c.alert_id: c for c in getattr(g, "classifications", ()) or ()}
        for x in g.alerts:
            c = cls_of.get(x.alert_id)
            if c is not None and c.condition_id:
                key = c.condition_id
            else:
                key = "tokens:" + " ".join(sorted(getattr(c, "pairing_tokens", ()) or ()))
            event = getattr(getattr(c, "event_type", None), "value", None) or "unclassified"
            rows.append((x.timestamp, x.alert_id, {"alert_id": x.alert_id, "timestamp": x.timestamp.isoformat(),
                                                   "resource_id": x.resource_id, "condition_key": key,
                                                   "event_type": event}))
    return [r for _, _, r in sorted(rows, key=lambda r: (r[0], r[1]))]


def _impact_snapshot(a: SituationAssessment) -> dict:
    d = a.customer_impact_detail
    if d is None:  # an assessment built without the detail: derive what the statement carries
        refs = a.customer_impact.refs
        return {"label": a.customer_impact.label.value, "field": None, "alert_id": refs[0] if refs else None,
                "status": "observed" if a.customer_impact.label is Label.OBSERVED else "unknown", "observed": []}
    return {"label": d["label"], "field": d["field"], "alert_id": d["alert_id"], "status": d["status"],
            "observed": [dict(o) for o in d["observed"]]}


def _contacts_list(a: SituationAssessment) -> list[dict]:
    return [{**dict(c), "ownership": dict(c["ownership"])} for c in a.contacts]


def report_to_dict(report: CountryReport) -> dict:
    items = {i.group.group_id: i for i in report.briefing.items}
    rule_set = getattr(report.briefing, "rule_set_version", "")
    out = {
        "country": report.country, "as_of": report.as_of.isoformat(), "environment": report.environment,
        "reference_versions": list(report.reference_versions), "configs": dict(sorted(report.configs.items())),
        "ignored_heartbeats": report.ignored_heartbeats,
        "totals": {**dict(sorted(report.totals.items())), "tag": SYNTHETIC_TAG},
        "groups": [_group_dict(g, items, report.classes) for g in report.groups],
        "episodes": [_episode_dict(e) for e in sorted(report.episodes, key=lambda e: e.episode_id)],
        "situations": [],
    }
    fnames = feature_names(report.correlation_config) if report.correlation_config is not None else {}
    for a in report.assessments:
        sit = a.situation
        out["situations"].append({
            "situation_id": sit.situation_id, "situation_key": sit.situation_key,
            "group_ids": list(sit.group_ids), "episode_ids": list(sit.episode_ids),
            "links": [{"episode_a": l.episode_a, "episode_b": l.episode_b, "path": render_link(l),
                       "catalogue_ref": l.catalogue_ref} for l in sit.links],
            "mapped": sit.mapped, "long_running": sit.long_running,
            "candidates": [{"resource_id": c.resource_id, "rank": c.rank, "score": c.score, "role": c.role,
                            "features": [{"code": f.code, "points": f.points, "statement": f.statement.to_dict(),
                                          "name": fnames.get(f.code)} for f in c.features],
                            "why_not": _stmts(c.why_not),
                            "explained": list(c.explained), "affected_providers": list(c.affected_providers),
                            "supporting": _stmts(c.supporting), "conflicting": _stmts(c.conflicting)}
                           for c in sit.candidates],
            "recommendation": a.recommendation.value, "review_tier": _tier_value(a.review_tier),
            "highlighted_alert_ids": list(a.highlighted_alert_ids),
            "customer_impact": a.customer_impact.to_dict(),
            "headings": [{"title": t, "statements": _stmts(s)} for t, s in headed_statements(a)],
            "explainability": a.explainability.to_dict() if a.explainability is not None else None,
            "recovery_checks": a.recovery_checklist.to_dict() if a.recovery_checklist is not None else None,
            "contacts": _contacts_list(a),
            "dependency_graph": a.dependency_graph,
            "forecast": a.forecast,
            "snapshot": assessment_snapshot(a, report.as_of, rule_set, report.reference_versions),
        })
    return out


def situations_view(report: CountryReport) -> dict:
    """Precomputed payload for the read-only Situations view (index.html renders it, no logic in the browser)."""
    d = report_to_dict(report)
    return {
        "country": d["country"], "as_of": d["as_of"], "environment": d["environment"],
        "reference_versions": d["reference_versions"], "totals": d["totals"],
        "situations": [{
            "situation_key": s["situation_key"], "situation_id": s["situation_id"],
            "recommendation": s["recommendation"], "review_tier": s["review_tier"],
            "review_tier_text": TIER_OPERATOR_TEXT.get(s["review_tier"], "Review"), "groups": len(s["group_ids"]),
            "group_ids": s["group_ids"],
            "leading": next((c["resource_id"] for c in s["candidates"] if c["role"] == ROLE_LEADING), None)
            if len(s["candidates"]) > 1 else None,
            "headings": [{"title": h["title"],
                          "statements": [dict(st, operator_label=_operator_label(Label(st["label"])))
                                         for st in h["statements"]]} for h in s["headings"]],
            # Additive (api-contracts 2.7, W8c): structured checklist and contacts.
            "recovery_checks": s["recovery_checks"], "contacts": s["contacts"],
            "dependency_graph": s["dependency_graph"],
            # Additive (9.10.6, for R16): full candidates, application details and the forecast block.
            "candidates": s["candidates"],
            "affected_application_details": s["snapshot"]["affected_application_details"],
            # SDN-11: the recurrence outlook (PI-2) is never in the analyst view until its accuracy gate passes.
            "forecast": {"recurrence_watch": s["forecast"]["recurrence_watch"]},
        } for s in d["situations"]],
    }


def all_statements(report: CountryReport) -> list[Statement]:
    """Every labelled line of the report (for the label-rule check, sprint-plan 9.2)."""
    return [s for a in report.assessments for _, stmts in headed_statements(a) for s in stmts]


def forbidden_phrases_in(text: str) -> list[str]:
    low = text.lower()
    return [p for p in FORBIDDEN_PHRASES if p in low]
