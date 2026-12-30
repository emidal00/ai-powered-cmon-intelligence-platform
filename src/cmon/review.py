"""Risk-based review tiers (interface I-10; requirements R3.1-R3.5, R3.9-R3.14).

Tier C, "Full review": every alert is reviewed individually. Any of:
  any CRITICAL alert (of any event type); recommendation CALL; a conflict
  signal 1-5; criticality TIER1 or UNKNOWN at MAJOR or above; customer impact
  observed; a long-running situation; shared infrastructure; a recovery-only
  group at MAJOR or above.
Tier A, "Quick review": one "Mark group reviewed" covers the group. Only when
  every condition holds: max problem severity <= WARNING; MONITOR or NO ACTION;
  a single episode; all conditions matched; one condition with a severity
  spread <= 1; mapped, with criticality known and not TIER1 (including
  transitive dependants); no UNCLASSIFIED alert and no unlinked recovery; no
  conflict signal; no M1, M2 or M3; at most ``burst_threshold`` problem alerts.
Tier B, "Key-evidence review": otherwise. The highlighted alerts are reviewed
  individually and a group review covers the rest.

An analyst downgrade
override (to a lower recommendation) makes the tier C; an upgrade does not
(R3.13). Every reason is a DERIVED statement citing the tier rules and the
alert IDs behind it (R3.1). Pure and deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Mapping, Sequence

from cmon.briefing import Recommendation
from cmon.grouping import AlertGroup
from cmon.labels import Label, Statement
from cmon.models import Alert, Severity

# SD-7 equivalence classes are Tala's (acknowledgement.py, W8d); re-exported here under the
# sprint-plan 9.6.1 names (9.7.1). review.py does not change them.
from cmon.acknowledgement import (EvidenceClass, FollowUpThresholds, MemberDifference, ResolvedProfile,  # noqa: F401,E402
                                  classes_for_group, classes_to_dict, equivalence_classes, resolve_profile,
                                  review_action_count)

if TYPE_CHECKING:
    from cmon.lifecycle import Episode

TIER_RULES_REF = "Review tier rules v2.1"


class ReviewTier(str, Enum):
    A = "A"
    B = "B"
    C = "C"

    @property
    def operator_text(self) -> str:
        return TIER_TEXT[self]

    @property
    def rank(self) -> int:
        return {"A": 0, "B": 1, "C": 2}[self.value]


TIER_TEXT = {ReviewTier.A: "Quick review", ReviewTier.B: "Key-evidence review", ReviewTier.C: "Full review"}


def highest_tier(tiers: Sequence[ReviewTier]) -> ReviewTier:
    return max(tiers, key=lambda t: t.rank) if tiers else ReviewTier.C


@dataclass(frozen=True)
class TierInput:
    """Everything the tier rules need for one situation (built by cmon.intelligence)."""

    country: str
    situation_key: str
    groups: tuple[AlertGroup, ...]
    episodes: tuple["Episode", ...]
    recommendation: Recommendation
    group_recommendations: Mapping[str, Recommendation]
    effective_criticality: str          # max over the situation's components; "UNKNOWN" if any unmapped
    mapped: bool
    single_episode: bool
    all_conditions_matched: bool
    mixed_criticality_components: tuple[str, ...]
    missing_codes: frozenset[str]
    customer_impact_observed: bool
    long_running: bool
    shared_infrastructure: bool
    # Groups of the leading root-cause candidate, for conflict signal 3 (QA-D-16).
    # Empty when there is no candidate ranking; signal 3 is then not evaluated.
    leading_group_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReviewConfig:
    tier_a_max_severity: Severity = Severity.WARNING
    burst_threshold: int = 20

    def __post_init__(self) -> None:
        object.__setattr__(self, "tier_a_max_severity", Severity.parse(self.tier_a_max_severity))
        if isinstance(self.burst_threshold, bool) or not isinstance(self.burst_threshold, int) \
                or self.burst_threshold < 1:
            raise ValueError("burst_threshold must be a positive integer")


def _d(text: str, refs: Sequence[str] = (), code: str = "TIER") -> Statement:
    return Statement(Label.DERIVED, text, (TIER_RULES_REF, *refs), code)


def _problem_alerts(groups: Sequence[AlertGroup]) -> list[Alert]:
    return [a for g in groups for a in g.problem_alerts]


def conflict_signals(ti: TierInput) -> tuple[Statement, ...]:
    """Conflict signals 1-5 (analyst-flow section 3, as amended by I-10). Each forces tier C."""
    out: list[Statement] = []
    problem_groups = {g.group_id: g for g in ti.groups if not g.is_recovery}
    # 1. >= 2 severity levels on one condition (per episode; per group when there are no episodes).
    units: list[tuple[str, list[Alert]]] = []
    covered: set[str] = set()
    for ep in ti.episodes:
        alerts = [a for gid in ep.problem_group_ids if gid in problem_groups for a in problem_groups[gid].alerts]
        covered |= set(ep.problem_group_ids)
        if alerts:
            units.append((ep.resource_id, alerts))
    units += [(g.resource_id, list(g.alerts)) for gid, g in problem_groups.items() if gid not in covered]
    for resource, alerts in units:
        lo, hi = min(alerts, key=lambda a: (a.severity, a.alert_id)), max(alerts, key=lambda a: (a.severity, a.alert_id))
        if hi.severity - lo.severity >= 2:
            out.append(_d(f"Conflict signal 1: severities on one condition on {resource} differ by "
                          f"{hi.severity - lo.severity} levels ({lo.alert_id} {lo.severity.name}, "
                          f"{hi.alert_id} {hi.severity.name})", (lo.alert_id, hi.alert_id), "SIG1"))
    # 2. recovery and problem interleaved, or flapping.
    for ep in ti.episodes:
        if ep.flap_count > 0 or ep.flapping:
            what = "flapping" if ep.flapping else f"a problem recurred after a recovery ({ep.flap_count} time(s))"
            out.append(_d(f"Conflict signal 2: {ep.resource_id} episode {ep.episode_id}: {what}",
                          ep.recovery_alert_ids, "SIG2"))
    # 3. the leading candidate's groups have a lower recommendation than another group.
    if ti.leading_group_ids:
        lead = [ti.group_recommendations[g] for g in ti.leading_group_ids if g in ti.group_recommendations]
        others = {g: r for g, r in ti.group_recommendations.items() if g not in ti.leading_group_ids}
        if lead and others:
            best_lead = min(lead, key=lambda r: r.priority)
            stronger = sorted(g for g, r in others.items() if r.priority < best_lead.priority)
            if stronger:
                out.append(_d("Conflict signal 3: the leading candidate's groups are " + best_lead.label
                              + ", lower than " + ", ".join(stronger), (), "SIG3"))
    # 4. unhealthy check, or a problem source not cleared after the recovery.
    for ep in ti.episodes:
        for st in ep.unhealthy_checks:
            out.append(_d(f"Conflict signal 4: {st.text} on {ep.resource_id}", st.refs, "SIG4"))
        if ep.uncleared_sources:
            out.append(_d(f"Conflict signal 4: recovery reported on {ep.resource_id}, but "
                          f"{', '.join(ep.uncleared_sources)} still reports the problem", ep.recovery_alert_ids, "SIG4"))
    # 5. components mapping to applications with different criticality.
    if ti.mixed_criticality_components:
        out.append(_d("Conflict signal 5: components map to applications with different criticality: "
                      + ", ".join(ti.mixed_criticality_components), (), "SIG5"))
    return tuple(out)


def compute_tier(ti: TierInput, config: ReviewConfig | None = None) -> tuple[ReviewTier, tuple[Statement, ...]]:
    cfg = config or ReviewConfig()
    problems = _problem_alerts(ti.groups)
    all_alerts = [a for g in ti.groups for a in g.alerts]
    signals = conflict_signals(ti)
    max_problem = max((a.severity for a in problems), default=None)

    c: list[Statement] = []
    critical = sorted(a.alert_id for a in all_alerts if a.severity >= Severity.CRITICAL)
    if critical:
        c.append(_d(f"CRITICAL alert: {', '.join(critical)}", critical))
    if ti.recommendation is Recommendation.CALL_ADMINISTRATOR:
        c.append(_d("System recommendation is CALL ADMINISTRATOR", ()))
    c.extend(signals)
    if ti.effective_criticality in ("TIER1", "UNKNOWN") and max_problem is not None and max_problem >= Severity.MAJOR:
        major = sorted(a.alert_id for a in problems if a.severity >= Severity.MAJOR)
        c.append(_d(f"Criticality {ti.effective_criticality} with a {max_problem.name} problem", major))
    if ti.customer_impact_observed:
        c.append(_d("Customer impact observed", ()))
    if ti.long_running:
        c.append(_d("Long-running situation", ()))
    if ti.shared_infrastructure:
        c.append(_d("Shared infrastructure involved", ()))
    for g in ti.groups:
        if g.is_recovery and g.max_severity >= Severity.MAJOR:
            c.append(_d(f"Recovery-only group {g.group_id} at {g.max_severity.name}", g.alert_ids))
    if c:
        return ReviewTier.C, tuple(c)

    # Tier A eligibility: collect every failed condition (these are the tier B reasons).
    fails: list[Statement] = []
    if max_problem is not None and max_problem > cfg.tier_a_max_severity:
        fails.append(_d(f"Max problem severity {max_problem.name} is above {cfg.tier_a_max_severity.name}"))
    if ti.recommendation not in (Recommendation.MONITOR, Recommendation.NO_ACTION):
        fails.append(_d(f"Recommendation {ti.recommendation.label}"))
    if not ti.single_episode:
        fails.append(_d("Not a single episode"))
    if not ti.all_conditions_matched:
        fails.append(_d("Not every condition matched a dictionary condition"))
    # One condition: every problem alert matched the same dictionary condition ID (R3.14).
    per_alert = {c.alert_id: c.condition_id for g in ti.groups if not g.is_recovery for c in g.classifications}
    unmatched = sorted(a for a, c in per_alert.items() if c is None)
    if unmatched and ti.all_conditions_matched:
        fails.append(_d(f"No dictionary condition matched for {', '.join(unmatched)}", unmatched))
    if len({c for c in per_alert.values() if c is not None}) > 1:
        fails.append(_d("More than one condition"))
    if problems and max(a.severity for a in problems) - min(a.severity for a in problems) > 1:
        fails.append(_d("Severity spread above 1 level"))
    if not ti.mapped or ti.effective_criticality in ("UNKNOWN", "TIER1"):
        fails.append(_d(f"Criticality {ti.effective_criticality}" + ("" if ti.mapped else ", component not mapped")))
    unclassified = sorted(a for g in ti.groups for a in g.unclassified_alert_ids)
    if unclassified:
        fails.append(_d(f"UNCLASSIFIED alert: {', '.join(unclassified)}", unclassified))
    unlinked = [g for g in ti.groups if g.is_recovery and not g.linked_group_id]
    if unlinked:
        ids = sorted(a for g in unlinked for a in g.alert_ids)
        fails.append(_d(f"Recovery without a matching problem: {', '.join(ids)}", ids))
    blocking = sorted(ti.missing_codes & {"M1", "M2", "M3"})
    if blocking:
        fails.append(_d(f"Missing information {', '.join(blocking)}"))
    if len(problems) > cfg.burst_threshold:
        fails.append(_d(f"{len(problems)} problem alerts, more than {cfg.burst_threshold}"))
    if fails:
        return ReviewTier.B, tuple(fails)
    return ReviewTier.A, (_d("Every quick-review condition holds", ()),)


def override_direction(system: Recommendation, chosen: Recommendation) -> str:
    """"none", "up" (a stronger recommendation) or "down" (a weaker one)."""
    if chosen is system:
        return "none"
    return "up" if chosen.priority < system.priority else "down"


def highlighted_alert_ids(groups: Sequence[AlertGroup]) -> tuple[str, ...]:
    """Alerts a key-evidence review must cover individually (BA-22).

    Per problem group: the lead, the highest-severity alert, and per source its
    highest-severity, then earliest, then lowest-ID alert. Every recovery alert.
    Returned in ``(timestamp, alert_id)`` order.
    """
    picked: dict[str, Alert] = {}
    for g in groups:
        if g.is_recovery:
            picked.update((a.alert_id, a) for a in g.alerts)
            continue
        key = lambda a: (-int(a.severity), a.timestamp, a.alert_id)
        picked[g.lead_alert.alert_id] = g.lead_alert
        top = min(g.alerts, key=key)
        picked[top.alert_id] = top
        for src in g.sources:
            a = min((x for x in g.alerts if x.source == src), key=key)
            picked[a.alert_id] = a
    return tuple(a.alert_id for a in sorted(picked.values(), key=lambda a: (a.timestamp, a.alert_id)))


def briefing_tier_input(group: AlertGroup, recommendation: Recommendation) -> TierInput:
    """Tier input for a briefing-only dataset (no catalogue, no episodes): the
    component counts as unmapped, so the tier is B or C, never A."""
    return TierInput(country=group.country, situation_key=group.group_id, groups=(group,), episodes=(),
                     recommendation=recommendation, group_recommendations={group.group_id: recommendation},
                     effective_criticality="UNKNOWN", mapped=False, single_episode=False,
                     all_conditions_matched=False, mixed_criticality_components=(), missing_codes=frozenset(),
                     customer_impact_observed=False, long_running=False, shared_infrastructure=False)
