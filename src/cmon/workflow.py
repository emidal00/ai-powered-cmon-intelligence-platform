"""Analyst workflow: from alert groups to an incident awaiting approval.

Steps and rules:

1. **Open an incident** from one or more alert groups. All groups must be in
   the same country (country separation) and a group can belong to only one
   incident (no evidence counted twice).
2. **Review the evidence.** The analyst marks each original alert as reviewed.
3. **Submit a recommendation for approval.** Every alert must be reviewed
   first. The system recommendation is the strongest one among the incident's
   groups; if the analyst chooses a different one, a justification is
   required.
4. **Approve or return.** A different person (four-eyes rule) approves the
   recommendation or returns it to the analyst with a comment. A returned
   incident can be edited and submitted again.

Every action adds an entry to the append-only decision ledger
(``cmon.ledger``), and the incident state is computed from those entries
(``project_incident``). A resubmission adds entries, so the first
justification, the return comment, the second justification and the approval
all remain. The system recommendation is recorded when the incident is opened
and again whenever it changes. A refused four-eyes approval is recorded as
``access_denied``. The ledger's hash chain is tamper-evident, not
tamper-proof.

Nothing is sent anywhere: "submitted" means waiting in the approval queue.
Customer impact stays UNKNOWN because the alerts carry no impact data.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Callable, Iterable

from cmon.briefing import Briefing, CUSTOMER_IMPACT_UNKNOWN, GroupBriefing, IMPACT_BASIS, Recommendation
from cmon.ledger import TAMPER_NOTE, Ledger, LedgerEntry, LedgerImmutableError


class Status(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    RETURNED = "returned"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").capitalize()


EDITABLE = (Status.DRAFT, Status.RETURNED)


class WorkflowError(ValueError):
    """An action that the workflow rules do not allow."""


@dataclass
class Incident:
    """Current state of an incident: a projection computed from its ledger entries."""

    incident_id: str
    country: str
    group_ids: tuple[str, ...]
    created_by: str
    created_at: datetime
    status: Status = Status.DRAFT
    reviewed_alert_ids: set[str] = field(default_factory=set)
    recommendation: Recommendation | None = None
    justification: str = ""
    analyst_note: str = ""
    submitted_by: str | None = None
    decided_by: str | None = None
    decision_comment: str = ""
    # Latest recorded system recommendation, and the one in force at the last submission.
    system_recommendation: Recommendation | None = None
    system_at_submission: Recommendation | None = None
    # Ledger entries as plain dicts (with a readable "detail"), oldest first.
    events: list[dict[str, Any]] = field(default_factory=list)
    history: tuple[LedgerEntry, ...] = ()
    # Set when the incident's ledger entries cannot be read; actions are then refused.
    integrity_error: str = ""


def incident_id_for(group_ids: tuple[str, ...]) -> str:
    """Deterministic incident ID: FNV-1a (32-bit) of the sorted group IDs.

    The browser preview computes the same ID, so both show identical IDs.
    """
    h = 0x811C9DC5
    for byte in "|".join(sorted(group_ids)).encode("utf-8"):
        h = ((h ^ byte) * 0x01000193) & 0xFFFFFFFF
    return f"INC-{h:08X}"


MAX_TEXT = 4000  # characters (code points) in a justification, note or comment
MAX_NAME = 100
UNAUTHENTICATED = "unauthenticated request"
REFUSAL_LOG_INTERVAL = timedelta(minutes=1)

# Exactly the characters for which Python's str.isspace() is true. The browser
# preview uses the same explicit class (JavaScript's \s differs slightly).
_WS = "\t\n\x0b\x0c\r\x1c-\x1f \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000"
_WS_RUN = re.compile(f"[{_WS}]+")
# Line breaks (as str.splitlines() sees them) and other characters that could
# forge or disguise lines in the plain-text briefing.
_LINE_BREAK = re.compile("[\n\r\x0b\x0c\x1c-\x1e\x85\u2028\u2029]")
_HIDDEN = re.compile("[\x00-\x08\x0e-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def _clean(text: object, what: str = "text") -> str:
    if text is None:
        return ""
    if not isinstance(text, str):
        raise WorkflowError("text fields must be strings")
    text = text.strip()
    if len(text) > MAX_TEXT:
        raise WorkflowError(f"{what} is too long ({len(text)} characters; the limit is {MAX_TEXT})")
    return text


def one_line(text: object) -> str:
    """Render free text on one line: line breaks become "⏎", and other control
    and bidirectional-override characters are shown as \\uXXXX. Used only for
    display; the ledger keeps the original text."""
    text = _LINE_BREAK.sub("⏎", str(text).replace("\r\n", "\n"))
    return _HIDDEN.sub(lambda m: f"\\u{ord(m.group()):04x}", text)


def clean_name(name: str) -> str:
    """Display form of a typed name: whitespace runs become one space, and
    control and format characters (Unicode Cc, Cf, e.g. zero-width space) are removed."""
    name = _WS_RUN.sub(" ", name)
    name = "".join(ch for ch in name if unicodedata.category(ch) not in ("Cc", "Cf"))
    return _WS_RUN.sub(" ", name).strip(" ")


def person_key(name: str | None) -> str:
    """Comparison form for the four-eyes rule: NFKC, then clean_name, then lower().

    NFKC folds look-alikes such as full-width "Ａｎａ" to "Ana". lower() rather
    than casefold() so the browser preview applies exactly the same rule.
    """
    return clean_name(unicodedata.normalize("NFKC", name or "")).lower()


def same_person(a: str | None, b: str | None) -> bool:
    """Names match ignoring case, runs of spaces, invisible characters and
    compatibility look-alikes ("Ann  Lee" == "ann lee" == "Ａｎｎ Lee")."""
    return bool(person_key(a)) and person_key(a) == person_key(b)


def _id_list(values: object, what: str) -> list[str]:
    if not isinstance(values, (list, tuple)) or not all(isinstance(v, str) for v in values):
        raise WorkflowError(f"{what} must be a list of strings")
    return list(values)


def entry_detail(action: str, payload: Any) -> str:
    """One-line description of a ledger entry (mirrored in the browser preview)."""
    rec = lambda v: Recommendation(v).label
    if action == "opened":
        return f"{len(payload['group_ids'])} group(s), {len(payload['alert_ids'])} alert(s)"
    if action == "system_recommended":
        return (f"{rec(payload['recommendation'])} (rule {payload['rule_id']}, {payload['rule_set_version']}); "
                f"evidence {', '.join(payload['evidence_alert_ids'])}")
    if action == "reviewed":
        ids = ", ".join(payload["alert_ids"])
        return ids if payload["reviewed"] else f"unmarked {ids}"
    if action == "submitted":
        text = rec(payload["recommendation"])
        if payload["overrides_system"]:
            text += f" (overrides system) instead of {rec(payload['system_recommendation'])}"
        if payload["justification"]:
            text += f"; justification: {one_line(payload['justification'])}"
        if payload["note"]:
            text += f"; note: {one_line(payload['note'])}"
        return text
    if action in ("returned", "approved"):
        return one_line(payload["comment"])
    if action == "access_denied":
        text = f"{one_line(payload['attempted'])} refused: {one_line(payload['reason'])}"
        if "target_seq" in payload:
            text += f" (target: {payload['target_incident_id']} seq {payload['target_seq']})"
        elif "requested_seq" in payload:
            text += f" (seq {payload['requested_seq']} is not an entry of this incident)"
        if payload.get("repeats_not_logged"):
            text += f"; {payload['repeats_not_logged']} more refused attempt(s) since the last logged one"
        return text
    return ""


def _event(e: LedgerEntry) -> dict[str, Any]:
    return {**e.to_dict(), "detail": entry_detail(e.action, e.payload)}


def project_incident(entries: Iterable[LedgerEntry]) -> Incident:
    """Compute an incident's current state from its ledger entries (oldest first)."""
    entries = tuple(entries)
    opened = next((e for e in entries if e.action == "opened"), None)
    if opened is None:
        raise WorkflowError("no 'opened' entry in the ledger for this incident")
    inc = Incident(incident_id=opened.incident_id, country=opened.country,
                   group_ids=tuple(opened.payload["group_ids"]), created_by=opened.actor,
                   created_at=datetime.fromisoformat(opened.at))
    for e in entries:
        p = e.payload
        if e.action == "system_recommended":
            inc.system_recommendation = Recommendation(p["recommendation"])
            inc.group_ids = tuple(p["group_ids"])
        elif e.action == "reviewed":
            if p["reviewed"]:
                inc.reviewed_alert_ids |= set(p["alert_ids"])
            else:
                inc.reviewed_alert_ids -= set(p["alert_ids"])
        elif e.action == "submitted":
            inc.recommendation = Recommendation(p["recommendation"])
            inc.justification, inc.analyst_note = p["justification"], p["note"]
            inc.system_at_submission = Recommendation(p["system_recommendation"])
            inc.status, inc.submitted_by = Status.PENDING_APPROVAL, e.actor
            inc.decided_by, inc.decision_comment = None, ""
        elif e.action in ("returned", "approved"):
            inc.status = Status.APPROVED if e.action == "approved" else Status.RETURNED
            inc.decided_by, inc.decision_comment = e.actor, p["comment"]
    inc.events = [_event(e) for e in entries]
    inc.history = entries
    return inc


class IncidentStore:
    """Holds the current briefing, the decision ledger and the incidents opened from it.

    The ledger is the record. ``Incident`` objects are projections of it and
    are recomputed from the ledger after every action and on every read.
    """

    def __init__(self, briefing: Briefing, clock: Callable[[], datetime] | None = None,
                 ledger: Ledger | None = None) -> None:
        self._set_briefing(briefing)
        self.ledger = ledger if ledger is not None else Ledger()
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        # incident_id -> projection object (kept so callers holding it see updates).
        self._incidents: dict[str, Incident] = {}
        # Refused HTTP change attempts: incident_id -> (time of last logged one, attempts not logged since).
        self._refusals: dict[str, tuple[datetime, int]] = {}
        for e in self.ledger.entries():
            if e.action == "opened" and e.incident_id not in self._incidents:
                self._incidents[e.incident_id] = self._placeholder(e)
                self._refresh(e.incident_id)

    def _set_briefing(self, briefing: Briefing) -> None:
        self.briefing = briefing
        self.items: dict[str, GroupBriefing] = {i.group.group_id: i for i in briefing.items}
        self._order = {gid: n for n, gid in enumerate(self.items)}

    # -- helpers ---------------------------------------------------------------

    def _now(self) -> datetime:
        return self._clock().astimezone(timezone.utc).replace(microsecond=0)

    def _project(self, incident_id: str, country: str) -> Incident:
        return project_incident(self.ledger.entries(country=country, incident_id=incident_id))

    def _placeholder(self, opened: LedgerEntry) -> Incident:
        gids = opened.payload.get("group_ids")
        gids = tuple(g for g in gids if isinstance(g, str)) if isinstance(gids, tuple) else ()
        try:
            created = datetime.fromisoformat(opened.at)
        except ValueError:
            created = datetime(1970, 1, 1, tzinfo=timezone.utc)
        return Incident(incident_id=opened.incident_id, country=opened.country, group_ids=gids,
                        created_by=opened.actor, created_at=created)

    def _refresh(self, incident_id: str) -> Incident:
        """Recompute the incident from the ledger, updating the object callers hold.

        If its entries cannot be read (a damaged ledger), the last good state is
        kept and ``integrity_error`` is set; reads still work, actions are refused.
        """
        inc = self._incidents[incident_id]
        try:
            proj = self._project(incident_id, inc.country)
        except (WorkflowError, KeyError, TypeError, ValueError, AttributeError):
            v = self.ledger.verify(inc.country)
            inc.integrity_error = (f"the ledger entries of this incident cannot be read; the {inc.country} chain "
                                   + (f"failed verification at seq {v.first_bad_seq}" if not v.ok else "verifies"))
            return inc
        inc.__dict__.update(proj.__dict__)
        return inc

    def _get_for_action(self, incident_id: str) -> Incident:
        inc = self.get(incident_id)
        if inc.integrity_error:
            raise WorkflowError(f"incident {incident_id} cannot be changed: {inc.integrity_error}")
        return inc

    def _append(self, incident_id: str, country: str, actor: str, role: str, action: str,
                payload: dict[str, Any]) -> LedgerEntry:
        return self.ledger.append(country=country, incident_id=incident_id, actor=actor, actor_role=role,
                                  action=action, payload=payload, at=self._now())

    @property
    def incidents(self) -> dict[str, Incident]:
        return {iid: self._refresh(iid) for iid in self._incidents}

    def has_incident(self, incident_id: str) -> bool:
        return incident_id in self._incidents

    def get(self, incident_id: str) -> Incident:
        if incident_id not in self._incidents:
            raise WorkflowError(f"unknown incident: {incident_id}")
        return self._refresh(incident_id)

    def incident_for_group(self, group_id: str) -> Incident | None:
        return next((i for i in self._incidents.values() if group_id in i.group_ids), None)

    def _items_for(self, group_ids: Iterable[str]) -> list[GroupBriefing]:
        # Same order as the briefing: strongest recommendation first.
        known = [g for g in group_ids if g in self.items]
        return [self.items[g] for g in sorted(known, key=self._order.__getitem__)]

    def group_items(self, inc: Incident) -> list[GroupBriefing]:
        return self._items_for(inc.group_ids)

    def alert_ids(self, inc: Incident) -> list[str]:
        return [a for item in self.group_items(inc) for a in item.group.alert_ids]

    def system_recommendation(self, inc: Incident) -> Recommendation:
        """The system recommendation recorded in the ledger (current for the briefing)."""
        return inc.system_recommendation or Recommendation(self._system_payload(inc.group_ids)["recommendation"])

    def _system_payload(self, group_ids: Iterable[str]) -> dict[str, Any]:
        items = self._items_for(group_ids)
        top = items[0]  # briefing order puts the strongest recommendation first
        rec = top.recommendation
        return {
            "recommendation": rec.value,
            "rule_id": f"R{top.rule}",
            "reason": top.reason,
            "rule_set_version": self.briefing.rule_set_version,
            "group_ids": sorted(i.group.group_id for i in items),
            "alert_ids": [a for i in items for a in i.group.alert_ids],
            "evidence_alert_ids": [a for i in items if i.recommendation is rec for a in i.group.alert_ids],
        }

    def _record_system(self, incident_id: str, country: str, group_ids: Iterable[str],
                       last: LedgerEntry | None) -> bool:
        """Append ``system_recommended`` if the computed result differs from the last one recorded."""
        payload = self._system_payload(group_ids)
        if last is not None and dict(last.to_dict()["payload"]) == payload:
            return False
        self._append(incident_id, country, "system", "system", "system_recommended", payload)
        return True

    @staticmethod
    def _require_actor(actor: str, role: str) -> str:
        if actor is not None and not isinstance(actor, str):
            raise WorkflowError("text fields must be strings")
        actor = clean_name(actor or "")
        if not actor:
            raise WorkflowError(f"{role} name is required")
        if len(actor) > MAX_NAME:
            raise WorkflowError(f"{role} name is too long ({len(actor)} characters; the limit is {MAX_NAME})")
        return actor

    def _require_editable(self, inc: Incident) -> None:
        if inc.status not in EDITABLE:
            raise WorkflowError(f"incident {inc.incident_id} is {inc.status.label.lower()} and cannot be edited")

    # -- actions ---------------------------------------------------------------

    def open_incident(self, group_ids: list[str], analyst: str) -> Incident:
        analyst = self._require_actor(analyst, "analyst")
        ids = tuple(sorted(set(_id_list(group_ids, "group_ids"))))
        if not ids:
            raise WorkflowError("select at least one alert group")
        unknown = [g for g in ids if g not in self.items]
        if unknown:
            raise WorkflowError(f"unknown alert group: {', '.join(unknown)}")
        countries = sorted({self.items[g].group.country for g in ids})
        if len(countries) > 1:
            raise WorkflowError(f"an incident cannot mix countries ({', '.join(countries)})")
        taken = [(g, self.incident_for_group(g)) for g in ids if self.incident_for_group(g)]
        if taken:
            g, other = taken[0]
            raise WorkflowError(f"group {g} is already in incident {other.incident_id}")

        incident_id = incident_id_for(ids)
        if incident_id in self._incidents:
            raise WorkflowError(f"incident {incident_id} already exists")
        country = countries[0]
        self._record_system(incident_id, country, ids, None)
        self._append(incident_id, country, analyst, "analyst", "opened",
                     {"group_ids": list(ids), "alert_ids": [a for i in self._items_for(ids) for a in i.group.alert_ids]})
        self._incidents[incident_id] = self._project(incident_id, country)
        return self._incidents[incident_id]

    def review(self, incident_id: str, alert_ids: list[str], analyst: str, reviewed: bool = True) -> Incident:
        inc = self._get_for_action(incident_id)
        analyst = self._require_actor(analyst, "analyst")
        alert_ids = _id_list(alert_ids, "alert_ids")
        if not isinstance(reviewed, bool):
            raise WorkflowError("reviewed must be true or false")
        self._require_editable(inc)
        allowed = set(self.alert_ids(inc))
        outside = sorted(set(alert_ids) - allowed)
        if outside:
            raise WorkflowError(f"alert(s) not in this incident: {', '.join(outside)}")
        changed = sorted(set(alert_ids) - inc.reviewed_alert_ids if reviewed else set(alert_ids) & inc.reviewed_alert_ids)
        if changed:
            self._append(inc.incident_id, inc.country, analyst, "analyst", "reviewed",
                         {"alert_ids": changed, "reviewed": reviewed})
        return self._refresh(incident_id)

    def submit(self, incident_id: str, analyst: str, recommendation: Recommendation | str,
               justification: str = "", note: str = "") -> Incident:
        inc = self._get_for_action(incident_id)
        analyst = self._require_actor(analyst, "analyst")
        self._require_editable(inc)
        try:
            if not isinstance(recommendation, (str, Recommendation)):
                raise ValueError
            rec = Recommendation(recommendation)
        except ValueError:
            raise WorkflowError(f"unknown recommendation: {recommendation!r}") from None
        missing = [a for a in self.alert_ids(inc) if a not in inc.reviewed_alert_ids]
        if missing:
            raise WorkflowError(f"review every alert before submitting; not reviewed: {', '.join(missing)}")
        system = self.system_recommendation(inc)
        justification = _clean(justification, "justification")
        note = _clean(note, "note")
        if rec is not system and not justification:
            raise WorkflowError(
                f"a justification is required to recommend {rec.label} instead of the system's {system.label}")
        self._append(inc.incident_id, inc.country, analyst, "analyst", "submitted", {
            "recommendation": rec.value, "system_recommendation": system.value,
            "overrides_system": rec is not system, "justification": justification, "note": note})
        return self._refresh(incident_id)

    def decide(self, incident_id: str, approver: str, approve: bool, comment: str = "") -> Incident:
        inc = self._get_for_action(incident_id)
        approver = self._require_actor(approver, "approver")
        if not isinstance(approve, bool):
            raise WorkflowError("approve must be true or false")
        if inc.status is not Status.PENDING_APPROVAL:
            raise WorkflowError(f"incident {inc.incident_id} is not waiting for approval")
        if same_person(approver, inc.submitted_by) or same_person(approver, inc.created_by):
            reason = "the approver must be a different person from the analyst who opened or submitted it"
            self.ledger.record_denied(country=inc.country, incident_id=inc.incident_id, actor=approver,
                                      actor_role="approver", attempted="approve" if approve else "return",
                                      reason=reason, at=self._now())
            self._refresh(incident_id)
            raise WorkflowError(reason)
        comment = _clean(comment, "comment")
        if not approve and not comment:
            raise WorkflowError("a comment is required when returning an incident")
        self._append(inc.incident_id, inc.country, approver, "approver",
                     "approved" if approve else "returned", {"comment": comment})
        return self._refresh(incident_id)

    def update_briefing(self, briefing: Briefing) -> list[str]:
        """Replace the briefing (for example after new alerts arrive) and re-record system recommendations.

        Each incident keeps every alert it had: its groups become the new
        groups that hold those alerts. The update is refused if an alert would
        be lost or two incidents would share a group. For every incident whose
        computed system recommendation changed, a new ``system_recommended``
        entry is added; earlier entries stay. Returns the IDs of those incidents.
        """
        where = {a: i.group.group_id for i in briefing.items for a in i.group.alert_ids}
        plan: dict[str, tuple[str, ...]] = {}
        owner: dict[str, str] = {}
        for iid in self._incidents:
            inc = self._refresh(iid)
            lost = [a for a in self.alert_ids(inc) if a not in where]
            if lost:
                raise WorkflowError(f"update would lose evidence of {iid}: {', '.join(lost)}")
            gids = tuple(sorted({where[a] for a in self.alert_ids(inc)}))
            for g in gids:
                if g in owner:
                    raise WorkflowError(f"group {g} would belong to both {owner[g]} and {iid}")
                owner[g] = iid
            plan[iid] = gids
        self._set_briefing(briefing)
        changed = []
        for iid, gids in plan.items():
            inc = self._incidents[iid]
            last = next(e for e in reversed(inc.history) if e.action == "system_recommended")
            if self._record_system(iid, inc.country, gids, last):
                changed.append(iid)
            self._refresh(iid)
        return changed

    def refuse_ledger_change(self, incident_id: str, attempted: str, target_seq: int | None = None) -> None:
        """Record a refused HTTP attempt to change or delete ledger entries, then raise.

        There is no way to change or delete an entry. The caller is not
        authenticated, so the actor is recorded as "unauthenticated request",
        never a name taken from the request. ``target_seq`` is a seq in the
        incident's country chain (as the ledger API shows it); it is recorded
        as the target only if that entry belongs to this incident. At most one
        refusal per incident is logged per REFUSAL_LOG_INTERVAL; later ones in
        that interval are counted and the count goes into the next logged entry.
        """
        inc = self.get(incident_id)
        now = self._now()
        last = self._refusals.get(incident_id)
        if last is not None and now - last[0] < REFUSAL_LOG_INTERVAL:
            self._refusals[incident_id] = (last[0], last[1] + 1)
        else:
            extra: dict[str, Any] = {"repeats_not_logged": last[1] if last else 0}
            if isinstance(target_seq, int) and not isinstance(target_seq, bool):
                target = self.ledger.entry(inc.country, target_seq)
                if target is not None and target.incident_id == incident_id:
                    extra.update(target_seq=target_seq, target_incident_id=incident_id)
                else:
                    extra["requested_seq"] = target_seq
            self.ledger.record_denied(country=inc.country, incident_id=incident_id, actor=UNAUTHENTICATED,
                                      actor_role="unknown", attempted=attempted,
                                      reason="ledger entries cannot be changed or deleted", at=now, extra=extra)
            self._refusals[incident_id] = (now, 0)
            self._refresh(incident_id)
        raise LedgerImmutableError(f"ledger entries cannot be changed or deleted ({attempted} refused)")

    # -- output ----------------------------------------------------------------

    def incident_ledger(self, incident_id: str) -> dict[str, Any]:
        """The incident's ledger entries and its country chain's verification result."""
        inc = self.get(incident_id)
        return {
            "incident_id": inc.incident_id,
            "country": inc.country,
            "assurance": TAMPER_NOTE,
            "entries": [_event(e) for e in inc.history],
            "verify": self.ledger.verify(inc.country).to_dict(),
            "refusals_not_yet_logged": self._refusals.get(incident_id, (None, 0))[1],
        }

    def incident_to_dict(self, inc: Incident) -> dict[str, Any]:
        inc = self.get(inc.incident_id)
        v = self.ledger.verify(inc.country)
        return {
            "incident_id": inc.incident_id,
            "country": inc.country,
            "group_ids": list(inc.group_ids),
            "alert_ids": self.alert_ids(inc),
            "status": inc.status.value,
            "status_label": inc.status.label,
            "created_by": inc.created_by,
            "created_at": inc.created_at.isoformat(),
            "reviewed_alert_ids": sorted(inc.reviewed_alert_ids),
            "system_recommendation": (self.system_recommendation(inc).value if self.group_items(inc)
                                      else inc.system_recommendation.value if inc.system_recommendation else None),
            "system_at_submission": inc.system_at_submission.value if inc.system_at_submission else None,
            "recommendation": inc.recommendation.value if inc.recommendation else None,
            "justification": inc.justification,
            "analyst_note": inc.analyst_note,
            "submitted_by": inc.submitted_by,
            "decided_by": inc.decided_by,
            "decision_comment": inc.decision_comment,
            "customer_impact": CUSTOMER_IMPACT_UNKNOWN,
            "events": list(inc.events),
            "chain": {"ok": v.ok, "entries": v.entries, "first_bad_seq": v.first_bad_seq},
            "integrity_error": inc.integrity_error,
            "briefing_text": render_incident_briefing(self, inc),
        }

    def to_state(self) -> dict[str, Any]:
        """Everything the web app needs, as plain JSON."""
        groups = []
        for item in self.briefing.items:
            g = item.group
            inc = self.incident_for_group(g.group_id)
            groups.append({
                **g.to_dict(),
                "recommendation": item.recommendation.value,
                "rule": item.rule,
                "reason": item.reason,
                "observations": list(item.observations),
                "related_group_ids": list(item.related_group_ids),
                "customer_impact": item.customer_impact,
                "impact_basis": item.impact_basis,
                "alerts": [a.to_dict() for a in g.alerts],
                "incident_id": inc.incident_id if inc else None,
            })
        incidents = sorted(self.incidents.values(), key=lambda i: (i.created_at, i.incident_id))
        return {
            "total_alerts": self.briefing.total_alerts,
            "rule_set_version": self.briefing.rule_set_version,
            "groups": groups,
            "incidents": [self.incident_to_dict(i) for i in incidents],
        }


def _history_time(at: str) -> str:
    try:
        return f"{datetime.fromisoformat(at).astimezone(timezone.utc):%Y-%m-%d %H:%M:%S}"
    except ValueError:
        return one_line(at)


def render_incident_briefing(store: IncidentStore, inc: Incident) -> str:
    """Plain-text incident briefing, as an approver would read it. Times are UTC.

    Every free-text field is rendered on one line (``one_line``), so a note or
    comment cannot add lines that look like decision-history entries.
    """
    items = store.group_items(inc)
    alerts = sorted((a for i in items for a in i.group.alerts), key=lambda a: (a.timestamp, a.alert_id))
    system = store.system_recommendation(inc) if items else inc.system_recommendation
    lines = [
        f"CMON INCIDENT BRIEFING {inc.incident_id}  [{inc.status.label}]",
        f"Country: {inc.country}   Opened by {one_line(inc.created_by)} at {inc.created_at:%Y-%m-%d %H:%M} UTC",
    ]
    if inc.integrity_error:
        lines.append(f"WARNING: {inc.integrity_error}. The state below is the last one that could be read.")
    if alerts:
        lines.append(f"Scope: {len(items)} alert group(s), {len(alerts)} original alert(s), "
                     f"{alerts[0].timestamp:%H:%M:%S}-{alerts[-1].timestamp:%H:%M:%S} UTC")
    lines += ["", f"System recommendation: {system.label if system else 'UNKNOWN'}"]
    for i in items:
        g = i.group
        lines.append(f"  - {g.resource_id} ({g.category.value}): {g.lead_alert.title}; "
                     f"{g.count} alert(s), max {g.max_severity.name}; {i.recommendation.label}. {i.reason}")
    if inc.recommendation:
        override = inc.recommendation is not system
        lines += ["", f"Analyst recommendation: {inc.recommendation.label}"
                      + (" (differs from system)" if override else "") + f" - by {one_line(inc.submitted_by)}"]
        if inc.justification:
            lines.append(f"Justification: {one_line(inc.justification)}")
        if inc.analyst_note:
            lines.append(f"Analyst note: {one_line(inc.analyst_note)}")
        if system and inc.system_at_submission and inc.system_at_submission is not system:
            lines.append(f"Note: the system recommendation changed from {inc.system_at_submission.label} "
                         f"to {system.label} after this was submitted.")
    lines += ["", f"Customer impact: {CUSTOMER_IMPACT_UNKNOWN} - {IMPACT_BASIS}.", "",
              f"Evidence ({len(inc.reviewed_alert_ids)} of {len(alerts)} reviewed):"]
    for a in alerts:
        mark = "x" if a.alert_id in inc.reviewed_alert_ids else " "
        lines.append(f"  [{mark}] {a.alert_id}  {a.timestamp:%H:%M:%S}  {a.severity.name:<8} "
                     f"{a.source:<15} {a.resource_id}  {a.title}")
    if inc.decided_by:
        verb = "Approved" if inc.status is Status.APPROVED else "Returned"
        lines += ["", f"{verb} by {one_line(inc.decided_by)}"
                  + (f": {one_line(inc.decision_comment)}" if inc.decision_comment else "")]
    lines += ["", "Decision history (UTC, append-only ledger):"]
    for e in inc.events:
        lines.append(f"  {'#' + str(e['seq']):<4} {_history_time(e['at'])}  [{one_line(e['actor_role'])}] "
                     f"{one_line(e['actor'])} {one_line(e['action'])}" + (f": {e['detail']}" if e["detail"] else ""))
    v = store.ledger.verify(inc.country)
    if v.ok:
        lines.append(f"Chain verified (tamper-evident, not tamper-proof): {inc.country} chain, {v.entries} entries.")
    else:
        lines.append(f"CHAIN VERIFICATION FAILED at seq {v.first_bad_seq} ({inc.country} chain, "
                     f"tamper-evident check): {v.reason}.")
    return "\n".join(lines)
