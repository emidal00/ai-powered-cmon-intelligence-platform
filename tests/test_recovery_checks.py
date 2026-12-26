"""SD-3 recovered-CRITICAL checklist K0-K6 and Rule 1R (Tala, Dev-2).

Criteria: R14.1-R14.13, R14.16 (requirements, worked example D; sprint plan 9.6.2 as
amended by 9.7.5 W6d-Q3, Q7, Q9, Q10, Q15). Each test changes one fact from base D1
and checks that exactly the expected check, and so the recommendation, changes.
Synthetic data only.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

import pytest

import refkit as K
from cmon import recovery_checks as rc
from cmon.intelligence import IntelligenceConfig, analyse, assessment_snapshot, headed_statements
from cmon.labels import Statement
from cmon.models import Alert, Heartbeat, Severity
from cmon.reference import MandatoryCall, reference_from_documents

pytestmark = pytest.mark.usefixtures("standin_pipeline")

DAY = datetime(2026, 6, 1, tzinfo=timezone.utc)
AS_OF = DAY.replace(hour=10, minute=30)
RID = "xa-test-app09"
APP = "APP-XA-LOYALTY"
TITLE = "Login gateway unavailable"  # "Service unavailable" strips to no token (noise + state word)


def at(h, m, s=0, day=DAY):
    return day.replace(hour=h, minute=m, second=s)


def ref(tier="TIER2", impact=True, mandatory=False, unmapped=False, extra_comps=(), extra_edges=()):
    app = K.app(APP, tier, dictionary="DICT-XA-LOY",
                fields=[{"field": "login_failure_rate", "description": "failed logins, percent", "threshold": 5,
                         "comparison": "gt"}] if impact else [])
    comps = [] if unmapped else [K.comp(RID, [APP], monitored_by=["apm-agent", "synth-probe"])]
    comps += [K.comp(r, [APP], monitored_by=["apm-agent"]) for r in extra_comps]
    row = {"policy_id": "POL-XA-LOYALTY", "version": 2, "level": "application", "application_id": APP}
    if mandatory is not None:
        row["mandatory_call"] = mandatory
    return reference_from_documents(
        "XA", catalogue=K.catalogue("XA", [app], comps, extra_edges),
        dictionaries=[K.dictionary("DICT-XA-LOY", "XA", [K.cond("svc_unavailable", "availability",
                                                                 [["login", "gateway"]])])],
        sources=K.sources("XA", [("apm-agent", 1, False), ("synth-probe", 1, False)]),
        policies=K.policies("XA", [row]), global_policies=K.global_policies())


def alert(aid, t, sev, state, source="apm-agent", rid=RID, attrs=None, title=TITLE):
    return Alert(alert_id=aid, timestamp=t, country="XA", resource_id=rid, source=source, category="application",
                 severity=sev, title=title, state=state, attributes=attrs or {})


def d1_alerts(recovery_at=at(10, 4), rate=1):
    return [alert("XT-401", at(10, 0), Severity.CRITICAL, "PROBLEM", attrs={"login_failure_rate": rate}),
            alert("XT-402", recovery_at, Severity.INFO, "OK")]


def d1_beats(probe_at=at(10, 6), resources=(RID,), until=AS_OF):
    out = []
    t = at(9, 50)
    while t <= until:
        out += [Heartbeat("XA", r, s, t) for r in resources for s in ("apm-agent", "synth-probe")]
        t += timedelta(minutes=1)
    out.append(Heartbeat("XA", RID, "synth-probe", probe_at, healthy=True, condition_id="svc_unavailable"))
    return out


def run(alerts=None, beats=None, reference=None, as_of=AS_OF, coverage=AS_OF - timedelta(hours=24), **cfg):
    alerts = d1_alerts() if alerts is None else alerts
    beats = d1_beats() if beats is None else beats
    rep = analyse(alerts, beats, {"XA": reference or ref()}, {"XA": as_of},
                  coverage_start={"XA": coverage} if coverage else None, **cfg)["XA"]
    return max(rep.assessments, key=lambda a: (len(a.situation.episode_ids), a.situation.situation_key))


def outcomes(a):
    return {c.code: c.outcome for c in a.recovery_checklist.checks}


def retained(a):
    return [s.text for s in a.recommendation_explanation if s.code == "RETAIN"]


def rec(a):
    return a.recommendation.value


ALL_PASS = {k: "PASS" for k in rc.CHECK_CODES}


# --- R14.1, R14.11, R14.13: D1 all PASS gives MONITOR under Rule 1R ---------------------------


def test_r14_11_d1_all_pass_gives_monitor_under_rule_1r_with_wording():
    a = run()
    assert outcomes(a) == ALL_PASS, [c.text for c in a.recovery_checklist.checks]
    assert rec(a) == "monitor" and a.situation_rule == "Rule 1R"
    first = a.recommendation_explanation[0]
    assert first.text == ("MONITOR: recovered CRITICAL, all recovery checks passed (K0–K6). Without these checks this "
                          "would be CALL ADMINISTRATOR under Rule 1 (XT-401).")
    assert first.refs[0] == "Rule 1R" and first.label.value == "DERIVED"
    assert retained(a) == []
    assert not any(s.code == "CONTACT" for s in a.recommendation_explanation)


def test_r14_1_w6d_q15_group_stays_call_under_rule_1_while_situation_is_monitor():
    a = run()
    group = next(s for s in a.recommendation_explanation if s.code == "GROUPRULE")
    assert group.text == ("Group: CALL ADMINISTRATOR (Rule 1). Situation: MONITOR under Rule 1R (all recovery checks "
                          "passed; see checklist).")
    assert all(r.value == "call_administrator" for r in a.tier_input.group_recommendations.values()
               if r.value != "no_action")


def test_r14_1_no_recovery_means_no_checklist_and_no_rule_1r():
    a = run(alerts=d1_alerts()[:1])
    assert a.recovery_checklist is None and a.situation_rule == ""
    assert rec(a) == "call_administrator"
    assert not any("Rule 1R" in s.text or "Recovery check" in s.text for s in a.recommendation_explanation)


def test_r14_13_seven_derived_check_lines_shown_under_why_this_recommendation():
    for a in (run(), run(reference=ref(tier="TIER1"))):
        lines = [s for s in a.recommendation_explanation if s.code == "RCHECK"]
        assert [s.text.split(": ")[1].split(" ")[0] for s in lines] == list(rc.CHECK_CODES)
        assert all(s.label.value == "DERIVED" and s.refs for s in lines)
        heading, stmts = headed_statements(a)[6]
        assert heading.startswith("Why") and all(s in stmts for s in lines)


def test_r14_14_tier_stays_c_under_rule_1r():
    a = run()
    assert str(getattr(a.review_tier, "value", a.review_tier)).upper().endswith("C")


# --- D2-D5 and R14.12 -----------------------------------------------------------------------


def test_r14_12_d2_tier1_keeps_call_with_one_k1_line():
    a = run(reference=ref(tier="TIER1"))
    assert outcomes(a) == {**ALL_PASS, "K1": "FAIL"}
    assert rec(a) == "call_administrator" and a.situation_rule == ""
    assert retained(a) == [f"CALL retained: K1 FAIL: {RID} effective criticality TIER1"]


def test_r14_12_d3_no_mandatory_call_keeps_call_with_one_k6_line():
    a = run(reference=ref(mandatory=None))
    assert outcomes(a) == {**ALL_PASS, "K6": "UNKNOWN"}
    assert retained(a) == [f"CALL retained: K6 UNKNOWN: {APP}: no policy sets mandatory_call (condition, application, "
                           f"global)"]


def test_r14_12_d4_twelve_minutes_and_no_impact_field_give_k2_then_k4():
    a = run(alerts=d1_alerts(recovery_at=at(10, 12)), beats=d1_beats(probe_at=at(10, 14)), reference=ref(impact=False))
    assert outcomes(a) == {**ALL_PASS, "K2": "FAIL", "K4": "UNKNOWN"}
    lines = retained(a)
    assert len(lines) == 2 and lines[0].startswith("CALL retained: K2 FAIL: ") and "12 min" in lines[0]
    assert lines[1].startswith("CALL retained: K4 UNKNOWN: ")


def test_r14_2_w6d_q3_d5_rule_2_also_holds_keeps_call_with_the_rule_2_line_only():
    alerts = d1_alerts() + [alert("XT-403", at(10, 1), Severity.MAJOR, "PROBLEM", source="synth-probe")]
    a = run(alerts=alerts)
    assert a.recovery_checklist is not None and len(a.recovery_checklist.checks) == 7
    assert rec(a) == "call_administrator" and a.situation_rule == ""
    [line] = retained(a)
    assert line.startswith("CALL retained: Rule 2 also applies (Rule 2 - ")
    assert "XT-401, XT-403" in line and line.endswith("recovery checks cannot change this recommendation.")
    assert not any(t.startswith("CALL retained: K") for t in retained(a))


# --- R14.3 ------------------------------------------------------------------------------------


def test_r14_3_fail_beats_unknown_beats_pass():
    assert rc.combine(["PASS", "UNKNOWN", "FAIL"]) == "FAIL"
    assert rc.combine(["PASS", "UNKNOWN"]) == "UNKNOWN"
    assert rc.combine(["PASS", "PASS"]) == "PASS"
    assert rc.k1({"a": "TIER1", "b": "UNKNOWN"}).outcome == "FAIL"
    assert rc.k1({"a": "TIER2", "b": "UNKNOWN"}).outcome == "UNKNOWN"


# --- R14.4 K0 (with W6d-Q9) ---------------------------------------------------------------------


def test_r14_4_k0_fail_while_quiet_period_runs():
    a = run(as_of=at(10, 10))
    assert outcomes(a)["K0"] == "FAIL" and "Quiet period not over" in a.recovery_checklist.checks[0].reason
    assert rec(a) == "call_administrator"


def test_r14_4_k0_fail_when_confirmation_missing():
    beats = [h for h in d1_beats() if h.healthy is not True]
    a = run(beats=beats)
    assert outcomes(a)["K0"] == "FAIL" and "Confirmation required" in a.recovery_checklist.checks[0].reason


def test_w6d_q9_k0_unknown_when_only_monitoring_availability_is_unknown():
    # apm-agent without an expected interval: the only blocker is "Monitoring availability UNKNOWN".
    reference = reference_from_documents(
        "XA", catalogue=K.catalogue("XA", [K.app(APP, "TIER2", dictionary="DICT-XA-LOY")],
                                    [K.comp(RID, [APP], monitored_by=["apm-agent", "synth-probe"])]),
        dictionaries=[K.dictionary("DICT-XA-LOY", "XA", [K.cond("svc_unavailable", "availability",
                                                                 [["login", "gateway"]])])],
        sources=K.sources("XA", [("apm-agent", None, False), ("synth-probe", 1, False)]),
        policies=K.policies("XA", [{"policy_id": "POL-XA-LOYALTY", "version": 2, "level": "application",
                                    "application_id": APP, "mandatory_call": False}]),
        global_policies=K.global_policies())
    a = run(reference=reference)
    k0 = a.recovery_checklist.checks[0]
    assert k0.outcome == "UNKNOWN" and "Monitoring availability UNKNOWN for apm-agent" in k0.reason
    assert rec(a) == "call_administrator"


def test_r14_4_k0_fail_when_flapping():
    alerts = d1_alerts()
    for n, m in enumerate((6, 8, 10, 12)):
        alerts.append(alert(f"XT-41{n}", at(10, m), Severity.CRITICAL if n % 2 == 0 else Severity.INFO,
                            "PROBLEM" if n % 2 == 0 else "OK"))
    a = run(alerts=alerts, beats=d1_beats(probe_at=at(10, 14)))
    o = outcomes(a)
    assert o["K0"] == "FAIL" and o["K3"] == "FAIL" and rec(a) == "call_administrator"


# --- R14.5 K1 --------------------------------------------------------------------------------


def test_r14_5_k1_unknown_for_unmapped_component():
    a = run(reference=ref(unmapped=True))
    assert outcomes(a)["K1"] == "UNKNOWN" and rec(a) == "call_administrator"


# --- R14.6 K2 --------------------------------------------------------------------------------


def test_r14_6_k2_exactly_transient_max_passes_and_value_is_shown():
    a = run(alerts=d1_alerts(recovery_at=at(10, 10)), beats=d1_beats(probe_at=at(10, 11)))
    assert outcomes(a)["K2"] == "PASS"
    assert "transient_max 10 min" in a.recovery_checklist.checks[2].reason


def test_r14_6_transient_max_is_configurable():
    a = run(intelligence=IntelligenceConfig(transient_max=timedelta(minutes=3)))
    assert outcomes(a)["K2"] == "FAIL" and "above transient_max 3 min" in a.recovery_checklist.checks[2].reason


# --- R14.7 K3 (with W6d-Q7) --------------------------------------------------------------------


def _earlier(minute_offset):
    t = AS_OF - timedelta(hours=24) + timedelta(minutes=minute_offset)
    return [alert("XT-300", t, Severity.MAJOR, "PROBLEM"), alert("XT-301", t + timedelta(minutes=2), Severity.INFO, "OK")]


def test_r14_7_k3_fail_for_problem_exactly_24_h_before_as_of():
    a = run(alerts=_earlier(0) + d1_alerts())
    assert outcomes(a)["K3"] == "FAIL"


def test_r14_7_k3_pass_for_problem_one_minute_before_the_window():
    a = run(alerts=_earlier(-1) + d1_alerts())
    assert outcomes(a)["K3"] == "PASS"


def test_w6d_q7_k3_unknown_when_data_starts_after_the_window():
    a = run(coverage=None)
    k3 = a.recovery_checklist.checks[3]
    assert k3.outcome == "UNKNOWN"
    assert k3.reason == "no data before 09:50:00 UTC; 24 h window not covered"
    assert retained(a) == ["CALL retained: K3 UNKNOWN: no data before 09:50:00 UTC; 24 h window not covered"]


def test_w6d_q7_coverage_start_on_another_date_shows_the_date():
    a = run(coverage=AS_OF - timedelta(hours=20))
    assert a.recovery_checklist.checks[3].reason.startswith("no data before 2026-05-31 14:30:00 UTC")


# --- R14.8 K4 --------------------------------------------------------------------------------


def test_r14_8_k4_fail_when_impact_observed():
    a = run(alerts=d1_alerts(rate=7))
    assert outcomes(a)["K4"] == "FAIL" and rec(a) == "call_administrator"


# --- R14.9 K5 (widened by W6d-Q10) ----------------------------------------------------------------


def test_r14_9_k5_fail_for_another_open_major_episode_in_the_situation():
    other = "xa-test-api09"
    reference = ref(extra_comps=(other,), extra_edges=[(other, RID, "calls")])
    alerts = d1_alerts() + [alert("XT-420", at(10, 2), Severity.MAJOR, None, source="apm-agent", rid=other,
                                  title="Error rate high")]
    a = run(alerts=alerts, beats=d1_beats(resources=(RID, other)), reference=reference)
    assert a.situation.episode_ids and len(a.situation.episode_ids) == 2
    assert outcomes(a)["K5"] == "FAIL" and rec(a) == "call_administrator"


def test_r14_9_k5_fail_for_unhealthy_check_after_recovery():
    beats = d1_beats() + [Heartbeat("XA", RID, "synth-probe", at(10, 8), healthy=False)]
    a = run(beats=beats)
    assert outcomes(a)["K5"] == "FAIL"
    assert "Conflict signal 4" in a.recovery_checklist.checks[5].reason


def test_r14_9_k5_fail_when_source_silent_on_critical_component_m3():
    beats = [h for h in d1_beats() if not (h.source == "apm-agent" and h.timestamp > at(10, 10))]
    a = run(beats=beats)
    assert outcomes(a)["K5"] == "FAIL" and "M3: apm-agent not reporting" in a.recovery_checklist.checks[5].reason


def test_w6d_q10_k5_unknown_for_missing_evidence_item_on_critical_component():
    m5 = Statement(rc.Label.UNKNOWN, "No recovery reported for x", (), "M5")
    m9 = Statement(rc.Label.UNKNOWN, "Who to contact for x is UNKNOWN", (), "M9")
    assert rc.k5([], [], [], [(m5, frozenset({"x"}))]).outcome == "PASS"  # no CRITICAL episode, nothing concerned
    crit = rc.critical_episodes(run(as_of=at(10, 10)).tier_input.episodes)
    rid = crit[0].resource_id
    assert rc.k5(crit, crit, [], [(m5, frozenset({rid}))]).outcome == "UNKNOWN"
    assert rc.k5(crit, crit, [], [(m9, frozenset({rid}))]).outcome == "PASS"
    assert rc.k5(crit, crit, [], [(Statement(rc.Label.UNKNOWN, "p not monitored", (), "M2"),
                                   frozenset({rid}))]).outcome == "FAIL"


# --- R14.10 K6 --------------------------------------------------------------------------------


def test_r14_10_k6_true_fails_and_cites_policy():
    a = run(reference=ref(mandatory=True))
    k6 = a.recovery_checklist.checks[6]
    assert k6.outcome == "FAIL" and "POL-XA-LOYALTY v2 (application)" in k6.reason and "POL-XA-LOYALTY v2" in k6.refs


def test_w6d_q8_k6_one_false_and_one_absent_is_unknown():
    flags = {"r": (rc_m(APP, False), rc_m("APP-XA-OTHER", None))}
    assert rc.k6(flags).outcome == "UNKNOWN"


def rc_m(app, value):
    return MandatoryCall(app, value, "POL-X v1 (application)" if value is not None else "")


# --- R14.11 never NO ACTION; R14.16 determinism; snapshot ------------------------------------


def test_r14_11_rule_1r_never_gives_no_action():
    for a in (run(), run(reference=ref(tier="TIER3"))):
        assert rec(a) == "monitor"


def test_r14_16_same_inputs_in_any_order_give_same_checklist_and_recommendation():
    alerts = d1_alerts() + _earlier(-30)
    base = run(alerts=alerts)
    for seed in range(5):
        shuffled = alerts[:]
        random.Random(seed).shuffle(shuffled)
        beats = d1_beats()
        random.Random(seed).shuffle(beats)
        a = run(alerts=shuffled, beats=beats)
        assert a.recovery_checklist == base.recovery_checklist and a.recommendation is base.recommendation
        assert a.recommendation_explanation == base.recommendation_explanation


def test_snapshot_carries_recovery_checks_and_situation_rule():
    snap = assessment_snapshot(run())
    assert snap["situation_rule"] == "Rule 1R" and snap["recommendation"] == "monitor"
    assert [c["code"] for c in snap["recovery_checks"]] == list(rc.CHECK_CODES)
    assert assessment_snapshot(run(alerts=d1_alerts()[:1]))["recovery_checks"] is None


def test_r14_10_w6e_both_limit_statements_shown_with_the_checklist():
    for a in (run(), run(reference=ref(mandatory=None))):
        lim = [s.text for s in a.recommendation_explanation if s.code == "RLIMIT"]
        assert len(lim) == 2
        assert lim[0].startswith("Limit: escalation policies held outside CMON are not checked; until policy owners "
                                 "set mandatory_call: false (R7.2), K6 is UNKNOWN and Rule 1R cannot give MONITOR")
        assert lim[1] == ("Limit: transient_max (10 min) and the 24 h K3 window are configurable defaults confirmed "
                          "by policy owners (D8)")
    assert not any(s.code == "RLIMIT" for s in run(alerts=d1_alerts()[:1]).recommendation_explanation)
