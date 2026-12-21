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
