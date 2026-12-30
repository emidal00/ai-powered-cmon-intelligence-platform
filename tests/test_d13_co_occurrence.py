"""D-13: progressive.co_occurrence in one pass, skipping same-situation pairs inside the sweep. The rows, their
order and their bytes must equal the version before D-13 (kept here as the reference). Synthetic data only."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone

import pytest

from cmon import progressive as P
from cmon.intelligence import analyse
from cmon.models import alert_from_dict
from cmon.window import SCENARIO_MODES


def naive_co_occurrence(report, reference):
    """progressive.co_occurrence as of 142e069 (every sweep pair listed, then filtered)."""
    cfg = report.correlation_config
    window = getattr(cfg, "correlation_window", None) or timedelta(minutes=10)
    min_sev = getattr(cfg, "min_severity", None)
    hops = getattr(cfg, "max_hops", 2)
    cat = getattr(reference, "catalogue", None)
    sit_of = {g: a.situation.situation_key for a in report.assessments for g in a.situation.group_ids}
    problem = sorted((g for g in report.groups if not g.is_recovery and g.group_id in sit_of
                      and (min_sev is None or max(x.severity for x in g.alerts) >= min_sev)),
                     key=lambda g: g.group_id)
    span = {g.group_id: (min(x.timestamp for x in g.alerts), max(x.timestamp for x in g.alerts)) for g in problem}
    mins = int(window.total_seconds() // 60)
    out = []
    by_start = sorted(problem, key=lambda g: (span[g.group_id][0], g.group_id))
    pairs = []
    for i, gx in enumerate(by_start):
        x0, x1 = span[gx.group_id]
        for gy in by_start[i + 1:]:
            if span[gy.group_id][0] - window > x1:
                break
            pairs.append((gx, gy) if gx.group_id < gy.group_id else (gy, gx))
    for ga, gb in pairs:
        if sit_of[ga.group_id] == sit_of[gb.group_id]:
            continue
        (a0, a1), (b0, b1) = span[ga.group_id], span[gb.group_id]
        if a0 - window > b1 or b0 - window > a1:
            continue
        off = sorted({r for r in (ga.resource_id, gb.resource_id) if not P._mapped(reference, r)})
        row = {"group_ids": [ga.group_id, gb.group_id],
               "resource_ids": sorted({ga.resource_id, gb.resource_id}),
               "situation_keys": [sit_of[ga.group_id], sit_of[gb.group_id]],
               "first": min(a0, b0).isoformat(), "last": max(a1, b1).isoformat(),
               "window_s": int(window.total_seconds()), "linked": False, "label": "OBSERVED",
               "method": P.RULE_BASED, "confidence": "LOW"}
        if off:
            row.update(catalogued=False, reason=f"unmapped: {', '.join(off)}", title=P.CO_OCCURRENCE_TITLE,
                       text=f"Occurred within {mins} min; no documented dependency; not linked")
        else:
            linked = cat.path(ga.resource_id, gb.resource_id, hops) is not None or \
                cat.path(gb.resource_id, ga.resource_id, hops) is not None
            if ga.resource_id == gb.resource_id or linked:
                reason = f"dependency path within {hops} hops exists ({cat.ref}); not joined by L1-L3"
            else:
                reason = f"catalogued, no dependency path within {hops} hops ({cat.ref})"
            row.update(catalogued=True, reason=reason, title=P.CO_OCCURRENCE_TITLE_CATALOGUED,
                       text=f"Occurred within {mins} min; {reason}; not linked")
        out.append(row)
    return sorted(out, key=lambda r: (r["first"], r["group_ids"]))


def _same(report, reference):
    new, old = P.co_occurrence(report, reference), naive_co_occurrence(report, reference)
    assert json.dumps(new).encode() == json.dumps(old).encode()  # rows, order and bytes
    return new


MOBILE = sorted({("T1", "base"), ("T2", "base")} | {("T2", v) for (d, v) in SCENARIO_MODES if d == "mobile"})


@pytest.mark.parametrize("snapshot,variant", MOBILE)
def test_d13_co_occurrence_equals_the_naive_version_on_every_mobile_scenario(snapshot, variant):
    from cmon.mobile_scenario import load_bundle
    b = load_bundle(snapshot, variant)
    reports = analyse(b.alerts, b.heartbeats, reference=b.reference, as_of=b.as_of,
                      coverage_start=getattr(b, "coverage_start", None))
    for c, r in reports.items():
        _same(r, (b.reference or {}).get(c))


def test_d13_co_occurrence_equals_the_naive_version_on_a_storm_with_several_situations():
    rnd = random.Random(13)
    t0 = datetime(2026, 3, 1, 10, tzinfo=timezone.utc)
    titles = [("network", "Interface down"), ("network", "Packet loss high"), ("database", "Tablespace almost full"),
              ("application", "Health check failed"), ("server", "Disk usage high")]
    alerts = []
    for i in range(500):
        cat, title = rnd.choice(titles)
        alerts.append(alert_from_dict({"alert_id": f"XA-D{i:04d}", "country": "XA",
                                       "timestamp": (t0 + timedelta(seconds=rnd.randint(0, 3600))).isoformat(),
                                       "resource_id": f"xa-{cat[:3]}-{rnd.randint(0, 60):03d}", "source": "mon",
                                       "category": cat, "severity": rnd.choice(["MAJOR", "CRITICAL"]),
                                       "title": title, "state": "PROBLEM"}))
    r = analyse(alerts, [], None, None)["XA"]
    rows = _same(r, None)
    assert len(rows) > 500 and len({tuple(x["situation_keys"]) for x in rows}) > 50
    assert all(x["situation_keys"][0] != x["situation_keys"][1] for x in rows)


# --- D-13 cap (coordinator ruling): first N rows byte-identical, exact total, never the full list -------------

def _storm_report(n=500, seed=13):
    rnd = random.Random(seed)
    t0 = datetime(2026, 3, 1, 10, tzinfo=timezone.utc)
    titles = [("network", "Interface down"), ("network", "Packet loss high"), ("database", "Tablespace almost full"),
              ("application", "Health check failed"), ("server", "Disk usage high")]
    alerts = []
    for i in range(n):
        cat, title = rnd.choice(titles)
        alerts.append(alert_from_dict({"alert_id": f"XA-C{i:04d}", "country": "XA",
                                       "timestamp": (t0 + timedelta(seconds=rnd.randint(0, 3600) // 30 * 30)).isoformat(),
                                       "resource_id": f"xa-{cat[:3]}-{rnd.randint(0, 60):03d}", "source": "mon",
                                       "category": cat, "severity": rnd.choice(["MAJOR", "CRITICAL"]),
                                       "title": title, "state": "PROBLEM"}))
    return analyse(alerts, [], None, None)["XA"]


@pytest.mark.parametrize("limit", [0, 1, 7, 50, 500, 10 ** 6])
def test_d13_capped_rows_are_the_first_rows_of_the_full_list_and_the_total_is_exact(limit):
    r = _storm_report()  # starts on 30 s steps, so many groups share a start time (blocks)
    full = naive_co_occurrence(r, None)
    rows, total = P.co_occurrence_view(r, None, limit)
    assert total == len(full) > 500
    assert json.dumps(rows).encode() == json.dumps(full[:limit]).encode()


def test_d13_the_view_states_total_truncation_and_note_and_mobile_stays_complete():
    r = _storm_report()
    v = P.progressive_view(r, None, co_occurrence_limit=100)
    assert len(v["co_occurrence"]) == 100 and v["co_occurrence_truncated"] is True
    assert v["co_occurrence_note"] == (f"showing the first 100 of {v['co_occurrence_total']} co-occurring pairs; "
                                       f"supporting context only, not evidence")
    assert P.progressive_view(r, None)["co_occurrence_total"] == v["co_occurrence_total"]
    assert P.CO_OCCURRENCE_LIMIT == 500
    from cmon.mobile_scenario import load_bundle
    b = load_bundle("T2", "base")
    reports = analyse(b.alerts, b.heartbeats, reference=b.reference, as_of=b.as_of,
                      coverage_start=getattr(b, "coverage_start", None))
    for c, rep in reports.items():
        mv = P.progressive_view(rep, (b.reference or {}).get(c))
        assert mv["co_occurrence"] == naive_co_occurrence(rep, (b.reference or {}).get(c))
        assert mv["co_occurrence_truncated"] is False and mv["co_occurrence_total"] == len(mv["co_occurrence"])


def test_d13_rows_past_the_cap_are_never_built():
    import tracemalloc
    r = _storm_report(900)

    def peak(fn):
        tracemalloc.start()
        res = fn()
        top = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        return res, top
    (rows, total), capped = peak(lambda: P.co_occurrence_view(r, None, 20))
    full, whole = peak(lambda: P.co_occurrence_view(r, None, None))
    assert len(rows) == 20 and total == full[1] == len(full[0]) > 2000
    assert capped * 10 < whole  # the capped call holds a few rows, not the list
