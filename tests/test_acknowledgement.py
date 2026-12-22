"""SD-7 group acknowledgement: review profiles, resolution, equivalence classes (W8d), Tala (Dev-2).

Generic synthetic ZZ data only; no demonstration names. Criteria: sprint-plan 9.7.1 (profile
fields, validation, strictest-wins, signature parts 1-10, chunks, eligibility, difference list,
classes_to_dict), 9.7.2 (FollowUpThresholds), R13.1-R13.3, R13.5, R13.11 (determinism), R16.1-R16.3.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone

import pytest

import refkit as K
from cmon.acknowledgement import (
    EvidenceClass, FollowUpThresholds, ResolvedProfile, classes_to_dict, equivalence_classes, resolve_profile,
    review_action_count,
)
from cmon.grouping import group_alerts
from cmon.models import Alert, Severity, SourceState
from cmon.reference import ImpactField, ReferenceDataError, parse_review_profiles, reference_from_documents

T0 = datetime(2026, 5, 4, 10, 0, tzinfo=timezone.utc)
IMPACT = ImpactField("txn_fail_pct", "failed transactions", 5.0, "gt")


def _cat():
    apps = [K.app("APP-ZZ-A", "TIER1", dictionary="DICT-ZZ-A",
                  fields=[{"field": "txn_fail_pct", "description": "d", "threshold": 5, "comparison": "gt"}]),
            K.app("APP-ZZ-B", "TIER3"), K.app("APP-ZZ-C", "TIER3")]
    comps = [K.comp("c-a", ["APP-ZZ-A"], category="database"), K.comp("c-b", ["APP-ZZ-B"]),
             K.comp("c-shared", ["APP-ZZ-B", "APP-ZZ-C"], category="storage")]
    return K.catalogue("ZZ", apps, comps, [("c-a", "c-shared", "uses_storage")])


def _dict():
    return K.dictionary("DICT-ZZ-A", "ZZ", [K.cond("pool", "resource_exhaustion", [["connection", "pool"]]),
                                            K.cond("err_rate", "error_rate", [["error", "rate"]])])


def _ref(profiles=None, global_profiles=None):
    return reference_from_documents("ZZ", catalogue=_cat(), dictionaries=[_dict()],
                                    global_policies=K.global_policies(),
                                    review_profiles=profiles, global_review_profiles=global_profiles)


def P(file="ZZ/review_profiles.json", doc=None, country="ZZ"):
    return parse_review_profiles(doc, file, country, catalogue=_ref().catalogue, dictionaries=_ref().dictionaries)


# --- loader and validation (9.7.1 field table) ---------------------------------------------


def test_profiles_load_with_defaults_and_are_hashable():
    ref = _ref(K.review_profiles("ZZ", [K.profile("RP-ZZ-A", "APP-ZZ-A", K.ack(True, "MAJOR"))]), K.global_profiles())
    rp = ref.review_profiles
    p = rp.for_application("APP-ZZ-A")
    assert p.profile_id == "RP-ZZ-A" and p.version == 1 and p.max_class_size == 20 and p.max_class_span_minutes == 60
    assert p.never_class_conditions == frozenset() and p.signature_attributes == () and not p.require_impact_evidence
    assert p.severity_step == 1 and (p.recurrence_count, p.recurrence_window_minutes) == (5, 60) and p.impact_step == {}
    assert rp.for_application("APP-ZZ-B").profile_id == "RP-GLOBAL"
    hash(p)
    assert any(v.startswith("review_profiles GLOBAL v1 (sha256:") for v in ref.versions())
    assert any(v.startswith("review_profiles ZZ v1 (sha256:") for v in ref.versions())


def test_no_profile_files_uses_a_built_in_conservative_global_default():
    ref = _ref()
    g = ref.review_profiles.for_application("APP-ZZ-A")
    assert g.application == "*" and g.max_severity is Severity.WARNING and g.enabled


@pytest.mark.parametrize("mutate,field", [
    (lambda d: d["profiles"][0]["acknowledgement"].update(max_severity="CRITICAL"), "acknowledgement.max_severity"),
    (lambda d: d["profiles"][0]["acknowledgement"].update(max_severity="LOUD"), "acknowledgement.max_severity"),
    (lambda d: d["profiles"][0]["acknowledgement"].pop("enabled"), "acknowledgement.enabled"),
    (lambda d: d["profiles"][0]["acknowledgement"].update(max_class_size=21), "acknowledgement.max_class_size"),
    (lambda d: d["profiles"][0]["acknowledgement"].update(max_class_size=1), "acknowledgement.max_class_size"),
    (lambda d: d["profiles"][0]["acknowledgement"].update(max_class_span_minutes=61),
     "acknowledgement.max_class_span_minutes"),
    (lambda d: d["profiles"][0]["acknowledgement"].update(signature_attributes=[f"a{i}" for i in range(11)]),
     "acknowledgement.signature_attributes"),
    (lambda d: d["profiles"][0]["acknowledgement"].update(colour="red"), "acknowledgement.colour"),
    (lambda d: d["profiles"][0].update(follow_up={"severity_step": 3}), "follow_up.severity_step"),
    (lambda d: d["profiles"][0].update(follow_up={"recurrence": {"count": 1, "window_minutes": 30}}),
     "follow_up.recurrence.count"),
    (lambda d: d["profiles"][0].update(follow_up={"recurrence": {"count": 3, "window_minutes": 4}}),
     "follow_up.recurrence.window_minutes"),
    (lambda d: d["profiles"][0].update(follow_up={"impact_step": {"other_field": "5"}}), "follow_up.impact_step"),
    (lambda d: d["profiles"][0].update(follow_up={"impact_step": {"txn_fail_pct": "-1"}}), "follow_up.impact_step"),
    (lambda d: d["profiles"][0].update(follow_up={"impact_step": {"txn_fail_pct": 5}}), "follow_up.impact_step"),
    (lambda d: d["profiles"][0].update(application="APP-ZZ-NOPE"), "application"),
    (lambda d: d["profiles"][0].update(application="*"), "application"),
    (lambda d: d["profiles"].append(K.profile("RP-ZZ-A", "APP-ZZ-B")), "profile_id"),
    (lambda d: d["profiles"].append(K.profile("RP-ZZ-A2", "APP-ZZ-A")), "application"),
    (lambda d: d.update(country="ZY"), "country"),
    (lambda d: d.update(extra=1), "extra"),
])
def test_r7_8_invalid_profile_names_file_and_field(mutate, field):
    d = K.review_profiles("ZZ", [K.profile("RP-ZZ-A", "APP-ZZ-A")])
    mutate(d)
    with pytest.raises(ReferenceDataError) as e:
        P(doc=d)
    assert str(e.value).startswith("ZZ/review_profiles.json: ") and field in str(e.value)


def test_global_file_holds_exactly_rp_global_with_star():
    with pytest.raises(ReferenceDataError, match="RP-GLOBAL"):
        _ref(global_profiles=K.review_profiles(None, [K.profile("RP-OTHER", "*")]))
    bad = K.global_profiles()
    bad["country"] = "ZZ"
    with pytest.raises(ReferenceDataError, match="country"):
        _ref(global_profiles=bad)


def test_unknown_never_class_condition_is_a_lint_warning():
    d = K.review_profiles("ZZ", [K.profile("RP-ZZ-A", "APP-ZZ-A", K.ack(never_class_conditions=["pool", "nope_x"]))])
    ref = _ref(d)
    assert any("never_class_conditions" in w and "nope_x" in w for w in ref.warnings)
    assert not any("'pool'" in w for w in ref.warnings if "never_class" in w)


def test_only_approved_profile_files_load():
    d = K.review_profiles("ZZ", [K.profile("RP-ZZ-A", "APP-ZZ-A")])
    d["approval"]["status"] = "DRAFT"
    with pytest.raises(ReferenceDataError, match="approval.status"):
        _ref(d)


# --- resolution: strictest wins (9.7.1) -------------------------------------------------------


def _rp():
    return _ref(K.review_profiles("ZZ", [
        K.profile("RP-ZZ-B", "APP-ZZ-B", K.ack(True, "MAJOR", never_class_conditions=["pool"], max_class_size=10,
                                                max_class_span_minutes=30, signature_attributes=["error_code"]),
                  {"severity_step": 2, "recurrence": {"count": 10, "window_minutes": 60}}),
        K.profile("RP-ZZ-C", "APP-ZZ-C", K.ack(False, "MINOR", max_class_size=15, require_impact_evidence=True,
                                                signature_attributes=["tablespace"]),
                  {"severity_step": 1, "recurrence": {"count": 3, "window_minutes": 30}}),
    ]), K.global_profiles()).review_profiles


def test_resolve_strictest_per_field_and_cites_profiles():
    r = resolve_profile(_rp(), ["APP-ZZ-C", "APP-ZZ-B"])
    assert isinstance(r, ResolvedProfile)
    assert r.enabled is False and r.max_severity is Severity.MINOR and r.max_class_size == 10
    assert r.max_class_span_minutes == 30 and r.require_impact_evidence is True
    assert r.never_class_conditions == frozenset({"pool"}) and r.signature_attributes == ("error_code", "tablespace")
    assert r.profiles == (("RP-ZZ-B", 1), ("RP-ZZ-C", 1))
    assert r.source_of("max_severity") == "RP-ZZ-C v1" and r.source_of("max_class_size") == "RP-ZZ-B v1"
    fu = r.follow_up
    assert isinstance(fu, FollowUpThresholds)
    assert fu.severity_step == 1 and fu.recurrence_count == 3 and fu.recurrence_window_minutes == 60


def test_resolve_order_independent_and_unmapped_uses_global():
    rp = _rp()
    assert resolve_profile(rp, ["APP-ZZ-B", "APP-ZZ-C"]) == resolve_profile(rp, ["APP-ZZ-C", "APP-ZZ-B"])
    g = resolve_profile(rp, [])
    assert g.profiles == (("RP-GLOBAL", 1),) and g.max_severity is Severity.WARNING
    mixed = resolve_profile(rp, ["APP-ZZ-A", "APP-ZZ-B"])  # A has no profile: global applies for A
    assert mixed.max_severity is Severity.WARNING and ("RP-GLOBAL", 1) in mixed.profiles


def test_impact_step_lowest_per_field():
    rp = _ref(K.review_profiles("ZZ", [K.profile("RP-ZZ-A", "APP-ZZ-A", follow_up={"impact_step": {"txn_fail_pct": "2.5"}})]),
              K.global_profiles()).review_profiles
    r = resolve_profile(rp, ["APP-ZZ-A"])
    assert r.follow_up.impact_step == {"txn_fail_pct": "2.5"}
    assert r.follow_up.to_dict()["impact_step"] == {"txn_fail_pct": "2.5"}
    json.dumps(r.follow_up.to_dict())


# --- equivalence classes ------------------------------------------------------------------------


def A(aid, minute, kind="pool", sev=Severity.WARNING, source="mon-a", rid="c-a", state=None, **kw):
    title = {"pool": "Connection pool exhausted", "err": "Error rate high", "odd": "Widget anomaly"}.get(kind, kind)
    return Alert(alert_id=aid, timestamp=T0 + timedelta(minutes=minute), country="ZZ", resource_id=rid, source=source,
                 category={"c-a": "database", "c-shared": "storage"}.get(rid, "application"), severity=sev,
                 title=title, state=state, **kw)


def classes_for(alerts, ref=None, profile=None, impact=(IMPACT,)):
    ref = ref or _ref(global_profiles=K.global_profiles("MAJOR"))
    groups = group_alerts(alerts, None, reference={"ZZ": ref})
    profile = profile or resolve_profile(ref.review_profiles, ["APP-ZZ-A"])
    out = {}
    for g in groups:
        out[g.group_id] = equivalence_classes(g, profile, impact)
    return groups, out


def one_group(alerts, **kw):
    groups, out = classes_for(alerts, **kw)
    assert len(groups) == 1, [g.alert_ids for g in groups]
    return out[groups[0].group_id]


def test_identical_repeats_form_one_eligible_class():
    cls = one_group([A("x1", 0), A("x2", 1), A("x3", 2)])
    assert len(cls) == 1 and isinstance(cls[0], EvidenceClass)
    c = cls[0]
    assert c.eligible and c.ineligible_reasons == () and c.chunk_index == 0
    assert c.representative_alert_id == "x1" and c.member_alert_ids == ("x1", "x2", "x3")
    assert review_action_count(cls) == 1


@pytest.mark.parametrize("change", [
    dict(source="mon-b"),                                  # 2 source
    dict(sev=Severity.MINOR),                              # 3 severity
    dict(attributes=(("txn_fail_pct", "9"),)),             # 6 impact status (above)
    dict(attributes=(("txn_fail_pct", "1"),)),             # 6 impact status (at or below)
    dict(attributes=(("txn_fail_pct", "n/a"),)),           # 6 impact status (not numeric)
    dict(description="Pool on node 2"),                    # 8 description
    dict(location="rack 7"),                               # 9 location
])
def test_each_signature_part_splits_the_class(change):
    cls = one_group([A("x1", 0), A("x2", 1, **change)])
    assert len(cls) == 2 and all(len(c.member_alert_ids) == 1 for c in cls)


def test_title_digits_and_condition_and_state_split():
    # 5: digits kept ("port 12" vs "port 13"); unmatched condition uses the token set (4)
    cls = one_group([A("x1", 0, "Pool exhausted connection port 12"), A("x2", 1, "Pool exhausted connection port 13")])
    assert len(cls) == 2
    cls = one_group([A("x1", 0, "Connection  POOL exhausted"), A("x2", 1, "connection pool exhausted")])
    assert len(cls) == 1  # case and whitespace normalised
    cls = one_group([A("x1", 0, state=SourceState.PROBLEM), A("x2", 1)])  # 7 state
    assert len(cls) == 2


def test_signature_attributes_part_10_only_when_named():
    alerts = [A("x1", 0, attributes=(("error_code", "E1"), ("retry_count", "2"))),
              A("x2", 1, attributes=(("error_code", "E2"), ("retry_count", "4")))]
    assert len(one_group(alerts)) == 1
    ref = _ref(K.review_profiles("ZZ", [K.profile("RP-ZZ-A", "APP-ZZ-A", K.ack(signature_attributes=["error_code"]))]),
               K.global_profiles())
    assert len(one_group(alerts, ref=ref)) == 2


def test_member_differences_list_every_non_signature_field():
    alerts = [A("x1", 0, attributes=(("retry_count", "2"),)), A("x2", 1, attributes=(("retry_count", "4"),)),
              A("x3", 2, "CONNECTION pool exhausted")]
    (c,) = one_group(alerts)
    texts = [d.text for d in c.member_differences]
    assert "x2: attribute retry_count 4, representative 2" in texts
    assert "x3: title 'CONNECTION pool exhausted', representative 'Connection pool exhausted'" in texts
    assert "x3: attribute retry_count absent, representative 2" in texts
    assert all(not t.startswith("x1:") for t in texts)


def test_unclassified_is_never_equivalent():
    from cmon.classify import EventType
    # A negated recovery phrase is UNCLASSIFIED or problem depending on the vocabulary; force via a stub group.
    alerts = [A("u1", 0, "odd"), A("u2", 1, "odd")]
    groups = group_alerts(alerts, None, reference={"ZZ": _ref()})
    g = groups[0]
    from dataclasses import replace
    cls = tuple(replace(c, event_type=EventType.UNCLASSIFIED) for c in g.classifications)
    g2 = replace(g, classifications=cls)
    out = equivalence_classes(g2, resolve_profile(_ref().review_profiles, ["APP-ZZ-A"]), ())
    assert len(out) == 2 and not any(c.eligible for c in out)
    assert all(any("UNCLASSIFIED" in r for r in c.ineligible_reasons) for c in out)


def test_classes_stay_inside_one_group():
    groups, out = classes_for([A("x1", 0), A("y1", 0, rid="c-b")])
    assert len(groups) == 2 and all(len(v) == 1 for v in out.values())


# --- eligibility -------------------------------------------------------------------------------


def _prof(**ack_kw):
    ref = _ref(K.review_profiles("ZZ", [K.profile("RP-ZZ-A", "APP-ZZ-A", K.ack(**ack_kw))]), K.global_profiles())
    return resolve_profile(ref.review_profiles, ["APP-ZZ-A"])


def test_severity_above_ceiling_gives_classes_of_one_with_reason():
    cls = one_group([A("x1", 0, sev=Severity.CRITICAL), A("x2", 1, sev=Severity.CRITICAL)], profile=_prof())
    assert len(cls) == 2 and not any(c.eligible for c in cls)
    assert cls[0].ineligible_reasons == ("reviewed individually: severity CRITICAL above MAJOR (RP-ZZ-A v1)",)


def test_critical_is_never_class_eligible_even_under_a_wide_profile():
    # max_severity cannot be CRITICAL (load error), so CRITICAL is always above the ceiling.
    cls = one_group([A("x1", 0, sev=Severity.CRITICAL), A("x2", 1, sev=Severity.CRITICAL)], profile=_prof(max_severity="MAJOR"))
    assert review_action_count(cls) == 2


def test_disabled_and_never_class_and_impact_required():
    off = one_group([A("x1", 0), A("x2", 1)], profile=_prof(enabled=False))
    assert len(off) == 2 and "reviewed individually: acknowledgement disabled (RP-ZZ-A v1)" in off[0].ineligible_reasons
    nc = one_group([A("x1", 0), A("x2", 1)], profile=_prof(never_class_conditions=["pool"]))
    assert len(nc) == 2 and nc[0].ineligible_reasons == (
        "reviewed individually: condition pool is always reviewed individually (RP-ZZ-A v1)",)
    req = _prof(require_impact_evidence=True)
    missing = one_group([A("x1", 0), A("x2", 1)], profile=req)
    assert len(missing) == 2 and "txn_fail_pct absent" in missing[0].ineligible_reasons[0]
    ok = one_group([A("x1", 0, attributes=(("txn_fail_pct", "1"),)), A("x2", 1, attributes=(("txn_fail_pct", "1"),))],
                   profile=req)
    assert len(ok) == 1 and ok[0].eligible
    none_configured = one_group([A("x1", 0), A("x2", 1)], profile=req, impact=())
    assert len(none_configured) == 2 and "no customer-impact field configured" in none_configured[0].ineligible_reasons[0]


def test_reasons_accumulate_for_one_alert():
    cls = one_group([A("x1", 0, sev=Severity.CRITICAL)], profile=_prof(enabled=False, never_class_conditions=["pool"]))
    assert len(cls[0].ineligible_reasons) == 3


def test_size_and_span_chunks():
    alerts = [A(f"x{i:02d}", i * 0.1) for i in range(5)]
    cls = one_group(alerts, profile=_prof(max_class_size=2))
    assert [c.member_alert_ids for c in cls] == [("x00", "x01"), ("x02", "x03"), ("x04",)]
    assert [c.chunk_index for c in cls] == [0, 1, 2] and len({c.class_key for c in cls}) == 1
    alerts = [A("s1", 0), A("s2", 3), A("s3", 4.5)]  # anchored on the first member
    cls = one_group(alerts, profile=_prof(max_class_span_minutes=3))
    assert [c.member_alert_ids for c in cls] == [("s1", "s2"), ("s3",)]


def test_order_representative_and_shuffle_determinism():
    alerts = [A("b2", 0), A("a9", 0), A("c1", 1, sev=Severity.MINOR), A("d1", 2, source="mon-b")]
    want = json.dumps(classes_to_dict(one_group(alerts)), sort_keys=True)
    cls = one_group(alerts)
    assert cls[0].representative_alert_id == "a9"  # same time: lower ID
    reps = [c.representative_alert_id for c in cls]
    assert reps == ["a9", "c1", "d1"]
    for seed in range(20):
        a2 = alerts[:]
        random.Random(seed).shuffle(a2)
        assert json.dumps(classes_to_dict(one_group(a2)), sort_keys=True) == want


def test_every_alert_in_exactly_one_class_and_classes_to_dict_is_canonical_json():
    from cmon.ledger import canonical_json
    alerts = [A("x1", 0), A("x2", 1, sev=Severity.CRITICAL), A("x3", 2), A("x4", 3, source="mon-b")]
    cls = one_group(alerts)
    ids = [i for c in cls for i in c.member_alert_ids]
    assert sorted(ids) == ["x1", "x2", "x3", "x4"] and len(ids) == len(set(ids))
    d = classes_to_dict(cls)
    canonical_json(d)
    assert set(d[0]) == {"group_id", "class_key", "chunk_index", "representative_alert_id", "member_alert_ids",
                         "eligible", "ineligible_reasons", "member_differences", "signature"}
    assert [p[0] for p in d[0]["signature"]] == ["event_type", "source", "severity", "condition", "title",
                                                 "customer_impact", "state", "description", "location", "attributes"]


def test_evidence_class_and_resolved_profile_are_hashable():
    cls = one_group([A("x1", 0, attributes=(("txn_fail_pct", "1"),)), A("x2", 1, attributes=(("txn_fail_pct", "1"),))])
    hash(cls[0])
    hash(_prof())


# --- convenience over reference data, and the demonstration counts (9.7.1 design estimate) ------


def test_classes_for_group_resolves_profile_and_impact_from_reference():
    from cmon.acknowledgement import classes_for_group, profile_for_group
    ref = _ref(K.review_profiles("ZZ", [K.profile("RP-ZZ-B", "APP-ZZ-B", K.ack(True, "MINOR"))]), K.global_profiles())
    groups = group_alerts([A("s1", 0, rid="c-shared", sev=Severity.MINOR), A("s2", 1, rid="c-shared", sev=Severity.MINOR)],
                          None, reference={"ZZ": ref})
    g = groups[0]
    # c-shared serves B and C, and c-a (APP-ZZ-A) depends on it: B's profile, plus RP-GLOBAL for A and C.
    prof = profile_for_group(g, ref)
    assert prof.profiles == (("RP-GLOBAL", 1), ("RP-ZZ-B", 1)) and prof.max_severity is Severity.WARNING
    cls = classes_for_group(g, ref)
    assert len(cls) == 2 and cls[0].ineligible_reasons == ("reviewed individually: severity MINOR above WARNING "
                                                           "(RP-GLOBAL v1)",)


@pytest.mark.parametrize("snapshot,country,actions,alerts", [
    ("T1", "XA", 13, 19), ("T2", "XA", 20, 26), ("T1", "XB", 2, 2), ("T2", "XB", 3, 3)])
def test_demonstration_review_actions_match_the_design_estimate(snapshot, country, actions, alerts):
    from cmon.acknowledgement import classes_for_group
    from cmon.intelligence import analyse
    from cmon.mobile_scenario import load_bundle
    b = load_bundle(snapshot)
    rep = analyse(b.alerts, b.heartbeats, b.reference, b.as_of)[country]
    cls = [c for g in rep.groups for c in classes_for_group(g, b.reference[country])]
    ids = [i for c in cls for i in c.member_alert_ids]
    assert sorted(ids) == sorted(a.alert_id for a in b.alerts if a.country == country)  # exactly one class each
    assert (review_action_count(cls), len(ids)) == (actions, alerts)
