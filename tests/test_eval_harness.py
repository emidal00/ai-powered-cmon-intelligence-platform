"""W8f-2: the development evaluation harness runs and measures (Tala, Dev-2).

Correctness is reported by ``tests/eval/harness.py``, not asserted here (these
tests never assert the expected root cause). What is asserted: every case runs,
ranking and grouping are stable under shuffles, and the harness really compares
against the declared truth (a wrong declaration is scored wrong).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "eval"))
import harness  # noqa: E402

pytestmark = pytest.mark.usefixtures("standin_pipeline")


@pytest.fixture(scope="module")
def results():
    return harness.evaluate()


def test_w8f_2_every_case_runs_including_all_variants(results):
    assert [(r.case, r.snapshot) for r in results] == harness.cases()
    assert {r.case for r in results} >= {"base", *harness.variants()}
    s = harness.summary(results)
    assert s["scored"] == len([r for r in results if r.expected is not None]) and s["scored"] >= 10


def test_w8f_2_rank_stable_and_grouping_consistent_under_shuffles(results):
    assert all(r.rank_stable for r in results), [r.case for r in results if not r.rank_stable]
    assert all(r.grouping_consistent for r in results), [r.case for r in results if not r.grouping_consistent]


def test_w8f_2_a_wrong_declared_truth_is_scored_wrong(results):
    truth = harness.ground_truth()
    r = next(x for x in results if x.case == "base" and x.snapshot == "T1")
    wrong = dict(truth, injected_fault={**truth["injected_fault"], "base": "not-" + str(r.leader)})
    assert harness.evaluate_case("base", "T1", wrong).correct is False


def test_w8f_2_report_line_is_tagged_synthetic(results):
    text = harness.render(results)
    assert text.startswith("Correlation evaluation (synthetic test result") and "Leading candidate correct:" in text


# W5g step 5 (sprint-plan 9.10.3 point 4): precision@1/@3, pairwise links, unmapped rate, the gate.


def test_w5g_s5_pair_counts_match_a_hand_count():
    # Truth: {a,b,c} and {d}. Predicted: {a,b} and {c,d}. Pairs: ab TP; ac, bc FN; cd FP.
    actual = {"a": "x", "b": "x", "c": "x", "d": "y"}
    predicted = {"a": "1", "b": "1", "c": "2", "d": "2"}
    assert harness.pair_counts(predicted, actual) == (1, 1, 2)
    # An alert missing from the prediction never links.
    assert harness.pair_counts({"a": "1"}, {"a": "x", "b": "x"}) == (0, 0, 1)


def test_w5g_s5_every_case_reports_links_unmapped_and_top3(results):
    for r in results:
        assert r.alerts > 0 and 0 <= r.unmapped <= r.alerts
        assert sum(r.links) > 0, r.case
        assert (r.in_top3 is None) == (r.expected is None)
        assert r.correct is not True or r.in_top3 is True  # @1 implies @3
    s = harness.summary(results)
    assert {"precision_at_1", "precision_at_3", "link_precision", "link_recall", "unmapped_rate"} <= set(s)


def test_w5g_s5_a_declared_membership_change_changes_the_link_scores(results):
    """Change the facts: declaring every alert its own situation leaves no true links, so precision is 0."""
    truth = harness.ground_truth()
    alone = dict(truth, membership={"base": {}})
    r = harness.evaluate_case("V-OWNER", "T1", alone)
    assert r.links[0] == 0 and r.link_precision == 0.0 and r.link_recall is None
    # Declaring the whole country one situation leaves no false links.
    from cmon.mobile_scenario import load_bundle
    ids = [a.alert_id for a in load_bundle("T1", "V-OWNER").alerts if a.country == "XA"]
    one = harness.evaluate_case("V-OWNER", "T1", dict(truth, membership={"base": {"all": ids}}))
    assert one.links[1] == 0 and one.link_precision == 1.0


def test_w5g_s5_alias_file_changes_unmapped_alerts_and_recall(results):
    by = {r.case: r for r in results}
    assert by["V-ALIAS-NOFILE"].unmapped == by["V-ALIAS"].unmapped + 2
    assert by["V-ALIAS-NOFILE"].link_recall < by["V-ALIAS"].link_recall


def test_w5g_s5_gate_flags_a_fall_in_precision_or_a_rise_in_false_links():
    base = {"precision_at_1": 0.9, "link_precision": 0.8}
    assert harness.gate({"precision_at_1": 0.9, "link_precision": 0.8}, base) == []
    assert len(harness.gate({"precision_at_1": 0.8, "link_precision": 0.79}, base)) == 2
    assert set(harness.baseline()) >= {"precision_at_1", "link_precision"}


def test_w5g_s5_summary_line_is_labelled_synthetic_test_result(results):
    text = harness.render(results)
    assert "Synthetic test result: precision@1 " in text and "link precision" in text and "unmapped-alert rate" in text


def test_w5g_s6_forecast_check_runs_on_planted_history():
    import forecast_check
    rows = forecast_check.cases(seeds=[1], days=12, step=__import__("datetime").timedelta(hours=24))
    assert rows and all(0.0 <= p <= 1.0 and q in (0.0, 1.0) for p, q, _ in rows)
    text = forecast_check.render(rows)
    assert text.startswith("PI-2 outlook on planted history (synthetic test result") and "Brier outlook" in text
