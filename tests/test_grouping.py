import random
from datetime import timedelta

import pytest

from cmon.grouping import GroupingConfig, group_alerts
from cmon.models import Category, Severity


def ids(groups):
    return sorted(tuple(g.alert_ids) for g in groups)


def assert_every_id_once(groups, alerts):
    flat = [i for g in groups for i in g.alert_ids]
    assert sorted(flat) == sorted(a.alert_id for a in alerts)
    assert len(flat) == len(set(flat))


# --- basic merging ---------------------------------------------------------

def test_empty_input_returns_no_groups():
    assert group_alerts([]) == []


def test_exact_duplicates_merge(make_alert):
    alerts = [make_alert("A1", 0), make_alert("A2", 30), make_alert("A3", 60)]
    groups = group_alerts(alerts)
    assert len(groups) == 1 and groups[0].count == 3


def test_near_duplicates_from_different_sources_merge(make_alert):
    alerts = [
        make_alert("A1", 0, source="infra-monitor", title="Database connection pool exhausted"),
        make_alert("A2", 40, source="apm-agent", title="DB conn pool full on jo-amm-db01"),
        make_alert("A3", 90, source="log-analytics", title="CRITICAL: db connection pool exhausted"),
    ]
    groups = group_alerts(alerts)
    assert ids(groups) == [("A1", "A2", "A3")]
    assert groups[0].sources == ("apm-agent", "infra-monitor", "log-analytics")


def test_different_condition_on_same_resource_stays_separate(make_alert):
    alerts = [make_alert("A1", 0), make_alert("A2", 10, title="Replication lag high")]
    assert ids(group_alerts(alerts)) == [("A1",), ("A2",)]


def test_different_categories_stay_separate(make_alert):
    alerts = [make_alert("A1", 0), make_alert("A2", 10, category=Category.MIDDLEWARE)]
    assert len(group_alerts(alerts)) == 2


def test_different_resources_stay_separate(make_alert):
    alerts = [make_alert("A1", 0), make_alert("A2", 10, resource_id="jo-amm-db02")]
    groups = group_alerts(alerts)
    assert len(groups) == 2
    assert {g.resource_id for g in groups} == {"jo-amm-db01", "jo-amm-db02"}


# --- country separation ----------------------------------------------------

def test_identical_alerts_from_different_countries_never_group(make_alert):
    alerts = [make_alert("JO-1", 0, country="JO"), make_alert("IQ-1", 0, country="IQ"),
              make_alert("AE-1", 0, country="AE")]
    groups = group_alerts(alerts)
    assert len(groups) == 3
    assert sorted(g.country for g in groups) == ["AE", "IQ", "JO"]


def test_no_group_ever_spans_countries_on_random_data(make_alert):
    rng = random.Random(1)
    alerts = [make_alert(f"A{i}", rng.randint(0, 600), country=rng.choice(["JO", "IQ", "SA"]))
              for i in range(200)]
    groups = group_alerts(alerts)
    for g in groups:
        assert {a.country for a in g.alerts} == {g.country}
    assert_every_id_once(groups, alerts)


# --- window anchored on first alert ----------------------------------------

def test_alert_exactly_at_window_edge_joins(make_alert):
    alerts = [make_alert("A1", 0), make_alert("A2", 300)]
    assert ids(group_alerts(alerts)) == [("A1", "A2")]


def test_alert_just_outside_window_starts_new_group(make_alert):
    alerts = [make_alert("A1", 0), make_alert("A2", 301)]
    assert ids(group_alerts(alerts)) == [("A1",), ("A2",)]


def test_stream_of_repeats_does_not_extend_group_forever(make_alert):
    # One alert per minute for 12 minutes: windows anchor at 0, 6 and 12 minutes.
    alerts = [make_alert(f"A{m:02d}", m * 60) for m in range(13)]
    groups = group_alerts(alerts)
    assert [g.count for g in groups] == [6, 6, 1]
    for g in groups:
        assert g.last_seen - g.first_seen <= timedelta(minutes=5)
    assert_every_id_once(groups, alerts)


def test_window_is_configurable(make_alert):
    alerts = [make_alert("A1", 0), make_alert("A2", 120)]
    assert len(group_alerts(alerts, GroupingConfig(window=timedelta(minutes=1)))) == 2
    assert len(group_alerts(alerts, GroupingConfig(window=timedelta(minutes=2)))) == 1


def test_default_config():
    cfg = GroupingConfig()
    assert cfg.window == timedelta(minutes=5)
    assert cfg.similarity_threshold == 0.6


@pytest.mark.parametrize("kwargs", [{"window": timedelta(0)}, {"similarity_threshold": 0},
                                    {"similarity_threshold": 1.5}])
def test_invalid_config_rejected(kwargs):
    with pytest.raises(ValueError):
        GroupingConfig(**kwargs)


# --- evidence and determinism ----------------------------------------------

def test_every_original_alert_id_is_preserved(make_alert):
    alerts = [make_alert("A1", 0), make_alert("A2", 30), make_alert("B1", 10, country="IQ"),
              make_alert("C1", 400)]
    groups = group_alerts(alerts)
    assert_every_id_once(groups, alerts)
    # The full original alerts are kept, not just their IDs.
    assert sorted((a for g in groups for a in g.alerts), key=lambda a: a.alert_id) == \
        sorted(alerts, key=lambda a: a.alert_id)


def test_duplicate_alert_id_in_input_is_rejected(make_alert):
    with pytest.raises(ValueError, match="duplicate alert_id"):
        group_alerts([make_alert("A1", 0), make_alert("A1", 10)])


def test_output_is_identical_for_any_input_order(make_alert):
    alerts = [
        make_alert("A1", 0), make_alert("A2", 60, severity=Severity.CRITICAL),
        make_alert("A3", 60, severity=Severity.CRITICAL), make_alert("A4", 299),
        make_alert("A5", 301), make_alert("B1", 0, country="IQ"),
        make_alert("C1", 5, resource_id="jo-amm-db02"),
        make_alert("D1", 20, title="Replication lag high"),
    ]
    baseline = [g.to_dict() for g in group_alerts(alerts)]
    rng = random.Random(0)
    for _ in range(25):
        shuffled = alerts[:]
        rng.shuffle(shuffled)
        assert [g.to_dict() for g in group_alerts(shuffled)] == baseline


def test_lead_alert_is_most_severe_then_earliest_then_lowest_id(make_alert):
    alerts = [make_alert("A3", 10, severity=Severity.CRITICAL),
              make_alert("A1", 0, severity=Severity.MAJOR),
              make_alert("A2", 10, severity=Severity.CRITICAL)]
    group = group_alerts(alerts)[0]
    assert group.lead_alert.alert_id == "A2"
    assert group.max_severity is Severity.CRITICAL


def test_group_id_is_stable_and_depends_on_members(make_alert):
    a = [make_alert("A1", 0), make_alert("A2", 10)]
    g1 = group_alerts(a)[0].group_id
    assert g1 == group_alerts(list(reversed(a)))[0].group_id
    assert g1.startswith("grp-") and len(g1) == 20
    assert g1 != group_alerts([make_alert("A1", 0), make_alert("A9", 10)])[0].group_id


def test_group_summary_fields(make_alert):
    alerts = [make_alert("A1", 0, source="x"), make_alert("A2", 120, source="y", severity=Severity.CRITICAL)]
    g = group_alerts(alerts)[0]
    d = g.to_dict()
    assert d["count"] == 2 and d["alert_ids"] == ["A1", "A2"]
    assert d["first_seen"].startswith("2026-01-15T08:00:00")
    assert d["last_seen"].startswith("2026-01-15T08:02:00")
    assert d["max_severity"] == "critical" and d["lead_alert_id"] == "A2"
    assert d["sources"] == ["x", "y"]


# --- regression tests for the two title-matching fixes -----------------------

def test_fix1_vague_titles_on_same_resource_are_not_merged(make_alert):
    alerts = [
        make_alert("JO-3001", 0, resource_id="jo-amm-srv01", category=Category.SERVER,
                   title="CRITICAL ALERT 95%", source="infra-monitor"),
        make_alert("JO-3002", 60, resource_id="jo-amm-srv01", category=Category.SERVER,
                   title="High threshold exceeded", source="snmp-poller"),
    ]
    assert ids(group_alerts(alerts)) == [("JO-3001",), ("JO-3002",)]


def test_fix1_repeated_identical_vague_title_still_groups(make_alert):
    alerts = [
        make_alert("JO-3001", 0, resource_id="jo-amm-srv01", category=Category.SERVER,
                   title="CRITICAL ALERT 95%"),
        make_alert("JO-3003", 90, resource_id="jo-amm-srv01", category=Category.SERVER,
                   title="Critical alert - 95%"),
    ]
    assert ids(group_alerts(alerts)) == [("JO-3001", "JO-3003")]


def test_fix2_short_resource_id_inside_a_word_does_not_cause_a_merge(make_alert):
    alerts = [
        make_alert("JO-4001", 0, resource_id="web", category=Category.APPLICATION,
                   title="Webhost delivery failed", source="apm-agent"),
        make_alert("JO-4002", 60, resource_id="web", category=Category.APPLICATION,
                   title="Webhook delivery failed", source="log-analytics"),
    ]
    assert ids(group_alerts(alerts)) == [("JO-4001",), ("JO-4002",)]


def test_identical_vague_titles_stay_separate_across_countries_and_resources(make_alert):
    alerts = [
        make_alert("JO-5001", 0, country="JO", resource_id="jo-amm-srv01", title="CRITICAL ALERT"),
        make_alert("IQ-5001", 0, country="IQ", resource_id="jo-amm-srv01", title="CRITICAL ALERT"),
        make_alert("JO-5002", 0, country="JO", resource_id="jo-amm-srv02", title="CRITICAL ALERT"),
    ]
    assert ids(group_alerts(alerts)) == [("IQ-5001",), ("JO-5001",), ("JO-5002",)]


# --- recovery groups (I-6): R1.4, R1.5, R1.10, R1.13, R1.14 (amended), R1.18 ----------

from datetime import datetime, timezone  # noqa: E402

from cmon.briefing import Recommendation, build_briefing  # noqa: E402
from cmon.scenario import shift_alerts  # noqa: E402

from dev1_stubs import alert as rec_alert  # noqa: E402


def _r15_alerts():
    return [rec_alert("P1", 0, "Response time high", "MAJOR", source="apm-agent", resource="xa-test-app01"),
            rec_alert("P2", 1, "Response time high", "MAJOR", source="apm-agent", resource="xa-test-app01"),
            rec_alert("R1", 6, "Response time back to normal", "INFO", source="apm-agent", resource="xa-test-app01")]


def test_r1_5_recovery_excluded_from_count_severity_and_recommendation():
    alerts = _r15_alerts()
    groups = group_alerts(alerts)
    problem = [g for g in groups if not g.is_recovery]
    recovery = [g for g in groups if g.is_recovery]
    assert [g.alert_ids for g in problem] == [("P1", "P2")]
    assert [g.alert_ids for g in recovery] == [("R1",)]
    assert recovery[0].linked_group_id == problem[0].group_id and recovery[0].link_basis == "tokens"
    assert problem[0].count == 2 and problem[0].max_severity is Severity.MAJOR
    with_r = {i.group.group_id: i.recommendation for i in build_briefing(groups).items}
    without = {i.group.group_id: i.recommendation for i in build_briefing(group_alerts(alerts[:2])).items}
    assert with_r[problem[0].group_id] == without[problem[0].group_id]
    assert with_r[recovery[0].group_id] is Recommendation.NO_ACTION


def test_r1_4_recovery_never_links_across_country_or_resource():
    alerts = [rec_alert("P1", 0, "Response time high", resource="xa-app01"),
              rec_alert("R1", 5, "Response time back to normal", "INFO", resource="xa-app02"),
              rec_alert("R2", 5, "Response time back to normal", "INFO", resource="xa-app01", country="XB")]
    groups = group_alerts(alerts)
    rec = [g for g in groups if g.is_recovery]
    assert len(rec) == 2 and all(g.linked_group_id is None for g in rec)
    assert all(len({a.country for a in g.alerts}) == 1 for g in groups)


def test_r1_4_recovery_needs_same_condition():
    alerts = [rec_alert("P1", 0, "Disk usage high", resource="xa-app01"),
              rec_alert("R1", 5, "Response time back to normal", "INFO", resource="xa-app01")]
    rec = [g for g in group_alerts(alerts) if g.is_recovery]
    assert rec[0].linked_group_id is None


def test_r1_13_horizon_is_24h_inclusive():
    base = datetime(2026, 3, 10, 8, 0, tzinfo=timezone.utc)
    from dataclasses import replace as _replace
    p = _replace(rec_alert("P1", 0, "Response time high"), timestamp=base)
    r_in = _replace(rec_alert("R1", 0, "Response time back to normal", "INFO"), timestamp=base + timedelta(hours=24))
    r_out = _replace(rec_alert("R2", 0, "Response time back to normal", "INFO"),
                     timestamp=base + timedelta(hours=24, seconds=1))
    linked = [g for g in group_alerts([p, r_in]) if g.is_recovery][0]
    unlinked = [g for g in group_alerts([p, r_out]) if g.is_recovery][0]
    assert linked.linked_group_id is not None and unlinked.linked_group_id is None


def test_r1_13_recovery_before_problem_does_not_link():
    alerts = [rec_alert("R1", 0, "Response time back to normal", "INFO"), rec_alert("P1", 5, "Response time high")]
    assert [g for g in group_alerts(alerts) if g.is_recovery][0].linked_group_id is None


def test_r1_13_tie_break_latest_last_problem_first():
    alerts = [rec_alert("P1", 0, "Response time high"), rec_alert("P2", 30, "Response time high"),
              rec_alert("R1", 40, "Response time back to normal", "INFO")]
    groups = group_alerts(alerts)
    late = next(g for g in groups if "P2" in g.alert_ids)
    assert next(g for g in groups if g.is_recovery).linked_group_id == late.group_id


def test_r1_18_every_recovery_in_a_recovery_group_and_unlinked_is_flagged():
    alerts = _r15_alerts() + [rec_alert("R9", 7, "Cache restored", "INFO", resource="xa-app09")]
    groups = group_alerts(alerts)
    for g in groups:
        kinds = {c.event_type.value for c in g.classifications}
        assert kinds == ({"recovery"} if g.is_recovery else kinds - {"recovery"})
    b = build_briefing(groups)
    assert sum(b.count(r) for r in Recommendation) == 1 and b.recovery_group_count == 2
    unl = next(i for i in b.items if "R9" in i.group.alert_ids)
    assert any("Recovery without a matching problem" in o for o in unl.observations)


def test_r1_10_every_id_once_with_recoveries():
    alerts = _r15_alerts() + [rec_alert("U1", 2, "Pool not back to normal", "CRITICAL", resource="xa-db01",
                                        category="database")]
    groups = group_alerts(alerts)
    assert_every_id_once(groups, alerts)
    u = next(g for g in groups if "U1" in g.alert_ids)
    assert not u.is_recovery and u.unclassified_alert_ids == ("U1",)


def test_recovery_groups_are_order_independent():
    alerts = _r15_alerts() + [rec_alert("R9", 7, "Cache restored", "INFO", resource="xa-app09")]
    want = [(g.group_id, g.alert_ids, g.linked_group_id) for g in group_alerts(alerts)]
    rng = random.Random(3)
    for _ in range(10):
        shuffled = alerts[:]
        rng.shuffle(shuffled)
        assert [(g.group_id, g.alert_ids, g.linked_group_id) for g in group_alerts(shuffled)] == want


def test_r1_14_amended_no_reference_no_recovery_matches_pr1():
    # Shift data has no recovery alerts: IDs, members and leads equal PR #1's
    # (snapshot taken by running the PR #1 grouping at commit 987b772).
    pr1 = [('grp-0cc4895e9eca0880', 'IQ-2001', ('IQ-2001',)), ('grp-3f72d5fda8a4d667', 'IQ-2002', ('IQ-2002',)),
           ('grp-42b7e74bd394761b', 'AE-3002', ('AE-3002', 'AE-3003')),
           ('grp-4bbe7337f2841973', 'JO-1004', ('JO-1004',)), ('grp-57cb69606afa59a9', 'SA-4005', ('SA-4005',)),
           ('grp-790426a78e944513', 'AE-3001', ('AE-3001',)),
           ('grp-9f42c5782c3cc2d0', 'JO-1002', ('JO-1001', 'JO-1002', 'JO-1003')),
           ('grp-d569533d062c5ae7', 'SA-4001', ('SA-4001', 'SA-4002', 'SA-4003', 'SA-4004')),
           ('grp-f67b96c371ebbbaf', 'JO-1005', ('JO-1005', 'JO-1006'))]
    groups = group_alerts(shift_alerts())
    assert all(g.kind == "problem" and g.linked_group_id is None for g in groups)
    assert sorted((g.group_id, g.lead_alert.alert_id, g.alert_ids) for g in groups) == pr1


@pytest.mark.parametrize("seed", [1, 2, 3, 5, 8, 13])
def test_invariants_hold_with_recoveries_on_synthetic_seeds(seed):
    # Hard rules: every ID once, one country per group, order-independent IDs and leads,
    # with a recovery alert added after each synthetic incident's last alert.
    from dataclasses import replace as _replace
    from cmon.synthetic import generate_dataset
    alerts = list(generate_dataset(30, seed=seed, related_ratio=0.3).alerts)
    last = {}
    for a in alerts:
        k = (a.country, a.resource_id, a.category)
        if k not in last or a.timestamp > last[k].timestamp:
            last[k] = a
    recs = [_replace(a, alert_id=a.alert_id + "-R", timestamp=a.timestamp + timedelta(minutes=3),
                     severity=Severity.INFO, title="Recovered: " + a.title, state=None) for a in last.values()]
    data = alerts + recs
    groups = group_alerts(data)
    assert_every_id_once(groups, data)
    assert all(len({a.country for a in g.alerts}) == 1 for g in groups)
    assert all(g.linked_group_id for g in groups if g.is_recovery)
    want = [(g.group_id, g.lead_alert.alert_id, g.alert_ids) for g in groups]
    rng = random.Random(seed)
    shuffled = data[:]
    rng.shuffle(shuffled)
    assert [(g.group_id, g.lead_alert.alert_id, g.alert_ids) for g in group_alerts(shuffled)] == want
