"""W7b-1: SD-4b/SD-8 linked follow-up review (sprint-plan 9.5, 9.6.6, 9.7.2, 9.7.3; requirements R12).

Comparator cases follow worked example A; store cases follow worked example B. All data is
synthetic. Test names carry the criterion ID.
"""

from __future__ import annotations

import copy
import json
import random
from datetime import datetime, timedelta, timezone

import pytest

import cmon.workflow as wf
from cmon.followup import (DEFAULT_THRESHOLDS, TRIGGER_TABLE, compare, material_changes, new_alert_ids_for,
                           not_comparable_line, thresholds_from_snapshot)
from cmon.labels import Label
from cmon.ledger import Ledger
from dev1_stubs import alert, report_from
from conftest import review_each  # noqa: E402

# --------------------------------------------------------------------------------------
# Worked example A: the comparator on snapshots
# --------------------------------------------------------------------------------------

B = {
    "situation_key": "S-XA-1", "as_of": "2026-03-10T09:00:00+00:00",
    "recommendation": "monitor", "tier": "B", "conflict_signals": [],
    "customer_impact": {"label": "UNKNOWN", "field": "txn_failure_rate", "alert_id": "XT-201",
                        "status": "not_observed", "observed": []},
    "episode_states": [{"resource_id": "xa-test-app07", "condition_id": "response_time_high",
                        "state": "RECOVERY_DETECTED", "blockers": []}],
    "candidates": [{"resource_id": "xa-test-app07", "rank": 1, "score": 0.9}],
    "affected_applications": ["TEST-APP-LEDGER"], "effective_criticality": "TIER2", "max_severity": "MAJOR",
    "reference_versions": ["catalogue XA-TEST-CAT v3"], "alert_ids": ["XT-201", "XT-202", "XT-203"],
    "alert_index": [],
}


def cur(**changes):
    c = copy.deepcopy(B)
    c.update(changes)
    return c


def codes(stmts):
    return [s.code for s in stmts]


OBSERVED = {"label": "OBSERVED", "field": "txn_failure_rate", "alert_id": "XT-205", "status": "observed",
            "observed": [{"application_id": "TEST-APP-LEDGER", "field": "txn_failure_rate", "alert_id": "XT-205"}]}


@pytest.mark.parametrize("case,new,changes,expected", [
    ("A1", ["XT-204"], {"recommendation": "call_administrator"}, ["T1"]),
    ("A2", ["XT-205"], {"customer_impact": OBSERVED}, ["T2"]),
    ("A3", ["XT-206"], {"tier": "C"}, ["T3"]),
    ("A4", ["XT-207"], {"conflict_signals": ["SIG1"]}, ["T4"]),
    ("A5", [], {"episode_states": [{"resource_id": "xa-test-app07", "condition_id": "response_time_high",
                                    "state": "ONGOING", "blockers": []}]}, ["T5"]),
    ("A6", ["XT-208"], {"candidates": [{"resource_id": "xa-test-db07", "rank": 1, "score": 0.8}]}, ["T6"]),
    ("A7", ["XT-209"], {"max_severity": "CRITICAL"}, ["T7"]),
    ("A8", ["XT-210"], {}, []),
])
def test_r12_3_to_r12_9_worked_example_a_one_change_one_code(case, new, changes, expected):
    stmts = material_changes(B, cur(**changes), new, DEFAULT_THRESHOLDS)
    assert codes(stmts) == expected, case
    for s in stmts:  # R12.12: a DERIVED statement, "Calculated by rule", citing its code and alert IDs
        assert s.label is Label.DERIVED and s.text.startswith(f"{s.code} Calculated by rule") and s.refs
        assert all(a in s.refs for a in new)


def test_r12_2_precondition_e_by_alert_ids():
    # (a) A5: no new alert, T5 fires.
    assert codes(material_changes(B, cur(episode_states=[{**B["episode_states"][0], "state": "ONGOING"}]), [])) == ["T5"]
    # (b) A10: XT-211 at 08:59, before as_of, not in alert_ids: counts.
    ids, note = new_alert_ids_for(B, {"XT-201": None, "XT-202": None, "XT-203": None,
                                      "XT-211": datetime(2026, 3, 10, 8, 59, tzinfo=timezone.utc)})
    assert ids == ("XT-211",) and note == ""
    assert codes(material_changes(B, cur(max_severity="CRITICAL"), ids)) == ["T7"]
    # (c) changed recommendation, tier and severity but no new alert and no T5: nothing.
    assert material_changes(B, cur(recommendation="call_administrator", tier="C", max_severity="CRITICAL"), []) == ()
    # (d) A10 against B without alert_ids: timestamp rule, no trigger, and the fallback statement.
    old = {k: v for k, v in B.items() if k != "alert_ids"}
    ids, note = new_alert_ids_for(old, {"XT-211": datetime(2026, 3, 10, 8, 59, tzinfo=timezone.utc)})
    assert ids == () and "timestamp rule" in note and "no alert_ids" in note
    assert material_changes(old, cur(max_severity="CRITICAL"), ids) == ()


def test_r12_3_t1_order_and_equal():
    assert codes(material_changes(cur(recommendation="no_action"), cur(recommendation="monitor"), ["X"])) == ["T1"]
    assert codes(material_changes(B, cur(recommendation="monitor"), ["X"])) == []


def test_r12_4_t2_unknown_to_observed_new_field_and_same_field_higher_value():
    unknown = cur(customer_impact={"label": "UNKNOWN", "field": None, "alert_id": None, "status": "no_field",
                                   "observed": []})
    assert codes(material_changes(unknown, cur(customer_impact=OBSERVED), ["XT-205"])) == ["T2"]
    more = copy.deepcopy(OBSERVED)
    more["observed"].append({"application_id": "TEST-APP-LEDGER", "field": "login_failure_rate", "alert_id": "XT-216"})
    stmts = material_changes(cur(customer_impact=OBSERVED), cur(customer_impact=more), ["XT-216"])
    assert codes(stmts) == ["T2"] and "login_failure_rate" in stmts[0].text and "XT-216" in stmts[0].text
    same = copy.deepcopy(OBSERVED)
    same["observed"][0]["alert_id"] = "XT-217"  # same field and application, a higher value
    assert material_changes(cur(customer_impact=OBSERVED), cur(customer_impact=same), ["XT-217"]) == ()


def test_r12_5_r12_6_t3_t4_variants():
    assert codes(material_changes(cur(tier="A"), cur(tier="B"), ["X"])) == ["T3"]
    assert material_changes(cur(tier="C"), cur(tier="C"), ["X"]) == ()
    stmts = material_changes(cur(conflict_signals=["SIG1"]), cur(conflict_signals=["SIG1", "SIG4"]), ["X"])
    assert codes(stmts) == ["T4"] and "conflict signal 4" in stmts[0].text
    assert material_changes(cur(conflict_signals=["SIG1"]), cur(conflict_signals=["SIG1"]), ["X"]) == ()


def test_r12_7_t5_blocker_on_validated_matching_by_resource_and_condition():
    ep = {"resource_id": "xa-test-app07", "condition_id": "response_time_high", "state": "RECOVERY_VALIDATED",
          "blockers": []}
    blocked = {**ep, "blockers": [{"label": "OBSERVED", "text": "apm not reporting since 09:05", "refs": ["hb"]}]}
    assert codes(material_changes(cur(episode_states=[ep]), cur(episode_states=[blocked]), [])) == ["T5"]
    detected = {**ep, "state": "DETECTED"}
    assert material_changes(cur(episode_states=[detected]), cur(episode_states=[{**ep, "state": "ONGOING"}]), []) == ()


def test_r12_8_t6_application_criticality_and_same_leader_other_score():
    assert codes(material_changes(B, cur(affected_applications=["TEST-APP-LEDGER", "TEST-APP-PAY"]), ["X"])) == ["T6"]
    assert codes(material_changes(B, cur(effective_criticality="TIER1"), ["X"])) == ["T6"]
    assert material_changes(B, cur(candidates=[{"resource_id": "xa-test-app07", "rank": 1, "score": 0.4}]), ["X"]) == ()


def test_r12_9_t7_equal_severity_and_severity_step_threshold_named():
    assert material_changes(B, cur(max_severity="MAJOR"), ["X"]) == ()
    step2 = thresholds_from_snapshot({"severity_step": 2, "profiles": [["RP-XA-MB", 1]]})
    assert material_changes(cur(max_severity="WARNING"), cur(max_severity="MINOR"), ["X"], step2) == ()
    stmts = material_changes(cur(max_severity="MINOR"), cur(max_severity="CRITICAL"), ["X"], step2)
    assert codes(stmts) == ["T7"] and "RP-XA-MB v1" in stmts[0].text  # R12.23 c: threshold and source named
    # floor: a rise to CRITICAL always fires, even below the step
    assert codes(material_changes(B, cur(max_severity="CRITICAL"), ["X"], step2)) == ["T7"]


def test_r12_10_not_material_on_their_own():
    # (a) a repeat with T1-T7 unchanged (A8); (d) score change, same leader; (e) missing codes; (b) progress
    # (b) per-episode progress with another episode still ONGOING (W7b-2: D5 fires only when all are validated)
    other = {"resource_id": "xa-test-db07", "condition_id": "pool_exhausted", "state": "ONGOING", "blockers": []}
    two = cur(episode_states=[B["episode_states"][0], other])
    progress = [{**B["episode_states"][0], "state": "RECOVERY_VALIDATED"}, other]
    for c in (cur(), cur(candidates=[{"resource_id": "xa-test-app07", "rank": 1, "score": 0.1}]),
              cur(missing_codes=["M4"])):
        assert material_changes(B, c, ["XT-210"]) == ()
    assert material_changes(two, cur(episode_states=progress), ["XT-210"]) == ()
    # a mixed change fires what its other part fires: lower recommendation, higher tier -> T3
    assert "T3" in codes(material_changes(B, cur(recommendation="no_action", tier="C"), ["X"]))


def test_r12_11_a9_reference_change_alone_creates_nothing_and_is_shown():
    c = cur(reference_versions=["catalogue XA-TEST-CAT v4"], effective_criticality="TIER1")
    cmp = compare(B, c, [])
    assert cmp.triggers == () and cmp.notes == (
        "Reference data changed since approval (catalogue XA-TEST-CAT v3 → catalogue XA-TEST-CAT v4)",)


def test_r12_11_b_prime_cancels_reference_only_changes_and_reports_them_as_explained():
    """9.7.2: triggers = compare(B', current); compare(B, B') is explained and creates nothing."""
    v4 = {"reference_versions": ["catalogue XA-TEST-CAT v4"], "effective_criticality": "TIER1"}
    reassessed = cur(**v4)
    # A11 (re-derived): a repeat plus catalogue v4 -> no trigger; T6 explained by the reference change.
    cmp = compare(B, cur(**v4), ["XT-213"], reassessed_baseline=reassessed)
    assert cmp.triggers == () and [t.code for t in cmp.explained] == ["T6"]
    # A new leading candidate caused by the new alert now creates T6.
    cmp = compare(B, cur(**v4, candidates=[{"resource_id": "xa-test-db07", "rank": 1}]), ["XT-213"],
                  reassessed_baseline=reassessed)
    assert [t.code for t in cmp.triggers] == ["T6"] and [t.code for t in cmp.explained] == ["T6"]


def test_r12_11_fallback_gate_only_t1_and_t7_create():
    c = cur(reference_versions=["catalogue XA-TEST-CAT v4"], recommendation="call_administrator", tier="C",
            max_severity="CRITICAL")
    cmp = compare(B, c, ["XT-214"], reference_gate=True)
    assert [t.code for t in cmp.triggers] == ["T1", "T7"] and [t.code for t in cmp.reference_suspect] == ["T3"]


def test_r12_21_not_comparable_names_triggers_and_keys():
    no_ep = {k: v for k, v in B.items() if k != "episode_states"}
    cmp = compare(no_ep, cur(episode_states=[{**B["episode_states"][0], "state": "ONGOING"}]), [])
    assert cmp.triggers == () and not_comparable_line(cmp.not_comparable) == \
        "Not comparable with this approval: T5, D5 (snapshot has no episode_states)"
    cmp = compare(no_ep, cur(recommendation="call_administrator"), ["XT-204"])
    assert [t.code for t in cmp.triggers] == ["T1"]
    bare = {k: v for k, v in B.items() if k not in ("customer_impact", "conflict_signals", "episode_states")}
    assert not_comparable_line(compare(bare, cur(), ["X"]).not_comparable) == (
        "Not comparable with this approval: T2, D2, T4, T5, D5 (snapshot has no customer_impact, "
        "conflict_signals, episode_states)")
    assert compare(B, cur(), ["X"]).not_comparable == ()
    no_index = {k: v for k, v in B.items() if k != "alert_index"}
    assert not_comparable_line(compare(no_index, cur(), ["X"]).not_comparable) == \
        "Not comparable with this approval: T8 (snapshot has no alert_index)"


def test_r12_23_a_every_sd8_factor_maps_to_a_table_row():
    factors = " ".join(r.factor for r in TRIGGER_TABLE)
    for f in ("severity", "customer impact", "affected services", "probable root cause", "recovery status",
              "recommended action", "recurrence risk"):
        assert f in factors
    assert [r.code for r in TRIGGER_TABLE] == ["T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8",
                                               "D1", "D2", "D5", "D6", "D7"]
    assert {r.code for r in TRIGGER_TABLE if r.direction == "decrease"} == {"D1", "D2", "D5", "D6", "D7"}


# --------------------------------------------------------------------------------------
# Worked example B: the store, end to end
# --------------------------------------------------------------------------------------

APP, DB = "xa-test-app07", "xa-test-db07"
BASE_VALUES = {k: v for k, v in B.items() if k not in ("situation_key", "alert_ids", "as_of")}
BASE_VALUES["episode_states"] = [{**B["episode_states"][0], "state": "ONGOING"}]


class Scenario:
    """A report store whose situation snapshot values are set per update (Dev-2 stand-in)."""

    def __init__(self, monkeypatch, ledger=None, country="XA", shuffle=None):
        self.values = dict(BASE_VALUES)
        self.alerts = []
        self.country, self.shuffle = country, shuffle
        self.now = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)
        monkeypatch.setattr(wf, "_snapshot", self.snapshot)
        self.report = None
        self.ledger = ledger or Ledger()

    def snapshot(self, a):
        ids = sorted(x.alert_id for g in self.report.groups if g.group_id in a.situation.group_ids for x in g.alerts)
        return {**copy.deepcopy(self.values), "situation_key": a.situation.situation_key,
                "group_ids": list(a.situation.group_ids), "alert_ids": ids}

    def build(self, tier):
        self.values["tier"] = tier  # the snapshot's tier follows the report's tier
        alerts = list(self.alerts)
        if self.shuffle is not None:
            self.shuffle.shuffle(alerts)
        self.report = report_from(alerts, {"S-XA-1": [APP, DB]}, {"S-XA-1": (tier, ())}, country=self.country,
                                  as_of=datetime(2026, 3, 10, 9, 30, tzinfo=timezone.utc))
        return self.report

    def add(self, *alerts, tier, **values):
        self.alerts += alerts
        self.values.update(values)
        rep = self.build(tier)
        if not hasattr(self, "store"):
            self.store = wf.IncidentStore.from_report(rep, ledger=self.ledger, clock=lambda: self.now)
        else:
            self.store.update_report(rep)
        return self.store


def a(aid, minute, sev="MAJOR", source="apm", resource=APP, title="Response time high", country="XA"):
    return alert(aid, minute, title, sev, source=source, resource=resource, country=country)


def step1(sc):
    st = sc.add(a("XT-201", 0), a("XT-202", 1), a("XT-203", 2), tier="B")
    g = st.briefing.items[0].group.group_id
    inc = st.open_from_situation("S-XA-1", [g], "analyst-x")
    iid = inc.incident_id
    review_each(st, iid, ["XT-201"], "analyst-x")
    st.review_group(iid, g, ["XT-201", "XT-202", "XT-203"], "analyst-x")
    st.submit(iid, "analyst-x", st.system_recommendation(st.get(iid)).value, "synthetic")
    st.decide(iid, "approver-y", True, "ok")
    return iid


def step2(sc):
    return sc.add(a("XT-204", 3, "CRITICAL"), tier="C", recommendation="call_administrator", max_severity="CRITICAL")


def hashes(store, iid):
    return [(e.seq, e.hash) for e in store.ledger.entries("XA", iid)]


def follow_ups(store):
    return [i for i in store.incidents.values() if i.follow_up_of]


def test_r12_12_r12_1_step2_creates_one_draft_follow_up_and_leaves_a_unchanged(monkeypatch):
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    before = hashes(sc.store, aid)
    approved_entry = next(e for e in sc.store.ledger.entries("XA", aid) if e.action == "approved")
    step2(sc)
    st = sc.store
    A = st.get(aid)
    assert A.status is wf.Status.APPROVED
    after = hashes(st, aid)
    assert after[:len(before)] == before  # R12.1: earlier entries byte-identical
    added = [e for e in st.ledger.entries("XA", aid)][len(before):]
    assert [e.action for e in added if e.action.startswith("follow_up")] == ["follow_up_required"]
    assert not {e.action for e in added} & {"returned", "submitted", "approved", "reviewed", "group_reviewed"}
    assert st.ledger.verify("XA").ok and st.ledger.entry("XA", approved_entry.seq).hash == approved_entry.hash
    (req,) = A.follow_ups_required
    assert req["codes"] == ["T1", "T3", "T7"] and req["baseline_seq"] == approved_entry.payload["system_recommended_seq"]
    (F1,) = follow_ups(st)
    assert req["follow_up_record_id"] == F1.incident_id and F1.follow_up_of == aid
    opened = next(e for e in st.ledger.entries("XA", F1.incident_id) if e.action == "opened")
    assert opened.actor == "cmon-system" and F1.status is wf.Status.DRAFT and F1.tier is wf.ReviewTier.C
    actions = [e.action for e in st.ledger.entries("XA", F1.incident_id)]
    assert actions[:3] == ["opened", "system_recommended", "tier_assigned"]
    assert list(opened.payload["carried_reviewed_ids"]) == ["XT-201", "XT-202", "XT-203"]
    assert set(opened.payload["alert_ids"]) == {"XT-201", "XT-202", "XT-203", "XT-204"}  # R12.13 a, c
    d = st.incident_to_dict(A)
    assert "Follow-up review required: T1, T3, T7 -> " + F1.incident_id in d["briefing_text"]
    assert f"Follow-up of {aid}" in st.incident_to_dict(F1)["briefing_text"]


def test_r12_14_carried_reviews_under_tier_c_and_tier_b(monkeypatch):
    sc = Scenario(monkeypatch)
    step1(sc)
    step2(sc)
    st = sc.store
    (F1,) = follow_ups(st)
    carried = {c["alert_id"]: c for c in st.carried_status(F1)}
    assert carried["XT-201"]["counts"] and carried["XT-201"]["how"] == "individually"
    assert not carried["XT-202"]["counts"] and not carried["XT-203"]["counts"]
    with pytest.raises(wf.WorkflowError) as e:
        st.submit(F1.incident_id, "analyst-x", st.system_recommendation(F1).value)
    msg = str(e.value)
    assert "XT-202" in msg and "XT-203" in msg and "XT-204" in msg and "XT-201" not in msg
    text = st.incident_to_dict(F1)["briefing_text"]
    assert "Review again: group review only in" in text and "Reviewed in" in text
    # With the follow-up recomputed as tier B, any carried review counts: only XT-204 (highlighted) is named.
    sc.add(tier="B")
    F1 = st.get(F1.incident_id)
    assert F1.tier is wf.ReviewTier.B
    must, _ = st.review_gaps(F1)
    assert "XT-201" not in must and "XT-202" not in must and "XT-203" not in must


def test_r12_15_step3_one_trigger_entry_dedup_and_no_second_record(monkeypatch):
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    step2(sc)
    st = sc.store
    a_count = len(st.ledger.entries("XA", aid))
    sc.add(a("XT-212", 4, "WARNING", source="probe"), tier="C", conflict_signals=["SIG1"])
    (F1,) = follow_ups(st)
    assert [t["codes"] for t in F1.follow_up_triggers] == [["T4"]]
    assert len(st.ledger.entries("XA", aid)) == a_count and len(st.incidents) == 2
    n = len(st.ledger.entries("XA"))
    for _ in range(10):
        st.update_report(sc.build("C"))
    assert len(st.get(F1.incident_id).follow_up_triggers) == 1
    assert not [e for e in st.ledger.entries("XA")[n:] if e.action.startswith("follow_up")]


def test_r12_15_trigger_while_pending_blocks_approval_until_return_and_resubmit(monkeypatch):
    sc = Scenario(monkeypatch)
    sc.values["episode_states"] = [{**B["episode_states"][0], "state": "RECOVERY_DETECTED"}]
    step1(sc)
    step2(sc)
    st = sc.store
    (F1,) = follow_ups(st)
    fid = F1.incident_id
    review_each(st, fid, st.alert_ids(F1), "analyst-x")
    st.submit(fid, "analyst-x", st.system_recommendation(st.get(fid)).value)
    # T5 with no new alert (the source went silent): one follow_up_trigger, approval refused and logged.
    sc.values["episode_states"] = [{**B["episode_states"][0], "state": "ONGOING"}]
    st.update_report(sc.build("C"))
    F1 = st.get(fid)
    assert F1.status is wf.Status.PENDING_APPROVAL and [t["codes"] for t in F1.follow_up_triggers] == [["T5"]]
    n = len(st.ledger.entries("XA", fid))
    with pytest.raises(wf.WorkflowError, match="new follow-up trigger.*T5.*return the record"):
        st.decide(fid, "approver-y", True, "ok")
    assert st.ledger.entries("XA", fid)[-1].action == "access_denied" and len(st.ledger.entries("XA", fid)) == n + 1
    assert st.incident_to_dict(st.get(fid))["follow_up_review"]["triggers_since_submission"]
    st.decide(fid, "approver-y", False, "new T5")
    st.submit(fid, "analyst-x", st.system_recommendation(st.get(fid)).value)
    assert st.decide(fid, "approver-y", True, "ok").status is wf.Status.APPROVED


def test_r12_17_sd9_step4_preparer_and_submitter_refused_original_approver_accepted(monkeypatch):
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    step2(sc)
    st = sc.store
    sc.add(a("XT-212", 4, "WARNING", source="probe"), tier="C", conflict_signals=["SIG1"])
    (F1,) = follow_ups(st)
    fid = F1.incident_id
    review_each(st, fid, ["XT-201", "XT-202", "XT-203"], "analyst-z")  # stands in for the class review (W7c)
    review_each(st, fid, ["XT-204", "XT-212"], "analyst-x")
    st.submit(fid, "analyst-x", st.system_recommendation(st.get(fid)).value)
    for who, ground in (("analyst-x", "prepared, submitted"), ("Analyst-Z", "prepared")):
        n = len(st.ledger.entries("XA", fid))
        with pytest.raises(wf.WorkflowError, match=f"this approver {ground} it"):
            st.decide(fid, who, True, "")
        assert st.ledger.entries("XA", fid)[-1].action == "access_denied"
    assert st.decide(fid, "approver-y", True, "ok").status is wf.Status.APPROVED  # the original approver
    # Element 15: the whole chain's approval history, oldest first, from the ledger.
    hist = st.approval_history(st.get(fid))
    assert [h["incident_id"] for h in hist] == [aid, fid]
    assert [e["action"] for e in hist[0]["entries"]] == ["submitted", "approved"]
    assert "Approval history of this chain" in st.incident_to_dict(st.get(fid))["briefing_text"]


def test_r12_16_step5_chain_f2_follows_f1_and_a_gains_nothing(monkeypatch):
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    step2(sc)
    st = sc.store
    (F1,) = follow_ups(st)
    fid = F1.incident_id
    review_each(st, fid, st.alert_ids(F1), "analyst-x")
    st.submit(fid, "analyst-x", st.system_recommendation(st.get(fid)).value)
    st.decide(fid, "approver-y", True, "ok")
    a_count = len(st.ledger.entries("XA", aid))
    sc.add(a("XT-215", 20, resource=DB, title="Disk usage high"), tier="C",
           candidates=[{"resource_id": DB, "rank": 1, "score": 0.9}])
    f2 = [i for i in follow_ups(st) if i.follow_up_of == fid]
    assert len(f2) == 1 and len(st.ledger.entries("XA", aid)) == a_count
    assert [r["codes"] for r in st.get(fid).follow_ups_required] == [["T6"]]
    assert len(st.approval_history(f2[0])) == 3


def test_r12_18_nothing_automatic_and_cmon_system_name_refused_and_rate_limited(monkeypatch):
    sc = Scenario(monkeypatch)
    step1(sc)
    step2(sc)
    st = sc.store
    (F1,) = follow_ups(st)
    fid = F1.incident_id
    for _ in range(20):
        st.update_report(sc.build("C"))
    F1 = st.get(fid)
    assert F1.status is wf.Status.DRAFT and not {e.action for e in F1.history} & {"submitted", "approved"}
    sys_actions = {e.action for e in F1.history if e.actor == "cmon-system"}
    assert sys_actions <= {"opened", "system_recommended", "tier_assigned", "lifecycle_changed", "review_needed",
                           "follow_up_required", "follow_up_trigger"}
    n = len(st.ledger.entries("XA", fid))
    with pytest.raises(wf.WorkflowError, match="reserved system actor"):
        st.submit(fid, "CMON-System", "monitor")
    assert len(st.ledger.entries("XA", fid)) == n + 1
    for _ in range(5):
        with pytest.raises(wf.WorkflowError):
            review_each(st, fid, ["XT-204"], "cmon\u00a0system".replace("\u00a0", "-"))
    assert len(st.ledger.entries("XA", fid)) == n + 1
    sc.now += timedelta(minutes=2)
    with pytest.raises(wf.WorkflowError):
        st.decide(fid, "cmon-system", True, "")
    last = st.ledger.entries("XA", fid)[-1]
    assert last.action == "access_denied" and last.payload["repeats_not_logged"] == 5


def test_r12_22_determinism_two_runs_and_shuffled_input(monkeypatch):
    def run(seed):
        sc = Scenario(monkeypatch, shuffle=random.Random(seed) if seed else None)
        step1(sc)
        step2(sc)
        sc.add(a("XT-212", 4, "WARNING", source="probe"), tier="C", conflict_signals=["SIG1"])
        return [(e.incident_id, e.action, json.dumps(e.to_dict()["payload"], sort_keys=True))
                for e in sc.store.ledger.entries("XA")]
    first = run(None)
    assert run(None) == first and run(7) == first


def test_r12_13_rejected_group_is_related_not_pulled_and_remove_groups(monkeypatch):
    sc = Scenario(monkeypatch)
    st = sc.add(a("XT-201", 0), a("XT-301", 0, resource=DB, title="Disk usage high"), tier="B")
    app_g = next(i.group.group_id for i in st.briefing.items if i.group.resource_id == APP)
    db_g = next(i.group.group_id for i in st.briefing.items if i.group.resource_id == DB)
    aid = st.open_from_situation("S-XA-1", [app_g], "analyst-x").incident_id  # db group rejected
    review_each(st, aid, ["XT-201"], "analyst-x")
    st.submit(aid, "analyst-x", st.system_recommendation(st.get(aid)).value, "x")
    st.decide(aid, "approver-y", True, "ok")
    # New alerts in the rejected db group and in a group that joins later; T1 fires.
    sc.add(a("XT-302", 1, resource=DB, title="Disk usage high"), a("XT-401", 15, resource=DB, title="Queue depth"),
           a("XT-202", 1), tier="B", recommendation="call_administrator")
    (F,) = follow_ups(st)
    db_now = next(i.group.group_id for i in st.briefing.items if "XT-301" in i.group.alert_ids)
    assert db_now not in F.group_ids and [r["group_id"] for r in F.related_not_included] == [db_now]
    assert "Related, not in this record: " + db_now in st.incident_to_dict(F)["briefing_text"]
    assert db_g in st.get(aid).rejected_group_ids
    joined = next(g for g in F.group_ids if g != app_g and g in st.items)
    n = len(st.ledger.entries("XA", F.incident_id))
    with pytest.raises(wf.WorkflowError, match="reason is required"):
        st.remove_groups(F.incident_id, [joined], "analyst-x", "  ")
    assert len(st.ledger.entries("XA", F.incident_id)) == n
    F = st.remove_groups(F.incident_id, [joined], "analyst-x", "different service")
    rej = [e for e in F.history if e.action == "correlation_rejected" and e.payload.get("removed")]
    assert len(rej) == 1 and rej[0].payload["reason"] == "different service" and joined not in F.group_ids
    assert joined in [g["group_id"] for g in st.new_related_groups(st.get(aid))]  # still visible on A (R12.13 e)
    review_each(st, F.incident_id, st.alert_ids(F), "analyst-x")
    st.submit(F.incident_id, "analyst-x", st.system_recommendation(F).value, "x")
    with pytest.raises(wf.WorkflowError, match="cannot be edited"):
        st.remove_groups(F.incident_id, [app_g], "analyst-x", "late")


def test_r12_19_other_country_alerts_never_fire_for_xa(monkeypatch):
    ledger = Ledger()
    sc = Scenario(monkeypatch, ledger=ledger)
    aid = step1(sc)
    xa_before = [(e.seq, e.hash) for e in ledger.entries("XA")]
    sb = Scenario(monkeypatch, ledger=ledger, country="XB")
    sb.values = dict(BASE_VALUES, recommendation="call_administrator", tier="C", max_severity="CRITICAL")
    sb.add(*(a(x, m, country="XB") for x, m in (("XT-201", 0), ("XT-202", 1), ("XT-203", 2))), tier="C")
    sb.add(a("XT-204", 3, "CRITICAL", country="XB"), tier="C")
    monkeypatch.setattr(wf, "_snapshot", sc.snapshot)
    assert [(e.seq, e.hash) for e in ledger.entries("XA")] == xa_before
    assert not [e for e in ledger.entries("XB") if e.action.startswith("follow_up")]
    assert sc.store.get(aid).status is wf.Status.APPROVED and not follow_ups(sc.store)
    with pytest.raises(wf.WorkflowError, match="same country"):
        sc.store.update_report(sb.report)
    # A briefing-only (unscoped) store has no follow-ups at all.
    from cmon.web.server import load_alerts, make_store
    assert make_store(load_alerts("shift")).evaluate_follow_ups() == []


def test_r12_20_export_shows_the_flag_only_after_it_exists(monkeypatch):
    import cmon.web.server as srv
    from cmon.web.server import export_preview
    monkeypatch.setattr(srv, "situations_boot", lambda store, country=None: {})  # the stub report has no situations view
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    def boot(html):
        raw = html.split('type="application/json">', 1)[1].split("</script>", 1)[0]
        return json.loads(raw.replace("<\\/", "</"))["state"]

    before = boot(export_preview(sc.store, "mobile", country="XA"))
    assert not any(i["follow_up_review"]["required"] or i["follow_up_of"] for i in before["incidents"])
    step2(sc)
    (F1,) = follow_ups(sc.store)
    by_id = {i["incident_id"]: i for i in boot(export_preview(sc.store, "mobile", country="XA"))["incidents"]}
    assert by_id[F1.incident_id]["status"] == "draft" and by_id[F1.incident_id]["follow_up_of"] == aid
    assert by_id[aid]["follow_up_review"]["record_id"] == F1.incident_id


def test_r12_23_e_record_call_is_never_blocked_by_a_follow_up(monkeypatch):
    sc = Scenario(monkeypatch)
    sc.values["episode_states"] = [{**B["episode_states"][0], "state": "RECOVERY_DETECTED"}]
    aid = step1(sc)
    step2(sc)
    st = sc.store
    (F1,) = follow_ups(st)
    fid = F1.incident_id
    st.record_call(fid, "analyst-x")                      # DRAFT
    st.record_call(aid, "analyst-x")                      # approved record with an open follow-up
    review_each(st, fid, st.alert_ids(F1), "analyst-x")
    st.submit(fid, "analyst-x", st.system_recommendation(st.get(fid)).value)
    sc.values["episode_states"] = [{**B["episode_states"][0], "state": "ONGOING"}]
    st.update_report(sc.build("C"))                       # blocking trigger while pending
    st.record_call(fid, "approver-y")                     # PENDING and blocked
    st.decide(fid, "analyst-q", False, "check T5")
    st.record_call(fid, "analyst-q")                      # RETURNED
    calls = st.get(fid).calls
    assert len(calls) == 3 and len(st.get(aid).calls) == 1
    # SD-9: recording a call never disqualifies anyone (approver-y called, then approves).
    st.submit(fid, "analyst-x", st.system_recommendation(st.get(fid)).value)
    assert st.decide(fid, "approver-y", True, "ok").status is wf.Status.APPROVED


def test_b_prime_reassessment_at_store_level(monkeypatch):
    """9.7.2: with reference versions changed, the store re-assesses the baseline's alerts
    (reassess hook) and only new evidence fires; the reference part is reported as explained."""
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    seen = {}

    def reassess(alert_ids, as_of):
        seen["args"] = (alert_ids, as_of)
        rep = report_from([x for x in sc.alerts if x.alert_id in alert_ids], {"S-XA-1": [APP, DB]},
                          {"S-XA-1": ("B", ())})
        old = sc.values
        sc.values = dict(old, effective_criticality="TIER1", reference_versions=["catalogue XA-TEST-CAT v4"])
        sc.report, keep = rep, sc.report
        snap_rep = type("R", (), {"assessments": rep.assessments, "groups": rep.groups,
                                  "reference_versions": ("catalogue XA-TEST-CAT v4",)})()
        out = snap_rep
        sc.values_reassessed = dict(sc.values)
        sc.report = keep
        sc.values = old
        return out

    sc.store.reassess = reassess
    # A11: a repeat plus catalogue v4 (criticality TIER1): nothing, and the change is explained.
    sc.add(a("XT-213", 2), tier="B", effective_criticality="TIER1", reference_versions=["catalogue XA-TEST-CAT v4"])
    assert not follow_ups(sc.store)
    assert seen["args"][0] == ("XT-201", "XT-202", "XT-203") and seen["args"][1] is not None
    info = sc.store.follow_up_info(sc.store.get(aid))
    assert any(line.startswith("Changed since approval, explained by the reference-data change") and "T6" in line
               for line in info)
    # Without the hook: the fallback gate, said so; T6 does not create a follow-up.
    sc.store.reassess = None
    sc.add(a("XT-218", 2), tier="B", candidates=[{"resource_id": DB, "rank": 1}])
    assert not follow_ups(sc.store)
    assert any("reference-change gate applied" in line for line in sc.store.follow_up_info(sc.store.get(aid)))


def test_mobile_t1_approved_then_t2_gives_no_follow_up_as_estimated():
    """Adam's estimate (9.7.2): approve at T1, re-evaluate at T2: 0 follow-ups. W7b-2 actual: XA 0;
    XB 1, a D5 on XB:MB-101 (its only problem episode is RECOVERY_VALIDATED at T2). Reported."""
    from cmon.web.server import load_mobile
    now = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)
    t1, t2 = load_mobile("T1"), load_mobile("T2")
    for c in ("XA", "XB"):
        st = wf.IncidentStore.from_report(t1[c], clock=lambda: now)
        for s in t1[c].assessments:
            inc = st.open_from_situation(s.situation.situation_key, list(s.situation.group_ids), "Ana")
            review_each(st, inc.incident_id, st.alert_ids(inc), "Ana")
            st.submit(inc.incident_id, "Ana", st.system_recommendation(inc).value, "synthetic")
            st.decide(inc.incident_id, "Bo", True, "ok")
        st.update_report(t2[c])
        fus = [i for i in st.incidents.values() if i.follow_up_of]
        codes_ = sorted(c_ for i in st.incidents.values() for r in i.follow_ups_required for c_ in r["codes"])
        assert (len(fus), codes_) == ((0, []) if c == "XA" else (1, ["D5"])), c
        assert all(i.status is wf.Status.APPROVED for i in st.incidents.values() if not i.follow_up_of)


# --------------------------------------------------------------------------------------
# R2.9 as decided in SD-9 (9.7.3): one independence rule for every record
# --------------------------------------------------------------------------------------


def _ordinary(clock=None):
    from cmon.web.server import load_alerts, make_store
    st = make_store(load_alerts("shift"), clock=clock)
    g = st.briefing.items[0].group.group_id
    return st, st.open_incident([g], "Opener").incident_id


def _submit(st, iid, who):
    st.submit(iid, who, st.system_recommendation(st.get(iid)).value)


def test_r2_9_sd9_matrix_on_ordinary_records():
    st, iid = _ordinary()
    ids = st.alert_ids(st.get(iid))
    review_each(st, iid, ids[:1], "Reviewer R")
    review_each(st, iid, ids[1:], "Analyst X")
    _submit(st, iid, "Analyst X")
    for who, ground in (("Opener", "initiated"), ("reviewer  r", "prepared"), ("analyst x", "prepared, submitted")):
        with pytest.raises(wf.WorkflowError, match=f"this approver {ground} it"):
            st.decide(iid, who, True, "")
    st.decide(iid, "Returner Y", False, "check")      # returning does not prepare
    st.record_call(iid, "Caller C")                    # a call never disqualifies (SD-1)
    _submit(st, iid, "Analyst X")
    assert st.decide(iid, "Returner Y", True, "ok").status is wf.Status.APPROVED
    st2, iid2 = _ordinary()
    review_each(st2, iid2, st2.alert_ids(st2.get(iid2)), "Opener")
    st2.record_call(iid2, "Caller C")
    _submit(st2, iid2, "Opener")
    assert st2.decide(iid2, "Caller C", True, "ok").status is wf.Status.APPROVED


def test_r2_9_sd9_x_submits_y_returns_z_resubmits_x_approves_refused():
    st, iid = _ordinary()
    review_each(st, iid, st.alert_ids(st.get(iid)), "Opener")
    _submit(st, iid, "X")
    st.decide(iid, "Y", False, "again")
    _submit(st, iid, "Z")
    with pytest.raises(wf.WorkflowError, match="this approver submitted it"):
        st.decide(iid, "X", True, "")


def test_r12_21a_c_not_comparable_codes_pair_each_t_with_its_d_in_r12_21_order():
    """Lara W10d re-test R12.4-21a: the line lists T2, D2, T4, T5, D5, T8, not TRIGGER_TABLE order.
    Her baseline has no alert_index, so T8 is also not comparable."""
    no_idx = {k: v for k, v in B.items() if k != "alert_index"}
    a = {k: v for k, v in no_idx.items() if k != "episode_states"}  # R12.21a
    cmp = compare(a, cur(episode_states=[{**B["episode_states"][0], "state": "ONGOING"}]), [])
    assert cmp.triggers == () and not_comparable_line(cmp.not_comparable) == \
        "Not comparable with this approval: T5, D5, T8 (snapshot has no episode_states, alert_index)"
    c = {k: v for k, v in no_idx.items() if k not in ("customer_impact", "conflict_signals", "episode_states")}
    assert not_comparable_line(compare(c, cur(), ["X"]).not_comparable) == (  # R12.21c
        "Not comparable with this approval: T2, D2, T4, T5, D5, T8 (snapshot has no customer_impact, "
        "conflict_signals, episode_states, alert_index)")
    # Input order does not matter.
    pairs = [("T8", "alert_index"), ("D5", "episode_states"), ("D2", "customer_impact"), ("T2", "customer_impact")]
    assert not_comparable_line(pairs) == not_comparable_line(pairs[::-1]) == (
        "Not comparable with this approval: T2, D2, D5, T8 (snapshot has no customer_impact, episode_states, "
        "alert_index)")
