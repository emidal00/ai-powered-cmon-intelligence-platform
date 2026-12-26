"""Measurement instrument (I-14): R6.1-R6.4, MEA-1 to MEA-6."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

import cmon.workflow as wf
from cmon.labels import Label, Statement
from cmon.metrics import (NOT_AVAILABLE, SYNTHETIC_TAG, MetricsError, baseline_template, compute_metrics,
                          verified_hours_saved)

from dev1_stubs import alert, report_from
from conftest import review_each  # noqa: E402

R = Statement(Label.DERIVED, "stub", ("rules",), "TIER")


@pytest.fixture
def run(monkeypatch):
    monkeypatch.setattr(wf, "_snapshot", lambda a: {"candidates": []})
    alerts = [alert("A1", 0, "Response time high", "WARNING"), alert("A2", 1, "Response time high", "WARNING"),
              alert("R1", 6, "Response time normal", "INFO"),
              alert("D1", 0, "Pool exhausted", "CRITICAL", resource="xa-db01")]
    rep = report_from(alerts, {"S1": ["xa-app01", "xa-db01"]}, {"S1": ("A", (R,))})
    now = [datetime(2026, 1, 15, 9, 10, tzinfo=timezone.utc)]
    s = wf.IncidentStore.from_report(rep, clock=lambda: now[0])
    g = next(g.group_id for g in rep.groups if g.resource_id == "xa-app01" and not g.is_recovery)
    inc = s.open_from_situation("S1", [g], "Ana")
    now[0] += timedelta(minutes=5)
    review_each(s, inc.incident_id, ["A1"], "Ana")
    s.review_group(inc.incident_id, g, ["A1", "A2"], "Ana")
    s.record_call(inc.incident_id, "Ana")
    s.submit(inc.incident_id, "Ana", "monitor")
    now[0] += timedelta(minutes=3)
    s.decide(inc.incident_id, "Bo", False, "check D1")
    s.submit(inc.incident_id, "Ana", "monitor")
    now[0] += timedelta(minutes=2)
    s.decide(inc.incident_id, "Bo", True)
    return rep, s.ledger.entries("XA")


def test_r6_1_counts_reviews_times_and_calls(run):
    rep, entries = run
    m = compute_metrics(rep, entries)
    v = {x.name: x.value for x in m.metrics}
    assert (v["total_alerts"], v["problem_alerts"], v["recovery_alerts"], v["problem_groups"]) == (4, 3, 1, 2)
    assert v["duplicate_problem_alerts"] == 1
    assert v["call_recommendations_per_group"] == 1
    assert (v["individual_review_actions"], v["alerts_reviewed_individually"], v["group_review_actions"]) == (1, 1, 1)
    assert v["time_to_first_look"] == {"n": 1, "mean": 10.0, "median": 10.0}
    assert v["handling_time"]["mean"] == 5.0 and v["decision_time"]["mean"] == 2.0
    assert v["administrator_called"] == 1 and v["calls_per_situation"] == {"S1": 1}
    assert v["return_rate_at_approval"] == 0.5


def test_r6_1_feedback_metrics_not_available(run):
    m = compute_metrics(*run)
    for name in ("unnecessary_interventions", "confirmed_false_positives", "candidate_precision"):
        assert m.get(name).value == NOT_AVAILABLE


def test_r6_2_r6_4_every_figure_tagged_synthetic(run):
    m = compute_metrics(*run)
    assert m.tag == SYNTHETIC_TAG and all(x.tag == SYNTHETIC_TAG for x in m.metrics)
    assert SYNTHETIC_TAG in m.render_text() and "saving" in m.render_text()


def test_r6_2_mixed_environments_refused(run):
    rep, entries = run
    with pytest.raises(MetricsError, match="never combined"):
        compute_metrics(rep, entries, environment="pilot")
    with pytest.raises(MetricsError, match="never combined"):
        compute_metrics(replace(rep, environment="production"), entries)


def test_r10_7_foreign_country_entries_refused(run):
    rep, entries = run
    with pytest.raises(MetricsError, match="per country"):
        compute_metrics(rep, list(entries) + [replace(entries[0], country="XB")])


def test_r6_3_verified_hours_saved_refused_without_baseline(run):
    m = compute_metrics(*run)
    with pytest.raises(MetricsError, match="synthetic"):
        verified_hours_saved(m, {"team": "t"}, "t")
    pilot = replace(m, environment="pilot")
    with pytest.raises(MetricsError, match="baseline"):
        verified_hours_saved(pilot, None, "Ops XA")
    base = {f: "x" for f in baseline_template()["fields"]}
    base.update(team="Ops XA", country="XA", environment="pilot", mean_handling_minutes="20")
    with pytest.raises(MetricsError, match="team"):
        verified_hours_saved(pilot, base, "Ops XB")
    assert verified_hours_saved(pilot, base, "Ops XA") == 0.25  # (20 - 5) min x 1 record


def test_baseline_template_covers_d10():
    t = baseline_template()
    assert t["decision"] == "D10 baseline study" and t["fields"]["environment"] == "pilot"
