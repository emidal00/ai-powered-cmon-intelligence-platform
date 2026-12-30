"""W7c: SD-2/SD-7 equivalence-class review in the store, HTTP route R13, UI state (G-5) and JS mirror.

Criteria (sprint-plan 9.6.1 as amended by 9.7.1, 9.7.5 Q2; api-contracts R13, 3.3, 3.4, 3.5):
- one action per eligible class, in every tier; it covers every member and writes one group_reviewed
  entry with basis "equivalent_evidence", class_key, chunk_index, representative, covered, tier, shown;
- refusals (ineligible class, stale or unknown class key, "Mark group reviewed" on a multi-class group)
  are shown and NOT logged;
- CRITICAL is never reviewed as a class (SD-10);
- per-class R3.11 staleness ("classes_reviewed[].stale");
- a legacy group_reviewed entry without basis reads as whole_group;
- /api/state groups carry "classes" on a report-backed server;
- the JS mirror enforces coverage from the exported classes and writes the same ledger bytes.
"""
from __future__ import annotations

import dataclasses
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

import cmon.web.server as srv
import cmon.workflow as wf
from cmon.acknowledgement import EvidenceClass
from cmon.web.server import load_alerts, make_store
from test_web import NODE, wf_render

NOW = datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc)
INDEX = Path(srv.__file__).with_name("index.html")
G_TWO = "grp-df82fc872a6fad85"    # tier C, one eligible class of 2 MAJOR alerts (MB-001, MB-002)
G_THREE = "grp-ff261fa95e2c5d12"  # tier C, one eligible class of 3
G_CRIT = "grp-0cc826cb49ec7fb0"   # MB-009 CRITICAL, ineligible class of one


def _store():
    rep = srv.load_mobile("T1")
    return srv.make_country_store(rep, "XA", clock=lambda: NOW)


def _cls(store, gid, n=0):
    return store.group_classes(gid)[n]


def _open(store, gid, who="Ana Lee"):
    return store.open_incident([gid], who)


def _xa_len(store):
    return len(store.ledger.entries("XA"))


def test_r13_class_action_covers_every_member_with_the_contract_payload():
    store = _store()
    inc = _open(store, G_THREE)
    c = _cls(store, G_THREE)
    assert inc.tier is wf.ReviewTier.C and len(c.member_alert_ids) == 3
    store.review_class(inc.incident_id, G_THREE, c.class_key, c.chunk_index, list(c.member_alert_ids), "Ana Lee")
    e = store.ledger.entries("XA", inc.incident_id)[-1]
    assert e.action == "group_reviewed"
    assert e.to_dict()["payload"] == {
        "group_id": G_THREE, "basis": "equivalent_evidence", "class_key": c.class_key, "chunk_index": 0,
        "representative_alert_id": c.representative_alert_id, "covered_alert_ids": list(c.member_alert_ids),
        "tier": "C", "shown_alert_ids": list(c.member_alert_ids)}
    rec = store.get(inc.incident_id)
    assert store.review_gaps(rec) == ([], [])  # tier C: one action per eligible class is enough (SD-7)
    assert store.submit(inc.incident_id, "Ana Lee", store.system_recommendation(rec).value).status \
        is wf.Status.PENDING_APPROVAL


def _tier(store, iid, tier):
    """Test-only: give the record another tier (as a tier_assigned entry would)."""
    store._append(iid, "XA", wf.SYSTEM_ACTOR, "system", "tier_assigned",
                  {"tier": tier, "reasons": [], "highlighted_alert_ids": []})


def test_w7c_q1_r3_4_mark_group_reviewed_is_refused_in_tier_c_and_not_logged():
    store = _store()
    inc = _open(store, G_TWO)
    n = _xa_len(store)
    with pytest.raises(wf.WorkflowError, match='tier C.*"Mark group reviewed" is not available'):
        store.review_group(inc.incident_id, G_TWO, list(store.items[G_TWO].group.alert_ids), "Ana Lee")
    assert _xa_len(store) == n


def test_r13_mark_group_reviewed_on_a_one_class_group_is_the_class_action_in_tier_a():
    store = _store()
    inc = _open(store, G_TWO)
    _tier(store, inc.incident_id, "A")
    store.review_group(inc.incident_id, G_TWO, list(store.items[G_TWO].group.alert_ids), "Ana Lee")
    p = store.ledger.entries("XA", inc.incident_id)[-1].payload
    assert p["basis"] == "equivalent_evidence" and list(p["covered_alert_ids"]) == ["MB-001", "MB-002"]
    assert p["tier"] == "A"


def test_q2_ineligible_class_is_refused_and_not_logged():
    store = _store()
    inc = _open(store, G_CRIT)
    c = _cls(store, G_CRIT)
    n = _xa_len(store)
    with pytest.raises(wf.WorkflowError, match="MB-009 must be reviewed individually: reviewed individually"):
        store.review_class(inc.incident_id, G_CRIT, c.class_key, 0, ["MB-009"], "Ana Lee")
    assert _xa_len(store) == n


def test_q2_stale_or_unknown_class_key_and_changed_members_are_refused_and_not_logged():
    store = _store()
    inc = _open(store, G_THREE)
    c = _cls(store, G_THREE)
    n = _xa_len(store)
    with pytest.raises(wf.WorkflowError, match="Class changed: this class .* no longer exists"):
        store.review_class(inc.incident_id, G_THREE, c.class_key + "x", 0, list(c.member_alert_ids), "Ana Lee")
    with pytest.raises(wf.WorkflowError, match="no longer exists"):
        store.review_class(inc.incident_id, G_THREE, c.class_key, 1, list(c.member_alert_ids), "Ana Lee")
    with pytest.raises(wf.WorkflowError, match="Group changed: 1 new alerts"):  # R13.8 b
        store.review_class(inc.incident_id, G_THREE, c.class_key, 0, list(c.member_alert_ids[:2]), "Ana Lee")
    with pytest.raises(wf.WorkflowError, match="Class changed: 1 alerts no longer in the class"):
        store.review_class(inc.incident_id, G_THREE, c.class_key, 0, list(c.member_alert_ids) + ["MB-999"],
                           "Ana Lee")
    assert _xa_len(store) == n


def _split(store, gid):
    """Replace the report's classes of ``gid`` by one class per alert (a multi-class group)."""
    old = store.report.classes[gid]
    parts = tuple(dataclasses.replace(old[0], class_key=f"{old[0].class_key}#{i}", chunk_index=0,
                                      representative_alert_id=a, member_alert_ids=(a,), member_differences=())
                  for i, a in enumerate(old[0].member_alert_ids))
    store.report = dataclasses.replace(store.report, classes={**store.report.classes, gid: parts})
    return parts


def test_q2_mark_group_reviewed_on_a_multi_class_group_is_refused_and_not_logged():
    store = _store()
    inc = _open(store, G_TWO)
    _tier(store, inc.incident_id, "B")  # tiers A and B; in tier C the group action is refused outright
    parts = _split(store, G_TWO)
    n = _xa_len(store)
    with pytest.raises(wf.WorkflowError, match="has 2 evidence classes; review each class"):
        store.review_group(inc.incident_id, G_TWO, ["MB-001", "MB-002"], "Ana Lee")
    assert _xa_len(store) == n
    for c in parts:  # each class of one can still be reviewed as a class
        store.review_class(inc.incident_id, G_TWO, c.class_key, 0, list(c.member_alert_ids), "Ana Lee")
    assert store.review_gaps(store.get(inc.incident_id)) == ([], [])


def test_sd10_critical_is_never_reviewed_as_a_class_even_if_a_class_says_eligible():
    store = _store()
    inc = _open(store, G_CRIT)
    forged = dataclasses.replace(_cls(store, G_CRIT), eligible=True, ineligible_reasons=())
    store.report = dataclasses.replace(store.report, classes={**store.report.classes, G_CRIT: (forged,)})
    n = _xa_len(store)
    with pytest.raises(wf.WorkflowError, match="CRITICAL alerts are always reviewed individually: MB-009"):
        store.review_class(inc.incident_id, G_CRIT, forged.class_key, 0, ["MB-009"], "Ana Lee")
    assert _xa_len(store) == n


def test_r3_11_classes_reviewed_key_and_per_class_staleness():
    store = _store()
    inc = _open(store, G_TWO)
    c = _cls(store, G_TWO)
    store.review_class(inc.incident_id, G_TWO, c.class_key, 0, list(c.member_alert_ids), "Ana Lee")
    (r,) = store.incident_to_dict(store.get(inc.incident_id))["classes_reviewed"]
    assert r == {"group_id": G_TWO, "class_key": c.class_key, "chunk_index": 0, "by": "Ana Lee",
                 "at": "2026-01-15T10:00:00+00:00", "stale": False}
    _split(store, G_TWO)  # the reviewed class no longer exists in the current classes
    assert store.incident_to_dict(store.get(inc.incident_id))["classes_reviewed"][0]["stale"] is True


def test_legacy_group_reviewed_without_basis_reads_as_whole_group():
    store = _store()
    inc = _open(store, G_TWO)
    store._append(inc.incident_id, "XA", "Ana Lee", "analyst", "group_reviewed",
                  {"group_id": G_TWO, "tier": "C", "covered_alert_ids": ["MB-001", "MB-002"]})
    rec = store.get(inc.incident_id)
    assert rec.group_covered_alert_ids == {"MB-001", "MB-002"} and not rec.class_covered_alert_ids
    assert store.incident_to_dict(rec)["classes_reviewed"] == []
    assert store.review_gaps(rec)[0] == ["MB-001", "MB-002"]  # tier C still needs review


def test_g5_state_groups_carry_classes_on_a_report_store_only():
    st = _store().to_state()
    g = next(x for x in st["groups"] if x["group_id"] == G_THREE)
    assert [c["member_alert_ids"] for c in g["classes"]] == [["MB-011", "MB-013", "MB-015"]]
    assert g["classes"][0]["eligible"] is True
    assert all("classes" in x for x in st["groups"])
    assert all("classes" not in x for x in make_store(load_alerts("shift")).to_state()["groups"])


def test_r13_route_200_and_refusals_400_not_logged():
    store = _store()
    app = srv.App(store, "mobile", "XA", {})
    inc = app.handle("POST", "/api/incidents", {"group_ids": [G_TWO], "analyst": "Ana Lee"})[1]
    iid = inc["incident_id"]
    c = _cls(store, G_TWO)
    n = _xa_len(store)
    with pytest.raises(wf.WorkflowError, match="Class changed"):  # the HTTP handler maps this to 400
        app.handle("POST", f"/api/incidents/{iid}/review-class",
                   {"analyst": "Ana Lee", "group_id": G_TWO, "class_key": "nope", "chunk_index": 0,
                    "shown_alert_ids": ["MB-001", "MB-002"]})
    assert _xa_len(store) == n
    code, body = app.handle("POST", f"/api/incidents/{iid}/review-class",
                            {"analyst": "Ana Lee", "group_id": G_TWO, "class_key": c.class_key, "chunk_index": 0,
                             "shown_alert_ids": list(c.member_alert_ids)})[:2]
    assert code == 200 and body["classes_reviewed"][0]["class_key"] == c.class_key
    assert body["not_yet_reviewed"] == []


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_w7c_js_mirror_matches_python_on_class_review(tmp_path):
    store = _store()
    state = store.to_state()
    iid2, iid3, iidc = (wf.incident_id_for((g,)) for g in (G_TWO, G_THREE, G_CRIT))
    c2, c3, cc = _cls(store, G_TWO), _cls(store, G_THREE), _cls(store, G_CRIT)
    m3 = list(c3.member_alert_ids)
    plan = [
        (lambda: store.open_incident([G_TWO], "Ana Lee"), ["open", [G_TWO], "Ana Lee"]),
        (lambda: store.open_incident([G_THREE], "Ana Lee"), ["open", [G_THREE], "Ana Lee"]),
        (lambda: store.open_incident([G_CRIT], "Ana Lee"), ["open", [G_CRIT], "Ana Lee"]),
        (lambda: store.review_class(iid3, G_THREE, c3.class_key, 0, m3[:2], "Ana Lee"),
         ["reviewClass", iid3, G_THREE, c3.class_key, 0, m3[:2], "Ana Lee"]),
        (lambda: store.review_class(iid3, G_THREE, "stale", 0, m3, "Ana Lee"),
         ["reviewClass", iid3, G_THREE, "stale", 0, m3, "Ana Lee"]),
        (lambda: store.review_class(iidc, G_CRIT, cc.class_key, 0, ["MB-009"], "Ana Lee"),
         ["reviewClass", iidc, G_CRIT, cc.class_key, 0, ["MB-009"], "Ana Lee"]),
        (lambda: store.review_class(iid3, G_THREE, c3.class_key, 0, m3, "Ana Lee"),
         ["reviewClass", iid3, G_THREE, c3.class_key, 0, m3, "Ana Lee"]),
        (lambda: store.review_group(iid2, G_TWO, list(c2.member_alert_ids), "Ana Lee"),
         ["reviewGroup", iid2, G_TWO, list(c2.member_alert_ids), "Ana Lee"]),
        (lambda: store.review_class(iid3, G_THREE, c3.class_key, 0, m3, "Ana Lee"),
         ["reviewClass", iid3, G_THREE, c3.class_key, 0, m3, "Ana Lee"]),
    ]
    results = []
    for py, _ in plan:
        try:
            py()
            results.append("ok")
        except wf.WorkflowError as e:
            results.append(f"error: {e}")
    assert [r[:5] for r in results] == ["ok", "ok", "ok", "error", "error", "error", "ok", "error", "error"]
    assert results[-1].startswith("error: Already reviewed")
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"state": state, "now": NOW.isoformat(), "ops": [js for _, js in plan]}))
    out = subprocess.run([NODE, str(Path(__file__).parent / "e2e" / "mirror_parity.js"), str(INDEX), str(inp)],
                         capture_output=True, text=True, timeout=60, check=True)
    js = json.loads(out.stdout)
    assert js["results"] == results
    assert js["chains"] == {c: [list(x) for x in chain] for c, chain in store.ledger._chains.items()}
    for iid in (iid2, iid3):
        assert js["briefings"][iid] == wf_render(store, iid)


def test_r13_real_http_400_is_not_logged_and_200_covers():
    import threading
    import urllib.error
    import urllib.request
    store = _store()
    httpd = srv.serve(store, "mobile", port=0, country="XA")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"

    def post(path, body):
        r = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    try:
        iid = post("/api/incidents", {"group_ids": [G_TWO], "analyst": "Ana Lee"})[1]["incident_id"]
        c = _cls(store, G_TWO)
        n = _xa_len(store)
        code, body = post(f"/api/incidents/{iid}/review-class", {"analyst": "Ana Lee", "group_id": G_TWO,
                          "class_key": c.class_key, "chunk_index": 0, "shown_alert_ids": ["MB-001"]})
        assert code == 400 and body["error"] == "Group changed: 1 new alerts" and _xa_len(store) == n
        code, body = post(f"/api/incidents/{iid}/review-group", {"analyst": "Ana Lee", "group_id": G_TWO,
                          "shown_alert_ids": ["MB-001", "MB-002"]})
        assert code == 400 and "not available" in body["error"] and _xa_len(store) == n  # W7c-Q1
        code, body = post(f"/api/incidents/{iid}/review-class", {"analyst": "Ana Lee", "group_id": G_TWO,
                          "class_key": c.class_key, "chunk_index": 0, "shown_alert_ids": ["MB-001", "MB-002"]})
        assert code == 200 and body["not_yet_reviewed"] == [] and _xa_len(store) == n + 1
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_r13_8a_classes_reviewed_is_stale_when_a_new_alert_changes_the_group_id():
    import dataclasses as dc
    from datetime import timedelta
    from cmon.intelligence import analyse
    from cmon.mobile_scenario import load_bundle
    store = _store()
    inc = _open(store, G_TWO)
    c = _cls(store, G_TWO)
    store.review_class(inc.incident_id, G_TWO, c.class_key, 0, list(c.member_alert_ids), "Ana Lee")
    b = load_bundle("T1", "base")
    mb2 = next(a for a in b.alerts if a.alert_id == "MB-002")
    extra = dc.replace(mb2, alert_id="MB-090", timestamp=mb2.timestamp + timedelta(seconds=30))
    rep = analyse(list(b.alerts) + [extra], b.heartbeats, reference=b.reference, as_of=b.as_of,
                  coverage_start=getattr(b, "coverage_start", None))["XA"]
    store.update_report(rep)
    rec = store.get(inc.incident_id)
    assert G_TWO not in rec.group_ids and "MB-090" in store.alert_ids(rec)  # new group ID, record follows
    (r,) = store.incident_to_dict(rec)["classes_reviewed"]
    assert r["group_id"] == G_TWO and r["stale"] is True
    assert "MB-090" in store.not_yet_reviewed(rec)


def test_r13_7_second_identical_class_action_returns_400_and_changes_ledger_length_by_0():
    store = _store()
    app = srv.App(store, "mobile", "XA", {})
    iid = app.handle("POST", "/api/incidents", {"group_ids": [G_THREE], "analyst": "Ana Lee"})[1]["incident_id"]
    c = _cls(store, G_THREE)
    body = {"analyst": "Ana Lee", "group_id": G_THREE, "class_key": c.class_key, "chunk_index": 0,
            "shown_alert_ids": list(c.member_alert_ids)}
    assert app.handle("POST", f"/api/incidents/{iid}/review-class", body)[0] == 200
    n = _xa_len(store)
    with pytest.raises(wf.WorkflowError) as e:  # the HTTP handler maps WorkflowError to 400
        app.handle("POST", f"/api/incidents/{iid}/review-class", body)
    assert str(e.value) == f"Already reviewed: class {c.class_key} covers 3 alerts"
    assert _xa_len(store) == n


def test_r13_10_re_review_after_a_tier_rise_to_c_stays_allowed():
    store = _store()
    inc = _open(store, G_THREE)
    _tier(store, inc.incident_id, "A")
    c = _cls(store, G_THREE)
    store.review_class(inc.incident_id, G_THREE, c.class_key, 0, list(c.member_alert_ids), "Ana Lee")
    _tier(store, inc.incident_id, "C")
    n = _xa_len(store)
    store.review_class(inc.incident_id, G_THREE, c.class_key, 0, list(c.member_alert_ids), "Ana Lee")
    assert _xa_len(store) == n + 1
    with pytest.raises(wf.WorkflowError, match="Already reviewed"):  # now covered in tier C: a repeat is refused
        store.review_class(inc.incident_id, G_THREE, c.class_key, 0, list(c.member_alert_ids), "Ana Lee")
