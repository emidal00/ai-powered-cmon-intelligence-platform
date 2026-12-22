"""Correlation and probable-root-cause ranking (I-9), Tala (Dev-2).

A small generic topology (``ZZ`` country, ``c-*`` components) exercises each rule
of correlation-strategy.md sections 2-4 with a scenario and a variant that
should change the answer. Grouping, lifecycle and briefing come from Omar's
modules, or from the test-only stand-ins while those are not on the branch.

Criteria: R8.1, R8.2, R8.3, R8.4, R8.5, R8.7, R8.8, R8.9, R8.10, R8.11, R4.7, R4.8,
R4.10, R10.1, QA-D-13, QA-D-14, QA-D-15, QA-D-27, QA-D-33.
"""

from __future__ import annotations

import importlib
import random
from datetime import datetime, timedelta, timezone

import pytest

import refkit as K
from cmon.correlation import (
    MODERATE, NO_ALTERNATIVE, ROOT_CAUSE_HEADING, SINGLE, STRONG, CorrelationConfig, build_situations,
    situation_id_for,
)
from cmon.models import Alert, Heartbeat, Severity
from cmon.reference import reference_from_documents

pytestmark = pytest.mark.usefixtures("standin_pipeline")

T0 = datetime(2026, 5, 4, 10, 0, tzinfo=timezone.utc)
COND = {"disk": "Disk wait high", "read": "Read latency high", "err": "Error rate high",
        "pool": "Connection pool exhausted", "link": "Link error count high", "misc": "Widget anomaly"}
CAT = {"c-app": "application", "c-svc": "application", "c-db": "database", "c-host": "server",
       "c-stor": "storage", "c-net": "network", "c-other": "application", "c-hr": "database", "lab-1": "server"}


def _dictionary():
    return K.dictionary("DICT-ZZ-A", "ZZ", [
        K.cond("disk_wait", "resource_saturation", [["filesystem", "wait"]]),
        K.cond("read_latency", "latency", [["read", "latency"]]),
        K.cond("err_rate", "error_rate", [["error", "rate"]]),
        K.cond("pool", "resource_exhaustion", [["connection", "pool"]]),
        K.cond("link_errors", "connectivity", [["link", "error"]]),
    ])


def _ref(edges=None, extra_comps=(), apps=None, country="ZZ"):
    apps = apps or [K.app("APP-ZZ-A", "TIER1", dictionary="DICT-ZZ-A")]
    comps = [K.comp(r, ["APP-ZZ-A"], category=CAT[r], monitored_by=["mon-a", "mon-b"])
             for r in ("c-app", "c-svc", "c-db", "c-host", "c-stor", "c-net")] + list(extra_comps)
    if edges is None:
        edges = [("c-app", "c-svc", "calls"), ("c-svc", "c-db", "stores_in"), ("c-db", "c-host", "runs_on"),
                 ("c-host", "c-stor", "uses_storage"), ("c-host", "c-net", "routes_via")]
    cat = K.catalogue(country, apps, comps, edges)
    d = _dictionary()
    return reference_from_documents(country, catalogue=cat, dictionaries=[d],
                                    sources=K.sources(country, [("mon-a", 1, False), ("mon-b", 1, False)]),
                                    global_policies=K.global_policies())


def A(aid, minute, rid, kind, sev=Severity.MAJOR, source="mon-a", state=None, country="ZZ"):
    title = COND.get(kind, kind)
    return Alert(alert_id=aid, timestamp=T0 + timedelta(minutes=minute), country=country, resource_id=rid,
                 source=source, category=CAT.get(rid, "application"), severity=sev, title=title, state=state)


def run(alerts, ref, as_of=None, heartbeats=(), cfg=None):
    grouping = importlib.import_module("cmon.grouping")
    lifecycle = importlib.import_module("cmon.lifecycle")
    as_of = as_of or max(a.timestamp for a in alerts)
    groups = grouping.group_alerts(alerts, None, reference={ref.country: ref})
    episodes = lifecycle.build_episodes(groups, list(heartbeats), ref, as_of, None)
    return groups, episodes, build_situations(groups, episodes, ref, as_of, cfg, heartbeats=heartbeats)


def cascade():
    """Storage first, then host, db, svc, app; net later. Each one source."""
    return [A("a1", 0, "c-stor", "read"), A("a2", 1, "c-host", "disk"), A("a3", 2, "c-db", "pool"),
            A("a4", 3, "c-svc", "err"), A("a5", 4, "c-app", "err"), A("a6", 6, "c-net", "link", Severity.WARNING)]


def cand(sit, rid):
    return next(c for c in sit.candidates if c.resource_id == rid)


def feat(c, code):
    return next(f for f in c.features if f.code == code)


def codes(stmts):
    return [s.code for s in stmts]


def main_situation(sits):
    return max(sits, key=lambda s: len(s.episode_ids))


# --- R8.1, R4.8: link rule and situations ----------------------------------------------


def test_r8_1_cascade_forms_one_situation_and_every_group_is_in_exactly_one():
    groups, eps, sits = run(cascade(), _ref())
    assert len(sits) == 1
    assert sorted(g for s in sits for g in s.group_ids) == sorted(g.group_id for g in groups)
    assert {s.country for s in sits} == {"ZZ"}
    assert all(l.catalogue_ref == "ZZ-CAT-1" for s in sits for l in s.links)


def test_r4_8_window_is_inclusive_at_ten_minutes():
    ref = _ref()
    _, _, sits = run([A("x1", 0, "c-db", "pool"), A("x2", 10, "c-svc", "err")], ref)
    assert len(sits) == 1
    _, _, sits = run([A("x1", 0, "c-db", "pool"), A("x2", 10.02, "c-svc", "err")], ref)
    assert len(sits) == 2


def test_r4_8_path_limited_to_two_hops_but_intermediate_need_not_alert():
    ref = _ref()
    _, _, sits = run([A("x1", 0, "c-host", "disk"), A("x2", 1, "c-svc", "err")], ref)  # 2 hops via silent c-db
    assert len(sits) == 1 and sits[0].links[0].path[0].to_id == "c-db"
    _, _, sits = run([A("x1", 0, "c-stor", "read"), A("x2", 1, "c-svc", "err")], ref)  # 3 hops
    assert len(sits) == 2
    _, _, sits = run([A("x1", 0, "c-stor", "read"), A("x2", 1, "c-svc", "err")], ref,
                     cfg=CorrelationConfig(max_hops=3))
    assert len(sits) == 1


def test_r8_7_unmapped_component_is_never_linked():
    _, _, sits = run(cascade() + [A("u1", 1, "lab-1", "misc")], _ref())
    lab = [s for s in sits if any("lab" in g for g in [s.situation_key]) or not s.mapped]
    assert len(lab) == 1 and not lab[0].mapped and lab[0].candidates == ()
    assert lab[0].confidence.label.value == "UNKNOWN"


def test_r8_1_episode_below_min_severity_forms_its_own_situation():
    alerts = [A("x1", 0, "c-db", "pool"), A("x2", 1, "c-svc", "err", Severity.INFO)]
    _, _, sits = run(alerts, _ref())
    assert len(sits) == 2
    _, _, sits = run(alerts, _ref(), cfg=CorrelationConfig(min_severity=Severity.INFO))
    assert len(sits) == 1


def test_r10_1_correlation_refuses_another_countrys_groups():
    ref = _ref()
    groups, eps, _ = run(cascade(), ref)
    from cmon.reference import empty_reference
    other = empty_reference("ZY")
    with pytest.raises(ValueError, match="one country only"):
        build_situations(groups, eps, other, T0 + timedelta(hours=1))


# --- identity and key: QA-D-27 ------------------------------------------------------------


def test_qa_d_27_situation_id_is_content_addressed_and_key_is_stable():
    _, _, s1 = run(cascade(), _ref())
    _, _, s2 = run(cascade() + [A("a7", 7, "c-app", "err")], _ref())
    assert s1[0].situation_key == s2[0].situation_key == "ZZ:a1"
    assert s1[0].situation_id != s2[0].situation_id
    assert s1[0].situation_id == situation_id_for("ZZ", s1[0].group_ids)


# --- recovery placement --------------------------------------------------------------------


def test_recovery_groups_join_their_episode_or_a_situation_on_the_same_resource():
    from cmon.models import SourceState
    alerts = cascade() + [A("r1", 8, "c-db", "pool", Severity.INFO, state=SourceState.OK),       # linked
                          A("r2", 5, "c-stor", "Array health", Severity.INFO, "mon-b", SourceState.OK),  # unlinked
                          A("r3", 50, "c-other", "misc", Severity.INFO, state=SourceState.OK)]  # unmapped, alone
    ref = _ref(extra_comps=[])
    groups, _, sits = run(alerts, ref)
    kinds = {g.group_id: g for g in groups}
    main = main_situation(sits)
    rec_in_main = [kinds[g] for g in main.group_ids if kinds[g].kind == "recovery"]
    assert {a.alert_id for g in rec_in_main for a in g.alerts} == {"r1", "r2"}
    alone = [s for s in sits if s is not main]
    assert len(alone) == 1 and alone[0].situation_key == "ZZ:r3"


# --- features F1-F7: R8.3, R8.9 --------------------------------------------------------------


def test_r8_3_scores_equal_the_sum_of_features_and_all_seven_are_printed():
    _, _, sits = run(cascade(), _ref())
    for c in sits[0].candidates:
        assert [f.code for f in c.features] == ["F1", "F2", "F3", "F4", "F5", "F6", "F7"]
        assert c.score == sum(f.points for f in c.features)


def test_f1_deepest_affected_and_f2_explains_others_capped():
    sit = run(cascade(), _ref())[2][0]
    stor, host = cand(sit, "c-stor"), cand(sit, "c-host")
    assert feat(stor, "F1").points == 3 and feat(host, "F1").points == 0
    assert stor.explained == ("c-app", "c-db", "c-host", "c-svc") and feat(stor, "F2").points == 3
    assert feat(cand(sit, "c-svc"), "F2").points == 1 and feat(cand(sit, "c-app"), "F2").points == 0


def test_f3_earliest_with_inclusive_tolerance():
    ref = _ref()
    sit = run([A("x1", 0, "c-db", "pool"), A("x2", 1, "c-svc", "err")], ref)[2][0]
    assert feat(cand(sit, "c-svc"), "F3").points == 2  # 60 s exactly: inclusive
    sit = run([A("x1", 0, "c-db", "pool"), A("x2", 1.02, "c-svc", "err")], ref)[2][0]
    assert feat(cand(sit, "c-svc"), "F3").points == 0


def test_f4_class_hint_cause_symptom_neutral_and_c1():
    sit = run(cascade(), _ref())[2][0]
    assert feat(cand(sit, "c-host"), "F4").points == 1        # resource_saturation: cause
    assert feat(cand(sit, "c-stor"), "F4").points == -1       # latency: symptom
    assert feat(cand(sit, "c-net"), "F4").points == 0         # connectivity: neutral
    assert feat(cand(sit, "c-stor"), "F4").statement.label.value == "INFERRED"
    assert "C1" in codes(cand(sit, "c-stor").conflicting)
    assert "C1" not in codes(cand(sit, "c-host").conflicting)


def test_f5_corroboration_and_c2():
    alerts = cascade()
    sit = run(alerts, _ref())[2][0]
    assert feat(cand(sit, "c-stor"), "F5").points == 0 and "C2" in codes(cand(sit, "c-stor").conflicting)
    sit = run(alerts + [A("b1", 0.5, "c-stor", "read", source="mon-b")], _ref())[2][0]
    assert feat(cand(sit, "c-stor"), "F5").points == 1 and "C2" not in codes(cand(sit, "c-stor").conflicting)


def test_f6_highest_severity_and_c7():
    alerts = cascade()
    alerts[2] = A("a3", 2, "c-db", "pool", Severity.CRITICAL)
    sit = run(alerts, _ref())[2][0]
    assert feat(cand(sit, "c-db"), "F6").points == 1 and feat(cand(sit, "c-stor"), "F6").points == 0
    assert "C7" in codes(cand(sit, "c-stor").conflicting)
    assert "C7" not in codes(cand(sit, "c-db").conflicting)


def test_r8_9_f7_penalises_a_provider_that_starts_after_its_dependants_and_c3():
    # c-net starts 4 min after c-host, which depends on it.
    sit = run(cascade(), _ref())[2][0]
    net = cand(sit, "c-net")
    assert feat(net, "F7").points == -2 and "C3" in codes(net.conflicting)
    assert feat(cand(sit, "c-stor"), "F7").points == 0
    # Variant: the network starts first; no F7.
    alerts = [a for a in cascade() if a.resource_id != "c-net"] + [A("n0", -0.5, "c-net", "link", Severity.WARNING)]
    sit = run(alerts, _ref())[2][0]
    assert feat(cand(sit, "c-net"), "F7").points == 0


# --- ordering, roles, confidence: R8.10, R8.4, R8.9 -----------------------------------------


def test_tie_break_order_and_rank_numbers():
    sit = run(cascade(), _ref())[2][0]
    ranks = [(c.rank, c.resource_id) for c in sit.candidates]
    assert [r for r, _ in ranks] == list(range(1, len(ranks) + 1))
    keys = [(-c.score, -len(c.explained)) for c in sit.candidates]
    assert keys == sorted(keys)


def test_r8_10_every_component_has_exactly_one_role_and_symptoms_name_the_earlier_provider():
    sit = run(cascade(), _ref())[2][0]
    roles = {c.resource_id: c.role for c in sit.candidates}
    assert roles["c-stor"] == "leading"
    assert set(roles.values()) <= {"leading", "alternative", "probable_symptom", "unexplained"}
    assert list(roles.values()).count("leading") == 1
    sym = [c for c in sit.candidates if c.role == "probable_symptom"]
    assert sym
    for c in sym:
        line = next(s for s in c.supporting if s.code == "ROLE")
        assert "whose problem started earlier" in line.text and line.label.value == "INFERRED"


def test_r8_10_alternative_via_independent_branch_and_no_alternative_line():
    sit = run(cascade(), _ref())[2][0]
    assert cand(sit, "c-net").role == "alternative"  # F1: an independent branch
    # Variant: without the network episode there is no F1 branch other than the leader.
    alerts = [a for a in cascade() if a.resource_id != "c-net"]
    alerts = [a if a.resource_id != "c-stor" else A("a1", 0, "c-stor", "disk") for a in alerts]
    sit = run(alerts, _ref())[2][0]
    assert not any(c.role == "alternative" for c in sit.candidates)
    from cmon.intelligence import _root_cause
    assert any(s.text == NO_ALTERNATIVE for s in _root_cause(sit))


def test_r8_4_confidence_single_strong_moderate_tie():
    ref = _ref()
    single = run([A("x1", 0, "c-db", "pool")], ref)[2][0]
    assert single.confidence.text == SINGLE and single.candidates[0].features == ()
    sit = run(cascade(), ref)[2][0]
    assert sit.confidence.text.startswith(MODERATE)
    # Strong: corroborated, highest, cause hint, deep, explains many, no conflicts.
    strong = [A("s1", 0, "c-host", "disk", Severity.CRITICAL), A("s2", 0.2, "c-host", "disk", Severity.CRITICAL, "mon-b"),
              A("s3", 2, "c-db", "pool"), A("s4", 3, "c-svc", "err")]
    sit = run(strong, ref)[2][0]
    lead = sit.candidates[0]
    assert lead.resource_id == "c-host" and lead.conflicting == ()
    assert sit.confidence.text.startswith(STRONG)
    # Tie: two independent equal branches.
    tie = [A("t1", 0, "c-stor", "misc"), A("t2", 0, "c-net", "misc"), A("t3", 1, "c-host", "misc")]
    sit = run(tie, ref)[2][0]
    assert sit.confidence.text.startswith("No single leading candidate: tie between c-net and c-stor")
    assert sit.confidence.label.value == "INFERRED"


def test_r8_9_strong_needs_no_conflict_against_the_leader():
    ref = _ref()
    base = [A("s1", 0, "c-host", "disk", Severity.CRITICAL), A("s2", 0.2, "c-host", "disk", Severity.CRITICAL, "mon-b"),
            A("s3", 2, "c-db", "pool"), A("s4", 3, "c-svc", "err")]
    from cmon.models import SourceState
    variant = base + [A("ok", 1, "c-host", "Health check", Severity.INFO, "mon-c", SourceState.OK)]  # C10
    sit = run(variant, ref)[2][0]
    assert "C10" in codes(sit.candidates[0].conflicting)
    # Moderate, not strong; with no alternative candidate the wording does not point to one (W10-08).
    from cmon.correlation import MODERATE_NO_ALTERNATIVE
    assert sit.confidence.text.startswith(MODERATE_NO_ALTERNATIVE)


def test_qa_d_15_sensitivity_line_when_timing_decides():
    sit = run(cascade(), _ref())[2][0]
    without_timing = sorted(sit.candidates, key=lambda c: (-sum(f.points for f in c.features if f.code not in ("F3", "F7")),
                                                            -len(c.explained)))[0]
    if without_timing.resource_id != sit.candidates[0].resource_id:
        assert sit.sensitivity is not None and sit.sensitivity.code == "SENS"
        assert without_timing.resource_id in sit.sensitivity.text
    # Variant where timing does not decide: no line.
    strong = [A("s1", 0, "c-host", "disk", Severity.CRITICAL), A("s2", 0.2, "c-host", "disk", Severity.CRITICAL, "mon-b"),
              A("s3", 2, "c-db", "pool")]
    assert run(strong, _ref())[2][0].sensitivity is None


def test_r8_9_sensitivity_line_fires_on_a_constructed_timing_flip():
    # c-net explains more (c-host and c-other) but starts last; c-stor leads only through F3/F7.
    edges = [("c-host", "c-stor", "uses_storage"), ("c-host", "c-net", "routes_via"), ("c-other", "c-net", "routes_via")]
    ref = _ref(edges=edges, extra_comps=[K.comp("c-other", ["APP-ZZ-A"])])
    alerts = [A("a1", 0, "c-stor", "misc"), A("a2", 1, "c-host", "misc"), A("o1", 1.5, "c-other", "misc"),
              A("a6", 3, "c-net", "misc")]
    sit = run(alerts, ref)[2][0]
    assert sit.candidates[0].resource_id == "c-stor"
    assert sit.sensitivity is not None and "c-net" in sit.sensitivity.text


# --- conflicting evidence C4-C12: R8.5, R8.11 ------------------------------------------------


def test_c4_overlapping_explanations_name_each_other():
    sit = run(cascade(), _ref())[2][0]
    c4 = [s.text for s in cand(sit, "c-stor").conflicting if s.code == "C4"]
    assert any(t.startswith("c-net ") for t in c4) and any(t.startswith("c-host ") for t in c4)
    assert all("also explains" in t for t in c4)


def test_c5_unexplained_component():
    # c-other depends on c-net (an affected alternative), not on the leader, and scores low: unexplained.
    other = K.comp("c-other", ["APP-ZZ-A"], category="application")
    edges = [("c-app", "c-svc", "calls"), ("c-svc", "c-db", "stores_in"), ("c-db", "c-host", "runs_on"),
             ("c-host", "c-stor", "uses_storage"), ("c-host", "c-net", "routes_via"), ("c-other", "c-net", "routes_via")]
    ref = _ref(edges=edges, extra_comps=[other])
    alerts = [A("a1", 0, "c-stor", "read"), A("a2", 1, "c-host", "disk"), A("a3", 2, "c-db", "pool"),
              A("a5", 3, "c-svc", "err"), A("n1", 5, "c-net", "link", Severity.WARNING), A("o1", 6, "c-other", "err")]
    sit = run(alerts, ref)[2][0]
    roles = {c.resource_id: c.role for c in sit.candidates}
    assert roles["c-stor"] == "leading" and roles["c-other"] == "unexplained"
    assert "C5" in codes(sit.candidates[0].conflicting)
    # Variant: without c-other there is no unexplained component and no C5.
    sit = run(alerts[:-1], ref)[2][0]
    assert "C5" not in codes(sit.candidates[0].conflicting)


def test_c6_dependant_recovered_before_the_candidate():
    from cmon.models import SourceState
    alerts = [A("a1", 0, "c-host", "disk"), A("a2", 1, "c-db", "pool"),
              A("r2", 5, "c-db", "pool", Severity.INFO, state=SourceState.OK)]
    sit = run(alerts, _ref())[2][0]
    assert "C6" in codes(cand(sit, "c-host").conflicting)
    alerts.append(A("r1", 4, "c-host", "disk", Severity.INFO, state=SourceState.OK))  # provider recovers first
    sit = run(alerts, _ref())[2][0]
    assert "C6" not in codes(cand(sit, "c-host").conflicting)
    assert "R" in codes(cand(sit, "c-host").supporting)


def test_r8_8_qa_d_33_cycle_members_get_no_f1_from_each_other_and_raise_c8():
    edges = [("c-svc", "c-db", "calls"), ("c-db", "c-svc", "calls")]
    sit = run([A("x1", 0, "c-svc", "err"), A("x2", 0.5, "c-db", "pool")], _ref(edges=edges))[2][0]
    for rid in ("c-svc", "c-db"):
        c = cand(sit, rid)
        assert feat(c, "F1").points == 0 and c.explained == ()
        assert "C8" in codes(c.conflicting)


def test_c9_pre_existing_condition():
    # A long c-stor episode (0-4 min) still links to c-host at 12 min (within W of its end), but it started
    # more than W before every other episode.
    alerts = [A("old1", 0, "c-stor", "read"), A("old2", 4, "c-stor", "read"), A("a2", 12, "c-host", "disk"),
              A("a3", 12.5, "c-db", "pool")]
    sit = main_situation(run(alerts, _ref())[2])
    assert "C9" in codes(cand(sit, "c-stor").conflicting)
    assert "C9" not in codes(cand(sit, "c-host").conflicting)


def test_c10_recovery_or_healthy_check_during_the_open_episode():
    from cmon.models import SourceState
    alerts = cascade() + [A("hc", 2, "c-stor", "Health check", Severity.INFO, "mon-c", SourceState.OK)]
    sit = run(alerts, _ref())[2][0]
    assert [s.refs for s in cand(sit, "c-stor").conflicting if s.code == "C10"] == [("hc",)]
    # Variant: remove that event and only the C10 item disappears.
    base = run(cascade(), _ref())[2][0]
    with_c10 = [s for s in cand(sit, "c-stor").conflicting if s.code != "C10"]
    assert codes(with_c10) == codes(cand(base, "c-stor").conflicting)
    assert [c.resource_id for c in sit.candidates] == [c.resource_id for c in base.candidates]
    hb = [Heartbeat("ZZ", "c-stor", "mon-c", T0 + timedelta(minutes=1), healthy=True)]
    sit = run(cascade(), _ref(), heartbeats=hb)[2][0]
    assert "C10" in codes(cand(sit, "c-stor").conflicting)


def test_c11_recovery_just_before_the_first_problem():
    from cmon.models import SourceState
    alerts = cascade() + [A("early", -0.5, "c-stor", "Read latency", Severity.INFO, "mon-b", SourceState.OK)]
    sit = run(alerts, _ref())[2][0]
    assert "C11" in codes(cand(sit, "c-stor").conflicting)


def test_c12_concurrent_unmapped_alert_on_the_leader_only():
    sit = main_situation(run(cascade() + [A("u1", 2, "lab-1", "misc")], _ref())[2])
    lead = sit.candidates[0]
    assert "C12" in codes(lead.conflicting)
    assert all("C12" not in codes(c.conflicting) for c in sit.candidates[1:])
    sit = main_situation(run(cascade() + [A("u1", 2, "lab-1", "misc", Severity.INFO)], _ref())[2])
    assert "C12" not in codes(sit.candidates[0].conflicting)


def test_qa_d_14_shared_infrastructure_flag_and_c5_on_the_shared_component():
    apps = [K.app("APP-ZZ-A", "TIER1", dictionary="DICT-ZZ-A"), K.app("APP-ZZ-H", "TIER3")]
    extra = [K.comp("c-hr", ["APP-ZZ-H"], category="database")]
    edges = [("c-db", "c-stor", "uses_storage"), ("c-hr", "c-stor", "uses_storage")]
    cat_apps = apps
    ref = reference_from_documents("ZZ", catalogue=K.catalogue("ZZ", cat_apps, [
        K.comp("c-db", ["APP-ZZ-A"], category="database"), K.comp("c-hr", ["APP-ZZ-H"], category="database"),
        K.comp("c-stor", ["APP-ZZ-A", "APP-ZZ-H"], category="storage")], edges), dictionaries=[_dictionary()],
        global_policies=K.global_policies())
    sit = run([A("s", 0, "c-stor", "read"), A("d", 1, "c-db", "pool"), A("h", 1, "c-hr", "misc")], ref)[2][0]
    assert sit.shared_infrastructure is not None and "c-stor" in sit.shared_infrastructure.text
    assert any(s.code == "C5" and "shared component" in s.text for s in cand(sit, "c-stor").conflicting)
    # Variant: the two databases share an application: no flag.
    ref2 = reference_from_documents("ZZ", catalogue=K.catalogue("ZZ", cat_apps, [
        K.comp("c-db", ["APP-ZZ-A"], category="database"), K.comp("c-hr", ["APP-ZZ-A"], category="database"),
        K.comp("c-stor", ["APP-ZZ-A", "APP-ZZ-H"], category="storage")], edges), dictionaries=[_dictionary()],
        global_policies=K.global_policies())
    sit = run([A("s", 0, "c-stor", "read"), A("d", 1, "c-db", "pool"), A("h", 1, "c-hr", "misc")], ref2)[2][0]
    assert sit.shared_infrastructure is None


# --- R4.7 / R8.4 labels and phrases ------------------------------------------------------------


def test_r4_7_ranking_is_inferred_and_lists_evidence_per_candidate():
    sit = run(cascade(), _ref())[2][0]
    assert sit.confidence.label.value == "INFERRED"
    for c in sit.candidates:
        assert c.features and all(f.statement.refs for f in c.features)
    assert ROOT_CAUSE_HEADING == "Probable root cause candidates (INFERRED, not a verified cause)"


# --- R8.2, R4.10: determinism and renaming ------------------------------------------------------


def _summary(sits):
    return [(s.situation_id, s.situation_key, [(c.resource_id, c.rank, c.score, c.role) for c in s.candidates],
             s.confidence.text, codes(s.candidates[0].conflicting) if s.candidates else None) for s in sits]


def test_r8_2_identical_for_any_input_order():
    alerts = cascade() + [A("u1", 2, "lab-1", "misc")]
    want = _summary(run(alerts, _ref())[2])
    for seed in range(5):
        shuffled = alerts[:]
        random.Random(seed).shuffle(shuffled)
        assert _summary(run(shuffled, _ref())[2]) == want


def test_r4_10_consistent_renaming_gives_the_same_ranking_with_names_replaced():
    names = {"c-app": "q-zeta", "c-svc": "q-eta", "c-db": "q-alpha", "c-host": "q-omega", "c-stor": "q-beta",
             "c-net": "q-gamma"}
    for old, new in names.items():
        CAT[new] = CAT[old]
    edges = [(names[f], names[t], ty) for f, t, ty in [
        ("c-app", "c-svc", "calls"), ("c-svc", "c-db", "stores_in"), ("c-db", "c-host", "runs_on"),
        ("c-host", "c-stor", "uses_storage"), ("c-host", "c-net", "routes_via")]]
    comps = [K.comp(n, ["APP-ZZ-A"], category=CAT[n], monitored_by=["mon-a", "mon-b"]) for n in names.values()]
    ref = reference_from_documents("ZZ", catalogue=K.catalogue("ZZ", [K.app("APP-ZZ-A", "TIER1", dictionary="DICT-ZZ-A")],
                                                              comps, edges), dictionaries=[_dictionary()],
                                   global_policies=K.global_policies())
    renamed = [A(a.alert_id, (a.timestamp - T0).total_seconds() / 60, names[a.resource_id],
                 next(k for k, v in COND.items() if v == a.title), a.severity) for a in cascade()]
    base = run(cascade(), _ref())[2][0]
    got = run(renamed, ref)[2][0]
    assert [(names[c.resource_id], c.score, c.role) for c in base.candidates] == \
           [(c.resource_id, c.score, c.role) for c in got.candidates]


# --- W10-08 (R8.4): no "check the alternatives" when there is none ---------------------------


def test_w10_08_moderate_without_alternative_does_not_point_to_alternatives():
    from cmon.correlation import MODERATE_NO_ALTERNATIVE
    alerts = [a for a in cascade() if a.resource_id != "c-net"]
    alerts = [a if a.resource_id != "c-stor" else A("a1", 0, "c-stor", "disk") for a in alerts]
    sit = run(alerts, _ref())[2][0]
    assert not any(c.role == "alternative" for c in sit.candidates) and len(sit.candidates) > 1
    assert "alternatives" not in sit.confidence.text.lower()
    assert sit.confidence.text.startswith(MODERATE_NO_ALTERNATIVE) or sit.confidence.text.startswith(STRONG)
    # Variant with an alternative keeps the original wording.
    with_alt = run(cascade(), _ref())[2][0]
    assert any(c.role == "alternative" for c in with_alt.candidates)
    assert with_alt.confidence.text.startswith(MODERATE)


def test_w10_08_moderate_no_alternative_case_is_reachable():
    from cmon.correlation import MODERATE_NO_ALTERNATIVE
    # Leader with a conflict (C2: single source) and a symptom dependant only: moderate, no alternative.
    sit = run([A("x1", 0, "c-db", "pool"), A("x2", 1, "c-svc", "err")], _ref())[2][0]
    assert [c.role for c in sit.candidates] == ["leading", "probable_symptom"]
    assert sit.confidence.text.startswith(MODERATE_NO_ALTERNATIVE)
    assert "alternatives" not in sit.confidence.text.lower()
