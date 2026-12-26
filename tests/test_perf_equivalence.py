"""Performance work (O1-O4, contracts sprint-3 architecture) must not change output. A seeded synthetic
JO-heavy shift (12 countries, recoveries, heartbeats, storms) is analysed and its report_to_dict hash is
compared with the hash recorded before the optimisations (commit 6f8cce6, before O1). Synthetic data only."""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timedelta, timezone

from cmon.intelligence import analyse, report_to_dict
from cmon.models import alert_from_dict, heartbeat_from_dict

END = datetime(2026, 5, 4, 12, 0, tzinfo=timezone.utc)
TITLES = [("database", "DB connection pool exhausted", "DB connection pool OK"),
          ("server", "CPU usage above 90%", "CPU usage normal"),
          ("server", "Filesystem /var above 85%", "Filesystem /var OK"),
          ("network", "Interface Gi0/1 down", "Interface Gi0/1 up"),
          ("application", "HTTP 5xx rate high", "HTTP 5xx rate normal"),
          ("middleware", "Queue depth high", "Queue depth normal")]


def shift(n=2500, seed=11, hours=6):
    rnd = random.Random(seed)
    out, beats = [], []
    for i in range(n):
        c = "JO" if rnd.random() < 0.8 else rnd.choice(["AE", "SA", "EG", "KW", "QA", "BH", "OM", "LB", "IQ", "MA", "TN"])
        cat, prob, rec = rnd.choice(TITLES)
        res = f"{c.lower()}-{cat[:3]}-{rnd.randrange(120 if c == 'JO' else 15):03d}"
        t = END - timedelta(seconds=rnd.random() * hours * 3600)
        if i % 400 < 40:  # storms: bursts in one 4-minute span
            t = END - timedelta(hours=1, seconds=rnd.random() * 240)
        src = rnd.choice(["infra-mon", "apm", "db-mon"])
        sev = rnd.choice(["minor", "major", "warning", "critical"])
        out.append({"alert_id": f"P{i:05d}", "timestamp": t.isoformat(), "country": c, "resource_id": res,
                    "source": src, "category": cat, "severity": sev, "title": prob, "state": "PROBLEM"})
        if rnd.random() < 0.4:
            r = min(t + timedelta(minutes=rnd.randrange(1, 40)), END)
            out.append({"alert_id": f"R{i:05d}", "timestamp": r.isoformat(), "country": c, "resource_id": res,
                        "source": src, "category": cat, "severity": sev, "title": rec, "state": "OK"})
        if rnd.random() < 0.2:
            beats.append({"timestamp": (t + timedelta(minutes=rnd.randrange(0, 30))).isoformat() if
                          t + timedelta(minutes=30) <= END else t.isoformat(), "country": c, "resource_id": res,
                          "source": src, "healthy": rnd.choice([True, True, False, None])})
    return [alert_from_dict(a) for a in out], [heartbeat_from_dict(h) for h in beats]


def digest() -> str:
    alerts, beats = shift()
    reps = analyse(alerts, beats, None, {c: END for c in {a.country for a in alerts}})
    blob = json.dumps({c: report_to_dict(r) for c, r in reps.items()}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


EXPECTED = "a65d94e8760dfb3039db515fe883a34b6b662ef771b22d6f9f951e324b0184c2"


def test_optimised_analyse_output_is_byte_identical_to_before():
    assert digest() == EXPECTED


def long_series() -> tuple[list, datetime]:
    """O2: one resource over three days, a problem every 7 minutes and a recovery for most, so most groups
    and recoveries are long expired when later alerts arrive; plus recoveries with no problem at all."""
    out = []
    t0 = END - timedelta(days=3)
    for i in range(3 * 24 * 60 // 7):
        t = t0 + timedelta(minutes=7 * i)
        title = ["Filesystem /var above 85%", "Filesystem /var above 90%", "Disk latency high"][i % 3]
        out.append({"alert_id": f"L{i:05d}", "timestamp": t.isoformat(), "country": "JO", "resource_id": "jo-srv-001",
                    "source": "infra-mon", "category": "server", "severity": "major", "title": title,
                    "state": "PROBLEM"})
        if i % 4:
            out.append({"alert_id": f"M{i:05d}", "timestamp": (t + timedelta(minutes=3 + i % 5)).isoformat(),
                        "country": "JO", "resource_id": "jo-srv-001", "source": "infra-mon", "category": "server",
                        "severity": "major", "title": "Filesystem /var OK" if i % 3 < 2 else "Disk latency normal",
                        "state": "OK"})
        if i % 50 == 0:
            out.append({"alert_id": f"U{i:05d}", "timestamp": (t + timedelta(minutes=1)).isoformat(), "country": "JO",
                        "resource_id": "jo-srv-001", "source": "apm", "category": "server", "severity": "minor",
                        "title": "Queue depth normal", "state": "OK"})
    return [alert_from_dict(a) for a in out], t0 + timedelta(days=3, hours=1)


def long_series_digest() -> str:
    from cmon.grouping import group_alerts
    alerts, as_of = long_series()
    groups = [(g.group_id, g.kind, g.linked_group_id, g.link_basis, [a.alert_id for a in g.alerts])
              for g in group_alerts(alerts)]
    rep = analyse(alerts, (), None, {"JO": as_of})["JO"]
    blob = json.dumps({"groups": groups, "report": report_to_dict(rep)}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


EXPECTED_LONG = "e001f1b7966726b149f282f9c91642618995e2a86db59ac168c5523f52dcf0bb"


def test_grouping_skips_expired_groups_without_changing_groups_or_links():
    assert long_series_digest() == EXPECTED_LONG


def test_o3_windowed_route_bisects_the_index_and_matches_a_full_scan():
    """O3: the 2 h view from the time-sorted country index equals analysing a full scan of the store, the
    S2-10 outside-window rows equal those from every excluded alert, and the index follows the briefing."""
    from cmon.web.server import country_index, make_store, windowed
    from cmon.window import outside_window_recoveries, parse_window
    alerts, _ = shift(n=900, seed=3, hours=30)
    jo = [a for a in alerts if a.country == "JO"]
    store = make_store(jo)
    got = windowed(store, "JO", {"window": "2h"})
    as_of = max(a.timestamp for a in jo)
    win = parse_window({"window": "2h"}, as_of)
    kept = [a for a in reversed(jo) if win.contains(a.timestamp)]
    want = analyse(kept, (), None, {"JO": win.end}, coverage_start={"JO": win.start})["JO"]
    assert json.dumps(report_to_dict(got["report"]), sort_keys=True, default=str) == \
        json.dumps(report_to_dict(want), sort_keys=True, default=str)
    rows = outside_window_recoveries(want.groups, [a for a in jo if not win.contains(a.timestamp)], win)
    assert rows and got["window"]["recoveries_problem_outside_window"] == rows
    assert got["window"]["alerts_total"] == len(jo) and got["window"]["alerts_in_window"] == len(kept)
    idx = country_index(store, "JO")
    assert country_index(store, "JO") is idx  # cached for the next poll
    store.briefing = make_store(jo[:100]).briefing
    assert country_index(store, "JO") is not idx and len(country_index(store, "JO").alerts) <= 100


def test_d10_analyse_cache_returns_the_same_reports_only_for_an_equal_request():
    from cmon import intelligence
    from cmon.mobile_scenario import load_bundle
    b = load_bundle("T2")
    xa = [a for a in b.alerts if a.country == "XA"]
    beats = [h for h in b.heartbeats if h.country == "XA"]
    ref = {"XA": b.reference["XA"]}
    intelligence._ANALYSE_CACHE.clear()
    one = analyse(xa, beats, ref, {"XA": b.as_of["XA"]})["XA"]
    two = analyse(list(reversed(xa)), list(beats), dict(ref), {"XA": b.as_of["XA"]})["XA"]
    assert two is one  # equal request (any order): the cached report
    fresh = intelligence._analyse(xa, beats, ref, {"XA": b.as_of["XA"]})["XA"]
    assert json.dumps(report_to_dict(fresh), sort_keys=True, default=str) == \
        json.dumps(report_to_dict(one), sort_keys=True, default=str)
    assert analyse(xa[:-1], beats, ref, {"XA": b.as_of["XA"]})["XA"] is not one  # different alerts
    assert analyse(xa, beats, ref, {"XA": b.as_of["XA"] + timedelta(minutes=1)})["XA"] is not one  # different as_of
    other = load_bundle("T2").reference["XA"]
    if other is not ref["XA"]:
        assert analyse(xa, beats, {"XA": other}, {"XA": b.as_of["XA"]})["XA"] is not one  # other reference object
    assert len(intelligence._ANALYSE_CACHE) <= intelligence._ANALYSE_CACHE_SIZE


def test_d10_knowledge_view_equals_the_progressive_view_blocks():
    from cmon.mobile_scenario import load_bundle
    from cmon.progressive import knowledge_view, progressive_view
    b = load_bundle("T2")
    rep = analyse(b.alerts, b.heartbeats, b.reference, b.as_of)["XA"]
    full = progressive_view(rep, b.reference["XA"], heartbeats=b.heartbeats)
    kv = knowledge_view(rep, b.reference["XA"], heartbeats=b.heartbeats)
    assert kv == {"knowledge": full["knowledge"], "missing_knowledge": full["missing_knowledge"]}
