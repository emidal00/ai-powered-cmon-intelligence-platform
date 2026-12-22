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
