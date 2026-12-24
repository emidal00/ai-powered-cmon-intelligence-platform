"""Analysis window (Owner direction 2026-12-23: 15m, 30m, 1h, 2h, 24h and custom ranges; no history prerequisite).
Nour (QA). Prepared before Omar's implementation: the oracle below is independent of his code; bind `_run` to his
API when it lands (the whole module skips until then).

Checks per window, on mobile T2 (XA, XB) and on a seeded layered dataset where every preset holds a different set:
  W-1 every in-window alert ID is in exactly one group; no out-of-window alert is in any group;
  W-2 out-of-window alerts are counted (in + out = supplied);
  W-3 deterministic: shuffled input gives byte-identical output;
  W-4 output is identical exactly when the in-window alert sets are identical (T2: 1h = 2h = 24h is correct);
  W-5 country separation and CRITICAL -> CALL hold inside every window;
  W-6 an empty window (T2 15m) gives zero groups and counts every alert as out of window, without error.
Boundary: inclusive [from, to], contracts §3.6.
Synthetic data only; no network.
"""
from __future__ import annotations

import dataclasses
import json
import random
from datetime import datetime, timedelta

import pytest

from cmon.mobile_scenario import load_bundle
from cmon.synthetic import generate_dataset

PRESETS = {"15m": timedelta(minutes=15), "30m": timedelta(minutes=30), "1h": timedelta(hours=1),
           "2h": timedelta(hours=2), "24h": timedelta(hours=24)}
BOUNDARY = "[start, end]"  # both ends inclusive (contracts §3.6)


def _run(alerts, heartbeats, reference, as_of, start, end) -> dict:
    """Bound to Omar's shared window filter (contracts §7.3 cmon.window.apply), then analyse() per country."""
    window = pytest.importorskip("cmon.window", reason="analysis window not on this branch yet (Omar)")
    from cmon.intelligence import analyse, report_to_dict
    win = window.AnalysisWindow(start, end, None)
    out = {}
    for c in sorted({a.country for a in alerts}):
        mine = [a for a in alerts if a.country == c]
        beats = [h for h in heartbeats if getattr(h, "country", c) == c]
        kept, kept_beats, echo = window.apply(mine, beats, win, end)
        assert echo["alerts_in_window"] + echo["alerts_excluded"] == len(mine), "W-2 echo adds up"
        if not kept:
            out[c] = {"group_alert_ids": [], "groups": [], "in_window": 0, "out_of_window": len(mine), "json": "{}"}
            continue
        d = report_to_dict(analyse(kept, kept_beats, reference=reference, as_of={c: end})[c])
        out[c] = {"group_alert_ids": [g["alert_ids"] for g in d["groups"]], "groups": d["groups"],
                  "in_window": echo["alerts_in_window"], "out_of_window": echo["alerts_excluded"],
                  "json": json.dumps(d, sort_keys=True)}
    return out


def in_window(alerts, start: datetime, end: datetime):
    return {a.alert_id for a in alerts if start <= a.timestamp <= end}


# ---- datasets ---------------------------------------------------------------------------------------------
def _t2():
    b = load_bundle("T2")
    return b.alerts, b.heartbeats, b.reference, b.as_of


LAYER_AGES = (timedelta(minutes=5), timedelta(minutes=20), timedelta(minutes=45), timedelta(minutes=90),
              timedelta(hours=10), timedelta(hours=30))


def _layered(seed=11):
    """Six copies of a small seeded dataset, each ending at a different age before as_of: every preset differs."""
    base = list(generate_dataset(incidents=6, seed=seed).alerts)
    last = max(a.timestamp for a in base)
    as_of = last + timedelta(hours=40)
    out = []
    for i, age in enumerate(LAYER_AGES):
        shift = (as_of - age) - last
        out += [dataclasses.replace(a, alert_id=f"L{i}-{a.alert_id}", timestamp=a.timestamp + shift) for a in base]
    return out, (), None, {c: as_of for c in {a.country for a in out}}


def _cases():
    out = [("T2", name, None) for name in PRESETS]
    out += [("T2", "custom-09:00-09:20", ("2026-03-10T09:00:00+00:00", "2026-03-10T09:20:00+00:00")),
            ("T2", "custom-09:20-09:25", ("2026-03-10T09:20:00+00:00", "2026-03-10T09:25:00+00:00")),
            ("T2", "custom-whole-day", ("2026-03-10T00:00:00+00:00", "2026-03-10T23:59:59+00:00"))]
    out += [("layered", name, None) for name in PRESETS]
    return out


def _load(ds):
    return _t2() if ds == "T2" else _layered()


def _bounds(as_of, preset, custom):
    if custom:
        return datetime.fromisoformat(custom[0]), datetime.fromisoformat(custom[1])
    return as_of - PRESETS[preset], as_of


# ---- tests --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ds,preset,custom", _cases(), ids=lambda x: str(x))
def test_w1_w2_w5_w6_window_contents(ds, preset, custom):
    alerts, hb, ref, as_of = _load(ds)
    for c in sorted({a.country for a in alerts}):
        mine = [a for a in alerts if a.country == c]
        start, end = _bounds(as_of[c], preset, custom)
        want = in_window(mine, start, end)
        res = _run(alerts, hb, ref, as_of, start, end).get(c)
        if not want:
            assert res is None or (not res["group_alert_ids"] and res["in_window"] == 0
                                   and res["out_of_window"] == len(mine)), f"W-6 {c} {preset}"
            continue
        got = [i for g in res["group_alert_ids"] for i in g]
        assert len(got) == len(set(got)), f"W-1 {c} {preset}: an alert in two groups"
        assert set(got) == want, f"W-1 {c} {preset}: missing {sorted(want - set(got))[:5]}, extra {sorted(set(got) - want)[:5]}"
        assert res["in_window"] == len(want) and res["out_of_window"] == len(mine) - len(want), f"W-2 {c} {preset}"
        assert all(g["country"] == c for g in res["groups"]), "W-5 country separation"
        assert all(g["recommendation"] == "call_administrator" for g in res["groups"]
                   if g["kind"] == "problem" and g["max_severity"] == "critical"), "W-5 CRITICAL -> CALL"


@pytest.mark.parametrize("ds", ["T2", "layered"])
def test_w3_deterministic_under_shuffle(ds):
    alerts, hb, ref, as_of = _load(ds)
    shuffled = list(alerts)
    random.Random(5).shuffle(shuffled)
    for preset in PRESETS:
        c0 = sorted(as_of)[0]
        start, end = _bounds(as_of[c0], preset, None)
        a = _run(alerts, hb, ref, as_of, start, end)
        b = _run(shuffled, hb, ref, as_of, start, end)
        assert {c: r["json"] for c, r in a.items()} == {c: r["json"] for c, r in b.items()}, f"W-3 {preset}"


@pytest.mark.parametrize("ds", ["T2", "layered"])
def test_w4_output_identical_exactly_when_window_contents_identical(ds):
    alerts, hb, ref, as_of = _load(ds)
    c0 = sorted(as_of)[0]
    seen = {}
    for preset in PRESETS:
        start, end = _bounds(as_of[c0], preset, None)
        key = frozenset(in_window(alerts, start, end))
        out = json.dumps({c: r["json"] for c, r in _run(alerts, hb, ref, as_of, start, end).items()}, sort_keys=True)
        seen.setdefault(key, set()).add(out)
    assert all(len(v) == 1 for v in seen.values()), "W-4 same in-window alerts must give identical output"
    outs = [next(iter(v)) for v in seen.values()]
    assert len(outs) == len(set(outs)), "W-4 different in-window alerts must give different output"
    if ds == "layered":
        assert len(seen) == len(PRESETS), "the layered dataset gives every preset a different alert set"


def test_layered_dataset_oracle_is_discriminating():
    """Runs now (no Omar code): the oracle puts a different, growing alert set in every preset."""
    alerts, _, _, as_of = _layered()
    c0 = sorted(as_of)[0]
    sizes = [len(in_window(alerts, as_of[c0] - d, as_of[c0])) for d in PRESETS.values()]
    assert sizes == sorted(sizes) and len(set(sizes)) == len(sizes) and sizes[-1] < len(alerts), sizes
