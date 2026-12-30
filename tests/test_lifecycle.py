"""Episodes and recovery evidence at as_of (I-7): R1.6, R1.7, R1.8, R1.15, R1.17, R1.19-R1.21."""

from dataclasses import replace
from datetime import timedelta

import pytest

from cmon.grouping import group_alerts
from cmon.labels import Label, label_rule_problems
from cmon.lifecycle import EpisodeState, LifecycleConfig, build_episodes
from cmon.models import Heartbeat

from dev1_stubs import Policy, Reference, Source, alert, at, beats


def base_alerts():
    # Two problems from two sources, then each source reports the recovery.
    return [alert("A1", 0, "Response time high", source="apm"),
            alert("A2", 1, "Response time high", source="probe"),
            alert("A3", 5, "Response time normal", "INFO", source="apm"),
            alert("A4", 6, "Response time normal", "INFO", source="probe")]


def episodes(alerts, hbs, as_of_min, ref=None, cfg=None):
    return build_episodes(group_alerts(alerts), hbs, ref or Reference(), at(as_of_min), cfg)


def one(*args, **kw):
    eps = episodes(*args, **kw)
    assert len(eps) == 1
    return eps[0]


ALIVE = beats(("apm", "probe"), 0, 60)


# R1.6 transitions and R1.21 operator text
def test_r1_6_transitions_and_r1_21_texts():
    ep = one(base_alerts(), ALIVE, 10)
    assert [t.to_state for t in ep.transitions] == [EpisodeState.DETECTED, EpisodeState.ONGOING,
                                                     EpisodeState.RECOVERY_DETECTED]
    assert [t.alert_id for t in ep.transitions] == ["A1", "A2", "A3"]
    assert ep.display_state == "Recovery reported, not yet confirmed"
    ep2 = one(base_alerts(), ALIVE, 30)
    assert ep2.state is EpisodeState.RECOVERY_VALIDATED and ep2.validated_at == at(20)
    assert ep2.display_state.startswith("Recovery confirmed by evidence: A3, A4")
    assert ep2.transitions[-1].alert_id is None
    for e in (ep, ep2):
        assert "closed" not in e.display_state.lower() and "resolved" not in e.display_state.lower()


def test_r1_6_no_closed_state():
    assert {s.value for s in EpisodeState} == {"DETECTED", "ONGOING", "RECOVERY_DETECTED", "RECOVERY_VALIDATED"}


def test_open_problem_stays_ongoing():
    ep = one(base_alerts()[:2], ALIVE, 30)
    assert ep.state is EpisodeState.ONGOING and ep.recovery_at is None and ep.blockers == ()


# R1.17 V1 quiet period (R1.19 policy)
def test_r1_17_v1_quiet_period_blocks_until_it_ends():
    ep = one(base_alerts(), ALIVE, 19)
    assert ep.state is EpisodeState.RECOVERY_DETECTED
    assert any("Quiet period not over" in b.text and "09:20:00" in b.text for b in ep.blockers)
    longer = Reference(policy=Policy(quiet_period=timedelta(minutes=30)))
    assert one(base_alerts(), ALIVE, 30, longer).state is EpisodeState.RECOVERY_DETECTED
    assert one(base_alerts(), ALIVE, 35, longer).state is EpisodeState.RECOVERY_VALIDATED


# R1.17 V2: silence never counts; the recovery alert is not liveness
def test_r1_17_v2_silence_never_counts_as_recovery():
    ep = one(base_alerts(), [], 30)
    assert ep.state is EpisodeState.RECOVERY_DETECTED
    texts = [b.text for b in ep.blockers]
    assert any(t.startswith("apm not reporting since") for t in texts)
    assert all(b.label is Label.UNKNOWN for b in ep.blockers)


def test_r1_17_v2_recovery_alert_is_not_liveness():
    # The source sends only its recovery alert and then goes quiet.
    hbs = beats(("apm", "probe"), 0, 5) + beats(("probe",), 6, 60)
    ep = one(base_alerts(), hbs, 30)
    assert ep.state is EpisodeState.RECOVERY_DETECTED
    assert any(b.text.startswith("apm not reporting since 09:05:00 UTC") for b in ep.blockers)


def test_r1_17_v2_gap_during_quiet_period_blocks():
    hbs = [h for h in ALIVE if not (h.source == "apm" and at(8) < h.timestamp < at(14))]
    ep = one(base_alerts(), hbs, 30)
    assert any(b.text.startswith("apm not reporting") for b in ep.blockers)


def test_r1_17_v2_unknown_interval_is_unknown_availability():
    ref = Reference(sources={"apm": Source("apm", expected_reporting_interval=None)})
    ep = one(base_alerts(), ALIVE, 30, ref)
    assert any(b.text.startswith("Monitoring availability UNKNOWN for apm") for b in ep.blockers)


def test_r1_17_v2_interval_from_registry_allows_sparse_reports():
    ref = Reference(sources={"apm": Source("apm", timedelta(minutes=5)), "probe": Source("probe", timedelta(minutes=5))})
    sparse = beats(("apm", "probe"), 0, 60, every=5)
    assert one(base_alerts(), sparse, 30, ref).state is EpisodeState.RECOVERY_VALIDATED


# R1.17 V3: every problem source cleared, or registered stateless
def test_r1_17_v3_uncleared_source_blocks():
    alerts = base_alerts()[:3]  # probe never sends a recovery
    ep = one(alerts, ALIVE, 30)
    assert ep.uncleared_sources == ("probe",)
    assert any(b.text.startswith("probe reported the problem and has not cleared it") for b in ep.blockers)


def test_r1_17_v3_healthy_check_or_stateless_clears():
    alerts = base_alerts()[:3]
    healthy = ALIVE + [Heartbeat("XA", "xa-app01", "probe", at(10), healthy=True)]
    assert one(alerts, healthy, 30).state is EpisodeState.RECOVERY_VALIDATED
    ref = Reference(sources={"probe": Source("probe", stateless=True)})
    assert one(alerts, ALIVE, 30, ref).state is EpisodeState.RECOVERY_VALIDATED


# R1.17 V4: an unhealthy check after the recovery blocks (and is OBSERVED evidence)
def test_r1_17_v4_unhealthy_check_blocks():
    hbs = ALIVE + [Heartbeat("XA", "xa-app01", "synthetic-check", at(12), healthy=False)]
    ep = one(base_alerts(), hbs, 30)
    assert ep.state is EpisodeState.RECOVERY_DETECTED
    assert ep.unhealthy_checks[0].label is Label.OBSERVED
    assert "synthetic-check" in ep.unhealthy_checks[0].refs[0]


# R1.7 / R1.17 V5: confirmation by another source when the policy requires it
def test_r1_17_v5_confirmation_required():
    ref = Reference(policy=Policy(confirmation_required=True))
    only_apm = [alert("A1", 0, "Response time high", source="apm"), alert("A3", 5, "Response time normal", "INFO")]
    ep = one(only_apm, ALIVE, 30, ref)
    assert any(b.text.startswith("Confirmation required by policy") for b in ep.blockers)
    generic = ALIVE + [Heartbeat("XA", "xa-app01", "probe", at(8), healthy=True)]
    assert one(only_apm, generic, 30, ref).state is EpisodeState.RECOVERY_DETECTED  # generic check not allowed
    ref2 = Reference(policy=Policy(confirmation_required=True, generic_check_confirms=True))
    assert one(only_apm, generic, 30, ref2).state is EpisodeState.RECOVERY_VALIDATED
    assert one(base_alerts(), ALIVE, 30, ref).state is EpisodeState.RECOVERY_VALIDATED  # probe's recovery confirms


# R1.8 / R1.20 flapping: completed cycles counted at their first recovery
def _flaps():
    # R1.20 example: P 10:00, R 10:05, P 10:15, R 10:20, P 10:30, R 10:35 (minutes from 09:00 here: 60..95)
    out = []
    for n, m in enumerate((60, 75, 90)):
        out += [alert(f"P{n}", m, "Response time high"), alert(f"R{n}", m + 5, "Response time normal", "INFO")]
    return out


def test_r1_20_flapping_three_cycles_in_window():
    eps = episodes(_flaps(), beats(("apm",), 0, 130), 115)
    assert len(eps) == 1 and eps[0].flap_count == 2 and eps[0].flapping
    assert eps[0].display_state.endswith("(flapping)")


def test_r1_20_two_cycles_in_window_not_flapping():
    ep = episodes(_flaps(), beats(("apm",), 0, 130), 126)[0]
    assert ep.flap_count == 2 and not ep.flapping


def test_r1_20_p_r_p_r_p_is_two_cycles_not_flapping():
    alerts = _flaps()[:5]
    ep = episodes(alerts, beats(("apm",), 0, 130), 100)[0]
    assert ep.state is EpisodeState.ONGOING and ep.flap_count == 2 and not ep.flapping


def test_r1_20_multiple_recovery_sources_count_once():
    alerts = _flaps() + [alert("RX", 66, "Response time normal", "INFO", source="probe")]
    ep = episodes(alerts, beats(("apm", "probe"), 0, 130), 115)[0]
    assert ep.flap_count == 2 and ep.flapping


# R1.15 as_of handling
def test_r1_15_as_of_before_latest_alert_is_rejected():
    with pytest.raises(ValueError, match="earlier than the latest alert"):
        episodes(base_alerts(), ALIVE, 5)


def test_r1_15_heartbeats_after_as_of_are_ignored():
    late = beats(("apm", "probe"), 0, 9) + beats(("apm", "probe"), 31, 60)
    assert one(base_alerts(), late, 30).state is EpisodeState.RECOVERY_DETECTED


def test_r1_15_same_inputs_same_states_any_order():
    hbs = list(reversed(ALIVE))
    a = [e.to_dict() for e in episodes(base_alerts(), ALIVE, 30)]
    b = [e.to_dict() for e in episodes(list(reversed(base_alerts())), hbs, 30)]
    assert a == b


def test_one_country_only():
    mixed = base_alerts() + [alert("B1", 0, "Disk full", country="XB", resource="xb-app01")]
    with pytest.raises(ValueError, match="one country"):
        episodes(mixed, ALIVE, 30)


def test_episode_chaining_respects_gap():
    alerts = [alert("A1", 0, "Response time high"), alert("A2", 20, "Response time high"),
              alert("A3", 90, "Response time high")]
    eps = episodes(alerts, beats(("apm",), 0, 100), 100, cfg=LifecycleConfig(episode_gap=timedelta(minutes=30)))
    # A1 and A2 are separate groups 20 min apart: one episode. A3 starts 70 min later: a new episode.
    assert [len(e.problem_group_ids) for e in eps] == [2, 1]


def test_lifecycle_statements_follow_the_label_rule():
    eps = episodes(base_alerts()[:3], [Heartbeat("XA", "xa-app01", "x", at(7), healthy=False)], 9)
    stmts = [s for e in eps for s in e.blockers + e.unhealthy_checks]
    assert stmts and label_rule_problems(stmts) == []


# R3.7 and the hard rule "no LLM or network calls in the core"
@pytest.mark.parametrize("module", ["classify", "grouping", "lifecycle", "briefing", "review", "workflow",
                                    "ledger", "metrics", "labels", "models"])
def test_r3_7_core_modules_import_only_stdlib_and_cmon_without_network(module):
    import ast
    import importlib
    import sys
    from pathlib import Path
    mod = importlib.import_module(f"cmon.{module}")
    tree = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    assert names <= set(sys.stdlib_module_names) | {"cmon"}, names
    assert not names & {"socket", "urllib", "http", "ssl", "asyncio"}


def test_r3_7_full_path_opens_no_socket(monkeypatch):
    import socket
    from cmon.briefing import build_briefing, render_text
    from cmon.review import compute_tier, briefing_tier_input

    def boom(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    groups = group_alerts(base_alerts())
    render_text(build_briefing(groups))
    build_episodes(groups, ALIVE, Reference(), at(30))
    for i in build_briefing(groups).items:
        compute_tier(briefing_tier_input(i.group, i.recommendation))


def test_o_10_blocker_time_shows_full_iso_utc_date_when_not_the_as_of_date():
    # Recovery at 23:58 on the 15th, as_of on the 16th: the earlier time carries its date.
    from dataclasses import replace as _r
    alerts = [_r(a, timestamp=a.timestamp.replace(hour=23, minute=50 + n)) for n, a in enumerate(base_alerts()[:3])]
    late = [Heartbeat("XA", "xa-app01", s, alerts[0].timestamp.replace(hour=23, minute=40)) for s in ("apm", "probe")]
    as_of = alerts[-1].timestamp + timedelta(minutes=10)  # 00:02 on the 16th
    ep = build_episodes(group_alerts(alerts), late, Reference(), as_of)[0]
    texts = " | ".join(b.text for b in ep.blockers)
    # VD-F1 (Abd, R1.17 V2): A1 (apm, 23:50, a problem alert) is apm's last liveness report, later than
    # the 23:40 heartbeat; the time is still on another date than as_of, so it carries its date (O-10).
    assert "apm not reporting since 2026-01-15T23:50:00Z" in texts
    assert "runs until 00:07:00 UTC (15 min after the recovery at 2026-01-15T23:52:00Z)" in texts
