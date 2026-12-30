"""Configurable analysis window (Owner direction: analysis from day one; presets 15m/30m/1h/2h/24h and a
custom UTC range, always relative to an explicit as_of). Alerts are filtered before analyse()."""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta, timezone

import pytest

import cmon.web.server as srv
from cmon.intelligence import analyse, report_to_dict
from cmon.mobile_scenario import load_bundle
from cmon.progressive import progressive_view
from cmon.window import (PRESETS, AnalysisWindow, WindowError, apply_window, outside_window_recoveries,
                         parse_window)

AS_OF = datetime(2026, 3, 10, 9, 45, tzinfo=timezone.utc)


def _args(**k):
    d = dict(dataset="mobile", country="XA", snapshot="T2", variant="base", roles=None, seed=42, incidents=40)
    d.update(k)
    return argparse.Namespace(**d)


def _app(**k):
    store, others = srv.build(_args(**k))
    a = _args(**k)
    return srv.App(store, a.dataset, a.country.upper(), others), store


# --- parsing ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("preset,delta", list(PRESETS.items()))
def test_win_presets_count_back_from_explicit_as_of(preset, delta):
    w = parse_window({"window": preset}, AS_OF)
    assert (w.start, w.end, w.preset) == (AS_OF - delta, AS_OF, preset)
    assert w.to_dict()["as_of"] == "2026-03-10T09:45:00Z"


def test_win_presets_are_exactly_the_five_requested():
    assert list(PRESETS) == ["15m", "30m", "1h", "2h", "24h"]


def test_win_as_of_in_query_overrides_data_as_of():
    w = parse_window({"window": "1h", "as_of": "2026-03-10T09:30:00Z"}, AS_OF)
    assert (w.start.isoformat(), w.end.isoformat()) == ("2026-03-10T08:30:00+00:00", "2026-03-10T09:30:00+00:00")


def test_win_custom_range_is_utc_and_its_end_is_as_of():
    w = parse_window({"from": "2026-03-10T12:00:00+03:00", "to": "2026-03-10T09:20:00Z"}, AS_OF)
    assert w.preset is None and w.start == datetime(2026, 3, 10, 9, 0, tzinfo=timezone.utc)
    assert w.to_dict()["as_of"] == "2026-03-10T09:20:00Z" and w.to_dict()["kind"] == "custom"


@pytest.mark.parametrize("q", [{"window": "3h"}, {"window": "1h", "from": "2026-03-10T09:00:00Z"},
                               {"from": "2026-03-10T09:00:00Z"}, {"from": "x", "to": "2026-03-10T09:00:00Z"},
                               {"from": "2026-03-10T09:00:00", "to": "2026-03-10T09:30:00"},
                               {"from": "2026-03-10T09:30:00Z", "to": "2026-03-10T09:00:00Z"},
                               {"from": "2026-03-10T09:00:00Z", "to": "2026-03-10T09:00:00Z"}])
def test_win_invalid_parameters_are_rejected_with_a_reason(q):
    with pytest.raises(WindowError):
        parse_window(q, AS_OF)


# --- filtering before analyse() -----------------------------------------------------------------------

def _xa():
    b = load_bundle("T2", "base")
    return b, [a for a in b.alerts if a.country == "XA"]


def test_win_in_window_alerts_each_land_in_exactly_one_group_and_outside_are_excluded_and_counted():
    b, alerts = _xa()
    w = AnalysisWindow(datetime(2026, 3, 10, 9, 5, tzinfo=timezone.utc), AS_OF - timedelta(minutes=25), None)
    kept, excluded = apply_window(alerts, w)
    assert 0 < len(kept) < len(alerts) and excluded == len(alerts) - len(kept)
    rep = analyse(kept, (), {"XA": b.reference["XA"]}, {"XA": w.end}, coverage_start={"XA": w.start})["XA"]
    ids = [i for g in rep.groups for i in g.alert_ids]
    assert sorted(ids) == sorted(a.alert_id for a in kept) and len(ids) == len(set(ids))
    assert not set(ids) & {a.alert_id for a in alerts if not w.contains(a.timestamp)}


def test_win_deterministic_in_any_input_order():
    _, alerts = _xa()
    app, store = _app()
    q = {"country": "XA", "from": "2026-03-10T09:05:00Z", "to": "2026-03-10T09:20:00Z"}
    first = json.dumps(app.handle("GET", "/api/progressive", None, q)[1], sort_keys=True)
    w = parse_window(q, AS_OF)
    b = load_bundle("T2", "base")
    for seed in (1, 2, 3):
        shuffled = list(alerts)
        random.Random(seed).shuffle(shuffled)
        kept, _ = apply_window(shuffled, w)
        rep = analyse(kept, [h for h in b.heartbeats if h.country == "XA" and w.contains(h.timestamp)],
                      {"XA": b.reference["XA"]}, {"XA": w.end}, coverage_start={"XA": w.start})["XA"]
        meta = w.to_dict(len(alerts), len(kept))
        meta["as_of_source"] = "request (to)"
        meta["recoveries_problem_outside_window"] = outside_window_recoveries(
            rep.groups, [a for a in shuffled if not w.contains(a.timestamp)], w)
        view = progressive_view(rep, b.reference["XA"], heartbeats=[h for h in b.heartbeats if h.country == "XA"
                                                                    and w.contains(h.timestamp)], window=meta)
        assert json.dumps(view, sort_keys=True) == first


def test_win_two_hour_window_with_kb_still_gives_root_cause_and_correlation():
    app, _ = _app()
    code, v = app.handle("GET", "/api/progressive", None, {"country": "XA", "window": "2h"})
    assert code == 200 and v["window"]["preset"] == "2h" and v["window"]["as_of"] == "2026-03-10T09:45:00Z"
    assert v["knowledge"]["basis"] in ("FULL", "PARTIAL")
    lead = v["overview"][0]
    graph = lead["correlation_graph"]
    assert any(n["role"] == "probable_cause" for n in graph["nodes"])
    assert graph["cause_path"]["ranked"] and any(e["used"] for e in graph["edges"])


def test_win_view_echoes_window_and_counts():
    app, _ = _app()
    q = {"country": "XA", "from": "2026-03-10T09:05:00Z", "to": "2026-03-10T09:20:00Z"}
    for path in ("/api/progressive", "/api/state", "/api/situations"):
        code, body = app.handle("GET", path, None, q)
        w = body["window"]
        assert code == 200 and w["from"] == "2026-03-10T09:05:00Z" and w["to"] == "2026-03-10T09:20:00Z"
        assert w["alerts_in_window"] + w["alerts_excluded"] == w["alerts_total"] == 26 and w["alerts_excluded"] > 0


def test_win_window_with_no_alerts_returns_an_empty_view_not_an_error():
    app, _ = _app()
    code, v = app.handle("GET", "/api/progressive", None, {"country": "XA", "window": "15m"})
    assert code == 200 and v["overview"] == [] and v["window"]["alerts_in_window"] == 0


def test_win_no_window_is_byte_identical_and_windowed_reads_change_nothing():
    app, store = _app()
    before = {p: json.dumps(app.handle("GET", p, None, {"country": "XA"}), sort_keys=True)
              for p in ("/api/progressive", "/api/state", "/api/situations")}
    ledger = len(store.ledger.entries())
    app.handle("GET", "/api/state", None, {"country": "XA", "window": "30m"})
    app.handle("GET", "/api/situations", None, {"country": "XA", "window": "30m"})
    assert len(store.ledger.entries()) == ledger
    for p, text in before.items():
        assert json.dumps(app.handle("GET", p, None, {"country": "XA"}), sort_keys=True) == text
        assert "window" not in app.handle("GET", p, None, {"country": "XA"})[1]


def test_win_country_scope_and_bad_parameters():
    app, store = _app()
    assert app.handle("GET", "/api/progressive", None, {"country": "XB", "window": "2h"})[0] == 404
    assert app.handle("GET", "/api/progressive", None, {"window": "2h"})[0] == 400
    code, body = app.handle("GET", "/api/progressive", None, {"country": "XA", "window": "7m"})
    assert code == 400 and "unknown preset" in body["error"]


def test_win_raw_dataset_window_has_no_reference_and_groups_only_in_window_alerts():
    store, others = srv.build(_args(dataset="shift", country="JO"))
    app = srv.App(store, "shift", "JO", others)
    code, v = app.handle("GET", "/api/progressive", None, {"country": "JO", "window": "1h"})
    assert code == 200 and v["knowledge"]["basis"] == "NONE" and v["window"]["preset"] == "1h"
    assert v["window"]["alerts_total"] == sum(1 for a in srv.load_alerts("shift") if a.country == "JO")
    assert 0 < v["window"]["alerts_in_window"] <= v["window"]["alerts_total"]
    code, st = app.handle("GET", "/api/state", None, {"country": "JO", "window": "1h"})
    assert code == 200 and st["window"]["alerts_in_window"] == v["window"]["alerts_in_window"]


def test_win_s2_10_recovery_whose_problem_is_before_from_reads_problem_outside_window():
    app, _ = _app()
    q = {"country": "XA", "from": "2026-03-10T09:00:30Z", "to": "2026-03-10T09:45:00Z"}
    r = app.handle("GET", "/api/progressive", None, q)[1]["window"]["recoveries_problem_outside_window"]
    assert r and all(x["confirmed"] is False and "problem outside window" in x["text"] for x in r)
    full = app.handle("GET", "/api/progressive", None, {"country": "XA", "window": "2h"})[1]
    assert full["window"]["recoveries_problem_outside_window"] == []  # whole fixture in window: none


def test_win_echo_states_that_earlier_events_are_not_included():
    w = parse_window({"window": "2h"}, AS_OF).to_dict()
    assert w["note"] == "analysis window starts at 2026-03-10T07:45:00Z; earlier events are not included"


def test_win_any_length_is_accepted_no_arbitrary_limit():
    w = parse_window({"from": "2025-01-01T00:00:00Z", "to": "2026-03-10T09:00:00Z"}, AS_OF)
    assert w.start.year == 2025


def test_win_shared_apply_service_filters_alerts_and_heartbeats_and_none_is_unchanged():
    from cmon.window import apply
    b = load_bundle("T2", "base")
    a, h, echo = apply(b.alerts, b.heartbeats, None, AS_OF)
    assert (a, h, echo) == (list(b.alerts), list(b.heartbeats), None)
    a, h, echo = apply(b.alerts, b.heartbeats, {"from": "2026-03-10T09:05:00Z", "to": "2026-03-10T09:20:00Z"}, AS_OF)
    w = parse_window({"from": "2026-03-10T09:05:00Z", "to": "2026-03-10T09:20:00Z"}, AS_OF)
    assert all(w.contains(x.timestamp) for x in a + h) and echo["alerts_in_window"] == len(a)


def test_win_scenario_modes_are_declared_and_t1_t2_lose_nothing_in_the_default_2h():
    from cmon.window import OPERATIONAL, UPLOADED, default_query, scenario_mode
    assert scenario_mode("mobile", "base") == OPERATIONAL and default_query(OPERATIONAL) == {"window": "2h"}
    assert {scenario_mode(d) for d in ("shift", "demo", "synthetic")} == {UPLOADED}
    assert scenario_mode("mobile", "V-IMPACT-HI") == UPLOADED and default_query(UPLOADED) == {}
    with pytest.raises(KeyError):
        scenario_mode("uploaded-file-without-mode")
    for snap in ("T1", "T2"):
        app, _ = _app(snapshot=snap)
        for c in ("XA", "XB"):
            app, _ = _app(snapshot=snap, country=c)
            w = app.handle("GET", "/api/progressive", None, {"country": c, **default_query(OPERATIONAL)})[1]["window"]
            assert w["excluded_outside_window"] == 0, (snap, c)
