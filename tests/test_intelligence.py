"""Per-country report: assembly, labels, explanation, missing information (I-11), Tala (Dev-2).

Generic synthetic topology (``ZZ``/``ZY``), no scenario names. Dev-1's
grouping/lifecycle/briefing/review come from the branch, or from the test-only
stand-ins while they are missing.

Criteria: R9.1-R9.4, R9.6, R9.8-R9.12, R3.6, R4.4, R4.6, R10.1, R10.6, R10.7, R3.7 (no
network), R8.2 / sprint-plan section 7 determinism, R8.4 forbidden phrases.
"""

from __future__ import annotations

import json
import random
import socket
from datetime import datetime, timedelta, timezone

import pytest

import refkit as K
from cmon.intelligence import (
    HEADINGS, NO_GAPS, IntelligenceConfig, all_statements, analyse, assessment_snapshot, forbidden_phrases_in, headed_statements,
    parse_impact_value, render_report_text, report_to_dict, situations_view,
)
from cmon.labels import label_rule_problems
from cmon.models import Alert, Heartbeat, Severity, SourceState
from cmon.reference import reference_from_documents

pytestmark = pytest.mark.usefixtures("standin_pipeline")

T0 = datetime(2026, 5, 4, 10, 0, tzinfo=timezone.utc)
TITLE = {"disk": "Disk wait high", "read": "Read latency high", "err": "Error rate high",
         "pool": "Connection pool exhausted", "misc": "Widget anomaly"}
CAT = {"c-app": "application", "c-svc": "application", "c-db": "database", "c-host": "server",
       "c-stor": "storage", "c-cache": "application", "c-rpt": "server", "lab-1": "server"}
IMPACT = {"field": "txn_fail_pct", "description": "failed transactions, percent", "threshold": 5, "comparison": "gt"}


def make_ref(country="ZZ", impact=True, owners=True, cache_monitored=False, rpt_dict=True, edges_extra=(),
             review_profiles=None, global_review_profiles=None, ownership=None, policies=None, services=()):
    apps = [K.app(f"APP-{country}-MB", "TIER1", dictionary=f"DICT-{country}-MB", facing=True,
                  fields=[IMPACT] if impact else []),
            K.app(f"APP-{country}-RP", "TIER3", dictionary=f"DICT-{country}-RP" if rpt_dict else None)]
    mb = f"APP-{country}-MB"
    comps = [K.comp(r, [mb], category=CAT[r], monitored_by=["mon-a", "mon-b"]) for r in ("c-app", "c-svc", "c-db",
                                                                                         "c-host", "c-stor")]
    comps.append(K.comp("c-cache", [mb], category="application", monitored_by=["mon-a"] if cache_monitored else []))
    comps.append(K.comp("c-rpt", [f"APP-{country}-RP"], category="server"))
    if not owners:
        comps[2]["owner_team"] = None
        comps[2]["oncall_ref"] = None
    for k in comps:
        if ownership and k["resource_id"] in ownership:
            k["ownership_verification"] = ownership[k["resource_id"]]
    edges = [("c-app", "c-svc", "calls"), ("c-svc", "c-db", "stores_in"), ("c-svc", "c-cache", "calls"),
             ("c-db", "c-host", "runs_on"), ("c-host", "c-stor", "uses_storage")] + list(edges_extra)
    dicts = [K.dictionary(f"DICT-{country}-MB", country, [
        K.cond("disk_wait", "resource_saturation", [["filesystem", "wait"]]),
        K.cond("read_latency", "latency", [["read", "latency"]]),
        K.cond("err_rate", "error_rate", [["error", "rate"]]),
        K.cond("pool", "resource_exhaustion", [["connection", "pool"]])])]
    if rpt_dict:
        dicts.append(K.dictionary(f"DICT-{country}-RP", country, [K.cond("fs_usage", "capacity",
                                                                         [["filesystem", "usage"]])]))
    return reference_from_documents(
        country, catalogue=K.catalogue(country, apps, comps, edges, services=services), dictionaries=dicts,
        sources=K.sources(country, [("mon-a", 1, False), ("mon-b", 1, False)]), global_policies=K.global_policies(),
        policies=K.policies(country, policies) if policies else None, review_profiles=review_profiles, global_review_profiles=global_review_profiles)


def A(aid, minute, rid, kind, sev=Severity.MAJOR, source="mon-a", state=None, country="ZZ", attrs=()):
    return Alert(alert_id=aid, timestamp=T0 + timedelta(minutes=minute), country=country, resource_id=rid,
                 source=source, category=CAT.get(rid, "application"), severity=sev, title=TITLE.get(kind, kind),
                 state=state, attributes=attrs)


def beats(country="ZZ", until=60, resources=("c-app", "c-svc", "c-db", "c-host", "c-stor", "c-rpt"),
          sources=("mon-a",)):
    return [Heartbeat(country, r, s, T0 + timedelta(minutes=m)) for r in resources for s in sources
            for m in range(-5, until + 1)]


def cascade(country="ZZ", crit=False):
    return [A("a1", 0, "c-stor", "read", country=country), A("a2", 1, "c-host", "disk", country=country),
            A("a3", 2, "c-db", "pool", Severity.CRITICAL if crit else Severity.MAJOR, country=country),
            A("a4", 3, "c-svc", "err", country=country), A("a5", 4, "c-app", "err", country=country)]


def report(alerts, ref=None, hb=None, as_of=None, **kw):
    ref = ref or make_ref()
    hb = beats() if hb is None else hb
    return analyse(alerts, hb, {ref.country: ref}, as_of, **kw)[ref.country]


def main(rep):
    return max(rep.assessments, key=lambda a: len(a.situation.episode_ids))


def codes(stmts):
    return [s.code for s in stmts]


# --- R9.11, R4.6, R3.6: headings and labels -----------------------------------------------


def test_r9_11_r4_6_every_situation_has_the_nine_headings_in_order_never_empty():
    rep = report(cascade() + [A("u1", 2, "lab-1", "misc")])
    for a in rep.assessments:
        headed = headed_statements(a)
        assert [t for t, _ in headed] == list(HEADINGS)
        assert all(stmts for _, stmts in headed)
    text = render_report_text(rep)
    assert text.count("-- Probable root cause candidates (INFERRED, not a verified cause)") == len(rep.assessments)


def test_r3_6_every_line_has_one_label_and_cites_per_the_label_rule():
    rep = report(cascade(crit=True) + [A("u1", 2, "lab-1", "misc")])
    stmts = all_statements(rep)
    assert stmts and label_rule_problems(stmts) == []
    for line in render_report_text(rep).splitlines():
        if line.startswith("   "):
            assert line.strip().split("]")[0] in ("[OBSERVED", "[DERIVED", "[INFERRED", "[UNKNOWN")


def test_r8_4_no_forbidden_phrase_in_any_output():
    rep = report(cascade(crit=True))
    assert forbidden_phrases_in(render_report_text(rep)) == []
    assert forbidden_phrases_in(json.dumps(report_to_dict(rep))) == []


# --- R9.6: header ---------------------------------------------------------------------------


def test_r9_6_header_shows_as_of_config_versions_environment_ignored_heartbeats_and_tag():
    hb = beats(until=90)
    rep = report(cascade(), hb=hb, as_of={"ZZ": T0 + timedelta(minutes=30)})
    text = render_report_text(rep)
    assert "as_of 2026-05-04T10:30:00+00:00" in text and "environment synthetic" in text
    assert "catalogue ZZ-CAT-1 (sha256:" in text and "policy POL-GLOBAL v1 (sha256:" in text
    assert "Config correlation: window 10 min" in text and "pending D18" in text
    ignored = sum(1 for h in hb if h.timestamp > T0 + timedelta(minutes=30))
    assert rep.ignored_heartbeats == ignored > 0 and f"Heartbeats after as_of ignored: {ignored}" in text
    assert "Totals (synthetic test result, ZZ only)" in text


# --- R10.1, R10.6, R10.7: per-country --------------------------------------------------------


def test_r10_1_r10_7_one_report_per_country_with_its_own_totals():
    zz, zy = make_ref("ZZ"), make_ref("ZY")
    alerts = cascade("ZZ") + cascade("ZY")[:2]
    alerts = [a if a.country == "ZZ" else Alert(**{**a.__dict__, "alert_id": "y" + a.alert_id}) for a in alerts]
    reps = analyse(alerts, beats("ZZ") + beats("ZY"), {"ZZ": zz, "ZY": zy})
    assert sorted(reps) == ["ZY", "ZZ"]
    assert reps["ZZ"].totals["alerts"] == 5 and reps["ZY"].totals["alerts"] == 2
    for c, r in reps.items():
        d = json.dumps(report_to_dict(r))
        other = "ZY" if c == "ZZ" else "ZZ"
        assert f'"{other}' not in d and f"APP-{other}" not in d


def test_r10_6_adding_an_alert_in_another_country_never_changes_this_countrys_output():
    zz, zy = make_ref("ZZ"), make_ref("ZY")
    base = analyse(cascade("ZZ"), beats("ZZ"), {"ZZ": zz, "ZY": zy})["ZZ"]
    more = analyse(cascade("ZZ") + [A("y1", 3, "c-db", "pool", Severity.CRITICAL, country="ZY")],
                   beats("ZZ") + beats("ZY"), {"ZZ": zz, "ZY": zy})["ZZ"]
    assert render_report_text(base) == render_report_text(more)


def test_r10_6_as_of_earlier_than_the_latest_alert_is_rejected():
    with pytest.raises(ValueError, match="earlier than its latest alert"):
        report(cascade(), as_of={"ZZ": T0 + timedelta(minutes=3)})


def test_unknown_configuration_is_rejected_and_duplicate_ids_too():
    with pytest.raises(TypeError):
        analyse(cascade(), (), None, None, colour="red")
    with pytest.raises(ValueError, match="duplicate"):
        analyse(cascade() + [cascade()[0]])


# --- R9.1, R9.2, R9.8: recommendation and explanation ---------------------------------------


def test_r9_2_situation_takes_the_strongest_group_and_explains_rule_group_and_alerts():
    rep = report(cascade(crit=True))
    a = main(rep)
    assert a.recommendation.value == "call_administrator"
    rule = a.recommendation_explanation[0]
    assert rule.code == "RULE" and "Rule 1" in rule.refs and "a3" in rule.refs
    assert any(s.code == "LOWER" for s in a.recommendation_explanation)
    assert any(s.code == "OTHERS" and "MONITOR" in s.text for s in a.recommendation_explanation)


def test_r9_8_counterfactual_for_call_names_the_decisive_threshold():
    a = main(report(cascade(crit=True)))
    cf = next(s for s in a.recommendation_explanation if s.code == "CF")
    assert cf.text.startswith("Without a CRITICAL alert this situation would be MONITOR")
    # Variant: a second source at MAJOR on one group keeps it CALL even without the CRITICAL.
    alerts = cascade(crit=True) + [A("b1", 0.5, "c-stor", "read", source="mon-b")]
    cf = next(s for s in main(report(alerts)).recommendation_explanation if s.code == "CF")
    assert "would be CALL ADMINISTRATOR" in cf.text


def test_r9_8_monitor_states_what_is_watched_and_what_would_escalate():
    a = main(report(cascade()))
    assert a.recommendation.value == "monitor"
    esc = next(s for s in a.recommendation_explanation if s.code == "ESC")
    assert esc.text.startswith("Watching ") and "second source" in esc.text and "CRITICAL" in esc.text


def test_r9_8_no_action_states_what_would_make_it_monitor_or_call():
    a = report([A("i1", 0, "c-rpt", "Filesystem usage 50%", Severity.INFO)]).assessments[0]
    assert a.recommendation.value == "no_action"
    esc = next(s for s in a.recommendation_explanation if s.code == "ESC")
    assert "MONITOR" in esc.text and "CALL ADMINISTRATOR" in esc.text


def test_r9_8_call_with_a_recovered_driving_episode_shows_recovery_state_and_stays_call():
    alerts = cascade(crit=True) + [A("r3", 6, "c-db", "pool", Severity.INFO, state=SourceState.OK)]
    a = main(report(alerts, as_of={"ZZ": T0 + timedelta(minutes=40)}))
    assert a.recommendation.value == "call_administrator"
    line = next(s for s in a.recommendation_explanation if s.code == "RECSTATE")
    assert "r3" in line.refs and "stays CALL ADMINISTRATOR" in line.text


def test_mb_7_2_explains_why_the_leading_candidates_own_group_is_lower():
    a = main(report(cascade(crit=True)))
    lead = a.situation.candidates[0].resource_id
    assert any(s.code == "CANDREC" and s.text.startswith(lead) and "only MONITOR" in s.text
               for s in a.recommendation_explanation)


def test_r9_1_recovery_only_situation_is_no_action():
    alerts = [A("ok1", 0, "c-rpt", "Filesystem usage normal", Severity.INFO, state=SourceState.OK)]
    a = report(alerts).assessments[0]
    assert a.recommendation.value == "no_action" and "recovery only" in a.recommendation_explanation[0].text


# --- R9.3: contacts ----------------------------------------------------------------------------


def test_r9_3_contacts_for_call_leading_then_alternatives_inferred_and_nothing_sent():
    a = main(report(cascade(crit=True)))
    contacts = [s for s in a.recommendation_explanation if s.code == "CONTACT"]
    owners = [s for s in a.recommendation_explanation if s.code == "OWNER"]
    ranked = [c.resource_id for c in a.situation.candidates if c.role == "leading"] + \
             [c.resource_id for c in a.situation.candidates if c.role == "alternative"]
    assert [s.text.split("Owner of ")[1].split(" (")[0] for s in owners] == ranked
    assert len(contacts) == len(ranked)
    assert contacts[0].text.startswith("Suggested first contact (INFERRED from ranking): ")
    assert all(s.text.startswith("Suggested contact (INFERRED from ranking): ") for s in contacts[1:])
    assert all(s.text.endswith("CMON sends nothing.") for s in contacts)
    assert all(s.label.value == "INFERRED" for s in contacts) and all(s.label.value == "DERIVED" for s in owners)
    assert not any("pending D17" in s.text for s in a.recommendation_explanation)


def test_r9_3_missing_owner_shows_contact_unknown_and_m9():
    ref = make_ref(owners=False)
    alerts = [A("d1", 0, "c-db", "pool", Severity.CRITICAL)]
    a = report(alerts, ref=ref).assessments[0]
    contact = next(s for s in a.recommendation_explanation if s.code == "CONTACT")
    assert "contact UNKNOWN" in contact.text and contact.label.value == "UNKNOWN"
    assert contact.text.endswith("CMON sends nothing.") and "ownership UNKNOWN" in contact.text
    assert "M9" in codes(a.missing_information)


def test_no_contacts_unless_call():
    a = main(report(cascade()))
    assert not [s for s in a.recommendation_explanation if s.code == "CONTACT"]


# --- R9.9, R4.4: customer impact ---------------------------------------------------------------


@pytest.mark.parametrize("value,label,phrase", [
    ("12", "OBSERVED", "Customer-impact evidence present"),
    ("5", "UNKNOWN", "No impact observed in txn_fail_pct"),
    ("0.5", "UNKNOWN", "No impact observed in txn_fail_pct"),
    ("n/a", "UNKNOWN", "value not numeric"),
    ("NaN", "UNKNOWN", "value not numeric"),
])
def test_r9_9_impact_only_above_threshold(value, label, phrase):
    alerts = cascade()
    alerts[4] = A("a5", 4, "c-app", "err", attrs={"txn_fail_pct": value})
    a = main(report(alerts))
    assert a.customer_impact.label.value == label and phrase in a.customer_impact.text
    if label == "OBSERVED":
        assert a.customer_impact.refs == ("a5",) and "threshold > 5" in a.customer_impact.text
        assert "M4" not in codes(a.missing_information)
    else:
        assert "M4" in codes(a.missing_information)


def test_r9_9_no_field_on_alerts_and_no_field_configured():
    a = main(report(cascade()))
    assert a.customer_impact.label.value == "UNKNOWN" and "no txn_fail_pct field" in a.customer_impact.text
    a = main(report(cascade(), ref=make_ref(impact=False)))
    assert a.customer_impact.text.startswith("UNKNOWN: no customer-impact field configured for")
    assert any(s.code == "M4" and "No customer-impact field configured" in s.text for s in a.missing_information)


def test_r9_9_recovery_alerts_and_unmapped_components_never_set_impact():
    alerts = cascade() + [A("r5", 6, "c-app", "err", Severity.INFO, state=SourceState.OK,
                            attrs={"txn_fail_pct": "90"}),
                          A("u1", 2, "lab-1", "misc", attrs={"txn_fail_pct": "90"})]
    rep = report(alerts)
    assert all(a.customer_impact.label.value == "UNKNOWN" for a in rep.assessments)


def test_r4_4_customer_facing_note_is_inferred_and_never_changes_impact():
    a = main(report(cascade()))
    note = next(s for s in a.affected_applications if s.code == "FACING")
    assert note.label.value == "INFERRED" and a.customer_impact.label.value == "UNKNOWN"


def test_impact_values_parse_with_decimal():
    assert str(parse_impact_value(" 5.10 ")) == "5.10"
    assert parse_impact_value("abc") is None and parse_impact_value("inf") is None and parse_impact_value(None) is None


# --- R9.4, R9.10, R9.12: missing information ---------------------------------------------------


def test_m1_concurrent_unmapped_group_in_a_situation_with_two_mapped_components():
    a = main(report(cascade() + [A("u1", 2, "lab-1", "misc")]))
    assert any(s.code == "M1" and "u1" in s.refs for s in a.missing_information)
    a = main(report(cascade() + [A("u1", 40, "lab-1", "misc")], as_of={"ZZ": T0 + timedelta(minutes=40)}))
    assert "M1" not in codes(a.missing_information)


def test_m1s_and_r9_12a_unmapped_single_group_situation():
    rep = report(cascade() + [A("u1", 2, "lab-1", "misc")])
    lab = next(a for a in rep.assessments if not a.situation.mapped)
    got = set(codes(lab.missing_information))
    assert "M1s" in got
    assert not got & {"M1", "M2", "M4", "M7", "M8", "M9", "M10"}


def test_m2_unmonitored_or_silent_direct_provider():
    a = main(report(cascade()))
    assert any(s.code == "M2" and s.text.startswith("c-cache") and "not monitored" in s.text
               for s in a.missing_information)
    a = main(report(cascade(), ref=make_ref(cache_monitored=True)))
    assert any(s.code == "M2" and "has no alert or heartbeat" in s.text for s in a.missing_information)
    hb = beats() + beats(resources=("c-cache",))
    a = main(report(cascade(), ref=make_ref(cache_monitored=True), hb=hb))
    assert "M2" not in codes(a.missing_information)


def test_m3_source_not_reporting_and_unknown_interval():
    hb = [h for h in beats() if not (h.resource_id == "c-stor" and h.timestamp > T0 + timedelta(minutes=1))]
    a = main(report(cascade(), hb=hb, as_of={"ZZ": T0 + timedelta(minutes=10)}))
    assert any(s.code == "M3" and s.text.startswith("mon-a not reporting on c-stor since 10:01:00") for s in
               a.missing_information)
    alerts = cascade() + [A("x9", 1, "c-stor", "read", source="mon-unregistered")]
    a = main(report(alerts))
    assert any(s.code == "M3" and "Monitoring availability UNKNOWN for mon-unregistered" in s.text
               for s in a.missing_information)


def test_m5_no_recovery_after_the_quiet_period():
    a = main(report(cascade(), as_of={"ZZ": T0 + timedelta(minutes=30)}))
    assert "M5" in codes(a.missing_information)
    a = main(report(cascade(), as_of={"ZZ": T0 + timedelta(minutes=10)}))
    assert "M5" not in codes(a.missing_information)


def test_m6_one_item_per_blocker_of_a_recovery_detected_episode():
    alerts = cascade(crit=True) + [A("r3", 6, "c-db", "pool", Severity.INFO, state=SourceState.OK)]
    a = main(report(alerts, as_of={"ZZ": T0 + timedelta(minutes=10)}))
    m6 = [s for s in a.missing_information if s.code == "M6"]
    ep = next(e for e in a.tier_input.episodes if e.recovery_at is not None)
    assert len(m6) == len(ep.blockers) >= 1


def test_m7_and_m8_condition_not_matched_or_no_dictionary():
    a = report([A("q1", 0, "c-db", "Something odd")]).assessments[0]
    assert "M7" in codes(a.missing_information)
    a = report([A("q1", 0, "c-rpt", "Something odd")], ref=make_ref(rpt_dict=False)).assessments[0]
    got = codes(a.missing_information)
    assert "M8" in got and "M7" not in got


def test_m10_cycle_between_affected_components():
    ref = make_ref(edges_extra=[("c-db", "c-svc", "calls")])
    a = main(report(cascade(), ref=ref))
    assert "M10" in codes(a.missing_information)
    assert "M10" not in codes(main(report(cascade())).missing_information)


def test_m11_and_r9_12d_unlinked_recovery_alone():
    alerts = [A("ok1", 0, "c-rpt", "Filesystem usage normal", Severity.INFO, state=SourceState.OK)]
    a = report(alerts).assessments[0]
    assert codes(a.missing_information) == ["M11"]


def test_r9_10_no_gaps_line_when_nothing_applies():
    ref = make_ref(impact=False)
    ref_doc_free = ref
    alerts = [A("w1", 0, "c-rpt", "Filesystem usage 85%", Severity.WARNING)]
    a = report(alerts, ref=ref_doc_free).assessments[0]
    assert a.missing_information == ()
    missing = dict(headed_statements(a))["Missing information"]
    assert [s.text for s in missing] == [NO_GAPS]


# --- tier input (I-10 built by Dev-2) ------------------------------------------------------------


def test_tier_input_is_built_from_the_situation():
    rep = report(cascade(crit=True) + [A("u1", 2, "lab-1", "misc")])
    a = main(rep)
    ti = a.tier_input
    assert ti.country == "ZZ" and ti.situation_key == a.situation.situation_key
    assert ti.mapped and not ti.single_episode and ti.effective_criticality == "TIER1"
    assert ti.all_conditions_matched and "M1" in ti.missing_codes
    assert set(ti.group_recommendations) == set(a.situation.group_ids)
    assert a.review_tier.value == "C"
    lab = next(x for x in rep.assessments if not x.situation.mapped)
    assert lab.tier_input.effective_criticality == "UNKNOWN" and not lab.tier_input.mapped


# --- no network, determinism, snapshot, view -----------------------------------------------------


def test_r3_7_analyse_and_render_open_no_socket(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    rep = report(cascade(crit=True))
    render_report_text(rep)
    report_to_dict(rep)


def test_determinism_20_shuffles_byte_identical_text_and_dict():
    alerts = cascade(crit=True) + [A("u1", 2, "lab-1", "misc"),
                                   A("r3", 6, "c-db", "pool", Severity.INFO, state=SourceState.OK)]
    hb = beats()
    want = report(alerts, hb=hb)
    want_text, want_dict = render_report_text(want), json.dumps(report_to_dict(want), sort_keys=True)
    for seed in range(20):
        a2, h2 = alerts[:], hb[:]
        random.Random(seed).shuffle(a2)
        random.Random(seed + 100).shuffle(h2)
        got = report(a2, hb=h2)
        assert render_report_text(got) == want_text
        assert json.dumps(report_to_dict(got), sort_keys=True) == want_dict


def test_assessment_snapshot_payload_for_the_ledger():
    rep = report(cascade(crit=True))
    snap = assessment_snapshot(main(rep), rep.as_of, "rules", rep.reference_versions)
    assert {"situation_key", "situation_id", "as_of", "recommendation", "groups", "rule_set_version",
            "reference_versions", "tier", "tier_reasons", "candidates", "missing_codes", "group_ids"} <= set(snap)
    assert snap["candidates"][0]["rank"] == 1
    json.dumps(snap)


def test_w5b_2_situation_lookup_by_key_exposes_current_group_ids():
    r1 = report(cascade())
    key = main(r1).situation.situation_key
    r2 = report(cascade() + [A("a6", 12, "c-app", "err")])  # a new group, same episode
    assert r2.situation(key) is not None
    assert set(r2.situation(key).situation.group_ids) >= set(r1.situation(key).situation.group_ids)


def test_situations_view_payload_is_precomputed_and_json():
    rep = report(cascade(crit=True))
    v = situations_view(rep)
    json.dumps(v)
    assert v["country"] == "ZZ" and v["situations"][0]["headings"][0]["title"] == "What happened"
    assert all(len(s["headings"]) == 9 for s in v["situations"])


# --- W8-2 (sprint-plan 9.3): Related events show a spanning set; JSON keeps every link -------


def _link_lines(a):
    return [s for s in a.related_events if s.code == "LINK"]


def test_w8_2_related_events_show_one_link_per_episode_after_the_first_and_count_the_rest():
    rep = report(cascade())
    a = main(rep)
    sit = a.situation
    n_eps = len(sit.episode_ids)
    lines = _link_lines(a)
    assert n_eps == 5 and len(sit.links) > n_eps - 1
    assert len(lines) == n_eps - 1
    further = [s for s in a.related_events if s.code == "LINKMORE"]
    assert [s.text for s in further] == [f"{len(sit.links) - (n_eps - 1)} further links between these events "
                                         "(full list in the JSON report)"]
    assert further[0].label.value == "DERIVED"
    # The chain is joined by its one-hop links (fewest hops first).
    assert all(s.text.count("-[") == 1 for s in lines)
    # One line per episode after the first, in first-problem order of the episode it joins.
    joined = [s.text.split(":")[0] for s in lines]
    assert joined == ["c-stor and c-host", "c-host and c-db", "c-db and c-svc", "c-svc and c-app"] or \
        [set(j.split(" and ")) for j in joined] == [{"c-stor", "c-host"}, {"c-host", "c-db"}, {"c-db", "c-svc"},
                                                     {"c-svc", "c-app"}]
    # The JSON report keeps every link.
    d = report_to_dict(rep)
    sd = next(s for s in d["situations"] if s["situation_key"] == sit.situation_key)
    assert len(sd["links"]) == len(sit.links)
    # Text report and Situations view show the same spanning set.
    text = render_report_text(rep)
    assert sum(1 for s in lines if s.text in text) == len(lines)
    view = next(s for s in situations_view(rep)["situations"] if s["situation_key"] == sit.situation_key)
    rel = next(h for h in view["headings"] if h["title"] == "Related events")
    assert sum(1 for x in rel["statements"] if x["code"] == "LINK") == n_eps - 1


def test_w8_2_same_component_link_wins_over_a_path_and_no_further_line_when_all_shown():
    # Two episodes on c-db (different conditions) and one on c-svc: three links, two shown.
    alerts = [A("d1", 0, "c-db", "pool"), A("d2", 1, "c-db", "Slow query count high"), A("s1", 2, "c-svc", "err")]
    a = main(report(alerts))
    lines = _link_lines(a)
    assert len(a.situation.episode_ids) == 3 and len(lines) == 2
    assert any("same component" in s.text for s in lines)
    two = main(report([A("d1", 0, "c-db", "pool"), A("s1", 2, "c-svc", "err")]))
    assert len(_link_lines(two)) == 1 and not [s for s in two.related_events if s.code == "LINKMORE"]


def test_w8_2_spanning_set_is_identical_under_input_shuffles():
    alerts = cascade(crit=True)
    want = [s.text for s in main(report(alerts)).related_events]
    for seed in range(5):
        shuffled = alerts[:]
        random.Random(seed).shuffle(shuffled)
        assert [s.text for s in main(report(shuffled)).related_events] == want


# --- sprint-plan 9.3: SINGLE is keyed on one candidate; unmapped has no ranking -----------------


def test_w8_single_candidate_with_several_episodes_shows_only_the_single_line():
    from cmon.correlation import SINGLE
    alerts = [A("d1", 0, "c-db", "pool", Severity.CRITICAL), A("d2", 1, "c-db", "Slow query count high")]
    a = main(report(alerts))
    assert len(a.situation.episode_ids) == 2 and len(a.situation.candidates) == 1
    assert a.situation.sensitivity is None
    rc = dict(headed_statements(a))["Probable root cause candidates (INFERRED, not a verified cause)"]
    assert [s.text for s in rc] == [SINGLE]


def test_w8_unmapped_situation_has_no_ranking_and_m1s_explains_why():
    rep = report(cascade() + [A("u1", 2, "lab-1", "misc")])
    lab = next(a for a in rep.assessments if not a.situation.mapped)
    rc = dict(headed_statements(lab))["Probable root cause candidates (INFERRED, not a verified cause)"]
    assert [s.code for s in rc] == ["NORANK"] and rc[0].label.value == "UNKNOWN"
    assert "Missing information" in rc[0].text
    assert "M1s" in codes(lab.missing_information)


# --- W8-fix2: leading_group_ids feeds conflict signal 3 (QA-D-16) --------------------------


def test_w8_fix2_signal_3_fires_when_the_leaders_groups_are_weaker_and_gives_tier_c():
    # Leader c-stor (MONITOR); c-db has a CRITICAL group (CALL).
    a = main(report(cascade(crit=True)))
    lead = a.situation.candidates[0]
    assert lead.role == "leading"
    want = tuple(sorted(g.group_id for g in a.tier_input.groups
                        if g.resource_id == lead.resource_id and not getattr(g, "is_recovery", False)))
    assert want and a.tier_input.leading_group_ids == want
    sig3 = [s for s in a.tier_reasons if s.code == "SIG3"]
    assert len(sig3) == 1 and "lower than" in sig3[0].text
    assert a.review_tier.value == "C"


def test_w8_fix2_signal_3_does_not_fire_when_the_leader_holds_the_strongest_group():
    alerts = cascade()
    alerts[0] = A("a1", 0, "c-stor", "read", Severity.CRITICAL)  # the leader's own group is CALL
    a = main(report(alerts))
    assert a.situation.candidates[0].resource_id == "c-stor" and a.tier_input.leading_group_ids
    assert not [s for s in a.tier_reasons if s.code == "SIG3"]


def test_w8_fix2_no_leader_leaves_leading_group_ids_empty():
    rep = report(cascade() + [A("u1", 2, "lab-1", "misc")])
    lab = next(a for a in rep.assessments if not a.situation.mapped)
    assert lab.tier_input.leading_group_ids == ()


# --- W8-fix3 (sprint-plan 9.5.1): snapshot keys for follow-up triggers T2, T4, T5 ----------


EXISTING_SNAPSHOT_KEYS = {"situation_key", "situation_id", "as_of", "recommendation", "group_ids", "groups",
                          "explanation", "rule_set_version", "reference_versions", "tier", "tier_reasons",
                          "candidates", "missing_codes"}


def _snap(rep, a=None):
    from cmon.ledger import canonical_json
    a = a or main(rep)
    snap = assessment_snapshot(a, rep.as_of, "rules", rep.reference_versions)
    canonical_json(snap)  # canonical-JSON safe: raises on NaN or non-JSON values
    return snap


def test_w8_fix3_snapshot_gains_three_keys_and_keeps_the_existing_ones():
    snap = _snap(report(cascade(crit=True)))
    assert set(snap) == EXISTING_SNAPSHOT_KEYS | {"customer_impact", "episode_states", "conflict_signals", "alert_ids",
                                                  "alert_index", "follow_up_thresholds", "recovery_checks",
                                                  "situation_rule", "max_severity", "effective_criticality",
                                                  "affected_applications", "affected_application_details",
                                                  "mandatory_call"}
    assert set(snap["customer_impact"]) == {"label", "field", "alert_id", "status", "observed"}
    assert all(set(e) == {"resource_id", "condition_id", "state", "blockers"} for e in snap["episode_states"])
    assert isinstance(snap["conflict_signals"], list)


def test_w8_fix3_t2_customer_impact_observed_names_field_alert_and_application():
    alerts = cascade()
    alerts[4] = A("a5", 4, "c-app", "err", attrs={"txn_fail_pct": "12"})
    ci = _snap(report(alerts))["customer_impact"]
    assert ci["label"] == "OBSERVED" and ci["status"] == "observed"
    assert ci["field"] == "txn_fail_pct" and ci["alert_id"] == "a5"
    assert ci["observed"] == [{"application_id": "APP-ZZ-MB", "field": "txn_fail_pct", "alert_id": "a5", "value": "12",
                               "threshold": "5", "comparison": "gt", "threshold_text": "> 5"}]  # W8e: value, threshold


@pytest.mark.parametrize("value,status,field,alert", [
    ("2", "not_observed", "txn_fail_pct", "a5"),
    ("n/a", "not_numeric", "txn_fail_pct", "a5"),
    (None, "no_field", None, None),
])
def test_w8_fix3_t2_customer_impact_unknown_variants(value, status, field, alert):
    alerts = cascade()
    if value is not None:
        alerts[4] = A("a5", 4, "c-app", "err", attrs={"txn_fail_pct": value})
    ci = _snap(report(alerts))["customer_impact"]
    assert ci == {"label": "UNKNOWN", "field": field, "alert_id": alert, "status": status, "observed": []}


def test_w8_fix3_t2_not_configured_and_unmapped():
    ci = _snap(report(cascade(), ref=make_ref(impact=False)))["customer_impact"]
    assert ci["status"] == "not_configured" and ci["label"] == "UNKNOWN"
    rep = report(cascade() + [A("u1", 2, "lab-1", "misc")])
    lab = next(a for a in rep.assessments if not a.situation.mapped)
    assert _snap(rep, lab)["customer_impact"]["status"] == "unmapped"


def test_w8_fix3_t5_episode_states_match_by_resource_and_condition_with_blockers():
    alerts = cascade(crit=True) + [A("r3", 6, "c-db", "pool", Severity.INFO, state=SourceState.OK)]
    rep = report(alerts, as_of={"ZZ": T0 + timedelta(minutes=10)})
    a = main(rep)
    states = _snap(rep)["episode_states"]
    assert len(states) == len(a.tier_input.episodes)
    keys = [(e["resource_id"], e["condition_id"] or "") for e in states]
    assert keys == sorted(keys)
    pool = next(e for e in states if e["resource_id"] == "c-db" and e["condition_id"] == "pool")
    assert pool["state"] == "RECOVERY_DETECTED" and pool["blockers"]
    assert all(set(b) == {"label", "text", "refs", "code"} for b in pool["blockers"])
    ongoing = next(e for e in states if e["resource_id"] == "c-stor")
    assert ongoing["state"] in ("DETECTED", "ONGOING") and ongoing["blockers"] == []


def test_w8_fix3_t4_conflict_signal_codes():
    snap = _snap(report(cascade(crit=True)))
    assert snap["conflict_signals"] == ["SIG3"]  # leader MONITOR, c-db CALL (W8-fix2)
    alerts = cascade()
    alerts[0] = A("a1", 0, "c-stor", "read", Severity.CRITICAL)
    assert _snap(report(alerts))["conflict_signals"] == []


def test_w8_fix3_new_keys_are_identical_under_shuffles():
    alerts = cascade(crit=True) + [A("u1", 2, "lab-1", "misc"),
                                   A("r3", 6, "c-db", "pool", Severity.INFO, state=SourceState.OK),
                                   A("a9", 5, "c-app", "err", attrs={"txn_fail_pct": "40"})]
    hb = beats()

    def snaps(al, h):
        rep = report(al, hb=h)
        return json.dumps([_snap(rep, a) for a in rep.assessments], sort_keys=True)
    want = snaps(alerts, hb)
    for seed in range(10):
        a2, h2 = alerts[:], hb[:]
        random.Random(seed).shuffle(a2)
        random.Random(seed + 50).shuffle(h2)
        assert snaps(a2, h2) == want


# --- W8-fix4 (sprint-plan 9.6.6 Q1): alert_ids for precondition E ---------------------------


def test_w8_fix4_snapshot_alert_ids_are_every_alert_of_the_situation_sorted():
    alerts = cascade(crit=True) + [A("a1b", 0.5, "c-stor", "read"),
                                   A("r3", 6, "c-db", "pool", Severity.INFO, state=SourceState.OK),
                                   A("u1", 2, "lab-1", "misc")]
    rep = report(alerts)
    a = main(rep)
    snap = _snap(rep, a)
    want = sorted(x.alert_id for g in a.tier_input.groups for x in g.alerts)
    assert snap["alert_ids"] == want
    assert {"a1", "a1b", "r3"} <= set(want) and "u1" not in want  # duplicates and recoveries in; other situation out
    lab = next(x for x in rep.assessments if not x.situation.mapped)
    assert _snap(rep, lab)["alert_ids"] == ["u1"]
    all_ids = [i for x in rep.assessments for i in _snap(rep, x)["alert_ids"]]
    assert sorted(all_ids) == sorted(x.alert_id for x in alerts)


def test_w8_fix4_new_alert_ids_are_the_set_difference_against_a_baseline():
    base = _snap(report(cascade()))
    later = _snap(report(cascade() + [A("late", 3.5, "c-svc", "err")]))  # late-delivered: earlier timestamp
    assert sorted(set(later["alert_ids"]) - set(base["alert_ids"])) == ["late"]


def test_w8_fix4_alert_ids_identical_under_shuffles():
    alerts = cascade(crit=True) + [A("r3", 6, "c-db", "pool", Severity.INFO, state=SourceState.OK)]
    want = json.dumps(_snap(report(alerts))["alert_ids"])
    for seed in range(10):
        a2 = alerts[:]
        random.Random(seed).shuffle(a2)
        assert json.dumps(_snap(report(a2))["alert_ids"]) == want


# --- W10-04 (R3.1) and W10-05 (R3.18): operator wording ---------------------------------------


def test_w10_04_report_uses_tier_operator_text():
    rep = report(cascade(crit=True) + [A("w1", 50, "c-rpt", "Filesystem usage 85%", Severity.WARNING)],
                 as_of={"ZZ": T0 + timedelta(minutes=50)})
    text = render_report_text(rep)
    assert "Full review (tier C)" in text
    assert "review tier C" not in text and "| tier C |" not in text
    assert "Quick review (tier A)" in text or "Key-evidence review (tier B)" in text


def test_w10_05_situations_view_carries_operator_labels_and_tier_text():
    rep = report(cascade(crit=True) + [A("u1", 2, "lab-1", "misc")])
    v = situations_view(rep)
    labels = {st["label"]: st["operator_label"] for s in v["situations"] for h in s["headings"]
              for st in h["statements"]}
    assert labels["OBSERVED"] == "Seen in alerts" and labels["DERIVED"] == "Calculated by rule"
    assert labels["INFERRED"] == "Inferred, not confirmed" and labels["UNKNOWN"] == "Unknown:"
    assert {s["review_tier_text"] for s in v["situations"]} <= {"Quick review", "Key-evidence review", "Full review"}
    assert v["situations"][0]["review_tier_text"] == "Full review"


# --- W8d (9.7.2): alert_index and follow_up_thresholds; review classes in the report --------


def test_w8d_snapshot_alert_index_for_recurrence_trigger_t8():
    alerts = cascade(crit=True) + [A("a1b", 0.5, "c-stor", "read"),
                                   A("r3", 6, "c-db", "pool", Severity.INFO, state=SourceState.OK),
                                   A("q1", 1, "c-db", "Something odd")]
    rep = report(alerts)
    snap = _snap(rep)
    idx = snap["alert_index"]
    assert [e["alert_id"] for e in idx] == sorted(snap["alert_ids"], key=lambda i: next(
        (e["timestamp"], i) for e in idx if e["alert_id"] == i))
    assert sorted(e["alert_id"] for e in idx) == snap["alert_ids"]
    assert all(set(e) == {"alert_id", "timestamp", "resource_id", "condition_key", "event_type"} for e in idx)
    by = {e["alert_id"]: e for e in idx}
    assert by["a3"]["condition_key"] == "pool" and by["a3"]["event_type"] == "problem"
    assert by["r3"]["event_type"] == "recovery" and by["r3"]["condition_key"] == "pool"
    assert by["q1"]["condition_key"].startswith("tokens:") and "odd" in by["q1"]["condition_key"]
    assert by["a1"]["timestamp"] == "2026-05-04T10:00:00+00:00"


def test_w8d_snapshot_follow_up_thresholds_default_and_profile():
    snap = _snap(report(cascade()))
    assert snap["follow_up_thresholds"] == {"severity_step": 1, "recurrence": {"count": 5, "window_minutes": 60},
                                            "impact_step": {}, "profiles": [["RP-GLOBAL", 1]]}
    rp = K.review_profiles("ZZ", [K.profile("RP-ZZ-MB", "APP-ZZ-MB", follow_up={
        "severity_step": 1, "recurrence": {"count": 3, "window_minutes": 30}, "impact_step": {"txn_fail_pct": "5"}})])
    ref2 = make_ref(review_profiles=rp, global_review_profiles=K.global_profiles())
    fu = _snap(report(cascade(), ref=ref2))["follow_up_thresholds"]
    assert fu == {"severity_step": 1, "recurrence": {"count": 3, "window_minutes": 30},
                  "impact_step": {"txn_fail_pct": "5"}, "profiles": [["RP-ZZ-MB", 1]]}
    # A situation also touching an application without a profile resolves strictest with RP-GLOBAL.
    mixed = report(cascade() + [A("w1", 3, "c-rpt", "Filesystem usage 85%", Severity.WARNING)], ref=ref2)
    for a in mixed.assessments:
        fu = assessment_snapshot(a, mixed.as_of)["follow_up_thresholds"]
        assert fu["profiles"] in ([["RP-ZZ-MB", 1]], [["RP-GLOBAL", 1]])


def test_w8d_report_carries_review_classes_and_action_totals():
    alerts = cascade(crit=True) + [A("a1b", 0.5, "c-stor", "read")]
    rep = report(alerts, ref=make_ref(global_review_profiles=K.global_profiles("MAJOR")))
    d = report_to_dict(rep)
    classes = [c for g in d["groups"] for c in g["classes"]]
    ids = [i for c in classes for i in c["member_alert_ids"]]
    assert sorted(ids) == sorted(a.alert_id for a in alerts)
    assert d["totals"]["review_actions"] == len(classes) < len(alerts)
    text = render_report_text(rep)
    assert (f"Review actions (synthetic test result; review actions, not time, not value): {len(classes)} for "
            f"{len(alerts)} alerts") in text


def test_w8d_pending_d3_wording_is_gone():
    text = render_report_text(report(cascade()))
    assert "pending D3" not in text and "Config review: defaults" in text


# --- W10b2-06: a time on another date than as_of carries the date and UTC ---------------------


def test_w10b2_06_missing_information_time_on_another_date_has_date_and_utc():
    hb = [h for h in beats() if not (h.resource_id == "c-stor" and h.timestamp > T0 + timedelta(minutes=1))]
    same = main(report(cascade(), hb=hb, as_of={"ZZ": T0 + timedelta(minutes=10)}))
    assert any(s.code == "M3" and "since 10:01:00 (expected" in s.text for s in same.missing_information)
    late = main(report(cascade(), hb=hb, as_of={"ZZ": T0 + timedelta(hours=14, minutes=10)}))
    m3 = [s.text for s in late.missing_information if s.code == "M3" and s.text.startswith("mon-a not reporting on c-stor")]
    assert m3 and "since 2026-05-04T10:01:00Z" in m3[0]
    m5 = [s.text for s in late.missing_information if s.code == "M5"]
    assert m5 and all("2026-05-04T" in t and t.count("Z") >= 1 for t in m5)


# --- SD-5 (R15.2-R15.7): verified ownership against the inferred recommendation ---------------


def test_r15_5_contact_line_form_and_labels_verified_and_not_verified():
    ref = make_ref(ownership={"c-stor": {"source": "ZZ-OWN-REG-1", "verified_on": "2026-04-01",
                                         "verified_by_role": "service owner"},
                              "c-host": {"source": "ZZ-OWN-REG-1", "verified_on": "2025-01-01"}})
    a = main(report(cascade(crit=True), ref=ref))
    lines = {s.code: [] for s in a.recommendation_explanation}
    for s in a.recommendation_explanation:
        lines[s.code].append(s)
    first = lines["CONTACT"][0]
    assert first.label.value == "INFERRED"
    assert first.text == ("Suggested first contact (INFERRED from ranking): Team owner (oncall-team); ownership VERIFIED "
                          "(source ZZ-OWN-REG-1, verified 2026-04-01 by service owner, 33 days before as_of; ZZ-CAT-1). "
                          "CMON sends nothing.")
    owner = lines["OWNER"][0]
    assert owner.label.value == "DERIVED" and owner.refs == ("ZZ-CAT-1",)
    assert owner.text.startswith("Owner of c-stor (leading candidate): Team owner (oncall-team) in ZZ-CAT-1; ownership "
                                 "VERIFIED")
    db = next(s for s in lines["CONTACT"] if "2025-01-01" in s.text)
    assert "ownership NOT VERIFIED (verified 2025-01-01," in db.text and "maximum 180 days" in db.text
    for s in a.recommendation_explanation:
        if s.code == "CONTACT":
            assert s.label.value != "DERIVED" and s.label.value != "OBSERVED"


def test_r15_7_base_contacts_are_not_verified_missing_and_max_age_is_configurable():
    from cmon.intelligence import IntelligenceConfig
    a = main(report(cascade(crit=True)))
    assert all("ownership NOT VERIFIED (no verification record in ZZ-CAT-1)" in s.text
               for s in a.recommendation_explanation if s.code == "CONTACT")
    ref = make_ref(ownership={"c-stor": {"source": "S", "verified_on": "2025-01-01"}})
    wide = main(report(cascade(crit=True), ref=ref, intelligence=IntelligenceConfig(ownership_max_age=timedelta(days=600))))
    assert "ownership VERIFIED" in next(s.text for s in wide.recommendation_explanation if s.code == "CONTACT")
    assert "ownership max age 600 days" in render_report_text(report(cascade(crit=True), ref=ref,
                                                                    intelligence=IntelligenceConfig(
                                                                        ownership_max_age=timedelta(days=600))))


# --- W8e-1: snapshot gaps (affected_applications, max_severity, effective_criticality, observed values) ---


def test_w8e_1_snapshot_carries_max_severity_and_effective_criticality_like_workflow_derived():
    a = main(report(cascade(crit=True)))
    snap = assessment_snapshot(a)
    assert snap["max_severity"] == "CRITICAL"
    assert snap["effective_criticality"] == a.tier_input.effective_criticality == "TIER1"
    m = main(report(cascade()))
    assert assessment_snapshot(m)["max_severity"] == "MAJOR"


def test_w8e_1_snapshot_affected_applications_direct_and_dependant():
    snap = assessment_snapshot(main(report(cascade())))
    apps = snap["affected_application_details"]
    assert snap["affected_applications"] == [x["application_id"] for x in apps] == sorted(snap["affected_applications"])
    mb = next(x for x in apps if x["application_id"] == "APP-ZZ-MB")
    assert mb["relation"] == "direct" and mb["criticality"] == "TIER1" and mb["customer_facing"] is True
    assert mb["resource_ids"] == ["c-app", "c-db", "c-host", "c-stor", "c-svc"]
    assert set(mb) == {"application_id", "name", "criticality", "customer_facing", "relation", "resource_ids"}


def test_w8e_1_unmapped_situation_has_no_affected_applications():
    snap = assessment_snapshot(main(report([A("u1", 0, "lab-1", "misc")])))
    assert snap["affected_applications"] == snap["affected_application_details"] == []
    assert snap["effective_criticality"] == "UNKNOWN"


def test_w8e_1_observed_impact_entries_carry_value_and_threshold():
    alerts = cascade()
    alerts[4] = A("a5", 4, "c-app", "err", attrs={"txn_fail_pct": "12.50"})
    [o] = assessment_snapshot(main(report(alerts)))["customer_impact"]["observed"]
    assert o == {"application_id": "APP-ZZ-MB", "field": "txn_fail_pct", "alert_id": "a5", "value": "12.50",
                 "threshold": "5", "comparison": "gt", "threshold_text": "> 5"}


# --- W8e-2: explainability block (why / why not / what would change) ---------------------------


def report_to_dict_situation(rep):
    d = report_to_dict(rep)
    return max(d["situations"], key=lambda s: len(s["episode_ids"]))["explainability"]


def test_w8e_2_call_rule_1_why_why_not_and_what_would_change():
    ex = report_to_dict_situation(report(cascade(crit=True)))
    assert ex["recommendation"] == "call_administrator" and ex["rule"] == "Rule 1"
    assert ex["why"][0]["text"].startswith("CALL ADMINISTRATOR from group ") and "Rule 1" in ex["why"][0]["refs"]
    alts = [w["alternative"] for w in ex["why_not"]]
    assert alts == ["monitor", "no_action"]
    assert "Rules 3 and 4 are checked only when Rules 1 and 2 do not fire" in ex["why_not"][0]["text"]
    assert any(c["text"].startswith("Without a CRITICAL alert this situation would be") for c in ex["what_would_change"])
    for part in ("why", "why_not", "what_would_change"):
        for s in ex[part]:
            assert s["label"] in ("OBSERVED", "DERIVED", "INFERRED", "UNKNOWN") and s["refs"]
            assert any(r.startswith("Rule ") for r in s["refs"]) or s["code"] in ("OTHERS", "RECSTATE")


def test_w8e_2_monitor_rule_3_why_not_call_and_no_action():
    ex = report_to_dict_situation(report(cascade()))
    assert ex["recommendation"] == "monitor" and ex["rule"] == "Rule 3"
    by_alt = {w["alternative"]: w["text"] for w in ex["why_not"]}
    assert set(by_alt) == {"call_administrator", "no_action"}
    assert "no alert at CRITICAL (Rule 1)" in by_alt["call_administrator"]
    assert "MAJOR or higher from 2 sources (Rule 2)" in by_alt["call_administrator"]
    assert by_alt["no_action"].startswith("Not NO ACTION: problem alert at MAJOR")
    assert any(c["code"] == "ESC" for c in ex["what_would_change"])


def test_w8e_2_no_action_why_not_monitor():
    rep = report([A("i1", 0, "c-app", "err", Severity.INFO)])
    ex = report_to_dict_situation(rep)
    assert ex["recommendation"] == "no_action"
    w = next(x for x in ex["why_not"] if x["alternative"] == "monitor")
    assert "Rule 3" in w["refs"]


def test_w8e_2_text_report_shows_the_block_and_output_is_deterministic():
    alerts = cascade(crit=True)
    t1 = render_report_text(report(alerts))
    t2 = render_report_text(report(list(reversed(alerts))))
    assert t1 == t2
    assert "\n  > Why, in short:\n" in t1 and "\n  > Why not the next recommendation:\n" in t1
    assert "\n  > What would change it:\n" in t1
    assert "     [DERIVED] Not NO ACTION" in t1
    assert not forbidden_phrases_in(t1)


# --- W8e-3: contract keys from api-contracts 2.3 and 2.6 (contacts, mandatory_call) -------------


def test_contract_2_6_structured_contacts_follow_the_contact_lines():
    ref = make_ref(ownership={"c-stor": {"source": "ZZ-OWN-REG-1", "verified_on": "2026-04-01",
                                         "verified_by_role": "service owner"},
                              "c-host": {"source": "ZZ-OWN-REG-1", "verified_on": "2025-01-01"}})
    rep = report(cascade(crit=True), ref=ref)
    sit = max(report_to_dict(rep)["situations"], key=lambda s: len(s["episode_ids"]))
    c = sit["contacts"]
    assert [x["resource_id"] for x in c] == ["c-stor", "c-host"] and [x["order"] for x in c] == [0, 1]
    assert c[0] == {"resource_id": "c-stor", "role": "leading candidate", "order": 0, "label": "INFERRED",
                    "owner_team": "Team owner", "oncall_ref": "oncall-team",
                    "ownership": {"status": "VERIFIED", "reason": None, "source": "ZZ-OWN-REG-1",
                                  "verified_on": "2026-04-01", "verified_by_role": "service owner", "age_days": 33,
                                  "max_age_days": 180, "catalogue_ref": "ZZ-CAT-1"}}
    assert c[1]["ownership"]["status"] == "NOT_VERIFIED" and c[1]["ownership"]["reason"] == "too_old"
    assert c[1]["ownership"]["age_days"] == 488
    view = situations_view(rep)
    assert max(view["situations"], key=lambda s: len(s["group_ids"]))["contacts"] == c


def test_contract_2_6_contact_reasons_use_the_contract_enum():
    from cmon.intelligence import _ownership_dict
    from cmon.reference import OwnershipStatus
    assert _ownership_dict(OwnershipStatus("NOT VERIFIED", "date after as_of", "b"), None, None, 180, "C")["reason"] \
        == "future"
    assert _ownership_dict(OwnershipStatus("UNKNOWN", "no owner", "b"), None, None, 180, "C") == {
        "status": "UNKNOWN", "reason": None, "source": None, "verified_on": None, "verified_by_role": None,
        "age_days": None, "max_age_days": 180, "catalogue_ref": "C"}


def test_contract_2_6_no_contacts_unless_call_and_unknown_owner_entry():
    assert max(report_to_dict(report(cascade()))["situations"], key=lambda s: len(s["episode_ids"]))["contacts"] == []
    rep = report(cascade(crit=True), ref=make_ref(owners=False))
    c = max(report_to_dict(rep)["situations"], key=lambda s: len(s["episode_ids"]))["contacts"]
    if any(x["resource_id"] == "c-db" for x in c):
        x = next(x for x in c if x["resource_id"] == "c-db")
        assert x["label"] == "UNKNOWN" and x["owner_team"] is None and x["ownership"]["status"] == "UNKNOWN"


def test_contract_2_3_snapshot_mandatory_call_strictest_over_problem_components():
    assert assessment_snapshot(main(report(cascade(crit=True))))["mandatory_call"] is None
    rows = [{"policy_id": "POL-ZZ-MB", "version": 1, "level": "application", "application_id": "APP-ZZ-MB",
             "mandatory_call": False}]
    ref = make_ref(policies=rows)
    assert assessment_snapshot(main(report(cascade(crit=True), ref=ref)))["mandatory_call"] is False
    rows[0]["mandatory_call"] = True
    assert assessment_snapshot(main(report(cascade(crit=True), ref=make_ref(policies=rows))))["mandatory_call"] is True


# --- W8f-1: dependency graph per situation ------------------------------------------------------


def _graph(rep):
    return max(report_to_dict(rep)["situations"], key=lambda s: len(s["episode_ids"]))["dependency_graph"]


def test_w8f_1_graph_nodes_edges_and_leading_path():
    g = _graph(report(cascade(crit=True), hb=beats()))
    comps = {n["id"]: n for n in g["nodes"] if n["kind"] == "component"}
    apps = {n["id"]: n for n in g["nodes"] if n["kind"] == "application"}
    assert {"c-app", "c-svc", "c-db", "c-host", "c-stor"} <= set(comps)
    assert comps["c-cache"]["in_situation"] is False and comps["c-cache"]["status"] == "NO_ALERT"
    assert comps["c-stor"]["candidate_role"] == "leading" and comps["c-stor"]["candidate_rank"] == 1
    assert comps["c-db"]["country"] == "ZZ" and comps["c-db"]["effective_criticality"] == "TIER1"
    assert comps["c-db"]["status"] in ("DETECTED", "ONGOING")
    assert set(apps) == {"APP-ZZ-MB"} and apps["APP-ZZ-MB"]["relation"] == "direct"
    deps = [e for e in g["edges"] if e["kind"] == "dependency"]
    assert {(e["from"], e["to"], e["type"]) for e in deps} >= {("c-host", "c-stor", "uses_storage"),
                                                               ("c-db", "c-host", "runs_on")}
    path = {(e["from"], e["to"]) for e in deps if e["on_leading_path"]}
    assert path == {("c-app", "c-svc"), ("c-svc", "c-db"), ("c-db", "c-host"), ("c-host", "c-stor")}
    assert not any(e["on_leading_path"] for e in g["edges"] if e["to"] == "c-cache")
    member = [e for e in g["edges"] if e["kind"] == "membership"]
    assert all(e["type"] == "part_of" and e["to"] == "APP-ZZ-MB" for e in member)
    assert g["leading"] == "c-stor" and g["affected_applications"] == ["APP-ZZ-MB"]


def test_w8f_1_graph_order_is_deterministic():
    alerts = cascade(crit=True)
    a, b = _graph(report(alerts)), _graph(report(list(reversed(alerts))))
    assert a == b
    assert [n["id"] for n in a["nodes"]] == sorted((n["id"] for n in a["nodes"]),
                                                   key=lambda i: (i.startswith("APP-"), i))
    assert a["edges"] == sorted(a["edges"], key=lambda e: (e["kind"], e["from"], e["to"], e["type"]))


def test_w8f_1_unmapped_component_is_a_node_without_edges_or_application():
    g = _graph(report([A("u1", 0, "lab-1", "misc")]))
    [n] = g["nodes"]
    assert n["id"] == "lab-1" and n["mapped"] is False and n["criticality"] == "UNKNOWN" and g["edges"] == []
    assert g["leading"] is None


def test_w8f_1_graph_in_situations_view():
    rep = report(cascade(crit=True))
    view = situations_view(rep)
    assert max(view["situations"], key=lambda s: len(s["group_ids"]))["dependency_graph"] == _graph(rep)


# --- W5g step 1 (9.10.2): graph additions G1-G10 --------------------------------------------------

SVC = {"service_id": "BS-ZZ-PAY", "name": "Payments (synthetic)", "application_ids": ["APP-ZZ-MB"],
       "customer_facing": True}


def _nodes(g, kind="component"):
    return {n["id"]: n for n in g["nodes"] if n["kind"] == kind}


def test_w5g_g1_g2_constants_and_edge_classes():
    g = _graph(report(cascade(crit=True)))
    assert (g["graph_version"], g["catalogue_ref"], g["edge_classes"]) == ("1", "ZZ-CAT-1", "edge classes v1")
    cls = {(e["from"], e["to"]): e["edge_class"] for e in g["edges"]}
    assert cls[("c-host", "c-stor")] == "storage" and cls[("c-db", "c-host")] == "hosting"
    assert cls[("c-svc", "c-db")] == "data" and cls[("c-app", "c-svc")] == "runtime"
    assert all(e["edge_class"] is None for e in g["edges"] if e["kind"] != "dependency")
    assert _graph(report([A("u1", 0, "lab-1", "misc")], ref=None))["catalogue_ref"] == "ZZ-CAT-1"


def test_w5g_g3_g4_monitored_heard_and_status_reason_never_healthy():
    g = _graph(report(cascade(crit=True)))
    n = _nodes(g)
    assert n["c-cache"]["monitored"] is False and n["c-cache"]["status_reason"]["text"] == "not monitored"
    assert n["c-cache"]["status_reason"]["label"] == "UNKNOWN" and n["c-cache"]["status_reason"]["code"] == "GSTATUS"
    open_ = n["c-db"]["status_reason"]
    assert open_["label"] == "OBSERVED" and open_["text"] == "Problem open since 10:02:00" and open_["refs"] == ["a3"]
    g2 = _graph(report(cascade(crit=True), ref=make_ref(cache_monitored=True)))
    assert _nodes(g2)["c-cache"]["status_reason"]["text"].startswith("no alert or heartbeat since ")
    g3 = _graph(report(cascade(crit=True), ref=make_ref(cache_monitored=True),
                       hb=beats(resources=("c-app", "c-svc", "c-db", "c-host", "c-stor", "c-cache"))))
    c = _nodes(g3)["c-cache"]
    assert c["heard"] is True and c["status_reason"] == {"label": "DERIVED", "text": "No problem evidence (not a "
                                                         "health statement)", "refs": ["ZZ-CAT-1"], "code": "GSTATUS"}
    assert "healthy" not in json.dumps([x["status_reason"] for x in g3["nodes"] if "status_reason" in x]).lower()


def test_w5g_g5_context_values_and_concurrent_unmapped():
    g = _graph(report(cascade(crit=True) + [A("u1", 2, "lab-1", "misc")]))
    n = _nodes(g)
    assert n["c-db"]["context"] == "in_situation" and n["c-cache"]["context"] == "neighbour"
    assert n["lab-1"]["context"] == "concurrent_unmapped" and n["lab-1"]["mapped"] is False
    assert n["lab-1"]["status"] != "NO_ALERT" and n["lab-1"]["layer"] is None
    assert not any("lab-1" in (e["from"], e["to"]) for e in g["edges"])


def test_w5g_g6_observed_names_empty_without_aliases():
    assert all(n["observed_names"] == [] for n in _nodes(_graph(report(cascade()))).values())


def test_w5g_g7_layers_by_longest_chain_and_cycles_share_a_layer():
    g = _graph(report(cascade(crit=True), ref=make_ref(services=[SVC])))
    lay = {i: n["layer"] for i, n in _nodes(g).items()}
    assert lay == {"c-app": 2, "c-svc": 3, "c-db": 4, "c-cache": 4, "c-host": 5, "c-stor": 6}
    assert _nodes(g, "application")["APP-ZZ-MB"]["layer"] == 1 and _nodes(g, "service")["BS-ZZ-PAY"]["layer"] == 0
    from cmon.intelligence import _layers
    assert _layers(["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "b")]) == {"a": 2, "b": 3, "c": 3}


def test_w5g_g8_service_nodes_and_serves_edges():
    g = _graph(report(cascade(crit=True), ref=make_ref(services=[SVC])))
    assert _nodes(g, "service")["BS-ZZ-PAY"] == {"id": "BS-ZZ-PAY", "kind": "service", "name": "Payments (synthetic)",
                                                 "country": "ZZ", "customer_facing": True, "layer": 0}
    assert [e for e in g["edges"] if e["kind"] == "serves"] == [
        {"kind": "serves", "from": "APP-ZZ-MB", "to": "BS-ZZ-PAY", "type": "serves", "on_leading_path": False,
         "edge_class": None}]
    kinds = [n["kind"] for n in g["nodes"]]
    assert kinds == sorted(kinds, key=["component", "application", "service"].index)


def test_w5g_g9_impact_paths_start_at_leader_and_add_path_components():
    alerts = [A("a1", 0, "c-stor", "read"), A("a2", 1, "c-host", "disk"), A("a3", 2, "c-db", "pool", Severity.CRITICAL)]
    ref = make_ref(edges_extra=[("c-rpt", "c-app", "calls")], services=[SVC])
    g = _graph(report(alerts, ref=ref))
    assert g["leading"] == "c-stor"
    by_to = {p["to"]: p for p in g["impact_paths"]}
    assert by_to["BS-ZZ-PAY"]["nodes"] == ["c-stor", "APP-ZZ-MB", "BS-ZZ-PAY"]
    assert by_to["APP-ZZ-RP"]["nodes"] == ["c-stor", "c-host", "c-db", "c-svc", "c-app", "c-rpt", "APP-ZZ-RP"]
    assert all(p["nodes"][0] == g["leading"] for p in g["impact_paths"])
    st = by_to["APP-ZZ-RP"]["statement"]
    assert st["label"] == "INFERRED" and st["code"] == "GPATH" and st["text"].startswith(
        "Possible impact path (INFERRED, not observed): c-stor → c-host") and st["text"].endswith(
        "This never changes customer impact.")
    n = _nodes(g)
    assert n["c-app"]["context"] == "impact_path" and n["c-rpt"]["context"] == "impact_path"
    assert n["c-svc"]["context"] == "neighbour"
    assert _graph(report([A("u1", 0, "lab-1", "misc")]))["impact_paths"] == []


def test_w5g_g10_cap_omits_only_unalerted_neighbours():
    from cmon.intelligence import IntelligenceConfig
    g = _graph(report(cascade(crit=True), intelligence=IntelligenceConfig(graph_max_nodes=1)))
    assert g["omitted"]["nodes"] == ["c-cache"] and "graph_max_nodes 1" in g["omitted"]["reason"]
    n = _nodes(g)
    assert "c-cache" not in n and {"c-app", "c-svc", "c-db", "c-host", "c-stor"} <= set(n)
    assert not any("c-cache" in (e["from"], e["to"]) for e in g["edges"])
    assert _graph(report(cascade(crit=True)))["omitted"] == {"nodes": [], "reason": None}


def test_w5g_a7_every_node_belongs_to_the_report_country():
    rep = report(cascade(crit=True) + [A("u1", 2, "lab-1", "misc")], ref=make_ref(services=[SVC]))
    ref_ids = {c.resource_id for c in make_ref().catalogue.components()}
    unmapped = {a.alert_id and g.resource_id for g in rep.groups for a in g.alerts}
    for s in report_to_dict(rep)["situations"]:
        for n in s["dependency_graph"]["nodes"]:
            assert n["country"] == "ZZ"
            if n["kind"] == "component":
                assert n["id"] in ref_ids or n["id"] in unmapped


# --- W5g step 2 (9.10.3): why_not per candidate, C13, feature names ---------------------------------


def _cands(rep):
    return max(report_to_dict(rep)["situations"], key=lambda s: len(s["episode_ids"]))["candidates"]


def test_w5g_a13_why_not_differences_add_up_to_the_score_gap():
    cands = _cands(report(cascade(crit=True)))
    lead = cands[0]
    assert lead["why_not"] == []
    for c in cands[1:]:
        lines = c["why_not"]
        assert all(s["code"] in ("RCWHY", "ROLE") and s["refs"] for s in lines)
        assert all(s["label"] == "DERIVED" for s in lines if s["code"] == "RCWHY")
        gap = lead["score"] - c["score"]
        if gap:
            assert lines[0]["text"] == f"Not leading: {gap} point(s) below {lead['resource_id']}"
            diffs = [s for s in lines[1:] if s["text"][:2] in {f"F{k}" for k in range(1, 8)}]
            total = 0
            for s in diffs:
                mine, theirs = s["text"].split(":")[0].split(" ")[1::2]
                total += int(theirs) - int(mine)
            assert total == gap
            assert [s["text"][:2] for s in diffs] == sorted(s["text"][:2] for s in diffs)
        if c["role"] in ("probable_symptom", "unexplained"):
            assert any(s["code"] == "ROLE" for s in lines)


def test_w5g_a14_tie_names_the_deciding_tie_break():
    alerts = [A("a0", 2, "c-stor", "read", Severity.WARNING), A("a1", 0, "c-host", "disk", Severity.WARNING),
              A("a2", 0, "c-db", "pool", Severity.MAJOR), A("a3", 0, "c-svc", "err", Severity.WARNING)]
    cands = _cands(report(alerts))
    assert cands[0]["score"] == cands[1]["score"]
    assert cands[1]["why_not"][0]["text"] == (f"Not leading: equal score with {cands[0]['resource_id']}; explains "
                                              "fewer affected components (1 vs 2)")


def _c13_alerts():
    return [A("a0", 2, "c-stor", "read", Severity.WARNING), A("a1", 0, "c-host", "disk", Severity.WARNING),
            A("a2", 4, "c-db", "pool", Severity.MAJOR), A("a3", 4, "c-svc", "err", Severity.WARNING)]


def test_w5g_a15_c13_fires_under_its_rule_and_changes_no_score():
    a = main(report(_c13_alerts()))
    roles = {c.resource_id: c for c in a.situation.candidates}
    assert roles["c-stor"].role == "alternative" and roles["c-db"].role == "alternative"
    c13 = [(c.resource_id, s) for c in a.situation.candidates for s in c.conflicting if s.code == "C13"]
    assert [(r, s.text) for r, s in c13] == [("c-db", "c-db depends on alternative c-stor, whose problem started "
                                                      "2 min earlier")]
    assert c13[0][1].label.value == "INFERRED" and c13[0][1].refs == ("ZZ-CAT-1", "a0")
    assert [(c.resource_id, c.score) for c in a.situation.candidates] == \
           [(c.resource_id, sum(f.points for f in c.features)) for c in a.situation.candidates]


def test_w5g_a15_c13_needs_more_than_lead_tolerance():
    from cmon.correlation import CorrelationConfig
    a = main(report(_c13_alerts(), correlation=CorrelationConfig(lead_tolerance=timedelta(minutes=2))))
    assert not any(s.code == "C13" for c in a.situation.candidates for s in c.conflicting)


def test_w5g_c13_does_not_fire_in_the_base_style_cascade():
    a = main(report(cascade(crit=True)))
    assert not any(s.code == "C13" for c in a.situation.candidates for s in c.conflicting)


def test_w5g_feature_names_with_f7_from_lead_tolerance():
    from cmon.correlation import CorrelationConfig
    names = {f["code"]: f["name"] for f in _cands(report(cascade(crit=True)))[0]["features"]}
    assert names == {"F1": "Deepest affected component", "F2": "Explains other affected components",
                     "F3": "Earliest problem", "F4": "Condition type hint (inferred)", "F5": "Two or more sources",
                     "F6": "Highest severity", "F7": "A dependant started earlier (more than 60 s)"}
    rep = report(cascade(crit=True), correlation=CorrelationConfig(lead_tolerance=timedelta(seconds=90)))
    assert _cands(rep)[0]["features"][-1]["name"] == "A dependant started earlier (more than 90 s)"


def test_ex_1_no_action_why_not_lists_monitor_and_call():
    ex = report_to_dict_situation(report([A("i1", 0, "c-app", "err", Severity.INFO)]))
    assert ex["recommendation"] == "no_action"
    assert sorted(w["alternative"] for w in ex["why_not"]) == ["call_administrator", "monitor"]


# --- W5g step 4 (9.10.4): PI-1 recurrence watch ---------------------------------------------------


def _watch(rep, rid=None):
    f = max(report_to_dict(rep)["situations"], key=lambda s: len(s["episode_ids"]))["forecast"]
    w = f["recurrence_watch"]
    return [x for x in w if rid is None or x["resource_id"] == rid], f


def _repeats(minutes, rid="c-stor", kind="read"):
    return [A(f"r{i}", m, rid, kind) for i, m in enumerate(minutes)]


def test_w5g_a16_pi1_counts_and_statuses_match_a_hand_count():
    # default RP-GLOBAL: more than 5 in 60 min
    [w], f = _watch(report(_repeats([0, 10, 20, 30, 40]), as_of={"ZZ": T0 + timedelta(minutes=45)}), "c-stor")
    assert (w["count"], w["status"], w["threshold_count"], w["window_minutes"]) == (5, "next_exceeds", 5, 60)
    assert w["anchor_at"] == T0.isoformat() and w["window_end"] == (T0 + timedelta(minutes=60)).isoformat()
    assert w["statement"]["label"] == "DERIVED" and w["statement"]["code"] == "RWATCH"
    assert w["statement"]["text"] == ("c-stor read_latency: 5 alerts since 10:00:00 (window to 11:00:00); "
                                      "more than 5 in 60 min is a material recurrence after an approval (RP-GLOBAL v1); "
                                      "1 more would exceed it. This counts toward T8 only after an approval baseline.")
    assert [o["status"] for o in f["recurrence_outlook"]] == ["insufficient_history"]  # 45 min of data
    [w] = _watch(report(_repeats([0, 10, 20, 30, 40, 60])), "c-stor")[0]  # 60 min exactly: inclusive
    assert (w["count"], w["status"]) == (6, "exceeded") and "it is already exceeded" in w["statement"]["text"]
    [w] = _watch(report(_repeats([0, 8, 16, 24, 32, 40, 48, 56, 64])), "c-stor")[0]  # 64 min: a new window
    assert (w["count"], w["anchor_at"], w["status"]) == (1, (T0 + timedelta(minutes=64)).isoformat(), "below")
    [w] = _watch(report(_repeats([0, 10]), as_of={"ZZ": T0 + timedelta(minutes=61)}), "c-stor")[0]
    assert w["status"] == "window_closed"


def test_w5g_pi1_uses_the_situation_profile_threshold():
    from cmon.acknowledgement import FollowUpThresholds  # noqa: F401  (profiles resolved by the report)
    rp = K.review_profiles("ZZ", [K.profile("RP-ZZ-MB", "APP-ZZ-MB", follow_up={"recurrence": {
        "count": 2, "window_minutes": 30}})])
    ref = make_ref(review_profiles=rp, global_review_profiles=K.global_profiles())
    [w] = _watch(report(_repeats([0, 5]), ref=ref), "c-stor")[0]
    assert (w["threshold_count"], w["window_minutes"], w["status"]) == (2, 30, "next_exceeds")
    assert w["profiles"] == [["RP-ZZ-MB", 1]] and "(RP-ZZ-MB v1)" in w["statement"]["text"]


def test_w5g_a19_forecast_is_purely_additive(monkeypatch):
    import cmon.intelligence as I
    alerts = cascade(crit=True)
    with_ = report_to_dict(report(alerts))
    monkeypatch.setattr(I, "_forecast", lambda *a, **k: None)
    without = report_to_dict(report(alerts))
    for s in with_["situations"]:
        s.pop("forecast")
    for s in without["situations"]:
        s.pop("forecast")
    assert json.dumps(with_, sort_keys=True) == json.dumps(without, sort_keys=True)


def test_w5g_situations_view_gains_candidates_details_and_watch_only():
    rep = report(cascade(crit=True))
    v = max(situations_view(rep)["situations"], key=lambda s: len(s["group_ids"]))
    d = max(report_to_dict(rep)["situations"], key=lambda s: len(s["episode_ids"]))
    assert v["candidates"] == d["candidates"]
    assert v["affected_application_details"] == d["snapshot"]["affected_application_details"]
    assert v["forecast"] == {"recurrence_watch": d["forecast"]["recurrence_watch"]}  # no outlook (SDN-11)


# --- W5g step 6 (9.10.4): PI-2 recurrence outlook, computed but hidden (SDN-11) -------------------


DAY = 24 * 60


def _episodes(days, rid="c-stor", kind="read"):
    """One problem alert per listed day offset, each cleared 5 minutes later."""
    out = []
    for i, d in enumerate(days):
        out += [A(f"p{i}", d * DAY, rid, kind), A(f"k{i}", d * DAY + 5, rid, kind, Severity.INFO, state="OK")]
    return out


def _outlook(rep, rid="c-stor"):
    return [o for s in report_to_dict(rep)["situations"] for o in s["forecast"]["recurrence_outlook"]
            if o["resource_id"] == rid]


def test_w5g_pi2_poisson_probability_matches_a_hand_computation():
    rep = report(_episodes([0, 2, 4, 6]), as_of={"ZZ": T0 + timedelta(days=8)}, coverage_start={"ZZ": T0})
    o = _outlook(rep)[-1]
    # 4 episodes in 192 h: rate 4/192 per hour; p = 1 - exp(-4/192 * 24) = 1 - exp(-0.5) = 0.393
    assert o["status"] == "forecast" and o["probability"] == 0.39
    assert o["base_rate"] == {"episodes": 4, "coverage_hours": 192.0} and o["horizon_hours"] == 24.0
    assert o["method"] == "P1-poisson v1" and o["naive_recent"] is True  # 3 episodes in the last 7 days
    assert set(o) == {"resource_id", "condition_key", "status", "probability", "horizon_hours", "base_rate",
                      "naive_recent", "method", "statement"}


def test_w5g_a17_pi2_insufficient_under_7_days_or_under_3_episodes():
    short = _outlook(report(_episodes([0, 1, 2, 3]), as_of={"ZZ": T0 + timedelta(days=6)},
                            coverage_start={"ZZ": T0}))[-1]
    assert short["status"] == "insufficient_history" and short["probability"] is None
    assert "needs 7 days of history; have 144 h 0 min" in short["statement"]["text"]
    few = _outlook(report(_episodes([0, 7]), as_of={"ZZ": T0 + timedelta(days=8)}, coverage_start={"ZZ": T0}))[-1]
    assert few["status"] == "insufficient_history" and "needs 3 episodes; have 2" in few["statement"]["text"]
    assert few["base_rate"]["episodes"] == 2 and few["naive_recent"] is None
    # Change the facts: one more episode passes the gate.
    more = _outlook(report(_episodes([0, 4, 7]), as_of={"ZZ": T0 + timedelta(days=8)},
                           coverage_start={"ZZ": T0}))[-1]
    assert more["status"] == "forecast"


def test_w5g_a18_pi2_statements_say_forecast_not_observed_and_are_inferred():
    rep = report(_episodes([0, 2, 4, 6]), as_of={"ZZ": T0 + timedelta(days=8)}, coverage_start={"ZZ": T0})
    for o in _outlook(rep):
        st = o["statement"]
        assert st["code"] == "FCAST" and st["text"].startswith("Forecast, not observed: ")
        assert st["text"].endswith("It changes no recommendation, tier or trigger.")
        if o["status"] == "forecast":
            assert st["label"] == "INFERRED" and st["refs"] == ["P1-poisson v1", "SDN-11"]
            assert "about 0.39" in st["text"]
        else:
            assert st["label"] == "UNKNOWN" and st["refs"] == []


def test_w5g_pi2_naive_recent_needs_two_episodes_in_the_last_7_days():
    o = _outlook(report(_episodes([0, 1, 2, 9]), as_of={"ZZ": T0 + timedelta(days=10)},
                        coverage_start={"ZZ": T0}))[-1]
    assert o["status"] == "forecast" and o["naive_recent"] is False  # only day 9 is in the last 7 days


def test_w5g_pi2_is_hidden_from_the_analyst_view_text_report_and_ledger():
    rep = report(_episodes([0, 2, 4, 6]), as_of={"ZZ": T0 + timedelta(days=8)}, coverage_start={"ZZ": T0})
    assert any(o["status"] == "forecast" for o in _outlook(rep))
    view = json.dumps(situations_view(rep))
    assert "recurrence_outlook" not in view and "FCAST" not in view and "Forecast, not observed" not in view
    assert "Forecast" not in render_report_text(rep)
    snaps = json.dumps([s["snapshot"] for s in report_to_dict(rep)["situations"]])
    assert "FCAST" not in snaps and "recurrence_outlook" not in snaps


def test_w5g_pi2_changes_no_recommendation_or_tier(monkeypatch):
    import cmon.intelligence as I
    alerts = _episodes([0, 2, 4, 6])
    kw = dict(as_of={"ZZ": T0 + timedelta(days=8)}, coverage_start={"ZZ": T0})
    with_ = report_to_dict(report(alerts, **kw))
    monkeypatch.setattr(I, "_recurrence_outlook", lambda *a, **k: [])
    without = report_to_dict(report(alerts, **kw))
    for d in (with_, without):
        for s in d["situations"]:
            s["forecast"].pop("recurrence_outlook")
    assert json.dumps(with_, sort_keys=True) == json.dumps(without, sort_keys=True)


def test_w5g_pi2_config_parameters_validate():
    c = IntelligenceConfig()
    assert (c.forecast_min_history, c.forecast_min_events, c.forecast_horizon) == (
        timedelta(days=7), 3, timedelta(hours=24))
    for bad in (dict(forecast_min_events=0), dict(forecast_horizon=timedelta(0)),
                dict(forecast_min_history=timedelta(days=-1))):
        with pytest.raises(ValueError):
            IntelligenceConfig(**bad)
    rep = report(_episodes([0, 2, 4, 6]), as_of={"ZZ": T0 + timedelta(days=8)}, coverage_start={"ZZ": T0},
                 intelligence=IntelligenceConfig(forecast_horizon=timedelta(hours=48), forecast_min_events=5))
    o = _outlook(rep)[-1]
    assert o["status"] == "insufficient_history" and o["horizon_hours"] == 48.0


def test_w5g_pi2_describe_appends_forecast_parameters_only_when_not_default():
    default = IntelligenceConfig().describe()
    assert default == "ownership max age 180 days, transient_max 10 min, recurrence_window 1440 min"
    assert "forecast" not in default
    changed = IntelligenceConfig(forecast_horizon=timedelta(hours=36)).describe()
    assert changed == default + ", forecast_min_history 7 days, forecast_min_events 3, forecast_horizon 36 h"
    assert IntelligenceConfig(forecast_min_events=5).describe().endswith(
        ", forecast_min_history 7 days, forecast_min_events 5, forecast_horizon 24 h")
    assert "forecast_min_history 10 days" in IntelligenceConfig(forecast_min_history=timedelta(days=10)).describe()
