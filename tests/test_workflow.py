"""Analyst workflow: open incident -> review evidence -> submit -> approve/return."""

from datetime import datetime, timezone

import pytest

from cmon.briefing import Recommendation, build_briefing
from cmon.grouping import group_alerts
from cmon.scenario import shift_alerts
from cmon.workflow import IncidentStore, Status, WorkflowError, incident_id_for

NOW = datetime(2026, 1, 15, 8, 15, tzinfo=timezone.utc)


@pytest.fixture
def store():
    return IncidentStore(build_briefing(group_alerts(shift_alerts())), clock=lambda: NOW)


def gid(store, country, resource):
    return next(i.group.group_id for i in store.briefing.items
                if i.group.country == country and i.group.resource_id == resource)


def ready(store, groups, analyst="Analyst A"):
    inc = store.open_incident(groups, analyst)
    store.review(inc.incident_id, store.alert_ids(inc), analyst)
    return inc


def test_shift_scenario_shape(store):
    assert store.briefing.total_alerts == 16
    assert len(store.briefing.items) == 9
    assert {i.group.country for i in store.briefing.items} == {"JO", "IQ", "AE", "SA"}


def test_open_incident_from_related_groups(store):
    db01 = gid(store, "JO", "jo-amm-db01")
    related = store.items[db01].related_group_ids
    assert related == (gid(store, "JO", "jo-amm-db02"),)
    inc = store.open_incident([db01, *related], "Analyst A")
    assert inc.status is Status.DRAFT and inc.country == "JO"
    assert sorted(store.alert_ids(inc)) == ["JO-1001", "JO-1002", "JO-1003", "JO-1004"]
    assert store.system_recommendation(inc) is Recommendation.CALL_ADMINISTRATOR
    # B-01: the system recommendation is recorded first, then the opening (QA-HIS-01 order).
    assert [e["action"] for e in inc.events] == ["system_recommended", "opened"]


def test_incident_id_is_deterministic(store):
    ids = [gid(store, "JO", "jo-amm-db02"), gid(store, "JO", "jo-amm-db01")]
    inc = store.open_incident(ids, "Analyst A")
    assert inc.incident_id == incident_id_for(tuple(reversed(ids)))
    assert inc.incident_id.startswith("INC-") and len(inc.incident_id) == 12


def test_cannot_mix_countries(store):
    with pytest.raises(WorkflowError, match="cannot mix countries"):
        store.open_incident([gid(store, "JO", "jo-amm-db01"), gid(store, "IQ", "jo-amm-db01")], "Analyst A")


def test_group_belongs_to_only_one_incident(store):
    db01 = gid(store, "JO", "jo-amm-db01")
    store.open_incident([db01], "Analyst A")
    with pytest.raises(WorkflowError, match="already in incident"):
        store.open_incident([db01, gid(store, "JO", "jo-amm-app01")], "Analyst A")


@pytest.mark.parametrize("groups,analyst,msg", [
    ([], "Analyst A", "at least one"),
    (["grp-nope"], "Analyst A", "unknown alert group"),
    (None, "  ", "analyst name is required"),
])
def test_open_validation(store, groups, analyst, msg):
    groups = [gid(store, "SA", "sa-ruh-srv02")] if groups is None else groups
    with pytest.raises(WorkflowError, match=msg):
        store.open_incident(groups, analyst)


def test_submit_requires_every_alert_reviewed(store):
    inc = store.open_incident([gid(store, "JO", "jo-amm-db01")], "Analyst A")
    store.review(inc.incident_id, ["JO-1001"], "Analyst A")
    with pytest.raises(WorkflowError, match="not reviewed: JO-1002, JO-1003"):
        store.submit(inc.incident_id, "Analyst A", "call_administrator")
    store.review(inc.incident_id, ["JO-1002", "JO-1003"], "Analyst A")
    assert store.submit(inc.incident_id, "Analyst A", "call_administrator").status is Status.PENDING_APPROVAL


def test_review_can_be_undone_and_rejects_foreign_alerts(store):
    inc = ready(store, [gid(store, "JO", "jo-amm-db01")])
    store.review(inc.incident_id, ["JO-1002"], "Analyst A", reviewed=False)
    assert "JO-1002" not in inc.reviewed_alert_ids
    with pytest.raises(WorkflowError, match="not in this incident: IQ-2001"):
        store.review(inc.incident_id, ["IQ-2001"], "Analyst A")


def test_override_needs_justification(store):
    inc = ready(store, [gid(store, "JO", "jo-amm-db01")])
    with pytest.raises(WorkflowError, match="justification is required"):
        store.submit(inc.incident_id, "Analyst A", "monitor", justification="  ")
    store.submit(inc.incident_id, "Analyst A", "monitor", justification="Pool recovered at 08:04 per DB team.")
    assert inc.recommendation is Recommendation.MONITOR
    assert "(overrides system)" in inc.events[-1]["detail"]


def test_unknown_recommendation_rejected(store):
    inc = ready(store, [gid(store, "SA", "sa-ruh-stor01")])
    with pytest.raises(WorkflowError, match="unknown recommendation"):
        store.submit(inc.incident_id, "Analyst A", "page_everyone")


def test_four_eyes_approval(store):
    inc = ready(store, [gid(store, "AE", "ae-dxb-sw01")])
    store.submit(inc.incident_id, "Analyst A", "call_administrator")
    with pytest.raises(WorkflowError, match="different person"):
        store.decide(inc.incident_id, " analyst a ", approve=True)
    store.decide(inc.incident_id, "Shift lead B", approve=True)
    assert inc.status is Status.APPROVED and inc.decided_by == "Shift lead B"


def test_cannot_edit_or_decide_out_of_order(store):
    inc = ready(store, [gid(store, "AE", "ae-dxb-sw01")])
    with pytest.raises(WorkflowError, match="not waiting for approval"):
        store.decide(inc.incident_id, "Shift lead B", approve=True)
    store.submit(inc.incident_id, "Analyst A", "call_administrator")
    with pytest.raises(WorkflowError, match="cannot be edited"):
        store.review(inc.incident_id, ["AE-3001"], "Analyst A", reviewed=False)
    with pytest.raises(WorkflowError, match="cannot be edited"):
        store.submit(inc.incident_id, "Analyst A", "monitor", justification="x")


def test_return_requires_comment_then_resubmit(store):
    inc = ready(store, [gid(store, "SA", "sa-ruh-srv02")])
    store.submit(inc.incident_id, "Analyst A", "monitor")
    with pytest.raises(WorkflowError, match="comment is required"):
        store.decide(inc.incident_id, "Shift lead B", approve=False)
    store.decide(inc.incident_id, "Shift lead B", approve=False, comment="Check whether CPU is still high.")
    assert inc.status is Status.RETURNED
    store.submit(inc.incident_id, "Analyst A", "monitor", note="CPU back to 40% at 08:20.")
    assert inc.status is Status.PENDING_APPROVAL and inc.decided_by is None
    # B-01: the ledger starts with the recorded system recommendation.
    assert [e["action"] for e in inc.events] == ["system_recommended", "opened", "reviewed", "submitted",
                                                 "returned", "submitted"]


def test_unknown_incident(store):
    with pytest.raises(WorkflowError, match="unknown incident"):
        store.review("INC-00000000", [], "Analyst A")


def test_incident_briefing_text(store):
    db01, db02 = gid(store, "JO", "jo-amm-db01"), gid(store, "JO", "jo-amm-db02")
    inc = ready(store, [db02, db01])
    store.submit(inc.incident_id, "Analyst A", "call_administrator", note="Both JO DB nodes affected.")
    store.decide(inc.incident_id, "Shift lead B", approve=True, comment="Call the DB administrator.")
    text = store.incident_to_dict(inc)["briefing_text"]
    assert text.splitlines()[0] == f"CMON INCIDENT BRIEFING {inc.incident_id}  [Approved]"
    assert "System recommendation: CALL ADMINISTRATOR" in text
    # groups listed strongest first, as in the briefing
    assert text.index("- jo-amm-db01") < text.index("- jo-amm-db02")
    assert "Customer impact: UNKNOWN" in text
    assert "Evidence (4 of 4 reviewed):" in text
    for a in ("JO-1001", "JO-1002", "JO-1003", "JO-1004"):
        assert f"[x] {a}" in text
    assert "IQ-2001" not in text
    assert "\nApproved by Shift lead B: Call the DB administrator.\n" in text
    # B-01: the decision history is followed by the chain verification line.
    assert "Shift lead B approved: Call the DB administrator.\nChain verified (tamper-evident" in text


def test_state_marks_groups_with_their_incident(store):
    inc = store.open_incident([gid(store, "JO", "jo-amm-db01")], "Analyst A")
    state = store.to_state()
    by = {g["group_id"]: g for g in state["groups"]}
    assert by[gid(store, "JO", "jo-amm-db01")]["incident_id"] == inc.incident_id
    assert by[gid(store, "JO", "jo-amm-db02")]["incident_id"] is None
    assert state["incidents"][0]["status"] == "draft"
    assert sum(len(g["alerts"]) for g in state["groups"]) == state["total_alerts"] == 16


# --- regressions from QA of the workflow commit ------------------------------

def test_four_eyes_normalises_inner_spaces_and_blocks_the_opener(store):
    inc = store.open_incident([gid(store, "SA", "sa-ruh-srv02")], "Ann Lee")
    store.review(inc.incident_id, store.alert_ids(inc), "Ann Lee")
    store.submit(inc.incident_id, "Bob Ray", "monitor")
    for name in ("Ann  Lee", " ann\tlee ", "BOB   RAY"):
        with pytest.raises(WorkflowError, match="different person"):
            store.decide(inc.incident_id, name, approve=True)
    store.decide(inc.incident_id, "Cara Diaz", approve=True)
    assert inc.status is Status.APPROVED


@pytest.mark.parametrize("value", ["false", "true", 0, 1, None])
def test_approve_and_reviewed_must_be_real_booleans(store, value):
    inc = ready(store, [gid(store, "SA", "sa-ruh-stor01")])
    with pytest.raises(WorkflowError, match="reviewed must be true or false"):
        store.review(inc.incident_id, ["SA-4005"], "Analyst A", reviewed=value)
    store.submit(inc.incident_id, "Analyst A", "monitor")
    with pytest.raises(WorkflowError, match="approve must be true or false"):
        store.decide(inc.incident_id, "Shift lead B", approve=value, comment="x")
    assert inc.status is Status.PENDING_APPROVAL


@pytest.mark.parametrize("bad", [123, ["x"], {"a": 1}])
def test_non_string_fields_are_rejected_not_crashing(store, bad):
    with pytest.raises(WorkflowError):
        store.open_incident([gid(store, "SA", "sa-ruh-stor01")], bad)
    with pytest.raises(WorkflowError, match="list of strings"):
        store.open_incident([bad], "Analyst A")


def test_unknown_incident_is_reported_before_missing_fields(store):
    for call in (lambda: store.review("INC-00000000", [], ""),
                 lambda: store.submit("INC-00000000", "", ""),
                 lambda: store.decide("INC-00000000", "", True)):
        with pytest.raises(WorkflowError, match="unknown incident"):
            call()


def test_briefing_keeps_return_history_after_resubmit(store):
    inc = ready(store, [gid(store, "SA", "sa-ruh-srv02")])
    store.submit(inc.incident_id, "Analyst A", "monitor")
    store.decide(inc.incident_id, "Shift lead B", approve=False, comment="Check CPU again.")
    store.submit(inc.incident_id, "Analyst A", "monitor", note="CPU 40% at 08:20.")
    store.decide(inc.incident_id, "Shift lead B", approve=True)
    text = store.incident_to_dict(inc)["briefing_text"]
    assert "Decision history (UTC, append-only ledger):" in text  # B-01: renamed from "History (UTC):"
    assert "Shift lead B returned: Check CPU again." in text
    assert text.count("Analyst A submitted") == 2 and "Shift lead B approved" in text
