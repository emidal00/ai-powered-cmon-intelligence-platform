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
from typing import TYPE_CHECKING, Any, Callable, Iterable, Mapping

from cmon.briefing import Briefing, CUSTOMER_IMPACT_UNKNOWN, GroupBriefing, IMPACT_BASIS, Recommendation
from cmon.followup import (DEFAULT_THRESHOLDS, SYSTEM_ACTOR, TRIGGER_TABLE, RecordComparison, Trigger, compare,
                           new_alert_ids_for, reference_changes, thresholds_from_snapshot)
from cmon.labels import Label, Statement
from cmon.ledger import TAMPER_NOTE, Ledger, LedgerEntry, LedgerImmutableError, canonical_json, sha256_hex
from cmon.lifecycle import STATE_TEXT, EpisodeState
from cmon.review import TIER_RULES_REF, TIER_TEXT, ReviewTier, highest_tier, highlighted_alert_ids, override_direction
from cmon.review import classes_to_dict
from cmon.models import Severity

if TYPE_CHECKING:  # interface I-11, provided by cmon.intelligence
    from cmon.intelligence import CountryReport, SituationAssessment


class Status(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    RETURNED = "returned"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").capitalize()


EDITABLE = (Status.DRAFT, Status.RETURNED)


OPEN_ATTEMPT = "open-attempt"  # pseudo-record for refused opens (sprint-plan 9.4 O-6)
OUT_OF_SCOPE = "out-of-scope"  # pseudo-record in the SERVING chain for foreign requests (A-4, 9.7.5 Q17)
SCOPE_HASH_HEX = 16  # truncated SHA-256 length of a hashed foreign ID (W6e-Q6)


def scope_hash(country: str, any_id: str) -> str:
    """Truncated SHA-256 of (country, ID), joined by U+001F, for a foreign ID that must not be
    stored raw in the serving country's chain (A-4). QA recomputes it from ("XB", ID)."""
    return sha256_hex(f"{country}\x1f{any_id}")[:SCOPE_HASH_HEX]
BRIEFING_ONLY_TIER_REASON = "briefing-only dataset; no tier computed"  # sprint-plan 9.4 O-4, R2.7
BRIEFING_ONLY_REASON = Statement(
    Label.DERIVED, "No situation assessment for this dataset (briefing only): every alert is reviewed individually",
    (TIER_RULES_REF,), "TIER")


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
    # Risk-based review (I-10, I-13).
    tier: ReviewTier | None = None
    tier_reasons: tuple[dict[str, Any], ...] = ()
    highlighted_alert_ids: tuple[str, ...] = ()
    group_covered_alert_ids: set[str] = field(default_factory=set)
    # Equivalence-class reviews (SD-2/SD-7, W7c): members covered, representatives shown in full,
    # and one dict per class action {group_id, class_key, chunk_index, by, at, covered}.
    class_covered_alert_ids: set[str] = field(default_factory=set)
    class_representatives: set[str] = field(default_factory=set)
    class_reviews: tuple[dict[str, Any], ...] = ()
    review_needed: str = ""            # why the incident went back to review (R3.8)
    override_direction: str = "none"   # of the latest submission: none | up | down
    calls: tuple[dict[str, Any], ...] = ()      # administrator_called entries
    follow_up: dict[str, Any] | None = None     # follow_up_complete entry
    situation_key: str | None = None
    rejected_group_ids: tuple[str, ...] = ()
    # Every analyst who submitted any version (R2.9) and the alerts the latest submission covered (R3.17).
    submitters: tuple[str, ...] = ()
    submitted_alert_ids: tuple[str, ...] = ()
    # Independence (R2.9 as decided in SD-9, sprint-plan 9.7.3): the human who initiated the
    # record (None when cmon-system opened it) and every (actor, action) that prepared it.
    initiator: str | None = None
    preparers: tuple[tuple[str, str], ...] = ()
    # Linked follow-up review (SD-4b, SD-8; sprint-plan 9.5.2, 9.6.6).
    follow_up_of: str | None = None
    carried_reviewed_ids: tuple[str, ...] = ()
    related_not_included: tuple[dict[str, Any], ...] = ()
    follow_ups_required: tuple[dict[str, Any], ...] = ()   # follow_up_required entries on this record
    follow_up_triggers: tuple[dict[str, Any], ...] = ()    # follow_up_trigger entries on this record
    last_submitted_seq: int = 0


# Human entries that do not "prepare" a record (sprint-plan 9.7.3): a returner acts as an
# approver, a call never disqualifies anyone (SD-1), and follow_up_complete comes after approval.
# "opened" is "initiated" and "submitted" is "submitted"; every other human entry prepares.
NOT_PREPARING = frozenset({"opened", "submitted", "returned", "approved", "administrator_called",
                           "follow_up_complete", "access_denied"})


RULE_1R = "Rule 1R"
RULE_1R_REASON = "Situation: MONITOR under Rule 1R (all recovery checks passed; see checklist)"
ESCALATION_BANNER = "Administrator call recommended now; no approval is needed to call. CMON sends nothing."


def follow_up_id_for(parent_id: str, group_ids: tuple[str, ...]) -> str:
    """Deterministic ID of a system-opened follow-up: never equal to the parent's ID, even with
    the same groups, because the parent ID is part of the hashed key."""
    return incident_id_for((f"follow-up-of:{parent_id}", *group_ids))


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
# Static tables (Unicode 15.1), identical in index.html, so Python and the browser agree
# whatever Unicode version each runtime ships. No network.
# General category Cf (format characters):
_CF = ("\u00ad\u0600-\u0605\u061c\u06dd\u070f\u0890\u0891\u08e2\u180e\u200b-\u200f\u202a-\u202e"
       "\u2060-\u2064\u2066-\u206f\ufeff\ufff9-\ufffb\U000110bd\U000110cd\U00013430-\U0001343f"
       "\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0001\U000e0020-\U000e007f")
_CC = "\x00-\x1f\x7f-\x9f"
# Default_Ignorable_Code_Point, plus the braille blank U+2800, which also renders as nothing.
_IGNORABLE = ("\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e"
              "\u2060-\u206f\u2800\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufff8\U0001bca0-\U0001bca3"
              "\U0001d173-\U0001d17a\U000e0000-\U000e0fff")
_JOINERS = "\u200c\u200d"  # ZWNJ, ZWJ: part of how some names are written (L1)
_CF_NO_JOINERS = _CF.replace("\u200b-\u200f", "\u200b\u200e\u200f")
_NAME_DROP = re.compile(f"[{_CC}{_CF_NO_JOINERS}]")
_EDGE_JOINER = re.compile(f"(^|(?<= ))[{_JOINERS}]+|[{_JOINERS}]+(?= |$)")
_KEY_DROP = re.compile(f"[{_CF}{_IGNORABLE}]")
# Blank-rendering fillers that count as a space in person_key (R2.9 W6f, QA W10b3-01).
_FILLER = re.compile("[\u115f\u1160\u3164\uffa0\u2800]")
# Escaped in briefing lines: controls and format characters except ZWNJ/ZWJ (L1, L3).
_HIDDEN = re.compile(f"[\x00-\x08\x0e-\x1f\x7f-\x9f{_CF_NO_JOINERS}]")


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
    control and format characters (Unicode Cc, Cf, e.g. zero-width space) are removed.
    ZWNJ and ZWJ are kept inside a word, where some scripts need them (L1)."""
    name = _WS_RUN.sub(" ", name)
    name = _EDGE_JOINER.sub("", _WS_RUN.sub(" ", _NAME_DROP.sub("", name)).strip(" "))
    return _WS_RUN.sub(" ", name).strip(" ")


def person_key(name: str | None) -> str:
    """Comparison form for the four-eyes rule: NFKC, every Default_Ignorable_Code_Point
    (variation selectors, Hangul fillers, CGJ, ZWJ/ZWNJ...) and the braille blank removed,
    then clean_name, then lower(). The blank fillers U+115F, U+1160, U+3164, U+FFA0 and
    U+2800 become a space first (W10b3-01), so a name made only of them is still empty. Cross-script look-alikes (Cyrillic "А", Greek "Α",
    dotted "İ") are not folded: a documented known limit of typed names (R2.9).

    NFKC folds look-alikes such as full-width "Ａｎａ" to "Ana". lower() rather
    than casefold() so the browser preview applies exactly the same rule.
    """
    # W10b3-01 (R2.9, W6f): a blank-rendering filler counts as a space, so "Ana" U+2800 "Lee"
    # has the same key as "Ana Lee". Replaced before and after NFKC (which maps U+3164 and
    # U+FFA0 to U+1160); zero-width format characters are still removed.
    name = _KEY_DROP.sub("", _FILLER.sub(" ", name or ""))
    return clean_name(_KEY_DROP.sub("", _FILLER.sub(" ", unicodedata.normalize("NFKC", name)))).lower()


_SYSTEM_KEYS = frozenset({"system", "cmonsystem"})


def is_system_name(name: str | None) -> bool:
    """W10d-03: a typed name that normalises to a system actor name ("System", " SYSTEM ",
    "cmon-system", "CMON System", "cmon_system"...) once case, spacing and the separators
    - _ . are ignored. Such a name is refused for every human action (R12.18)."""
    return re.sub(r"[\s\-_.]", "", person_key(name)) in _SYSTEM_KEYS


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
        return (f"{len(payload['group_ids'])} group(s), {len(payload['alert_ids'])} alert(s)"
                + (f"; follow-up of {payload['follow_up_of']}" if payload.get("follow_up_of") else ""))
    if action == "follow_up_required":
        return f"{', '.join(payload['codes'])}; follow-up record {payload['follow_up_record_id']}"
    if action == "follow_up_trigger":
        return f"{', '.join(payload['codes'])} (follow-up of {payload['follow_up_of']})"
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
        if payload.get("override_direction", "none") != "none":
            text += f"; override: {payload['override_direction']}grade"
        return text
    if action in ("returned", "approved"):
        return one_line(payload["comment"])
    if action == "tier_assigned":
        text = f"tier {payload['tier']} ({TIER_TEXT[ReviewTier(payload['tier'])]}): " + "; ".join(
            [one_line(r["text"]) for r in payload["reasons"]] or [one_line(payload.get("reason", ""))])
        return text + (f"; review needed: {one_line(payload['review_needed'])}" if payload.get("review_needed") else "")
    if action == "review_needed":
        return one_line(payload["reason"])
    if action == "group_reviewed":
        return (f"{payload['group_id']}: covered {', '.join(payload['covered_alert_ids']) or 'no further alerts'}"
                + (f" (equivalent evidence, class {payload['chunk_index'] + 1} of its signature, representative "
                   f"{payload['representative_alert_id']})" if payload.get("basis") == "equivalent_evidence" else ""))
    if action == "administrator_called":
        return (f"call at {_history_time(payload['at'])} UTC" + (f"; note: {one_line(payload['note'])}" if payload["note"] else "")
                + (f"; recorded on a broken chain (first bad seq {payload['chain_broken_at']})"
                   if "chain_broken_at" in payload else "")
                + (f" in side log {payload['side_log']}" if "side_log" in payload else ""))
    if action == "follow_up_complete":
        return f"external reference {one_line(payload['external_ref'])}"
    if action == "lifecycle_changed":
        st = lambda v: STATE_TEXT[EpisodeState(v)] if v else "new"
        return (f"{payload['episode_id']} {st(payload['from_state'])} -> {st(payload['to_state'])} at "
                f"{_history_time(payload['at'])} UTC ({one_line(payload['cause'])}; {payload['alert_id']})")
    if action == "correlation_rejected" and payload.get("removed"):
        return f"removed {', '.join(payload['group_ids'])}; reason: {one_line(payload['reason'])}"
    if action in ("correlation_accepted", "correlation_rejected"):
        return f"{payload['situation_key']}: {', '.join(payload['group_ids']) or 'none'}"
    if action == "candidates_snapshot":
        return f"{payload['situation_key']}: {len(payload['candidates'])} candidate(s)"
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
    op = opened.payload
    inc.initiator = None if opened.actor_role == "system" else opened.actor
    if op.get("follow_up_of"):
        inc.follow_up_of = op["follow_up_of"]
        inc.carried_reviewed_ids = tuple(op.get("carried_reviewed_ids", ()))
        inc.related_not_included = tuple(dict(r) for r in op.get("related_not_included", ()))
        inc.situation_key = op.get("situation_key")
    for e in entries:
        p = e.payload
        if e.actor_role != "system" and e.action not in NOT_PREPARING:
            inc.preparers += () if (e.actor, e.action) in inc.preparers else ((e.actor, e.action),)
        if e.action == "system_recommended":
            inc.system_recommendation = Recommendation(p["recommendation"])
            inc.group_ids = tuple(p["group_ids"])
        elif e.action == "reviewed":
            if p["reviewed"]:
                inc.reviewed_alert_ids |= set(p["alert_ids"])
            else:
                inc.reviewed_alert_ids -= set(p["alert_ids"])
        elif e.action == "group_reviewed":
            inc.group_covered_alert_ids |= set(p["covered_alert_ids"])
            if p.get("basis") == "equivalent_evidence":  # absent basis reads as "whole_group" (legacy)
                inc.class_covered_alert_ids |= set(p["covered_alert_ids"])
                inc.class_representatives.add(p["representative_alert_id"])
                inc.class_reviews += ({"group_id": p["group_id"], "class_key": p["class_key"],
                                       "chunk_index": p["chunk_index"], "by": e.actor, "at": e.at,
                                       "covered": tuple(p["covered_alert_ids"]), "tier": p.get("tier")},)
        elif e.action == "tier_assigned":
            inc.tier = ReviewTier(p["tier"])
            inc.tier_reasons = tuple(dict(r) for r in p["reasons"])
            inc.highlighted_alert_ids = tuple(p["highlighted_alert_ids"])
            if p.get("review_needed"):  # ledgers written before O-5
                inc.review_needed = p["review_needed"]
        elif e.action == "review_needed":
            inc.review_needed = p["reason"]
        elif e.action == "submitted":
            inc.recommendation = Recommendation(p["recommendation"])
            inc.justification, inc.analyst_note = p["justification"], p["note"]
            inc.system_at_submission = Recommendation(p["system_recommendation"])
            inc.override_direction = p.get("override_direction", "none")
            inc.submitters += () if e.actor in inc.submitters else (e.actor,)
            inc.submitted_alert_ids = tuple(p.get("alert_ids", ()))
            inc.last_submitted_seq = e.seq
            inc.status, inc.submitted_by = Status.PENDING_APPROVAL, e.actor
            inc.decided_by, inc.decision_comment, inc.review_needed = None, "", ""
        elif e.action in ("returned", "approved"):
            inc.status = Status.APPROVED if e.action == "approved" else Status.RETURNED
            inc.decided_by, inc.decision_comment = e.actor, p["comment"]
        elif e.action == "administrator_called":
            inc.calls += ({"actor": e.actor, "at": p["at"], "note": p["note"], "recorded_at": e.at,
                           "chain_broken_at": p.get("chain_broken_at"),
                           **({"side_log": p["side_log"]} if p.get("side_log") else {})},)
        elif e.action == "follow_up_complete":
            inc.follow_up = {"actor": e.actor, "external_ref": p["external_ref"], "at": e.at}
        elif e.action == "correlation_accepted":
            inc.situation_key = p["situation_key"]
        elif e.action == "correlation_rejected":
            if p.get("removed"):  # remove_groups (9.6.6 Q5): added to the groups rejected at opening
                inc.rejected_group_ids += tuple(g for g in p["group_ids"] if g not in inc.rejected_group_ids)
            else:
                inc.rejected_group_ids = tuple(p["group_ids"])
        elif e.action == "follow_up_required":
            inc.follow_ups_required += ({**e.to_dict()["payload"], "seq": e.seq, "at": e.at},)
        elif e.action == "follow_up_trigger":
            inc.follow_up_triggers += ({**e.to_dict()["payload"], "seq": e.seq, "at": e.at},)
    inc.events = [_event(e) for e in entries]
    inc.history = entries
    return inc


class IncidentStore:
    """Holds the current briefing, the decision ledger and the incidents opened from it.

    The ledger is the record. ``Incident`` objects are projections of it and
    are recomputed from the ledger after every action and on every read.
    """

    def __init__(self, briefing: Briefing, clock: Callable[[], datetime] | None = None,
                 ledger: Ledger | None = None, roles: Mapping[str, frozenset[str]] | None = None) -> None:
        # Situation data (from_report); empty for briefing-only datasets.
        self.report: "CountryReport | None" = None
        # The scenario this store was built from (snapshot, variant), for the page's storage scope (S1-36).
        self.scenario: dict[str, str] = {}
        self._assessments: dict[str, "SituationAssessment"] = {}
        self._situation_of: dict[str, str] = {}
        self.roles = _normalise_roles(roles)
        self._set_briefing(briefing)
        self.ledger = ledger if ledger is not None else Ledger()
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        # incident_id -> projection object (kept so callers holding it see updates).
        self._incidents: dict[str, Incident] = {}
        # Refused HTTP change attempts: incident_id -> (time of last logged one, attempts not logged since).
        self._refusals: dict[str, tuple[datetime, int]] = {}
        self._scope_refusals: dict[tuple[str, str], tuple[datetime, int]] = {}
        self.follow_up_thresholds: Any = None
        self._live_groups: dict[str, tuple[str, ...]] = {}
        self.reassess: Callable[[tuple[str, ...], datetime | None], Any] | None = None
        for e in self.ledger.entries():
            if e.action == "opened" and e.incident_id not in self._incidents:
                self._incidents[e.incident_id] = self._placeholder(e)
                self._refresh(e.incident_id)
        self._follow_approved()

    def _set_briefing(self, briefing: Briefing) -> None:
        self.briefing = briefing
        self.items: dict[str, GroupBriefing] = {i.group.group_id: i for i in briefing.items}
        self._order = {gid: n for n, gid in enumerate(self.items)}
        # Per-group tier and reasons from the situation assessment. A briefing-only
        # dataset (no catalogue, no assessment) keeps today's rule: full review.
        self._group_tier: dict[str, tuple[ReviewTier, tuple[Statement, ...]]] = {}
        for gid in self.items:
            a = self._assessments.get(self._situation_of.get(gid, ""))
            if a is not None:
                self._group_tier[gid] = (ReviewTier(a.review_tier), tuple(a.tier_reasons))
            else:
                self._group_tier[gid] = (ReviewTier.C, (BRIEFING_ONLY_REASON,))

    @classmethod
    def from_report(cls, report: "CountryReport", ledger: Ledger | None = None,
                    roles: Mapping[str, frozenset[str]] | None = None,
                    clock: Callable[[], datetime] | None = None, thresholds: Any = None,
                    reassess: Callable[[tuple[str, ...], datetime | None], Any] | None = None) -> "IncidentStore":
        """A store for one country's report: groups, situations and their tiers (I-13).

        ``thresholds``: overrides the follow-up materiality thresholds (SD-8); by default they
        come from each snapshot's ``follow_up_thresholds`` (Tala's resolver, W8d). ``reassess(alert_ids, as_of)``: returns this
        country's report for those alerts under the current reference data, used for the
        re-assessed baseline B' (sprint-plan 9.7.2); without it the fallback gate applies."""
        store = cls.__new__(cls)
        store.report = report
        store._assessments = {a.situation.situation_key: a for a in report.assessments}
        store._situation_of = {g: a.situation.situation_key for a in report.assessments for g in a.situation.group_ids}
        countries = {g.country for g in report.groups} | {report.country}
        if len(countries) > 1:
            raise WorkflowError(f"a report store holds one country, got {', '.join(sorted(countries))}")
        store.roles = _normalise_roles(roles)
        store._set_briefing(report.briefing)
        store.ledger = ledger if ledger is not None else Ledger()
        store._clock = clock or (lambda: datetime.now(timezone.utc))
        store._incidents, store._refusals, store._scope_refusals = {}, {}, {}
        store.follow_up_thresholds = thresholds
        store._live_groups = {}
        store.reassess = reassess
        for e in store.ledger.entries(country=report.country):
            if e.action == "opened" and e.incident_id not in store._incidents:
                store._incidents[e.incident_id] = store._placeholder(e)
                store._refresh(e.incident_id)
        store._follow_approved()
        return store

    def _follow_approved(self) -> None:
        """After a rebuild from the ledger, map each approved record to the current groups that
        hold its approval-time alerts (in memory only, R12.1; ba-w6-notes 10.3 conditions 1-2)."""
        where = {a: i.group.group_id for i in self.briefing.items for a in i.group.alert_ids}
        for iid, inc in self._incidents.items():
            if inc.status is Status.APPROVED and not self.alert_ids(inc):
                gids = tuple(sorted({where[a] for a in inc.submitted_alert_ids if a in where}))
                if gids:
                    self._live_groups[iid] = gids
                    self._refresh(iid)

    # -- review tiers ----------------------------------------------------------

    def group_tier(self, group_id: str) -> tuple[ReviewTier, tuple[Statement, ...]]:
        return self._group_tier[group_id]

    def _tier_payload(self, group_ids: Iterable[str], extra_reason: Statement | None = None,
                      force: ReviewTier | None = None) -> dict[str, Any]:
        gids = [i.group.group_id for i in self._items_for(group_ids)]
        tiers = [self._group_tier[g][0] for g in gids] + ([force] if force else [])
        tier = highest_tier(tiers)
        reasons: list[dict[str, Any]] = []
        for g in gids:
            for st in self._group_tier[g][1]:
                if self._group_tier[g][0] is tier and st.to_dict() not in reasons:
                    reasons.append(st.to_dict())
        if extra_reason is not None:
            reasons.append(extra_reason.to_dict())
        return {"tier": tier.value, "reasons": reasons,
                "highlighted_alert_ids": list(highlighted_alert_ids([self.items[g].group for g in gids]))}

    def _record_tier(self, inc_id: str, country: str, payload: dict[str, Any], last: LedgerEntry | None,
                     review_needed: str = "") -> bool:
        if review_needed:
            payload = {**payload, "review_needed": review_needed}
        if last is not None and dict(last.to_dict()["payload"]) == payload:
            return False
        self._append(inc_id, country, SYSTEM_ACTOR, "system", "tier_assigned", payload)
        return True

    def review_gaps(self, inc: Incident) -> tuple[list[str], list[str]]:
        """(alerts that must still be reviewed individually, alerts still not covered at all)."""
        alerts = self.alert_ids(inc)
        tier = inc.tier or ReviewTier.C
        indiv = inc.reviewed_alert_ids | self.carried_counted(inc, tier)
        covered = indiv | inc.group_covered_alert_ids
        if tier is ReviewTier.C:
            must = alerts
            indiv = indiv | inc.class_covered_alert_ids  # SD-7: one action per eligible class covers its members
        elif tier is ReviewTier.B:
            must = [a for a in alerts if a in inc.highlighted_alert_ids]
            indiv = indiv | inc.class_representatives  # a class representative is shown in full
        else:
            must = []
        return [a for a in must if a not in indiv], [a for a in alerts if a not in covered]

    # -- equivalence classes (SD-2/SD-7, W7c) --------------------------------------

    def group_classes(self, group_id: str) -> tuple[Any, ...] | None:
        """The current evidence classes of a group (Tala's ``classes_for_group`` via the report), or None
        when there is no report or the report's classes no longer match the group's members."""
        if self.report is None or group_id not in self.items:
            return None
        classes = tuple(getattr(self.report, "classes", {}).get(group_id, ()))
        members = {a for c in classes for a in c.member_alert_ids}
        if not classes or members != set(self.items[group_id].group.alert_ids):
            return None
        return classes

    def classes_reviewed(self, inc: Incident) -> list[dict[str, Any]]:
        """``classes_reviewed`` (api-contracts 3.4): one entry per class action, stale when the class now
        has members the action did not cover, or no longer exists (R3.11 per class)."""
        out = []
        for r in inc.class_reviews:
            stale = False
            if self.report is not None:
                # A reviewed group whose ID is gone (its members changed, so a new group ID) is stale too.
                cur = self.group_classes(r["group_id"])
                now = next((c for c in cur or () if c.class_key == r["class_key"]
                            and c.chunk_index == r["chunk_index"]), None)
                stale = now is None or bool(set(now.member_alert_ids) - set(r["covered"]))
            out.append({"group_id": r["group_id"], "class_key": r["class_key"], "chunk_index": r["chunk_index"],
                        "by": r["by"], "at": r["at"], "stale": stale})
        return out

    def review_class(self, incident_id: str, group_id: str, class_key: str, chunk_index: int,
                     shown_alert_ids: list[str], analyst: str) -> Incident:
        """One review action for one eligible equivalence class, in every tier (SD-7, 9.7.1, R13).
        It covers every member and shows the representative in full. Refusals are shown and not
        logged (9.7.5 Q2): unknown group, no classes, stale or unknown class key, ineligible class,
        CRITICAL member, or shown alerts that differ from the class (R3.11)."""
        inc = self._get_for_action(incident_id)
        analyst = self._require_actor(analyst, "analyst")
        shown = _id_list(shown_alert_ids, "shown_alert_ids")
        self._require_comparable_name(analyst, "analyst", inc.country, incident_id, "review class")
        self._check_scope(analyst, inc.country, incident_id, "review class", "analyst")
        self._refuse_system_actor(inc.country, incident_id, analyst, "analyst", "review class")
        self._require_intact_chain(inc, analyst, "analyst", "review class")
        self._require_editable(inc)
        if group_id not in inc.group_ids or group_id not in self.items:
            raise WorkflowError(f"group {group_id} is not in incident {incident_id}")
        if not isinstance(class_key, str) or isinstance(chunk_index, bool) or not isinstance(chunk_index, int):
            raise WorkflowError("class_key must be text and chunk_index a whole number")
        classes = self.group_classes(group_id)
        if classes is None:
            raise WorkflowError(f"group {group_id} has no current evidence classes; review its alerts individually")
        cls = next((c for c in classes if c.class_key == class_key and c.chunk_index == chunk_index), None)
        if cls is None:
            raise WorkflowError(f"Class changed: this class of group {group_id} no longer exists; reload the group")
        if not cls.eligible:
            raise WorkflowError(f"{cls.representative_alert_id} must be reviewed individually: "
                                + "; ".join(cls.ineligible_reasons))
        sev = {a.alert_id: a.severity for a in self.items[group_id].group.alerts}
        critical = [a for a in cls.member_alert_ids if sev[a] is Severity.CRITICAL]
        if critical:  # SD-10: CRITICAL is always reviewed individually, whatever a profile says
            raise WorkflowError(f"CRITICAL alerts are always reviewed individually: {', '.join(critical)}")
        new = [a for a in cls.member_alert_ids if a not in shown]
        gone = [a for a in shown if a not in cls.member_alert_ids]
        if new:
            raise WorkflowError(f"Group changed: {len(new)} new alerts")  # the R3.11 message (R13.8 b)
        if gone:
            raise WorkflowError(f"Class changed: {len(gone)} alerts no longer in the class")
        tier = inc.tier or ReviewTier.C
        for r in inc.class_reviews:  # R13.7/R13.8/R2.8 (Abd): a repeat that adds no coverage is refused, not logged
            if (r["group_id"], r["class_key"], r["chunk_index"]) == (group_id, class_key, chunk_index) \
                    and set(cls.member_alert_ids) <= set(r["covered"]) \
                    and not (tier is ReviewTier.C and r["tier"] != ReviewTier.C.value):  # R13.10 re-review allowed
                raise WorkflowError(f"Already reviewed: class {class_key} covers {len(cls.member_alert_ids)} alerts")
        self._append(inc.incident_id, inc.country, analyst, "analyst", "group_reviewed", {
            "group_id": group_id, "basis": "equivalent_evidence", "class_key": class_key,
            "chunk_index": chunk_index, "representative_alert_id": cls.representative_alert_id,
            "covered_alert_ids": list(cls.member_alert_ids), "tier": tier.value, "shown_alert_ids": shown})
        return self._refresh(incident_id)

    # -- lifecycle (R1.6) -------------------------------------------------------

    def _record_lifecycle(self, incident_id: str) -> int:
        """Add one ``lifecycle_changed`` entry per episode transition not yet recorded
        for this record. A recomputation with no new transition adds nothing."""
        if self.report is None:
            return 0
        inc = self._refresh(incident_id)
        if inc.status is Status.APPROVED:
            return 0  # R12.1: nothing is added to an approved record after approval
        seen = {(e.payload["episode_id"], e.payload["at"], e.payload["to_state"], e.payload["alert_id"])
                for e in inc.history if e.action == "lifecycle_changed"}
        added = 0
        mine = set(inc.group_ids)
        for ep in sorted(self.report.episodes, key=lambda e: e.episode_id):
            if not mine & set(ep.problem_group_ids):
                continue
            prev = None
            for t in ep.transitions:
                key = (ep.episode_id, t.at.isoformat(), t.to_state.value, t.alert_id or "checks passed")
                if key not in seen:
                    self._append(incident_id, inc.country, SYSTEM_ACTOR, "system", "lifecycle_changed", {
                        "episode_id": ep.episode_id, "at": key[1], "from_state": prev,
                        "to_state": key[2], "cause": t.cause, "alert_id": key[3]})
                    seen.add(key)
                    added += 1
                prev = t.to_state.value
        if added:
            self._refresh(incident_id)
        return added

    def update_report(self, report: "CountryReport") -> list[str]:
        """Replace the report (new alerts or a later ``as_of``) for the same country.

        Like ``update_briefing``, plus new tier entries and lifecycle entries.
        Returns the IDs of records whose system recommendation changed.
        """
        if self.report is None or report.country != self.report.country:
            raise WorkflowError("update_report needs a report store of the same country")
        self.report = report
        self._assessments = {a.situation.situation_key: a for a in report.assessments}
        self._situation_of = {g: a.situation.situation_key for a in report.assessments for g in a.situation.group_ids}
        changed = self.update_briefing(report.briefing)
        for iid in list(self._incidents):
            self._record_lifecycle(iid)
        self.evaluate_follow_ups()
        return changed

    def not_yet_reviewed(self, inc: Incident) -> list[str]:
        """Alerts not covered by any individual or group review (R3.8)."""
        return self.review_gaps(inc)[1]

    # -- evidence that arrived later (R3.17, W5b-2, W5b-4) ---------------------

    def new_since_submission(self, inc: Incident) -> list[str]:
        """Alerts now in the record that the latest submission did not cover."""
        if inc.recommendation is None:
            return []
        covered = set(inc.submitted_alert_ids)
        return [a for a in self.alert_ids(inc) if a not in covered]

    def alerts_not_loaded(self, inc: Incident) -> list[str]:
        """Approval-time alert IDs (from the ledger) of a submitted or approved record that are
        not among the alerts loaded in this store, for example after a ledger-only rebuild."""
        loaded = {a for item in self.items.values() for a in item.group.alert_ids}
        return [a for a in inc.submitted_alert_ids if a not in loaded]

    def after_approval_alert_ids(self, inc: Incident) -> list[str]:
        return self.new_since_submission(inc) if inc.status is Status.APPROVED else []

    def new_related_groups(self, inc: Incident) -> list[dict[str, Any]]:
        """Groups that joined the record's situation after it was opened: shown, never added."""
        a = self._assessments.get(inc.situation_key or "")
        if a is None:
            return []
        known = set(inc.group_ids) | set(inc.rejected_group_ids) | {r["group_id"] for r in inc.related_not_included}
        system = self.system_recommendation(inc) if self.group_items(inc) else inc.system_recommendation
        out = []
        for gid in a.situation.group_ids:
            if gid in known or gid not in self.items:
                continue
            item = self.items[gid]
            out.append({"group_id": gid, "recommendation": item.recommendation.value,
                        "recommendation_label": item.recommendation.label,
                        "first_seen": item.group.first_seen.isoformat(),
                        "higher": system is not None and item.recommendation.priority < system.priority})
        return out

    # -- country scope (R10.9) -------------------------------------------------

    def _check_scope(self, actor: str, country: str, incident_id: str, attempted: str, role: str) -> None:
        if self.roles is None:
            return
        allowed = self.roles.get(person_key(actor), self.roles.get("*", frozenset()))
        if country in allowed:
            return
        reason = f"{actor} has no {country} scope"
        self.record_scope_refusal(country, incident_id, actor, role, attempted, reason,
                                  sorted(allowed))
        raise WorkflowError(reason)

    def record_scope_refusal(self, country: str, record_id: str, actor: str, role: str, attempted: str,
                             reason: str, actor_scope: Iterable[str] = ()) -> bool:
        """Log an out-of-scope attempt in the TARGET country's chain (R2.8 b, W5b-3).

        At most one entry per record per REFUSAL_LOG_INTERVAL; later ones are
        counted and the count goes into the next logged entry. Returns whether
        an entry was written.
        """
        return self._governance_refusal(country, record_id, "scope", actor, role, attempted, reason,
                                        {"actor_scope": list(actor_scope), "requested_id": record_id},
                                        always_count=True)

    def record_out_of_scope(self, serving: str, target: str, actor: str, role: str, attempted: str, reason: str,
                            actor_scope: Iterable[str], requested_ids: Iterable[str]) -> bool:
        """A-4 (R2.8 b, W6e): a single-country server does not hold the target country's chain,
        so the refusal goes to the SERVING chain under "out-of-scope". It names the target
        country code; requested IDs appear only as truncated hashes, and are masked in the route."""
        ids = [i for i in dict.fromkeys(requested_ids) if isinstance(i, str) and i]
        def pct(text: str, safe: str) -> str:  # percent-encoding as in a request path (no urllib in the core)
            keep = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~" + safe
            return "".join(c if c in keep else "".join(f"%{b:02X}" for b in c.encode("utf-8")) for c in text)
        route = attempted
        for i in sorted(ids, key=len, reverse=True):
            for form in dict.fromkeys((i, pct(i, ""), pct(i, "/"))):
                route = route.replace(form, "<id>")
        return self._governance_refusal(serving, OUT_OF_SCOPE, "scope", actor, role, route, reason,
                                        {"actor_scope": list(actor_scope), "target_country": target,
                                         "requested_id_hashes": [scope_hash(target, i) for i in ids]},
                                        always_count=True)

    def out_of_scope_ledger(self, country: str) -> dict[str, Any]:
        """R17: the serving country's "out-of-scope" entries and its chain verification."""
        return {"incident_id": OUT_OF_SCOPE, "country": country, "assurance": TAMPER_NOTE,
                "entries": [_event(e) for e in self.ledger.entries(country, OUT_OF_SCOPE)],
                "verify": self.ledger.verify(country).to_dict(),
                "refusals_not_yet_logged": self._scope_refusals.get((country, OUT_OF_SCOPE, "scope"), (None, 0))[1]}

    def record_open_refusal(self, country: str, actor: str, role: str, attempted: str, reason: str,
                            actor_scope: Iterable[str], group_ids: Iterable[str],
                            situation_key: str | None) -> bool:
        """Log a refused open in the TARGET country's chain under the pseudo-record
        "open-attempt" (R2.8 b, O-6), rate-limited like the other scope refusals."""
        return self._governance_refusal(country, OPEN_ATTEMPT, "scope", actor, role, attempted, reason,
                                        {"actor_scope": list(actor_scope), "group_ids": list(group_ids),
                                         "situation_key": situation_key}, always_count=True)

    def _governance_refusal(self, country: str, record_id: str, kind: str, actor: str, role: str,
                            attempted: str, reason: str, extra: dict[str, Any] | None = None,
                            always_count: bool = False) -> bool:
        """Log a governance refusal (R2.8): at most one per record and kind per
        REFUSAL_LOG_INTERVAL; later ones are counted into the next logged entry."""
        now = self._now()
        key = (country, record_id, kind)
        last = self._scope_refusals.get(key)
        if last is not None and now - last[0] < REFUSAL_LOG_INTERVAL:
            self._scope_refusals[key] = (last[0], last[1] + 1)
            return False
        extra = dict(extra or {})
        if always_count or (last and last[1]):
            extra["repeats_not_logged"] = last[1] if last else 0
        self.ledger.record_denied(country=country, incident_id=record_id, actor=actor, actor_role=role,
                                  attempted=attempted, reason=reason, at=now, extra=extra)
        self._scope_refusals[key] = (now, 0)
        if record_id in self._incidents:
            self._refresh(record_id)
        return True

    def _require_intact_chain(self, inc: Incident, actor: str, role: str, attempted: str) -> None:
        """A record whose country chain has an unreadable or failed entry is read-only
        for state changes (W10b D6). The refusal names the first bad seq and is logged."""
        v = self.ledger.verify(inc.country)
        if v.ok:
            return
        reason = (f"incident {inc.incident_id} is read-only: the {inc.country} chain failed verification at seq "
                  f"{v.first_bad_seq} ({v.reason}); state changes are refused (tamper-evident check)")
        self._governance_refusal(inc.country, inc.incident_id, "broken_chain", actor, role, attempted, reason,
                                 {"first_bad_seq": v.first_bad_seq})
        raise WorkflowError(reason)

    # -- helpers ---------------------------------------------------------------

    def _now(self) -> datetime:
        return self._clock().astimezone(timezone.utc).replace(microsecond=0)

    def _project(self, incident_id: str, country: str) -> Incident:
        # Refusals and calls made while the chain is broken live in its side log (9.8 Q7); they
        # are shown on the record after the readable chain entries.
        inc = project_incident(self.ledger.entries(country=country, incident_id=incident_id)
                               + self.ledger.side_entries(country, incident_id))
        if inc.calls and self.ledger.side_logs(country):  # Q7a item 4: calls in a broken side log are marked
            bad = {n: v.first_bad_seq for n in self.ledger.side_logs(country)
                   if not (v := self.ledger.verify_side(country, n)).ok}
            inc.calls = tuple({**c, "side_log_failed_at": bad[c["side_log"]]} if c.get("side_log") in bad else c
                              for c in inc.calls)
        return inc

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
        live = getattr(self, "_live_groups", {}).get(incident_id)
        if live is not None:  # set only for approved records (R12.1) and broken-chain records (9.8 Q7)
            inc.group_ids = live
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

    def has_situation(self, situation_key: str) -> bool:
        return situation_key in self._assessments

    def has_incident(self, incident_id: str) -> bool:
        return incident_id in self._incidents

    def get(self, incident_id: str) -> Incident:
        if incident_id not in self._incidents:
            raise WorkflowError(f"unknown incident: {incident_id}")
        return self._refresh(incident_id)

    def incident_for_group(self, group_id: str) -> Incident | None:
        """The record holding the group. A follow-up shares groups with the approved record it
        follows (sprint-plan 9.5.2); the newest record of the chain is returned."""
        return next((i for i in reversed(list(self._incidents.values())) if group_id in i.group_ids), None)

    def _items_for(self, group_ids: Iterable[str]) -> list[GroupBriefing]:
        # Same order as the briefing: strongest recommendation first.
        known = [g for g in group_ids if g in self.items]
        return [self.items[g] for g in sorted(known, key=self._order.__getitem__)]

    def group_items(self, inc: Incident) -> list[GroupBriefing]:
        return self._items_for(inc.group_ids)

    def customer_impact(self, inc: Incident) -> tuple[str, str]:
        """(status, basis) for the record, from the situation assessments of its groups (W10-02, R9.9).

        OBSERVED only when an assessment says so, which needs a named evidence
        field above its threshold; otherwise UNKNOWN with the assessments' basis.
        A record without a situation keeps the briefing's UNKNOWN basis."""
        keys = sorted({self._situation_of[g] for g in inc.group_ids if g in self._situation_of})
        stmts = [s for s in (getattr(self._assessments.get(k), "customer_impact", None) for k in keys) if s is not None]
        if not stmts:
            return CUSTOMER_IMPACT_UNKNOWN, IMPACT_BASIS
        observed = [s for s in stmts if s.label is Label.OBSERVED]
        if observed:
            return "OBSERVED", observed[0].text
        return CUSTOMER_IMPACT_UNKNOWN, "; ".join(dict.fromkeys(s.text for s in stmts))

    def alert_ids(self, inc: Incident) -> list[str]:
        return [a for item in self.group_items(inc) for a in item.group.alert_ids]

    def system_recommendation(self, inc: Incident) -> Recommendation:
        """The system recommendation recorded in the ledger (current for the briefing)."""
        return inc.system_recommendation or Recommendation(self._system_payload(inc.group_ids)["recommendation"])

    def _system_payload(self, group_ids: Iterable[str]) -> dict[str, Any]:
        items = self._items_for(group_ids)
        top = items[0]  # briefing order puts the strongest recommendation first
        rec = top.recommendation
        payload = {
            "recommendation": rec.value,
            "rule_id": f"R{top.rule}",
            "reason": top.reason,
            "rule_set_version": self.briefing.rule_set_version,
            "group_ids": sorted(i.group.group_id for i in items),
            "alert_ids": [a for i in items for a in i.group.alert_ids],
            "evidence_alert_ids": [a for i in items if i.recommendation is rec for a in i.group.alert_ids],
            **self._situation_snapshot(group_ids),
        }
        sits = payload.get("situations") or []
        if sits and all(s_.get("situation_rule") == RULE_1R for s_ in sits):
            # R14.14 (SD-3): the record's recommendation, and so the override direction, is the
            # situation recommendation, MONITOR under Rule 1R, not the strongest group's CALL.
            payload.update(recommendation=Recommendation.MONITOR.value, rule_id=RULE_1R, reason=RULE_1R_REASON)
        return payload

    def _situation_snapshot(self, group_ids: Iterable[str]) -> dict[str, Any]:
        keys = sorted({self._situation_of[g] for g in group_ids if g in self._situation_of})
        if not keys:
            return {}
        return {"situations": [self._snap(self._assessments[k]) for k in keys]}

    def _record_system(self, incident_id: str, country: str, group_ids: Iterable[str],
                       last: LedgerEntry | None, whole_snapshot: bool = True) -> bool:
        """Append ``system_recommended`` if the computed result differs from the last one recorded.

        A-2 (9.7.5 Q16): at open, submit and approve the whole payload, including the
        assessment snapshot, is compared, so the SD-8 baseline is exactly what the approver
        saw. On an update in between (``whole_snapshot=False``) only the recommendation,
        rule, evidence and group membership count (R2.4 b), which avoids ledger noise."""
        payload = self._system_payload(group_ids)
        if last is not None:
            old = dict(last.to_dict()["payload"])
            if not whole_snapshot:
                old.pop("situations", None)
                cmp_new = {k: v for k, v in payload.items() if k != "situations"}
                if old == cmp_new:
                    return False
            elif old == payload:
                return False
        self._append(incident_id, country, SYSTEM_ACTOR, "system", "system_recommended", payload)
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

    def _require_comparable_name(self, actor: str, role: str, country: str, record_id: str,
                                 attempted: str) -> None:
        """W10b2-01: a name whose comparison key is empty (only U+3164, U+2800, U+115F,
        variation selectors, tags...) would never match itself, so it could pass four-eyes.
        It is refused and logged like the other governance refusals (R2.8, R2.9)."""
        if person_key(actor):
            return
        reason = (f"{role} name is required: the name typed has no visible characters, so it cannot be "
                  "compared (R2.9)")
        self._governance_refusal(country, record_id, "blank_name", actor, role, attempted, reason)
        raise WorkflowError(reason)

    def _require_editable(self, inc: Incident) -> None:
        if inc.status not in EDITABLE:
            raise WorkflowError(f"incident {inc.incident_id} is {inc.status.label.lower()} and cannot be edited")

    # -- actions ---------------------------------------------------------------

    def open_incident(self, group_ids: list[str], analyst: str) -> Incident:
        return self._open(group_ids, analyst, None, ())

    def open_from_situation(self, situation_key: str, accepted_group_ids: list[str], analyst: str) -> Incident:
        """Open a decision record from a situation, accepting some of its groups.

        The rest are rejected. Both lists are recorded (R4.9).
        """
        a = self._assessments.get(situation_key) if isinstance(situation_key, str) else None
        if a is None:
            raise WorkflowError(f"unknown situation: {situation_key}")
        accepted = sorted(set(_id_list(accepted_group_ids, "accepted_group_ids")))
        members = list(a.situation.group_ids)
        outside = [g for g in accepted if g not in members]
        if outside:
            raise WorkflowError(f"group(s) not in situation {situation_key}: {', '.join(outside)}")
        rejected = tuple(g for g in members if g not in accepted)
        return self._open(accepted, analyst, a, rejected)

    def _open(self, group_ids: list[str], analyst: str, situation: "SituationAssessment | None",
              rejected: tuple[str, ...]) -> Incident:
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
        self._require_comparable_name(analyst, "analyst", country, OPEN_ATTEMPT, "open")
        if self.roles is not None:
            allowed = self.roles.get(person_key(analyst), self.roles.get("*", frozenset()))
            if country not in allowed:
                # Logged under the pseudo-record "open-attempt", never the would-be record ID (O-6, R2.8 b).
                reason = f"{analyst} has no {country} scope"
                self._governance_refusal(country, OPEN_ATTEMPT, "scope", analyst, "analyst", "open", reason,
                                         {"actor_scope": sorted(allowed), "group_ids": list(ids),
                                          "situation_key": situation.situation.situation_key if situation else None},
                                         always_count=True)
                raise WorkflowError(reason)
        self._refuse_system_actor(country, OPEN_ATTEMPT, analyst, "analyst", "open")
        v = self.ledger.verify(country)
        if not v.ok:  # R2.10 (W6e, A-11): a broken chain refuses opening a new record as well
            reason = (f"cannot open a new record: the {country} chain failed verification at seq "
                      f"{v.first_bad_seq} ({v.reason}); state changes are refused (tamper-evident check)")
            self._governance_refusal(country, OPEN_ATTEMPT, "broken_chain", analyst, "analyst", "open", reason,
                                     {"first_bad_seq": v.first_bad_seq, "group_ids": list(ids),
                                      "situation_key": situation.situation.situation_key if situation else None})
            raise WorkflowError(reason)
        self._record_system(incident_id, country, ids, None)
        if self.report is not None:
            self._record_tier(incident_id, country, self._tier_payload(ids), None)
        else:  # the ledger always shows which tier governed the review effort (O-4)
            self._record_tier(incident_id, country, {"tier": ReviewTier.C.value, "reasons": [],
                                                     "reason": BRIEFING_ONLY_TIER_REASON,
                                                     "highlighted_alert_ids": []}, None)
        self._append(incident_id, country, analyst, "analyst", "opened",
                     {"group_ids": list(ids), "alert_ids": [a for i in self._items_for(ids) for a in i.group.alert_ids]})
        if situation is not None:
            key = situation.situation.situation_key
            sid = situation.situation.situation_id
            self._append(incident_id, country, analyst, "analyst", "correlation_accepted",
                         {"situation_key": key, "situation_id": sid, "group_ids": list(ids)})
            self._append(incident_id, country, analyst, "analyst", "correlation_rejected",
                         {"situation_key": key, "situation_id": sid, "group_ids": list(rejected)})
            snap = _snapshot(situation)
            self._append(incident_id, country, SYSTEM_ACTOR, "system", "candidates_snapshot",
                         {"situation_key": key, "situation_id": sid, "candidates": snap.get("candidates", [])})
        self._incidents[incident_id] = self._project(incident_id, country)
        self._record_lifecycle(incident_id)
        return self._refresh(incident_id)

    def review(self, incident_id: str, alert_ids: list[str], analyst: str, reviewed: bool = True) -> Incident:
        inc = self._get_for_action(incident_id)
        analyst = self._require_actor(analyst, "analyst")
        alert_ids = _id_list(alert_ids, "alert_ids")
        if not isinstance(reviewed, bool):
            raise WorkflowError("reviewed must be true or false")
        self._require_comparable_name(analyst, "analyst", inc.country, incident_id, "review")
        self._check_scope(analyst, inc.country, incident_id, "review", "analyst")
        self._refuse_system_actor(inc.country, incident_id, analyst, "analyst", "review")
        self._require_intact_chain(inc, analyst, "analyst", "review")
        self._require_editable(inc)
        allowed = set(self.alert_ids(inc))
        outside = sorted(set(alert_ids) - allowed)
        if outside:
            raise WorkflowError(f"alert(s) not in this incident: {', '.join(outside)}")
        changed = sorted(set(alert_ids) - inc.reviewed_alert_ids if reviewed else set(alert_ids) & inc.reviewed_alert_ids)
        if reviewed and len(changed) > 1 and (inc.tier or ReviewTier.C) is ReviewTier.C:
            # W10d-01 (R3.4, R16.7, Owner's SD-10): on Full review one action marks one alert, so
            # there is no "mark all" on tier C. Shown to the user only, not logged (R2.8 list).
            raise WorkflowError("Full review (tier C): every alert must be reviewed individually; "
                                f"mark one alert per action ({len(changed)} were sent at once)")
        if changed:
            self._append(inc.incident_id, inc.country, analyst, "analyst", "reviewed",
                         {"alert_ids": changed, "reviewed": reviewed})
        return self._refresh(incident_id)

    def submit(self, incident_id: str, analyst: str, recommendation: Recommendation | str,
               justification: str = "", note: str = "") -> Incident:
        inc = self._get_for_action(incident_id)
        analyst = self._require_actor(analyst, "analyst")
        self._require_comparable_name(analyst, "analyst", inc.country, incident_id, "submit")
        self._check_scope(analyst, inc.country, incident_id, "submit", "analyst")
        self._refuse_system_actor(inc.country, incident_id, analyst, "analyst", "submit")
        self._require_intact_chain(inc, analyst, "analyst", "submit")
        self._require_editable(inc)
        try:
            if not isinstance(recommendation, (str, Recommendation)):
                raise ValueError
            rec = Recommendation(recommendation)
        except ValueError:
            raise WorkflowError(f"unknown recommendation: {recommendation!r}") from None
        system = self.system_recommendation(inc)
        direction = override_direction(system, rec)
        if direction == "down":
            # A downgrade override is a full review (tier C) and needs a reason (R3.5, R3.13). As in any
            # tier C record, an eligible class action counts (R13.4, R13.10; Abd); a whole-group review does not.
            done = inc.reviewed_alert_ids | self.carried_counted(inc, ReviewTier.C) | inc.class_covered_alert_ids
            missing = [a for a in self.alert_ids(inc) if a not in done]
            if missing:
                raise WorkflowError(f"recommending {rec.label} instead of the system's {system.label} is a "
                                    f"downgrade and needs a full review (tier C); review every alert first (one by one, "
                                    f"or one class action for equivalent alerts); not reviewed: {', '.join(missing)}")
        else:
            must, uncovered = self.review_gaps(inc)
            tier = inc.tier or ReviewTier.C
            if must and tier is ReviewTier.C:
                raise WorkflowError(f"review every alert before submitting; not reviewed: {', '.join(must)}")
            if must:
                raise WorkflowError(f"review the highlighted alerts individually before submitting; "
                                    f"not reviewed: {', '.join(must)}")
            if uncovered:
                raise WorkflowError(f"review these alerts or mark their group reviewed before submitting; "
                                    f"not covered: {', '.join(uncovered)}")
        justification = _clean(justification, "justification")
        note = _clean(note, "note")
        if rec is not system and not justification:
            raise WorkflowError(
                f"a justification is required to recommend {rec.label} instead of the system's {system.label}")
        if direction == "down" and self.report is not None and inc.tier is not ReviewTier.C:
            last = next((e for e in reversed(inc.history) if e.action == "tier_assigned"), None)
            reason = Statement(Label.DERIVED, f"Analyst chose {rec.label} instead of the system's {system.label} "
                               "(downgrade override)", (TIER_RULES_REF,), "OVERRIDE")
            self._record_tier(inc.incident_id, inc.country,
                              self._tier_payload(inc.group_ids, reason, ReviewTier.C), last)
        sys_entry = self._recommendation_seen(inc)
        self._append(inc.incident_id, inc.country, analyst, "analyst", "submitted", {
            "recommendation": rec.value, "system_recommendation": system.value,
            "overrides_system": rec is not system, "override_direction": direction,
            "justification": justification, "note": note, "alert_ids": self.alert_ids(inc),
            "system_recommended_seq": sys_entry.seq, "system_recommended_hash": sys_entry.hash})
        return self._refresh(incident_id)

    def _recommendation_seen(self, inc: Incident) -> LedgerEntry:
        """Recompute just before submitted/approved; if the result changed, record it
        first, so the reference points to what the human saw (R2.4 c, O-2)."""
        last = self._last(inc.incident_id, inc.country, "system_recommended")
        if self._record_system(inc.incident_id, inc.country, inc.group_ids, last):
            last = self._last(inc.incident_id, inc.country, "system_recommended")
        return last

    def _last(self, incident_id: str, country: str, action: str) -> LedgerEntry:
        return [e for e in self.ledger.entries(country, incident_id) if e.action == action][-1]

    def review_group(self, incident_id: str, group_id: str, shown_alert_ids: list[str], analyst: str) -> Incident:
        """"Mark group reviewed": tier A covers the whole group; tier B the
        non-highlighted alerts once the highlighted ones are reviewed; tier C
        never. Rejected, recording nothing, if the alerts shown differ from the
        group's current members ("Group changed: N new alerts", R3.11)."""
        inc = self._get_for_action(incident_id)
        analyst = self._require_actor(analyst, "analyst")
        shown = _id_list(shown_alert_ids, "shown_alert_ids")
        self._require_comparable_name(analyst, "analyst", inc.country, incident_id, "review group")
        self._check_scope(analyst, inc.country, incident_id, "review group", "analyst")
        self._refuse_system_actor(inc.country, incident_id, analyst, "analyst", "review group")
        self._require_intact_chain(inc, analyst, "analyst", "review group")
        self._require_editable(inc)
        if group_id not in inc.group_ids or group_id not in self.items:
            raise WorkflowError(f"group {group_id} is not in incident {incident_id}")
        members = list(self.items[group_id].group.alert_ids)
        new = [a for a in members if a not in shown]
        gone = [a for a in shown if a not in members]
        if new:
            raise WorkflowError(f"Group changed: {len(new)} new alerts")
        if gone:
            raise WorkflowError(f"Group changed: {len(gone)} alerts no longer in the group")
        classes = self.group_classes(group_id)
        if classes is not None and (inc.tier or ReviewTier.C) is ReviewTier.C:
            # R3.4, R13.4 (W7c-Q1): the plain group action stays refused in tier C; use review_class
            raise WorkflowError('Full review (tier C): "Mark group reviewed" is not available; review each '
                                'alert, or one class of equivalent alerts with a class action')
        if classes is not None:  # SD-7 (W7c): in tiers A and B, "Mark group reviewed" is the one-class action
            if len(classes) > 1:
                raise WorkflowError(f"group {group_id} has {len(classes)} evidence classes; review each class "
                                    "(or alert) separately")
            return self.review_class(incident_id, group_id, classes[0].class_key, classes[0].chunk_index,
                                     shown, analyst)
        tier = inc.tier or ReviewTier.C
        if tier is ReviewTier.C:
            raise WorkflowError("Full review (tier C): every alert must be reviewed individually")
        covered = members
        if tier is ReviewTier.B:
            highlighted = [a for a in members if a in inc.highlighted_alert_ids]
            missing = [a for a in highlighted if a not in inc.reviewed_alert_ids]
            if missing:
                raise WorkflowError(f"review the highlighted alerts first; not reviewed: {', '.join(missing)}")
            covered = [a for a in members if a not in highlighted]
        self._append(inc.incident_id, inc.country, analyst, "analyst", "group_reviewed",
                     {"group_id": group_id, "tier": tier.value, "covered_alert_ids": covered})
        return self._refresh(incident_id)

    def record_call(self, incident_id: str, analyst: str, at: datetime | None = None, note: str = "") -> Incident:
        """Record that an administrator was called, in any status. CMON never gates
        or makes the call (R3.12; default pending sponsor decision SD-1)."""
        inc = self._get_for_action(incident_id)
        analyst = self._require_actor(analyst, "analyst")
        self._require_comparable_name(analyst, "analyst", inc.country, incident_id, "record call")
        self._check_scope(analyst, inc.country, incident_id, "record call", "analyst")
        self._refuse_system_actor(inc.country, incident_id, analyst, "analyst", "record call")
        now = self._now()
        at = now if at is None else at
        if not isinstance(at, datetime) or at.tzinfo is None or at.utcoffset() is None:
            raise WorkflowError("the call time must be a timezone-aware time")
        at = at.astimezone(timezone.utc).replace(microsecond=0)
        if at > now:
            raise WorkflowError("the call time cannot be in the future")
        payload: dict[str, Any] = {"at": at.isoformat(), "note": _clean(note, "note")}
        v = self.ledger.verify(inc.country)
        if not v.ok:  # a call is never blocked (R3.12), but it is marked (W10b D6)
            payload["chain_broken_at"] = v.first_bad_seq
        self._append(inc.incident_id, inc.country, analyst, "analyst", "administrator_called", payload)
        return self._refresh(incident_id)

    def follow_up_complete(self, incident_id: str, actor: str, external_ref: str) -> Incident:
        """Optional "Mark CMON follow-up complete" after approval, with an external
        reference. The CMON record ends at "Decision approved" (R3.16)."""
        inc = self._get_for_action(incident_id)
        actor = self._require_actor(actor, "analyst")
        self._require_comparable_name(actor, "analyst", inc.country, incident_id, "follow-up complete")
        self._check_scope(actor, inc.country, incident_id, "follow-up complete", "analyst")
        self._refuse_system_actor(inc.country, incident_id, actor, "analyst", "follow-up complete")
        self._require_intact_chain(inc, actor, "analyst", "follow-up complete")
        if inc.status is not Status.APPROVED:
            raise WorkflowError("follow-up can be marked complete only after the decision is approved")
        ref = _clean(external_ref, "external reference")
        if not ref:
            raise WorkflowError("an external reference is required")
        self._append(inc.incident_id, inc.country, actor, "analyst", "follow_up_complete", {"external_ref": ref})
        return self._refresh(incident_id)

    def decide(self, incident_id: str, approver: str, approve: bool, comment: str = "") -> Incident:
        inc = self._get_for_action(incident_id)
        approver = self._require_actor(approver, "approver")
        if not isinstance(approve, bool):
            raise WorkflowError("approve must be true or false")
        attempted = "approve" if approve else "return"
        self._require_comparable_name(approver, "approver", inc.country, incident_id, attempted)
        self._check_scope(approver, inc.country, incident_id, attempted, "approver")
        self._refuse_system_actor(inc.country, incident_id, approver, "approver", attempted)
        if inc.status is not Status.PENDING_APPROVAL:
            raise WorkflowError(f"incident {inc.incident_id} is not waiting for approval")
        # Independence before the broken-chain check, so a self-approval on a broken chain is
        # still logged as a four-eyes refusal (W10b2-04). R2.9 as decided in SD-9 (9.7.3).
        grounds = independence_grounds(inc, approver)
        if grounds:
            reason = ("the approver must be a different person from everyone who initiated, prepared or "
                      f"submitted this record (this approver {', '.join(grounds)} it)")
            extra: dict[str, Any] = {"reasons": ["four_eyes"]}
            v = self.ledger.verify(inc.country)
            if not v.ok:  # R2.8 W6e "one refusal, every reason": name the broken chain too
                reason += (f"; also, incident {inc.incident_id} is read-only: the {inc.country} chain failed "
                           f"verification at seq {v.first_bad_seq} ({v.reason})")
                extra = {"reasons": ["four_eyes", "broken_chain"], "first_bad_seq": v.first_bad_seq}
            self._governance_refusal(inc.country, inc.incident_id, "four_eyes", approver, "approver", attempted,
                                     reason, extra)
            raise WorkflowError(reason)
        self._require_intact_chain(inc, approver, "approver", attempted)
        comment = _clean(comment, "comment")
        if not approve and not comment:
            raise WorkflowError("a comment is required when returning an incident")
        new = self.new_since_submission(inc)
        if approve and new:
            reason = (f"new alert(s) since submission not reviewed: {', '.join(new)}; "
                      "return the record to the analyst")
            self.ledger.record_denied(country=inc.country, incident_id=inc.incident_id, actor=approver,
                                      actor_role="approver", attempted="approve", reason=reason, at=self._now(),
                                      extra={"new_alert_ids": new})
            self._refresh(incident_id)
            raise WorkflowError(reason)
        fresh = self.triggers_since_submission(inc)
        if approve and fresh:
            # R12.15 (9.6.6 Q7): a follow-up trigger written while PENDING_APPROVAL blocks approval.
            reasons = "; ".join(t["reason"] if t["reason"].startswith(t["code"]) else f"{t['code']} {t['reason']}"
                                for e in fresh for t in e["triggers"])
            reason = f"new follow-up trigger(s) since submission: {reasons}; return the record to the analyst"
            self.ledger.record_denied(country=inc.country, incident_id=inc.incident_id, actor=approver,
                                      actor_role="approver", attempted="approve", reason=reason, at=self._now(),
                                      extra={"follow_up_trigger_seqs": [e["seq"] for e in fresh]})
            self._refresh(incident_id)
            raise WorkflowError(reason)
        payload: dict[str, Any] = {"comment": comment}
        if approve:
            sys_entry = self._recommendation_seen(inc)
            payload.update(system_recommended_seq=sys_entry.seq, system_recommended_hash=sys_entry.hash)
            if self.report is not None:  # the baseline's as_of, for precondition E and B' (9.7.2)
                payload["report_as_of"] = self.report.as_of.isoformat()
        self._append(inc.incident_id, inc.country, approver, "approver",
                     "approved" if approve else "returned", payload)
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
            mine = self.alert_ids(inc)
            if not mine and inc.status is Status.APPROVED:
                # Rebuilt from the ledger: follow the approved record by its approval-time alert
                # IDs, never by group IDs alone (ba-w6-notes 10.3 condition 1).
                mine = [a for a in inc.submitted_alert_ids if a in where]
            lost = [a for a in mine if a not in where]
            if lost:
                raise WorkflowError(f"update would lose evidence of {iid}: {', '.join(lost)}")
            gids = tuple(sorted({where[a] for a in mine}))
            for g in gids:
                if g in owner and self.chain_root(owner[g]) != self.chain_root(iid):
                    raise WorkflowError(f"group {g} would belong to both {owner[g]} and {iid}")
                owner.setdefault(g, iid)
            plan[iid] = gids
        old_alerts = {iid: set(self.alert_ids(self._incidents[iid])) for iid in plan}
        self._set_briefing(briefing)
        changed = []
        intact: dict[str, bool] = {}
        for iid, gids in plan.items():
            inc = self._incidents[iid]
            if inc.country not in intact:
                intact[inc.country] = self.ledger.verify(inc.country).ok
            if not intact[inc.country]:
                # 9.8 Q7: nothing is appended to a broken chain. The read-only record follows its
                # alerts into their current groups in memory only, as an approved record does.
                if gids:
                    self._live_groups[iid] = gids
                self._refresh(iid)
                continue
            if inc.status is Status.APPROVED:
                if not gids:
                    continue  # its alerts are not loaded (a ledger-only view): nothing to follow
                # R12.1: an approved record is never changed. Its alerts are followed into their
                # current groups in memory only (no ledger entry); later alerts show as "not
                # covered by this decision", and material changes go to a follow-up (SD-4b).
                self._live_groups[iid] = gids
                self._refresh(iid)
                continue
            last = next(e for e in reversed(inc.history) if e.action == "system_recommended")
            if self._record_system(iid, inc.country, gids, last, whole_snapshot=False):
                changed.append(iid)
            inc = self._refresh(iid)
            new_alerts = sorted(set(self.alert_ids(inc)) - old_alerts[iid])
            raised_from = None
            if self.report is not None:
                last_tier = next((e for e in reversed(inc.history) if e.action == "tier_assigned"), None)
                payload = self._tier_payload(gids, force=inc.tier if inc.override_direction == "down" else None)
                if inc.tier is not None and ReviewTier(payload["tier"]).rank > inc.tier.rank:
                    raised_from = inc.tier.value
                    payload["previous_tier"] = raised_from
                self._record_tier(iid, inc.country, payload, last_tier)
            if inc.status in (Status.PENDING_APPROVAL, Status.DRAFT, Status.RETURNED) and (raised_from or new_alerts):
                tier_now = self._refresh(iid).tier
                parts = ([f"tier raised from {raised_from} to {tier_now.value}"] if raised_from else []) + \
                        ([f"new alert(s) {', '.join(new_alerts)}"] if new_alerts else [])
                # One entry per update, listing all its new alert IDs (R3.17, O-5).
                self._append(iid, inc.country, SYSTEM_ACTOR, "system", "review_needed",
                             {"alert_ids": new_alerts, "reason": "; ".join(parts)})
            self._refresh(iid)
        return changed

    # -- independence and the reserved system actor (R2.9, R12.17, R12.18) ---------

    def _refuse_system_actor(self, country: str, record_id: str, actor: str, role: str, attempted: str) -> None:
        """A person typing the reserved system actor's name is refused and logged as
        ``access_denied`` (R12.18, 9.6.6 Q8), rate-limited like other governance refusals."""
        if not is_system_name(actor):
            return
        reason = (f"'{SYSTEM_ACTOR}' and 'system' are reserved system actor names; a person cannot act under "
                  "that name")
        self._governance_refusal(country, record_id, "system_actor", actor, role, attempted, reason)
        raise WorkflowError(reason)

    # -- linked follow-up review (SD-4b, SD-8; sprint-plan 9.5.2, 9.6.6, 9.7.2) -----

    def _snap(self, a: "SituationAssessment") -> dict[str, Any]:
        """The situation snapshot recorded in the ledger, with the report's reference versions."""
        snap = _snapshot(a)
        if self.report is None:
            return snap
        # G-1 (api-contracts.md): the ledger baseline carries as_of, rule_set_version and
        # reference_versions, so B' and the reference-change test have their inputs.
        versions = list(getattr(self.report, "reference_versions", ()) or ())
        as_of = getattr(self.report, "as_of", None)
        fill = {"as_of": as_of.isoformat() if as_of else None, "rule_set_version": self.briefing.rule_set_version,
                "reference_versions": versions}
        return {**snap, **{k: v for k, v in fill.items() if not snap.get(k) and v}}

    def chain_root(self, incident_id: str) -> str:
        seen = set()
        while incident_id in self._incidents and incident_id not in seen:
            seen.add(incident_id)
            parent = self._incidents[incident_id].follow_up_of
            if not parent:
                break
            incident_id = parent
        return incident_id

    def follow_ups_of(self, incident_id: str) -> list[Incident]:
        return [i for i in self._incidents.values() if i.follow_up_of == incident_id]

    def follow_up_chain(self, inc: Incident) -> list[Incident]:
        """Every record of the ``follow_up_of`` chain, oldest first."""
        root = self.chain_root(inc.incident_id)
        chain, current = [], self._incidents.get(root)
        while current is not None and current not in chain:
            chain.append(self._refresh(current.incident_id))
            nxt = self.follow_ups_of(current.incident_id)
            current = nxt[0] if nxt else None
        return chain

    def approval_history(self, inc: Incident) -> list[dict[str, Any]]:
        """Approval view element 15 (9.7.3): every submit, return and approval of every record in
        the chain, oldest first, read from the ledger (never stored separately)."""
        out = []
        for rec in self.follow_up_chain(inc):
            entries = [{"action": e.action, "actor": e.actor, "at": e.at, "comment": e.payload.get("comment", "")}
                       for e in rec.history if e.action in ("submitted", "returned", "approved")]
            approved = [e for e in entries if e["action"] == "approved"]
            out.append({"incident_id": rec.incident_id, "follow_up_of": rec.follow_up_of,
                        "status": rec.status.value,
                        "submitters": list(dict.fromkeys(e["actor"] for e in entries if e["action"] == "submitted")),
                        "returners": [{"name": e["actor"], "comment": e["comment"], "at": e["at"]}
                                      for e in entries if e["action"] == "returned"],
                        "approver": approved[-1]["actor"] if approved else None,
                        "approved_at": approved[-1]["at"] if approved else None,
                        "entries": entries})
        return out

    def carried_status(self, inc: Incident) -> list[dict[str, Any]]:
        """How each carried alert was reviewed in the approved record, and whether that review
        counts under this follow-up's tier (R12.14, 9.6.6 Q6, 9.7.5 Q6). Derived, never stored."""
        if not inc.follow_up_of or inc.follow_up_of not in self._incidents:
            return []
        parent = self._refresh(inc.follow_up_of)
        how: dict[str, tuple[str, str, str]] = {}
        for e in parent.history:
            if e.action == "reviewed":
                for a in e.payload["alert_ids"]:
                    if e.payload["reviewed"]:
                        how[a] = ("individually", e.actor, e.at)
                    elif how.get(a, ("",))[0] == "individually":
                        del how[a]
            elif e.action == "group_reviewed":
                # An equivalence-class review (SD-2, W7c) will be a group_reviewed entry with a class key.
                kind = "by an equivalence-class review" if e.payload.get("class_key") else "by a group review"
                for a in e.payload["covered_alert_ids"]:
                    if how.get(a, ("",))[0] != "individually":
                        how[a] = (kind, e.actor, e.at)
        tier = inc.tier or ReviewTier.C
        mine = set(self.alert_ids(inc))
        out = []
        for a in inc.carried_reviewed_ids:
            if a not in mine or a not in how:
                continue
            kind, actor, at = how[a]
            counts = tier is not ReviewTier.C or kind != "by a group review"
            out.append({"alert_id": a, "how": kind, "actor": actor, "at": at, "counts": counts,
                        "reviewed_in": parent.incident_id})
        return out

    def carried_counted(self, inc: Incident, tier: ReviewTier | None = None) -> set[str]:
        if not inc.carried_reviewed_ids:
            return set()
        tier = tier or inc.tier or ReviewTier.C
        return {c["alert_id"] for c in self.carried_status(inc)
                if tier is not ReviewTier.C or c["how"] != "by a group review"}

    def triggers_since_submission(self, inc: Incident) -> list[dict[str, Any]]:
        if inc.status is not Status.PENDING_APPROVAL:
            return []
        return [t for t in inc.follow_up_triggers if t["seq"] > inc.last_submitted_seq]

    def _baseline(self, inc: Incident) -> tuple[LedgerEntry | None, LedgerEntry | None]:
        """(the latest ``approved`` entry, the ``system_recommended`` entry it references)."""
        approved = next((e for e in reversed(inc.history) if e.action == "approved"), None)
        if approved is None:
            return None, None
        base = self.ledger.entry(inc.country, approved.payload.get("system_recommended_seq", -1))
        if base is None or base.hash != approved.payload.get("system_recommended_hash") \
                or base.incident_id != inc.incident_id:
            return approved, None
        return approved, base

    def _situation_alert_times(self, a: "SituationAssessment") -> dict[str, datetime]:
        return {x.alert_id: x.timestamp for g in a.situation.group_ids if g in self.items
                for x in self.items[g].group.alerts}

    def _reassessed(self, b: Mapping[str, Any], as_of: str | None) -> dict[str, Any] | None:
        """B': the baseline's own alerts re-assessed under the current reference data (9.7.2)."""
        if self.reassess is None or "alert_ids" not in b:
            return None
        rep = self.reassess(tuple(b["alert_ids"]), datetime.fromisoformat(as_of) if as_of else None)
        if rep is None:
            return None
        ids = set(b["alert_ids"])
        cands = sorted(rep.assessments, key=lambda x: (
            x.situation.situation_key != b.get("situation_key"),
            -len(ids & {al.alert_id for g in getattr(rep, "groups", ()) if g.group_id in x.situation.group_ids
                        for al in g.alerts}), x.situation.situation_key))
        if not cands:
            return None
        snap = _snapshot(cands[0])
        versions = list(getattr(rep, "reference_versions", ()) or ())
        return {**snap, "reference_versions": versions} if versions and not snap.get("reference_versions") else snap

    def compare_record(self, inc: Incident) -> tuple[RecordComparison, dict[str, tuple[str, ...]]] | None:
        """Compare an APPROVED record's baseline with the current assessment, per situation.
        Returns the comparison and the new alert IDs per situation, or None without a baseline."""
        if self.report is None or inc.status is not Status.APPROVED:
            return None
        approved, base = self._baseline(inc)
        if base is None:
            return None
        sits = [dict(s) for s in base.to_dict()["payload"].get("situations", [])]
        if not sits:
            return None
        as_of = approved.payload.get("report_as_of")
        comparisons, notes, new_ids = [], [], {}
        for b in sits:
            key = b.get("situation_key")
            a = self._assessments.get(key or "")
            if a is None:
                notes.append(f"Situation {key} is not in the current assessment; it was not compared")
                continue
            if not b.get("as_of") and as_of:
                b["as_of"] = as_of
            cur = self._snap(a)
            ids, e_note = new_alert_ids_for(b, self._situation_alert_times(a))
            if e_note:
                notes.append(e_note)
            reassessed, gate = None, False
            if reference_changes(b.get("reference_versions") or (), cur.get("reference_versions") or ()):
                reassessed = self._reassessed(b, b.get("as_of"))
                if reassessed is None:
                    gate = True
                    notes.append("Re-assessment not possible ("
                                 + ("older snapshot" if "alert_ids" not in b else "no re-assessment available")
                                 + "); reference-change gate applied")
            # Thresholds: explicit store setting, else the current snapshot's resolved profile
            # (Tala's follow_up_thresholds, current versions, 9.7.2), else the RP-GLOBAL default.
            thresholds = (self.follow_up_thresholds or thresholds_from_snapshot(cur.get("follow_up_thresholds"))
                          or DEFAULT_THRESHOLDS)
            comparisons.append(compare(b, cur, ids, thresholds, reassessed, gate))
            new_ids[key] = ids
        return RecordComparison(tuple(comparisons), tuple(notes)), new_ids

    def follow_up_review(self, inc: Incident) -> dict[str, Any]:
        """The record view's follow-up block (api-contracts 3.4, key ``follow_up_review``)."""
        latest = inc.follow_ups_required[-1] if inc.follow_ups_required else None
        got = self.compare_record(inc) if inc.status is Status.APPROVED else None
        notes = list(got[0].notes) if got else []
        reassessment = None
        if any("older snapshot" in n for n in notes):
            reassessment = "not_possible_older_snapshot"
        elif got and any(c.explained for c in got[0].comparisons):
            reassessment = "done"
        return {
            "required": latest is not None,
            "record_id": latest["follow_up_record_id"] if latest else None,
            "triggers": [{"code": t["code"], "situation_key": t["situation_key"], "reason": t["reason"],
                          "threshold_source": None,
                          # 9.10.6 (Nour's Q6): from TriggerRule.direction; omitted for a code not in the table
                          **({"direction": TRIGGER_DIRECTION[t["code"]]} if t["code"] in TRIGGER_DIRECTION else {})}
                         for t in (latest["triggers"] if latest else [])],
            "not_comparable": list(dict.fromkeys(c for cmp in (got[0].comparisons if got else ())
                                                 for c, _ in cmp.not_comparable)),
            "reference_explained": [{"code": r["code"], "reason": r["reason"], "file": None, "old": None,
                                     "new": None} for r in (latest.get("reference_explained", []) if latest else [])],
            "reassessment": reassessment,
            "required_entries": [dict(r) for r in inc.follow_ups_required],
            "trigger_entries": [dict(t) for t in inc.follow_up_triggers],
            "triggers_since_submission": [dict(t) for t in self.triggers_since_submission(inc)],
            "carried": self.carried_status(inc),
            "related_not_included": [dict(r) for r in inc.related_not_included],
            "info": self.follow_up_info(inc),
        }

    def assessment_changed_keys(self, inc: Incident) -> list[str]:
        """R3.15 element 3 (A-2): snapshot keys that changed since the last recorded
        ``system_recommended`` entry of a record waiting for approval (``as_of`` aside)."""
        if inc.status is not Status.PENDING_APPROVAL or self.report is None:
            return []
        last = next((e for e in reversed(inc.history) if e.action == "system_recommended"), None)
        if last is None:
            return []
        old = {s_.get("situation_key"): s_ for s_ in last.to_dict()["payload"].get("situations", [])}
        new = {s_.get("situation_key"): s_ for s_ in self._situation_snapshot(inc.group_ids).get("situations", [])}
        keys: set[str] = set()
        for k in old.keys() | new.keys():
            o, n = old.get(k, {}), new.get(k, {})
            keys |= {x for x in o.keys() | n.keys() if x != "as_of" and o.get(x) != n.get(x)}
        return sorted(keys)

    def escalation_banner(self, inc: Incident) -> str:
        """R12.30: shown on the approved record and its follow-up when a follow-up trigger T1 raised
        the recommendation to CALL in this chain, or a current snapshot says ``mandatory_call``."""
        chain = self.follow_up_chain(inc) if (inc.follow_up_of or self.follow_ups_of(inc.incident_id)) else []
        if not chain:
            return ""
        t1_call = any(t["code"] == "T1" and t["new_value"] == Recommendation.CALL_ADMINISTRATOR.value
                      for rec in chain for e in (*rec.follow_ups_required, *rec.follow_up_triggers)
                      for t in e["triggers"])
        mandatory = any(self._snap(a).get("mandatory_call") is True
                        for a in (self._assessments.get(k) for k in {r.situation_key for r in chain} if k) if a)
        return ESCALATION_BANNER if t1_call or mandatory else ""

    def follow_up_info(self, inc: Incident) -> list[str]:
        """Informational lines of an approved record's comparison (reference change, fallback,
        not comparable); they create nothing."""
        got = self.compare_record(inc)
        return got[0].info_lines() if got else []

    def _recorded_keys(self, parent: Incident, child: Incident) -> set[tuple[str, str, str]]:
        keys = {(t["code"], t["situation_key"], t["new_value"]) for r in parent.follow_ups_required
                if r["follow_up_record_id"] == child.incident_id for t in r["triggers"]}
        keys |= {(t["code"], t["situation_key"], t["new_value"]) for e in child.follow_up_triggers
                 for t in e["triggers"]}
        return keys

    def evaluate_follow_ups(self) -> list[str]:
        """Run the SD-4b/SD-8 comparison on every approved record that is the head of its chain.

        An approved record is never changed: the only entry added to it is
        ``follow_up_required`` (R12.1, R12.12). One open follow-up per approved record:
        further triggers go to it as ``follow_up_trigger`` entries, only for reasons not
        recorded yet (R12.15). Nothing is approved, returned or closed automatically
        (R12.18). Returns the IDs of follow-up records created."""
        if self.report is None:
            return []
        created = []
        for iid in list(self._incidents):
            inc = self._refresh(iid)
            if inc.status is not Status.APPROVED or inc.integrity_error:
                continue
            children = [self._refresh(c.incident_id) for c in self.follow_ups_of(iid)]
            if any(c.status is Status.APPROVED for c in children):
                continue  # the approved follow-up is now the baseline (R12.16)
            if not self.ledger.verify(inc.country).ok:
                continue  # a broken chain is read-only (W10b D6)
            got = self.compare_record(inc)
            if got is None:
                continue
            cmp, new_ids = got
            triggers = _ordered(cmp.triggers)
            if not triggers:
                continue
            open_child = next((c for c in children if c.status is not Status.APPROVED), None)
            if open_child is not None:
                recorded = self._recorded_keys(inc, open_child)
                fresh = [t for t in triggers if t.key not in recorded]
                if fresh:
                    self._append(open_child.incident_id, inc.country, SYSTEM_ACTOR, "system", "follow_up_trigger", {
                        "follow_up_of": iid, "codes": _codes(fresh), "triggers": [t.to_dict() for t in fresh],
                        "current_snapshot_sha256": self._current_hash(cmp)})
                    self._refresh(open_child.incident_id)
                continue
            created.append(self._create_follow_up(inc, cmp, new_ids, triggers))
        return created

    def _current_hash(self, cmp: RecordComparison) -> str:
        snaps = [self._snap(self._assessments[c.situation_key]) for c in cmp.comparisons]
        return sha256_hex(canonical_json(snaps))

    def _create_follow_up(self, parent: Incident, cmp: RecordComparison, new_ids: Mapping[str, tuple[str, ...]],
                          triggers: list[Trigger]) -> str:
        approved, base = self._baseline(parent)
        # Group IDs change as alerts join, so groups are told apart by their alerts: alerts of the
        # situations at approval that were not in the record belong to groups left out of it
        # (rejected at opening, or in another record); a group of only new alerts joined later.
        mine_then = set(base.payload.get("alert_ids", ()))
        left_out = {a for s in base.payload.get("situations", ()) for a in s.get("alert_ids", ())} - mine_then
        fresh = {a for ids in new_ids.values() for a in ids}
        root = self.chain_root(parent.incident_id)
        pulled: list[str] = []
        related: list[dict[str, Any]] = []
        keys = [c.situation_key for c in cmp.comparisons]
        for key in keys:
            for gid in self._assessments[key].situation.group_ids:
                if gid not in self.items or gid in pulled:
                    continue
                alerts = set(self.items[gid].group.alert_ids)
                own = gid in parent.group_ids
                joined = not own and not alerts & (mine_then | left_out)
                if not alerts & fresh:
                    continue
                other = next((i for i in self._incidents.values() if gid in i.group_ids
                              and self.chain_root(i.incident_id) != root and i.status is not Status.APPROVED), None)
                if not own and alerts & left_out and other is None:
                    related.append({"group_id": gid, "reason": f"not in {parent.incident_id} when it was approved "
                                                               "(rejected at opening)"})
                elif other is not None:
                    related.append({"group_id": gid, "reason": f"already in open record {other.incident_id}"})
                elif own or joined:
                    pulled.append(gid)
        if not pulled:  # e.g. T5 with no new alert: the review covers the record's own groups
            pulled = [g for g in parent.group_ids if g in self.items
                      and any(g in self._assessments[k].situation.group_ids for k in keys)] or \
                     [g for g in parent.group_ids if g in self.items]
        gids = tuple(sorted(set(pulled)))
        fid = follow_up_id_for(parent.incident_id, gids)
        if fid in self._incidents:
            raise WorkflowError(f"follow-up record {fid} already exists")
        country = parent.country
        carried = sorted(parent.reviewed_alert_ids | parent.group_covered_alert_ids)
        self._append(fid, country, SYSTEM_ACTOR, "system", "opened", {
            "group_ids": list(gids), "alert_ids": [a for i in self._items_for(gids) for a in i.group.alert_ids],
            "follow_up_of": parent.incident_id, "carried_reviewed_ids": carried,
            "situation_key": keys[0] if keys else None, "situation_keys": keys,
            "related_not_included": related,
            "baseline_seq": base.seq, "baseline_hash": base.hash})
        self._record_system(fid, country, gids, None)
        self._record_tier(fid, country, self._tier_payload(gids), None)
        self._incidents[fid] = self._project(fid, country)
        self._record_lifecycle(fid)
        sys_entry = self._last(fid, country, "system_recommended")
        explained = [{"code": t.code, "situation_key": t.situation_key, "reason": t.reason}
                     for c in cmp.comparisons for t in c.explained]
        self._append(parent.incident_id, country, SYSTEM_ACTOR, "system", "follow_up_required", {
            "codes": _codes(triggers), "triggers": [t.to_dict() for t in triggers],
            "baseline_seq": base.seq, "baseline_hash": base.hash,
            "current_snapshot_sha256": self._current_hash(cmp),
            "current_system_recommended_seq": sys_entry.seq, "current_system_recommended_hash": sys_entry.hash,
            "follow_up_record_id": fid, "reference_explained": explained})
        self._refresh(parent.incident_id)
        self._refresh(fid)
        return fid

    def remove_groups(self, incident_id: str, group_ids: list[str], analyst: str, reason: str) -> Incident:
        """Remove groups from a DRAFT or RETURNED record (9.6.6 Q5, R12.13 d). The reason is
        mandatory; each removal writes one ``correlation_rejected`` entry. The removed alerts
        stay visible: on the approved record as "not covered", or as a related group."""
        inc = self._get_for_action(incident_id)
        analyst = self._require_actor(analyst, "analyst")
        ids = sorted(set(_id_list(group_ids, "group_ids")))
        self._check_scope(analyst, inc.country, incident_id, "remove groups", "analyst")
        self._require_comparable_name(analyst, "analyst", inc.country, incident_id, "remove groups")
        self._refuse_system_actor(inc.country, incident_id, analyst, "analyst", "remove groups")
        self._require_intact_chain(inc, analyst, "analyst", "remove groups")
        self._require_editable(inc)
        reason = _clean(reason, "reason")
        if not reason:
            raise WorkflowError("a reason is required to remove groups from a record")
        if not ids:
            raise WorkflowError("select at least one group to remove")
        outside = [g for g in ids if g not in inc.group_ids]
        if outside:
            raise WorkflowError(f"group(s) not in incident {incident_id}: {', '.join(outside)}")
        remaining = tuple(g for g in inc.group_ids if g not in ids)
        if not remaining:
            raise WorkflowError("a record keeps at least one group")
        self._append(incident_id, inc.country, analyst, "analyst", "correlation_rejected",
                     {"situation_key": inc.situation_key, "group_ids": ids, "reason": reason, "removed": True})
        last = self._last(incident_id, inc.country, "system_recommended")
        self._record_system(incident_id, inc.country, remaining, last)
        if self.report is not None:
            last_tier = self._last(incident_id, inc.country, "tier_assigned")
            self._record_tier(incident_id, inc.country, self._tier_payload(remaining), last_tier)
        return self._refresh(incident_id)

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
            "customer_impact": self.customer_impact(inc)[0],
            "customer_impact_basis": self.customer_impact(inc)[1],
            "events": list(inc.events),
            "chain": {"ok": v.ok, "entries": v.entries, "first_bad_seq": v.first_bad_seq},
            "integrity_error": inc.integrity_error,
            "read_only_reason": "" if v.ok else f"the {inc.country} chain failed verification at seq {v.first_bad_seq}",
            "tier": inc.tier.value if inc.tier else None,
            "tier_reasons": [dict(r) for r in inc.tier_reasons],
            "highlighted_alert_ids": list(inc.highlighted_alert_ids),
            "group_covered_alert_ids": sorted(inc.group_covered_alert_ids),
            "classes_reviewed": self.classes_reviewed(inc),
            "review_needed": inc.review_needed,
            "override_direction": inc.override_direction,
            "calls": [dict(c) for c in inc.calls],
            "follow_up": dict(inc.follow_up) if inc.follow_up else None,
            "situation_key": inc.situation_key,
            "rejected_group_ids": list(inc.rejected_group_ids),
            "submitters": list(inc.submitters),
            "not_yet_reviewed": self.not_yet_reviewed(inc),
            "new_since_submission": self.new_since_submission(inc),
            "after_approval_alert_ids": self.after_approval_alert_ids(inc),
            "alerts_not_loaded": self.alerts_not_loaded(inc),
            "new_related_groups": self.new_related_groups(inc),
            # Linked follow-up review (SD-4b, SD-8, SD-9).
            # Linked follow-up review: new keys under follow_up_review (api-contracts G-6);
            # "follow_up" stays the external reference (R3.16).
            "follow_up_of": inc.follow_up_of,
            "follow_up_review": self.follow_up_review(inc),
            "carried_reviewed_ids": list(inc.carried_reviewed_ids),
            "carried_counts": {c["alert_id"]: c["counts"] for c in self.carried_status(inc)},
            "approval_history": self.approval_history(inc),
            "escalation_banner": self.escalation_banner(inc) or None,
            "assessment_changed_keys": self.assessment_changed_keys(inc),
            "briefing_text": render_incident_briefing(self, inc),
        }

    def to_state(self) -> dict[str, Any]:
        """Everything the web app needs, as plain JSON."""
        groups = [self.group_state(item) for item in self.briefing.items]
        incidents = sorted(self.incidents.values(), key=lambda i: (i.created_at, i.incident_id))
        return self._state_tail(groups, incidents)

    def situations_payload(self) -> dict[str, Any]:
        """R16 ``GET /api/situations``: Dev-2's ``situations_view`` unchanged, plus ``groups`` exactly as in
        ``/api/state`` (with ``alerts[]``, Adam's Q-U4), so the view needs no second call. Report stores only."""
        if self.report is None:
            raise WorkflowError("situations are only served for a report-backed store")
        from cmon.intelligence import situations_view
        return {**situations_view(self.report), "groups": [self.group_state(i) for i in self.briefing.items]}

    def group_state(self, item: GroupBriefing) -> dict[str, Any]:
        """One group as in ``/api/state`` (api-contracts 3.3), with ``alerts[]``."""
        g = item.group
        inc = self.incident_for_group(g.group_id)
        return {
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
                "tier": self._group_tier[g.group_id][0].value,
                "tier_reasons": [st.to_dict() for st in self._group_tier[g.group_id][1]],
                "highlighted_alert_ids": list(highlighted_alert_ids([g])),
                "situation_key": self._situation_of.get(g.group_id),
                **({"classes": classes_to_dict(cs)} if (cs := self.group_classes(g.group_id)) is not None
                   else {"classes": []} if self.report is not None else {}),  # G-5 (W7c)
        }

    def _state_tail(self, groups: list[dict[str, Any]], incidents: list[Incident]) -> dict[str, Any]:
        state = {
            "total_alerts": self.briefing.total_alerts,
            "rule_set_version": self.briefing.rule_set_version,
            "groups": groups,
            "incidents": [self.incident_to_dict(i) for i in incidents],
        }
        if self.report is not None:
            state["country"] = self.report.country
            state["as_of"] = self.report.as_of.isoformat()
            state["situations"] = [{"situation_key": k, "situation_id": a.situation.situation_id,
                                    "group_ids": list(a.situation.group_ids),
                                    "tier": ReviewTier(a.review_tier).value,
                                    "tier_reasons": [st.to_dict() for st in a.tier_reasons],
                                    **({"customer_impact": a.customer_impact.to_dict()}
                                       if getattr(a, "customer_impact", None) is not None else {}),
                                    "snapshot": self._snap(a)}
                                   for k, a in sorted(self._assessments.items())]
            state["episodes"] = [{"episode_id": ep.episode_id, "problem_group_ids": list(ep.problem_group_ids),
                                  "transitions": [{"at": t.at.isoformat(), "to_state": t.to_state.value,
                                                   "cause": t.cause, "alert_id": t.alert_id}
                                                  for t in ep.transitions]}
                                 for ep in sorted(self.report.episodes, key=lambda e: e.episode_id)]
        return state


def follow_up_lines(store: IncidentStore, inc: Incident) -> list[str]:
    """Briefing lines for the linked follow-up review (R12.12-R12.17, 9.7.3 element 15).

    Lines read only from the ledger appear only for records with follow-up entries, so a
    record without them reads exactly as before (and as the browser preview shows it)."""
    out: list[str] = []
    changed = store.assessment_changed_keys(inc)
    if changed:
        out.append(f"Assessment details changed since submission: {', '.join(changed)}")
    banner = store.escalation_banner(inc)
    if banner:
        out.append(f"! {banner}")
    if inc.follow_up_of:
        out.append(f"Follow-up of {inc.follow_up_of} (opened by {SYSTEM_ACTOR}; nothing is approved automatically)")
    for r in inc.follow_ups_required:
        out.append(f"Follow-up review required: {', '.join(r['codes'])} -> {r['follow_up_record_id']}")
        out += [f"  - {one_line(t['reason'] if t['reason'].startswith(t['code']) else t['code'] + ' ' + t['reason'])}"
                for t in r["triggers"]]
    for t in store.triggers_since_submission(inc):
        out.append(f"! Follow-up trigger since submission: {', '.join(t['codes'])} (approval is refused; return the "
                   "record to the analyst)")
    # The comparison's informational lines (reference change, fallbacks, "not comparable",
    # R12.2, R12.11, R12.21) are recomputed live; they are in the record view
    # (incident_to_dict "follow_up_info") and the text briefing of records in a chain only,
    # because the browser preview cannot recompute them (R12.20).
    if inc.status is Status.APPROVED and store.report is not None and inc.follow_ups_required:
        out += store.follow_up_info(inc)
    for c in store.carried_status(inc):
        if c["counts"]:
            out.append(f"Reviewed in {c['reviewed_in']}: {c['alert_id']} ({c['how']} by {one_line(c['actor'])} at "
                       f"{_history_time(c['at'])} UTC)")
        else:
            out.append(f"Review again: group review only in {c['reviewed_in']}: {c['alert_id']}")
    for r in inc.related_not_included:
        out.append(f"Related, not in this record: {r['group_id']} ({one_line(r['reason'])})")
    chain = store.approval_history(inc) if (inc.follow_up_of or store.follow_ups_of(inc.incident_id)) else []
    if len(chain) > 1:
        out.append("Approval history of this chain (oldest first):")
        for rec in chain:
            steps = "; ".join(f"{e['action']} by {one_line(e['actor'])} at {_history_time(e['at'])} UTC"
                              + (f" ({one_line(e['comment'])})" if e["action"] == "returned" and e["comment"] else "")
                              for e in rec["entries"]) or "no submission yet"
            out.append(f"  {rec['incident_id']} [{rec['status'].replace('_', ' ')}]: {steps}")
    return out


def impact_basis_text(impact: str, basis: str) -> str:
    """The basis without a leading repeat of the status ("UNKNOWN: ...", "Customer impact
    UNKNOWN: ...") and without trailing full stops (W10b2-07). Mirrored in index.html."""
    for prefix in (f"Customer impact {impact}: ", f"{impact}: "):
        if basis.startswith(prefix) and len(basis) > len(prefix):
            basis = basis[len(prefix):]
            break
    return basis.rstrip(".")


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
    v0 = store.ledger.verify(inc.country)
    if not v0.ok:
        lines.append(f"READ-ONLY: the {inc.country} chain failed verification at seq {v0.first_bad_seq}; "
                     "review, submit, approve and return are refused. A call can still be recorded.")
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
    lines += follow_up_lines(store, inc)
    for g in store.new_related_groups(inc):
        lines.append(("! " if g["higher"] else "") + f"New related group, not in this record: {g['group_id']} "
                     f"({g['recommendation_label']}, first alert {g['first_seen'][11:19]} UTC)")
    new = store.new_since_submission(inc)
    if new and inc.status is Status.APPROVED:
        lines.append(f"{len(new)} alerts after approval, not covered by this decision: {', '.join(new)}")
    elif new and inc.status is Status.PENDING_APPROVAL:
        lines.append(f"{len(new)} new alert(s) since submission, not yet reviewed: {', '.join(new)} "
                     "(approval is refused; return the record to the analyst)")
    tier = inc.tier or ReviewTier.C
    lines += ["", f"Review: {TIER_TEXT[tier]} (tier {tier.value})"]
    reasons = [r["text"] for r in inc.tier_reasons] or [BRIEFING_ONLY_REASON.text]
    lines += [f"  - {one_line(r)}" for r in reasons]
    if inc.review_needed:
        lines.append(f"Review needed: {one_line(inc.review_needed)}")
    if inc.highlighted_alert_ids and tier is not ReviewTier.C:
        lines.append(f"Highlighted alerts: {', '.join(inc.highlighted_alert_ids)}")
    for e in inc.events:
        if e["action"] == "group_reviewed":
            covered = ", ".join(e["payload"]["covered_alert_ids"]) or "no further alerts"
            lines.append(f"Group review by {one_line(e['actor'])} at {_history_time(e['at'])} UTC: "
                         f"{e['payload']['group_id']} covers {covered}"
                         + (" (equivalent evidence)" if e["payload"].get("basis") == "equivalent_evidence" else ""))
    if inc.situation_key:
        lines.append(f"Situation {inc.situation_key}: accepted {', '.join(inc.group_ids)}; "
                     f"rejected {', '.join(inc.rejected_group_ids) or 'none'}")
        k = len(inc.group_ids)
        lines.append(f"{k} of {k + len(inc.rejected_group_ids)} groups of this situation are in this record")  # O-3
    for c in inc.calls:
        lines.append(f"Call already placed at {_history_time(c['at'])[11:16]} by {one_line(c['actor'])}"
                     + (f" ({one_line(c['note'])})" if c["note"] else "")
                     + (f"; recorded on a broken chain (first bad seq {c['chain_broken_at']})"
                        if c.get("chain_broken_at") else "")
                     + (f" in side log {c['side_log']}" if c.get("side_log") else "")
                     + (f" (side log {c['side_log']} failed verification at seq {c['side_log_failed_at']}; "
                        "not verifiable)" if c.get("side_log_failed_at") else ""))
    if inc.follow_up:
        lines.append(f"CMON follow-up complete: {one_line(inc.follow_up['external_ref'])} "
                     f"by {one_line(inc.follow_up['actor'])}")
    missing = store.alerts_not_loaded(inc)
    if missing:  # ba-w6-notes 10.3 condition 3: a ledger-only rebuild never shows "0 alerts after approval"
        lines.append(f"Alerts not loaded in this view (rebuilt from the ledger without alert data): "
                     f"{len(missing)} approval-time alert(s) {', '.join(missing)}; alerts after approval "
                     "cannot be shown")
    pending = store.not_yet_reviewed(inc)
    by_group = [a.alert_id for a in alerts
                if a.alert_id in inc.group_covered_alert_ids and a.alert_id not in inc.reviewed_alert_ids]
    impact, basis = store.customer_impact(inc)
    lines += ["", f"Customer impact: {impact} - {impact_basis_text(impact, one_line(basis))}.", "",
              f"Evidence ({len(inc.reviewed_alert_ids)} of {len(alerts)} reviewed"
              + (f" individually, {len(by_group)} by group review" if by_group else "")
              + (f", {len(pending)} not yet reviewed" if pending and by_group else "") + "):"]
    for a in alerts:
        mark = "x" if a.alert_id in inc.reviewed_alert_ids else ("g" if a.alert_id in inc.group_covered_alert_ids else " ")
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


def _normalise_roles(roles: Mapping[str, Iterable[str]] | None) -> dict[str, frozenset[str]] | None:
    """Synthetic country scopes: name (or "*" for anyone) -> countries. None = no check."""
    if roles is None:
        return None
    out = {}
    for name, countries in roles.items():
        key = "*" if name == "*" else person_key(name)
        out[key] = frozenset(str(c).upper() for c in countries)
    return out


TRIGGER_DIRECTION = {r.code: r.direction for r in TRIGGER_TABLE}  # T rows "increase", D rows "decrease"


def _snapshot(a: "SituationAssessment") -> dict[str, Any]:
    """The assessment snapshot for the ledger (cmon.intelligence.assessment_snapshot), plus
    the two follow-up keys the store can derive from the tier input when Dev-2's snapshot
    does not carry them yet: ``max_severity`` (T7) and ``effective_criticality`` (T6)."""
    from cmon.intelligence import assessment_snapshot
    snap = assessment_snapshot(a)
    ti = getattr(a, "tier_input", None)
    if ti is not None:
        if "max_severity" not in snap:
            sev = [x.severity for g in ti.groups for x in g.problem_alerts]
            snap["max_severity"] = max(sev).name if sev else None
        if "effective_criticality" not in snap:
            snap["effective_criticality"] = ti.effective_criticality
    return snap


def independence_grounds(inc: Incident, approver: str) -> list[str]:
    """Why ``approver`` may not approve or return ``inc`` (R2.9 as decided in SD-9, 9.7.3):
    "initiated", "prepared" and/or "submitted". Empty when independent. ``cmon-system``
    initiates nothing; the approver of an earlier record in the chain is not excluded."""
    grounds = []
    if inc.initiator and same_person(approver, inc.initiator):
        grounds.append("initiated")
    if any(same_person(approver, a) for a, _ in inc.preparers):
        grounds.append("prepared")
    if any(same_person(approver, s) for s in inc.submitters):
        grounds.append("submitted")
    return grounds


def _ordered(triggers: Iterable[Trigger]) -> list[Trigger]:
    order = {r.code: n for n, r in enumerate(TRIGGER_TABLE)}
    uniq = {t.key: t for t in triggers}
    return sorted(uniq.values(), key=lambda t: (order.get(t.code, 99), t.situation_key, t.new_value))


def _codes(triggers: Iterable[Trigger]) -> list[str]:
    return list(dict.fromkeys(t.code for t in _ordered(triggers)))
