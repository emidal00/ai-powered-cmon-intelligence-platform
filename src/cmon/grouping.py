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

Recovery alerts (interface I-6, BA-07 REC-8): every alert is first classified
(``cmon.classify``) with its country's vocabulary, or BASE. PROBLEM and
UNCLASSIFIED alerts are grouped exactly as above, so problem groups and their
IDs do not depend on recoveries. RECOVERY alerts never join a problem group.
Each one goes into a *recovery group*:

1. A recovery R links to the problem group P on the same key with
   ``P.problem_first_seen <= R.ts``, ``R.ts - P.problem_last_seen <= recovery_link_horizon``
   and the same condition as P's anchor (``classify.same_condition``). The latest
   ``problem_last_seen`` wins, then the higher score, then the lower anchor ID.
   Problem groups are taken as formed from the whole input. Only when no problem group
   matches, a source-reported recovery may link by opposite state words
   (``classify.same_condition_antonym``, D-8: down/up, unreachable/reachable, timeout/OK).
2. R joins the recovery group already linked to the same P. An unlinked R joins
   an unlinked recovery group on the same key with the same condition whose
   first recovery is within ``window``; otherwise it starts a recovery group.
3. Recovery group IDs use a separate hash domain ("recovery-group").

Every input alert ID is in exactly one group.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Iterable, Mapping

from cmon.classify import Classification, EventType, classify, same_condition, same_condition_antonym
from cmon.models import Alert, Category, Severity
from cmon.similarity import condition_tokens, identifiers_differ, jaccard
from cmon.vocabulary import BASE_VOCABULARY, Vocabulary

if TYPE_CHECKING:  # interface I-4, provided by cmon.reference
    from cmon.reference import ReferenceData

GroupKey = tuple[str, str, Category]


@dataclass(frozen=True)
class GroupingConfig:
    """Tunable grouping parameters."""

    window: timedelta = timedelta(minutes=5)
    similarity_threshold: float = 0.6
    recovery_link_horizon: timedelta = timedelta(hours=24)

    def __post_init__(self) -> None:
        if self.window <= timedelta(0):
            raise ValueError("window must be positive")
        if self.recovery_link_horizon <= timedelta(0):
            raise ValueError("recovery_link_horizon must be positive")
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
    kind: str = "problem"                              # "problem" | "recovery"
    classifications: tuple[Classification, ...] = ()   # aligned with ``alerts``
    linked_group_id: str | None = None                 # recovery groups: the problem group they recover
    link_basis: str | None = None                      # "condition" | "tokens" | "key_only" | "antonym" | None

    @property
    def is_recovery(self) -> bool:
        return self.kind == "recovery"

    @property
    def anchor(self) -> Classification | None:
        return self.classifications[0] if self.classifications else None

    @property
    def condition_id(self) -> str | None:
        return self.anchor.condition_id if self.anchor else None

    @property
    def condition_class(self) -> str:
        return self.anchor.condition_class if self.anchor else "unknown"

    @property
    def has_unclassified(self) -> bool:
        return any(c.event_type is EventType.UNCLASSIFIED for c in self.classifications)

    @property
    def unclassified_alert_ids(self) -> tuple[str, ...]:
        return tuple(c.alert_id for c in self.classifications if c.event_type is EventType.UNCLASSIFIED)

    @property
    def problem_alerts(self) -> tuple[Alert, ...]:
        """Alerts that count for duplicates, severity and corroboration (R1.5)."""
        return () if self.is_recovery else self.alerts

    @property
    def recovery_alerts(self) -> tuple[Alert, ...]:
        return self.alerts if self.is_recovery else ()

    @property
    def problem_first_seen(self) -> datetime | None:
        return self.alerts[0].timestamp if not self.is_recovery else None

    @property
    def problem_last_seen(self) -> datetime | None:
        return self.alerts[-1].timestamp if not self.is_recovery else None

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
            "kind": self.kind,
            "problem_count": len(self.problem_alerts),
            "recovery_count": len(self.recovery_alerts),
            "linked_group_id": self.linked_group_id,
            "link_basis": self.link_basis,
            "condition_id": self.condition_id,
            "unclassified_alert_ids": list(self.unclassified_alert_ids),
        }


@dataclass
class _OpenGroup:
    anchor: Alert
    anchor_tokens: frozenset[str]
    anchor_ids: frozenset[str] = frozenset()  # B-7 identifier tokens of the anchor title
    members: list[Alert] = field(default_factory=list)


@dataclass
class _OpenRecovery:
    key: GroupKey
    anchor: Classification
    first_ts: datetime
    linked: AlertGroup | None
    link_basis: str | None
    members: list[Alert] = field(default_factory=list)


def _sort_key(alert: Alert) -> tuple[datetime, str]:
    return (alert.timestamp, alert.alert_id)


def _lead_key(alert: Alert) -> tuple[int, datetime, str]:
    return (-int(alert.severity), alert.timestamp, alert.alert_id)


def _group_id(key: GroupKey, alert_ids: Iterable[str]) -> str:
    country, resource_id, category = key
    payload = "\x1f".join([country, resource_id, category.value, *sorted(alert_ids)])
    return "grp-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _recovery_group_id(key: GroupKey, alert_ids: Iterable[str]) -> str:
    country, resource_id, category = key
    payload = "\x1f".join(["recovery-group", country, resource_id, category.value, *sorted(alert_ids)])
    return "grp-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def vocabulary_for(alert: Alert, reference: "Mapping[str, ReferenceData] | None") -> Vocabulary:
    """The alert's own country's vocabulary for its resource, or BASE (R10.2)."""
    if reference and alert.country in reference:
        return reference[alert.country].vocabulary_for(alert.resource_id)
    return BASE_VOCABULARY


def group_alerts(alerts: Iterable[Alert], config: GroupingConfig | None = None,
                 reference: "Mapping[str, ReferenceData] | None" = None) -> list[AlertGroup]:
    """Group duplicate alerts, and place recovery alerts in recovery groups.

    Every input alert appears in exactly one returned group. Raises
    ``ValueError`` if two input alerts share an ``alert_id``, because the
    evidence trail would otherwise be ambiguous.

    ``reference`` maps country -> ReferenceData; an alert is read only with
    its own country's vocabulary. Without it, BASE is used and problem groups
    equal PR #1's.

    Groups are returned ordered by ``(first_seen, group_id)``.
    """
    config = config or GroupingConfig()
    ordered = sorted(alerts, key=_sort_key)

    seen: set[str] = set()
    for alert in ordered:
        if alert.alert_id in seen:
            raise ValueError(f"duplicate alert_id in input: {alert.alert_id!r}")
        seen.add(alert.alert_id)

    vocabs = {a.alert_id: vocabulary_for(a, reference) for a in ordered}
    cls = {a.alert_id: classify(a, vocabs[a.alert_id]) for a in ordered}

    by_key: dict[GroupKey, list[_OpenGroup]] = {}
    # O2: alerts arrive in time order and groups are opened in anchor order, so the groups whose anchor is
    # outside the window form a prefix of each key's list that stays expired; skip it instead of rescanning.
    live_from: dict[GroupKey, int] = {}
    for alert in ordered:
        if cls[alert.alert_id].event_type is EventType.RECOVERY:
            continue
        key: GroupKey = (alert.country, alert.resource_id, alert.category)
        vocab = vocabs[alert.alert_id]
        tokens = condition_tokens(alert.title, alert.resource_id, None if vocab is BASE_VOCABULARY else vocab)
        idents = cls[alert.alert_id].identifiers
        candidates = by_key.setdefault(key, [])
        start = live_from.get(key, 0)
        while start < len(candidates) and alert.timestamp - candidates[start].anchor.timestamp > config.window:
            start += 1
        live_from[key] = start

        best: _OpenGroup | None = None
        best_rank: tuple[float, datetime, str] | None = None
        for group in candidates[start:]:
            if identifiers_differ(idents, group.anchor_ids):  # B-7: different port or path, different fault
                continue
            score = jaccard(tokens, group.anchor_tokens)
            if score < config.similarity_threshold:
                continue
            # highest similarity wins; ties go to the earliest, then lowest-ID anchor
            rank = (-score, group.anchor.timestamp, group.anchor.alert_id)
            if best_rank is None or rank < best_rank:
                best, best_rank = group, rank

        if best is None:
            best = _OpenGroup(anchor=alert, anchor_tokens=tokens, anchor_ids=idents)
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
                    classifications=tuple(cls[a.alert_id] for a in members),
                )
            )
    result.extend(_recovery_groups(ordered, cls, result, config))
    result.sort(key=lambda g: (g.first_seen, g.group_id))
    return result


def _recovery_groups(ordered: list[Alert], cls: dict[str, Classification], problems: list[AlertGroup],
                     config: GroupingConfig) -> list[AlertGroup]:
    by_key: dict[GroupKey, list[AlertGroup]] = {}
    for g in problems:
        by_key.setdefault((g.country, g.resource_id, g.category), []).append(g)
    # O2: each key's problems ordered by last problem time; recoveries arrive in time order, so those whose
    # last problem is beyond the link horizon form a prefix that stays expired. The best-match rank is a
    # total order (it ends in the unique alert ID), so the scan order does not change which problem wins.
    for lst in by_key.values():
        lst.sort(key=lambda g: (g.problem_last_seen, g.group_id))
    live_p: dict[GroupKey, int] = {}
    live_u: dict[GroupKey, int] = {}
    linked: dict[str, _OpenRecovery] = {}
    unlinked: dict[GroupKey, list[_OpenRecovery]] = {}
    opened: list[_OpenRecovery] = []
    for alert in ordered:
        c = cls[alert.alert_id]
        if c.event_type is not EventType.RECOVERY:
            continue
        key: GroupKey = (alert.country, alert.resource_id, alert.category)
        best, best_rank, best_basis = None, None, None
        plist = by_key.get(key, [])
        i = live_p.get(key, 0)
        while i < len(plist) and alert.timestamp - plist[i].problem_last_seen > config.recovery_link_horizon:
            i += 1
        live_p[key] = i
        plist = plist[i:]
        for p in plist:
            if not (p.problem_first_seen <= alert.timestamp
                    and alert.timestamp - p.problem_last_seen <= config.recovery_link_horizon):
                continue
            ok, score, basis = same_condition(c, p.anchor, config.similarity_threshold)
            if not ok:
                continue
            rank = (-p.problem_last_seen.timestamp(), -score, p.alerts[0].alert_id)
            if best_rank is None or rank < best_rank:
                best, best_rank, best_basis = p, rank, basis
        if best is None:  # D-8: only when no problem matched as before, so existing links never change
            for p in plist:
                if not (p.problem_first_seen <= alert.timestamp
                        and alert.timestamp - p.problem_last_seen <= config.recovery_link_horizon):
                    continue
                ok, score, basis = same_condition_antonym(c, p.anchor, config.similarity_threshold)
                if not ok:
                    continue
                rank = (-p.problem_last_seen.timestamp(), -score, p.alerts[0].alert_id)
                if best_rank is None or rank < best_rank:
                    best, best_rank, best_basis = p, rank, basis
        if best is not None:
            rec = linked.get(best.group_id)
            if rec is None:
                rec = linked[best.group_id] = _OpenRecovery(key, c, alert.timestamp, best, best_basis)
                opened.append(rec)
        else:
            rec = None
            ulist = unlinked.get(key, [])
            j = live_u.get(key, 0)
            while j < len(ulist) and alert.timestamp - ulist[j].first_ts > config.window:
                j += 1
            live_u[key] = j
            for r in ulist[j:]:
                if (alert.timestamp - r.first_ts <= config.window
                        and same_condition(c, r.anchor, config.similarity_threshold)[0]):
                    rec = r
                    break
            if rec is None:
                rec = _OpenRecovery(key, c, alert.timestamp, None, None)
                unlinked.setdefault(key, []).append(rec)
                opened.append(rec)
        rec.members.append(alert)

    out = []
    for r in opened:
        members = tuple(sorted(r.members, key=_sort_key))
        out.append(AlertGroup(
            group_id=_recovery_group_id(r.key, (a.alert_id for a in members)),
            country=r.key[0], resource_id=r.key[1], category=r.key[2],
            lead_alert=min(members, key=_lead_key), alerts=members, kind="recovery",
            classifications=tuple(cls[a.alert_id] for a in members),
            linked_group_id=r.linked.group_id if r.linked else None, link_basis=r.link_basis,
        ))
    return out
