"""W7c fix (Abd's answer): a downgrade-override record is a tier C record like any other. Eligible class
actions count (R13.4, R13.10, R3.13); CRITICAL, UNCLASSIFIED and other ineligible alerts are reviewed one
by one; an alert covered only by a whole-group (tier A/B) review must be covered again; the override
reason is still required.

Data: worked example C' (requirements.md, W6e), synthetic. Differences from the text, all in the test
data only: the application ID is APP-XA-CARDS-TEST (the catalogue schema requires the APP-XA- prefix),
and grouping puts the eight alerts in three groups of one situation (XT-306's 97% and XT-307's title are
grouped apart), with the same six classes and representatives as the example.
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import cmon.web.server as srv
import cmon.workflow as wf
import refkit as K
from cmon.intelligence import analyse
from cmon.models import Alert, Heartbeat, Severity
from cmon.reference import reference_from_documents
from test_web import NODE, wf_render

T0 = datetime(2026, 1, 15, 8, 0, tzinfo=timezone.utc)
NOW = T0 + timedelta(minutes=10)
APP = "APP-XA-CARDS-TEST"
IMP = {"field": "txn_failure_rate", "description": "failed card transactions, percent", "threshold": 5,
       "comparison": "gt"}
W, MI = Severity.WARNING, Severity.MINOR
ROWS = [("XT-301", 0, "db-mon", W, "Connection pool usage 95%", "PROBLEM", None),
        ("XT-302", 2, "db-mon", W, "Connection pool usage 95%", "PROBLEM", None),
        ("XT-303", 4, "db-mon", W, "Connection   POOL usage 95%", "PROBLEM", None),
        ("XT-304", 3, "apm-agent", W, "Connection pool usage 95%", "PROBLEM", None),
        ("XT-305", 5, "db-mon", MI, "Connection pool usage 95%", "PROBLEM", None),
        ("XT-306", 6, "db-mon", W, "Connection pool usage 97%", "PROBLEM", None),
        ("XT-307", 7, "db-mon", W, "Connection pool usage 95% not back to normal", None, None),
        ("XT-308", 8, "db-mon", W, "Connection pool usage 95%", "PROBLEM", "9")]
INDEX = Path(srv.__file__).with_name("index.html")


def cprime_store():
    ref = reference_from_documents(
        "XA",
        catalogue=K.catalogue("XA", [K.app(APP, "TIER1", dictionary="DICT-XA-CARDS", facing=True, fields=[IMP])],
                              [K.comp("xa-test-db09", [APP], category="database",
                                      monitored_by=["db-mon", "apm-agent"])]),
        dictionaries=[K.dictionary("DICT-XA-CARDS", "XA", [K.cond("db_pool_usage_high", "resource_saturation",
                                                                  [["connection", "pool"]])])],
        sources=K.sources("XA", [("db-mon", 1, False), ("apm-agent", 1, False)]),
        global_policies=K.global_policies(),
        review_profiles=K.review_profiles("XA", [K.profile("RP-XA-CARDS-TEST", APP, K.ack(True, "MAJOR"))]),
        global_review_profiles=K.global_profiles())
    alerts = [Alert(alert_id=a, timestamp=T0 + timedelta(minutes=m), country="XA", resource_id="xa-test-db09",
                    source=s, category="database", severity=sev, title=t, state=st,
                    attributes=((("txn_failure_rate", v),) if v else ())) for a, m, s, sev, t, st, v in ROWS]
    hb = [Heartbeat("XA", "xa-test-db09", s, T0 + timedelta(minutes=k))
          for s in ("db-mon", "apm-agent") for k in range(-5, 11)]
    rep = analyse(alerts, hb, {"XA": ref}, {"XA": NOW})["XA"]
    return wf.IncidentStore.from_report(rep, roles={"*": {"XA"}}, clock=lambda: NOW)


def _classes(store):
    return [c for gid in sorted(store.report.classes) for c in store.group_classes(gid)]


def _plan(store, with_307=True):
    """(python call, JS op) pairs: open the situation, 5 class actions, XT-307 individually, submit NO ACTION."""
    (a,) = store.report.assessments
    key, gids = a.situation.situation_key, list(a.situation.group_ids)
    iid = wf.incident_id_for(tuple(sorted(gids)))
    plan = [(lambda: store.open_from_situation(key, gids, "Ana Lee"), ["openSituation", key, gids, "Ana Lee"])]
    for c in _classes(store):
        if c.eligible:
            plan.append((lambda c=c: store.review_class(iid, c.group_id, c.class_key, c.chunk_index,
                                                        list(c.member_alert_ids), "Ana Lee"),
                         ["reviewClass", iid, c.group_id, c.class_key, c.chunk_index, list(c.member_alert_ids),
                          "Ana Lee"]))
    if with_307:
        plan.append((lambda: store.review(iid, ["XT-307"], "Ana Lee"), ["review", iid, ["XT-307"], "Ana Lee", True]))
    sub = {"analyst": "Ana Lee", "recommendation": "no_action", "justification": "pool cleared by the DBA",
           "note": ""}
    plan.append((lambda: store.submit(iid, "Ana Lee", "no_action", "pool cleared by the DBA"), ["submit", iid, sub]))
    return iid, plan


def _run(plan):
    out = []
    for py, _ in plan:
        try:
            py()
            out.append("ok")
        except wf.WorkflowError as e:
            out.append(f"error: {e}")
    return out


def test_cprime_data_matches_the_worked_example():
    store = cprime_store()
    classes = _classes(store)
    by_rep = {c.representative_alert_id: (c.member_alert_ids, c.eligible) for c in classes}
    assert by_rep == {"XT-301": (("XT-301", "XT-302", "XT-303"), True), "XT-304": (("XT-304",), True),
                      "XT-305": (("XT-305",), True), "XT-306": (("XT-306",), True),
                      "XT-307": (("XT-307",), False), "XT-308": (("XT-308",), True)}
    (a,) = store.report.assessments
    assert a.review_tier is wf.ReviewTier.C and a.recommendation.value == "monitor"


def test_r13_4_downgrade_monitor_to_no_action_five_class_actions_plus_xt_307_submits():
    store = cprime_store()
    iid, plan = _plan(store)
    assert len(plan) == 1 + 5 + 1 + 1
    assert _run(plan) == ["ok"] * 8
    inc = store.get(iid)
    assert inc.status is wf.Status.PENDING_APPROVAL and inc.override_direction == "down"
    entries = store.ledger.entries("XA", iid)
    assert sum(e.action == "group_reviewed" for e in entries) == 5  # R13.7
    covered = [x for e in entries if e.action == "group_reviewed" for x in e.payload["covered_alert_ids"]]
    covered += [x for e in entries if e.action == "reviewed" for x in e.payload["alert_ids"]]
    assert sorted(covered) == [r[0] for r in ROWS]  # every ID exactly once


def test_r13_4_downgrade_without_the_xt_307_review_is_refused_naming_it():
    store = cprime_store()
    iid, plan = _plan(store, with_307=False)
    results = _run(plan)
    assert results[:-1] == ["ok"] * 6
    assert results[-1] == ("error: recommending NO ACTION instead of the system's MONITOR is a downgrade and needs "
                           "a full review (tier C); review every alert first (one by one, or one class action for "
                           "equivalent alerts); not reviewed: XT-307")


def test_r13_4_class_action_on_xt_307_is_refused_and_adds_no_entry():
    store = cprime_store()
    iid, plan = _plan(store)
    plan[0][0]()
    c = next(c for c in _classes(store) if c.representative_alert_id == "XT-307")
    n = len(store.ledger.entries("XA"))
    with pytest.raises(wf.WorkflowError, match="XT-307 must be reviewed individually: .*UNCLASSIFIED"):
        store.review_class(iid, c.group_id, c.class_key, 0, ["XT-307"], "Ana Lee")
    assert len(store.ledger.entries("XA")) == n


def test_r13_10_downgrade_does_not_count_a_whole_group_review_and_the_reason_is_required():
    store = cprime_store()
    iid, plan = _plan(store)
    plan[0][0]()
    c1 = next(c for c in _classes(store) if c.representative_alert_id == "XT-301")
    # a legacy whole-group (tier A/B) review of class 1's alerts, then every other action of the plan
    store._append(iid, "XA", "Ana Lee", "analyst", "group_reviewed",
                  {"group_id": c1.group_id, "tier": "B", "covered_alert_ids": list(c1.member_alert_ids)})
    for (py, js) in plan[1:-1]:
        if js[0] == "reviewClass" and js[3] == c1.class_key:
            continue
        py()
    with pytest.raises(wf.WorkflowError, match="not reviewed: XT-301, XT-302, XT-303$"):
        store.submit(iid, "Ana Lee", "no_action", "pool cleared")
    store.review_class(iid, c1.group_id, c1.class_key, 0, list(c1.member_alert_ids), "Ana Lee")  # covered again
    with pytest.raises(wf.WorkflowError, match="a justification is required"):  # the reason stays mandatory
        store.submit(iid, "Ana Lee", "no_action", "")
    assert store.submit(iid, "Ana Lee", "no_action", "pool cleared").status is wf.Status.PENDING_APPROVAL


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_w7c_downgrade_js_mirror_matches_python_on_cprime(tmp_path):
    for with_307 in (True, False):
        store = cprime_store()
        state = store.to_state()
        iid, plan = _plan(store, with_307)
        results = _run(plan)
        inp = tmp_path / f"in{with_307}.json"
        inp.write_text(json.dumps({"state": state, "now": NOW.isoformat(), "ops": [js for _, js in plan]}))
        out = subprocess.run([NODE, str(Path(__file__).parent / "e2e" / "mirror_parity.js"), str(INDEX), str(inp)],
                             capture_output=True, text=True, timeout=60, check=True)
        js = json.loads(out.stdout)
        assert js["results"] == results
        assert js["chains"] == {c: [list(x) for x in chain] for c, chain in store.ledger._chains.items()}
        assert js["briefings"][iid] == wf_render(store, iid)
