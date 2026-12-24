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
