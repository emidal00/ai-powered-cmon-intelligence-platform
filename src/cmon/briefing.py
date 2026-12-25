"""Rule-based operator briefing: should ABNET call an administrator?

Turns grouped alerts into one recommendation per group and a plain-text
briefing. Uses only the standard library: no LLM and no network calls.

Decision rule, per group, first match wins (thresholds in BriefingConfig):

1. max severity >= call_min_severity (CRITICAL)             -> CALL ADMINISTRATOR
2. at least corroboration_min_sources (2) distinct sources
   each reported >= corroborated_min_severity (MAJOR)       -> CALL ADMINISTRATOR
3. max severity >= monitor_min_severity (WARNING)           -> MONITOR
4. otherwise                                                -> NO ACTION

The alert count is deliberately not used: one noisy source repeating itself
does not escalate; independent sources do.

Customer impact is always UNKNOWN: the alert model holds no customer, service,
or business-impact data, and impact is never inferred from severity.

Observations are notes for the operator. Groups in the same country and
category, on different resources, with the same condition and within
``concurrency_window`` (5 minutes) of each other are flagged to each other.
Observations never change a recommendation and never link groups from
different countries.
"""

from __future__ import annotations

import hashlib
import json
import textwrap
from dataclasses import dataclass, fields
from datetime import timedelta
from enum import Enum
from typing import Iterable, Sequence

from cmon.grouping import AlertGroup
from cmon.models import Alert, Severity
from cmon.similarity import condition_tokens, jaccard

CUSTOMER_IMPACT_UNKNOWN = "UNKNOWN"
# Bump when the decision rules in _decide change. The thresholds are added as a
# fingerprint by rule_set_version(), so a changed threshold is a new version.
RULE_SET = "briefing-rules-v1"
IMPACT_BASIS = "no customer, service or business-impact data in alerts"


class Recommendation(str, Enum):
    CALL_ADMINISTRATOR = "call_administrator"
    MONITOR = "monitor"
    NO_ACTION = "no_action"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").upper()

    @property
    def priority(self) -> int:
        return _PRIORITY[self]


_PRIORITY = {
    Recommendation.CALL_ADMINISTRATOR: 0,
    Recommendation.MONITOR: 1,
    Recommendation.NO_ACTION: 2,
}


@dataclass(frozen=True)
class BriefingConfig:
    """Escalation thresholds.

    ``check_resource_country_prefix`` adds an observation when a resource ID
    does not start with ``<country>-``. It is off by default because that
    naming convention is not yet confirmed for CMON.
    """

    call_min_severity: Severity = Severity.CRITICAL
    corroborated_min_severity: Severity = Severity.MAJOR
    corroboration_min_sources: int = 2
    monitor_min_severity: Severity = Severity.WARNING
    check_resource_country_prefix: bool = False
    # Groups on different resources count as concurrent when their time ranges
    # come within this gap of each other (single-alert groups are one instant).
    concurrency_window: timedelta = timedelta(minutes=5)
    # Same rule as grouping: lead titles at or above this similarity describe
    # the same condition (keep equal to GroupingConfig.similarity_threshold).
    similarity_threshold: float = 0.6

    def __post_init__(self) -> None:
        if not 0.0 < self.similarity_threshold <= 1.0:
            raise ValueError("similarity_threshold must be in (0, 1]")
        if self.concurrency_window < timedelta(0):
            raise ValueError("concurrency_window must not be negative")
        for name in ("call_min_severity", "corroborated_min_severity", "monitor_min_severity"):
            object.__setattr__(self, name, Severity.parse(getattr(self, name)))
        if not (self.monitor_min_severity <= self.corroborated_min_severity <= self.call_min_severity):
            raise ValueError(
                "thresholds must satisfy monitor_min_severity <= corroborated_min_severity <= call_min_severity"
            )
        n = self.corroboration_min_sources
        if isinstance(n, bool) or not isinstance(n, int) or n < 2:
            raise ValueError("corroboration_min_sources must be an integer >= 2")


@dataclass(frozen=True)
class GroupBriefing:
    group: AlertGroup
    recommendation: Recommendation
    rule: int
    reason: str
    observations: tuple[str, ...] = ()
    # Group IDs named by the "same condition on another resource" observation.
    related_group_ids: tuple[str, ...] = ()
    customer_impact: str = CUSTOMER_IMPACT_UNKNOWN
    impact_basis: str = IMPACT_BASIS


@dataclass(frozen=True)
class Briefing:
    items: tuple[GroupBriefing, ...]
    total_alerts: int
    config: BriefingConfig

    def count(self, recommendation: Recommendation) -> int:
        """Groups with this recommendation. Recovery-only groups are not counted (R1.18)."""
        return sum(1 for item in self.items if item.recommendation is recommendation and not item.group.is_recovery)

    @property
    def recovery_group_count(self) -> int:
        return sum(1 for item in self.items if item.group.is_recovery)

    @property
    def rule_set_version(self) -> str:
        return rule_set_version(self.config)


def rule_set_version(cfg: BriefingConfig) -> str:
    """Rule-set version recorded with every system recommendation, e.g. ``briefing-rules-v1+1a2b3c4d``."""
    raw = {f.name: getattr(cfg, f.name) for f in fields(cfg)}
    values = {k: v.name if isinstance(v, Enum) else str(v) for k, v in raw.items()}
    digest = hashlib.sha256(json.dumps(values, sort_keys=True).encode("utf-8")).hexdigest()[:8]
    return f"{RULE_SET}+{digest}"


RECOVERY_ONLY_REASON = "no problem alerts in this group (recovery only)"


def decide_alerts(alerts: Sequence[Alert], cfg: BriefingConfig,
                  severity_cap: Severity | None = None) -> tuple[Recommendation, int, str]:
    """Rules 1-4 on the given alerts, which should be problem alerts only (R9.1).

    ``severity_cap`` treats every severity above it as the cap, for
    counterfactuals such as "without a CRITICAL alert". No alerts gives
    NO ACTION by rule 4.
    """
    if not alerts:
        return Recommendation.NO_ACTION, 4, f"Rule 4 - {RECOVERY_ONLY_REASON}."
    cap = Severity.parse(severity_cap) if severity_cap is not None else None
    sevs = [(a, min(a.severity, cap) if cap is not None else a.severity) for a in alerts]
    sev = max(s for _, s in sevs)
    # Only sources that themselves reported at or above the corroboration
    # threshold count as independent confirmation.
    n_sources = len({a.source for a, s in sevs if s >= cfg.corroborated_min_severity})
    if sev >= cfg.call_min_severity:
        return (Recommendation.CALL_ADMINISTRATOR, 1,
                f"Rule 1 - max severity {sev.name} >= {cfg.call_min_severity.name} threshold.")
    if sev >= cfg.corroborated_min_severity and n_sources >= cfg.corroboration_min_sources:
        return (Recommendation.CALL_ADMINISTRATOR, 2,
                f"Rule 2 - {cfg.corroborated_min_severity.name} or higher reported independently by "
                f"{n_sources} sources (>= {cfg.corroboration_min_sources} needed).")
    if sev >= cfg.monitor_min_severity:
        if sev >= cfg.corroborated_min_severity:
            detail = (f"{cfg.corroborated_min_severity.name} or higher reported by {n_sources} "
                      f"source{'s' if n_sources != 1 else ''} only "
                      f"({cfg.corroboration_min_sources}+ needed to escalate at "
                      f"{cfg.corroborated_min_severity.name})")
        else:
            detail = f"below the {cfg.corroborated_min_severity.name} escalation threshold"
        return (Recommendation.MONITOR, 3, f"Rule 3 - max severity {sev.name}, {detail}.")
    return (Recommendation.NO_ACTION, 4,
            f"Rule 4 - max severity {sev.name} below the {cfg.monitor_min_severity.name} threshold.")


def _span(g: AlertGroup) -> str:
    if g.first_seen == g.last_seen:
        return f"at {g.first_seen:%H:%M:%S}"
    return f"{g.first_seen:%H:%M:%S}-{g.last_seen:%H:%M:%S}"


def _minutes(gap: timedelta) -> str:
    minutes = gap.total_seconds() / 60
    return f"{minutes:g} min"


def _concurrent(a: AlertGroup, b: AlertGroup, gap: timedelta) -> bool:
    return a.first_seen <= b.last_seen + gap and b.first_seen <= a.last_seen + gap


def _observations(groups: list[AlertGroup], cfg: BriefingConfig) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    all_groups = groups
    notes: dict[str, list[tuple[str, str]]] = {g.group_id: [] for g in all_groups}
    groups = [g for g in all_groups if not g.is_recovery]
    tokens = {g.group_id: condition_tokens(g.lead_alert.title, g.resource_id) for g in groups}

    # Every concurrent pair in the same country and category, found with a sweep over first_seen instead
    # of comparing all pairs (performance; same notes, which are sorted below). For x starting no later than
    # y, they are concurrent exactly when y starts within the gap of x's last alert; a group whose last
    # alert plus the gap is before the current start can never pair again.
    gap = cfg.concurrency_window
    buckets: dict[tuple, list[AlertGroup]] = {}
    for g in groups:
        buckets.setdefault((g.country, g.category), []).append(g)
    within = _minutes(gap)
    threshold = cfg.similarity_threshold
    for (country, category), bucket in buckets.items():
        bucket.sort(key=lambda g: (g.first_seen, g.group_id))
        # P-2: a note about b reads the same for every a in the bucket (same country and category), so it is
        # formatted once per group, not once per concurrent pair (a storm has hundreds of thousands of pairs).
        about = {b.group_id: (b.group_id, (f"Same condition on another {country} {category.value} resource, "
                                           f"{b.resource_id} ({b.group_id}), {_span(b)}, within {within} of this "
                                           f"group. Not established whether related.")) for b in bucket}
        live: list[AlertGroup] = []
        for y in bucket:
            ys = y.first_seen
            live = [x for x in live if x.last_seen + gap >= ys]
            # every x in live is concurrent with y: x starts no later than y (sort order) and x.last_seen + gap
            # >= y.first_seen (the filter above), which is _concurrent(x, y, gap)
            y_tok, y_notes, y_about = tokens[y.group_id], notes[y.group_id], about[y.group_id]
            for x in live:
                if x.resource_id != y.resource_id and jaccard(tokens[x.group_id], y_tok) >= threshold:
                    notes[x.group_id].append(y_about)
                    y_notes.append(about[x.group_id])
            live.append(y)

    if cfg.check_resource_country_prefix:
        for g in groups:
            if not g.resource_id.lower().startswith(g.country.lower() + "-"):
                notes[g.group_id].append(("", (
                    f'Resource ID "{g.resource_id}" does not start with "{g.country.lower()}-" '
                    f"although the alerts are tagged {g.country}. Kept separate by the country rule; "
                    f"verify the resource and country tagging with the {g.country} team.")))

    for g in all_groups:
        if g.is_recovery:
            notes[g.group_id].append(("", f"Recovery of problem group {g.linked_group_id} (matched by {g.link_basis})."
                                      if g.linked_group_id else "Recovery without a matching problem in this input."))
            notes[g.group_id].append(("", "Classified as recovery: " + "; ".join(
                f"{c.alert_id} {c.describe()}" for c in g.classifications) + "."))
        elif g.has_unclassified:
            notes[g.group_id].append(("", "Flagged: " + ", ".join(g.unclassified_alert_ids)
                                      + " has recovery wording that was not accepted as a recovery; treated as a problem."))

    texts = {gid: [text for _, text in sorted(items)] for gid, items in notes.items()}
    related = {gid: sorted({other for other, _ in items if other}) for gid, items in notes.items()}
    return texts, related


def build_briefing(groups: Iterable[AlertGroup], config: BriefingConfig | None = None) -> Briefing:
    """Build one recommendation per group. Deterministic for the same groups."""
    cfg = config or BriefingConfig()
    groups = list(groups)
    observations, related = _observations(groups, cfg)
    items = []
    for g in groups:
        rec, rule, reason = decide_alerts(g.problem_alerts, cfg)
        items.append(GroupBriefing(group=g, recommendation=rec, rule=rule, reason=reason,
                                   observations=tuple(observations[g.group_id]),
                                   related_group_ids=tuple(related[g.group_id])))
    items.sort(key=lambda i: (i.recommendation.priority, i.group.first_seen, i.group.group_id))
    return Briefing(items=tuple(items), total_alerts=sum(g.count for g in groups), config=cfg)


def _window(g: AlertGroup) -> str:
    span = g.last_seen - g.first_seen
    if span.total_seconds() == 0:
        note = "single alert" if g.count == 1 else "same second"
    else:
        minutes, seconds = divmod(int(span.total_seconds()), 60)
        note = f"{minutes} min {seconds} s" if seconds else f"{minutes} min"
    return f"{g.first_seen:%Y-%m-%d %H:%M:%S} -> {g.last_seen:%H:%M:%S} ({note})"


def render_text(briefing: Briefing) -> str:
    """Plain-text briefing for the operator. Times are UTC."""
    accounted = sum(len(i.group.alert_ids) for i in briefing.items)
    lines = [
        "CMON OPERATOR BRIEFING",
        f"Input: {briefing.total_alerts} alerts -> {len(briefing.items)} groups   "
        f"({accounted} of {briefing.total_alerts} alert IDs accounted for)",
        "Times in UTC. Recommendations are rule-based; customer impact is not in the data.",
        "",
    ]
    for n, item in enumerate(briefing.items, start=1):
        g = item.group
        members = ", ".join(f"{a.alert_id} {a.severity.name}" for a in g.alerts)
        n_src = len(g.sources)
        lines += [
            f"[{n}] {item.recommendation.label}  -  {g.group_id}",
            f"    Country:    {g.country}",
            f"    Resource:   {g.resource_id}   Category: {g.category.value}",
            f"    Condition:  {g.lead_alert.title}  (lead {g.lead_alert.alert_id})",
            f"    Severity:   {g.max_severity.name}" + (f"  (members: {members})" if g.count > 1 else ""),
            f"    Window:     {_window(g)}",
            f"    Count:      {g.count}" + (" recovery alert(s), no problem alerts" if g.is_recovery else ""),
            f"    Sources:    {', '.join(g.sources)}  ({n_src} {'independent' if n_src > 1 else 'source'})",
            f"    Alert IDs:  {', '.join(g.alert_ids)}",
            f"    Reason:     {item.reason}",
            f"    Customer impact: {item.customer_impact} - {item.impact_basis}.",
        ]
        for obs in item.observations:
            lines.extend(textwrap.wrap(obs, width=88, initial_indent="    Observation: ",
                                       subsequent_indent=" " * 17))
        lines.append("")
    lines.append(
        f"Summary: {briefing.count(Recommendation.CALL_ADMINISTRATOR)} call administrator, "
        f"{briefing.count(Recommendation.MONITOR)} monitor, "
        f"{briefing.count(Recommendation.NO_ACTION)} no action. "
        + (f"{briefing.recovery_group_count} recovery-only group(s), not counted. " if briefing.recovery_group_count else "")
        + f"Customer impact {CUSTOMER_IMPACT_UNKNOWN} for all groups."
    )
    return "\n".join(lines)
