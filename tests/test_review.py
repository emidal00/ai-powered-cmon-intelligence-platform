"""Review tiers (I-10): R3.1-R3.5, R3.13, R3.14, R3.18, BA-22."""

from dataclasses import replace

import pytest

from cmon.briefing import Recommendation as Rec
from cmon.grouping import group_alerts
from cmon.labels import Label, label_rule_problems
from cmon.lifecycle import build_episodes
from cmon.review import (ReviewConfig, ReviewTier, TierInput, compute_tier, conflict_signals,
                         highlighted_alert_ids, override_direction)

from cmon.models import Category
from cmon.vocabulary import BASE_VOCABULARY, ConditionDef

from dev1_stubs import Reference, alert, beats

COND = ConditionDef(condition_id="COND-RT", name="Response time high", condition_class="performance",
                    cause_hint="effect", match_tokens=(frozenset({"response", "time"}),), codes=(),
                    categories=(Category.APPLICATION,), hint_overridden=False, source_ref="DICT-TEST v1")


class DictRef(Reference):
    def vocabulary_for(self, resource_id):
        return replace(BASE_VOCABULARY, conditions=(COND,), has_application_dictionary=True)


def ti(alerts, rec=Rec.MONITOR, episodes=(), reference=None, **kw):
    groups = tuple(group_alerts(alerts, reference=reference))
    base = dict(country="XA", situation_key="S1", groups=groups, episodes=tuple(episodes), recommendation=rec,
                group_recommendations={g.group_id: rec for g in groups}, effective_criticality="TIER3",
                mapped=True, single_episode=True, all_conditions_matched=True, mixed_criticality_components=(),
                missing_codes=frozenset(), customer_impact_observed=False, long_running=False,
                shared_infrastructure=False)
    base.update(kw)
    return TierInput(**base)


QUIET = [alert("W1", 0, "Response time high", "WARNING"), alert("W2", 1, "Response time high", "WARNING")]


def test_r3_18_tier_operator_texts():
    assert [t.operator_text for t in ReviewTier] == ["Quick review", "Key-evidence review", "Full review"]


def test_r3_2_tier_a_when_every_condition_holds():
    tier, reasons = compute_tier(ti(QUIET, reference={"XA": DictRef()}))
    assert tier is ReviewTier.A and reasons[0].text == "Every quick-review condition holds"
    assert "pending D3" not in reasons[0].text  # removed by sprint-plan 9.7.1


def test_r3_14_unmatched_condition_alert_makes_tier_b():
    # Without a dictionary condition, the alerts have class "unknown": tier B even if the flag says matched.
    tier, reasons = compute_tier(ti(QUIET))
    assert tier is ReviewTier.B and any("No dictionary condition matched for W1, W2" in r.text for r in reasons)


def test_r3_14_two_conditions_make_tier_b():
    alerts = QUIET + [alert("X1", 0, "Disk usage high", "WARNING", resource="xa-app02")]
    cond2 = replace(COND, condition_id="COND-DISK", match_tokens=(frozenset({"filesystem", "usage"}),))

    class TwoRef(Reference):
        def vocabulary_for(self, resource_id):
            return replace(BASE_VOCABULARY, conditions=(COND, cond2), has_application_dictionary=True)
    tier, reasons = compute_tier(ti(alerts, reference={"XA": TwoRef()}))
    assert tier is ReviewTier.B and any(r.text == "More than one condition" for r in reasons)


@pytest.mark.parametrize("change,needle", [
    (dict(effective_criticality="TIER1"), "Criticality TIER1"),
    (dict(mapped=False, effective_criticality="UNKNOWN"), "not mapped"),
    (dict(single_episode=False), "Not a single episode"),
    (dict(all_conditions_matched=False), "matched"),
    (dict(missing_codes=frozenset({"M2"})), "Missing information M2"),
])
def test_r3_3_tier_b_when_a_condition_fails(change, needle):
    tier, reasons = compute_tier(ti(QUIET, **change))
    assert tier is ReviewTier.B and any(needle in r.text for r in reasons)


def test_r3_3_tier_b_for_minor_and_for_bursts_and_unclassified():
    assert compute_tier(ti([alert("M1", 0, "Disk high", "MINOR")]))[0] is ReviewTier.B
    many = [alert(f"W{n:02d}", n * 0.1, "Response time high", "WARNING") for n in range(5)]
    assert compute_tier(ti(many), ReviewConfig(burst_threshold=4))[0] is ReviewTier.B
    unc = [alert("U1", 0, "Latency normal but error rate high", "WARNING")]
    tier, reasons = compute_tier(ti(unc))
    assert tier is ReviewTier.B and any("UNCLASSIFIED alert: U1" in r.text for r in reasons)


def test_r3_4_tier_c_triggers():
    assert compute_tier(ti([alert("C1", 0, "Pool exhausted", "CRITICAL")]))[0] is ReviewTier.C
    assert compute_tier(ti(QUIET, rec=Rec.CALL_ADMINISTRATOR))[0] is ReviewTier.C
    major = [alert("M1", 0, "Pool exhausted", "MAJOR")]
    assert compute_tier(ti(major, effective_criticality="UNKNOWN", mapped=False))[0] is ReviewTier.C
    for flag in ("customer_impact_observed", "long_running", "shared_infrastructure"):
        assert compute_tier(ti(QUIET, **{flag: True}))[0] is ReviewTier.C


def test_r3_14_recovery_only_group_major_is_tier_c():
    # A MAJOR "back to normal" is UNCLASSIFIED (severity guard); a state=OK MAJOR alert is a recovery.
    rec = [alert("R1", 0, "Disk", "MAJOR", state="OK")]
    tier, reasons = compute_tier(ti(rec, rec=Rec.NO_ACTION))
    assert tier is ReviewTier.C and any("Recovery-only group" in r.text for r in reasons)


# Conflict signals: one test each (R3.4)
def test_r3_4_signal_1_severity_spread():
    alerts = [alert("A1", 0, "Response time high", "WARNING", source="apm"),
              alert("A2", 1, "Response time high", "MAJOR", source="probe")]
    sig = conflict_signals(ti(alerts))
    assert [s.code for s in sig] == ["SIG1"] and "A1" in sig[0].refs and "A2" in sig[0].refs


def test_r3_4_signal_2_interleaved_recovery():
    alerts = [alert("P1", 0, "Response time high", "WARNING"), alert("R1", 5, "Response time normal", "INFO"),
              alert("P2", 10, "Response time high", "WARNING")]
    eps = build_episodes(group_alerts(alerts), beats(("apm",), 0, 20), Reference(), alerts[-1].timestamp)
    assert "SIG2" in [s.code for s in conflict_signals(ti(alerts, episodes=eps))]


def test_r3_4_signal_3_leading_candidate_lower_than_another_group():
    alerts = [alert("A1", 0, "Disk high", "WARNING", resource="xa-db01"),
              alert("B1", 0, "Pool exhausted", "MAJOR", resource="xa-app01")]
    groups = group_alerts(alerts)
    lead = next(g.group_id for g in groups if g.resource_id == "xa-db01")
    other = next(g.group_id for g in groups if g.resource_id == "xa-app01")
    t = ti(alerts, group_recommendations={lead: Rec.MONITOR, other: Rec.CALL_ADMINISTRATOR},
           leading_group_ids=(lead,))
    assert "SIG3" in [s.code for s in conflict_signals(t)]


def test_r3_4_signal_4_uncleared_source():
    alerts = [alert("P1", 0, "Response time high", "WARNING", source="apm"),
              alert("P2", 1, "Response time high", "WARNING", source="probe"),
              alert("R1", 5, "Response time normal", "INFO", source="apm")]
    eps = build_episodes(group_alerts(alerts), beats(("apm", "probe"), 0, 30), Reference(), alerts[-1].timestamp)
    sig = [s for s in conflict_signals(ti(alerts, episodes=eps)) if s.code == "SIG4"]
    assert sig and "probe" in sig[0].text


def test_r3_4_signal_5_mixed_criticality():
    assert [s.code for s in conflict_signals(ti(QUIET, mixed_criticality_components=("xa-db01",)))] == ["SIG5"]


def test_r3_1_every_reason_is_derived_and_cites():
    alerts = [alert("C1", 0, "Pool exhausted", "CRITICAL"), alert("U1", 1, "Pool not back to normal", "CRITICAL")]
    for t in (ti(alerts, rec=Rec.CALL_ADMINISTRATOR), ti(QUIET, single_episode=False), ti(QUIET)):
        _, reasons = compute_tier(t)
        assert reasons and all(r.label is Label.DERIVED for r in reasons)
        assert label_rule_problems(reasons) == []


def test_r3_13_override_direction():
    assert override_direction(Rec.CALL_ADMINISTRATOR, Rec.MONITOR) == "down"
    assert override_direction(Rec.MONITOR, Rec.NO_ACTION) == "down"
    assert override_direction(Rec.NO_ACTION, Rec.CALL_ADMINISTRATOR) == "up"
    assert override_direction(Rec.MONITOR, Rec.MONITOR) == "none"


def test_ba_22_highlighted_alerts():
    alerts = [alert("A1", 0, "Pool exhausted", "MINOR", source="apm"),
              alert("A2", 1, "Pool exhausted", "MAJOR", source="apm"),
              alert("A3", 2, "Pool exhausted", "MINOR", source="probe"),
              alert("A4", 3, "Pool exhausted", "MINOR", source="probe"),
              alert("R1", 6, "Pool back to normal", "INFO", source="apm")]
    groups = group_alerts(alerts)
    lead = next(g for g in groups if not g.is_recovery).lead_alert.alert_id
    got = highlighted_alert_ids(groups)
    assert set(got) == {lead, "A2", "A3", "R1"} and "A4" not in got
    assert list(got) == sorted(got, key=lambda i: next(a.timestamp for a in alerts if a.alert_id == i))


def test_compute_tier_is_deterministic():
    t = ti(QUIET, single_episode=False)
    assert compute_tier(t) == compute_tier(replace(t))


def test_9_7_1_review_re_exports_the_equivalence_class_names():
    import cmon.acknowledgement as ack
    import cmon.review as review
    for name in ("equivalence_classes", "EvidenceClass", "classes_to_dict", "classes_for_group", "resolve_profile",
                 "FollowUpThresholds"):
        assert getattr(review, name) is getattr(ack, name)
    assert not hasattr(review, "TIER_A_NOTE")
