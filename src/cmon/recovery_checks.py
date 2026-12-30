"""SD-3 recovered-CRITICAL checklist K0-K6 (sprint plan 9.6.2 as amended by 9.7.5; requirements R14).

Pure rules over values the assessment already computed: lifecycle episodes, effective
criticality, the customer-impact status, conflict signals, missing-information items
with the components they concern, and the resolved ``mandatory_call`` flags. No clock,
no network, no scenario names. Each check gives PASS, FAIL or UNKNOWN; across several
items FAIL beats UNKNOWN beats PASS (R14.3, W6d-Q8). Every missing input gives UNKNOWN,
which keeps CALL (Owner, SD-3: "If evidence is insufficient, retain the
administrator-call recommendation").
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping, Sequence

from cmon.labels import Label, Statement
from cmon.models import Severity

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"
_ORDER = {FAIL: 0, UNKNOWN: 1, PASS: 2}

FACTORS = {
    "K0": "confirmed recovery",
    "K1": "application criticality",
    "K2": "duration",
    "K3": "recurrence",
    "K4": "customer impact",
    "K5": "residual risk",
    "K6": "mandatory escalation policy",
}
CHECK_CODES = tuple(FACTORS)

_OPEN_STATES = ("DETECTED", "ONGOING", "RECOVERY_DETECTED")
_STATE_TEXT = {"DETECTED": "problem detected", "ONGOING": "problem ongoing",
               "RECOVERY_DETECTED": "recovery reported, not yet confirmed",
               "RECOVERY_VALIDATED": "recovery confirmed by evidence"}
_AVAILABILITY_PREFIX = "Monitoring availability UNKNOWN"
K5_FAIL_MISSING = ("M2", "M3")
K5_UNKNOWN_MISSING = ("M1", "M1s", "M5", "M11")
RULE_1R = "Rule 1R"


@dataclass(frozen=True)
class Check:
    code: str  # K0..K6
    outcome: str  # PASS | FAIL | UNKNOWN
    reason: str
    refs: tuple[str, ...] = ()

    @property
    def factor(self) -> str:
        return FACTORS[self.code]

    @property
    def text(self) -> str:
        """Check line, e.g. "Recovery check (recurrence): K3 UNKNOWN: no data before ..."."""
        return f"Recovery check ({self.factor}): {self.code} {self.outcome}: {self.reason}"

    def to_dict(self) -> dict:
        return {"code": self.code, "factor": self.factor, "outcome": self.outcome, "reason": self.reason,
                "refs": list(self.refs)}


@dataclass(frozen=True)
class Checklist:
    checks: tuple[Check, ...]

    @property
    def all_pass(self) -> bool:
        return all(c.outcome == PASS for c in self.checks)

    @property
    def not_passed(self) -> tuple[Check, ...]:
        return tuple(c for c in self.checks if c.outcome != PASS)

    def statements(self) -> tuple[Statement, ...]:
        """The seven check lines, always shown, labelled DERIVED (R14.13)."""
        return tuple(Statement(Label.DERIVED, c.text, c.refs or ("SD-3 recovery checks",), "RCHECK")
                     for c in self.checks)

    def to_dict(self) -> list[dict]:
        return [c.to_dict() for c in self.checks]


def combine(outcomes: Iterable[str]) -> str:
    """FAIL if any item fails, otherwise UNKNOWN if any is unknown, otherwise PASS."""
    return min(outcomes, key=_ORDER.__getitem__, default=UNKNOWN)


def _check(code: str, items: Sequence[tuple[str, str, tuple[str, ...]]], pass_reason: str | None = None) -> Check:
    """One check from (outcome, reason, refs) items; the reason lists the items with the combined outcome."""
    if not items:
        return Check(code, UNKNOWN, "no item to evaluate")
    outcome = combine(o for o, _, _ in items)
    picked = [(r, refs) for o, r, refs in items if o == outcome]
    reason = pass_reason if outcome == PASS and pass_reason else "; ".join(dict.fromkeys(r for r, _ in picked))
    refs = tuple(dict.fromkeys(x for _, refs in picked for x in refs))
    return Check(code, outcome, reason, refs)


def _state(e: Any) -> str:
    s = e.state
    return getattr(s, "name", str(s))


def _name(e: Any) -> str:
    return f"{e.resource_id} {e.condition_id}" if e.condition_id else e.resource_id


def _minutes(td: timedelta) -> str:
    return f"{td.total_seconds() / 60:g} min"


def _hours(td: timedelta) -> str:
    h = td.total_seconds() / 3600
    return f"{h:g} h" if h >= 1 else _minutes(td)


def _utc(dt: datetime, as_of: datetime) -> str:
    dt = dt.astimezone(timezone.utc)
    if dt.date() == as_of.astimezone(timezone.utc).date():
        return f"{dt:%H:%M:%S} UTC"
    return f"{dt:%Y-%m-%d %H:%M:%S} UTC"


def applies(episodes: Iterable[Any]) -> bool:
    """R14.1: the checklist applies when any CRITICAL problem episode has a linked recovery."""
    return any(e.max_severity >= Severity.CRITICAL and (e.recovery_at is not None or e.recovery_group_ids)
               for e in episodes)


def critical_episodes(episodes: Iterable[Any]) -> list[Any]:
    return sorted((e for e in episodes if e.max_severity >= Severity.CRITICAL),
                  key=lambda e: (e.first_problem_at, e.episode_id))


# --- K0 ------------------------------------------------------------------------------


def k0(crit: Sequence[Any]) -> Check:
    """Confirmed recovery (R14.4 with W6d-Q9)."""
    items = []
    for e in crit:
        st = _state(e)
        refs = tuple(e.recovery_alert_ids)
        if getattr(e, "flapping", False):
            items.append((FAIL, f"{_name(e)} is flapping", refs))
        elif st == "RECOVERY_VALIDATED":
            items.append((PASS, f"{_name(e)} recovery confirmed by evidence", refs))
        elif st == "RECOVERY_DETECTED":
            blockers = list(e.blockers)
            if blockers and all(b.text.startswith(_AVAILABILITY_PREFIX) for b in blockers):
                items.append((UNKNOWN, f"{_name(e)} not confirmed: " + "; ".join(b.text for b in blockers), refs))
            else:
                hard = [b.text for b in blockers if not b.text.startswith(_AVAILABILITY_PREFIX)]
                items.append((FAIL, f"{_name(e)} not confirmed: " + ("; ".join(hard) or _STATE_TEXT[st]), refs))
        else:
            items.append((FAIL, f"{_name(e)}: {_STATE_TEXT.get(st, st)}", refs))
    return _check("K0", items, "every CRITICAL episode has its recovery confirmed by evidence and is not flapping")


# --- K1 ------------------------------------------------------------------------------


def k1(criticality: Mapping[str, str]) -> Check:
    """Application criticality (R14.5): TIER2 or TIER3 PASS, TIER1 FAIL, anything else UNKNOWN."""
    items = []
    for rid in sorted(criticality):
        c = criticality[rid]
        if c in ("TIER2", "TIER3"):
            items.append((PASS, f"{rid} effective criticality {c}", ()))
        elif c == "TIER1":
            items.append((FAIL, f"{rid} effective criticality TIER1", ()))
        else:
            items.append((UNKNOWN, f"{rid} effective criticality UNKNOWN", ()))
    return _check("K1", items)


# --- K2 ------------------------------------------------------------------------------


def k2(crit: Sequence[Any], transient_max: timedelta) -> Check:
    """Duration (R14.6): recovery_at - first_problem_at <= transient_max, inclusive."""
    items = []
    for e in crit:
        if e.recovery_at is None:
            items.append((FAIL, f"{_name(e)} has no recovery (transient_max {_minutes(transient_max)})", ()))
            continue
        d = e.recovery_at - e.first_problem_at
        ok = d <= transient_max
        rel = "within" if ok else "above"
        items.append((PASS if ok else FAIL, f"{_name(e)} recovered after {_minutes(d)}, {rel} transient_max "
                                            f"{_minutes(transient_max)}", tuple(e.recovery_alert_ids)))
    return _check("K2", items)


# --- K3 ------------------------------------------------------------------------------


# Performance: the checklist runs once per situation with the same country episode list, so the
# (resource, category, condition) index is kept for the last list seen (identity and length checked).
# Hits are sorted afterwards, so the index order does not change the result.
_K3_INDEX: list = [None, -1, {}]


def _episodes_by_key(country_episodes: Iterable[Any]) -> dict:
    if isinstance(country_episodes, (list, tuple)) and _K3_INDEX[0] is country_episodes \
            and _K3_INDEX[1] == len(country_episodes):
        return _K3_INDEX[2]
    index: dict[tuple, list[Any]] = {}
    for o in country_episodes:
        index.setdefault((o.resource_id, o.category, o.condition_id), []).append(o)
    if isinstance(country_episodes, (list, tuple)):
        _K3_INDEX[:] = [country_episodes, len(country_episodes), index]
    return index


def k3(crit: Sequence[Any], country_episodes: Iterable[Any], as_of: datetime, window: timedelta,
       data_start: datetime | None) -> Check:
    """Recurrence (R14.7 with W6d-Q7): flap count 0 and no other episode of the same key and
    condition with a problem in [as_of - window, as_of]; UNKNOWN when the data starts later."""
    start = as_of - window
    by_key = _episodes_by_key(country_episodes)
    items = []
    for e in crit:
        if e.flap_count > 0:
            items.append((FAIL, f"{_name(e)} recurred after a recovery (flap count {e.flap_count})",
                          tuple(e.recovery_alert_ids)))
            continue
        key = (e.resource_id, e.category, e.condition_id)
        hits = sorted((o for o in by_key.get(key, ()) if o.episode_id != e.episode_id
                       and o.first_problem_at <= as_of and o.last_problem_at >= start),
                      key=lambda o: (o.last_problem_at, o.episode_id))
        if hits:
            o = hits[-1]
            items.append((FAIL, f"another {_name(o)} episode had a problem at {_utc(min(o.last_problem_at, as_of), as_of)}"
                                f", within {_hours(window)} before as_of", ()))
        elif data_start is None or data_start > start:
            when = _utc(data_start, as_of) if data_start is not None else "as_of"
            items.append((UNKNOWN, f"no data before {when}; {_hours(window)} window not covered", ()))
        else:
            items.append((PASS, f"{_name(e)}: flap count 0 and no other episode with a problem in the {_hours(window)} "
                                f"before as_of", ()))
    return _check("K3", items)


# --- K4 ------------------------------------------------------------------------------


def k4(impact_status: str, impact_text: str, impact_refs: tuple[str, ...] = ()) -> Check:
    """Customer impact (R14.8): "no impact observed" PASS, observed FAIL, otherwise UNKNOWN."""
    outcome = {"not_observed": PASS, "observed": FAIL}.get(impact_status, UNKNOWN)
    return Check("K4", outcome, impact_text, impact_refs)


# --- K5 ------------------------------------------------------------------------------


def k5(crit: Sequence[Any], situation_episodes: Iterable[Any], signals: Iterable[Statement],
       missing: Iterable[tuple[Statement, frozenset[str]]]) -> Check:
    """Residual risk (R14.9 widened by W6d-Q10)."""
    crit_ids = {e.episode_id for e in crit}
    crit_res = {e.resource_id for e in crit}
    items: list[tuple[str, str, tuple[str, ...]]] = []
    for o in sorted(situation_episodes, key=lambda e: (e.first_problem_at, e.episode_id)):
        if o.episode_id in crit_ids or o.max_severity <= Severity.INFO:
            continue
        st = _state(o)
        if st in _OPEN_STATES:
            items.append((FAIL, f"{_name(o)} {o.max_severity.name} episode: {_STATE_TEXT[st]}", ()))
    for s in signals:
        items.append((FAIL, s.text, tuple(s.refs)))
    for s, subjects in missing:
        if not subjects & crit_res:
            continue
        if s.code in K5_FAIL_MISSING:
            items.append((FAIL, f"{s.code}: {s.text}", tuple(s.refs)))
        elif s.code in K5_UNKNOWN_MISSING:
            items.append((UNKNOWN, f"{s.code}: {s.text}", tuple(s.refs)))
    if not items:
        return Check("K5", PASS, "no other open problem episode above INFO, no conflict signal, and no missing "
                                 "monitoring or evidence on the CRITICAL component(s)")
    return _check("K5", items)


# --- K6 ------------------------------------------------------------------------------


def k6(flags: Mapping[str, Sequence[Any]]) -> Check:
    """Mandatory escalation policy (R14.10): every application states mandatory_call false."""
    items = []
    for rid in sorted(flags):
        for m in flags[rid]:
            if m.application_id is None:
                items.append((UNKNOWN, f"{rid}: no catalogued application, so no policy states mandatory_call", ()))
            elif m.value is None:
                items.append((UNKNOWN, f"{m.application_id}: no policy sets mandatory_call (condition, application, "
                                       f"global)", ()))
            else:
                ref = m.source.split(" (")[0]
                items.append((FAIL if m.value else PASS, f"{m.application_id}: mandatory_call "
                                                         f"{'true' if m.value else 'false'} ({m.source})", (ref,)))
    return _check("K6", items)


# --- the checklist ---------------------------------------------------------------------


def evaluate(*, as_of: datetime, situation_episodes: Sequence[Any], country_episodes: Sequence[Any],
             criticality: Mapping[str, str], impact_status: str, impact_text: str,
             impact_refs: tuple[str, ...], signals: Sequence[Statement],
             missing: Sequence[tuple[Statement, frozenset[str]]], mandatory: Mapping[str, Sequence[Any]],
             data_start: datetime | None, transient_max: timedelta, recurrence_window: timedelta) -> Checklist:
    crit = critical_episodes(situation_episodes)
    return Checklist((
        k0(crit),
        k1(criticality),
        k2(crit, transient_max),
        k3(crit, country_episodes, as_of, recurrence_window, data_start),
        k4(impact_status, impact_text, impact_refs),
        k5(crit, situation_episodes, signals, missing),
        k6(mandatory),
    ))
