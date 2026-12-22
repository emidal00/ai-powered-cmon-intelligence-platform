"""Lara's W10d defects (docs/next-phase/reviews/qa-w10d-validation.md). Synthetic data only.

W10d-01 (High): no "Mark all reviewed" on Full review (tier C); one action marks one alert (R3.4, R16.7).
W10d-02: system entries are written by actor ``cmon-system``.
W10d-03 (security): a typed name that normalises to a system name is refused and logged (R12.18).
W10d-04 / W10d-05: Rule 1R in the record's system recommendation; coverage_start over HTTP (V-SD3)."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

import cmon.web.server as srv
import cmon.workflow as wf
from cmon.web.server import load_alerts, make_store
from test_web import NODE, wf_render

INDEX = Path(srv.__file__).with_name("index.html")


def _mb001():
    rep = srv.load_mobile("T2")
    store = srv.make_country_store(rep, "XA")
    a = next(x for x in rep["XA"].assessments if x.situation.situation_key == "XA:MB-001")
    inc = store.open_from_situation("XA:MB-001", list(a.situation.group_ids), "Ana Lee")
    return store, inc


def test_w10d_01_r3_4_tier_c_refuses_one_action_marking_every_alert_including_critical():
    store, inc = _mb001()
    assert inc.tier is wf.ReviewTier.C
    ids = store.alert_ids(inc)
    n = len(store.ledger)
    with pytest.raises(wf.WorkflowError, match="reviewed individually"):
        store.review(inc.incident_id, ids, "Ana Lee")
    assert len(store.ledger) == n  # shown to the user only, not logged (R2.8 list)
    assert store.get(inc.incident_id).reviewed_alert_ids == frozenset()
    with pytest.raises(wf.WorkflowError, match="review every alert"):
        store.submit(inc.incident_id, "Ana Lee", store.system_recommendation(inc).value)
    for a in ids:  # one alert per action, as the checkboxes do
        store.review(inc.incident_id, [a], "Ana Lee")
    got = store.get(inc.incident_id)
    entries = [e for e in store.ledger.entries("XA", inc.incident_id) if e.action == "reviewed"]
    assert len(entries) == len(ids) and all(len(e.payload["alert_ids"]) == 1 for e in entries)
    store.submit(inc.incident_id, "Ana Lee", store.system_recommendation(got).value)
    assert store.get(inc.incident_id).status is wf.Status.PENDING_APPROVAL


def test_w10d_01_unticking_several_and_tier_b_are_unchanged():
    store, inc = _mb001()
    ids = store.alert_ids(inc)[:3]
    for a in ids:
        store.review(inc.incident_id, [a], "Ana Lee")
    store.review(inc.incident_id, ids, "Ana Lee", reviewed=False)  # unticking is not a review
    assert store.get(inc.incident_id).reviewed_alert_ids == frozenset()


def test_w10d_01_http_refuses_and_the_page_has_no_mark_all_button():
    rep = srv.load_mobile("T2")
    store = srv.make_country_store(rep, "XA")
    app = srv.App(store, "mobile", "XA", {})
    a = next(x for x in rep["XA"].assessments if x.situation.situation_key == "XA:MB-001")
    code, inc = app.handle("POST", "/api/situations/XA%3AMB-001/open",
                           {"accepted_group_ids": list(a.situation.group_ids), "analyst": "Ana Lee"})[:2]
    path = f"/api/incidents/{inc['incident_id']}/review"
    with pytest.raises(wf.WorkflowError, match="reviewed individually"):
        app.handle("POST", path, {"alert_ids": inc["alert_ids"], "analyst": "Ana Lee"})
    assert app.handle("POST", path, {"alert_ids": inc["alert_ids"][:1], "analyst": "Ana Lee"})[0] == 200
    html = INDEX.read_text(encoding="utf-8")
    assert "review-all" not in html and "Mark all reviewed" not in html


@pytest.mark.parametrize("name", ["System", "system", " SYSTEM ", "Sys\u3164tem".replace("\u3164", ""), "ＳＹＳＴＥＭ",
                                  "cmon-system", "CMON System", "cmon_system", "Cmon.System", "cmon\u00a0system",
                                  "System\u200b"])
def test_w10d_03_r12_18_names_that_normalise_to_a_system_name_are_refused_and_logged(name):
    assert wf.is_system_name(name)
    store = make_store(load_alerts("shift"))
    g = next(i.group.group_id for i in store.briefing.items if i.group.country == "JO")
    with pytest.raises(wf.WorkflowError, match="reserved system actor"):
        store.open_incident([g], name)
    inc = store.open_incident([g], "Ana")
    for a in store.alert_ids(inc):
        store.review(inc.incident_id, [a], "Ana")
    n = len(store.ledger)
    with pytest.raises(wf.WorkflowError, match="reserved system actor"):
        store.submit(inc.incident_id, name, store.system_recommendation(inc).value)
    e = store.ledger.entries("JO")[-1]
    assert len(store.ledger) == n + 1 and e.action == "access_denied" and e.payload["attempted"] == "submit"
    assert store.get(inc.incident_id).status is wf.Status.DRAFT


@pytest.mark.parametrize("name", ["Systems Team", "Sy Stem Lee", "cmon-systemd", "Ana"])
def test_w10d_03_ordinary_names_are_not_system_names(name):
    assert not wf.is_system_name(name)


def test_w10d_02_every_system_entry_is_written_by_cmon_system():
    rep = srv.load_mobile("T2")
    store = srv.make_country_store(rep, "XA")
    for a in rep["XA"].assessments[:3]:
        store.open_from_situation(a.situation.situation_key, list(a.situation.group_ids), "Ana Lee")
    sys_entries = [e for e in store.ledger.entries("XA") if e.actor_role == "system"]
    assert {e.action for e in sys_entries} >= {"system_recommended", "tier_assigned", "candidates_snapshot"}
    assert {e.actor for e in sys_entries} == {"cmon-system"}


def test_w10d_04_05_v_sd3_over_the_web_app_gives_monitor_under_rule_1r():
    args = __import__("argparse").Namespace(dataset="mobile", seed=42, incidents=40, country="XA", roles=None,
                                            snapshot="T2", variant="V-SD3")
    store, others = srv.build(args)
    app = srv.App(store, "mobile", "XA", others)
    state = app.handle("GET", "/api/state", None, {"country": "XA"})[1]
    s = next(x for x in state["situations"] if x["situation_key"] == "XA:SD3-1")
    assert (s["snapshot"]["recommendation"], s["snapshot"]["situation_rule"]) == ("monitor", "Rule 1R")
    k3 = next(c for c in s["snapshot"]["recovery_checks"] if c["code"] == "K3")
    assert k3["outcome"] == "PASS"  # coverage_start reaches analyse (W10d-05)
    inc = app.handle("POST", "/api/situations/XA%3ASD3-1/open",
                     {"accepted_group_ids": s["group_ids"], "analyst": "Ana Lee"})[1]
    assert inc["system_recommendation"] == "monitor"  # R14.14 (W10d-04)
    for a in inc["alert_ids"]:
        app.handle("POST", f"/api/incidents/{inc['incident_id']}/review", {"alert_ids": [a], "analyst": "Ana Lee"})
    got = app.handle("POST", f"/api/incidents/{inc['incident_id']}/submit",
                     {"analyst": "Ana Lee", "recommendation": "monitor"})[1]
    assert got["status"] == "pending_approval" and got["override_direction"] == "none"


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_w10d_js_mirror_matches_python_on_tier_c_review_and_system_names(tmp_path):
    now = datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc)
    store = make_store(load_alerts("shift"), clock=lambda: now)
    state = store.to_state()
    g = next(i.group.group_id for i in store.briefing.items if i.group.resource_id == "jo-amm-db01"
             and i.group.country == "JO")
    iid = wf.incident_id_for((g,))
    alerts = list(store.items[g].group.alert_ids)
    rec = store.items[g].recommendation.value
    sub = lambda who: {"analyst": who, "recommendation": rec, "justification": "", "note": ""}
    plan = [(lambda: store.open_incident([g], "CMON System"), ["open", [g], "CMON System"]),
            (lambda: store.open_incident([g], "Ana"), ["open", [g], "Ana"]),
            (lambda: store.review(iid, alerts, "Ana"), ["review", iid, alerts, "Ana", True])]
    plan += [(lambda a=a: store.review(iid, [a], "Ana"), ["review", iid, [a], "Ana", True]) for a in alerts]
    plan += [(lambda: store.submit(iid, " system ", rec), ["submit", iid, sub(" system ")]),
             (lambda: store.submit(iid, "Ana", rec), ["submit", iid, sub("Ana")])]
    results = []
    for py, _ in plan:
        try:
            py()
            results.append("ok")
        except wf.WorkflowError as e:
            results.append(f"error: {e}")
    assert "reserved system actor" in results[0] and "reviewed individually" in results[2]
    assert "reserved system actor" in results[-2] and results[-1] == "ok"
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"state": state, "now": now.isoformat(), "ops": [js for _, js in plan]}))
    out = subprocess.run([NODE, str(Path(__file__).parent / "e2e" / "mirror_parity.js"), str(INDEX), str(inp)],
                         capture_output=True, text=True, timeout=60, check=True)
    js = json.loads(out.stdout)
    assert js["results"] == results
    assert js["chains"] == {c: [list(x) for x in chain] for c, chain in store.ledger._chains.items()}
    assert js["briefings"][iid] == wf_render(store, iid)


def test_r12_4d_t2_reason_cites_alert_field_value_and_threshold():
    from cmon.followup import material_changes
    from test_followup import B, cur
    o = {"application_id": "TEST-APP-LEDGER", "field": "txn_failure_rate", "alert_id": "XT-203", "value": "12",
         "threshold": "5", "comparison": "gt", "threshold_text": "> 5"}
    now = cur(customer_impact={"label": "OBSERVED", "status": "observed", "field": "txn_failure_rate",
                               "alert_id": "XT-203", "observed": [o]})
    (s,) = material_changes(B, now, ["XT-203"])
    assert s.code == "T2" and "txn_failure_rate = 12 (threshold > 5) on XT-203" in s.text
    base = cur(customer_impact=now["customer_impact"])
    o2 = {**o, "field": "login_failure_rate", "alert_id": "XT-240", "value": "9", "threshold_text": ">= 3"}
    more = cur(customer_impact={**now["customer_impact"], "observed": [o, o2]})
    (s2,) = material_changes(base, more, ["XT-240"])
    assert "login_failure_rate = 9 (threshold >= 3) for TEST-APP-LEDGER on XT-240" in s2.text


def test_r12_4d_real_snapshot_observed_entries_carry_threshold_text():
    rep = srv.load_mobile("T1", "V-IMPACT-HI")["XA"]
    snaps = [wf._snapshot(a) for a in rep.assessments]
    obs = [o for sn in snaps for o in (sn.get("customer_impact") or {}).get("observed") or ()]
    assert obs and all(o.get("threshold_text") for o in obs)
