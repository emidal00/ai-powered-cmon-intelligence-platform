"""Adam's noise rulings (contracts 7.2) and Abd's B-items, run against Abd's synthetic validation scenarios
(tests/fixtures/ws1_scenarios, copied from docs/next-phase/sprint-2/validation/scenarios)."""

from __future__ import annotations

import json
from pathlib import Path

from cmon.intelligence import analyse
from cmon.models import alert_from_dict
from cmon.noise import assess
from cmon.reference import reference_from_documents
from cmon.window import apply, parse_window

SC = Path(__file__).parent / "fixtures" / "ws1_scenarios"


def scenario(name: str, window: dict | None = None, kb: bool = True, country: str = "XA"):
    d = json.loads(next(SC.glob(f"{name}*.json")).read_text())
    alerts = [alert_from_dict(a) for a in d["alerts"] if a["country"] == country]
    as_of = parse_window({"window": "2h"}, __import__("datetime").datetime.fromisoformat(
        d["as_of"].replace("Z", "+00:00"))).end
    q = window or {"window": "2h"}
    kept, _, echo = apply(alerts, [], q, as_of)
    w = parse_window(q, as_of)
    cat = (d.get("knowledge") or {}).get("catalogue")
    ref = reference_from_documents(country, catalogue=cat) if (kb and cat) else None
    rep = analyse(kept, (), {country: ref} if ref else None, {country: w.end}, coverage_start={country: w.start})[country]
    return assess(rep, ref, window=echo), d


def by_type(v):
    return v["summary"]["by_type"]


def test_br_v1_flapping_episode_is_never_also_repetitive_sc02():
    v, d = scenario("sc-02")
    flap = [f for f in v["findings"] if f["type"] == "FLAPPING"]
    assert len(flap) == 1 and flap[0]["scope"]["resource_ids"] == ["xa-nw-sw07"]
    assert not any(f["type"] == "REPETITIVE" and "xa-nw-sw07" in f["scope"]["resource_ids"] for f in v["findings"])
    assert by_type(v)["REPETITIVE"] == d["expected"]["noise"]["2h"]["by_type_business"]["REPETITIVE"] == 0
    flap_alerts = {r for e in flap[0]["evidence"] if e["kind"] == "episode" for r in e["statement"]["refs"]}
    assert flap_alerts, "its groups stay in the FLAPPING evidence"


def test_br_v2_flapping_episode_is_never_a_false_positive_candidate_sc02():
    v, d = scenario("sc-02")
    fps = [f for f in v["findings"] if f["type"] == "FALSE_POSITIVE_CANDIDATE"]
    assert [f["scope"]["resource_ids"] for f in fps] == [["xa-nw-sw08"]]  # the non-flapping switch only
    assert by_type(v) == {**d["expected"]["noise"]["2h"]["by_type_business"]}


def test_br_v5_no_kb_withholds_fp_near_a_critical_or_call_episode_sc08a():
    """SC-08 a: SC-01 alerts without the catalogue. svc-acct, svc-txn and gw01 overlap the CRITICAL db01
    episode within 10 min and must not be flagged (Abd's must_not_flag). As the ruling is worded, hr-app01
    (08:03-08:09, WARNING, at the correlation minimum) also overlaps db01 (08:00-08:12), so it is withheld
    too; Abd's business count of 1 FP (hr-app01) is raised with Adam and Abd."""
    v, _ = scenario("sc-01", kb=False)
    assert v["knowledge_basis"] == "NONE"
    assert [f for f in v["findings"] if f["type"] == "FALSE_POSITIVE_CANDIDATE"] == []
    held = {w["resource_id"]: w for w in v["fp_withheld"]}
    assert {"xa-cb-svc-acct", "xa-cb-svc-txn", "xa-cb-gw01"} <= set(held)
    for w in held.values():
        assert w["near_resource_id"] == "xa-cb-db01" and w["linked"] is False and w["label"] == "FP label withheld"
        assert w["reason"].startswith("within 10 min of ") and w["reason"].endswith("no KB to rule out a link")
    assert v["summary"]["fp_withheld"] == len(held) and v["config"]["fp_link_guard_minutes"] == 10
    assert v["summary"]["situations"] == 5  # nothing is linked
    k, _ = scenario("sc-01")  # with the KB the topology decides; SC-01 keeps its 1 FP
    assert k["fp_withheld"] == [] and k["summary"]["by_type"]["FALSE_POSITIVE_CANDIDATE"] == 1


def test_br_v5_guard_is_configurable_and_echoed():
    from datetime import timedelta

    from cmon.noise import NoiseConfig
    d = json.loads(next(SC.glob("sc-01*.json")).read_text())
    alerts = [alert_from_dict(a) for a in d["alerts"] if a["country"] == "XA"]
    rep = analyse(alerts)["XA"]
    far = assess(rep, config=NoiseConfig(fp_link_guard=timedelta(0)))
    near = assess(rep)
    assert far["config"]["fp_link_guard_minutes"] == 0 and near["config"]["fp_link_guard_minutes"] == 10
    assert near["summary"]["fp_withheld"] >= 3
    # a zero guard still withholds episodes that overlap the CRITICAL one (gap 0), and never more than 10 min
    assert far["summary"]["fp_withheld"] <= near["summary"]["fp_withheld"]


def test_br_v6_no_fp_labels_while_flapping_is_limited_sc02_30m():
    v, d = scenario("sc-02", window={"window": "30m"})
    caps = {c["analysis"]: c for c in v["capabilities"]}
    assert caps["FLAPPING"]["status"] == "limited" and "exceeds analysis window 30 min" in caps["FLAPPING"]["reason"]
    fp = caps["FALSE_POSITIVE_CANDIDATE"]
    assert fp["status"] == "limited" and fp["reason"].startswith("no FP labels while flapping is limited")
    assert by_type(v)["FALSE_POSITIVE_CANDIDATE"] == 0
    exp = d["expected"]["noise"]["30m"]["by_type_business"]
    assert all(by_type(v)[k] == n for k, n in exp.items())
    two, _ = scenario("sc-02")  # 2h: the flap window is covered, so FP labels are given again
    cap = {c["analysis"]: c for c in two["capabilities"]}["FALSE_POSITIVE_CANDIDATE"]
    assert not cap["reason"].startswith("no FP labels while flapping is limited")
    assert "BR-V5" in cap["reason"]  # SC-02 has no catalogue: still limited, for that reason only
    assert by_type(two)["FALSE_POSITIVE_CANDIDATE"] == 1


def test_b1_duplicate_inside_active_call_is_listed_not_noise_and_summary_reconciles_sc01():
    v, _ = scenario("sc-01")
    dups = [f for f in v["findings"] if f["type"] == "DUPLICATE"]
    call = [f for f in dups if not f["noise_candidate"]]
    assert call, "SC-01 db01 duplicates sit in the CALL situation"
    for f in call:
        assert f["label"] == "duplicates of an active CALL incident; no notification change"
        assert f["recommendation"]["action_kind"] == "review" and f["recommendation"]["automatic"] is False
        assert f["situation_key"]
    s = v["summary"]
    assert s["duplicates"] == sum(f["value"] for f in dups)  # every duplicate still counted in D = P - G
    assert s["duplicates_within_call"] == {"findings": len(call), "alerts": sum(f["value"] for f in call)}
    assert s["noise_by_type"]["DUPLICATE"] == len(dups) - len(call) and s["by_type"]["DUPLICATE"] == len(dups)
    assert s["noise_findings"] == sum(1 for f in v["findings"] if f["noise_candidate"])


def test_b3_titles_and_recommendations_use_the_alert_title_not_internal_keys():
    import argparse
    import cmon.web.server as srv
    views = [scenario(n)[0] for n in ("sc-01", "sc-02", "sc-03", "sc-04", "sc-05")]
    views.append(scenario("sc-01", kb=False)[0])
    store, others = srv.build(argparse.Namespace(dataset="mobile", country="XA", snapshot="T2", variant="base",
                                                 roles=None, seed=42, incidents=40))
    views.append(srv.App(store, "mobile", "XA", others).handle("GET", "/api/noise", None, {"country": "XA"})[1])
    texts = [t for v in views for f in v["findings"] for t in (f["title"], f["recommendation"]["text"])]
    assert texts
    for t in texts:
        assert "tokens:" not in t and "the condition" not in t and "this condition" not in t, t
        assert "grp-" not in t, t
    sc04 = views[3]
    assert any('"CPU usage above 85%"' in f["title"] for f in sc04["findings"] if f["type"] == "REPETITIVE")


def test_b4_duplicates_inside_a_storm_are_listed_under_the_storm_sc03():
    v, _ = scenario("sc-03")
    storms = [f for f in v["findings"] if f["type"] == "STORM"]
    assert len(storms) == 1 and storms[0]["value"] == 24
    st = storms[0]
    assert len(st["duplicates"]) == 12 and st["duplicate_alerts"] == 12
    assert "check for a planned change" in st["recommendation"]["text"]
    assert by_type(v)["DUPLICATE"] == 0  # not 12 identical recommendations
    s = v["summary"]
    dup_values = sum(f["value"] for f in v["findings"] if f["type"] == "DUPLICATE")
    assert s["duplicates"] == dup_values + s["duplicates_in_storms"] == 12  # D = P - G reconciles
    assert {d["group_id"] for d in st["duplicates"]} <= set(st["scope"]["group_ids"])


def test_flapping_stated_cycles_equal_the_count_used_for_the_decision_sc02():
    """SC-02: 4 recoveries fall in the 60 min flap window, so the decision used 4 cycles; the text must say 4,
    not the 3 'came back after recovering' count, and say how it is counted."""
    v, _ = scenario("sc-02")
    f = next(f for f in v["findings"] if f["type"] == "FLAPPING")
    assert f["cycles"] == f["value"] == 4 and f["recurrences"] == 3
    assert "4 problem-recovery cycles in the 60 min before as_of" in f["title"]
    assert "both ends included" in f["counting"] and "3 or more cycles is flapping" in f["counting"]
    assert "came back after recovering 3 time(s)" in f["counting"]



def test_capabilities_say_why_a_check_degrades_without_dictionary_or_kb():
    """Owner (S3): any noise check that degrades without the KB or a dictionary says why."""
    import argparse

    import cmon.web.server as srv
    raw, _ = scenario("sc-02")
    caps = {c["analysis"]: c for c in raw["capabilities"]}
    for t in ("DUPLICATE", "REPETITIVE", "SELF_RECOVERED", "FLAPPING"):
        assert caps[t]["status"] == "limited" and "no alert dictionary" in caps[t]["reason"]
    assert caps["application breakdown"]["status"] == "unavailable" and "catalogue" in caps["application breakdown"]["reason"]
    store, others = srv.build(argparse.Namespace(dataset="mobile", country="XA", snapshot="T2", variant="base",
                                                 roles=None, seed=42, incidents=40))
    kb = srv.App(store, "mobile", "XA", others).handle("GET", "/api/noise", None, {"country": "XA"})[1]
    kcaps = {c["analysis"]: c for c in kb["capabilities"]}
    for t in ("DUPLICATE", "REPETITIVE", "SELF_RECOVERED", "STORM", "FALSE_POSITIVE_CANDIDATE", "FLAPPING"):
        assert kcaps[t]["status"] == "available", t  # dictionary and catalogue supplied
    for c in raw["capabilities"] + kb["capabilities"]:
        assert c["status"] == "available" or c["reason"]


def test_b7_identifier_tokens_keep_titles_apart_sc11():
    """B-7 (Abd, sc-11): Gi1/0/1 and Gi1/0/2, or /var and /var/log, are different faults: six groups,
    no DUPLICATE. The CPU pair worded by two tools stays apart without an alias (no invented match)."""
    from cmon.grouping import group_alerts
    from cmon.similarity import identifier_tokens, identifiers_differ
    v, d = scenario("sc-11")
    exp = d["expected"]["noise_business"]
    groups = [g for g in group_alerts([alert_from_dict(a) for a in d["alerts"]]) if not g.is_recovery]
    assert len(groups) == exp["summary"]["problem_groups"] == 6
    assert sorted(a.alert_id for g in groups for a in g.alerts) == [f"A-0{i}" for i in range(1, 7)]
    for t, n in exp["by_type"].items():
        assert by_type(v)[t] == n, t
    assert not any(f["type"] == "DUPLICATE" for f in v["findings"])
    assert identifier_tokens("Interface Gi1/0/1 down") == {"gi1/0/1"}
    assert identifier_tokens("Filesystem /var/log above 90%") == {"/var/log"}
    assert identifier_tokens("CPU usage above 90%") == identifier_tokens("I/O wait 5xx/min high") == frozenset()
    assert not identifiers_differ(frozenset(), frozenset({"/var"}))  # no evidence either way: unchanged


def test_b7_same_identifier_still_groups_and_recovery_links_to_its_own_port():
    from cmon.grouping import group_alerts
    mk = lambda i, t, title, state="PROBLEM": alert_from_dict({  # noqa: E731
        "alert_id": i, "timestamp": f"2026-04-23T09:{t}:00Z", "country": "XA", "resource_id": "xa-ta-sw01",
        "source": "net-mon", "category": "network", "severity": "major" if state == "PROBLEM" else "info",
        "title": title, "state": state})
    gs = group_alerts([mk("P1", "00", "Interface Gi1/0/1 down"), mk("P2", "01", "Interface Gi1/0/2 down"),
                       mk("P3", "02", "Interface Gi1/0/1 down"), mk("R1", "05", "Interface Gi1/0/2 up", "OK"),
                       mk("P4", "03", "Filesystem /var above 85%"), mk("P5", "04", "Filesystem /var above 90%")])
    by = {tuple(a.alert_id for a in g.alerts): g for g in gs}
    assert set(by) == {("P1", "P3"), ("P2",), ("R1",), ("P4", "P5")}
    assert by[("R1",)].linked_group_id == by[("P2",)].group_id


def test_flap_text_counts_a_recovery_exactly_at_the_60_minute_edge():
    """Nour's pre-check: 3 cycles, the first recovery at exactly as_of - 60 min (inclusive, R1.20), must be
    stated as 3 cycles, the same count the engine used to decide FLAPPING (never 2)."""
    from datetime import datetime, timedelta, timezone
    from cmon.noise import assess as noise_assess
    as_of = datetime(2026, 4, 23, 10, 0, tzinfo=timezone.utc)
    rows, n = [], 0
    for rec in (as_of - timedelta(minutes=60), as_of - timedelta(minutes=35), as_of - timedelta(minutes=10)):
        for t, title, state, sev in ((rec - timedelta(minutes=4), "Interface Gi0/3 down", "PROBLEM", "major"),
                                     (rec, "Interface Gi0/3 up", "OK", "info")):
            n += 1
            rows.append(alert_from_dict({"alert_id": f"F-{n:02d}", "timestamp": t.isoformat(), "country": "XA",
                                         "resource_id": "xa-nw-sw09", "source": "net-mon", "category": "network",
                                         "severity": sev, "title": title, "state": state}))
    w = parse_window({"window": "2h"}, as_of)
    rep = analyse(rows, (), None, {"XA": as_of}, coverage_start={"XA": w.start})["XA"]
    ep = [e for e in rep.episodes if e.flapping]
    assert len(ep) == 1 and ep[0].flap_cycles == 3
    v = noise_assess(rep, None, window=w.to_dict(len(rows), len(rows)))
    flap = [f for f in v["findings"] if f["type"] == "FLAPPING"]
    assert len(flap) == 1 and flap[0]["value"] == 3 and "3 problem-recovery cycles" in flap[0]["title"]


def test_b9_storm_finding_carries_every_alert_id_sc13():
    """B-9 (Abd): the XB storm of 20 lists all 20 alert IDs (alert_ids and evidence), with the count."""
    v, d = scenario("sc-13", country="XB")
    storm = [f for f in v["findings"] if f["type"] == "STORM"]
    assert len(storm) == 1
    ids = sorted(a["alert_id"] for a in d["alerts"] if a["country"] == "XB" and a.get("state") != "OK")
    f = storm[0]
    assert f["alerts_total"] == f["value"] == 20 == len(ids)
    assert sorted(f["alert_ids"]) == ids and sorted({e["ref"] for e in f["evidence"] if e["kind"] == "alert"}) == ids
    xa, _ = scenario("sc-13", country="XA")
    assert by_type(xa)["STORM"] == 0  # 19 is below the storm threshold


def test_b8_recovery_with_no_problem_is_explained_sc10():
    """B-8 (Abd, SC-10 V-05): counted as a recovery alert and explained; never confirmed, never SELF_RECOVERED."""
    v, d = scenario("sc-10")
    rows = v["unpaired_recoveries"]
    assert [r["alert_ids"] for r in rows] == [["V-05"]] and v["summary"]["recoveries_without_problem"] == 1
    assert "no matching problem in the data" in rows[0]["text"] and rows[0]["confirmed"] is False
    assert by_type(v)["SELF_RECOVERED"] == 0 and v["summary"]["recovery_alerts"] == 1


def test_b10_change_correlation_capability_is_stated_unavailable_sc14():
    v, d = scenario("sc-14")
    cap = {c["analysis"]: c for c in v["capabilities"]}["change correlation"]
    assert cap["status"] == "unavailable" and "no change calendar supplied" in cap["reason"]
    assert by_type(v) == d["expected"]["noise"]["by_type"]
