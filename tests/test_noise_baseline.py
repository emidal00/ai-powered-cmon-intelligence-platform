"""Noise baseline P2-2: the Phase 1 baseline invariants and hand-case counts as regression tests.

Runs ``docs/next-phase/noise-baseline/run_baseline.py`` over its committed synthetic datasets
(gen-s1..s3, hand, hand-t1040) at the three knowledge levels and pins what ``baseline.md``
reports. A change to grouping, episodes or correlation that moves these numbers must be a
deliberate one: update ``baseline.md`` and this file together.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

BASELINE_DIR = Path(__file__).resolve().parents[1] / "docs" / "next-phase" / "noise-baseline"
LEVELS = ("none", "partial", "full")


@pytest.fixture(scope="module")
def baseline():
    spec = importlib.util.spec_from_file_location("noise_run_baseline", BASELINE_DIR / "run_baseline.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    names = sorted(p.name for p in mod.DATASETS.iterdir() if p.is_dir())
    return {(n, lvl): mod.measure(n, lvl) for n in names for lvl in LEVELS}


def test_p2_2_all_five_datasets_are_measured_at_three_levels(baseline):
    assert sorted({n for n, _ in baseline}) == ["gen-s1", "gen-s2", "gen-s3", "hand", "hand-t1040"]


def test_p2_2_safety_no_lost_or_doubled_ids_and_no_cross_country(baseline):
    for key, r in baseline.items():
        s = r["safety"]
        assert s["lost_ids"] == [] and s["doubled_ids"] == [], key
        assert s["cross_country_groups"] == 0 and s["cross_country_situations"] == 0, key


def test_p2_2_safety_every_critical_alert_is_in_a_call_group_and_call_situation(baseline):
    assert sum(r["safety"]["critical_alerts"] for r in baseline.values()) == 204  # 68 distinct x 3 levels
    for key, r in baseline.items():
        assert r["safety"]["critical_not_call"] == [], key


def test_p2_2_safety_output_identical_under_shuffled_arrival(baseline):
    for key, r in baseline.items():
        assert r["safety"]["shuffle_identical"] == "5/5", key


def test_p2_2_level_none_groups_equal_the_demo_path(baseline):
    for (name, level), r in baseline.items():
        assert r["safety"]["demo_path_groups_equal"] is (True if level == "none" else None), name


def test_p2_2_groups_and_episodes_do_not_depend_on_knowledge_level(baseline):
    for name in {n for n, _ in baseline}:
        rows = [baseline[(name, lvl)] for lvl in LEVELS]
        assert len({(r["problem_groups"], r["episodes"], r["duplicates_collapsed"]) for r in rows}) == 1, name


def test_p2_2_generator_datasets_grouping_matches_truth_and_reference_only_reduces_unmapped(baseline):
    expected = {"gen-s1": (82, (82, 36, 0)), "gen-s2": (76, (76, 37, 0)), "gen-s3": (76, (76, 39, 0))}
    for name, (groups, unmapped) in expected.items():
        for lvl, u in zip(LEVELS, unmapped):
            r = baseline[(name, lvl)]
            assert (r["problem_groups"], r["episodes"], r["situations"]) == (groups, groups, groups), (name, lvl)
            assert r["grouping_pairs"]["precision"] == 1.0 and r["grouping_pairs"]["recall"] == 1.0
            assert r["unmapped_problem_groups"] == u, (name, lvl)


def test_p2_2_hand_volume_by_level(baseline):
    # (problem groups, episodes, situations, unmapped groups, validated recoveries, multi-component situations)
    expected = {"none": (27, 21, 21, 27, 0, 0), "partial": (27, 21, 21, 9, 0, 0), "full": (27, 21, 18, 2, 2, 1)}
    for lvl, row in expected.items():
        r = baseline[("hand", lvl)]
        assert r["problem_alerts"] == 35
        got = (r["problem_groups"], r["episodes"], r["situations"], r["unmapped_problem_groups"],
               r["validated_recoveries"], r["multi_component_situations"])
        assert got == row, lvl


HAND_CASES = {  # case: (problem groups, situations at none and partial, situations at full)
    "NOTDUP-RES": (2, 2, 2), "NOTDUP-COND": (1, 1, 1), "DUP-SAME": (1, 1, 1), "DUP-XSRC": (1, 1, 1),
    "TWIN-XD": (1, 1, 1), "REP-GROUPS": (4, 1, 1), "REP-EPISODES": (4, 4, 4), "FLAP": (4, 1, 1),
    "CASCADE": (3, 3, 1), "UNRELATED": (1, 1, 1), "UNMAPPED": (2, 2, 2), "NONACT": (2, 2, 2), "CRITICAL": (1, 1, 1),
}


@pytest.mark.parametrize("case", sorted(HAND_CASES))
def test_p2_2_hand_case_counts(baseline, case):
    groups, sits, sits_full = HAND_CASES[case]
    for lvl in LEVELS:
        got = baseline[("hand", lvl)]["hand_cases"][case]
        assert (got["problem_groups"], got["situations"]) == (groups, sits_full if lvl == "full" else sits), lvl


def test_p2_2_hand_cascade_joins_only_with_topology(baseline):
    assert [baseline[("hand", lvl)]["hand_cases"]["CASCADE"]["situations"] for lvl in LEVELS] == [3, 3, 1]


def test_p2_2_flap_depends_on_as_of_flapping_at_1040_not_at_1200(baseline):
    for lvl in LEVELS:
        assert baseline[("hand", lvl)]["flapping_episodes"] == 0
        assert baseline[("hand-t1040", lvl)]["flapping_episodes"] == 1
        assert baseline[("hand", lvl)]["flap_count_2_plus"] == 1


def test_p2_2_hand_t1040_counts(baseline):
    for lvl, sits in zip(LEVELS, (11, 11, 10)):
        r = baseline[("hand-t1040", lvl)]
        assert (r["problem_groups"], r["episodes"], r["situations"]) == (17, 11, sits), lvl
        assert r["hand_cases"]["REP-EPISODES"]["problem_groups"] == 3


def test_p2_2_repeated_keys_include_country(baseline):
    # XC and XD share the resource name xc-hr-app01; the key must keep them apart.
    for lvl in LEVELS:
        keys = baseline[("hand", lvl)]["repeated_key_list"]
        assert len(keys) == 2 and all(k.split()[0] in {"XC", "XD"} for k in keys)
