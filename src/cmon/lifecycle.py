"""Problem episodes and recovery evidence at an explicit ``as_of`` (interface I-7).

An episode is one condition on one resource over time. Problem groups of one
``(country, resource, category)`` key with the same condition chain into an
episode while the next group starts at most ``episode_gap`` (30 min) after the
episode's last event. Problem alerts and linked recovery alerts are replayed
in ``(timestamp, alert_id)`` order through the state machine of architecture
section 3.3::

    DETECTED -> ONGOING -> RECOVERY_DETECTED -> RECOVERY_VALIDATED
                   ^               |
                   +---- problem recurs (flap count + 1)

A reported recovery is only *validated* at ``as_of`` when all of V1-V5 hold
(BA-05, QA-D-02 to QA-D-05; requirement R1.17). Each failed check becomes a
blocker naming the source and the time:

* V1 quiet period over (policy from ``ReferenceData.resolve_policy``);
* V2 every problem source still reporting: coverage after the recovery, at
  least one report after it, and a report within ``silence_factor`` x its
  expected interval of ``as_of``. Silence never counts as recovery, and the
  recovery alert itself is never liveness;
* V3 every problem source cleared (a recovery alert after the last problem,
  or a healthy check), or registered as stateless;
* V4 no unhealthy check (``healthy=False``) on the resource after the recovery;
* V5 a confirming source when the policy requires one.

Only data at or before ``as_of`` is used; later heartbeats are ignored.
Pure and deterministic; no network, no model.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import TYPE_CHECKING, Any, Iterable, Sequence

from cmon.classify import same_condition
from cmon.grouping import AlertGroup, GroupingConfig
from cmon.labels import Label, Statement
from cmon.models import Alert, Category, Heartbeat, Severity, SourceState

if TYPE_CHECKING:  # interface I-4, provided by cmon.reference
    from cmon.reference import EffectivePolicy, ReferenceData


class EpisodeState(str, Enum):
    DETECTED = "DETECTED"
    ONGOING = "ONGOING"
    RECOVERY_DETECTED = "RECOVERY_DETECTED"
    RECOVERY_VALIDATED = "RECOVERY_VALIDATED"

    @property
    def operator_text(self) -> str:
        return STATE_TEXT[self]


# Operator wording (R1.21, BA-20). No state is called "closed" or "resolved".
STATE_TEXT = {
    EpisodeState.DETECTED: "Problem detected",
    EpisodeState.ONGOING: "Problem ongoing",
    EpisodeState.RECOVERY_DETECTED: "Recovery reported, not yet confirmed",
    EpisodeState.RECOVERY_VALIDATED: "Recovery confirmed by evidence",
}


@dataclass(frozen=True)
class LifecycleConfig:
    episode_gap: timedelta = timedelta(minutes=30)
    silence_factor: int = 2
    flap_threshold_cycles: int = 3
    flap_window: timedelta = timedelta(minutes=60)
    similarity_threshold: float = GroupingConfig.similarity_threshold

    def __post_init__(self) -> None:
        if self.episode_gap <= timedelta(0) or self.flap_window <= timedelta(0):
            raise ValueError("episode_gap and flap_window must be positive")
        for name in ("silence_factor", "flap_threshold_cycles"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise ValueError(f"{name} must be a positive integer")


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
    problem_group_ids: tuple[str, ...]
    recovery_group_ids: tuple[str, ...]
    problem_sources: tuple[str, ...]
    first_problem_at: datetime
    last_problem_at: datetime
    last_event_at: datetime
    max_severity: Severity
    state: EpisodeState
    transitions: tuple[Transition, ...]
    recovery_at: datetime | None
    recovery_alert_ids: tuple[str, ...]
    flap_count: int
    flapping: bool
    policy: "EffectivePolicy"
    validated_at: datetime | None
    blockers: tuple[Statement, ...]
    unhealthy_checks: tuple[Statement, ...]
    uncleared_sources: tuple[str, ...]
    # Recovery alert IDs and heartbeat references that cleared or confirmed it (R1.21).
    evidence_refs: tuple[str, ...] = ()
    # The count behind ``flapping`` (R1.20): recoveries in [as_of - flap_window, as_of] over the episodes of
    # this key and condition. Not serialised (to_dict unchanged); read by the noise module.
    flap_cycles: int = 0
    flap_rule: tuple[int, timedelta] = (3, timedelta(minutes=60))  # (cycles needed, window) used for flapping

    @property
    def display_state(self) -> str:
        """Operator text; validated recovery names its evidence; flapping always says so (R1.20, R1.21)."""
        text = self.state.operator_text
        if self.state is EpisodeState.RECOVERY_VALIDATED and self.evidence_refs:
            text += ": " + ", ".join(self.evidence_refs)
        return text + (" (flapping)" if self.flapping else "")

    def to_dict(self) -> dict[str, Any]:
        iso = lambda t: t.isoformat() if t else None
        return {
            "episode_id": self.episode_id, "country": self.country, "resource_id": self.resource_id,
            "category": self.category.value, "condition_id": self.condition_id,
            "problem_group_ids": list(self.problem_group_ids), "recovery_group_ids": list(self.recovery_group_ids),
            "problem_sources": list(self.problem_sources), "first_problem_at": iso(self.first_problem_at),
            "last_problem_at": iso(self.last_problem_at), "last_event_at": iso(self.last_event_at),
            "max_severity": self.max_severity.name, "state": self.state.value, "display_state": self.display_state,
            "transitions": [{"at": iso(t.at), "to_state": t.to_state.value, "cause": t.cause, "alert_id": t.alert_id}
                            for t in self.transitions],
            "recovery_at": iso(self.recovery_at), "recovery_alert_ids": list(self.recovery_alert_ids),
            "flap_count": self.flap_count, "flapping": self.flapping,
            "policy_refs": list(getattr(self.policy, "policy_refs", ())),
            "validated_at": iso(self.validated_at),
            "blockers": [s.to_dict() for s in self.blockers],
            "unhealthy_checks": [s.to_dict() for s in self.unhealthy_checks],
            "uncleared_sources": list(self.uncleared_sources),
            "evidence_refs": list(self.evidence_refs),
        }


def heartbeat_ref(hb: Heartbeat) -> str:
    return f"heartbeat {hb.source} on {hb.resource_id} at {hb.timestamp:%Y-%m-%d %H:%M:%S} UTC"


def _hms(t: datetime, as_of: datetime | None = None) -> str:
    """UTC time for operator text; the date is left out when it is the as_of date."""
    t = t.astimezone(timezone.utc)
    if as_of is not None and t.date() == as_of.astimezone(timezone.utc).date():
        return f"{t:%H:%M:%S} UTC"
    return f"{t.astimezone(timezone.utc):%Y-%m-%dT%H:%M:%S}Z"  # another date: full ISO, UTC (O-10)


def _interval_text(td: timedelta) -> str:
    secs = int(td.total_seconds())
    return f"{secs // 60} min" if secs % 60 == 0 else f"{secs} s"


def _episode_id(country: str, resource_id: str, category: Category, group_ids: Iterable[str]) -> str:
    payload = "\x1f".join([country, resource_id, category.value, *sorted(group_ids)])
    return "EP-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


@dataclass
class _Chain:
    groups: list[AlertGroup]
    recoveries: list[AlertGroup]

    @property
    def anchor(self):
        return self.groups[0].anchor

    def last_event_at(self) -> datetime:
        times = [g.problem_last_seen for g in self.groups] + [r.last_seen for r in self.recoveries]
        return max(times)


def _one_country(groups: Sequence[AlertGroup], heartbeats: Sequence[Heartbeat]) -> str | None:
    countries = {g.country for g in groups} | {h.country for h in heartbeats}
    if len(countries) > 1:
        raise ValueError(f"build_episodes takes one country at a time, got {', '.join(sorted(countries))}")
    return next(iter(countries), None)


def build_episodes(groups: Iterable[AlertGroup], heartbeats: Iterable[Heartbeat], reference: "ReferenceData",
                   as_of: datetime, config: LifecycleConfig | None = None) -> list[Episode]:
    """Episodes for one country at ``as_of``. Raises ``ValueError`` for mixed
    countries, a naive ``as_of``, or an ``as_of`` earlier than the latest alert."""
    cfg = config or LifecycleConfig()
    groups = list(groups)
    heartbeats = list(heartbeats)
    _one_country(groups, heartbeats)
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    latest = max((g.last_seen for g in groups), default=None)
    if latest is not None and as_of < latest:
        raise ValueError(f"as_of {as_of.isoformat()} is earlier than the latest alert ({latest.isoformat()})")
    heartbeats = [h for h in heartbeats if h.timestamp <= as_of]
    all_alerts = [a for g in groups for a in g.alerts]

    problems = sorted((g for g in groups if not g.is_recovery), key=lambda g: (g.problem_first_seen, g.group_id))
    recov_by_problem: dict[str, list[AlertGroup]] = {}
    for g in groups:
        if g.is_recovery and g.linked_group_id:
            recov_by_problem.setdefault(g.linked_group_id, []).append(g)

    chains: dict[tuple, list[_Chain]] = {}
    for g in problems:
        key = (g.country, g.resource_id, g.category)
        best, best_rank = None, None
        for ch in chains.get(key, []):
            if not same_condition(g.anchor, ch.anchor, cfg.similarity_threshold)[0]:
                continue
            if g.problem_first_seen - ch.last_event_at() > cfg.episode_gap:
                continue
            rank = (-ch.last_event_at().timestamp(), ch.groups[0].group_id)
            if best_rank is None or rank < best_rank:
                best, best_rank = ch, rank
        if best is None:
            best = _Chain([], [])
            chains.setdefault(key, []).append(best)
        best.groups.append(g)
        best.recoveries.extend(recov_by_problem.get(g.group_id, []))

    drafts = [_replay(ch) for key_chains in chains.values() for ch in key_chains]
    # O1: _finish only ever looks at drafts on its own (country, resource, category) key and at heartbeats
    # and alerts on its own resource, so hand it those slices (same order) instead of scanning everything
    # for every episode. Output is unchanged.
    drafts_by_key: dict[tuple, list] = {}
    for d in drafts:
        o = d[0].groups[0]
        drafts_by_key.setdefault((o.country, o.resource_id, o.category), []).append(d)
    beats_by_rid: dict[str, list[Heartbeat]] = {}
    for h in heartbeats:
        beats_by_rid.setdefault(h.resource_id, []).append(h)
    alerts_by_rid: dict[str, list[Alert]] = {}
    for a in all_alerts:
        alerts_by_rid.setdefault(a.resource_id, []).append(a)
    episodes = []
    for ch, rep in drafts:
        g0 = ch.groups[0]
        episodes.append(_finish(ch, rep, drafts_by_key[(g0.country, g0.resource_id, g0.category)],
                                beats_by_rid.get(g0.resource_id, []), alerts_by_rid.get(g0.resource_id, []),
                                reference, as_of, cfg))
    episodes.sort(key=lambda e: (e.first_problem_at, e.episode_id))
    return episodes


@dataclass
class _Replay:
    state: EpisodeState
    transitions: list[Transition]
    flap_count: int
    cycle_recoveries: list[datetime]   # time of each transition into RECOVERY_DETECTED
    recovery_at: datetime | None
    recovery_alert: Alert | None


def _replay(ch: _Chain) -> tuple[_Chain, _Replay]:
    events = sorted([(a, True) for g in ch.groups for a in g.alerts]
                    + [(a, False) for r in ch.recoveries for a in r.alerts],
                    key=lambda e: (e[0].timestamp, e[0].alert_id))
    state, transitions, flaps, cycles = None, [], 0, []
    recovery_at, recovery_alert, last_sev = None, None, None
    for alert, is_problem in events:
        if is_problem:
            if state is None:
                state = EpisodeState.DETECTED
                transitions.append(Transition(alert.timestamp, state, "first problem alert", alert.alert_id))
            elif state is EpisodeState.DETECTED:
                state = EpisodeState.ONGOING
                transitions.append(Transition(alert.timestamp, state, "further problem alert", alert.alert_id))
            elif state is EpisodeState.ONGOING:
                if alert.severity != last_sev:
                    transitions.append(Transition(alert.timestamp, state, f"severity changed to {alert.severity.name}",
                                                  alert.alert_id))
            else:
                state, flaps = EpisodeState.ONGOING, flaps + 1
                transitions.append(Transition(alert.timestamp, state, "problem recurred after recovery (flap)",
                                              alert.alert_id))
            last_sev = alert.severity
            recovery_at, recovery_alert = None, None
        elif state in (EpisodeState.DETECTED, EpisodeState.ONGOING):
            state = EpisodeState.RECOVERY_DETECTED
            recovery_at, recovery_alert = alert.timestamp, alert
            cycles.append(alert.timestamp)
            transitions.append(Transition(alert.timestamp, state, f"recovery alert from {alert.source}", alert.alert_id))
    return ch, _Replay(state, transitions, flaps, cycles, recovery_at, recovery_alert)


def _finish(ch: _Chain, rep: _Replay, drafts, heartbeats: list[Heartbeat], all_alerts: list[Alert],
            reference: "ReferenceData", as_of: datetime, cfg: LifecycleConfig) -> Episode:
    first = ch.groups[0]
    country, rid, category = first.country, first.resource_id, first.category
    problem_alerts = sorted((a for g in ch.groups for a in g.alerts), key=lambda a: (a.timestamp, a.alert_id))
    recovery_alerts = sorted((a for r in ch.recoveries for a in r.alerts), key=lambda a: (a.timestamp, a.alert_id))
    members = {a.alert_id for a in problem_alerts} | {a.alert_id for a in recovery_alerts}
    sources = tuple(sorted({a.source for a in problem_alerts}))
    last_problem_at = problem_alerts[-1].timestamp
    max_sev = max(a.severity for a in problem_alerts)
    condition_id = ch.anchor.condition_id if ch.anchor else None
    policy = reference.resolve_policy(rid, condition_id, max_sev)

    # Flapping: cycles whose recovery falls in the window, over all episodes of the same key and condition.
    window_start = as_of - cfg.flap_window
    cycles = 0
    for other, orep in drafts:
        o = other.groups[0]
        if (o.country, o.resource_id, o.category) != (country, rid, category):
            continue
        if other is not ch and not same_condition(other.anchor, ch.anchor, cfg.similarity_threshold)[0]:
            continue
        cycles += sum(1 for t in orep.cycle_recoveries if window_start <= t <= as_of)
    flapping = cycles >= cfg.flap_threshold_cycles

    blockers: list[Statement] = []
    unhealthy: list[Statement] = []
    uncleared: list[str] = []
    evidence: list[str] = []
    state, validated_at = rep.state, None
    transitions = list(rep.transitions)
    if state is EpisodeState.RECOVERY_DETECTED:
        r_at = rep.recovery_at
        quiet_end = r_at + policy.quiet_period
        refs = tuple(policy.policy_refs)
        # V1 quiet period
        if as_of < quiet_end:
            blockers.append(Statement(Label.UNKNOWN, f"Quiet period not over: runs until {_hms(quiet_end, as_of)} "
                                      f"({_interval_text(policy.quiet_period)} after the recovery at {_hms(r_at, as_of)})",
                                      refs, "M6"))
        on_r = [h for h in heartbeats if h.resource_id == rid]
        for s in sources:
            info = reference.source(s)
            interval = getattr(info, "expected_reporting_interval", None) if info else None
            # V2 monitoring availability
            if interval is None:
                blockers.append(Statement(Label.UNKNOWN, f"Monitoring availability UNKNOWN for {s}: "
                                          "no expected reporting interval in the source registry", (s,), "M6"))
            else:
                g = cfg.silence_factor * interval
                reports = sorted({h.timestamp for h in on_r if h.source == s and h.healthy is not False}
                                 | {a.timestamp for a in all_alerts if a.source == s and a.resource_id == rid
                                    and a.timestamp <= as_of and a.alert_id not in members})
                end = min(quiet_end, as_of)
                points = [r_at] + [t for t in reports if r_at < t <= end] + [end]
                covered = all(b - a <= g for a, b in zip(points, points[1:]))
                after = any(r_at < t <= as_of for t in reports)
                last = max((t for t in reports if t <= as_of), default=None)
                current = last is not None and last >= as_of - g
                if not (covered and after and current):
                    # VD-F1 (Abd, R1.17 V2): the wording names the last liveness report: a healthy heartbeat
                    # or any non-recovery alert from this source on this resource, the episode's own problem
                    # alerts included. The blocker logic above is unchanged.
                    recovery_ids = {a.alert_id for a in recovery_alerts}
                    seen = [t for t in reports if t <= as_of] + [
                        a.timestamp for a in all_alerts
                        if a.source == s and a.resource_id == rid and a.timestamp <= as_of
                        and a.alert_id not in recovery_ids
                        and (a.alert_id in members or a.state in (None, SourceState.PROBLEM))]
                    shown = max(seen, default=None)
                    since = _hms(shown, as_of) if shown else "no report on record"
                    blockers.append(Statement(Label.UNKNOWN, f"{s} not reporting since {since} "
                                              f"(expected every {_interval_text(interval)})", (s,), "M6"))
            # V3 clearing
            by_alert = [a.alert_id for a in recovery_alerts if a.source == s and a.timestamp > last_problem_at]
            by_check = sorted((h for h in on_r if h.source == s and h.healthy is True and r_at < h.timestamp <= as_of),
                              key=lambda h: h.timestamp)
            if by_alert:
                evidence.append(by_alert[0])
            elif by_check:
                evidence.append(heartbeat_ref(by_check[0]))
            elif getattr(info, "stateless", False):
                evidence.append(f"{s} registered stateless")
            else:
                uncleared.append(s)
                blockers.append(Statement(Label.UNKNOWN, f"{s} reported the problem and has not cleared it "
                                          f"(no recovery or healthy check from {s} after {_hms(last_problem_at, as_of)})",
                                          (s,), "M6"))
        # V4 no unhealthy check
        for h in sorted((h for h in on_r if h.healthy is False and r_at < h.timestamp <= as_of),
                        key=lambda h: (h.timestamp, h.source)):
            st = Statement(Label.OBSERVED, f"Unhealthy check from {h.source} at {_hms(h.timestamp, as_of)} "
                           "after the recovery", (heartbeat_ref(h),), "V4")
            unhealthy.append(st)
            blockers.append(Statement(Label.UNKNOWN, f"Unhealthy check from {h.source} at {_hms(h.timestamp, as_of)} "
                                      "after the recovery", (heartbeat_ref(h),), "M6"))
        # V5 confirmation
        confirmed_at = None
        if policy.confirmation_required:
            first_src = rep.recovery_alert.source
            times = [a.timestamp for a in recovery_alerts if a.source != first_src and a.timestamp >= r_at]
            times += [h.timestamp for h in on_r if h.healthy is True and h.source != first_src
                      and r_at <= h.timestamp <= as_of
                      and ((h.condition_id is not None and h.condition_id == condition_id)
                           or (h.condition_id is None and policy.generic_check_confirms))]
            confirmed_at = min(times, default=None)
            confirming = sorted([(a.timestamp, a.alert_id) for a in recovery_alerts
                                 if a.source != first_src and a.timestamp >= r_at]
                                + [(h.timestamp, heartbeat_ref(h)) for h in on_r if h.healthy is True
                                   and h.source != first_src and r_at <= h.timestamp <= as_of
                                   and ((h.condition_id is not None and h.condition_id == condition_id)
                                        or (h.condition_id is None and policy.generic_check_confirms))])
            if confirming and confirming[0][1] not in evidence:
                evidence.append(confirming[0][1])
            if confirmed_at is None:
                blockers.append(Statement(Label.UNKNOWN, "Confirmation required by policy: no recovery or healthy "
                                          f"check from a source other than {first_src} since {_hms(r_at, as_of)}",
                                          refs, "M6"))
        if not blockers:
            state = EpisodeState.RECOVERY_VALIDATED
            validated_at = max(quiet_end, confirmed_at) if confirmed_at else quiet_end
            transitions.append(Transition(validated_at, state, "recovery confirmed by evidence: quiet period, monitoring "
                                          "availability, clearing" + (" and confirmation" if confirmed_at else ""),
                                          None))

    return Episode(
        episode_id=_episode_id(country, rid, category, (g.group_id for g in ch.groups)),
        country=country, resource_id=rid, category=category, condition_id=condition_id,
        problem_group_ids=tuple(sorted(g.group_id for g in ch.groups)),
        recovery_group_ids=tuple(sorted(r.group_id for r in ch.recoveries)),
        problem_sources=sources, first_problem_at=problem_alerts[0].timestamp, last_problem_at=last_problem_at,
        last_event_at=max([last_problem_at] + [a.timestamp for a in recovery_alerts]),
        max_severity=max_sev, state=state, transitions=tuple(transitions),
        recovery_at=rep.recovery_at, recovery_alert_ids=tuple(a.alert_id for a in recovery_alerts),
        flap_count=rep.flap_count, flapping=flapping, policy=policy, validated_at=validated_at,
        blockers=tuple(blockers), unhealthy_checks=tuple(unhealthy), uncleared_sources=tuple(uncleared),
        evidence_refs=tuple(evidence) if state is EpisodeState.RECOVERY_VALIDATED else (),
        flap_cycles=cycles, flap_rule=(cfg.flap_threshold_cycles, cfg.flap_window),
    )
