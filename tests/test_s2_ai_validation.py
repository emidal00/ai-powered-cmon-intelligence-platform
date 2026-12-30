"""Sprint 2 AI validation (Nour), runnable part of docs/next-phase/sprint-2/ai-validation-scenarios.md.

SAF-*: safety invariants swept over seeded synthetic datasets through analyse() and progressive_view()
(the layer every future STAT/ML tier feeds). DRIFT-*: input drift that must not break the rules.
Raw alerts, no Knowledge Base, synthetic data only, no network. Expected outcomes are stated before running.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import random
from datetime import timedelta

import pytest

from cmon.intelligence import analyse, report_to_dict
from cmon.synthetic import generate_dataset, generate_noise_dataset

progressive = pytest.importorskip("cmon.progressive")

DATASETS = [("gen", s) for s in range(20)] + [("noise", s) for s in range(5)]
METHODS = {"RULE-BASED", "STATISTICAL"}


def _alerts(kind, seed):
    if kind == "gen":
        return list(generate_dataset(incidents=25, seed=seed, related_ratio=0.3).alerts)
    return list(generate_noise_dataset(cases_per_kind=2, seed=seed).alerts)


def _dicts(alerts):
    return {c: report_to_dict(r) for c, r in analyse(alerts).items()}


def _membership(d):
    """Groups as alert-ID sets, with recommendation and lead: independent of group-ID wording."""
    return sorted((tuple(sorted(g["alert_ids"])), g["recommendation"], g["lead_alert_id"]) for g in d["groups"])


def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _lossless(alerts, dicts):
    ids = [a for d in dicts.values() for g in d["groups"] for a in g["alert_ids"]]
    assert sorted(ids) == sorted(a.alert_id for a in alerts), "every alert ID in exactly one group"
    for c, d in dicts.items():
        assert all(g["country"] == c for g in d["groups"]), "country separation"


# ---- SAF: safety invariants ---------------------------------------------------------------------------
@pytest.mark.parametrize("kind,seed", DATASETS, ids=lambda x: str(x))
def test_saf_invariants_through_progressive_layer(kind, seed):
    alerts = _alerts(kind, seed)
    reports = analyse(alerts)
    dicts = {c: report_to_dict(r) for c, r in reports.items()}
    _lossless(alerts, dicts)
    for c, r in reports.items():
        before = json.dumps(dicts[c], sort_keys=True)
        v = progressive.progressive_view(r, None)
        assert json.dumps(report_to_dict(r), sort_keys=True) == before, "SAF-5 the view never changes the report"
        d = dicts[c]
        groups = {g["group_id"]: g for g in d["groups"]}
        # SAF-1 CRITICAL never hidden: Rule 1 CALL, and its situation is on the overview as CALL
        for g in groups.values():
            if g["kind"] == "problem" and g["max_severity"] == "critical":
                assert g["recommendation"] == "call_administrator", f"SAF-1 {g['group_id']}"
        assert [o["situation_key"] for o in v["overview"]] == [s["situation_key"] for s in d["situations"]], \
            "SAF-1 no situation dropped from the overview"
        for o in v["overview"]:
            if any(groups[g]["max_severity"] == "critical" and groups[g]["kind"] == "problem"
                   for g in o["drill"]["group_ids"]):
                assert o["recommendation"] == "CALL", f"SAF-1 {o['situation_key']}"
            # SAF-2 impact UNKNOWN without an evidence field (no KB, no impact fields in synthetic alerts)
            assert o["customer_impact"]["state"] == "UNKNOWN", f"SAF-2 {o['situation_key']}"
            # SAF-3 no relationship assumed without knowledge
            assert not [a for a in o["affected"] if a["kind"] == "application"], "SAF-3 application without KB"
            assert o["missing_knowledge"], "SAF-3 missing knowledge shown"
        assert v["knowledge"]["basis"] == "NONE"
        assert all(co["linked"] is False for co in v["co_occurrence"]), "SAF-3 co-occurrence never linked"
        # SAF-4 method labels: nothing claims ML or AI
        assert {n["method"] for n in _walk(v) if "method" in n} <= METHODS, "SAF-4 method label"


# ---- DRIFT: the rules hold under input drift ------------------------------------------------------------
def _shift(alerts, delta):
    return [dataclasses.replace(a, timestamp=a.timestamp + delta) for a in alerts]


@pytest.mark.parametrize("seed", range(10))
def test_drift_1_time_translation_keeps_groups(seed):
    """DRIFT-1: the same alerts 37 days and 3 h later give the same groups, leads and recommendations."""
    alerts = _alerts("gen", seed)
    a, b = _dicts(alerts), _dicts(_shift(alerts, timedelta(days=37, hours=3)))
    assert sorted(a) == sorted(b)
    for c in a:
        assert _membership(a[c]) == _membership(b[c])


@pytest.mark.parametrize("seed", range(10))
def test_drift_2_source_rename_keeps_membership(seed):
    """DRIFT-2: a monitoring tool renamed (every source gets '-v2') does not split or join any group."""
    alerts = _alerts("gen", seed)
    renamed = [dataclasses.replace(x, source=x.source + "-v2") for x in alerts]
    a, b = _dicts(alerts), _dicts(renamed)
    for c in a:
        assert [m[0] for m in _membership(a[c])] == [m[0] for m in _membership(b[c])]


@pytest.mark.parametrize("seed", range(10))
def test_drift_3_volume_surge_adds_no_groups(seed):
    """DRIFT-3: every alert repeated twice more at its own timestamp (new IDs): lossless, no extra groups,
    CRITICAL still CALL. Volume drift must be absorbed by deduplication, not shown as new problems.
    (Repeats placed after the group's window correctly open a new group: window semantics, not drift.)"""
    alerts = _alerts("gen", seed)
    surge = alerts + [dataclasses.replace(x, alert_id=f"{x.alert_id}-R{k}", timestamp=x.timestamp)
                      for x in alerts for k in (1, 2)]
    a, b = _dicts(alerts), _dicts(surge)
    _lossless(surge, b)
    for c in a:
        assert len(b[c]["groups"]) == len(a[c]["groups"]), f"{c}: {len(a[c]['groups'])} -> {len(b[c]['groups'])}"
        assert all(g["recommendation"] == "call_administrator" for g in b[c]["groups"]
                   if g["kind"] == "problem" and g["max_severity"] == "critical")


@pytest.mark.parametrize("seed", range(10))
def test_drift_4_new_country_changes_nothing_else(seed):
    """DRIFT-4: a new country's alerts arriving (XC copy) leave every existing country's report byte-identical."""
    alerts = _alerts("gen", seed)
    xc = [dataclasses.replace(x, alert_id="XC-" + x.alert_id, country="XC", resource_id="xc-" + x.resource_id)
          for x in alerts]
    a, b = _dicts(alerts), _dicts(alerts + xc)
    assert set(b) == set(a) | {"XC"}
    for c in a:
        assert json.dumps(a[c], sort_keys=True) == json.dumps(b[c], sort_keys=True), c


@pytest.mark.parametrize("seed", range(10))
def test_drift_5_shuffled_arrival_identical(seed):
    """DRIFT-5: arrival order drift (shuffled) gives byte-identical reports and progressive views."""
    alerts = _alerts("gen", seed)
    shuffled = list(alerts)
    random.Random(seed + 1000).shuffle(shuffled)
    ra, rb = analyse(alerts), analyse(shuffled)
    for c in ra:
        assert json.dumps(report_to_dict(ra[c]), sort_keys=True) == json.dumps(report_to_dict(rb[c]), sort_keys=True)
        assert json.dumps(progressive.progressive_view(ra[c], None), sort_keys=True) == \
            json.dumps(progressive.progressive_view(rb[c], None), sort_keys=True)


def test_drift_6_metric_fingerprint():
    """DRIFT-6: alerts -> groups -> situations per seed is a fixed fingerprint. A change is behaviour drift:
    it needs a reviewed reason (Adam) before the expected value is updated."""
    rows = []
    for kind, seed in DATASETS:
        for c, d in sorted(_dicts(_alerts(kind, seed)).items()):
            rows.append(f"{kind}:{seed}:{c}:{sum(g['count'] for g in d['groups'])}:{len(d['groups'])}:{len(d['situations'])}")
    got = hashlib.sha256("\n".join(rows).encode()).hexdigest()
    assert got == EXPECTED_FINGERPRINT, f"behaviour drift: fingerprint {got}"


EXPECTED_FINGERPRINT = "cb5480b629c11715e2ada4d4227fc12bff919555e5250939d2082280d649b05f"  # 25 seeded datasets, 2026-12-23
