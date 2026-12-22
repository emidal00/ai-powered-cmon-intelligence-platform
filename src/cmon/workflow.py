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

Nothing is sent anywhere: "submitted" means waiting in the approval queue.
Customer impact stays UNKNOWN because the alerts carry no impact data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable

from cmon.briefing import Briefing, CUSTOMER_IMPACT_UNKNOWN, GroupBriefing, IMPACT_BASIS, Recommendation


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
    events: list[dict[str, str]] = field(default_factory=list)


def incident_id_for(group_ids: tuple[str, ...]) -> str:
    """Deterministic incident ID: FNV-1a (32-bit) of the sorted group IDs.

    The browser preview computes the same ID, so both show identical IDs.
    """
    h = 0x811C9DC5
    for byte in "|".join(sorted(group_ids)).encode("utf-8"):
        h = ((h ^ byte) * 0x01000193) & 0xFFFFFFFF
    return f"INC-{h:08X}"


def _clean(text: object) -> str:
    if text is None:
        return ""
    if not isinstance(text, str):
        raise WorkflowError("text fields must be strings")
    return text.strip()


def same_person(a: str | None, b: str | None) -> bool:
    """Names match ignoring case and runs of spaces ("Ann  Lee" == "ann lee").

    Uses lower() rather than casefold() so the browser preview, which has no
    casefold, applies exactly the same rule.
    """
    norm = lambda n: " ".join((n or "").split()).lower()
    return bool(norm(a)) and norm(a) == norm(b)


def _id_list(values: object, what: str) -> list[str]:
    if not isinstance(values, (list, tuple)) or not all(isinstance(v, str) for v in values):
        raise WorkflowError(f"{what} must be a list of strings")
    return list(values)


class IncidentStore:
    """Holds the current briefing and the incidents opened from it."""

    def __init__(self, briefing: Briefing, clock: Callable[[], datetime] | None = None) -> None:
        self.briefing = briefing
        self.items: dict[str, GroupBriefing] = {i.group.group_id: i for i in briefing.items}
        self._order = {gid: n for n, gid in enumerate(self.items)}
        self.incidents: dict[str, Incident] = {}
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    # -- helpers ---------------------------------------------------------------

    def _now(self) -> datetime:
        return self._clock().astimezone(timezone.utc).replace(microsecond=0)

    def _log(self, inc: Incident, actor: str, action: str, detail: str = "") -> None:
        inc.events.append({"at": self._now().isoformat(), "actor": actor, "action": action, "detail": detail})

    def get(self, incident_id: str) -> Incident:
        try:
            return self.incidents[incident_id]
        except KeyError:
            raise WorkflowError(f"unknown incident: {incident_id}") from None

    def incident_for_group(self, group_id: str) -> Incident | None:
        return next((i for i in self.incidents.values() if group_id in i.group_ids), None)

    def group_items(self, inc: Incident) -> list[GroupBriefing]:
        # Same order as the briefing: strongest recommendation first.
        return [self.items[g] for g in sorted(inc.group_ids, key=self._order.__getitem__)]

    def alert_ids(self, inc: Incident) -> list[str]:
        return [a for item in self.group_items(inc) for a in item.group.alert_ids]

    def system_recommendation(self, inc: Incident) -> Recommendation:
        return min((i.recommendation for i in self.group_items(inc)), key=lambda r: r.priority)

    @staticmethod
    def _require_actor(actor: str, role: str) -> str:
        actor = " ".join(_clean(actor).split())
        if not actor:
            raise WorkflowError(f"{role} name is required")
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
        if incident_id in self.incidents:
            raise WorkflowError(f"incident {incident_id} already exists")
        inc = Incident(incident_id=incident_id, country=countries[0], group_ids=ids,
                       created_by=analyst, created_at=self._now())
        self.incidents[incident_id] = inc
        self._log(inc, analyst, "opened", f"{len(ids)} group(s), {len(self.alert_ids(inc))} alert(s)")
        return inc

    def review(self, incident_id: str, alert_ids: list[str], analyst: str, reviewed: bool = True) -> Incident:
        inc = self.get(incident_id)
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
        if reviewed:
            inc.reviewed_alert_ids |= set(alert_ids)
        else:
            inc.reviewed_alert_ids -= set(alert_ids)
        if changed:
            self._log(inc, analyst, "reviewed" if reviewed else "unmarked", ", ".join(changed))
        return inc

    def submit(self, incident_id: str, analyst: str, recommendation: Recommendation | str,
               justification: str = "", note: str = "") -> Incident:
        inc = self.get(incident_id)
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
        justification = _clean(justification)
        if rec is not system and not justification:
            raise WorkflowError(
                f"a justification is required to recommend {rec.label} instead of the system's {system.label}")
        inc.recommendation, inc.justification, inc.analyst_note = rec, justification, _clean(note)
        inc.status, inc.submitted_by = Status.PENDING_APPROVAL, analyst
        inc.decided_by, inc.decision_comment = None, ""
        self._log(inc, analyst, "submitted", rec.label + (" (overrides system)" if rec is not system else ""))
        return inc

    def decide(self, incident_id: str, approver: str, approve: bool, comment: str = "") -> Incident:
        inc = self.get(incident_id)
        approver = self._require_actor(approver, "approver")
        if not isinstance(approve, bool):
            raise WorkflowError("approve must be true or false")
        if inc.status is not Status.PENDING_APPROVAL:
            raise WorkflowError(f"incident {inc.incident_id} is not waiting for approval")
        if same_person(approver, inc.submitted_by) or same_person(approver, inc.created_by):
            raise WorkflowError("the approver must be a different person from the analyst who opened or submitted it")
        comment = _clean(comment)
        if not approve and not comment:
            raise WorkflowError("a comment is required when returning an incident")
        inc.status = Status.APPROVED if approve else Status.RETURNED
        inc.decided_by, inc.decision_comment = approver, comment
        self._log(inc, approver, "approved" if approve else "returned", comment)
        return inc

    # -- output ----------------------------------------------------------------

    def incident_to_dict(self, inc: Incident) -> dict[str, Any]:
        system = self.system_recommendation(inc)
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
            "system_recommendation": system.value,
            "recommendation": inc.recommendation.value if inc.recommendation else None,
            "justification": inc.justification,
            "analyst_note": inc.analyst_note,
            "submitted_by": inc.submitted_by,
            "decided_by": inc.decided_by,
            "decision_comment": inc.decision_comment,
            "customer_impact": CUSTOMER_IMPACT_UNKNOWN,
            "events": list(inc.events),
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
            "groups": groups,
            "incidents": [self.incident_to_dict(i) for i in incidents],
        }


def render_incident_briefing(store: IncidentStore, inc: Incident) -> str:
    """Plain-text incident briefing, as an approver would read it. Times are UTC."""
    items = store.group_items(inc)
    alerts = sorted((a for i in items for a in i.group.alerts), key=lambda a: (a.timestamp, a.alert_id))
    system = store.system_recommendation(inc)
    first, last = alerts[0].timestamp, alerts[-1].timestamp
    lines = [
        f"CMON INCIDENT BRIEFING {inc.incident_id}  [{inc.status.label}]",
        f"Country: {inc.country}   Opened by {inc.created_by} at {inc.created_at:%Y-%m-%d %H:%M} UTC",
        f"Scope: {len(items)} alert group(s), {len(alerts)} original alert(s), "
        f"{first:%H:%M:%S}-{last:%H:%M:%S} UTC",
        "",
        f"System recommendation: {system.label}",
    ]
    for i in items:
        g = i.group
        lines.append(f"  - {g.resource_id} ({g.category.value}): {g.lead_alert.title}; "
                     f"{g.count} alert(s), max {g.max_severity.name}; {i.recommendation.label}. {i.reason}")
    if inc.recommendation:
        override = inc.recommendation is not system
        lines += ["", f"Analyst recommendation: {inc.recommendation.label}"
                      + (" (differs from system)" if override else "") + f" - by {inc.submitted_by}"]
        if inc.justification:
            lines.append(f"Justification: {inc.justification}")
        if inc.analyst_note:
            lines.append(f"Analyst note: {inc.analyst_note}")
    lines += ["", f"Customer impact: {CUSTOMER_IMPACT_UNKNOWN} - {IMPACT_BASIS}.", "",
              f"Evidence ({len(inc.reviewed_alert_ids)} of {len(alerts)} reviewed):"]
    for a in alerts:
        mark = "x" if a.alert_id in inc.reviewed_alert_ids else " "
        lines.append(f"  [{mark}] {a.alert_id}  {a.timestamp:%H:%M:%S}  {a.severity.name:<8} "
                     f"{a.source:<15} {a.resource_id}  {a.title}")
    if inc.decided_by:
        verb = "Approved" if inc.status is Status.APPROVED else "Returned"
        lines += ["", f"{verb} by {inc.decided_by}" + (f": {inc.decision_comment}" if inc.decision_comment else "")]
    trail = [e for e in inc.events if e["action"] in ("opened", "submitted", "returned", "approved")]
    if trail:
        lines += ["", "History (UTC):"]
        for e in trail:
            at = datetime.fromisoformat(e["at"]).astimezone(timezone.utc)
            lines.append(f"  {at:%Y-%m-%d %H:%M}  {e['actor']} {e['action']}" + (f": {e['detail']}" if e["detail"] else ""))
    return "\n".join(lines)
