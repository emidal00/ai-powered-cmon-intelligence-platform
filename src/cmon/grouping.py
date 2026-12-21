"""Group duplicate alerts while keeping every original alert as evidence.

Rules (see README "Grouping rules"):

* Alerts can only share a group when ``country``, ``resource_id`` and
  ``category`` are identical. This grouping key makes country separation
  structural: alerts from different countries are never compared.
* Within a key, an alert joins a group when it describes the same condition as
  the group's first (anchor) alert, by title similarity, regardless of which
  monitoring source reported it.
* The window is anchored on the group's first alert: an alert joins only if
  ``alert.timestamp - first_seen <= window``. Later repeats start a new group,
  so a steady stream of alerts cannot extend one group indefinitely.
* Input is processed in ``(timestamp, alert_id)`` order, so the result does not
  depend on arrival order. Group IDs are a hash of the grouping key and the
  sorted member alert IDs; the lead alert is the most severe, then earliest,
  then lowest alert ID.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Iterable

from cmon.models import Alert, Category, Severity
from cmon.similarity import condition_tokens, jaccard

GroupKey = tuple[str, str, Category]


@dataclass(frozen=True)
class GroupingConfig:
    """Tunable grouping parameters."""

    window: timedelta = timedelta(minutes=5)
    similarity_threshold: float = 0.6

    def __post_init__(self) -> None:
        if self.window <= timedelta(0):
            raise ValueError("window must be positive")
        if not 0.0 < self.similarity_threshold <= 1.0:
            raise ValueError("similarity_threshold must be in (0, 1]")


@dataclass(frozen=True)
class AlertGroup:
    """A set of alerts describing one condition on one resource in one country."""

    group_id: str
    country: str
    resource_id: str
    category: Category
    lead_alert: Alert
    alerts: tuple[Alert, ...]

    @property
    def alert_ids(self) -> tuple[str, ...]:
        return tuple(a.alert_id for a in self.alerts)

    @property
    def count(self) -> int:
        return len(self.alerts)

    @property
    def first_seen(self) -> datetime:
        return self.alerts[0].timestamp

    @property
    def last_seen(self) -> datetime:
        return self.alerts[-1].timestamp

    @property
    def max_severity(self) -> Severity:
        return max(a.severity for a in self.alerts)

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(sorted({a.source for a in self.alerts}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "group_id": self.group_id,
            "country": self.country,
            "resource_id": self.resource_id,
            "category": self.category.value,
            "count": self.count,
            "lead_alert_id": self.lead_alert.alert_id,
            "lead_title": self.lead_alert.title,
            "max_severity": self.max_severity.name.lower(),
            "first_seen": self.first_seen.isoformat(),
            "last_seen": self.last_seen.isoformat(),
            "sources": list(self.sources),
            "alert_ids": list(self.alert_ids),
        }


@dataclass
class _OpenGroup:
    anchor: Alert
    anchor_tokens: frozenset[str]
    members: list[Alert] = field(default_factory=list)


def _sort_key(alert: Alert) -> tuple[datetime, str]:
    return (alert.timestamp, alert.alert_id)


def _lead_key(alert: Alert) -> tuple[int, datetime, str]:
    return (-int(alert.severity), alert.timestamp, alert.alert_id)


def _group_id(key: GroupKey, alert_ids: Iterable[str]) -> str:
    country, resource_id, category = key
    payload = "\x1f".join([country, resource_id, category.value, *sorted(alert_ids)])
    return "grp-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def group_alerts(alerts: Iterable[Alert], config: GroupingConfig | None = None) -> list[AlertGroup]:
    """Group duplicate alerts.

    Every input alert appears in exactly one returned group. Raises
    ``ValueError`` if two input alerts share an ``alert_id``, because the
    evidence trail would otherwise be ambiguous.

    Groups are returned ordered by ``(first_seen, group_id)``.
    """
    config = config or GroupingConfig()
    ordered = sorted(alerts, key=_sort_key)

    seen: set[str] = set()
    for alert in ordered:
        if alert.alert_id in seen:
            raise ValueError(f"duplicate alert_id in input: {alert.alert_id!r}")
        seen.add(alert.alert_id)

    by_key: dict[GroupKey, list[_OpenGroup]] = {}
    for alert in ordered:
        key: GroupKey = (alert.country, alert.resource_id, alert.category)
        tokens = condition_tokens(alert.title, alert.resource_id)
        candidates = by_key.setdefault(key, [])

        best: _OpenGroup | None = None
        best_rank: tuple[float, datetime, str] | None = None
        for group in candidates:
            if alert.timestamp - group.anchor.timestamp > config.window:
                continue
            score = jaccard(tokens, group.anchor_tokens)
            if score < config.similarity_threshold:
                continue
            # highest similarity wins; ties go to the earliest, then lowest-ID anchor
            rank = (-score, group.anchor.timestamp, group.anchor.alert_id)
            if best_rank is None or rank < best_rank:
                best, best_rank = group, rank

        if best is None:
            best = _OpenGroup(anchor=alert, anchor_tokens=tokens)
            candidates.append(best)
        best.members.append(alert)

    result: list[AlertGroup] = []
    for key, groups in by_key.items():
        for group in groups:
            members = tuple(sorted(group.members, key=_sort_key))
            result.append(
                AlertGroup(
                    group_id=_group_id(key, (a.alert_id for a in members)),
                    country=key[0],
                    resource_id=key[1],
                    category=key[2],
                    lead_alert=min(members, key=_lead_key),
                    alerts=members,
                )
            )
    result.sort(key=lambda g: (g.first_seen, g.group_id))
    return result
