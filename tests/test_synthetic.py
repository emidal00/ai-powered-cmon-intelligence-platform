import json
import subprocess
import sys

from cmon.grouping import group_alerts
from cmon.synthetic import generate_dataset


def test_same_seed_gives_same_alerts():
    assert generate_dataset(30, seed=7).alerts == generate_dataset(30, seed=7).alerts


def test_different_seed_gives_different_alerts():
    assert generate_dataset(30, seed=7).alerts != generate_dataset(30, seed=8).alerts


def test_dataset_has_duplicates_multiple_sources_and_three_plus_countries():
    ds = generate_dataset(40, seed=3)
    assert len({a.country for a in ds.alerts}) >= 3
    assert len(ds.alerts) > len(ds.expected_groups)  # duplicates exist
    multi = [g for g in ds.expected_groups if len(g) > 1]
    by_id = {a.alert_id: a for a in ds.alerts}
    assert any(len({by_id[i].source for i in g}) > 1 for g in multi)
    assert any(len({by_id[i].title for i in g}) > 1 for g in multi)  # reworded


def test_grouping_recovers_generated_ground_truth():
    for seed in range(10):
        ds = generate_dataset(50, seed=seed)
        got = sorted(tuple(sorted(g.alert_ids)) for g in group_alerts(ds.alerts))
        assert got == sorted(tuple(sorted(g)) for g in ds.expected_groups), f"seed {seed}"


def test_generator_cli_prints_json():
    out = subprocess.run([sys.executable, "-m", "cmon.synthetic", "--incidents", "3", "--seed", "1"],
                         capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    assert data and {"alert_id", "country", "resource_id", "category"} <= set(data[0])


def test_duplicates_mostly_share_severity_and_escalation_is_a_minority():
    from cmon.briefing import Recommendation, build_briefing
    ds = generate_dataset(300, seed=0)
    by_id = {a.alert_id: a for a in ds.alerts}
    multi = [g for g in ds.expected_groups if len(g) > 1]  # single alerts always "share" a severity
    spreads = [max(by_id[i].severity for i in g) - min(by_id[i].severity for i in g) for g in multi]
    # each alert keeps the incident severity 80% of the time, so most multi-alert groups agree
    assert max(spreads) <= 2 and sum(s == 0 for s in spreads) / len(spreads) > 0.5
    b = build_briefing(group_alerts(ds.alerts))
    share = b.count(Recommendation.CALL_ADMINISTRATOR) / len(b.items)
    assert 0.15 < share < 0.5


def test_related_incidents_are_separate_groups_and_flagged_to_each_other():
    from cmon.briefing import build_briefing
    for seed in range(5):
        ds = generate_dataset(120, seed=seed, related_ratio=0.4)
        groups = group_alerts(ds.alerts)
        assert sorted(tuple(sorted(g.alert_ids)) for g in groups) == \
            sorted(tuple(sorted(g)) for g in ds.expected_groups)
        items = {i.group.group_id: i for i in build_briefing(groups).items}
        linked = [i for i in items.values() if i.related_group_ids]
        assert linked, f"seed {seed}"
        for i in linked:
            for other in i.related_group_ids:
                assert items[other].group.country == i.group.country
                assert i.group.group_id in items[other].related_group_ids


def test_related_ratio_zero_adds_no_siblings():
    # related_ratio=0 is the default and draws no extra random numbers, so it adds nothing.
    # (Output for a given seed did change once, when severities became per-incident.)
    assert generate_dataset(30, seed=7).alerts == generate_dataset(30, seed=7, related_ratio=0.0).alerts
    assert len(generate_dataset(30, seed=7).expected_groups) == 30


# W5g step 6 (sprint-plan 9.10.4): planted recurrence history for PI-2 accuracy.


def test_w5g_planted_history_is_seeded_and_reproducible():
    from cmon.synthetic import generate_planted_history
    a, b = generate_planted_history(14, seed=3), generate_planted_history(14, seed=3)
    assert a.alerts == b.alerts and a.episodes == b.episodes
    assert generate_planted_history(14, seed=4).alerts != a.alerts


def test_w5g_planted_episodes_become_one_lifecycle_episode_each():
    import collections
    from cmon.intelligence import analyse
    from cmon.synthetic import generate_planted_history
    h = generate_planted_history(14, seed=7)
    rep = analyse(h.alerts, [], None, {"JO": h.end})["JO"]
    got = collections.Counter(e.resource_id for e in rep.episodes)
    assert got == {k.resource_id: len(v) for k, v in h.episodes.items() if v}
    assert all(e.first_problem_at in h.episodes[next(k for k in h.keys if k.resource_id == e.resource_id)]
               for e in rep.episodes)


def test_w5g_planted_rates_are_recovered_over_a_long_history():
    from cmon.synthetic import generate_planted_history
    h = generate_planted_history(400, seed=11)
    for k, starts in h.episodes.items():
        est = len(starts) / 400
        assert abs(est - k.rate_per_day) <= 0.25 * k.rate_per_day + 0.03, (k, est)


def test_w5g_planted_recurs_within_reads_the_true_starts():
    from datetime import timedelta
    from cmon.synthetic import generate_planted_history
    h = generate_planted_history(14, seed=7)
    k = max(h.keys, key=lambda k: k.rate_per_day)
    t = h.episodes[k][1]
    assert h.recurs_within(k, t - timedelta(minutes=1), timedelta(hours=1))
    assert not h.recurs_within(k, t, timedelta(seconds=0))  # (t, t] is empty


def test_w5g_planted_history_validates_and_cli_prints_json():
    import pytest
    from cmon.synthetic import PlantedKey, generate_planted_history
    from cmon.models import Category
    with pytest.raises(ValueError):
        generate_planted_history(0)
    with pytest.raises(ValueError):
        generate_planted_history(7, keys=(PlantedKey("JO", "jo-db01", Category.DATABASE, "conn_pool", 0),))
    out = subprocess.run([sys.executable, "-m", "cmon.synthetic", "--planted-days", "8", "--seed", "1"],
                         capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    assert data and all(a["alert_id"].startswith("PLT-") for a in data)


# --- Noise baseline P2-1: seeded noise options -------------------------------------------------------

import hashlib
from datetime import timedelta

import pytest

from cmon.intelligence import analyse, report_to_dict
from cmon.models import alerts_to_json
from cmon.reference import reference_from_documents
from cmon.synthetic import NOISE_KINDS, generate_noise_dataset, generate_planted_history

# sha256 of alerts_to_json(...) computed from the module before P2-1 (commit 3b731f0).
PRE_P2_1_DIGESTS = {
    "default": "e59577a718e0a90ff54fa5782731d340a338c8643a9cca2aa0e3e59ace5cdfb9",
    "related": "e3047db3395b5de0fed1c7956fb8d86fd7830721a87f8a0991ba97df3b134e6b",
    "planted": "10f3a461c8ee3d37ecda4721efc78ec9e6582aeb410e36cdaf30a20980ad0243",
}


def _digest(alerts) -> str:
    return hashlib.sha256(alerts_to_json(alerts).encode()).hexdigest()


def test_p2_1_existing_generator_output_is_byte_identical_to_before_noise_options():
    assert _digest(generate_dataset().alerts) == PRE_P2_1_DIGESTS["default"]
    assert _digest(generate_dataset(60, 1, related_ratio=0.3).alerts) == PRE_P2_1_DIGESTS["related"]
    assert _digest(generate_planted_history(14, 7).alerts) == PRE_P2_1_DIGESTS["planted"]


def test_p2_1_noise_dataset_is_seeded_and_reproducible():
    a, b = generate_noise_dataset(3, seed=7), generate_noise_dataset(3, seed=7)
    assert a.alerts == b.alerts and a.cases == b.cases
    assert generate_noise_dataset(3, seed=8).alerts != a.alerts


def test_p2_1_noise_dataset_declares_every_alert_in_exactly_one_case_and_kind_country():
    ds = generate_noise_dataset(2, seed=3, countries=("JO", "IQ", "SA"))
    ids = [i for c in ds.cases for i in c.alert_ids]
    assert sorted(ids) == sorted(a.alert_id for a in ds.alerts) and len(ids) == len(set(ids))
    by_id = {a.alert_id: a for a in ds.alerts}
    assert all({by_id[i].country for i in c.alert_ids} == {c.country} for c in ds.cases)
    assert {(c.kind, c.country) for c in ds.cases} == {(k, n) for k in NOISE_KINDS for n in ("JO", "IQ", "SA")}
    assert all(sum(1 for c in ds.cases if c.kind == k and c.country == "JO") == 2 for k in NOISE_KINDS)


def test_p2_1_noise_options_are_selectable_and_invalid_options_are_rejected():
    ds = generate_noise_dataset(2, seed=1, kinds=("flapping",))
    assert {c.kind for c in ds.cases} == {"flapping"}
    for bad in ({"kinds": ("storm",)}, {"cases_per_kind": -1}, {"max_duplicates": 0}, {"countries": ()}):
        with pytest.raises(ValueError):
            generate_noise_dataset(**bad)


def _run(ds, topology=None):
    countries = sorted({c.country for c in ds.cases})
    ref = None if topology is None else {
        c: reference_from_documents(c, catalogue=ds.catalogue_document(c, topology=topology)) for c in countries}
    as_of = {c: ds.end + timedelta(minutes=1) for c in countries}
    return {c: report_to_dict(r) for c, r in analyse(ds.alerts, [], ref, as_of).items()}


@pytest.mark.parametrize("seed", [1, 7, 42])
def test_p2_1_engine_recovers_planted_groups_and_episodes_at_every_knowledge_level(seed):
    ds = generate_noise_dataset(2, seed=seed)
    truth = sorted(tuple(sorted(g)) for g in ds.expected_groups)
    for topology in (None, False, True):
        d = _run(ds, topology)
        got = sorted(tuple(sorted(g["alert_ids"])) for r in d.values() for g in r["groups"] if g["kind"] != "recovery")
        assert got == truth, topology
        assert sum(len(r["episodes"]) for r in d.values()) == sum(c.episodes for c in ds.cases)


def test_p2_1_planted_noise_is_measured_by_kind():
    ds = generate_noise_dataset(2, seed=5)
    d = _run(ds)
    eps = {e["episode_id"]: e for r in d.values() for e in r["episodes"]}
    gid = {i: g["group_id"] for r in d.values() for g in r["groups"] for i in g["alert_ids"]}
    ep_of = {g: e["episode_id"] for e in eps.values() for g in e["problem_group_ids"]}
    for c in ds.cases:
        case_eps = {ep_of[gid[i]] for g in c.problem_groups for i in g}
        assert len(case_eps) == c.episodes, c.case_id
        if c.kind == "duplicate":  # several alerts, one group, closed by its OK alert
            assert len({gid[i] for i in c.problem_groups[0]}) == 1
        if c.kind == "flapping":  # one episode, one group per problem run
            assert len({gid[i] for g in c.problem_groups for i in g}) == c.cycles
        if c.kind == "repetitive":  # beyond the 30-minute episode gap: one episode per repeat
            assert all(not eps[x]["flapping"] for x in case_eps)


def test_p2_1_flapping_case_is_flapping_at_its_last_recovery_and_not_61_minutes_later():
    ds = generate_noise_dataset(1, seed=11, countries=("JO",), kinds=("flapping",))
    (c,) = ds.cases
    assert c.cycles >= 3
    for delay, expected in ((timedelta(minutes=1), True), (timedelta(minutes=61), False)):
        (r,) = analyse(ds.alerts, [], None, {"JO": c.last_recovery + delay}).values()
        (e,) = report_to_dict(r)["episodes"]
        assert e["flapping"] is expected, delay


def test_p2_1_cascade_forms_one_situation_only_with_topology_variant_without_edges_does_not():
    ds = generate_noise_dataset(2, seed=9, kinds=("cascade",))
    for topology, expected in ((None, 3), (False, 3), (True, 1)):
        d = _run(ds, topology)
        for c in ds.cases:
            sits = {s["situation_key"] for s in d[c.country]["situations"]
                    for i in c.alert_ids if i in s["snapshot"]["alert_ids"]}
            assert len(sits) == expected, (c.case_id, topology)


def test_p2_1_cli_prints_noise_dataset_json():
    out = subprocess.run([sys.executable, "-m", "cmon.synthetic", "--noise-cases", "1", "--seed", "4"],
                         capture_output=True, text=True, check=True).stdout
    assert len(json.loads(out)) == len(generate_noise_dataset(1, seed=4).alerts)
