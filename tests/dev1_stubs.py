"""Test doubles for interfaces owned by Dev-2 (I-4 reference, I-11 intelligence).

They implement only the attributes Dev-1's code reads, so lifecycle, review
and workflow can be tested before cmon.reference / cmon.intelligence exist.
Synthetic data only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from cmon.briefing import BriefingConfig, build_briefing
from cmon.grouping import group_alerts
from cmon.models import Alert, Heartbeat

T = datetime(2026, 1, 15, 9, 0, tzinfo=timezone.utc)


def at(minutes: float) -> datetime:
    return T + timedelta(minutes=minutes)


def alert(alert_id, minute, title, severity="MAJOR", source="apm", resource="xa-app01", country="XA",
          category="application", state=None, **attributes):
    return Alert(alert_id, at(minute), country, resource, source, category, severity, title,
                 state=state, attributes=attributes)


def beats(sources, start, end, resource="xa-app01", country="XA", every=1, healthy=None):
    return [Heartbeat(country, resource, s, at(m), healthy=healthy)
            for s in sources for m in range(start, end + 1, every)]


@dataclass(frozen=True)
class Policy:
    quiet_period: timedelta = timedelta(minutes=15)
    confirmation_required: bool = False
    generic_check_confirms: bool = False
    policy_refs: tuple[str, ...] = ("POL-GLOBAL v1 (global)",)


@dataclass(frozen=True)
class Source:
    source_id: str
    expected_reporting_interval: timedelta | None = timedelta(minutes=1)
    stateless: bool = False


@dataclass
class Reference:
    """Stub ReferenceData: every source reports each minute unless overridden."""

    policy: Policy = field(default_factory=Policy)
    sources: dict = field(default_factory=dict)

    def source(self, source_id):
        return self.sources.get(source_id, Source(source_id))

    def resolve_policy(self, resource_id, condition_id, severity):
        return self.policy


@dataclass(frozen=True)
class Situation:
    situation_key: str
    situation_id: str
    group_ids: tuple[str, ...]


@dataclass(frozen=True)
class Assessment:
    situation: Situation
    review_tier: str
    tier_reasons: tuple
    highlighted_alert_ids: tuple[str, ...] = ()
    recommendation: str = "monitor"


@dataclass(frozen=True)
class Report:
    country: str
    groups: tuple
    briefing: object
    assessments: tuple
    environment: str = "synthetic"
    as_of: datetime = T
    episodes: tuple = ()
    totals: dict = field(default_factory=dict)


def report_from(alerts, situations, tiers=None, country="XA", heartbeats=None, as_of=None):
    """A stub CountryReport. ``situations``: key -> list of resource IDs in it.
    ``tiers``: key -> (tier, reasons)."""
    from cmon.labels import Label, Statement
    groups = tuple(group_alerts(alerts))
    briefing = build_briefing(list(groups), BriefingConfig())
    assessments = []
    for n, (key, resources) in enumerate(sorted(situations.items())):
        gids = tuple(sorted(g.group_id for g in groups if g.resource_id in resources))
        tier, reasons = (tiers or {}).get(key, ("C", (Statement(Label.DERIVED, "stub reason", ("rules",), "TIER"),)))
        assessments.append(Assessment(Situation(key, f"SIT-{n}", gids), tier, tuple(reasons)))
    episodes = ()
    if heartbeats is not None:
        from cmon.lifecycle import build_episodes
        episodes = tuple(build_episodes(groups, heartbeats, Reference(), as_of))
    return Report(country, groups, briefing, tuple(assessments), episodes=episodes, as_of=as_of or T)
