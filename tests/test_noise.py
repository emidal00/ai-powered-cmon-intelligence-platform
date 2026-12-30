"""WS1 noise module cmon.noise/1 (contracts 7.2, ws1-noise-spec N-1..N-19). Synthetic data only."""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta, timezone

import pytest

import cmon.web.server as srv
from cmon import findings as F
from cmon.intelligence import analyse, report_to_dict
from cmon.models import alert_from_dict
from cmon.noise import NoiseConfig, TYPES, assess, problem_situations
from cmon.progressive import progressive_view
from cmon.window import apply, parse_window

AS_OF = datetime(2026, 3, 10, 11, 0, tzinfo=timezone.utc)


def _a(aid, hhmm, rid, src, title, sev, country="XA", state=None):
    d = {"alert_id": aid, "timestamp": f"2026-03-10T{hhmm}:00Z", "country": country, "resource_id": rid,
         "source": src, "category": "database" if "db" in rid else ("server" if "web" in rid else "application"),
         "severity": sev, "title": title}
    if state:
        d["state"] = state
    return alert_from_dict(d)


def spec_example():
    """ws1-noise-spec section 3 worked example (XA, preset 2h, as_of 11:00Z)."""
    db, web, pay = "xa-ex-db01", "xa-ex-web01", "xa-ex-pay01"
    return [
        _a("A1", "09:00", db, "db-mon", "DB connection pool exhausted", "MAJOR"),
        _a("A2", "09:02", db, "apm-agent", "DB connection pool exhausted", "MAJOR"),
        _a("A3", "09:03", db, "db-mon", "DB connection pool exhausted", "MAJOR"),
        _a("A4", "09:20", db, "db-mon", "DB connection pool OK", "INFO", state="OK"),
        _a("A5", "10:00", web, "os-agent", "Disk /var above 90%", "WARNING"),
        _a("A6", "10:05", web, "os-agent", "Disk /var OK", "INFO", state="OK"),
        _a("A7", "10:10", web, "os-agent", "Disk /var above 90%", "WARNING"),
        _a("A8", "10:15", web, "os-agent", "Disk /var OK", "INFO", state="OK"),
        _a("A9", "10:20", web, "os-agent", "Disk /var above 90%", "WARNING"),
        _a("A10", "10:25", web, "os-agent", "Disk /var OK", "INFO", state="OK"),
        _a("A11", "10:40", pay, "svc-mon", "Payment API unavailable", "CRITICAL"),
        _a("A12", "10:41", pay, "svc-mon", "Payment API unavailable", "CRITICAL"),
        _a("B1", "10:30", "xb-ex-db01", "db-mon", "DB connection pool exhausted", "MAJOR", country="XB"),
    ]


def _noise(alerts, country="XA", query=None, as_of=AS_OF, cfg=None):
    q = query if query is not None else {"window": "2h"}
    mine = [a for a in alerts if a.country == country]
    kept, beats, echo = apply(mine, [], q, as_of)
    w = parse_window(q, as_of)
    if not kept:
        from cmon.noise import empty
        return empty(country, echo)
    rep = analyse(kept, (), None, {country: w.end}, coverage_start={country: w.start})[country]
    return assess(rep, None, window=echo, config=cfg), rep


def test_n1_worked_example_counts_findings_and_ratios():
    v, rep = _noise(spec_example())
    s = v["summary"]
    assert (s["alerts"], s["problem_alerts"], s["recovery_alerts"], s["problem_groups"], s["duplicates"]) == (12, 8, 4, 5, 3)
    by = s["by_type"]
    assert by["DUPLICATE"] == 2 and by["FLAPPING"] == 1 and by["STORM"] == 0
    assert by["SELF_RECOVERED"] == 1 and by["FALSE_POSITIVE_CANDIDATE"] == 0  # BR-V2: web01 is flapping
    dup = {f["scope"]["resource_ids"][0]: f for f in v["findings"] if f["type"] == "DUPLICATE"}
    assert dup["xa-ex-db01"]["value"] == 2 and dup["xa-ex-db01"]["cross_source"] is True
    assert dup["xa-ex-pay01"]["value"] == 1
    rep_f = [f for f in v["findings"] if f["type"] == "REPETITIVE"]
    assert rep_f == []  # BR-V1 (Adam): web01 is flapping, so it is reported once, as FLAPPING
    sr = next(f for f in v["findings"] if f["type"] == "SELF_RECOVERED")
    assert sr["scope"]["resource_ids"] == ["xa-ex-db01"] and sr["status"] == "recovery reported, not confirmed"
    assert s["situations"] == 3 and s["grouping_reduction"]["text"] == "37.5%"
    assert s["situation_reduction"]["text"] == "62.5%" and s["alerts_per_situation"] == 4.0
    xb, _ = _noise(spec_example(), "XB")
    assert (xb["summary"]["alerts"], xb["summary"]["problem_groups"], xb["summary"]["duplicates"]) == (1, 1, 0)


def test_n2_summary_counts_equal_findings_and_every_finding_validates():
    v, _ = _noise(spec_example())
    for t in TYPES:
        assert v["summary"]["by_type"][t] == sum(1 for f in v["findings"] if f["type"] == t)
    for f in v["findings"]:
        F.validate(f)
        assert f["evidence"] and f["recommendation"]["automatic"] is False  # N-12, N-13
        assert f["method"] in ("RULE-BASED", "STATISTICAL") and "potential_impact" in f and "affected" in f


def test_n3_duplicates_equal_p_minus_g_and_every_alert_in_one_group():
    v, rep = _noise(spec_example())
    ids = [i for g in rep.groups for i in g.alert_ids]
    assert sorted(ids) == sorted(f"A{i}" for i in range(1, 13)) and len(ids) == len(set(ids))
    assert v["summary"]["duplicates"] == sum(f["value"] for f in v["findings"] if f["type"] == "DUPLICATE")


def test_n6_critical_and_call_are_never_false_positive_candidates():
    v, _ = _noise(spec_example())
    for f in v["findings"]:
        if f["type"] == "FALSE_POSITIVE_CANDIDATE":
            assert "xa-ex-pay01" not in f["scope"]["resource_ids"]
    assert not any(f["type"] == "FALSE_POSITIVE_CANDIDATE" and f["scope"]["resource_ids"] == ["xa-ex-db01"]
                   for f in v["findings"])  # 20 min recovery exceeds fp_transient_max


def test_n7_noise_changes_nothing_in_the_report():
    alerts = [a for a in spec_example() if a.country == "XA"]
    rep = analyse(alerts, (), None, {"XA": AS_OF})["XA"]
    before = json.dumps(report_to_dict(rep), sort_keys=True)
    assess(rep)
    assert json.dumps(report_to_dict(rep), sort_keys=True) == before


def test_n9_storm_of_25_in_4_min_is_one_storm_and_19_is_none():
    base = datetime(2026, 3, 10, 10, 0, tzinfo=timezone.utc)

    def burst(n):
        return [alert_from_dict({"alert_id": f"S{i:02d}", "timestamp": (base + timedelta(seconds=i * 240 // n))
                                 .isoformat(), "country": "XA", "resource_id": f"xa-st-srv{i:02d}",
                                 "source": "infra-mon", "category": "server", "severity": "MAJOR",
                                 "title": "CPU above threshold"}) for i in range(n)]
    v, _ = _noise(burst(25))
    storms = [f for f in v["findings"] if f["type"] == "STORM"]
    assert len(storms) == 1 and storms[0]["value"] == 25 and len(storms[0]["top_resources"]) == 3
    v, _ = _noise(burst(19))
    assert v["summary"]["by_type"]["STORM"] == 0
    v, _ = _noise(burst(19), cfg=NoiseConfig(storm_min_alerts=10))
    assert v["summary"]["by_type"]["STORM"] == 1 and v["config"]["storm_min_alerts"] == 10


def test_n10_n14_short_windows_and_edge_cases():
    v = _noise(spec_example(), query={"window": "15m"})
    assert v["summary"]["message"] == "No alerts in window" and v["findings"] == []
    assert v["summary"]["situation_reduction"]["text"] == "n/a"
    v, _ = _noise(spec_example(), query={"window": "30m"})
    assert v["summary"]["problem_groups"] == 1 and v["summary"]["duplicates"] == 1
    flap = next(c for c in v["capabilities"] if c["analysis"] == "FLAPPING")
    assert flap["status"] == "limited" and "exceeds analysis window 30 min" in flap["reason"]
    v, _ = _noise(spec_example(), query={"from": "2026-03-10T09:15:00Z", "to": "2026-03-10T11:00:00Z"})
    assert not any(f["type"] == "SELF_RECOVERED" and f["scope"]["resource_ids"] == ["xa-ex-db01"]
                   for f in v["findings"])
    assert v["summary"]["recovery_alerts"] == 4


def test_n15_shuffled_input_gives_byte_identical_output():
    first = json.dumps(_noise(spec_example())[0], sort_keys=True)
    for seed in (1, 2, 3):
        alerts = spec_example()
        random.Random(seed).shuffle(alerts)
        assert json.dumps(_noise(alerts)[0], sort_keys=True) == first


def test_n17_finding_key_stable_across_2h_and_24h_finding_id_differs():
    a = next(f for f in _noise(spec_example())[0]["findings"] if f["type"] == "FLAPPING")
    b = next(f for f in _noise(spec_example(), query={"window": "24h"})[0]["findings"] if f["type"] == "FLAPPING")
    assert a["finding_key"] == b["finding_key"] and a["finding_id"] != b["finding_id"]


def test_n19_capabilities_block():
    v, _ = _noise(spec_example())
    caps = {c["analysis"]: c for c in v["capabilities"]}
    # Owner (S3): a check that degrades without a dictionary or catalogue says so; the example has neither
    assert caps["STORM"]["status"] == "available"
    for t in ("DUPLICATE", "REPETITIVE", "SELF_RECOVERED", "FLAPPING"):
        assert caps[t]["status"] == "limited" and caps[t]["reason"].startswith("no alert dictionary"), t
    assert caps["FALSE_POSITIVE_CANDIDATE"]["status"] == "limited" and "BR-V5" in caps["FALSE_POSITIVE_CANDIDATE"]["reason"]
    assert caps["application breakdown"]["status"] == "unavailable" and "catalogue" in caps["application breakdown"]["reason"]
    assert caps["cascading"]["status"] == "unavailable"
    assert caps["SELF_RECOVERED confirmation"]["status"] == "limited"
    assert caps["FALSE_POSITIVE_CANDIDATE at HIGH confidence"]["status"] == "unavailable"
    assert [c["analysis"] for c in v["capabilities"]] == sorted(caps)
    assert all(set(c) == {"analysis", "status", "reason"} for c in v["capabilities"])  # key per contracts 7.2


def _args(**k):
    d = dict(dataset="mobile", country="XA", snapshot="T2", variant="base", roles=None, seed=42, incidents=40)
    d.update(k)
    return argparse.Namespace(**d)


def test_route_api_noise_defaults_by_mode_and_country_scope():
    store, others = srv.build(_args())
    app = srv.App(store, "mobile", "XA", others)
    code, v = app.handle("GET", "/api/noise", None, {"country": "XA"})
    assert code == 200 and v["schema"] == "cmon.noise/1" and v["window"]["preset"] == "2h"
    assert v["window"]["defaulted"] is True and v["window"]["excluded_outside_window"] == 0
    assert v["knowledge_basis"] in ("FULL", "PARTIAL") and v["summary"]["findings"] == len(v["findings"]) > 0
    code, w = app.handle("GET", "/api/noise", None, {"country": "XA", "window": "2h"})
    assert w["window"]["defaulted"] is False
    assert [f["finding_id"] for f in w["findings"]] == [f["finding_id"] for f in v["findings"]]
    n = len(store.ledger.entries())
    assert app.handle("GET", "/api/noise", None, {"country": "XB"})[0] == 404
    assert len(store.ledger.entries()) == n + 1
    assert app.handle("GET", "/api/noise", None, {})[0] == 400
    assert app.handle("GET", "/api/noise", None, {"country": "XA", "window": "9m"})[0] == 400
    assert app.handle("POST", "/api/noise", {}, {"country": "XA"})[0] in (404, 405)
    shift, so = srv.build(_args(dataset="shift", country="JO"))
    code, s = srv.App(shift, "shift", "JO", so).handle("GET", "/api/noise", None, {"country": "JO"})
    assert code == 200 and s["window"]["kind"] == "full" and s["knowledge_basis"] == "NONE"
    assert s["summary"]["alerts"] == sum(1 for a in srv.load_alerts("shift") if a.country == "JO")


def test_n5_type_counts_equal_with_and_without_kb_on_mobile():
    from cmon.mobile_scenario import load_bundle
    b = load_bundle("T2", "base")
    xa = [a for a in b.alerts if a.country == "XA"]
    hb = [h for h in b.heartbeats if h.country == "XA"]
    cov = {"XA": b.coverage_start["XA"]} if (b.coverage_start or {}).get("XA") else None
    full = analyse(xa, hb, b.reference, {"XA": b.as_of["XA"]}, coverage_start=cov)["XA"]
    none = analyse(xa, hb, None, {"XA": b.as_of["XA"]}, coverage_start=cov)["XA"]
    vf, vn = assess(full, b.reference["XA"], heartbeats=hb), assess(none, None, heartbeats=hb)
    assert vf["summary"]["by_type"] == vn["summary"]["by_type"]
    assert vn["knowledge_basis"] == "NONE" and all(f["potential_impact"]["label"] == "UNKNOWN" for f in vn["findings"])
    assert any(f["potential_impact"]["label"] == "potential (from knowledge)" for f in vf["findings"])


def test_reduction_ratio_counts_only_situations_with_a_problem_alert():
    """Lara: XA last 30 min had 1 problem alert and 7 situations (6 recovery-only) giving -6.0."""
    store, others = srv.build(_args())
    app = srv.App(store, "mobile", "XA", others)
    for q in ({"window": "30m"}, {"from": "2026-03-10T09:20:00Z", "to": "2026-03-10T09:45:00Z"}):
        pv = app.handle("GET", "/api/progressive", None, {"country": "XA", **q})[1]
        nv = app.handle("GET", "/api/noise", None, {"country": "XA", **q})[1]
        if pv.get("noise"):
            assert pv["noise"]["reduction_ratio"] is None or pv["noise"]["reduction_ratio"] >= 0
        r = nv["summary"]["situation_reduction"]
        assert r["value"] is None or r["value"] >= 0


def test_repetitive_key_level_needs_no_dictionary_and_one_finding_per_episode():
    """Abd: the key comes from the engine's recurrence key (works with no dictionary); an episode already
    covered by a key-level finding gets no second finding."""
    rid = "xa-rp-app01"
    alerts = [_a("R1", "09:00", rid, "apm", "Queue backlog high on orders", "MAJOR"),
              _a("R2", "09:08", rid, "apm", "Queue backlog high on orders", "MAJOR"),  # 2nd group, same episode
              _a("R3", "10:30", rid, "apm", "Queue backlog high on orders", "MAJOR")]  # new episode (gap > 30 min)
    v, rep = _noise(alerts)
    reps = [f for f in v["findings"] if f["type"] == "REPETITIVE"]
    assert v["knowledge_basis"] == "NONE" and len(reps) == 1
    assert reps[0]["basis"] == "episodes on one key" and reps[0]["value"] == 2
    eps = [e for f in reps for e in f["evidence"] if e["kind"] == "episode"]
    assert len({e["ref"] for e in eps}) == len(eps) == 2


class _Entry:
    def __init__(self, gids, country="XA"):
        self.country, self.payload, self.action, self.incident_id, self.seq = country, {"group_ids": gids}, \
            "opened", "INC-1", 1


def test_self_recovered_checks_the_ledger_or_says_it_did_not():
    alerts = [a for a in spec_example() if a.country == "XA"]
    rep = analyse(alerts, (), None, {"XA": AS_OF})["XA"]
    no = assess(rep)
    sr = next(f for f in no["findings"] if f["type"] == "SELF_RECOVERED")
    assert "no action check: ledger not read" in sr["title"] and sr["action_check"].startswith("not made")
    assert any(m["code"] == "LEDGER" and "ledger not read" in m["text"] for m in sr["missing_information"])
    clean = assess(rep, ledger=[])
    sr2 = next(f for f in clean["findings"] if f["type"] == "SELF_RECOVERED")
    assert "with no recorded action" in sr2["title"] and not any(m["code"] == "LEDGER" for m in sr2["missing_information"])
    acted = assess(rep, ledger=[_Entry(sr["scope"]["group_ids"][:1])])
    assert acted["summary"]["by_type"]["SELF_RECOVERED"] == 0  # an analyst acted: not self-recovered
    other = assess(rep, ledger=[_Entry(sr["scope"]["group_ids"][:1], country="XB")])
    assert other["summary"]["by_type"]["SELF_RECOVERED"] == 1  # another country's ledger never counts


def test_s2_10_recovery_whose_problem_is_before_from_reads_problem_outside_window_text():
    from cmon.window import outside_window_recoveries
    alerts = [a for a in spec_example() if a.country == "XA"]
    q = {"from": "2026-03-10T09:15:00Z", "to": "2026-03-10T11:00:00Z"}
    w = parse_window(q, AS_OF)
    kept, _, _ = apply(alerts, [], w, AS_OF)
    rep = analyse(kept, (), None, {"XA": w.end}, coverage_start={"XA": w.start})["XA"]
    out = outside_window_recoveries(rep.groups, [a for a in alerts if not w.contains(a.timestamp)], w)
    assert [(r["resource_id"], r["alert_ids"], r["confirmed"], r["text"]) for r in out] == [
        ("xa-ex-db01", ["A4"], False, "Recovery on xa-ex-db01: problem outside window; not a confirmed recovery")]
    v = assess(rep, window=w.to_dict())
    assert not any(f["type"] == "SELF_RECOVERED" and "A4" in str(f["evidence"]) for f in v["findings"])


def test_self_recovered_inside_call_or_protected_is_incident_evidence_not_noise():
    """Abd (XA T2, 2h): all 6 SELF_RECOVERED sit in CALL situation XA:MB-001 or are CRITICAL; they must not
    count toward the noise headline."""
    store, others = srv.build(_args())
    v = srv.App(store, "mobile", "XA", others).handle("GET", "/api/noise", None, {"country": "XA", "window": "2h"})[1]
    sr = [f for f in v["findings"] if f["type"] == "SELF_RECOVERED"]
    assert len(sr) == 6
    for f in sr:
        assert f["protected"] and f["noise_candidate"] is False and f["label"] == "incident evidence, not noise"
        assert f["recommendation"]["action_kind"] == "review" and "record the recovery in the incident" in \
            f["recommendation"]["text"]
    s = v["summary"]
    assert s["self_recovered"] == {"total": 6, "within_call_or_protected": 6}
    assert s["noise_by_type"]["SELF_RECOVERED"] == 0 and s["by_type"]["SELF_RECOVERED"] == 6
    assert s["noise_findings"] == sum(1 for f in v["findings"] if f["noise_candidate"]) \
        == s["findings"] - 6 - s["duplicates_within_call"]["findings"]  # B-1: CALL duplicates are not noise
    # The spec example's db01 is in CALL situation XA:A1 (engine Rule), so it is incident evidence too
    e, _ = _noise(spec_example())
    db = next(f for f in e["findings"] if f["type"] == "SELF_RECOVERED")
    assert db["noise_candidate"] is False and "CALL situation" in db["protected"]
    # A MINOR self-recovery under MONITOR is a noise candidate
    m, _ = _noise([_a("M1", "10:00", "xa-ex-app09", "apm", "Thread pool usage high", "MINOR"),
                   _a("M2", "10:20", "xa-ex-app09", "apm", "Thread pool usage OK", "INFO", state="OK")])
    f = next(f for f in m["findings"] if f["type"] == "SELF_RECOVERED")
    assert f["noise_candidate"] is True and f["protected"] is None and f["label"] == "self-recovered noise candidate"
    assert m["summary"]["self_recovered"] == {"total": 1, "within_call_or_protected": 0}
    assert m["summary"]["noise_by_type"]["SELF_RECOVERED"] == 1


def test_raw_upload_explicit_reference_time_is_used_and_echoed():
    shift, so = srv.build(_args(dataset="shift", country="JO"))
    app = srv.App(shift, "shift", "JO", so)
    d = app.handle("GET", "/api/noise", None, {"country": "JO"})[1]
    assert d["window"]["kind"] == "full" and d["window"]["as_of_source"] == "latest alert in the dataset"
    assert d["window"]["as_of"] == "2026-01-15T08:03:00Z" and d["window"]["excluded_outside_window"] == 0
    e = app.handle("GET", "/api/noise", None, {"country": "JO", "as_of": "2026-01-15T08:01:30Z"})[1]
    assert e["window"]["as_of"] == "2026-01-15T08:01:30Z" and e["window"]["as_of_source"] == "request (as_of)"
    assert e["window"]["kind"] == "full" and 0 < e["window"]["excluded_outside_window"] < d["summary"]["alerts"]
    assert e["summary"]["alerts"] == d["summary"]["alerts"] - e["window"]["excluded_outside_window"]
    w = app.handle("GET", "/api/noise", None, {"country": "JO", "window": "2h", "as_of": "2026-01-15T09:00:00Z"})[1]
    assert w["window"]["as_of"] == "2026-01-15T09:00:00Z" and w["window"]["as_of_source"] == "request (as_of)"
    assert app.handle("GET", "/api/noise", None, {"country": "JO", "as_of": "yesterday"})[0] == 400
    store, others = srv.build(_args())
    m = srv.App(store, "mobile", "XA", others).handle("GET", "/api/noise", None, {"country": "XA"})[1]
    assert m["window"]["as_of_source"] == "scenario as_of" and m["window"]["preset"] == "2h"


def test_item6_empty_window_states_the_supplied_knowledge_like_any_other_window():
    """Item 6: an empty window (XA 15m) and a full one (2h) state the same knowledge_basis and the same
    capabilities, except the two whose status depends on the window length (BR-V6 / flap window)."""
    store, others = srv.build(_args())
    app = srv.App(store, "mobile", "XA", others)
    e = app.handle("GET", "/api/noise", None, {"country": "XA", "window": "15m"})[1]
    f = app.handle("GET", "/api/noise", None, {"country": "XA", "window": "2h"})[1]
    assert e["summary"]["alerts"] == 0 and f["summary"]["alerts"] > 0
    assert e["knowledge_basis"] == f["knowledge_basis"] == "PARTIAL"
    assert all(x["knowledge_basis"] == "PARTIAL" for x in f["findings"])
    length = {"FALSE_POSITIVE_CANDIDATE", "FLAPPING"}
    caps = lambda v: {c["analysis"]: c for c in v["capabilities"] if c["analysis"] not in length}  # noqa: E731
    assert caps(e) == caps(f) and len(e["capabilities"]) == len(f["capabilities"])
    assert {c["analysis"] for c in e["capabilities"]} >= length
    from cmon import noise
    assert noise.empty("XA", None)["knowledge_basis"] is None  # direct call without supplied: not stated


def test_item5_trend_buckets_on_api_noise_are_deterministic_per_window_and_add_up():
    """Item 5: trend {bucket_minutes, buckets[{start, problem, recovery, noise_candidate, critical}]}."""
    store, others = srv.build(_args())
    app = srv.App(store, "mobile", "XA", others)
    widths = {"15m": (1, 15), "30m": (1, 30), "1h": (2, 30), "2h": (5, 24), "24h": (30, 48)}
    for w, (minutes, n) in widths.items():
        v = app.handle("GET", "/api/noise", None, {"country": "XA", "window": w})[1]
        t = v["trend"]
        assert (t["bucket_minutes"], len(t["buckets"])) == (minutes, n), w
        assert t["buckets"][0]["start"] == v["window"]["from"]
        assert sum(b["problem"] for b in t["buckets"]) == v["summary"]["problem_alerts"]
        assert sum(b["recovery"] for b in t["buckets"]) == v["summary"]["recovery_alerts"]
        assert all(0 <= b["noise_candidate"] <= b["problem"] and 0 <= b["critical"] <= b["problem"]
                   for b in t["buckets"])
    empty = app.handle("GET", "/api/noise", None, {"country": "XA", "window": "15m"})[1]["trend"]
    assert not any(b["problem"] or b["recovery"] for b in empty["buckets"])


def test_item5_trend_bucket_edges_and_input_order():
    from datetime import datetime, timezone
    from cmon.grouping import group_alerts
    from cmon.noise import trend
    start, end = datetime(2026, 3, 10, 8, 0, tzinfo=timezone.utc), datetime(2026, 3, 10, 10, 0, tzinfo=timezone.utc)
    rows = [_a("E1", "08:00", "xa-a", "apm", "Queue depth high", "CRITICAL"),  # first bucket, inclusive
            _a("E2", "08:05", "xa-b", "apm", "Queue depth high", "MAJOR"),     # boundary: second bucket
            _a("E3", "10:00", "xa-c", "apm", "Queue depth high", "MAJOR"),     # window end: last bucket
            _a("E4", "09:30", "xa-c", "apm", "Queue depth normal", "INFO", state="OK")]
    a = trend(group_alerts(rows), start, end)
    b = trend(group_alerts(list(reversed(rows))), start, end)
    assert a == b and a["bucket_minutes"] == 5 and len(a["buckets"]) == 24
    by = {x["start"][11:16]: x for x in a["buckets"]}
    assert by["08:00"]["problem"] == by["08:00"]["critical"] == 1 and by["08:05"]["problem"] == 1
    assert by["09:55"]["problem"] == 1 and by["09:30"]["recovery"] == 1
