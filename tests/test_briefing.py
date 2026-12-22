"""Tests for the rule-based operator briefing (acceptance criteria 1-13)."""

import ast
import random
import sys
from datetime import timedelta
from pathlib import Path

import pytest

import cmon.briefing
from cmon.briefing import (BriefingConfig, CUSTOMER_IMPACT_UNKNOWN, Recommendation, build_briefing,
                           render_text)
from cmon.demo import demo_alerts
from cmon.grouping import group_alerts
from cmon.models import Category, Severity


def brief(alerts, config=None):
    return build_briefing(group_alerts(alerts), config)


def only(briefing):
    assert len(briefing.items) == 1
    return briefing.items[0]


# AC1 ---------------------------------------------------------------------------

def test_ac1_one_item_per_group_and_every_alert_id_once(make_alert):
    alerts = [make_alert("A1", 0), make_alert("A2", 30), make_alert("B1", 0, country="IQ"),
              make_alert("C1", 0, resource_id="jo-amm-db02"), make_alert("D1", 900)]
    groups = group_alerts(alerts)
    b = build_briefing(groups)
    assert sorted(i.group.group_id for i in b.items) == sorted(g.group_id for g in groups)
    ids = [x for i in b.items for x in i.group.alert_ids]
    assert sorted(ids) == sorted(a.alert_id for a in alerts) and len(ids) == len(set(ids))
    assert b.total_alerts == len(alerts)


def test_ac1_empty_input():
    b = build_briefing([])
    assert b.items == () and b.total_alerts == 0
    assert "0 call administrator, 0 monitor, 0 no action" in render_text(b)


# AC2-AC5: decision rules ------------------------------------------------------

def test_ac2_critical_calls_administrator(make_alert):
    item = only(brief([make_alert("A1", severity=Severity.CRITICAL)]))
    assert item.recommendation is Recommendation.CALL_ADMINISTRATOR and item.rule == 1
    assert "CRITICAL" in item.reason


def test_ac3_major_from_two_sources_calls_administrator(make_alert):
    alerts = [make_alert("A1", 0, source="infra-monitor"), make_alert("A2", 30, source="apm-agent")]
    item = only(brief(alerts))
    assert item.recommendation is Recommendation.CALL_ADMINISTRATOR and item.rule == 2
    assert "2 sources" in item.reason


def test_ac4_major_from_one_noisy_source_only_monitors(make_alert):
    alerts = [make_alert(f"A{i}", i * 10, source="infra-monitor") for i in range(6)]
    item = only(brief(alerts))
    assert item.group.count == 6
    assert item.recommendation is Recommendation.MONITOR and item.rule == 3
    assert "1 source only" in item.reason


def test_ac3_lower_severity_source_does_not_count_as_corroboration(make_alert):
    # Only one source reported MAJOR; the second source reported WARNING.
    alerts = [make_alert("A1", 0, source="infra-monitor", severity=Severity.MAJOR),
              make_alert("A2", 30, source="apm-agent", severity=Severity.WARNING)]
    item = only(brief(alerts))
    assert item.group.sources == ("apm-agent", "infra-monitor")
    assert item.recommendation is Recommendation.MONITOR and item.rule == 3
    assert "MAJOR or higher reported by 1 source only" in item.reason


@pytest.mark.parametrize("severity,expected", [
    (Severity.WARNING, Recommendation.MONITOR),
    (Severity.MINOR, Recommendation.MONITOR),
    (Severity.INFO, Recommendation.NO_ACTION),
])
def test_ac5_lower_severities(make_alert, severity, expected):
    alerts = [make_alert("A1", 0, severity=severity, source="x"),
              make_alert("A2", 10, severity=severity, source="y")]
    assert only(brief(alerts)).recommendation is expected


# AC6: config --------------------------------------------------------------------

def test_ac6_thresholds_change_outcomes(make_alert):
    major_two = [make_alert("A1", 0, source="x"), make_alert("A2", 10, source="y")]
    major_one = [make_alert("B1", 0)]
    warning = [make_alert("C1", 0, severity=Severity.WARNING)]
    # call_min_severity lowered to MAJOR: a single-source MAJOR now calls.
    assert only(brief(major_one, BriefingConfig(call_min_severity=Severity.MAJOR))).rule == 1
    # corroboration needs 3 sources: two sources only monitor.
    assert only(brief(major_two, BriefingConfig(corroboration_min_sources=3))).recommendation \
        is Recommendation.MONITOR
    # corroborated_min_severity raised to CRITICAL: two-source MAJOR only monitors.
    assert only(brief(major_two, BriefingConfig(corroborated_min_severity=Severity.CRITICAL))) \
        .recommendation is Recommendation.MONITOR
    # monitor_min_severity raised to MINOR: WARNING becomes no action.
    assert only(brief(warning, BriefingConfig(monitor_min_severity=Severity.MINOR))).recommendation \
        is Recommendation.NO_ACTION


@pytest.mark.parametrize("kwargs", [
    {"monitor_min_severity": Severity.CRITICAL},
    {"corroborated_min_severity": Severity.CRITICAL, "call_min_severity": Severity.MAJOR},
    {"corroboration_min_sources": 1},
    {"corroboration_min_sources": True},
    {"corroboration_min_sources": 2.5},
    {"corroboration_min_sources": "3"},
    {"concurrency_window": timedelta(seconds=-1)},
])
def test_ac6_invalid_config_rejected(kwargs):
    with pytest.raises(ValueError):
        BriefingConfig(**kwargs)


# AC7: customer impact -------------------------------------------------------------

def test_ac7_customer_impact_unknown_everywhere(make_alert):
    alerts = [make_alert("A1", severity=Severity.CRITICAL), make_alert("B1", country="IQ"),
              make_alert("C1", severity=Severity.INFO, resource_id="x")]
    b = brief(alerts)
    assert all(i.customer_impact == CUSTOMER_IMPACT_UNKNOWN for i in b.items)
    assert render_text(b).count("Customer impact: UNKNOWN") == len(b.items) == 3


# AC8: determinism ----------------------------------------------------------------

def test_ac8_render_is_byte_identical_for_any_input_order(make_alert):
    alerts = demo_alerts() + [make_alert("X1", 30, severity=Severity.INFO, resource_id="jo-amm-db09"),
                              make_alert("X2", 45, country="SA", resource_id="sa-ruh-db01")]
    baseline = render_text(brief(alerts))
    rng = random.Random(0)
    for _ in range(25):
        shuffled = alerts[:]
        rng.shuffle(shuffled)
        assert render_text(brief(shuffled)) == baseline


def test_ac8_items_ordered_by_recommendation_then_time(make_alert):
    alerts = [make_alert("N1", 0, severity=Severity.INFO, resource_id="r1"),
              make_alert("M1", 5, resource_id="r2"),
              make_alert("C1", 10, severity=Severity.CRITICAL, resource_id="r3")]
    assert [i.recommendation for i in brief(alerts).items] == [
        Recommendation.CALL_ADMINISTRATOR, Recommendation.MONITOR, Recommendation.NO_ACTION]


# AC9: country separation in observations ----------------------------------------

def test_ac9_observations_never_link_countries(make_alert):
    alerts = [make_alert("JO-1", 0, country="JO", resource_id="db-a"),
              make_alert("IQ-1", 0, country="IQ", resource_id="db-b"),
              make_alert("SA-1", 0, country="SA", resource_id="db-c")]
    b = brief(alerts)
    assert all(i.observations == () for i in b.items)


def test_cross_resource_observation_needs_same_condition_and_overlap(make_alert):
    same = [make_alert("A1", 0, resource_id="db-a"), make_alert("B1", 60, resource_id="db-b")]
    assert all(len(i.observations) == 1 for i in brief(same).items)
    different = [make_alert("A1", 0, resource_id="db-a"),
                 make_alert("B1", 60, resource_id="db-b", title="Replication lag high")]
    assert all(i.observations == () for i in brief(different).items)
    later = [make_alert("A1", 0, resource_id="db-a"), make_alert("B1", 301, resource_id="db-b")]
    assert all(i.observations == () for i in brief(later).items)
    edge = [make_alert("A1", 0, resource_id="db-a"), make_alert("B1", 300, resource_id="db-b")]
    assert all(len(i.observations) == 1 for i in brief(edge).items)
    narrow = BriefingConfig(concurrency_window=timedelta(seconds=30))
    assert all(i.observations == () for i in brief(same, narrow).items)
    other_category = [make_alert("A1", 0, resource_id="db-a"),
                      make_alert("B1", 0, resource_id="db-b", category=Category.MIDDLEWARE)]
    assert all(i.observations == () for i in brief(other_category).items)


def test_observations_never_change_recommendation(make_alert):
    alone = only(brief([make_alert("B1", 0, resource_id="db-b")]))
    with_neighbour = {i.group.resource_id: i for i in brief(
        [make_alert("A1", 0, resource_id="db-a", severity=Severity.CRITICAL),
         make_alert("B1", 0, resource_id="db-b")]).items}["db-b"]
    assert with_neighbour.observations and not alone.observations
    assert with_neighbour.recommendation is alone.recommendation is Recommendation.MONITOR


def test_country_prefix_check_is_off_by_default_and_opt_in(make_alert):
    alerts = [make_alert("IQ-1", 0, country="IQ", resource_id="jo-amm-db01")]
    assert only(brief(alerts)).observations == ()
    on = only(brief(alerts, BriefingConfig(check_resource_country_prefix=True)))
    assert len(on.observations) == 1 and '"iq-"' in on.observations[0]
    matching = [make_alert("IQ-2", 0, country="IQ", resource_id="iq-bgw-db01")]
    assert only(brief(matching, BriefingConfig(check_resource_country_prefix=True))).observations == ()


# AC10: demo --------------------------------------------------------------------

def test_ac10_demo_recommendations_and_observations():
    b = brief(demo_alerts())
    by_key = {(i.group.country, i.group.resource_id): i for i in b.items}
    db01, iq, db02 = by_key[("JO", "jo-amm-db01")], by_key[("IQ", "jo-amm-db01")], by_key[("JO", "jo-amm-db02")]
    assert db01.recommendation is Recommendation.CALL_ADMINISTRATOR
    assert iq.recommendation is Recommendation.MONITOR
    assert db02.recommendation is Recommendation.MONITOR
    assert "jo-amm-db02" in db01.observations[0] and "jo-amm-db01" in db02.observations[0]
    assert iq.observations == ()  # no link to Jordan; prefix check is off by default
    assert b.count(Recommendation.CALL_ADMINISTRATOR) == 1 and b.count(Recommendation.MONITOR) == 2


# AC11: rendered content ------------------------------------------------------------

def test_ac11_rendered_group_shows_all_evidence():
    b = brief(demo_alerts())
    text = render_text(b)
    for label in ("Country:", "Resource:", "Category:", "Count:", "Severity:", "Window:", "Sources:",
                  "Alert IDs:", "Reason:", "Customer impact:"):
        assert text.count(label) == 3, label
    for alert_id in ("JO-1001", "JO-1002", "JO-1003", "IQ-2001", "JO-1004"):
        assert alert_id in text
    assert "CALL ADMINISTRATOR" in text and "MONITOR" in text
    assert "5 of 5 alert IDs accounted for" in text


# AC12: no LLM / network dependencies -------------------------------------------

def test_ac12_briefing_imports_only_stdlib_and_cmon():
    tree = ast.parse(Path(cmon.briefing.__file__).read_text(encoding="utf-8"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module.split(".")[0])
    allowed = set(sys.stdlib_module_names) | {"cmon"}
    assert modules <= allowed, modules - allowed
    assert not modules & {"socket", "urllib", "http", "ssl"}


# AC13: grouping unchanged ---------------------------------------------------------

def test_ac13_building_a_briefing_does_not_change_groups():
    groups = group_alerts(demo_alerts())
    before = [g.to_dict() for g in groups]
    build_briefing(groups)
    assert [g.to_dict() for g in groups] == before
    assert sorted(g.count for g in groups) == [1, 1, 3]


def test_reworded_same_condition_on_another_resource_is_flagged(make_alert):
    # "Response time high" and "Slow response time" are the same condition for grouping;
    # the briefing must link them too (previously it required identical word sets).
    alerts = [make_alert("A1", 0, resource_id="app-a", category=Category.APPLICATION, title="Response time high"),
              make_alert("B1", 30, resource_id="app-b", category=Category.APPLICATION, title="Slow response time")]
    b = brief(alerts)
    assert all(len(i.related_group_ids) == 1 for i in b.items)
    assert all(len(i.observations) == 1 for i in b.items)


# --- R9.1: rules on problem and UNCLASSIFIED alerts only; decide_alerts (I-8) -------------

from cmon.briefing import decide_alerts  # noqa: E402

from dev1_stubs import alert as p2_alert  # noqa: E402


def test_r9_1_decide_alerts_matches_group_rules_and_empty_is_rule_4():
    cfg = BriefingConfig()
    rec, rule, reason = decide_alerts([], cfg)
    assert (rec, rule) == (Recommendation.NO_ACTION, 4) and "recovery only" in reason
    crit = [p2_alert("A1", 0, "Pool exhausted", "CRITICAL")]
    assert decide_alerts(crit, cfg)[:2] == (Recommendation.CALL_ADMINISTRATOR, 1)
    assert decide_alerts(crit, cfg, severity_cap="MINOR")[0] is Recommendation.MONITOR


def test_r9_1_recovery_group_is_no_action_and_not_counted():
    alerts = [p2_alert("P1", 0, "Response time high", "MINOR"),
              p2_alert("R1", 5, "Response time back to normal", "INFO")]
    b = build_briefing(group_alerts(alerts))
    rec_item = next(i for i in b.items if i.group.is_recovery)
    assert rec_item.recommendation is Recommendation.NO_ACTION and rec_item.rule == 4
    assert sum(b.count(r) for r in Recommendation) == 1 and b.recovery_group_count == 1
    text = render_text(b)
    assert "1 recovery-only group(s), not counted." in text
    assert any(o.startswith("Recovery of problem group") for o in rec_item.observations)


def test_r9_1_r1_16_unclassified_critical_counts_as_problem_and_is_flagged():
    b = build_briefing(group_alerts([p2_alert("U1", 0, "Connection pool not back to normal", "CRITICAL",
                                              resource="xa-test-db01", category="database")]))
    item = b.items[0]
    assert item.recommendation is Recommendation.CALL_ADMINISTRATOR and item.rule == 1
    assert any(o.startswith("Flagged:") for o in item.observations)


def test_r9_1_no_recovery_text_without_recoveries():
    assert "recovery" not in render_text(build_briefing(group_alerts(demo_alerts()))).lower()
