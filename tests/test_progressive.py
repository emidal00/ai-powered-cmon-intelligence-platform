"""Progressive analysis (cmon.progressive/1, Sprint 1 contracts section 1) and preview isolation.

Criteria: S1-12 to S1-20 and S1-36 (docs/next-phase/sprint-1/acceptance.md). Datasets: Tala's
noise-baseline hand and generator datasets (docs/next-phase/noise-baseline/datasets/), loaded with
run_baseline.py's own helpers, and the web app's shift, demo, synthetic and mobile scenarios.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import cmon.web.server as srv
from cmon.intelligence import analyse, report_to_dict
from cmon.progressive import (CO_OCCURRENCE_TITLE, KNOWLEDGE_MISSING, RULE_BASED, SCHEMA, STATISTICAL,
                              kb_comparison, progressive_for_store, progressive_view)
from cmon.reference import ReferenceData

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node") or ("/opt/node22/bin/node" if os.path.exists("/opt/node22/bin/node") else None)


@pytest.fixture(scope="module")
def nb():
    spec = importlib.util.spec_from_file_location("nb_run_baseline",
                                                  ROOT / "docs/next-phase/noise-baseline/run_baseline.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _reports(nb, name, level, shuffle_seed=None):
    alerts, beats, meta, _ = nb.load(name)
    if shuffle_seed is not None:
        alerts, beats = list(alerts), list(beats)
        random.Random(shuffle_seed).shuffle(alerts)
        random.Random(shuffle_seed).shuffle(beats)
    ref = nb.reference_for(name, level)
    return nb.run(alerts, beats, ref, meta, level), ref, (beats if level == "full" else [])


def _views(nb, name, level, shuffle_seed=None):
    reports, ref, beats = _reports(nb, name, level, shuffle_seed)
    return {c: progressive_view(r, (ref or {}).get(c), heartbeats=[h for h in beats if h.country == c])
            for c, r in reports.items()}


def _sum(views, key):
    return sum(v["noise"][key] for v in views.values())


# --- S1-12: no knowledge: every alert in one group; counts equal the hand count ----------------

def test_s1_12_no_kb_every_alert_id_in_exactly_one_group(nb):
    for name in ("hand", "hand-t1040", "gen-s1"):
        alerts = nb.load(name)[0]
        reports, _, _ = _reports(nb, name, "none")
        ids = [i for r in reports.values() for g in r.groups for i in g.alert_ids]
        assert sorted(ids) == sorted(a.alert_id for a in alerts), name


def test_s1_12_no_kb_duplicate_episode_flapping_and_recurrence_counts_equal_the_hand_count(nb):
    # Tala's baseline hand counts (noise-baseline/baseline.md section 4), level none.
    hand = _views(nb, "hand", "none")
    assert (_sum(hand, "duplicates_collapsed"), _sum(hand, "episodes"), _sum(hand, "flapping_episodes"),
            _sum(hand, "repetitive_episodes"), _sum(hand, "repeated_keys")) == (8, 21, 0, 2, 2)
    assert _sum(_views(nb, "hand-t1040", "none"), "flapping_episodes") == 1
    for name in ("hand", "hand-t1040", "gen-s1", "gen-s2", "gen-s3"):  # same definitions as run_baseline.py
        m, v = nb.measure(name, "none"), _views(nb, name, "none")
        for key in ("duplicates_collapsed", "episodes", "flapping_episodes", "repetitive_episodes",
                    "repeated_keys", "cross_source_groups", "multi_component_situations", "situations"):
            assert _sum(v, key) == m[key], (name, key)
    # PI-1 recurrence entries come from the report's recurrence watch, one per key
    for v in hand.values():
        keys = [r["key"] for r in v["recurrence"]]
        assert keys == sorted(set(keys)) and all(r["method"] == RULE_BASED for r in v["recurrence"])


# --- S1-13: same-time alerts are shown, never linked, never one situation, never ranked --------

def test_s1_13_no_kb_same_time_alerts_not_linked_never_one_situation_never_ranked(nb):
    reports, _, _ = _reports(nb, "hand", "none")
    pairs = 0
    for c, r in reports.items():
        before = json.dumps(report_to_dict(r), sort_keys=True)
        v = progressive_view(r, None)
        assert json.dumps(report_to_dict(r), sort_keys=True) == before  # the view changes nothing
        sit_of = {g: a.situation.situation_key for a in r.assessments for g in a.situation.group_ids}
        for p in v["co_occurrence"]:
            pairs += 1
            assert p["linked"] is False and p["method"] == RULE_BASED and p["confidence"] == "LOW"
            assert p["title"] == CO_OCCURRENCE_TITLE == "Occurring at the same time, not linked (no knowledge)"
            a, b = p["group_ids"]
            assert sit_of[a] != sit_of[b] and p["situation_keys"] == [sit_of[a], sit_of[b]]
        assert v["co_occurrence"] == sorted(v["co_occurrence"], key=lambda x: (x["first"], x["group_ids"]))
        for card in v["overview"]:
            assert card["root_cause"]["resource_id"] is None and card["root_cause"]["confidence"] == "NONE"
            assert not [x for x in card["affected"] if x["kind"] == "application"]
    assert pairs > 0  # the hand dataset has concurrent alerts (CASCADE, UNRELATED)


def test_va_5_every_co_occurrence_pair_states_why_it_is_not_linked(nb):
    """VA-5: "unmapped: <resource>" or "catalogued, no dependency path within 2 hops (<catalogue>)",
    checked both ways in the catalogue; a pair with a path would contradict L1-L3 and never occurs."""
    seen = set()
    cases = [("hand", "full"), ("hand", "partial"), ("gen-s1", "full")]
    for name, level in cases:
        reports, ref, _ = _reports(nb, name, level)
        for c, r in reports.items():
            for p in progressive_view(r, (ref or {}).get(c))["co_occurrence"]:
                assert p["linked"] is False
                a, b = p["resource_ids"] + p["resource_ids"][:1] if len(p["resource_ids"]) == 1 else p["resource_ids"]
                if p["catalogued"]:
                    cat = ref[c].catalogue
                    assert cat.path(a, b, 2) is None and cat.path(b, a, 2) is None
                    assert p["reason"] == f"catalogued, no dependency path within 2 hops ({cat.ref})"
                    assert p["title"] == "Occurring at the same time, not linked (no dependency path)"
                    assert p["reason"] in p["text"]
                else:
                    off = [x for x in p["resource_ids"] if not (ref and c in ref and ref[c].is_mapped(x))]
                    assert off and p["reason"] == "unmapped: " + ", ".join(off)
                seen.add(p["catalogued"])
    reps, b, views = _mobile_view()
    reasons = {p["reason"] for p in views["XA"]["co_occurrence"]}
    assert reasons == {"unmapped: xa-lab-srv99", "catalogued, no dependency path within 2 hops (XA-CAT-1)"}
    assert seen == {True, False}


# --- S1-14: "Knowledge missing" lists what each absent source would add -----------------------

def test_s1_14_no_kb_knowledge_missing_lists_what_each_source_would_add(nb):
    for v in _views(nb, "hand", "none").values():
        assert v["missing_knowledge_title"] == KNOWLEDGE_MISSING == "Knowledge missing"
        text = " | ".join(m["text"] for m in v["missing_knowledge"])
        assert "Catalogue" in text and "application context, dependencies, root cause, impact" in text
        assert "Alert dictionary" in text and "Source registry" in text and "Heartbeats" in text
        assert all(m["label"] == "UNKNOWN" and m["method"] == RULE_BASED for m in v["missing_knowledge"])
        for card in v["overview"]:
            assert card["knowledge_basis"] == "NONE"
            assert any("application context, dependencies, root cause, impact" in m["text"]
                       for m in card["missing_knowledge"])


# --- S1-15: Rule 1 without knowledge; tier C at MAJOR or above when criticality is missing ------

def test_s1_15_no_kb_critical_still_call_and_missing_criticality_gives_tier_c(nb):
    alerts = nb.load("hand")[0]
    reports, _, _ = _reports(nb, "hand", "none")
    crit = {a.alert_id for a in alerts if a.severity.name == "CRITICAL"}
    assert crit
    for c, r in reports.items():
        v = progressive_view(r, None)
        cards = {x["situation_key"]: x for x in v["overview"]}
        groups = {g.group_id: g for g in r.groups}
        for a in r.assessments:
            members = [x for g in a.situation.group_ids for x in groups[g].alerts]
            if crit & {x.alert_id for x in members}:
                assert cards[a.situation.situation_key]["recommendation"] == "CALL"
                assert cards[a.situation.situation_key]["rule"] == "Rule 1"
            problem = [x for g in a.situation.group_ids if not groups[g].is_recovery for x in groups[g].alerts]
            if problem and max(x.severity for x in problem).name in ("MAJOR", "CRITICAL"):
                assert str(getattr(a.review_tier, "value", a.review_tier)).endswith("C"), a.situation.situation_key


# --- S1-16: removing only the catalogue keeps group IDs; dictionary differences are listed ------

def _without(ref: ReferenceData, catalogue: bool = True, dictionaries: bool = True) -> ReferenceData:
    keep_cat = ref.catalogue if catalogue else None
    return ReferenceData(ref.country, keep_cat, ref.dictionaries if dictionaries and keep_cat else {},
                         ref.sources, ref.policies if keep_cat else (), ref.global_policy,
                         global_policy_hash=ref._global_hash, review_profiles=ref.review_profiles,
                         aliases=ref.aliases if keep_cat else None)


def test_s1_16_removing_only_the_catalogue_keeps_group_ids_and_lead_alerts(nb):
    for name in ("hand", "gen-s1"):
        alerts, beats, meta, _ = nb.load(name)
        full = nb.reference_for(name, "full")
        with_kb = nb.run(alerts, beats, full, meta, "full")
        no_cat = nb.run(alerts, beats, {c: _without(r, catalogue=False) for c, r in full.items()}, meta, "full")
        for c in with_kb:
            lead = lambda rep: sorted((g.group_id, g.lead_alert.alert_id) for g in rep.groups)  # noqa: E731
            assert lead(no_cat[c]) == lead(with_kb[c]), (name, c)
            assert kb_comparison(no_cat[c], with_kb[c])["group_differences"] == []


def test_s1_16_group_differences_between_knowledge_levels_are_listed_by_group_id(nb):
    """A catalogue that names a dictionary cannot load without it, so the dictionary effect is taken
    between level none (no catalogue, no dictionary) and full (catalogue plus dictionaries)."""
    for name in ("gen-s1", "gen-s2", "hand"):
        alerts, beats, meta, _ = nb.load(name)
        none = nb.run(alerts, beats, None, meta, "none")
        full = nb.run(alerts, beats, nb.reference_for(name, "full"), meta, "full")
        for c in full:
            cmp = kb_comparison(none[c], full[c])
            a, b = {g.group_id for g in none[c].groups}, {g.group_id for g in full[c].groups}
            assert sorted((d["only_in"], d["group_id"]) for d in cmp["group_differences"]) == \
                sorted([("without", g) for g in a - b] + [("with", g) for g in b - a])
            for d in cmp["group_differences"]:
                src = none[c] if d["only_in"] == "without" else full[c]
                g = next(x for x in src.groups if x.group_id == d["group_id"])
                assert d["lead_alert_id"] == g.lead_alert.alert_id


# --- S1-17: the same dataset with and without the KB, side by side as counts ------------------

def test_s1_17_with_and_without_kb_side_by_side_counts(nb):
    alerts, beats, meta, _ = nb.load("hand")
    none = nb.run(alerts, beats, None, meta, "none")
    full = nb.run(alerts, beats, nb.reference_for("hand", "full"), meta, "full")
    rows = {}
    for c in none:
        for row in kb_comparison(none[c], full[c])["rows"]:
            w, k = rows.get(row["name"], (0, 0))
            rows[row["name"]] = (w + row["without"], k + row["with"])
    assert list(rows) == ["situations", "linked_groups", "ranked_candidates", "affected_applications",
                          "missing_information_items"]
    assert rows["situations"] == (21, 18)  # baseline.md: the cascade and same-component joins
    assert rows["linked_groups"][0] == 0 < rows["linked_groups"][1]
    assert rows["ranked_candidates"][0] == 0 < rows["ranked_candidates"][1]
    assert rows["affected_applications"][0] == 0 < rows["affected_applications"][1]
    assert kb_comparison(none["XC"], full["XC"])["tag"] == "synthetic test result"


# --- S1-18: method labels are Rule-based or Statistical only ----------------------------------

def _walk(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield path + "." + k, k, v
            yield from _walk(v, path + "." + k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _walk(v, f"{path}[{i}]")


@pytest.mark.parametrize("name,level", [("hand", "none"), ("hand", "partial"), ("hand", "full"), ("gen-s1", "full")])
def test_s1_18_every_method_label_is_rule_based_or_statistical(nb, name, level):
    for v in _views(nb, name, level).values():
        methods = [val for _, k, val in _walk(v) if k == "method"]
        assert methods and set(methods) <= {RULE_BASED, STATISTICAL}
        assert {RULE_BASED, STATISTICAL} == {RULE_BASED, STATISTICAL} & set(methods)
        for card in v["overview"]:
            for key in ("what_happened", "root_cause"):
                assert card[key]["method"] == RULE_BASED
            for m in card["monitoring_gaps"] + card["missing_knowledge"]:
                assert m["method"] == RULE_BASED
        for item in v["noise"]["items"]:
            assert item["method"] in (RULE_BASED, STATISTICAL) and item["confidence"]
        text = json.dumps(v)
        assert '"method": "ML"' not in text and '"method": "AI"' not in text


# --- S1-19: identical output for shuffled input, both modes -----------------------------------

@pytest.mark.parametrize("level", ["none", "full"])
def test_s1_19_shuffled_input_gives_identical_output(nb, level):
    base = json.dumps(_views(nb, "hand", level), sort_keys=True)
    for seed in range(3):
        assert json.dumps(_views(nb, "hand", level, shuffle_seed=seed), sort_keys=True) == base


# --- S1-20: no LLM, network or third-party import ---------------------------------------------

def test_s1_20_progressive_has_no_network_or_third_party_import():
    src = (ROOT / "src/cmon/progressive.py").read_text(encoding="utf-8")
    imports = set(re.findall(r"^\s*(?:from|import)\s+([A-Za-z_][\w.]*)", src, re.M))
    assert {i.split(".")[0] for i in imports} <= {"__future__", "bisect", "datetime", "heapq", "typing", "cmon"}, imports
    for word in ("urllib", "socket", "http.client", "requests", "openai", "anthropic"):
        assert word not in src


# --- Contract section 1: schema, basis, raw-alert stores, route -------------------------------

def test_contract_schema_keys_and_basis_none_partial_full(nb):
    keys = ["schema", "country", "as_of", "knowledge", "noise", "overview", "co_occurrence", "co_occurrence_total",
            "co_occurrence_truncated", "co_occurrence_note", "recurrence",
            "missing_knowledge_title", "missing_knowledge"]
    bases = {}
    for name, level in (("hand", "none"), ("hand", "partial"), ("gen-s1", "full")):
        for v in _views(nb, name, level).values():
            assert list(v) == keys and v["schema"] == SCHEMA
            assert set(v["knowledge"]) == {"basis", "catalogue_ref", "dictionaries", "sources", "heartbeats",
                                           "mapped_problem_groups", "unmapped_problem_groups"}
            bases.setdefault((name, level), set()).add(v["knowledge"]["basis"])
    # hand partial: XC has a partial catalogue; XD has none at that level
    assert bases == {("hand", "none"): {"NONE"}, ("hand", "partial"): {"NONE", "PARTIAL"}, ("gen-s1", "full"): {"FULL"}}
    assert _views(nb, "hand", "partial")["XC"]["knowledge"]["basis"] == "PARTIAL"


def test_contract_a_catalogue_report_needs_its_reference(nb):
    reports, _, _ = _reports(nb, "hand", "full")
    with pytest.raises(ValueError, match="pass its reference data"):
        progressive_view(reports["XC"], None)


@pytest.mark.parametrize("dataset", ["shift", "demo", "synthetic"])
def test_p2_3_raw_alert_store_analysis_keeps_groups_ids_leads_and_recommendations(dataset):
    alerts = srv.load_alerts(dataset)
    for country in sorted({a.country for a in alerts}):
        store = srv.make_store([a for a in alerts if a.country == country], roles={"*": {country}})
        state = json.dumps(store.to_state(), sort_keys=True)
        view = progressive_for_store(store, country)
        assert json.dumps(store.to_state(), sort_keys=True) == state  # /api/state unchanged
        rep = analyse([a for a in alerts if a.country == country])[country]
        sig = lambda items: sorted((i.group.group_id, i.group.lead_alert.alert_id,  # noqa: E731
                                    tuple(sorted(i.group.alert_ids)), i.recommendation.value) for i in items)
        assert sig(rep.briefing.items) == sig(store.briefing.items), (dataset, country)
        assert sorted(g for c in view["overview"] for g in c["drill"]["group_ids"]) == \
            sorted(i.group.group_id for i in store.briefing.items)
        assert view["knowledge"]["basis"] == "NONE"


def test_contract_empty_reference_equals_no_reference_and_heartbeats_unstated_is_null():
    """Tala's portal passes empty_reference(country) for raw alerts and no heartbeats argument."""
    from cmon.reference import empty_reference
    rep = analyse([a for a in srv.load_alerts("shift") if a.country == "JO"])["JO"]
    v = progressive_view(rep, empty_reference("JO"))
    assert v == progressive_view(rep, None)
    assert v["knowledge"]["basis"] == "NONE" and v["knowledge"]["heartbeats"] is None
    assert not any(m["text"].startswith("Heartbeats") for m in v["missing_knowledge"])
    assert any(m["text"].startswith("Heartbeats") for m in progressive_view(rep, None, heartbeats=[])["missing_knowledge"])


def test_contract_what_happened_is_one_plain_sentence_with_the_report_line_kept_as_detail():
    rep = analyse([a for a in srv.load_alerts("shift") if a.country == "JO"])["JO"]
    cards = {c["situation_key"]: c for c in progressive_view(rep, None)["overview"]}
    w = cards["JO:JO-1001"]["what_happened"]
    assert w["text"] == ('3 alerts on jo-amm-db01 (database) from 3 sources between 08:00 and 08:03, highest '
                         'CRITICAL. First: "DB connection pool exhausted on jo-amm-db01".')
    assert w["label"] == "DERIVED" and w["method"] == RULE_BASED and w["refs"] == ["JO-1002"]
    assert w["detail"]["code"] == "GROUPS"  # the report's own first line, unchanged
    assert cards["JO:JO-1004"]["what_happened"]["text"] == \
        '1 alert on jo-amm-db02 (database) from infra-monitor at 08:01, MAJOR: "Database connection pool exhausted".'
    for c in cards.values():  # no rule, policy or M-code on the plain line (S1-6)
        assert not re.search(r"\b(Rule \d|R\d+\.\d+|M\d+s?|POL-|F\d)\b", c["what_happened"]["text"])


def test_contract_heartbeats_count_only_for_the_report_country():
    from cmon.mobile_scenario import load_bundle
    b = load_bundle("T1", "base")
    reps = analyse(b.alerts, b.heartbeats, b.reference, b.as_of, coverage_start=b.coverage_start)
    for c, rep in reps.items():
        own = any(h.country == c for h in b.heartbeats)
        assert progressive_view(rep, b.reference[c], heartbeats=b.heartbeats)["knowledge"]["heartbeats"] is own


def _mobile_view(snapshot="T1", shuffle_seed=None):
    from cmon.mobile_scenario import load_bundle
    b = load_bundle(snapshot, "base")
    alerts = list(b.alerts)
    if shuffle_seed is not None:
        random.Random(shuffle_seed).shuffle(alerts)
    reps = analyse(alerts, b.heartbeats, b.reference, b.as_of, coverage_start=b.coverage_start)
    return reps, b, {c: progressive_view(r, b.reference[c], heartbeats=b.heartbeats) for c, r in reps.items()}


def test_graph_nodes_edges_roles_and_cause_path_from_existing_report_fields():
    reps, b, views = _mobile_view()
    rep, ref = reps["XA"], b.reference["XA"]
    before = json.dumps(report_to_dict(rep), sort_keys=True)
    g = views["XA"]["overview"][0]["correlation_graph"]
    assert json.dumps(report_to_dict(rep), sort_keys=True) == before
    roles = {n["id"]: n["role"] for n in g["nodes"]}
    assert roles["mb-stor-01"] == "probable_cause" and g["cause_path"]["leading"] == "mb-stor-01"
    assert roles["xa-lab-srv99"] == "unmapped" and roles["mb-svc-auth"] == "context"
    assert set(roles.values()) <= {"probable_cause", "alternative", "affected", "unmapped", "context"}
    sit = rep.assessments[0].situation
    link_edges = {(d.from_id, d.to_id, d.type) for link in sit.links for d in link.path}
    for e in g["edges"]:  # every edge is a documented catalogue dependency; "used" means a link runs over it
        assert e["status"] == "DOCUMENTED" and e["source"] == "XA-CAT-1" and e["method"] == RULE_BASED
        assert any(d.to_id == e["to"] and d.type == e["type"] for d in ref.catalogue.providers(e["from"]))
        assert e["used"] is ((e["from"], e["to"], e["type"]) in link_edges)
    assert all(p["linked"] is False for p in g["time_only"]) and g["time_only"]
    top = g["cause_path"]["ranked"][0]
    assert top["rank"] == 1 and top["features"][0]["text"].startswith("Deepest affected component: ")
    assert g["cause_path"]["heading"].endswith("(INFERRED, not a verified cause)")
    assert [n["layer"] for n in g["nodes"] if n["layer"] is not None] == \
        sorted(n["layer"] for n in g["nodes"] if n["layer"] is not None)


def test_graph_without_knowledge_has_no_edges_no_ranking_and_only_unmapped_nodes(nb):
    for v in _views(nb, "hand", "none").values():
        for card in v["overview"]:
            g = card["correlation_graph"]
            assert g["edges"] == [] and g["cause_path"]["ranked"] == [] and g["cause_path"]["leading"] is None
            assert {n["role"] for n in g["nodes"]} <= {"unmapped"}
            assert all(p["linked"] is False for p in g["time_only"])


def test_graph_is_identical_for_shuffled_input():
    base = json.dumps(_mobile_view()[2], sort_keys=True)
    for seed in range(3):
        assert json.dumps(_mobile_view(shuffle_seed=seed)[2], sort_keys=True) == base


def _args(**k):
    d = dict(dataset="mobile", country="XA", snapshot="T1", variant="base", roles=None, seed=42, incidents=40)
    d.update(k)
    return argparse.Namespace(**d)


def test_contract_route_api_progressive_country_rules():
    store, others = srv.build(_args(dataset="shift", country="JO"))
    app = srv.App(store, "shift", "JO", {**others})
    assert app.handle("GET", "/api/progressive", None, {})[0] == 400
    code, body = app.handle("GET", "/api/progressive", None, {"country": "JO"})
    assert code == 200 and body["schema"] == SCHEMA and body["knowledge"]["basis"] == "NONE"
    n = len(store.ledger.entries())
    assert app.handle("GET", "/api/progressive", None, {"country": "AE"})[0] == 404
    assert len(store.ledger.entries()) == n + 1  # another country's data: logged in the serving chain (A-4)
    assert app.handle("GET", "/api/progressive", None, {"country": "ZZ"})[0] == 404
    assert len(store.ledger.entries()) == n + 1  # a country with no data: not logged
    legacy = srv.App(srv.make_store(srv.load_alerts("shift")), "shift", None, {})
    assert legacy.handle("GET", "/api/progressive", None, {"country": "JO"})[0] == 404  # unscoped (R10.11)
    mstore, mothers = srv.build(_args())
    code, body = srv.App(mstore, "mobile", "XA", mothers).handle("GET", "/api/progressive", None, {"country": "XA"})
    assert code == 200 and body["knowledge"]["basis"] == "PARTIAL" and body["knowledge"]["heartbeats"] is True


# --- S1-36: each scenario uses its own storage scope (Lara's finding) -------------------------

def _boot(html):
    raw = re.search(r'<script id="cmon-boot" type="application/json">(.*?)</script>', html, re.S).group(1)
    return json.loads(raw.replace("<\\/", "</"))


def test_s1_36_export_boot_identifies_the_scenario():
    """Lara's test_iso_boot_identifies_the_scenario (qa-suite/test_preview_isolation_reconciliation.py)."""
    store, _ = srv.build(_args(variant="V-IMPACT-HI"))
    boot = _boot(srv.export_preview(store, "mobile", country="XA"))
    assert (boot["dataset"], boot["country"], boot["snapshot"], boot["variant"]) == ("mobile", "XA", "T1", "V-IMPACT-HI")
    shift, _ = srv.build(_args(dataset="shift", country="JO"))
    assert "snapshot" not in _boot(srv.export_preview(shift, "shift", country="JO"))


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_s1_36_an_incident_opened_in_one_scenario_is_stored_under_that_scenario_only(tmp_path):
    """T1 base and V-IMPACT-HI have identical group IDs; their browser ledgers must not share a key."""
    keys = {}
    for variant in ("base", "V-IMPACT-HI"):
        store, _ = srv.build(_args(variant=variant))
        boot = _boot(srv.export_preview(store, "mobile", country="XA"))
        sit = store.report.assessments[0].situation
        inp = tmp_path / f"{variant}.json"
        inp.write_text(json.dumps({"state": boot["state"], "now": "2026-03-10T10:00:00+00:00",
                                   "boot": {k: boot[k] for k in ("dataset", "country", "snapshot", "variant")},
                                   "ops": [["openSituation", sit.situation_key, list(sit.group_ids), "Ana"]]}))
        out = subprocess.run([NODE, str(ROOT / "tests/e2e/mirror_parity.js"),
                              str(Path(srv.__file__).with_name("index.html")), str(inp)],
                             capture_output=True, text=True, timeout=60, check=True)
        js = json.loads(out.stdout)
        assert js["results"] == ["ok"]
        keys[variant] = [k for k in js["storage_keys"] if ":ledger:" in k]
    assert keys["base"][0].startswith("cmon:analyst:mobile:XA:T1:base:ledger:")
    assert keys["V-IMPACT-HI"][0].startswith("cmon:analyst:mobile:XA:T1:V-IMPACT-HI:ledger:")
    assert keys["base"] != keys["V-IMPACT-HI"]


def test_s1_36_drafts_and_prefs_are_scoped_too():
    html = Path(srv.__file__).with_name("index.html").read_text(encoding="utf-8")
    assert "const SCOPE = ['cmon', 'analyst', boot.dataset, boot.country, boot.snapshot, boot.variant]" in html
    assert "store.get(SCOPE + ':drafts')" in html and "store.get(SCOPE + ':prefs')" in html
    assert "'cmon-drafts'" not in html and "'cmon-prefs'" not in html and "cmon-preview-ledger-" not in html


@pytest.mark.parametrize("dataset", ["shift", "demo", "synthetic"])
def test_ex_3_raw_datasets_go_through_analyse_and_api_state_is_byte_identical(dataset, monkeypatch):
    """EX-3 (contracts 0.1): make_store analyses raw alerts with analyse(); /api/state, groups, IDs,
    lead alerts and recommendations equal the plain group_alerts + build_briefing path, unscoped and
    per country."""
    import cmon.intelligence as intel
    from cmon.briefing import build_briefing
    from cmon.grouping import group_alerts
    from cmon.workflow import IncidentStore
    alerts = srv.load_alerts(dataset)
    calls = []
    real = intel.analyse
    monkeypatch.setattr(intel, "analyse", lambda *a, **k: calls.append(1) or real(*a, **k))
    for sub in [alerts] + [[a for a in alerts if a.country == c] for c in sorted({a.country for a in alerts})]:
        plain = IncidentStore(build_briefing(group_alerts(sub))).to_state()
        assert json.dumps(srv.make_store(sub).to_state(), sort_keys=True) == json.dumps(plain, sort_keys=True)
    assert calls  # the analysis really ran


def test_d4_time_only_pairs_via_index_equal_the_full_scan_and_co_occurrence_sweep_equals_all_pairs():
    """D-4: the per-situation pair lookup and the co-occurrence sweep give exactly the old results."""
    from cmon.progressive import co_occurrence, co_pair_index, correlation_graph
    reps, b, views = _mobile_view("T2")
    for c, rep in reps.items():
        co = co_occurrence(rep, b.reference[c])
        groups = {g.group_id: g for g in rep.groups}
        idx = co_pair_index(co)
        for a in rep.assessments:
            mine = set(a.situation.group_ids)
            scan = [p["group_ids"] for p in co if mine & set(p["group_ids"])]
            g = correlation_graph(rep, a, groups, co, b.reference[c], idx)
            assert [t["group_ids"] for t in g["time_only"]] == scan
        # brute force over all problem-group pairs, as before the sweep
        cfg = rep.correlation_config
        sit_of = {gid: a.situation.situation_key for a in rep.assessments for gid in a.situation.group_ids}
        prob = sorted((g for g in rep.groups if not g.is_recovery and g.group_id in sit_of
                       and max(x.severity for x in g.alerts) >= cfg.min_severity), key=lambda g: g.group_id)
        span = {g.group_id: (min(x.timestamp for x in g.alerts), max(x.timestamp for x in g.alerts)) for g in prob}
        want = sorted([ga.group_id, gb.group_id] for i, ga in enumerate(prob) for gb in prob[i + 1:]
                      if sit_of[ga.group_id] != sit_of[gb.group_id]
                      and not (span[ga.group_id][0] - cfg.correlation_window > span[gb.group_id][1]
                               or span[gb.group_id][0] - cfg.correlation_window > span[ga.group_id][1]))
        assert sorted(p["group_ids"] for p in co) == want


def test_d7_empty_monitored_by_reads_as_missing_knowledge_not_a_fact():
    reps, b, views = _mobile_view("T2")
    gaps = [m for o in views["XA"]["overview"] for m in o["monitoring_gaps"] if m["code"] == "M2"]
    assert gaps, "T2 has an M2 provider without monitored_by"
    for m in gaps:
        assert "is not monitored" not in m["text"] and "monitored_by is empty" not in m["text"]
        assert m["text"].endswith("monitoring not confirmed (missing knowledge)")
        assert m["assessment"] == "MISSING_KNOWLEDGE" and m["label"] == "UNKNOWN"
    assert any(m["text"].startswith("mb-svc-auth (provider of mb-gw-01): no monitoring recorded in catalogue "
                                    "XA-CAT-1 and no Defined Alerts supplied for it") for m in gaps)
    # the engine statement itself (and so report_to_dict and the frozen outputs) is unchanged
    raw = [st.text for a in reps["XA"].assessments for st in a.missing_information if st.code == "M2"]
    assert all("is not monitored" in t for t in raw)
