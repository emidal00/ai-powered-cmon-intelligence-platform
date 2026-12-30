"""Material new evidence after approval (SD-4b, decided SD-8): the comparator.

Sprint-plan 9.5.1 as amended by 9.6.6 and 9.7.2; requirements R12.2-R12.11,
R12.21 and R12.23. Pure, deterministic and standard library only: no network,
no LLM.

``material_changes(baseline_snapshot, current_snapshot, new_alert_ids,
thresholds, reassessed_baseline=None)`` compares one situation's assessment
snapshot at approval (the baseline, the ``system_recommended`` entry the
``approved`` entry references) with its current snapshot and returns one
DERIVED statement ("Calculated by rule") per trigger that fires.

The comparator is **table-driven**: ``TRIGGER_TABLE`` has one row per code,
with the direction, Owner's SD-8 factor, the snapshot keys it needs, whether it
needs precondition E, and the per-application threshold it uses. W7b-1 builds
the increase rows T1-T7. W7b-2 adds D1, D2, D5, D6, D7 and T8 as further rows;
nothing else in this module has to change for that.

Precondition E (9.6.6 Q1): ``new_alert_ids`` (alert IDs of the situation that
are not in the baseline's ``alert_ids``) is non-empty, or T5 fires. T5 needs no
new alert. An older baseline without ``alert_ids`` falls back to "an alert
later than the baseline's ``as_of``" (``new_alert_ids_for``) and says so.

Reference data (9.7.2, M-7): when any reference version differs from the
baseline's, the caller re-assesses the baseline's own alerts under the current
reference data (B') and passes it as ``reassessed_baseline``. Triggers are then
compare(B', current): what changed only because of the reference data is in
both and cancels out. compare(B, B') is reported as ``explained`` and creates
nothing. Only when B' cannot be computed (an older snapshot without
``alert_ids``, or no re-assessment available) does the narrow fallback gate of
9.6.6 Q3 apply: only T1 and T7 can create a follow-up, and the rest are shown as
"possibly due to the reference-data change".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable, Mapping, Sequence

from cmon.acknowledgement import FollowUpThresholds
from cmon.labels import Label, Statement

FOLLOW_UP_RULES_REF = "Follow-up trigger rules v1 (SD-4b, SD-8)"
SYSTEM_ACTOR = "cmon-system"

# Orders used by the increase triggers. A higher number is "higher".
REC_ORDER = {"no_action": 0, "monitor": 1, "call_administrator": 2}
REC_TEXT = {"no_action": "NO ACTION", "monitor": "MONITOR", "call_administrator": "CALL ADMINISTRATOR"}
TIER_ORDER = {"A": 0, "B": 1, "C": 2}
SEVERITY_ORDER = {"INFO": 1, "WARNING": 2, "MINOR": 3, "MAJOR": 4, "CRITICAL": 5}
# UNKNOWN criticality ranks with TIER1, as in the review-tier rules (R3.3): never lower than known.
CRITICALITY_ORDER = {"TIER3": 1, "TIER2": 2, "TIER1": 3, "UNKNOWN": 3}
RECOVERED = ("RECOVERY_DETECTED", "RECOVERY_VALIDATED")
ACTIVE = ("ONGOING", "DETECTED")


DEFAULT_THRESHOLDS = FollowUpThresholds(profiles=(("RP-GLOBAL", 1),))


def thresholds_from_snapshot(d: Mapping[str, Any] | None) -> FollowUpThresholds | None:
    """The snapshot's ``follow_up_thresholds`` (Tala's W8d, resolved strictest-wins from the
    review profiles of the situation's applications) as a ``FollowUpThresholds``."""
    if not d:
        return None
    rec = d.get("recurrence") or {}
    return FollowUpThresholds(
        severity_step=int(d.get("severity_step", 1)),
        recurrence_count=int(rec.get("count", FollowUpThresholds.recurrence_count)),
        recurrence_window_minutes=int(rec.get("window_minutes", FollowUpThresholds.recurrence_window_minutes)),
        impact_step_items=tuple(sorted((str(k), str(v)) for k, v in (d.get("impact_step") or {}).items())),
        profiles=tuple((str(p), int(v)) for p, v in d.get("profiles") or ()))


def _source(thresholds: Any) -> str:
    profiles = getattr(thresholds, "profiles", ()) or ()
    return ", ".join(f"{p} v{v}" for p, v in profiles) or "RP-GLOBAL v1 (built-in default)"


@dataclass(frozen=True)
class Trigger:
    """One fired trigger. ``key`` is the dedup key (code, situation_key, new value), 9.6.6 Q7."""

    code: str
    situation_key: str
    new_value: str
    reason: str
    alert_ids: tuple[str, ...] = ()

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.code, self.situation_key, self.new_value)

    def statement(self) -> Statement:
        return Statement(Label.DERIVED, f"{self.code} {self.reason}", (FOLLOW_UP_RULES_REF, *self.alert_ids),
                         self.code)

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "situation_key": self.situation_key, "new_value": self.new_value,
                "reason": self.reason, "alert_ids": list(self.alert_ids)}


@dataclass(frozen=True)
class TriggerRule:
    """One row of the trigger table."""

    code: str
    direction: str                 # "increase" or "decrease"
    factor: str                    # Owner's SD-8 factor
    needs: tuple[str, ...]         # snapshot keys the row cannot be computed without
    evaluate: Callable[..., list[tuple[str, str]]]  # (baseline, current, thresholds, new_alert_ids)
    needs_evidence: bool = True    # False only for time-driven rows (T5, D5), which also satisfy E
    threshold: str = "none"


@dataclass(frozen=True)
class Comparison:
    """Everything one comparison produces for one situation."""

    situation_key: str
    triggers: tuple[Trigger, ...] = ()
    evidence: bool = False                          # precondition E
    not_comparable: tuple[tuple[str, str], ...] = ()  # (code, missing key), in table order
    explained: tuple[Trigger, ...] = ()             # compare(B, B'): reference-data explained, creates nothing
    reference_suspect: tuple[Trigger, ...] = ()     # fallback gate: shown, creates nothing
    notes: tuple[str, ...] = ()                     # informational lines

    def statements(self) -> tuple[Statement, ...]:
        return tuple(t.statement() for t in self.triggers)


# --------------------------------------------------------------------------------------
# Row evaluators: each returns [(new_value, reason), ...]; an empty list means "did not fire".
# --------------------------------------------------------------------------------------


def _t1(b: Mapping[str, Any], c: Mapping[str, Any], _t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    old, new = b.get("recommendation"), c.get("recommendation")
    if new in REC_ORDER and old in REC_ORDER and REC_ORDER[new] > REC_ORDER[old]:
        return [(new, f"recommendation is {REC_TEXT[new]} (was {REC_TEXT[old]} at approval)")]
    return []


def _observed_pairs(ci: Mapping[str, Any]) -> set[tuple[str, str]]:
    return {(str(o.get("application_id")), str(o.get("field"))) for o in ci.get("observed") or ()}


def _t2(b: Mapping[str, Any], c: Mapping[str, Any], _t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    old, new = b.get("customer_impact") or {}, c.get("customer_impact") or {}
    if new.get("status") != "observed":
        return []
    obs = sorted(new.get("observed") or (), key=lambda o: (str(o.get("application_id")), str(o.get("field")),
                                                            str(o.get("alert_id"))))
    was = old.get("status") or "unknown"
    if was != "observed":
        first = obs[0] if obs else None
        if first is not None:  # R12.4 (R9.9): alert, field, value and threshold
            where = f"{first.get('field')} = {first.get('value')}{_threshold(first)} on {first.get('alert_id')}"
        else:
            where = (f"{new.get('field')} on {new.get('alert_id')}" if new.get("field") else "an evidence field")
        return [("observed", f"customer impact OBSERVED ({where}; was {str(was).replace('_', ' ')} at approval)")]
    before = _observed_pairs(old)
    out = _impact_step_rises(old, new, _t)
    for o in obs:
        pair = (str(o.get("application_id")), str(o.get("field")))
        if pair not in before:
            before.add(pair)
            out.append((f"{pair[0]}/{pair[1]}", f"customer impact newly OBSERVED: {pair[1]} = {o.get('value')}"
                                                f"{_threshold(o)} for {pair[0]} on {o.get('alert_id')} "
                                                "(not OBSERVED there at approval)"))
    return out


def _threshold(o: Mapping[str, Any]) -> str:
    """" (threshold > 5)" from the observed entry's threshold_text (R12.4d), or "" when absent."""
    t = o.get("threshold_text")
    return f" (threshold {t})" if t else ""


def _t3(b: Mapping[str, Any], c: Mapping[str, Any], _t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    old, new = b.get("tier"), c.get("tier")
    if new in TIER_ORDER and old in TIER_ORDER and TIER_ORDER[new] > TIER_ORDER[old]:
        return [(new, f"review tier {new} (was {old} at approval)")]
    return []


def _t4(b: Mapping[str, Any], c: Mapping[str, Any], _t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    before = set(b.get("conflict_signals") or ())
    return [(s, f"conflict signal {s.removeprefix('SIG')} present (not present at approval)")
            for s in sorted(set(c.get("conflict_signals") or ()) - before)]


def _episodes(snap: Mapping[str, Any]) -> dict[tuple[str, str], Mapping[str, Any]]:
    out: dict[tuple[str, str], Mapping[str, Any]] = {}
    for e in snap.get("episode_states") or ():
        out.setdefault((str(e.get("resource_id")), str(e.get("condition_id"))), e)
    return out


def _blocker_texts(e: Mapping[str, Any]) -> list[str]:
    return sorted(str(x.get("text", x)) if isinstance(x, Mapping) else str(x) for x in e.get("blockers") or ())


def _t5(b: Mapping[str, Any], c: Mapping[str, Any], _t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    old, new = _episodes(b), _episodes(c)
    out = []
    for key in sorted(old.keys() & new.keys()):
        was, now = str(old[key].get("state")), str(new[key].get("state"))
        res, cond = key
        if was in RECOVERED and now in ACTIVE:
            out.append((f"{res}|{cond}|{now}", f"episode ({res}, {cond}) is {now} again (was {was} at approval)"))
        elif was == "RECOVERY_VALIDATED" and now == "RECOVERY_VALIDATED":
            added = [x for x in _blocker_texts(new[key]) if x not in _blocker_texts(old[key])]
            if added:
                out.append((f"{res}|{cond}|blocked|{'; '.join(added)}",
                            f"episode ({res}, {cond}) RECOVERY_VALIDATED now has a blocker: {'; '.join(added)}"))
    return out


def _leader(snap: Mapping[str, Any]) -> str | None:
    ranked = sorted((c for c in snap.get("candidates") or () if c.get("rank") == 1),
                    key=lambda c: str(c.get("resource_id")))
    return str(ranked[0].get("resource_id")) if ranked else None


def _t6(b: Mapping[str, Any], c: Mapping[str, Any], _t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    out = []
    if "candidates" in b and "candidates" in c:
        old, new = _leader(b), _leader(c)
        if new is not None and new != old:
            out.append((f"lead:{new}", f"leading candidate is {new} (was {old or 'none'} at approval)"))
    if "affected_applications" in b and "affected_applications" in c:
        for app in sorted(set(c["affected_applications"] or ()) - set(b["affected_applications"] or ())):
            out.append((f"app:{app}", f"application {app} is newly affected (not affected at approval)"))
    if "effective_criticality" in b and "effective_criticality" in c:
        old, new = b["effective_criticality"], c["effective_criticality"]
        if new in CRITICALITY_ORDER and old in CRITICALITY_ORDER and CRITICALITY_ORDER[new] > CRITICALITY_ORDER[old]:
            out.append((f"crit:{new}", f"effective criticality {new} (was {old} at approval)"))
    return out


def _t7(b: Mapping[str, Any], c: Mapping[str, Any], t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    old, new = b.get("max_severity"), c.get("max_severity")
    if old not in SEVERITY_ORDER or new not in SEVERITY_ORDER:
        return []
    step = getattr(t, "severity_step", 1)
    rise = SEVERITY_ORDER[new] - SEVERITY_ORDER[old]
    if rise >= step or (rise > 0 and new == "CRITICAL"):
        return [(new, f"maximum severity {new} (was {old} at approval; threshold: a rise of {step} level(s), "
                      f"or to CRITICAL, {_source(t)})")]
    return []


def _impact_step_rises(old: Mapping[str, Any], new: Mapping[str, Any], t: Any) -> list[tuple[str, str]]:
    """T2's SD-8 part: an OBSERVED field whose maximum rose by at least ``impact_step[field]``.
    Off unless the profile sets a step and both snapshots carry values in ``observed``."""
    steps = getattr(t, "impact_step", None) or {}
    out = []
    for field_, step in sorted(steps.items()):
        def top(ci: Mapping[str, Any]) -> Decimal | None:
            vals = [_dec(o.get("value")) for o in ci.get("observed") or () if o.get("field") == field_]
            vals = [v for v in vals if v is not None]
            return max(vals) if vals else None
        was, now, s = top(old), top(new), _dec(step)
        if was is not None and now is not None and s is not None and now - was >= s:
            out.append((f"step:{field_}:{now}", f"customer impact {field_} maximum rose from {was} to {now} "
                                                  f"(threshold: a rise of {step}, {_source(t)})"))
    return out


def _dec(v: Any) -> Decimal | None:
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _d1(b: Mapping[str, Any], c: Mapping[str, Any], _t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    old, new = b.get("recommendation"), c.get("recommendation")
    if new in REC_ORDER and old in REC_ORDER and REC_ORDER[new] < REC_ORDER[old]:
        return [(new, f"Lower than at approval: recommendation is {REC_TEXT[new]} (was {REC_TEXT[old]}); "
                      "a call already recorded is not changed")]
    return []


def _d2(b: Mapping[str, Any], c: Mapping[str, Any], _t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    old, new = b.get("customer_impact") or {}, c.get("customer_impact") or {}
    if old.get("status") != "observed":
        return []
    now = _observed_pairs(new) if new.get("status") == "observed" else set()
    gone = sorted(_observed_pairs(old) - now)
    if not gone and not _observed_pairs(old) and new.get("status") != "observed":
        gone = [(str(old.get("field")), "")]  # an OBSERVED baseline without detail rows
    return [(f"{app}/{fld}" if fld else f"{app}", f"Lower than at approval: customer impact no longer OBSERVED"
             + (f" in {fld} for {app}" if fld else f" ({app})")) for app, fld in gone]


def _problem_states(snap: Mapping[str, Any]) -> list[str]:
    return [str(e.get("state")) for e in snap.get("episode_states") or ()]


def _d5(b: Mapping[str, Any], c: Mapping[str, Any], _t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    now, was = _problem_states(c), _problem_states(b)
    if now and all(x == "RECOVERY_VALIDATED" for x in now) and not (was and all(x == "RECOVERY_VALIDATED"
                                                                               for x in was)):
        return [("all_validated", f"Lower than at approval: every problem episode ({len(now)}) is "
                                  "RECOVERY_VALIDATED; a call already recorded is not changed")]
    return []


def _d6(b: Mapping[str, Any], c: Mapping[str, Any], _t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    out = []
    if "affected_applications" in b and "affected_applications" in c:
        for app in sorted(set(b["affected_applications"] or ()) - set(c["affected_applications"] or ())):
            out.append((f"app-gone:{app}", f"Lower than at approval: application {app} is no longer affected"))
    if "effective_criticality" in b and "effective_criticality" in c:
        old, new = b["effective_criticality"], c["effective_criticality"]
        if new in CRITICALITY_ORDER and old in CRITICALITY_ORDER and CRITICALITY_ORDER[new] < CRITICALITY_ORDER[old]:
            out.append((f"crit:{new}", f"Lower than at approval: effective criticality {new} (was {old})"))
    return out


def _d7(b: Mapping[str, Any], c: Mapping[str, Any], t: Any, _new: Sequence[str] = ()) -> list[tuple[str, str]]:
    old, new = b.get("max_severity"), c.get("max_severity")
    if old not in SEVERITY_ORDER or new not in SEVERITY_ORDER:
        return []
    step = getattr(t, "severity_step", 1)
    fall = SEVERITY_ORDER[old] - SEVERITY_ORDER[new]
    if fall >= step or (fall > 0 and old == "CRITICAL"):
        return [(new, f"Lower than at approval: maximum severity {new} (was {old}; threshold: a fall of {step} "
                      f"level(s), or from CRITICAL, {_source(t)})")]
    return []


def _t8(b: Mapping[str, Any], c: Mapping[str, Any], t: Any, new: Sequence[str] = ()) -> list[tuple[str, str]]:
    """Recurrence risk (9.7.2, 9.8 Q1, Q2, Q4): more than ``recurrence_count`` post-baseline problem
    alerts of one key within ``recurrence_window_minutes``, the window anchored on the first such
    alert and inclusive at its end; a later alert outside it anchors a new window. One reason
    per recurrence key per baseline."""
    count = int(getattr(t, "recurrence_count", 5))
    window = int(getattr(t, "recurrence_window_minutes", 60))
    fresh = set(new)
    by_key: dict[tuple[str, str], list[tuple[datetime, str]]] = {}
    for row in c.get("alert_index") or ():
        if row.get("alert_id") not in fresh or row.get("event_type") == "recovery":
            continue
        k = (str(row.get("resource_id")), str(row.get("condition_key")))
        by_key.setdefault(k, []).append((datetime.fromisoformat(row["timestamp"]), str(row["alert_id"])))
    out = []
    for (res, cond), rows in sorted(by_key.items()):
        rows.sort()
        start = 0
        while start < len(rows):
            anchor = rows[start][0]
            end = start
            while end + 1 < len(rows) and (rows[end + 1][0] - anchor).total_seconds() <= window * 60:
                end += 1
            members = rows[start:end + 1]
            if len(members) > count:
                cond_text = cond.removeprefix("tokens:") or "unclassified"
                out.append((f"{res}|{cond}", f"{len(members)} problem alerts of {cond_text} on {res} within "
                                             f"{window} min after approval (threshold: more than {count} in "
                                             f"{window} min, {_source(t)}): {', '.join(a for _, a in members)}"))
                break  # one reason per recurrence key per baseline (9.8 Q4)
            start = end + 1
    return out


TRIGGER_TABLE: tuple[TriggerRule, ...] = (
    TriggerRule("T1", "increase", "recommended action", ("recommendation",), _t1),
    TriggerRule("T2", "increase", "customer impact", ("customer_impact",), _t2),
    TriggerRule("T3", "increase", "risk (review tier)", ("tier",), _t3),
    TriggerRule("T4", "increase", "risk (conflict signal)", ("conflict_signals",), _t4),
    TriggerRule("T5", "increase", "recovery status", ("episode_states",), _t5, needs_evidence=False),
    # T6 has three independent parts; each is evaluated when its key is present.
    TriggerRule("T6", "increase", "affected services / probable root cause",
                ("candidates", "affected_applications", "effective_criticality"), _t6),
    TriggerRule("T7", "increase", "severity", ("max_severity",), _t7, threshold="severity_step"),
    TriggerRule("T8", "increase", "recurrence risk", ("alert_index",), _t8, threshold="recurrence"),
    # Decreases (SD-8 "either direction", 9.7.2): operator text "Lower than at approval".
    TriggerRule("D1", "decrease", "recommended action", ("recommendation",), _d1),
    TriggerRule("D2", "decrease", "customer impact", ("customer_impact",), _d2),
    TriggerRule("D5", "decrease", "recovery status", ("episode_states",), _d5, needs_evidence=False),
    TriggerRule("D6", "decrease", "affected services", ("affected_applications", "effective_criticality"), _d6),
    TriggerRule("D7", "decrease", "severity", ("max_severity",), _d7, threshold="severity_step"),
)
# Codes that may still create a follow-up under the fallback reference gate (9.6.6 Q3).
FALLBACK_GATE_CODES = ("T1", "T7")


# --------------------------------------------------------------------------------------
# The comparator
# --------------------------------------------------------------------------------------


def _missing(rule: TriggerRule, b: Mapping[str, Any], c: Mapping[str, Any]) -> list[str]:
    return [k for k in rule.needs if k not in b or k not in c]


def _run(b: Mapping[str, Any], c: Mapping[str, Any], key: str, new_ids: Sequence[str], thresholds: Any,
         table: Sequence[TriggerRule]) -> tuple[list[Trigger], list[tuple[str, str]]]:
    fired, not_comparable = [], []
    for rule in table:
        missing = _missing(rule, b, c)
        not_comparable += [(rule.code, k) for k in missing]
        if missing and len(missing) == len(rule.needs):
            continue
        cites = () if not rule.needs_evidence else tuple(sorted(new_ids))
        for value, reason in rule.evaluate(b, c, thresholds, new_ids):
            fired.append(Trigger(rule.code, key, value, f"Calculated by rule: {reason}; situation {key}", cites))
    return fired, not_comparable


def reference_changes(baseline_versions: Iterable[str], current_versions: Iterable[str]) -> list[tuple[str, str]]:
    """Changed reference files as (old, new) pairs, matched by kind and ID (the first two words)."""
    def by_id(vs: Iterable[str]) -> dict[str, str]:
        return {" ".join(str(v).split()[:2]): str(v) for v in vs}
    old, new = by_id(baseline_versions), by_id(current_versions)
    return [(old.get(k, "none"), new.get(k, "none")) for k in sorted(old.keys() | new.keys())
            if old.get(k) != new.get(k)]


def reference_note(changes: Sequence[tuple[str, str]]) -> str:
    return "Reference data changed since approval (" + "; ".join(f"{o} → {n}" for o, n in changes) + ")"


def compare(baseline: Mapping[str, Any], current: Mapping[str, Any], new_alert_ids: Iterable[str],
            thresholds: Any = DEFAULT_THRESHOLDS, reassessed_baseline: Mapping[str, Any] | None = None,
            reference_gate: bool = False, table: Sequence[TriggerRule] = TRIGGER_TABLE) -> Comparison:
    """Full comparison of one situation. ``reference_gate`` applies the 9.6.6 Q3 fallback;
    the caller sets it only when reference versions differ and B' cannot be computed."""
    key = str(current.get("situation_key") or baseline.get("situation_key") or "")
    new_ids = tuple(sorted(set(new_alert_ids)))
    notes: list[str] = []
    changes = reference_changes(baseline.get("reference_versions") or (), current.get("reference_versions") or ())
    if changes:
        notes.append(reference_note(changes))
    base = reassessed_baseline if reassessed_baseline is not None else baseline
    fired, not_comparable = _run(base, current, key, new_ids, thresholds, table)
    time_driven = {r.code for r in table if not r.needs_evidence}
    evidence = bool(new_ids) or any(t.code in time_driven for t in fired)  # T5 and D5 satisfy E (9.8 Q3)
    if not evidence:  # E fails: nothing is material (R12.2 c)
        fired = []
    explained: list[Trigger] = []
    if reassessed_baseline is not None:
        explained, _ = _run(baseline, reassessed_baseline, key, (), thresholds, table)
    suspect: list[Trigger] = []
    if reference_gate and changes:
        suspect = [t for t in fired if t.code not in FALLBACK_GATE_CODES]
        fired = [t for t in fired if t.code in FALLBACK_GATE_CODES]
    return Comparison(key, tuple(fired), evidence, tuple(not_comparable), tuple(explained), tuple(suspect),
                      tuple(notes))


def material_changes(baseline_snapshot: Mapping[str, Any], current_snapshot: Mapping[str, Any],
                     new_alert_ids: Iterable[str], thresholds: Any = DEFAULT_THRESHOLDS,
                     reassessed_baseline: Mapping[str, Any] | None = None) -> tuple[Statement, ...]:
    """The fired triggers as DERIVED statements (sprint-plan 9.7.2 signature)."""
    return compare(baseline_snapshot, current_snapshot, new_alert_ids, thresholds, reassessed_baseline).statements()


def new_alert_ids_for(baseline: Mapping[str, Any], current_alert_times: Mapping[str, datetime]) -> tuple[
        tuple[str, ...], str]:
    """``new_alert_ids`` for precondition E, and a note ("" when the ID rule applied).

    By IDs (9.6.6 Q1): current alerts not in the baseline's ``alert_ids``; late
    alerts count. Fallback for an older snapshot: alerts later than its ``as_of``."""
    if "alert_ids" in baseline:
        known = set(baseline.get("alert_ids") or ())
        return tuple(sorted(a for a in current_alert_times if a not in known)), ""
    as_of = baseline.get("as_of")
    if not as_of:
        return (), ("Precondition E: the approval snapshot has no alert_ids and no as_of; "
                    "only T5 can apply")
    t0 = datetime.fromisoformat(as_of)
    return (tuple(sorted(a for a, t in current_alert_times.items() if t > t0)),
            "Precondition E used the timestamp rule: the approval snapshot has no alert_ids")


NOT_COMPARABLE_ORDER = ("T2", "D2", "T4", "T5", "D5", "T8")


def not_comparable_line(pairs: Sequence[tuple[str, str]]) -> str:
    """R12.21: "Not comparable with this approval: T2, T4, T5 (snapshot has no customer_impact, ...)"."""
    if not pairs:
        return ""
    # R12.21 (W6e): each T with its D, in the order T2, D2, T4, T5, D5, T8; any other code after them in
    # TRIGGER_TABLE order.
    table = {r.code: n for n, r in enumerate(TRIGGER_TABLE)}
    order = {c: n for n, c in enumerate(NOT_COMPARABLE_ORDER)}
    order.update({c: len(order) + n for c, n in table.items() if c not in order})
    seen: dict[tuple[str, str], None] = {}
    for p in sorted(pairs, key=lambda p: (order.get(p[0], 99), p[0])):
        seen.setdefault(p, None)
    codes = list(dict.fromkeys(c for c, _ in seen))
    keys = list(dict.fromkeys(k for _, k in seen))
    return f"Not comparable with this approval: {', '.join(codes)} (snapshot has no {', '.join(keys)})"


@dataclass(frozen=True)
class RecordComparison:
    """All situations of one approved record."""

    comparisons: tuple[Comparison, ...] = field(default_factory=tuple)
    notes: tuple[str, ...] = ()

    @property
    def triggers(self) -> tuple[Trigger, ...]:
        return tuple(t for c in self.comparisons for t in c.triggers)

    def info_lines(self) -> list[str]:
        lines = list(dict.fromkeys(self.notes + tuple(n for c in self.comparisons for n in c.notes)))
        nc = not_comparable_line([p for c in self.comparisons for p in c.not_comparable])
        if nc:
            lines.append(nc)
        for c in self.comparisons:
            ref = next((n for n in c.notes if n.startswith("Reference data changed")), "")
            change = ref.removeprefix("Reference data changed since approval (").removesuffix(")")
            for t in c.explained:
                lines.append(f"Changed since approval, explained by the reference-data change {change}: "
                             f"{t.code} {t.reason}")
            for t in c.reference_suspect:
                lines.append(f"{t.code} changed since approval; possibly due to the reference-data change {change}")
        return lines
