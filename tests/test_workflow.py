"""Analyst workflow: open incident -> review evidence -> submit -> approve/return."""

from datetime import datetime, timezone

import pytest

from cmon.briefing import Recommendation, build_briefing
from cmon.grouping import group_alerts
from cmon.scenario import shift_alerts
from cmon.workflow import IncidentStore, Status, WorkflowError, incident_id_for
from conftest import review_each  # noqa: E402

NOW = datetime(2026, 1, 15, 8, 15, tzinfo=timezone.utc)


@pytest.fixture
def store():
    return IncidentStore(build_briefing(group_alerts(shift_alerts())), clock=lambda: NOW)


def gid(store, country, resource):
    return next(i.group.group_id for i in store.briefing.items
                if i.group.country == country and i.group.resource_id == resource)


def ready(store, groups, analyst="Analyst A"):
    inc = store.open_incident(groups, analyst)
    review_each(store, inc.incident_id, store.alert_ids(inc), analyst)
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
    assert [e["action"] for e in inc.events] == ["system_recommended", "tier_assigned", "opened"]  # O-4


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
    review_each(store, inc.incident_id, ["JO-1001"], "Analyst A")
    with pytest.raises(WorkflowError, match="not reviewed: JO-1002, JO-1003"):
        store.submit(inc.incident_id, "Analyst A", "call_administrator")
    review_each(store, inc.incident_id, ["JO-1002", "JO-1003"], "Analyst A")
    assert store.submit(inc.incident_id, "Analyst A", "call_administrator").status is Status.PENDING_APPROVAL


def test_review_can_be_undone_and_rejects_foreign_alerts(store):
    inc = ready(store, [gid(store, "JO", "jo-amm-db01")])
    review_each(store, inc.incident_id, ["JO-1002"], "Analyst A", reviewed=False)
    assert "JO-1002" not in inc.reviewed_alert_ids
    with pytest.raises(WorkflowError, match="not in this incident: IQ-2001"):
        review_each(store, inc.incident_id, ["IQ-2001"], "Analyst A")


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
        review_each(store, inc.incident_id, ["AE-3001"], "Analyst A", reviewed=False)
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
    n = len(store.alert_ids(inc))  # W10d-01: one reviewed entry per alert on tier C
    assert [e["action"] for e in inc.events] == ["system_recommended", "tier_assigned", "opened", *["reviewed"] * n,
                                                 "submitted", "returned", "submitted"]  # O-4


def test_unknown_incident(store):
    with pytest.raises(WorkflowError, match="unknown incident"):
        review_each(store, "INC-00000000", [], "Analyst A")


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
    review_each(store, inc.incident_id, store.alert_ids(inc), "Ann Lee")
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
        review_each(store, inc.incident_id, ["SA-4005"], "Analyst A", reviewed=value)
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
    for call in (lambda: review_each(store, "INC-00000000", [], ""),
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


# === Phase 2 (I-13): tiers, group review, calls, situations, scope, W5b/W6 criteria ===========

from datetime import timedelta  # noqa: E402

import cmon.workflow as wf  # noqa: E402
from cmon.labels import Label, Statement  # noqa: E402

from dev1_stubs import alert as p2a, report_from  # noqa: E402

P2_NOW = datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc)
R = Statement(Label.DERIVED, "stub tier reason", ("Review tier rules v2.1",), "TIER")


@pytest.fixture(autouse=False)
def snap(monkeypatch):
    # cmon.intelligence.assessment_snapshot is Dev-2's; a stand-in with the same role.
    monkeypatch.setattr(wf, "_snapshot", lambda a: {"situation_key": a.situation.situation_key,
                                                    "situation_id": a.situation.situation_id,
                                                    "review_tier": a.review_tier,
                                                    "candidates": [{"resource_id": "xa-db01", "rank": 1}]})


def p2_alerts():
    # S1: app01 (WARNING x2 from two sources, one more from apm) and db01; S2: app09.
    return [p2a("A1", 0, "Response time high", "WARNING", source="apm"),
            p2a("A2", 1, "Response time high", "WARNING", source="probe"),
            p2a("A3", 2, "Response time high", "WARNING", source="apm"),
            p2a("D1", 0, "Disk usage high", "WARNING", resource="xa-db01"),
            p2a("Z1", 0, "Cache slow", "WARNING", resource="xa-app09")]


def p2_store(tier="A", roles=None, alerts=None, ledger=None, clock=None):
    rep = report_from(alerts or p2_alerts(), {"S1": ["xa-app01", "xa-db01"], "S2": ["xa-app09"]},
                      {"S1": (tier, (R,)), "S2": ("C", (R,))})
    return wf.IncidentStore.from_report(rep, ledger=ledger, roles=roles, clock=clock or (lambda: P2_NOW))


def g_of(store, resource):
    return next(g for g, i in store.items.items() if i.group.resource_id == resource)


def acts(store, inc):
    return [e["action"] for e in store.get(inc.incident_id).events]


def test_r3_2_open_from_situation_records_accept_reject_and_snapshot(snap):
    s = p2_store("A")
    inc = s.open_from_situation("S1", [g_of(s, "xa-app01")], "Ana")
    assert acts(s, inc) == ["system_recommended", "tier_assigned", "opened", "correlation_accepted",
                            "correlation_rejected", "candidates_snapshot"]
    inc = s.get(inc.incident_id)
    assert inc.tier.value == "A" and inc.situation_key == "S1"
    assert inc.rejected_group_ids == (g_of(s, "xa-db01"),)
    sysrec = next(e for e in inc.events if e["action"] == "system_recommended")
    assert sysrec["payload"]["situations"][0]["situation_key"] == "S1"


def test_open_from_situation_rejects_foreign_group(snap):
    s = p2_store()
    with pytest.raises(WorkflowError, match="not in situation S1"):
        s.open_from_situation("S1", [g_of(s, "xa-app09")], "Ana")
    with pytest.raises(WorkflowError, match="unknown situation"):
        s.open_from_situation("S9", [], "Ana")


def test_r3_2_tier_a_group_review_covers_group_then_submit(snap):
    s = p2_store("A")
    g = g_of(s, "xa-app01")
    inc = s.open_from_situation("S1", [g], "Ana")
    with pytest.raises(WorkflowError, match="not covered"):
        s.submit(inc.incident_id, "Ana", "monitor")
    s.review_group(inc.incident_id, g, list(s.items[g].group.alert_ids), "Ana")
    inc = s.submit(inc.incident_id, "Ana", "monitor")
    assert inc.status is Status.PENDING_APPROVAL and inc.override_direction == "none"
    gr = next(e for e in inc.events if e["action"] == "group_reviewed")
    assert gr["payload"]["covered_alert_ids"] == ["A1", "A2", "A3"]


def test_r3_3_tier_b_highlighted_first_then_group_review(snap):
    s = p2_store("B")
    g = g_of(s, "xa-app01")
    inc = s.open_from_situation("S1", [g], "Ana")
    hl = list(s.get(inc.incident_id).highlighted_alert_ids)
    assert set(hl) == {"A1", "A2"}  # lead/highest + one per source; A3 is not highlighted
    shown = list(s.items[g].group.alert_ids)
    with pytest.raises(WorkflowError, match="highlighted alerts first"):
        s.review_group(inc.incident_id, g, shown, "Ana")
    review_each(s, inc.incident_id, hl, "Ana")
    s.review_group(inc.incident_id, g, shown, "Ana")
    covered = next(e for e in s.get(inc.incident_id).events if e["action"] == "group_reviewed")
    assert covered["payload"]["covered_alert_ids"] == ["A3"]
    assert s.submit(inc.incident_id, "Ana", "monitor").status is Status.PENDING_APPROVAL


def test_r3_4_tier_c_group_review_refused_and_every_alert_needed(snap):
    s = p2_store("C")
    g = g_of(s, "xa-app01")
    inc = s.open_from_situation("S1", [g], "Ana")
    n = len(s.ledger.entries())
    with pytest.raises(WorkflowError, match="Full review"):
        s.review_group(inc.incident_id, g, list(s.items[g].group.alert_ids), "Ana")
    with pytest.raises(WorkflowError, match="A1, A2, A3"):
        s.submit(inc.incident_id, "Ana", "monitor")
    assert len(s.ledger.entries()) == n  # R2.8: input refusals are not logged


def test_r3_11_stale_group_review_rejected(snap):
    s = p2_store("A")
    g = g_of(s, "xa-app01")
    inc = s.open_from_situation("S1", [g], "Ana")
    n = len(s.ledger.entries())
    with pytest.raises(WorkflowError, match="Group changed: 1 new alerts"):
        s.review_group(inc.incident_id, g, ["A1", "A2"], "Ana")
    assert len(s.ledger.entries()) == n


def test_r3_5_r3_13_downgrade_override_forces_tier_c_upgrade_does_not(snap):
    s = p2_store("A")
    g = g_of(s, "xa-app01")
    inc = s.open_from_situation("S1", [g], "Ana")
    s.review_group(inc.incident_id, g, list(s.items[g].group.alert_ids), "Ana")
    with pytest.raises(WorkflowError, match="downgrade"):
        s.submit(inc.incident_id, "Ana", "no_action", justification="looks fine")
    review_each(s, inc.incident_id, ["A1", "A2", "A3"], "Ana")
    with pytest.raises(WorkflowError, match="justification is required"):
        s.submit(inc.incident_id, "Ana", "no_action")
    inc = s.submit(inc.incident_id, "Ana", "no_action", justification="known batch job")
    assert inc.tier.value == "C" and inc.override_direction == "down"
    assert any(r["code"] == "OVERRIDE" for r in inc.tier_reasons)
    s2 = p2_store("A")
    inc2 = s2.open_from_situation("S1", [g], "Ana")
    s2.review_group(inc2.incident_id, g, list(s2.items[g].group.alert_ids), "Ana")
    inc2 = s2.submit(inc2.incident_id, "Ana", "call_administrator", justification="customer complaints")
    assert inc2.tier.value == "A" and inc2.override_direction == "up"


def test_r3_12_record_call_in_any_status(snap):
    s = p2_store("A")
    g = g_of(s, "xa-app01")
    inc = s.open_from_situation("S1", [g], "Ana")
    s.record_call(inc.incident_id, "Ana", P2_NOW - timedelta(minutes=5), "called DBA on duty")
    s.review_group(inc.incident_id, g, list(s.items[g].group.alert_ids), "Ana")
    s.submit(inc.incident_id, "Ana", "monitor")
    s.record_call(inc.incident_id, "Ana")
    s.decide(inc.incident_id, "Bo", True)
    inc = s.record_call(inc.incident_id, "Ana", note="follow-up call")
    assert len(inc.calls) == 3 and inc.calls[0]["at"] == "2026-01-15T09:55:00+00:00"
    with pytest.raises(WorkflowError, match="future"):
        s.record_call(inc.incident_id, "Ana", P2_NOW + timedelta(minutes=1))


def test_r3_16_follow_up_complete_only_after_approval(snap):
    s = p2_store("A")
    g = g_of(s, "xa-app01")
    inc = s.open_from_situation("S1", [g], "Ana")
    with pytest.raises(WorkflowError, match="only after"):
        s.follow_up_complete(inc.incident_id, "Ana", "CHG-1")
    s.review_group(inc.incident_id, g, list(s.items[g].group.alert_ids), "Ana")
    s.submit(inc.incident_id, "Ana", "monitor")
    s.decide(inc.incident_id, "Bo", True)
    inc = s.follow_up_complete(inc.incident_id, "Ana", "TICKET-SYN-001")
    assert inc.follow_up["external_ref"] == "TICKET-SYN-001" and inc.status is Status.APPROVED


def test_r10_9_country_scope_refused_and_logged_in_target_chain(snap):
    roles = {"Ana": {"XA"}, "Bo": {"XA"}, "Cy": {"XB"}}
    now = [P2_NOW]
    s = p2_store("A", roles=roles, clock=lambda: now[0])
    g = g_of(s, "xa-app01")
    with pytest.raises(WorkflowError, match="no XA scope"):
        s.open_from_situation("S1", [g], "Cy")
    now[0] += timedelta(minutes=2)
    inc = s.open_from_situation("S1", [g], "Ana")
    with pytest.raises(WorkflowError, match="no XA scope"):
        s.record_call(inc.incident_id, "Cy")
    denied = [e for e in s.ledger.entries("XA") if e.action == "access_denied"]
    assert len(denied) == 2 and all(e.actor == "Cy" for e in denied)
    assert denied[0].payload["actor_scope"] == ("XB",)
    assert list(s.ledger.entries("XB")) == []
    # Rate limit: a repeat within the interval is counted, not logged (R2.8 b).
    with pytest.raises(WorkflowError):
        s.record_call(inc.incident_id, "Cy")
    assert len([e for e in s.ledger.entries("XA") if e.action == "access_denied"]) == 2


def test_r2_8_o_6_out_of_scope_open_is_logged_under_open_attempt_not_the_record_id(snap):
    """sprint-plan 9.4 O-6: the pseudo-record "open-attempt", with situation_key and the
    requested group IDs, in the target chain; the real record's history starts clean."""
    roles = {"Ana": {"XA"}, "Cy": {"XB"}}
    s = p2_store("A", roles=roles)
    g = g_of(s, "xa-app01")
    with pytest.raises(WorkflowError, match="no XA scope"):
        s.open_from_situation("S1", [g], "Cy")
    with pytest.raises(WorkflowError, match="no XA scope"):
        s.open_incident([g_of(s, "xa-db01")], "Cy")
    denied = [e for e in s.ledger.entries("XA") if e.action == "access_denied"]
    assert [e.incident_id for e in denied] == ["open-attempt"]   # second one counted (rate limit)
    p = denied[0].payload
    assert p["situation_key"] == "S1" and list(p["group_ids"]) == [g] and p["attempted"] == "open"
    assert "requested_id" not in p and wf.incident_id_for((g,)) not in str(dict(p))
    inc = s.open_from_situation("S1", [g], "Ana")
    assert inc.history[0].action != "access_denied"
    assert all(e.incident_id != inc.incident_id for e in denied)


def test_r3_17_approval_refused_on_new_unreviewed_alert_then_return_and_resubmit():
    # Briefing-only store (tier C): XT-1, XT-2 reviewed and submitted; XT-3 joins the same group.
    a = [p2a("XT-1", 0, "Pool exhausted", "MAJOR"), p2a("XT-2", 1, "Pool exhausted", "MAJOR")]
    clock = [P2_NOW]
    s = IncidentStore(build_briefing(group_alerts(a)), clock=lambda: clock[0])
    inc = s.open_incident([s.briefing.items[0].group.group_id], "Ana")
    review_each(s, inc.incident_id, ["XT-1", "XT-2"], "Ana")
    s.submit(inc.incident_id, "Ana", "monitor", justification="single source")
    s.update_briefing(build_briefing(group_alerts(a + [p2a("XT-3", 2, "Pool exhausted", "MAJOR"),
                                                       p2a("XT-4", 3, "Pool exhausted", "MAJOR")])))
    # O-5: one review_needed entry for the update, listing all its new alert IDs; still pending
    rn = [e for e in s.ledger.entries() if e.action == "review_needed"]
    assert len(rn) == 1 and list(rn[0].payload["alert_ids"]) == ["XT-3", "XT-4"]
    assert s.get(inc.incident_id).status is Status.PENDING_APPROVAL
    n = len(s.ledger.entries())
    with pytest.raises(WorkflowError, match="XT-3.*return the record to the analyst"):
        s.decide(inc.incident_id, "Bo", True)
    assert len(s.ledger.entries()) == n + 1 and s.ledger.entries()[-1].action == "access_denied"
    assert "XT-3" in render_incident(s, inc)
    s.record_call(inc.incident_id, "Ana")  # never blocked
    s.decide(inc.incident_id, "Bo", False, "please review XT-3")
    review_each(s, inc.incident_id, ["XT-3", "XT-4"], "Ana")
    s.submit(inc.incident_id, "Ana", "monitor", justification="single source")
    assert s.decide(inc.incident_id, "Bo", True).status is Status.APPROVED


def render_incident(s, inc):
    return wf.render_incident_briefing(s, s.get(inc.incident_id))


def test_r2_9_approver_differs_from_every_submitter():
    s = IncidentStore(build_briefing(group_alerts(shift_alerts())), clock=lambda: NOW)
    inc = ready(s, [s.briefing.items[-1].group.group_id], "X")
    sysrec = s.system_recommendation(inc).value
    s.submit(inc.incident_id, "X", sysrec)
    s.decide(inc.incident_id, "Y", False, "check again")
    s.submit(inc.incident_id, "Z", sysrec)
    with pytest.raises(WorkflowError, match="initiated, prepared or submitted"):
        s.decide(inc.incident_id, " x ", True)
    assert s.get(inc.incident_id).events[-1]["action"] == "access_denied"
    assert s.decide(inc.incident_id, "W", True).status is Status.APPROVED


def test_r2_8_input_refusals_add_no_entry(store):
    inc = store.open_incident([store.briefing.items[0].group.group_id], "Ana")
    n = len(store.ledger.entries())
    for bad in (lambda: store.submit(inc.incident_id, "Ana", "monitor"),          # before reviews
                lambda: review_each(store, inc.incident_id, ["NOPE"], "Ana"),          # unknown ID
                lambda: store.decide(inc.incident_id, "Bo", True),               # wrong status
                lambda: store.submit(inc.incident_id, "Ana", "bogus")):          # unknown value
        with pytest.raises(WorkflowError):
            bad()
    assert len(store.ledger.entries()) == n


def test_w5b_4_alerts_after_approval_are_shown_not_covered():
    a = [p2a("XT-1", 0, "Pool exhausted", "MAJOR")]
    s = IncidentStore(build_briefing(group_alerts(a)), clock=lambda: P2_NOW)
    inc = ready(s, [s.briefing.items[0].group.group_id], "Ana")
    s.submit(inc.incident_id, "Ana", s.system_recommendation(inc).value)
    s.decide(inc.incident_id, "Bo", True)
    s.update_briefing(build_briefing(group_alerts(a + [p2a("XT-2", 1, "Pool exhausted", "MAJOR")])))
    d = s.incident_to_dict(s.get(inc.incident_id))
    assert d["status"] == "approved" and d["after_approval_alert_ids"] == ["XT-2"]
    assert "1 alerts after approval, not covered by this decision: XT-2" in d["briefing_text"]


def test_w5b_2_new_related_group_is_shown_never_added(snap):
    s = p2_store("A")
    inc = s.open_from_situation("S1", [g_of(s, "xa-app01"), g_of(s, "xa-db01")], "Ana")
    assert s.new_related_groups(s.get(inc.incident_id)) == []
    # A new group joins S1 after the record was opened.
    alerts = p2_alerts() + [p2a("N1", 3, "Pool exhausted", "CRITICAL", resource="xa-mw01")]
    rep = report_from(alerts, {"S1": ["xa-app01", "xa-db01", "xa-mw01"], "S2": ["xa-app09"]},
                      {"S1": ("A", (R,)), "S2": ("C", (R,))})
    s2 = wf.IncidentStore.from_report(rep, ledger=s.ledger, clock=lambda: P2_NOW)
    inc2 = s2.get(inc.incident_id)
    new = s2.new_related_groups(inc2)
    assert [n["group_id"] for n in new] == [g_of(s2, "xa-mw01")] and new[0]["higher"]
    assert g_of(s2, "xa-mw01") not in inc2.group_ids
    assert "! New related group, not in this record" in wf.render_incident_briefing(s2, inc2)


def test_briefing_only_store_keeps_existing_behaviour(store):
    inc = store.open_incident([store.briefing.items[0].group.group_id], "Ana")
    assert [e["action"] for e in inc.events] == ["system_recommended", "tier_assigned", "opened"]  # O-4
    g = inc.group_ids[0]
    with pytest.raises(WorkflowError, match="Full review"):
        store.review_group(inc.incident_id, g, list(store.items[g].group.alert_ids), "Ana")


def test_r1_6_lifecycle_changed_entries_for_open_records(snap):
    from dev1_stubs import at, beats
    alerts = [p2a("A1", 0, "Response time high", "WARNING"), p2a("A2", 1, "Response time high", "WARNING"),
              p2a("R1", 5, "Response time normal", "INFO")]
    hbs = beats(("apm",), 0, 60)
    sit = {"S1": ["xa-app01"]}
    rep = report_from(alerts, sit, {"S1": ("C", (R,))}, heartbeats=hbs, as_of=at(10))
    s = wf.IncidentStore.from_report(rep, clock=lambda: P2_NOW)
    gids = [g.group_id for g in rep.groups if not g.is_recovery]
    inc = s.open_from_situation("S1", gids, "Ana")
    life = [e for e in s.get(inc.incident_id).events if e["action"] == "lifecycle_changed"]
    assert [(e["payload"]["from_state"], e["payload"]["to_state"], e["payload"]["alert_id"]) for e in life] == [
        (None, "DETECTED", "A1"), ("DETECTED", "ONGOING", "A2"), ("ONGOING", "RECOVERY_DETECTED", "R1")]
    later = report_from(alerts, sit, {"S1": ("C", (R,))}, heartbeats=hbs, as_of=at(30))
    s.update_report(later)
    life = [e for e in s.get(inc.incident_id).events if e["action"] == "lifecycle_changed"]
    assert life[-1]["payload"]["to_state"] == "RECOVERY_VALIDATED" and life[-1]["payload"]["alert_id"] == "checks passed"
    n = len(s.ledger.entries())
    s.update_report(later)  # identical recomputation adds nothing
    assert len(s.ledger.entries()) == n


def test_r3_8_new_alert_raises_tier_and_is_not_yet_reviewed(snap):
    s = p2_store("A")
    g = g_of(s, "xa-app01")
    inc = s.open_from_situation("S1", [g], "Ana")
    s.review_group(inc.incident_id, g, list(s.items[g].group.alert_ids), "Ana")
    alerts = p2_alerts() + [p2a("A4", 3, "Response time high", "WARNING")]
    s.update_report(report_from(alerts, {"S1": ["xa-app01", "xa-db01"], "S2": ["xa-app09"]},
                                {"S1": ("B", (R,)), "S2": ("C", (R,))}))
    inc = s.get(inc.incident_id)
    assert inc.tier.value == "B" and "tier raised from A to B" in inc.review_needed and "A4" in inc.review_needed
    # O-5: the raise is in tier_assigned (previous_tier), the new IDs in one review_needed entry
    tiers = [e for e in inc.history if e.action == "tier_assigned"]
    assert tiers[-1].payload["previous_tier"] == "A" and "review_needed" not in tiers[-1].payload
    rn = [e for e in inc.history if e.action == "review_needed"]
    assert len(rn) == 1 and list(rn[0].payload["alert_ids"]) == ["A4"]
    assert "review_needed: tier raised from A to B; new alert(s) A4" in render_incident(s, inc)
    assert s.not_yet_reviewed(inc) == ["A4"]
    with pytest.raises(WorkflowError):
        s.submit(inc.incident_id, "Ana", "monitor")


def test_r3_18_record_wording_has_no_unqualified_banned_terms(snap):
    from dev1_stubs import at, beats
    alerts = [p2a("A1", 0, "Response time high", "WARNING"), p2a("R1", 5, "Response time normal", "INFO")]
    rep = report_from(alerts, {"S1": ["xa-app01"]}, {"S1": ("A", (R,))}, heartbeats=beats(("apm",), 0, 60),
                      as_of=at(30))
    s = wf.IncidentStore.from_report(rep, clock=lambda: P2_NOW)
    g = next(x.group_id for x in rep.groups if not x.is_recovery)
    inc = s.open_from_situation("S1", [g], "Ana")
    s.review_group(inc.incident_id, g, ["A1"], "Ana")
    text = wf.render_incident_briefing(s, s.get(inc.incident_id)).lower()
    assert "recovery confirmed by evidence" in text and "quick review" in text
    for banned in ("acknowledge", "suppress", "validated", "closed", "root cause confirmed"):
        assert banned not in text, banned


def test_o_3_record_view_says_k_of_n_groups_of_the_situation_are_in_this_record(snap):
    s = p2_store("A")
    g = g_of(s, "xa-app01")
    inc = s.open_from_situation("S1", [g], "Ana")
    text = render_incident(s, inc)
    assert "1 of 2 groups of this situation are in this record" in text
    s2 = p2_store("A")
    both = [g_of(s2, "xa-app01"), g_of(s2, "xa-db01")]
    assert "2 of 2 groups of this situation are in this record" in render_incident(
        s2, s2.open_from_situation("S1", both, "Ana"))
