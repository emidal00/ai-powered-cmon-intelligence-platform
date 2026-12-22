"""TEST-ONLY stand-ins for Dev-1 interfaces that have not landed yet (Tala, Dev-2).

They follow the binding signatures in docs/next-phase/sprint-plan.md section 3:
I-5 classify, I-6 group_alerts(..., reference=), I-7 build_episodes, I-8
decide_alerts / build_briefing on recovery groups, I-10 TierInput /
compute_tier / highlighted_alert_ids. They are deliberately minimal and are
installed only for a piece that is missing; once Omar's real module exists,
``install()`` leaves it alone. Nothing under ``src/`` imports this file.

Simplifications (documented for QA; the real modules decide):
* lifecycle: chaining by key + condition + 30 min gap; validation checks V1
  (quiet), V2(b)(c) (liveness after recovery and at as_of), V3 (clearing),
  V4 (no unhealthy check), V5 (second source when confirmation is required);
  no flapping window, flap_count counts problems after a recovery.
* review: the tier C / A rules of I-10 in a reduced form.
"""

from __future__ import annotations

import hashlib
import inspect
import sys
import types
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Mapping, Sequence

from cmon import briefing as _briefing
from cmon import grouping as _grouping
from cmon.labels import Label, Statement
from cmon.models import Category, Severity, SourceState
from cmon.similarity import jaccard, match_phrases, matched_prefix, state_stripped_tokens
from cmon.vocabulary import BASE_VOCABULARY, Vocabulary

INSTALLED: list[str] = []


# ----------------------------------------------------------------- I-5 classify
class EventType(str, Enum):
    PROBLEM = "problem"
    RECOVERY = "recovery"
    UNCLASSIFIED = "unclassified"


@dataclass(frozen=True)
class ClassifyConfig:
    recovery_severity_ceiling: Severity = Severity.INFO


@dataclass(frozen=True)
class Classification:
    alert_id: str
    event_type: EventType
    basis: str
    matched: str | None
    label: Label
    condition_id: str | None
    condition_class: str
    cause_hint: str
    condition_basis: str | None
    pairing_tokens: frozenset
    vocabulary: tuple


def classify(alert, vocab: Vocabulary, config: ClassifyConfig | None = None) -> Classification:
    cfg = config or ClassifyConfig()
    stripped = state_stripped_tokens(alert.title, alert.resource_id, vocab, source=alert.source)
    cond, cbasis = vocab.match_condition(stripped, alert.category, alert.attribute("condition_code"))
    common = dict(condition_id=cond.condition_id if cond else None,
                  condition_class=cond.condition_class if cond else "unknown",
                  cause_hint=cond.cause_hint if cond else "neutral", condition_basis=cbasis,
                  pairing_tokens=stripped, vocabulary=vocab.provenance)
    if alert.state is not None:
        et = EventType.RECOVERY if alert.state.is_clear else EventType.PROBLEM
        return Classification(alert.alert_id, et, "source_state", alert.state.value, Label.OBSERVED, **common)
    prefix = matched_prefix(alert.title, vocab.recovery_phrases, alert.source)
    rec_tokens = [p for p in match_phrases(vocab.recovery_phrases, alert.title, alert.resource_id, alert.source)
                  if p.match == "tokens"]
    if prefix or rec_tokens:
        matched = (prefix or rec_tokens[0]).text
        if match_phrases(vocab.negation_phrases, alert.title, alert.resource_id, alert.source):
            return Classification(alert.alert_id, EventType.UNCLASSIFIED, "negated", matched, Label.DERIVED, **common)
        if alert.severity > cfg.recovery_severity_ceiling:
            return Classification(alert.alert_id, EventType.UNCLASSIFIED, "severity_guard", matched, Label.DERIVED,
                                  **common)
        if not prefix and match_phrases(vocab.problem_phrases, alert.title, alert.resource_id, alert.source):
            return Classification(alert.alert_id, EventType.UNCLASSIFIED, "both_phrases", matched, Label.DERIVED,
                                  **common)
        return Classification(alert.alert_id, EventType.RECOVERY, "recovery_prefix" if prefix else "recovery_phrase",
                              matched, Label.DERIVED, **common)
    return Classification(alert.alert_id, EventType.PROBLEM, "default", None, Label.DERIVED, **common)


def same_condition(a: Classification, b: Classification, threshold: float):
    if a.condition_id and b.condition_id:
        return (a.condition_id == b.condition_id, 1.0 if a.condition_id == b.condition_id else 0.0, "condition")
    if not a.pairing_tokens and not b.pairing_tokens:
        return (True, 0.0, "key_only")
    s = jaccard(a.pairing_tokens, b.pairing_tokens)
    return (s >= threshold, s, "tokens")


# ----------------------------------------------------------------- I-6 grouping
@dataclass(frozen=True)
class StandinGroup(_grouping.AlertGroup):
    kind: str = "problem"
    classifications: tuple = ()
    linked_group_id: str | None = None
    link_basis: str | None = None

    @property
    def condition_id(self):
        return self.classifications[0].condition_id if self.classifications else None

    @property
    def problem_first_seen(self) -> datetime:
        return self.first_seen

    @property
    def problem_last_seen(self) -> datetime:
        return self.last_seen

    def to_dict(self):
        d = super().to_dict()
        d["kind"] = self.kind
        return d


_REAL_GROUP_ALERTS = _grouping.group_alerts


def group_alerts(alerts, config=None, reference: Mapping[str, Any] | None = None):
    cfg = config or _grouping.GroupingConfig()
    alerts = sorted(alerts, key=lambda a: (a.timestamp, a.alert_id))
    horizon = timedelta(hours=24)

    def vocab_for(a):
        if reference and a.country in reference:
            return reference[a.country].vocabulary_for(a.resource_id)
        return BASE_VOCABULARY

    cls = {a.alert_id: classify(a, vocab_for(a)) for a in alerts}
    problems = [a for a in alerts if cls[a.alert_id].event_type is not EventType.RECOVERY]
    recoveries = [a for a in alerts if cls[a.alert_id].event_type is EventType.RECOVERY]
    pgroups = [StandinGroup(**{f: getattr(g, f) for f in ("group_id", "country", "resource_id", "category",
                                                         "lead_alert", "alerts")},
                            classifications=tuple(cls[a.alert_id] for a in g.alerts))
               for g in _REAL_GROUP_ALERTS(problems, cfg)]
    linked: dict[str, list] = {}
    unlinked: list[list] = []
    for r in recoveries:
        rc = cls[r.alert_id]
        best, best_key = None, None
        for p in pgroups:
            if (p.country, p.resource_id, p.category) != (r.country, r.resource_id, r.category):
                continue
            if not (p.first_seen <= r.timestamp and r.timestamp - p.last_seen <= horizon):
                continue
            ok, score, basis = same_condition(rc, cls[p.alerts[0].alert_id], cfg.similarity_threshold)
            if not ok:
                continue
            key = (-p.last_seen.timestamp(), -score, p.alerts[0].alert_id)
            if best_key is None or key < best_key:
                best, best_key, best_basis = p, key, basis
        if best is not None:
            linked.setdefault(best.group_id, []).append((r, best_basis))
            continue
        for u in unlinked:
            a0 = u[0]
            if (a0.country, a0.resource_id, a0.category) == (r.country, r.resource_id, r.category) and \
                    r.timestamp - a0.timestamp <= cfg.window and \
                    same_condition(rc, cls[a0.alert_id], cfg.similarity_threshold)[0]:
                u.append(r)
                break
        else:
            unlinked.append([r])

    def rgroup(members, linked_id, basis):
        members = sorted(members, key=lambda a: (a.timestamp, a.alert_id))
        a0 = members[0]
        payload = "\x1f".join(["recovery-group", a0.country, a0.resource_id, a0.category.value,
                               *sorted(a.alert_id for a in members)])
        gid = "grp-" + hashlib.sha256(payload.encode()).hexdigest()[:16]
        lead = min(members, key=lambda a: (-int(a.severity), a.timestamp, a.alert_id))
        return StandinGroup(gid, a0.country, a0.resource_id, a0.category, lead, tuple(members), kind="recovery",
                            classifications=tuple(cls[a.alert_id] for a in members), linked_group_id=linked_id,
                            link_basis=basis)

    out = list(pgroups)
    for pid, items in linked.items():
        out.append(rgroup([r for r, _ in items], pid, items[0][1]))
    for u in unlinked:
        out.append(rgroup(u, None, None))
    out.sort(key=lambda g: (g.first_seen, g.group_id))
    return out


# ----------------------------------------------------------------- I-8 briefing
def decide_alerts(alerts: Sequence, cfg, severity_cap: Severity | None = None):
    alerts = tuple(alerts)
    if severity_cap is not None:
        alerts = tuple(replace(a, severity=min(a.severity, severity_cap)) for a in alerts)
    fake = types.SimpleNamespace(alerts=alerts, max_severity=max(a.severity for a in alerts))
    return _briefing._decide(fake, cfg)


_REAL_BUILD_BRIEFING = _briefing.build_briefing


def build_briefing(groups, config=None):
    groups = list(groups)
    b = _REAL_BUILD_BRIEFING(groups, config)
    items = []
    for it in b.items:
        if getattr(it.group, "kind", "problem") == "recovery":
            it = replace(it, recommendation=_briefing.Recommendation.NO_ACTION, rule=4,
                         reason="Rule 4 - no problem alerts in this group (recovery only).")
        items.append(it)
    items.sort(key=lambda i: (i.recommendation.priority, i.group.first_seen, i.group.group_id))
    return replace(b, items=tuple(items))


# ----------------------------------------------------------------- I-7 lifecycle
class EpisodeState(str, Enum):
    DETECTED = "DETECTED"
    ONGOING = "ONGOING"
    RECOVERY_DETECTED = "RECOVERY_DETECTED"
    RECOVERY_VALIDATED = "RECOVERY_VALIDATED"


@dataclass(frozen=True)
class LifecycleConfig:
    episode_gap: timedelta = timedelta(minutes=30)
    silence_factor: int = 2
    flap_threshold_cycles: int = 3
    flap_window: timedelta = timedelta(minutes=60)


@dataclass(frozen=True)
class Transition:
    at: datetime
    to_state: EpisodeState
    cause: str
    alert_id: str | None


@dataclass(frozen=True)
class Episode:
    episode_id: str
    country: str
    resource_id: str
    category: Category
    condition_id: str | None
    problem_group_ids: tuple
    recovery_group_ids: tuple
    problem_sources: tuple
    first_problem_at: datetime
    last_problem_at: datetime
    last_event_at: datetime
    max_severity: Severity
    state: EpisodeState
    transitions: tuple
    recovery_at: datetime | None
    recovery_alert_ids: tuple
    flap_count: int
    flapping: bool
    policy: Any
    validated_at: datetime | None
    blockers: tuple
    unhealthy_checks: tuple
    uncleared_sources: tuple


def build_episodes(groups, heartbeats, reference, as_of: datetime, config=None):
    cfg = config or LifecycleConfig()
    groups = list(groups)
    problems = sorted((g for g in groups if g.kind == "problem"), key=lambda g: (g.first_seen, g.group_id))
    recs = {}
    for g in groups:
        if g.kind == "recovery" and g.linked_group_id:
            recs.setdefault(g.linked_group_id, []).append(g)
    chains: list[list] = []
    for g in problems:
        for ch in chains:
            h = ch[-1]
            last_event = max([a.timestamp for x in ch for a in x.alerts] +
                             [a.timestamp for x in ch for r in recs.get(x.group_id, []) for a in r.alerts])
            if (h.country, h.resource_id, h.category) == (g.country, g.resource_id, g.category) and \
                    same_condition(h.classifications[0], g.classifications[0], 0.6)[0] and \
                    g.first_seen - last_event <= cfg.episode_gap:
                ch.append(g)
                break
        else:
            chains.append([g])
    hb = [h for h in heartbeats if h.timestamp <= as_of]
    out = []
    for ch in chains:
        g0 = ch[0]
        palerts = sorted((a for g in ch for a in g.alerts), key=lambda a: (a.timestamp, a.alert_id))
        rgroups = [r for g in ch for r in recs.get(g.group_id, [])]
        ralerts = sorted((a for r in rgroups for a in r.alerts), key=lambda a: (a.timestamp, a.alert_id))
        member_ids = {a.alert_id for a in palerts} | {a.alert_id for a in ralerts}
        events = sorted([(a.timestamp, a.alert_id, "p", a) for a in palerts] +
                        [(a.timestamp, a.alert_id, "r", a) for a in ralerts])
        state, trans, rec_at, rec_ids, flap = None, [], None, [], 0
        for ts, aid, kind, a in events:
            if kind == "p":
                if state == EpisodeState.RECOVERY_DETECTED:
                    flap += 1
                    rec_at, rec_ids = None, []
                new = EpisodeState.DETECTED if state is None else EpisodeState.ONGOING
                if new != state:
                    trans.append(Transition(ts, new, "problem alert", aid))
                state = new
            elif state is not None:
                if rec_at is None:
                    rec_at = ts
                    trans.append(Transition(ts, EpisodeState.RECOVERY_DETECTED, "recovery alert", aid))
                state = EpisodeState.RECOVERY_DETECTED
                rec_ids.append(aid)
        max_sev = max(a.severity for a in palerts)
        cond = g0.classifications[0].condition_id
        policy = reference.resolve_policy(g0.resource_id, cond, max_sev)
        sources = tuple(sorted({a.source for a in palerts}))
        blockers, unhealthy, uncleared = [], [], []
        validated = None
        if state == EpisodeState.RECOVERY_DETECTED:
            quiet_end = rec_at + policy.quiet_period
            if as_of < quiet_end:
                blockers.append(Statement(Label.UNKNOWN, f"quiet period runs until {quiet_end:%H:%M:%S}", (), "V1"))
            for s in sources:
                info = reference.source(s)
                if info is None or info.expected_reporting_interval is None:
                    blockers.append(Statement(Label.UNKNOWN, f"monitoring availability UNKNOWN for {s}", (), "V2"))
                    continue
                gap = cfg.silence_factor * info.expected_reporting_interval
                reports = sorted([h.timestamp for h in hb if h.resource_id == g0.resource_id and h.source == s
                                  and h.healthy is not False] +
                                 [a.timestamp for g in groups for a in g.alerts if a.source == s
                                  and a.resource_id == g0.resource_id and a.timestamp <= as_of
                                  and a.alert_id not in member_ids])
                after = [t for t in reports if rec_at < t <= as_of]
                if not after or reports[-1] < as_of - gap:
                    last = reports[-1] if reports else None
                    blockers.append(Statement(
                        Label.UNKNOWN, f"{s} not reporting since {last:%H:%M} (expected every "
                                       f"{int(info.expected_reporting_interval.total_seconds() // 60)} min)"
                        if last else f"{s} has never reported", (), "V2"))
                cleared = any(a.source == s for a in ralerts) or info.stateless or any(
                    h.healthy is True and h.source == s and h.resource_id == g0.resource_id and rec_at < h.timestamp
                    for h in hb)
                if not cleared:
                    uncleared.append(s)
                    blockers.append(Statement(Label.UNKNOWN, f"{s} reported the problem and has not cleared it", (),
                                              "V3"))
            for h in hb:
                if h.resource_id == g0.resource_id and h.healthy is False and rec_at < h.timestamp:
                    st = Statement(Label.OBSERVED, f"{h.source} health check failed at {h.timestamp:%H:%M:%S}",
                                   (f"heartbeat {h.source} {h.resource_id} {h.timestamp.isoformat()}",), "V4")
                    unhealthy.append(st)
                    blockers.append(Statement(Label.UNKNOWN, st.text, st.refs, "V4"))
            if policy.confirmation_required:
                first_src = ralerts[0].source if ralerts else None
                confirmed = any(a.source != first_src for a in ralerts) or any(
                    h.healthy is True and h.source != first_src and h.resource_id == g0.resource_id
                    and rec_at <= h.timestamp and (h.condition_id == cond or
                                                   (h.condition_id is None and policy.generic_check_confirms))
                    for h in hb)
                if not confirmed:
                    blockers.append(Statement(Label.UNKNOWN, f"second source required ({', '.join(policy.policy_refs)})",
                                              policy.policy_refs, "V5"))
            if not blockers:
                state = EpisodeState.RECOVERY_VALIDATED
                validated = quiet_end
                trans.append(Transition(quiet_end, state, "validation checks V1-V5 passed", None))
        payload = "\x1f".join([g0.country, g0.resource_id, g0.category.value, *sorted(g.group_id for g in ch)])
        out.append(Episode(
            episode_id="EP-" + hashlib.sha256(payload.encode()).hexdigest()[:12], country=g0.country,
            resource_id=g0.resource_id, category=g0.category, condition_id=cond,
            problem_group_ids=tuple(g.group_id for g in ch),
            recovery_group_ids=tuple(sorted(r.group_id for r in rgroups)), problem_sources=sources,
            first_problem_at=palerts[0].timestamp, last_problem_at=palerts[-1].timestamp,
            last_event_at=events[-1][0], max_severity=max_sev, state=state, transitions=tuple(trans),
            recovery_at=rec_at, recovery_alert_ids=tuple(rec_ids), flap_count=flap, flapping=False, policy=policy,
            validated_at=validated, blockers=tuple(blockers), unhealthy_checks=tuple(unhealthy),
            uncleared_sources=tuple(uncleared)))
    return out


# ----------------------------------------------------------------- I-10 review
class ReviewTier(str, Enum):
    A = "A"
    B = "B"
    C = "C"


@dataclass(frozen=True)
class TierInput:
    country: str
    situation_key: str
    groups: tuple
    episodes: tuple
    recommendation: Any
    group_recommendations: Mapping
    effective_criticality: str
    mapped: bool
    single_episode: bool
    all_conditions_matched: bool
    mixed_criticality_components: tuple
    missing_codes: frozenset
    customer_impact_observed: bool
    long_running: bool
    shared_infrastructure: bool


@dataclass(frozen=True)
class ReviewConfig:
    tier_a_max_severity: Severity = Severity.WARNING
    burst_threshold: int = 20


def conflict_signals(ti: TierInput):
    out = []
    recs = [ti.group_recommendations[g.group_id] for g in ti.groups if g.kind == "problem"]
    if len({r for r in recs}) > 1:
        out.append(Statement(Label.DERIVED, "related groups have different recommendations", ("signal 3",), "SIG3"))
    if any(e.unhealthy_checks or e.uncleared_sources for e in ti.episodes):
        out.append(Statement(Label.DERIVED, "unhealthy check or uncleared source after recovery", ("signal 4",),
                             "SIG4"))
    if ti.mixed_criticality_components:
        out.append(Statement(Label.DERIVED, "mixed criticality", ("signal 5",), "SIG5"))
    return tuple(out)


def compute_tier(ti: TierInput, config=None):
    cfg = config or ReviewConfig()
    reasons = []
    alerts = [a for g in ti.groups for a in g.alerts]
    if any(a.severity >= Severity.CRITICAL for a in alerts):
        reasons.append(Statement(Label.DERIVED, "a CRITICAL alert is present (stand-in tier rules)", ("TIER",), "TIER"))
    if ti.recommendation is _briefing.Recommendation.CALL_ADMINISTRATOR:
        reasons.append(Statement(Label.DERIVED, "recommendation CALL ADMINISTRATOR (stand-in tier rules)", ("TIER",),
                                 "TIER"))
    reasons.extend(conflict_signals(ti))
    pmax = max((a.severity for g in ti.groups if g.kind == "problem" for a in g.alerts), default=Severity.INFO)
    if ti.effective_criticality in ("TIER1", "UNKNOWN") and pmax >= Severity.MAJOR:
        reasons.append(Statement(Label.DERIVED, f"criticality {ti.effective_criticality} at MAJOR or above "
                                                f"(stand-in tier rules)", ("TIER",), "TIER"))
    for flag, text in ((ti.customer_impact_observed, "customer impact observed"), (ti.long_running, "long-running"),
                       (ti.shared_infrastructure, "shared infrastructure")):
        if flag:
            reasons.append(Statement(Label.DERIVED, text, ("TIER",), "TIER"))
    if reasons:
        return ReviewTier.C, tuple(reasons)
    eligible = (pmax <= cfg.tier_a_max_severity and ti.single_episode and ti.all_conditions_matched and ti.mapped
                and ti.effective_criticality not in ("TIER1", "UNKNOWN")
                and not ({"M1", "M2", "M3"} & ti.missing_codes)
                and not any(g.kind == "recovery" and g.linked_group_id is None for g in ti.groups))
    if eligible:
        return ReviewTier.A, (Statement(Label.DERIVED, "every tier A condition holds (stand-in tier rules)",
                                        ("TIER",), "TIER"),)
    return ReviewTier.B, (Statement(Label.DERIVED, "not every tier A condition holds (stand-in tier rules)",
                                    ("TIER",), "TIER"),)


def highlighted_alert_ids(groups):
    out = []
    for g in groups:
        alerts = sorted(g.alerts, key=lambda a: (a.timestamp, a.alert_id))
        out.append(g.lead_alert.alert_id)
        if g.kind == "recovery":
            out.extend(a.alert_id for a in alerts)
            continue
        by_src = {}
        for a in sorted(alerts, key=lambda a: (-int(a.severity), a.timestamp, a.alert_id)):
            by_src.setdefault(a.source, a.alert_id)
        out.extend(by_src.values())
    return tuple(sorted(set(out)))


# ----------------------------------------------------------------- installer
def _module(name: str, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    m.__dict__["__standin__"] = True
    return m


def install() -> list[str]:
    """Install the stand-ins for whatever Dev-1 piece is missing; return what was installed."""
    import importlib

    done = []

    def missing(modname: str, attr: str) -> bool:
        try:
            return not hasattr(importlib.import_module(modname), attr)
        except ImportError:
            return True

    if missing("cmon.classify", "classify"):
        sys.modules["cmon.classify"] = _module("cmon.classify", EventType=EventType, ClassifyConfig=ClassifyConfig,
                                               Classification=Classification, classify=classify,
                                               same_condition=same_condition)
        done.append("cmon.classify")
    if "reference" not in inspect.signature(_grouping.group_alerts).parameters:
        _grouping.group_alerts = group_alerts
        done.append("cmon.grouping.group_alerts")
    if not hasattr(_briefing, "decide_alerts"):
        _briefing.decide_alerts = decide_alerts
        _briefing.build_briefing = build_briefing
        done.append("cmon.briefing.decide_alerts/build_briefing")
    if missing("cmon.lifecycle", "build_episodes"):
        sys.modules["cmon.lifecycle"] = _module("cmon.lifecycle", EpisodeState=EpisodeState,
                                                LifecycleConfig=LifecycleConfig, Transition=Transition,
                                                Episode=Episode, build_episodes=build_episodes)
        done.append("cmon.lifecycle")
    if missing("cmon.review", "compute_tier"):
        sys.modules["cmon.review"] = _module("cmon.review", ReviewTier=ReviewTier, TierInput=TierInput,
                                             ReviewConfig=ReviewConfig, conflict_signals=conflict_signals,
                                             compute_tier=compute_tier, highlighted_alert_ids=highlighted_alert_ids)
        done.append("cmon.review")
    INSTALLED[:] = done
    return done


_SAVED: list = []


def uninstall() -> None:
    """Undo ``install()`` so other test modules see the real modules only."""
    for name in ("cmon.classify", "cmon.lifecycle", "cmon.review"):
        mod = sys.modules.get(name)
        if mod is not None and getattr(mod, "__standin__", False):
            del sys.modules[name]
    if _grouping.group_alerts is group_alerts:
        _grouping.group_alerts = _REAL_GROUP_ALERTS
    if getattr(_briefing, "decide_alerts", None) is decide_alerts:
        del _briefing.decide_alerts
        _briefing.build_briefing = _REAL_BUILD_BRIEFING
    INSTALLED.clear()
