"""WS1 Noise Reduction: QA suite (Nour), from contracts §7.5 and §3.6, with a planted synthetic dataset.

Expected values were hand-counted before any run. Tests of today's engine run now ("base"); tests of the
noise module (GET /api/noise, contracts §7.2) skip until the route exists. Abd's N-* criterion IDs are added
when his spec lands; exact per-type counts that depend on his calculation rules are marked PENDING-N.
Synthetic data only (fictional countries XA, XB; synthetic hosts); no network.
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone

import pytest

from cmon.intelligence import analyse, report_to_dict
from cmon.models import Alert, Category as C, Severity as S, SourceState as ST
from cmon.progressive import progressive_view
from cmon.web.server import App, make_store

AS_OF = datetime(2026, 5, 4, 12, 0, tzinfo=timezone.utc)
NOISE_TYPES = {"DUPLICATE", "REPETITIVE", "STORM", "FLAPPING", "SELF_RECOVERED", "FALSE_POSITIVE_CANDIDATE"}


def _t(minutes, seconds=0):
    return AS_OF - timedelta(minutes=minutes, seconds=seconds)


def _a(i, ts, c, r, src, cat, sev, title, st=None):
    return Alert(alert_id=i, timestamp=ts, country=c, resource_id=r, source=src, category=cat, severity=sev,
                 title=title, state=st)


def planted() -> list[Alert]:
    """62 XA alerts and 3 XB alerts, all synthetic. Layout (age before AS_OF):
    NEG  19 resources xa-api-00..18, 105 min, 10 s apart (3 min)                  -> NOT a storm (N-9: 19 gives 0)
    DUP   4 x 'Response time high' on xa-app-01, 2 sources, 90 min, 40 s apart  -> 1 group (duplicates)
    STM  25 resources xa-web-00..24, 'HTTP 5xx rate high', 60 min, 10 s apart (4 min) -> exactly 1 STORM, value 25 (N-9)
    FLP   4 PROBLEM/OK cycles on xa-net-sw01, 50..20 min                          -> 1 flapping resource
    SR    PROBLEM at 30 min, OK at 24 min on xa-db-01                             -> self-recovered (reported)
    CRIT  CRITICAL on xa-stor-01 at 20 min                                        -> CALL; never a FP candidate
    RONLY recovery with no problem on xa-mq-01 at exactly 15 min                  -> kept, unlinked
    OLD   2 x 'CPU usage high' on xa-old-01 at 180 min                            -> outside the 2 h default window
    XB    3 resources, same storm title, 60 min                                   -> XB only, never joins XA"""
    a = [_a(f"NEG-{k:02d}", _t(105, -10 * k), "XA", f"xa-api-{k:02d}", "SynthAPI", C.APPLICATION, S.MINOR,
            "API gateway timeout") for k in range(19)]
    a += [_a(f"DUP-{k}", _t(90, -40 * k), "XA", "xa-app-01", ("SynthAPM", "SynthMon")[k % 2], C.APPLICATION, S.MAJOR,
            "Response time high on checkout") for k in range(4)]
    a += [_a(f"STM-{k:02d}", _t(60, -10 * k), "XA", f"xa-web-{k:02d}", "SynthMon", C.APPLICATION, S.MINOR,
             "HTTP 5xx rate high") for k in range(25)]
    for k in range(4):
        a += [_a(f"FLP-P{k}", _t(50 - 10 * k), "XA", "xa-net-sw01", "SynthNet", C.NETWORK, S.MAJOR,
                 "Interface Gi0/1 down", ST.PROBLEM),
              _a(f"FLP-O{k}", _t(50 - 10 * k, -120), "XA", "xa-net-sw01", "SynthNet", C.NETWORK, S.MAJOR,
                 "Interface Gi0/1 down", ST.OK)]
    a += [_a("SR-P", _t(30), "XA", "xa-db-01", "SynthDB", C.DATABASE, S.MAJOR, "Tablespace usage above threshold", ST.PROBLEM),
          _a("SR-O", _t(24), "XA", "xa-db-01", "SynthDB", C.DATABASE, S.MAJOR, "Tablespace usage above threshold", ST.OK)]
    a += [_a("CRIT-1", _t(20), "XA", "xa-stor-01", "SynthStor", C.STORAGE, S.CRITICAL, "Storage array controller failed")]
    a += [_a("RONLY-1", _t(15), "XA", "xa-mq-01", "SynthMQ", C.MIDDLEWARE, S.MINOR, "Queue depth high", ST.OK)]
    a += [_a(f"OLD-{k}", _t(180, -60 * k), "XA", "xa-old-01", "SynthMon", C.SERVER, S.MINOR, "CPU usage high")
          for k in range(2)]
    a += [_a(f"XB-STM-{k}", _t(60, -10 * k), "XB", f"xb-web-{k:02d}", "SynthMon", C.APPLICATION, S.MINOR,
             "HTTP 5xx rate high") for k in range(3)]
    return a


# Hand counts (Nour, before any run). Alert-level breakdowns for the full XA input:
HAND = {
    "XA_alerts": 62, "XA_alerts_2h": 60, "XA_alerts_15m": ["RONLY-1"],
    "severity": {"MAJOR": 14, "MINOR": 47, "CRITICAL": 1},
    "source": {"SynthAPI": 19, "SynthAPM": 2, "SynthMon": 29, "SynthNet": 8, "SynthDB": 2, "SynthStor": 1, "SynthMQ": 1},
    "category": {"application": 48, "network": 8, "database": 2, "storage": 1, "middleware": 1, "server": 2},
    "storm_resources": {f"xa-web-{k:02d}" for k in range(25)}, "storm_value": 25,
    "not_storm_resources": {f"xa-api-{k:02d}" for k in range(19)},
    "flapping_resources": {"xa-net-sw01"}, "self_recovered_resources": {"xa-db-01"},
}


def _xa():
    return [a for a in planted() if a.country == "XA"]


# ---- base: today's engine on the planted set (runs now) ------------------------------------------------
def test_base_hand_counts_match_the_planted_layout():
    al = _xa()
    assert len(al) == HAND["XA_alerts"]
    for dim, key in (("severity", lambda a: a.severity.name), ("source", lambda a: a.source),
                     ("category", lambda a: a.category.value)):
        got = {}
        for a in al:
            got[key(a)] = got.get(key(a), 0) + 1
        assert got == HAND[dim], dim
    assert len([a for a in al if a.timestamp >= AS_OF - timedelta(hours=2)]) == HAND["XA_alerts_2h"]
    assert [a.alert_id for a in al if a.timestamp >= AS_OF - timedelta(minutes=15)] == HAND["XA_alerts_15m"]


def test_base_engine_detects_what_it_already_can():
    """Groups, duplicates, flapping, self-recovery pairing, CRITICAL CALL, recovery-only kept, country separation."""
    reports = analyse(planted(), as_of={"XA": AS_OF, "XB": AS_OF})
    d = {c: report_to_dict(r) for c, r in reports.items()}
    xa = d["XA"]
    ids = [i for g in xa["groups"] for i in g["alert_ids"]]
    assert sorted(ids) == sorted(a.alert_id for a in _xa()), "every XA alert in exactly one group"
    assert all(g["country"] == "XB" for g in d["XB"]["groups"]) and len(d["XB"]["groups"]) == 3
    by_res = {}
    for g in xa["groups"]:
        by_res.setdefault(g["resource_id"], []).append(g)
    assert [g["count"] for g in by_res["xa-app-01"]] == [4], "4 duplicates -> 1 group"
    assert all(len(by_res[r]) == 1 for r in HAND["storm_resources"]), "storm: one group per resource today"
    assert by_res["xa-stor-01"][0]["recommendation"] == "call_administrator"
    ronly = by_res["xa-mq-01"][0]
    assert ronly["kind"] == "recovery" and ronly["linked_group_id"] is None, "recovery without problem kept"
    sr = {g["kind"]: g for g in by_res["xa-db-01"]}
    assert sr["recovery"]["linked_group_id"] == sr["problem"]["group_id"], "self-recovery paired"
    n = progressive_view(reports["XA"], None)["noise"]
    assert n["flapping_episodes"] == 1 and n["duplicates_collapsed"] == 4  # DUP 4->1 (3) + OLD 2->1 (1)
    assert n["problem_groups"] + n["recovery_groups"] == len(xa["groups"])


def test_base_empty_input():
    assert analyse([]) == {}


# ---- module: GET /api/noise (contracts §7.2), skips until it exists --------------------------------------
ASOF_Q = {"as_of": "2026-05-04T12:00:00Z"}  # a raw store's own as_of is its latest alert (11:45); tests name it


@pytest.fixture(autouse=True)
def _declared_modes(monkeypatch):
    """Contracts §3.6: a dataset declares its mode, never guessed. The QA datasets declare theirs here."""
    try:
        from cmon import window
    except ImportError:
        return
    monkeypatch.setitem(window.SCENARIO_MODES, ("qa-ws1", "-"), window.OPERATIONAL)
    monkeypatch.setitem(window.SCENARIO_MODES, ("qa-ws1-upload", "-"), window.UPLOADED)


def _app(alerts=None, dataset="qa-ws1"):
    al = alerts if alerts is not None else _xa()
    return App(make_store(al, roles={"*": {"XA"}}), dataset, country="XA", other_ids={"xb-web-00": "XB"})


def _noise(query, alerts=None, dataset="qa-ws1"):
    status, body = _app(alerts, dataset).handle("GET", "/api/noise", None, {"country": "XA", **query})
    if status == 404 and body.get("error") == "not found":
        pytest.skip("GET /api/noise not on this branch yet (Omar)")
    assert status == 200, body
    return body


def _check_finding(f):
    assert set(f) >= {"finding_key", "finding_id", "module", "type", "country", "scope", "title", "evidence",
                      "method", "confidence", "recommendation", "window", "knowledge_basis"}
    assert f["module"] == "noise" and f["type"] in NOISE_TYPES and f["country"] == "XA"
    assert f["evidence"], "every finding has evidence"
    assert f["method"] in {"RULE-BASED", "STATISTICAL"} and f["confidence"] in {"HIGH", "MEDIUM", "LOW"}
    assert f["recommendation"]["automatic"] is False, "recommendations only"
    assert f["assessment_class"] is None, "null for noise findings"


def _flat(body):
    return {r for f in body["findings"] for r in f["scope"]["resource_ids"]}


def test_m_schema_summary_breakdowns_and_sorting():
    body = _noise({"window": "24h", **ASOF_Q})
    assert body["schema"] == "cmon.noise/1" and body["country"] == "XA"
    for f in body["findings"]:
        _check_finding(f)
    by_type = {}
    for f in body["findings"]:
        by_type[f["type"]] = by_type.get(f["type"], 0) + 1
    for t, n in body["summary"].get("by_type", by_type).items():
        assert by_type.get(t, 0) == n, f"summary {t}"
    for dim, counts in body["breakdowns"].items():
        if isinstance(counts, dict) and "total" in counts:
            assert sum(v for k, v in counts.items() if k != "total") == counts["total"], f"breakdown {dim} sums"
    rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    keys = [(f["type"], rank[f["confidence"]], f["finding_key"]) for f in body["findings"]]
    assert keys == sorted(keys), "sorted by (type, -confidence, finding_key)"


def test_m_planted_accuracy():
    """PENDING-N exact counts; the scope facts below follow from the layout."""
    body = _noise({"window": "24h", **ASOF_Q})
    scopes = {t: [set(f["scope"]["resource_ids"]) for f in body["findings"] if f["type"] == t] for t in NOISE_TYPES}
    storms = [f for f in body["findings"] if f["type"] == "STORM"]
    assert len(storms) == 1, f"N-9 exactly one STORM, got {len(storms)}"
    assert HAND["storm_resources"] <= set(storms[0]["scope"]["resource_ids"]), "storm covers the 25 web resources"
    assert not HAND["not_storm_resources"] & set(storms[0]["scope"]["resource_ids"]), "N-9 the 19-burst is not a storm"
    assert storms[0].get("value", HAND["storm_value"]) == HAND["storm_value"], "N-9 STORM value 25"
    assert any(HAND["flapping_resources"] <= s for s in scopes["FLAPPING"])
    assert any(HAND["self_recovered_resources"] <= s for s in scopes["SELF_RECOVERED"])
    for f in body["findings"]:
        if f["type"] == "SELF_RECOVERED":
            low = f["title"].lower()
            assert "confirmed" not in low or "not confirmed" in low, "recovery reported, not confirmed, without V1-V5"
    fp = [f for f in body["findings"] if f["type"] == "FALSE_POSITIVE_CANDIDATE"]
    assert not [f for f in fp if "xa-stor-01" in f["scope"]["resource_ids"]], "0 CRITICAL in FALSE_POSITIVE_CANDIDATE"
    assert not [r for r in _flat(body) if r.startswith("xb-")], "no XB resource in XA findings"


def test_m_default_window_is_2h_and_boundaries():
    default = _noise({**ASOF_Q})
    assert default["window"]["preset"] == "2h", "N-16 operational default: last 2 hours"
    assert "xa-old-01" not in _flat(default), "180-min-old alerts are outside the 2 h default"
    upload = _noise({}, dataset="qa-ws1-upload")
    assert upload["window"]["preset"] is None, "N-16 uploaded file: the whole dataset"
    assert upload["window"].get("alerts_in_window", HAND["XA_alerts"]) == HAND["XA_alerts"]
    w15 = _noise({"window": "15m", **ASOF_Q})
    assert w15["window"]["preset"] == "15m" and _flat(w15) <= {"xa-mq-01"}, "15 min holds only RONLY-1 (inclusive edge)"
    custom = _noise({"from": "2026-05-04T10:55:00Z", "to": "2026-05-04T11:05:00Z"})
    assert custom["window"]["as_of"].startswith("2026-05-04T11:05:00"), "custom range: as_of = to"
    app = _app()
    assert app.handle("GET", "/api/noise", None, {"country": "XA", "window": "2h", "from": "x", "to": "y"})[0] == 400
    assert app.handle("GET", "/api/noise", None, {"country": "XA", "window": "7q"})[0] == 400


def test_m_capabilities_follow_the_data():
    """Owner: each module states which capabilities are available from the supplied data."""
    short, long_ = _noise({"window": "15m", **ASOF_Q}), _noise({"window": "24h", **ASOF_Q})
    for b in (short, long_):
        assert b.get("capabilities"), "capabilities list present"
        for c in b["capabilities"]:
            assert c.get("status") in {"available", "unavailable", "limited"}, c
            if c["status"] != "available":
                assert c.get("reason"), f"unavailable capability needs a reason: {c}"
    # contracts §7.2 key is `analysis` (Dev-2 uses it); Omar uses `name` (coordinator). Either, until Adam picks one.
    st = lambda b: {c.get("analysis", c.get("name")): c["status"] for c in b["capabilities"]}
    assert None not in st(short), "every capability is named"
    kb_dependent = {k for k, v in st(long_).items() if "application" in str(k).lower() or "impact" in str(k).lower()}
    assert all(st(long_)[k] != "available" for k in kb_dependent), "no KB: application/impact capabilities unavailable"


def test_m_shuffle_identical_and_country_scope():
    a = _noise({"window": "24h", **ASOF_Q})
    sh = _xa()
    random.Random(3).shuffle(sh)
    assert json.dumps(_noise({"window": "24h", **ASOF_Q}, sh), sort_keys=True) == json.dumps(a, sort_keys=True), "N-15"
    app = _app()
    assert app.handle("GET", "/api/noise", None, {"country": "XB"})[0] == 404
    assert app.handle("GET", "/api/noise", None, {})[0] in (400, 404)


def test_m_savings_assumptions_echoed():
    """N-11 (Tala, contracts §7.3): with portal data the response carries `savings`; every assumption is echoed,
    the tag is "synthetic test result", and cost is absent unless a rate is supplied (with measured minutes: S-1)."""
    pytest.importorskip("cmon.savings", reason="savings estimator is Tala's (contracts §7.3)")
    for q, has_cost in (({"window": "24h"}, False), ({"window": "24h", "cost_per_hour": "40", "currency": "XAU"}, False),
                        ({"window": "24h", "minutes_per_alert_review": "3", "cost_per_hour": "40", "currency": "XAU"}, True)):
        e = _mobile_noise("base", "T2", q).get("savings")
        assert isinstance(e, dict), "a savings estimate is present"
        assert set(e["assumptions"]) >= {"minutes_per_alert_review", "cost_per_hour", "currency", "source"}
        assert e["tag"] == "synthetic test result"
        assert ("cost_saved" in e) is has_cost, "N-11 cost only with a supplied rate and measured minutes (S-1)"
        # B-1 (ruled): duplicates inside an active CALL or protected situation are incident evidence and are
        # excluded from savings, so avoided = max(0, P - G - excluded duplicates).
        ex = e["excluded"]["duplicates"]
        assert e["alerts_avoided_review"] == max(0, e["inputs"]["problem_alerts"] - e["inputs"]["problem_groups"] - ex)
        assert ("inside active incidents" in e["formula"]) is (ex > 0), "the formula names the exclusion when it applies"


def test_m_breakdowns_additive_except_application():
    """N-4: every breakdown dimension except application sums to P, G and D; application is marked not additive."""
    pytest.importorskip("cmon.breakdown", reason="breakdowns are Tala's (contracts §7.4)")
    for v in ("base", "V-NET", "V-RECUR"):
        b = _mobile_noise(v, "T2")
        s = b["summary"]
        for kb in ("with_kb", "without_kb"):
            bk = b["breakdowns"][kb]
            assert (bk["totals"]["problem_alerts"], bk["totals"]["problem_groups"], bk["totals"]["duplicates"]) == \
                (s["problem_alerts"], s["problem_groups"], s["duplicates"])
            for dim, d in bk["dimensions"].items():
                if dim == "application":
                    assert d["additive"] is False and d["note"], "application marked not additive"
                    continue
                for k in ("problem_alerts", "problem_groups", "duplicates"):
                    assert sum(r[k] for r in d["rows"]) == bk["totals"][k], f"N-4 {v} {kb} {dim} {k}"


def test_m_finding_key_stable_across_windows():
    """N-17: the FLAPPING finding on xa-net-sw01 keeps its finding_key in 2h and 24h; finding_id differs."""
    pick = lambda b: [f for f in b["findings"] if f["type"] == "FLAPPING" and "xa-net-sw01" in f["scope"]["resource_ids"]]
    a, b = pick(_noise({"window": "2h", **ASOF_Q})), pick(_noise({"window": "24h", **ASOF_Q}))
    assert len(a) == len(b) == 1
    assert a[0]["finding_key"] == b[0]["finding_key"] and a[0]["finding_id"] != b[0]["finding_id"]


def test_m_ratios_na_when_no_problem_alerts():
    """N-10: the 15 min window holds only RONLY-1 (a recovery), so P = 0 and ratios read 'n/a'."""
    body = _noise({"window": "15m", **ASOF_Q})
    assert "n/a" in json.dumps(body["summary"]), body["summary"]


def test_m_no_write_routes():
    app = _app()
    _noise({**ASOF_Q})
    _, before = app.handle("GET", "/api/state", None, {"country": "XA"})
    for m in ("POST", "PUT", "PATCH", "DELETE"):
        assert app.handle(m, "/api/noise", {}, {"country": "XA"})[0] in (404, 405), m
    assert app.handle("GET", "/api/state", None, {"country": "XA"})[1] == before


def test_m_csv_injection_guard():
    export = pytest.importorskip("cmon.export", reason="cmon.export not on this branch yet (Tala)")
    f = {"finding_key": "k", "finding_id": "k1", "module": "noise", "type": "DUPLICATE", "country": "XA",
         "scope": {"application_ids": [], "resource_ids": ["=cmd|' /C calc'!A0"], "sources": ["+SUM(1)"],
                   "rule_ids": [], "group_ids": ["@x", "-1"]},
         "title": "=HYPERLINK(\"http://203.0.113.9\")", "evidence": [], "method": "RULE-BASED", "confidence": "LOW",
         "assessment_class": None, "recommendation": {"text": "\tx", "action_kind": "review", "automatic": False},
         "estimate": None, "window": {"preset": "2h", "from": "", "to": "", "as_of": ""}, "knowledge_basis": "NONE"}
    import csv as _csv
    import io
    rows = [r for r in _csv.reader(io.StringIO(export.csv([f]))) if r and not r[0].startswith("#")]
    for row in rows[1:]:
        for cell in row:
            assert cell[:1] not in ("=", "+", "-", "@", "\t", "\r"), f"unguarded cell {cell!r}"


def _mobile_noise(variant, snapshot="T2", query=None):
    import argparse
    from cmon.web import server as srv
    a = argparse.Namespace(dataset="mobile", country="XA", snapshot=snapshot, variant=variant, roles=None, seed=42,
                           incidents=40)
    store, other = srv.build(a)
    kw = {"portal": srv.build_portal(a, store)} if hasattr(srv, "build_portal") else {}
    status, body = srv.App(store, "mobile", country="XA", other_ids=other, **kw).handle(
        "GET", "/api/noise", None, {"country": "XA", **(query or {"window": "24h"})})
    if status == 404:
        pytest.skip("GET /api/noise not on this branch yet (Omar)")
    assert status == 200, body
    return body


@pytest.mark.parametrize("variant", ["base", "V-IMPACT-HI", "V-RECUR", "V-SILENT", "V-NET"])
@pytest.mark.parametrize("snapshot", ["T1", "T2"])
def test_m_noise_counts_reconcile_and_call_evidence_is_not_noise(variant, snapshot):
    """N-2 and N-6 on the curated scenario; a SELF_RECOVERED inside a CALL or protected situation is incident
    evidence (noise_candidate false) and is left out of noise_findings (Abd, worked example db01 in CALL XA:A1)."""
    body = _mobile_noise(variant, snapshot)
    s, fs = body["summary"], body["findings"]
    assert s["findings"] == len(fs) == sum(s["by_type"].values())
    for t in NOISE_TYPES:
        assert s["by_type"].get(t, 0) == sum(f["type"] == t for f in fs), t
    noise = [f for f in fs if f.get("noise_candidate", True)]
    assert s.get("noise_findings", len(noise)) == len(noise)
    sr = [f for f in fs if f["type"] == "SELF_RECOVERED"]
    protected = s.get("self_recovered", {}).get("within_call_or_protected", 0)
    assert sum(f.get("noise_candidate") is False for f in sr) == protected
    assert all(f["recommendation"]["automatic"] is False for f in fs)
    for f in fs:
        if f["type"] == "FALSE_POSITIVE_CANDIDATE":
            assert "CRITICAL" not in json.dumps(f["evidence"]), f"N-6 CRITICAL is never a false-positive candidate: {f['finding_key']}"
