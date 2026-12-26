"""W7b-2: SD-8 decrease codes D1, D2, D5, D6, D7, recurrence T8, thresholds and the escalation banner
(sprint-plan 9.7.2, 9.8; requirements R12.23-R12.30, worked example A cases A15-A26). Synthetic data."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

import pytest

import cmon.workflow as wf
from cmon.followup import compare, material_changes, thresholds_from_snapshot
from test_followup import APP, B, BASE_VALUES, Scenario, a, cur, follow_ups, step1
from conftest import review_each  # noqa: E402

RP_XA_TEST = thresholds_from_snapshot({"severity_step": 2, "impact_step": {"txn_failure_rate": "5"},
                                       "recurrence": {"count": 5, "window_minutes": 60},
                                       "profiles": [["RP-XA-TEST", 1]]})
RP_GLOBAL = thresholds_from_snapshot({"severity_step": 1, "recurrence": {"count": 5, "window_minutes": 60},
                                      "profiles": [["RP-GLOBAL", 1]]})


def obs(value, alert_id="XT-203"):
    return {"label": "OBSERVED", "field": "txn_failure_rate", "alert_id": alert_id, "status": "observed",
            "observed": [{"application_id": "TEST-APP-LEDGER", "field": "txn_failure_rate", "alert_id": alert_id,
                          "value": value}]}


B_IMP = cur(customer_impact=obs("9"))
B_CRIT = cur(max_severity="CRITICAL")


def codes(stmts):
    return [s.code for s in stmts]


@pytest.mark.parametrize("case,base,new,changes,thresholds,expected", [
    ("A15", B, ["XT-217"], {"recommendation": "no_action"}, RP_GLOBAL, ["D1"]),
    ("A16", B_IMP, ["XT-218"], {"customer_impact": B["customer_impact"]}, RP_GLOBAL, ["D2"]),
    ("A17", B, [], {"episode_states": [{**B["episode_states"][0], "state": "RECOVERY_VALIDATED"}]}, RP_GLOBAL,
     ["D5"]),
    ("A18", B, ["XT-219"], {"effective_criticality": "TIER3"}, RP_GLOBAL, ["D6"]),
    ("A19", B, ["XT-220"], {"max_severity": "MINOR"}, RP_GLOBAL, ["D7"]),
    ("A20", B, ["XT-221"], {"max_severity": "MINOR"}, RP_XA_TEST, []),
    ("A21", B, ["XT-222"], {"max_severity": "WARNING"}, RP_XA_TEST, ["D7"]),
    ("A22", B, ["XT-223"], {"max_severity": "CRITICAL"}, RP_XA_TEST, ["T7"]),
    ("A23", B_CRIT, ["XT-224"], {"max_severity": "MAJOR"}, RP_XA_TEST, ["D7"]),
    ("A25", B_IMP, ["XT-237"], {"customer_impact": obs("13", "XT-237")}, RP_XA_TEST, []),
    ("A26", B_IMP, ["XT-238"], {"customer_impact": obs("14", "XT-238")}, RP_XA_TEST, ["T2"]),
])
def test_r12_24_to_r12_27_worked_example_a_decrease_and_threshold_cases(case, base, new, changes, thresholds,
                                                                         expected):
    c = copy.deepcopy(base)
    c.update(changes)
    stmts = material_changes(base, c, new, thresholds)
    assert codes(stmts) == expected, case
    for s in stmts:  # R12.23: every reason starts with its code; D codes say "Lower than at approval"
        assert s.text.startswith(f"{s.code} Calculated by rule")
        if s.code.startswith("D"):
            assert "Lower than at approval" in s.text
        if s.code in ("T7", "D7", "T2") and thresholds is RP_XA_TEST:
            assert "RP-XA-TEST v1" in s.text  # R12.23 c: threshold and source named


def test_r12_24_d1_equal_does_not_fire():
    assert material_changes(B, cur(), ["X"]) == ()


def test_r12_25_d2_still_observed_with_another_value_and_not_comparable():
    assert material_changes(B_IMP, cur(customer_impact=obs("12")), ["X"]) == ()
    no_ci = {k: v for k, v in B.items() if k != "customer_impact"}
    assert ("D2", "customer_impact") in compare(no_ci, cur(), ["X"]).not_comparable


def test_r12_26_d5_needs_all_episodes_validated_and_newly_so():
    other = {"resource_id": "xa-test-db07", "condition_id": "pool", "state": "ONGOING", "blockers": []}
    ep = B["episode_states"][0]
    two = cur(episode_states=[ep, other])
    half = cur(episode_states=[{**ep, "state": "RECOVERY_VALIDATED"}, other])
    assert material_changes(two, half, []) == ()
    done = cur(episode_states=[{**ep, "state": "RECOVERY_VALIDATED"}])
    assert material_changes(done, done, []) == ()
    no_ep = {k: v for k, v in B.items() if k != "episode_states"}
    assert ("D5", "episode_states") in compare(no_ep, done, []).not_comparable


def test_9_8_q3_d5_satisfies_precondition_e_for_every_code():
    """D1 together with D5 and no new alert fires both (validation enables Rule 1R)."""
    c = cur(recommendation="no_action", episode_states=[{**B["episode_states"][0], "state": "RECOVERY_VALIDATED"}])
    assert codes(material_changes(B, c, [])) == ["D1", "D5"]


def _index(*rows):
    return [{"alert_id": aid, "timestamp": f"2026-03-10T{t}:00+00:00", "resource_id": res,
             "condition_key": "response_time_high", "event_type": ev}
            for aid, t, res, ev in rows]


def test_r12_28_t8_a24_fires_with_the_full_reason():
    times = ["09:06", "09:15", "09:30", "09:45", "10:00", "10:05"]
    ids = [f"XT-23{n}" for n in range(1, 7)]
    c = cur(alert_index=_index(*[(i, t, APP, "problem") for i, t in zip(ids, times)]))
    stmts = material_changes(B, c, ids, RP_GLOBAL)
    assert codes(stmts) == ["T8"]
    assert stmts[0].text.startswith(
        "T8 Calculated by rule: 6 problem alerts of response_time_high on xa-test-app07 within 60 min after "
        "approval (threshold: more than 5 in 60 min, RP-GLOBAL v1): XT-231, XT-232")


def test_r12_28_t8_boundaries_windows_keys_recovery_and_not_comparable():
    def fire(rows, thr=RP_GLOBAL):
        return codes(material_changes(B, cur(alert_index=_index(*rows)), [r[0] for r in rows], thr))
    # exactly count (5) does not fire: "exceeded" (9.8 Q1); 4 repeats do not fire
    assert fire([(f"R{n}", f"09:{10 + n}", APP, "problem") for n in range(5)]) == []
    assert fire([(f"R{n}", f"09:{10 + n}", APP, "problem") for n in range(4)]) == []
    # windows never carry over: 09:06, 09:20, 09:40, 10:00 (4), then 10:07, 10:10 (2)
    split = [("W1", "09:06", APP, "problem"), ("W2", "09:20", APP, "problem"), ("W3", "09:40", APP, "problem"),
             ("W4", "10:00", APP, "problem"), ("W5", "10:07", APP, "problem"), ("W6", "10:10", APP, "problem")]
    assert fire(split) == []
    # inclusive end (9.8 Q2): the 6th alert at exactly anchor + 60 min counts
    edge = [(f"E{n}", f"09:{10 + n}", APP, "problem") for n in range(5)] + [("E5", "10:10", APP, "problem")]
    assert fire(edge) == ["T8"]
    # two keys of 3 each do not fire; recovery alerts do not count
    two = [(f"K{n}", f"09:{10 + n}", APP, "problem") for n in range(3)] + \
          [(f"L{n}", f"09:{10 + n}", "xa-test-db07", "problem") for n in range(3)]
    assert fire(two) == []
    rec = [(f"R{n}", f"09:{10 + n}", APP, "problem") for n in range(5)] + [("R9", "09:30", APP, "recovery")]
    assert fire(rec) == []
    # baseline alerts never count (only post-baseline IDs)
    assert codes(material_changes(B, cur(alert_index=_index(*edge)), ["E0"], RP_GLOBAL)) == []


class IndexScenario(Scenario):
    """Scenario whose snapshot carries a real alert_index (one condition key per title)."""

    def snapshot(self, a_):
        snap = super().snapshot(a_)
        snap["alert_index"] = sorted(
            ({"alert_id": x.alert_id, "timestamp": x.timestamp.isoformat(), "resource_id": x.resource_id,
              "condition_key": x.title.lower().replace(" ", "_"), "event_type": "problem"}
             for g in self.report.groups if g.group_id in a_.situation.group_ids for x in g.alerts),
            key=lambda r: (r["timestamp"], r["alert_id"]))
        return snap


def test_9_8_q4_t8_one_reason_per_recurrence_key_per_baseline(monkeypatch):
    sc = IndexScenario(monkeypatch)
    sc.store_thresholds = None
    step1(sc)
    st = sc.store
    st.follow_up_thresholds = RP_GLOBAL
    sc.add(*(a(f"XT-3{n:02d}", 3 + n) for n in range(6)), tier="B")  # 6 repeats in 60 min: T8
    (F,) = follow_ups(st)
    req = st.get(F.follow_up_of).follow_ups_required[0]
    assert req["codes"] == ["T8"]
    sc.add(*(a(f"XT-4{n:02d}", 80 + n) for n in range(6)), tier="B")  # a second crossing, same key
    assert st.get(F.incident_id).follow_up_triggers == ()
    sc.add(*(a(f"XT-5{n:02d}", 90 + n, resource="xa-test-db07", title="Disk usage high") for n in range(6)),
           tier="B")  # a crossing on another key is a new reason
    assert [t["codes"] for t in st.get(F.incident_id).follow_up_triggers] == [["T8"]]


def test_r12_24_r12_30_d1_d5_follow_up_keeps_the_recorded_call(monkeypatch):
    sc = Scenario(monkeypatch)
    sc.values = dict(BASE_VALUES, recommendation="call_administrator",
                     episode_states=[{**B["episode_states"][0], "state": "RECOVERY_DETECTED"}])
    aid = step1(sc)
    st = sc.store
    st.record_call(aid, "analyst-x", datetime(2026, 3, 10, 11, 0, tzinfo=timezone.utc), "paged DBA")
    call = st.get(aid).calls
    sc.values.update(recommendation="monitor", episode_states=[{**B["episode_states"][0],
                                                                "state": "RECOVERY_VALIDATED"}])
    st.update_report(sc.build("B"))  # no new alert: D5 satisfies E, so D1 fires too
    (F,) = follow_ups(st)
    assert st.get(aid).follow_ups_required[0]["codes"] == ["D1", "D5"]
    assert st.get(aid).calls == call
    text = st.incident_to_dict(st.get(aid))["briefing_text"]
    assert "Call already placed at 11:00 by analyst-x (paged DBA)" in text
    assert "a call already recorded is not changed" in text


def test_r12_30_banner_on_both_records_when_t1_reaches_call_and_calls_accepted(monkeypatch):
    from test_followup import step2
    sc = Scenario(monkeypatch)
    sc.values["episode_states"] = [{**B["episode_states"][0], "state": "RECOVERY_DETECTED"}]
    aid = step1(sc)
    step2(sc)
    st = sc.store
    (F,) = follow_ups(st)
    text = "Administrator call recommended now; no approval is needed to call. CMON sends nothing."
    for rid in (aid, F.incident_id):
        d = st.incident_to_dict(st.get(rid))
        assert d["escalation_banner"] == text and text in d["briefing_text"]
    review_each(st, F.incident_id, st.alert_ids(F), "analyst-x")
    st.submit(F.incident_id, "analyst-x", st.system_recommendation(st.get(F.incident_id)).value)
    sc.values["episode_states"] = [{**B["episode_states"][0], "state": "ONGOING"}]
    st.update_report(sc.build("C"))  # a blocking follow_up_trigger (T5) while pending
    assert st.triggers_since_submission(st.get(F.incident_id))
    for rid in (F.incident_id, aid):
        status = st.get(rid).status
        n = len(st.get(rid).calls)
        st.record_call(rid, "analyst-q")
        assert len(st.get(rid).calls) == n + 1 and st.get(rid).status is status


def test_no_banner_without_a_t1_to_call(monkeypatch):
    sc = Scenario(monkeypatch)
    step1(sc)
    sc.add(a("XT-204", 3), tier="C")  # T3 only
    (F,) = follow_ups(sc.store)
    assert sc.store.incident_to_dict(F)["escalation_banner"] is None


# --- G-1 (api-contracts) and A-2 (9.7.5 Q16) -----------------------------------------------


def test_g1_ledger_baseline_carries_as_of_rule_set_and_reference_versions():
    from cmon.web.server import load_mobile
    rep = load_mobile("T1")["XA"]
    st = wf.IncidentStore.from_report(rep, clock=lambda: datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc))
    s = rep.assessments[0].situation
    inc = st.open_from_situation(s.situation_key, list(s.group_ids), "Ana")
    snap = next(e for e in inc.history if e.action == "system_recommended").payload["situations"][0]
    assert snap["as_of"] == rep.as_of.isoformat() and snap["rule_set_version"] == st.briefing.rule_set_version
    assert list(snap["reference_versions"]) == list(rep.reference_versions)


def test_a2_update_writes_no_entry_for_snapshot_detail_only_but_submit_records_it_first(monkeypatch):
    sc = Scenario(monkeypatch)
    st = sc.add(a("XT-201", 0), tier="B")
    g = st.briefing.items[0].group.group_id
    iid = st.open_from_situation("S-XA-1", [g], "Ana").incident_id
    review_each(st, iid, ["XT-201"], "Ana")
    st.submit(iid, "Ana", st.system_recommendation(st.get(iid)).value, "x")
    n = len([e for e in st.get(iid).history if e.action == "system_recommended"])
    sc.values["missing_codes"] = ["M4"]  # an assessment detail only
    st.update_report(sc.build("B"))
    inc = st.get(iid)
    assert len([e for e in inc.history if e.action == "system_recommended"]) == n  # R2.4 b: no noise
    assert st.assessment_changed_keys(inc) == ["missing_codes"]
    assert "Assessment details changed since submission: missing_codes" in st.incident_to_dict(inc)["briefing_text"]
    st.decide(iid, "Bo", True, "ok")  # approve recomputes the whole snapshot first (R2.4 c, A-2)
    hist = st.get(iid).history
    sysrecs = [e for e in hist if e.action == "system_recommended"]
    approved = next(e for e in hist if e.action == "approved")
    assert len(sysrecs) == n + 1 and approved.payload["system_recommended_seq"] == sysrecs[-1].seq
    assert list(sysrecs[-1].payload["situations"][0]["missing_codes"]) == ["M4"]


# --- small items: R14.14 override direction under Rule 1R; coverage_start passed to analyse ---------


def _v_sd3_store():
    from cmon.web.server import load_mobile
    rep = load_mobile("T2", "V-SD3")["XA"]
    st = wf.IncidentStore.from_report(rep, clock=lambda: datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc))
    a_ = next(x for x in rep.assessments if x.situation_rule == "Rule 1R")
    inc = st.open_from_situation(a_.situation.situation_key, list(a_.situation.group_ids), "Ana")
    return st, inc


def test_r14_14_override_direction_is_against_the_situation_recommendation_under_rule_1r():
    st, inc = _v_sd3_store()
    sysrec = next(e for e in inc.history if e.action == "system_recommended").payload
    assert (sysrec["recommendation"], sysrec["rule_id"]) == ("monitor", "Rule 1R")
    assert st.system_recommendation(inc).value == "monitor"
    review_each(st, inc.incident_id, st.alert_ids(inc), "Ana")
    from cmon.briefing import Recommendation as R
    from cmon.review import override_direction
    for choice, direction in (("call_administrator", "up"), ("monitor", "none"), ("no_action", "down")):
        assert override_direction(st.system_recommendation(st.get(inc.incident_id)), R(choice)) == direction


def test_server_load_mobile_passes_coverage_start(monkeypatch):
    import cmon.intelligence as intel
    from cmon.mobile_scenario import load_bundle
    from cmon.web.server import load_mobile
    seen = {}
    real = intel.analyse

    def spy(*args, **kw):
        seen["coverage_start"] = kw.get("coverage_start")
        return real(*args, **kw)
    monkeypatch.setattr(intel, "analyse", spy)
    load_mobile("T2")
    assert seen["coverage_start"] == load_bundle("T2", "base").coverage_start
