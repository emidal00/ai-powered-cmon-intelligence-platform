"""O5: bounded operational buffer (Adam, operational-vs-historical architecture R-1 to R-4) and L-2.

Operational stores load and analyse only each country's buffer (24 h max window + 24 h recovery-link horizon
+ 60 min flap window, back from its latest alert); older alerts are history, read only by a window that starts
before the buffer. Every answer must equal the one a store holding the whole dataset gives (apart from the
additive ``window.source`` / ``window.buffer`` echo). Uploaded mode is unchanged. Synthetic data only.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone

import pytest

from cmon import buffer as B
from cmon.models import alert_from_dict
from cmon.web import server as srv

T0 = datetime(2026, 3, 1, tzinfo=timezone.utc)
PAIRS = [("network", "BGP session down", "BGP session established"),
         ("server", "Memory usage high", "Memory usage normal"),
         ("application", "Health check failed", "Health check passed"),
         ("network", "Interface down", "Interface up")]


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _records(seed: int = 5, days: int = 5, countries: tuple[str, ...] = ("XA", "XB")) -> list[dict]:
    """Seeded synthetic alerts over ``days`` days; problems with a recovery a few minutes later, or none."""
    rnd = random.Random(seed)
    out, n = [], 0
    end = T0 + timedelta(days=days)
    for c in countries:
        for r in range(30 if c == "XA" else 6):  # XA dominant, XB small
            rid = f"{c.lower()}-res-{r:03d}"
            cat, down, up = PAIRS[r % len(PAIRS)]
            src = f"{cat}-mon" if r % 5 else "old-mon"
            t = T0 + timedelta(minutes=rnd.randint(0, 600))
            while t < end:
                n += 1
                out.append({"alert_id": f"{c}-{n:07d}", "timestamp": _iso(t), "country": c, "resource_id": rid,
                            "source": src, "category": cat, "severity": rnd.choice(["MAJOR", "MINOR", "CRITICAL"]),
                            "title": down, "state": "PROBLEM", "attributes": [["tool_rule_id", f"{rid}-r"]]})
                if rnd.random() < 0.6:
                    n += 1
                    out.append({**out[-1], "alert_id": f"{c}-{n:07d}",
                                "timestamp": _iso(t + timedelta(minutes=rnd.randint(2, 20))), "title": up, "state": "OK"})
                t += timedelta(minutes=rnd.randint(20, 400))
    lt = max(datetime.strptime(r["timestamp"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
             for r in out if r["country"] == "XA")
    base = {"country": "XA", "resource_id": "xa-lonely-001", "source": "db-mon", "category": "database",
            "severity": "MAJOR", "attributes": [["tool_rule_id", "xa-lonely-001-r"]]}
    # S2-10 case: a problem three days back and, on the same resource, only a recovery in the last 2 h
    out.append({**base, "alert_id": "XA-L-1", "timestamp": _iso(lt - timedelta(days=3)),
                "title": "Tablespace almost full", "state": "PROBLEM"})
    out.append({**base, "alert_id": "XA-L-2", "timestamp": _iso(lt - timedelta(minutes=30)),
                "title": "Tablespace usage normal", "state": "OK"})
    # a resource and a tool seen only in history (whole-dataset facts: total, earliest, which tools alerted)
    out.append({**base, "alert_id": "XA-H-1", "resource_id": "xa-gone-001", "source": "legacy-mon",
                "timestamp": _iso(T0 - timedelta(hours=1)), "title": "Disk usage high", "state": "PROBLEM",
                "attributes": [["tool_rule_id", "xa-gone-001-r"]]})
    rnd.shuffle(out)  # out of time order, like Nour's feed files
    return out


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    d = tmp_path_factory.mktemp("o5")
    recs = _records()
    path = d / "alerts.jsonl"
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in recs), encoding="utf-8")
    root = d / "store"
    B.ingest([path], root)
    return {"dir": d, "path": path, "alerts": [alert_from_dict(r) for r in recs], "root": root}


def _full(alerts, country="XA"):
    return srv.make_store([a for a in alerts if a.country == country], roles={"*": {country}})


def _buffered(root, country="XA", cfg=None):
    cfg = cfg or B.BufferConfig()
    return srv.buffered_store(*B.PartitionStore(root, country).operational(cfg), cfg, roles={"*": {country}})


def _in_memory(alerts, country="XA"):
    return srv.make_store(buffer=B.BufferConfig(), source=lambda: (a for a in alerts if a.country == country),
                          roles={"*": {country}})


def _strip(x):
    """The payload without the O5 echo (window.source, window.buffer), for comparison with a full store."""
    if isinstance(x, dict):
        return {k: _strip(v) for k, v in x.items() if not (k == "buffer" and isinstance(v, dict))
                and not (k == "source" and v in ("buffer", "buffer and history"))}
    if isinstance(x, list):
        return [_strip(v) for v in x]
    return x


def _get(store, path, q, dataset="feed"):
    return srv.App(store, dataset, country="XA", other_ids={}).handle("GET", path, None, {"country": "XA", **q})


def _norm(seen):
    return {r: {s: sorted(i) for s, i in by.items()} for r, by in seen.items()}


# --- the buffer itself ------------------------------------------------------------------------------------

def test_o5_config_default_horizon_is_24h_plus_link_horizon_plus_flap_window():
    cfg = B.BufferConfig()
    assert cfg.horizon == timedelta(hours=49) and cfg.to_dict()["horizon_minutes"] == 2940
    assert B.BufferConfig(max_window=timedelta(hours=2)).horizon == timedelta(hours=27)
    with pytest.raises(ValueError):
        B.BufferConfig(max_window=timedelta(0))


def test_o5_buffer_keeps_exactly_each_countrys_horizon_inclusive_and_separate(data):
    alerts, cfg = data["alerts"], B.BufferConfig()
    buf, history = B.operational(lambda: iter(alerts), cfg)
    for c in ("XA", "XB"):
        mine = [a for a in alerts if a.country == c]
        assert history.cut[c] == max(a.timestamp for a in mine) - cfg.horizon  # per country, not the global max
        want = sorted((a for a in mine if a.timestamp >= history.cut[c]), key=lambda a: (a.timestamp, a.alert_id))
        assert [a for a in buf if a.country == c] == want
        assert history.counts[c] == len(mine) - len(want) and history.first[c] == min(a.timestamp for a in mine)
    edge = [a for a in alerts if a.country == "XA"]
    t = max(a.timestamp for a in edge) - cfg.horizon  # an alert exactly at the cut stays in the buffer
    extra = alert_from_dict({"alert_id": "XA-EDGE", "timestamp": _iso(t), "country": "XA", "resource_id": "xa-edge",
                             "source": "s", "category": "server", "severity": "MINOR", "title": "Disk usage high",
                             "state": "PROBLEM"})
    assert extra in B.operational(lambda: iter(edge + [extra]), cfg)[0]


def test_o5_buffer_is_the_same_for_any_input_order(data):
    a = data["alerts"]
    one = B.operational(lambda: iter(a))[0]
    assert one == B.operational(lambda: reversed(a))[0]
    assert one == B.operational(lambda: iter(sorted(a, key=lambda x: x.alert_id)))[0]


def test_o5_file_scan_and_partition_store_cut_exactly_like_the_stream(data):
    buf, ref = B.operational(lambda: iter(data["alerts"]))
    b1, h1 = B.jsonl_operational([data["path"]])
    assert b1 == buf
    for c in ("XA", "XB"):
        mine = [a for a in buf if a.country == c]
        assert (h1.cut[c], h1.counts[c], h1.first[c]) == (ref.cut[c], ref.counts[c], ref.first[c])
        assert {k: v.alert_id for k, v in h1.first_problem[c].items()} == \
               {k: v.alert_id for k, v in ref.first_problem[c].items()}
        assert _norm(h1.seen_all(c, mine)) == _norm(ref.seen_all(c, mine))
        b2, h2 = B.PartitionStore(data["root"], c).operational()
        assert b2 == mine
        assert (h2.cut[c], h2.counts[c], h2.first[c]) == (ref.cut[c], ref.counts[c], ref.first[c])
        assert {k: v.alert_id for k, v in h2.first_problem[c].items()} == \
               {k: v.alert_id for k, v in ref.first_problem[c].items()}
        assert _norm(h2.seen_all(c, mine)) == _norm(ref.seen_all(c, mine))


def test_o5_partitions_are_per_country_and_day_and_incremental_ingest_matches_one_pass(data, tmp_path):
    root = data["root"]
    assert sorted(p.name for p in root.iterdir()) == ["XA", "XB"]
    for p in (root / "XA").glob("*.jsonl"):
        for line in p.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            assert r["country"] == "XA" and r["timestamp"][:10] == p.stem
    lines = data["path"].read_text(encoding="utf-8").splitlines(keepends=True)
    (tmp_path / "a.jsonl").write_text("".join(lines[: len(lines) // 2]), encoding="utf-8")
    (tmp_path / "b.jsonl").write_text("".join(lines[len(lines) // 2:]), encoding="utf-8")
    B.ingest([tmp_path / "a.jsonl"], tmp_path / "s")
    B.ingest([tmp_path / "b.jsonl"], tmp_path / "s")
    for c in ("XA", "XB"):
        one, two = B.PartitionStore(root, c), B.PartitionStore(tmp_path / "s", c)
        assert one.index == two.index
        (b1, h1), (b2, h2) = one.operational(), two.operational()
        assert b1 == b2 and h1.first == h2.first and h1.counts == h2.counts
        assert {k: v.alert_id for k, v in h1.first_problem[c].items()} == \
               {k: v.alert_id for k, v in h2.first_problem[c].items()}
        assert _norm(h1.seen_all(c, b1)) == _norm(h2.seen_all(c, b2))


def test_o5_partition_store_refuses_a_country_code_that_is_not_a_plain_name(tmp_path):
    with pytest.raises(ValueError):
        B.PartitionStore(tmp_path, "../XA")


def test_o5_startup_does_not_read_history_partitions(data, monkeypatch):
    part = B.PartitionStore(data["root"], "XA")
    read: list[str] = []
    real = B.PartitionStore._read
    monkeypatch.setattr(B.PartitionStore, "_read", lambda self, days: (read.extend(days), real(self, days))[1])
    buf, hist = part.operational()
    assert read and set(read) <= set(part.days[-4:])  # 49 h spans at most 4 UTC days
    assert hist.counts["XA"] > 0 and part.days[0] not in read


# --- answers equal a whole-dataset store --------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["partitions", "in-memory"])
@pytest.mark.parametrize("q", [{"window": "2h"}, {"window": "24h"}, {"window": "15m"}, {}],
                         ids=["2h", "24h", "15m", "default"])
@pytest.mark.parametrize("path", ["/api/noise", "/api/alert-gaps"])
def test_o5_operational_windows_equal_the_whole_dataset_store(data, path, q, kind):
    full = _full(data["alerts"])
    buf = _buffered(data["root"]) if kind == "partitions" else _in_memory(data["alerts"])
    a, b = _get(buf, path, q), _get(full, path, q)
    assert a[0] == b[0] == 200
    assert _strip(a[1]) == b[1]
    assert a[1]["window"]["source"] == "buffer"
    assert a[1]["window"]["alerts_total"] == b[1]["window"]["alerts_total"] == sum(
        1 for x in data["alerts"] if x.country == "XA")


def test_o5_gap_whole_dataset_facts_cover_history_without_reading_it(data, monkeypatch):
    """Dev-2's GapHistory facts (total, earliest, which tools alerted per resource) on a buffered store are the
    whole stored dataset's, as on a full store, while only the buffer is held."""
    from cmon.alert_gaps import GapHistory
    full, buf = _full(data["alerts"]), _buffered(data["root"])
    monkeypatch.setattr(type(buf.history), "alerts", lambda *a, **k: pytest.fail("history read"))
    gf, gb = srv.gap_history(full, "XA"), srv.gap_history(buf, "XA")
    assert type(gf) is GapHistory and isinstance(gb, GapHistory) and gb is srv.gap_history(buf, "XA")
    assert gb.total == gf.total and gb.earliest == gf.earliest == T0 - timedelta(hours=1)
    assert _norm(gb.seen) == _norm(gf.seen) and "legacy-mon" in gb.seen["xa-gone-001"]
    assert len(gb.alerts) < len(gf.alerts) == gf.total
    assert srv.country_index(buf, "XA").supplied() == srv.country_index(full, "XA").supplied()


def test_o5_gaps_with_a_catalogue_equal_the_whole_dataset_store(data):
    """With knowledge supplied, the tools that alerted in history still decide coverage (CONFIRMED_GAP versus
    MISSING_KNOWLEDGE) and are cited, as on a full store."""
    from cmon.alert_gaps import GapHistory, raw_alert_gaps
    from cmon.reference import reference_from_documents
    differs: list[bool] = []
    cats = {a.resource_id: a.category.value for a in data["alerts"] if a.country == "XA"}
    cats["xa-silent-001"] = "database"  # no alerts at all; its database peer xa-gone-001 alerted only in history
    approval = {"status": "APPROVED", "submitted_by": "analyst (synthetic)", "validated_by": "owner (synthetic)",
                "approved_by": "knowledge owner (synthetic)", "approved_at": "2026-02-01T09:00:00Z",
                "change_reason": "synthetic O5 test"}
    cat = {"schema": "cmon.catalogue/1", "country": "XA", "version": 1, "approval": approval,
           "data_centers": [{"dc_id": "XA-DC1", "name": "XA site (synthetic)"}],
           "applications": [{"application_id": "APP-XA-1", "name": "XA platform (synthetic)", "criticality": "TIER2",
                             "customer_facing": False, "owner_team": "XA ops (synthetic)", "oncall_ref": "oncall-xa",
                             "dictionary_id": None, "customer_impact_evidence_fields": []}],
           "business_services": [], "dependencies": [],
           "components": [{"resource_id": r, "name": r, "category": c, "role": "other", "data_center": "XA-DC1",
                           "application_ids": ["APP-XA-1"], "owner_team": "XA ops (synthetic)",
                           "oncall_ref": "oncall-xa", "monitored_by": ["db-mon" if c == "database" else "net-mon"]}
                          for r, c in sorted(cats.items())]}
    ref = reference_from_documents("XA", catalogue=cat)
    full, buf = _full(data["alerts"]), _buffered(data["root"])
    for q in ({"window": "2h"}, {"window": "24h"}):
        ia, ib = srv.country_index(buf, "XA"), srv.country_index(full, "XA")
        a = raw_alert_gaps("XA", srv.gap_history(buf, "XA"), (), ia.as_of, q, reference=ref, mode="operational",
                           sources={})
        b = raw_alert_gaps("XA", srv.gap_history(full, "XA"), (), ib.as_of, q, reference=ref, mode="operational",
                           sources={})
        assert a == b and a["summary"]["findings"] > 0
        # the variant that should change the answer: whole-dataset facts taken from the buffer alone
        naive = GapHistory("XA", ia.alerts, ia.heartbeats, presorted=True)
        differs.append(raw_alert_gaps("XA", naive, (), ia.as_of, q, reference=ref, mode="operational",
                                      sources={}) != b)
    assert all(differs)


def test_o5_a_recovery_whose_problem_is_older_than_the_buffer_still_reads_problem_outside_window(data):
    full, buf = _full(data["alerts"]), _buffered(data["root"])
    rows = _get(buf, "/api/noise", {"window": "2h"})[1]["window"]["recoveries_problem_outside_window"]
    assert any(r["resource_id"] == "xa-lonely-001" for r in rows)  # its problem is 3 days back, in history
    assert rows == _get(full, "/api/noise", {"window": "2h"})[1]["window"]["recoveries_problem_outside_window"]


@pytest.mark.parametrize("days_back", [(4, 3), (3, 1)], ids=["all-history", "straddles-the-cut"])
@pytest.mark.parametrize("path", ["/api/noise", "/api/alert-gaps"])
def test_o5_historical_windows_read_history_and_equal_the_whole_dataset_store(data, path, days_back):
    latest = max(a.timestamp for a in data["alerts"] if a.country == "XA")
    q = {"from": _iso(latest - timedelta(days=days_back[0])), "to": _iso(latest - timedelta(days=days_back[1]))}
    full, buf = _full(data["alerts"]), _buffered(data["root"])
    assert srv.is_historical(buf, "XA", q) and not srv.is_historical(full, "XA", q)
    a, b = _get(buf, path, q), _get(full, path, q)
    assert a[0] == b[0] == 200 and _strip(a[1]) == b[1]
    assert a[1]["window"]["source"] == "buffer and history" and a[1]["window"]["alerts_in_window"] > 0


def test_o5_operational_requests_never_read_history(data, monkeypatch):
    buf = _buffered(data["root"])
    monkeypatch.setattr(type(buf.history), "alerts", lambda *a, **k: pytest.fail("history read"))
    for q in ({"window": "2h"}, {"window": "24h"}, {}):
        assert not srv.is_historical(buf, "XA", q)
        for path in ("/api/noise", "/api/alert-gaps", "/api/noise.csv"):
            assert _get(buf, path, q)[0] == 200


def test_o5_historical_requests_run_in_a_child_process_and_errors_come_back(data, monkeypatch):
    if not srv._fork_available():
        pytest.skip("fork is Linux-only; elsewhere the request runs in its thread")
    import os
    assert srv.run_historical(os.getpid) != os.getpid()
    with pytest.raises(RuntimeError, match="ZeroDivisionError"):
        srv.run_historical(lambda: 1 / 0)
    buf, seen = _buffered(data["root"]), []
    real = srv.run_historical
    monkeypatch.setattr(srv, "run_historical", lambda fn, *a: seen.append(a[1]) or real(fn, *a))
    latest = max(a.timestamp for a in data["alerts"] if a.country == "XA")
    q = {"from": _iso(latest - timedelta(days=4)), "to": _iso(latest - timedelta(days=3))}
    assert _get(buf, "/api/noise", q)[0] == 200 and _get(buf, "/api/noise", {"window": "2h"})[0] == 200
    assert seen == ["/api/noise"]  # only the historical one


def test_o5_bad_windows_are_still_a_400_on_a_buffered_store(data):
    buf = _buffered(data["root"])
    assert _get(buf, "/api/noise", {"window": "3h"})[0] == 400
    assert _get(buf, "/api/alert-gaps", {"from": "2026-03-02T00:00:00Z", "to": "2026-03-01T00:00:00Z"})[0] == 400


# --- uploaded mode unchanged; CLI ---------------------------------------------------------------------------

def test_o5_uploaded_mode_is_unchanged_and_sees_the_whole_dataset(data):
    mine = [a for a in data["alerts"] if a.country == "XA"]
    up = srv.make_store(mine, roles={"*": {"XA"}})
    assert not hasattr(up, "history")
    via_source = srv.make_store(source=lambda: iter(mine), roles={"*": {"XA"}})
    assert [i.group.group_id for i in via_source.briefing.items] == [i.group.group_id for i in up.briefing.items]
    w = _get(up, "/api/noise", {}, dataset="upload")[1]["window"]
    assert w["kind"] == "full" and "source" not in w and w["alerts_in_window"] == len(mine)
    g = _get(up, "/api/alert-gaps", {}, dataset="upload")[1]
    assert g["window"]["alerts_total"] == len(mine) == srv.gap_history(up, "XA").total
    assert "source" not in g["window"]


def srv_args(**kw):
    import argparse
    base = dict(dataset="shift", country=None, snapshot="T2", variant="base", roles=None, seed=42, incidents=40,
                alerts=None, store=None, mode="uploaded", horizon_hours=24.0)
    return argparse.Namespace(**{**base, **kw})


def test_o5_cli_store_and_alerts_modes(data):
    root, path = str(data["root"]), str(data["path"])
    st, _ = srv.build(srv_args(store=root, country="xa"))
    assert hasattr(st, "history") and {i.group.country for i in st.briefing.items} == {"XA"}
    up, _ = srv.build(srv_args(alerts=[path], country="XB"))
    assert not hasattr(up, "history")
    op, _ = srv.build(srv_args(alerts=[path], country="XA", mode="operational"))
    assert [i.group.group_id for i in op.briefing.items] == [i.group.group_id for i in st.briefing.items]
    for bad in (srv_args(store=root), srv_args(alerts=[path]), srv_args(store=root, country="QQ")):
        with pytest.raises(SystemExit):
            srv.build(bad)


# --- L-2: /api/noise.csv on a raw, non-portal store ----------------------------------------------------------

def _csv_rows(text):
    return [line for line in text.splitlines() if line and not line.startswith("#")]


@pytest.mark.parametrize("kind", ["buffered", "uploaded"])
def test_l2_noise_csv_is_served_on_a_raw_store_and_matches_the_noise_findings(data, kind):
    store = _buffered(data["root"]) if kind == "buffered" else _full(data["alerts"])
    ds = "feed" if kind == "buffered" else "upload"
    q = {"window": "24h"}
    code, body = _get(store, "/api/noise.csv", q, ds)
    assert code == 200 and body["_filename"] == "cmon-noise-XA.csv"
    findings = _get(store, "/api/noise", q, ds)[1]["findings"]
    assert len(_csv_rows(body["_csv"])) == 1 + len(findings) > 1  # header + one row per finding
    assert body["_csv"].startswith("#") and "XA" in body["_csv"].splitlines()[0]


def test_l2_noise_csv_filters_are_honoured_and_stated_on_a_raw_store(data):
    store = _buffered(data["root"])
    q = {"window": "24h"}
    all_rows = _csv_rows(_get(store, "/api/noise.csv", q)[1]["_csv"])
    payload = _get(store, "/api/noise", q)[1]
    src = sorted({s for f in payload["findings"] for s in (f.get("scope") or {}).get("sources") or []})[0]
    body = _get(store, "/api/noise.csv", {**q, "source": src})[1]["_csv"]
    want = [f for f in payload["findings"] if src in ((f.get("scope") or {}).get("sources") or [])]
    assert len(_csv_rows(body)) == 1 + len(want) and f"source={src}" in body
    assert len(_csv_rows(_get(store, "/api/noise.csv", {**q, "severity": "NO-SUCH"})[1]["_csv"])) == 1
    assert 1 < len(_csv_rows(_get(store, "/api/noise.csv", {**q, "severity": "MAJOR"})[1]["_csv"])) <= len(all_rows)
    assert _get(store, "/api/noise.csv", {**q, "colour": "red"})[0] == 400
    assert _get(store, "/api/noise.csv", {"window": "3h"})[0] == 400


def test_l2_noise_csv_on_a_raw_store_stays_country_scoped(data):
    store = _buffered(data["root"])
    app = srv.App(store, "feed", country="XA", other_ids={})
    assert app.handle("GET", "/api/noise.csv", None, {"country": "XB", "window": "2h"})[0] == 404
    assert app.handle("GET", "/api/noise.csv", None, {"window": "2h"})[0] == 400
    assert app.handle("POST", "/api/noise.csv", {}, {"country": "XA"})[0] == 405
    unscoped = srv.App(srv.make_store(data["alerts"]), "upload", country=None, other_ids={})
    assert unscoped.handle("GET", "/api/noise.csv", None, {"country": "XA"})[0] == 404
