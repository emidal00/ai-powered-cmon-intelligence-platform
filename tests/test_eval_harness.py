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
