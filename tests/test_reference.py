"""Reference data loaders and validation (I-4), Tala (Dev-2).

Criteria: R7.1, R7.2, R7.3, R7.5, R7.8, R7.9, R7.10, R4.1, R4.2, R10.2, R10.8, R8.8,
R1.19 (policy resolution), QA-D-17 (effective criticality), QA-D-25, QA-D-32 (freeze).
"""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import timedelta
from pathlib import Path

import pytest

import refkit as K
from cmon.models import Category, Severity
from cmon.reference import (
    BASE_VOCABULARY, ReferenceDataError, default_reference_root, empty_reference, load_country_reference,
    load_reference_dir, merge_vocabulary, parse_dictionary, reference_from_documents,
)
from cmon.similarity import state_stripped_tokens

ROOT = default_reference_root()


def _ref(country="ZZ", **docs):
    docs.setdefault("global_policies", K.global_policies())
    return reference_from_documents(country, **docs)


def _small_catalogue():
    return K.catalogue("ZZ", [K.app("APP-ZZ-A", "TIER1"), K.app("APP-ZZ-B", "TIER3")],
                       [K.comp("c-front", ["APP-ZZ-A"]), K.comp("c-mid", ["APP-ZZ-B"]),
                        K.comp("c-base", ["APP-ZZ-B"], category="storage")],
                       [("c-front", "c-mid", "calls"), ("c-mid", "c-base", "runs_on")])


# --- the frozen demonstration reference data -------------------------------------------


def test_r7_1_frozen_reference_data_loads_and_validates():
    refs = load_reference_dir(ROOT)
    assert sorted(refs) == ["XA", "XB"]
    assert refs["XA"].catalogue.ref == "XA-CAT-1"
    assert refs["XB"].catalogue.ref == "XB-CAT-1"
    assert refs["XA"].warnings == ()


FROZEN = Path(__file__).with_name("reference_hashes.json")


def test_qa_d_32_reference_files_are_frozen():
    """Freeze rule: the committed reference and scenario files equal the recorded SHA-256 hashes."""
    recorded = json.loads(FROZEN.read_text())
    base = ROOT.parent
    actual = {k: hashlib.sha256((base / k).read_bytes()).hexdigest() for k in recorded}
    assert actual == recorded


def test_r7_9_versions_list_every_reference_with_hash():
    v = load_reference_dir(ROOT)["XA"].versions()
    assert any(x.startswith("catalogue XA-CAT-1 (sha256:") for x in v)
    assert any(x.startswith("dictionary DICT-XA-MB v1 (sha256:") for x in v)
    assert any(x.startswith("dictionary DICT-XA-RPT v1 (sha256:") for x in v)
    assert any(x.startswith("sources XA-SRC-1 (sha256:") for x in v)
    assert any(x.startswith("policy POL-GLOBAL v1 (sha256:") for x in v)
    assert any(x.startswith("policy POL-XA-MB-5XX v1 (sha256:") for x in v)


def test_r7_9_hash_is_canonical_json_not_file_bytes(tmp_path):
    """Reformatting a file (whitespace, key order) keeps its content hash."""
    import shutil
    shutil.copytree(ROOT, tmp_path / "rd")
    f = tmp_path / "rd" / "XB" / "catalogue.json"
    doc = json.loads(f.read_text())
    f.write_text(json.dumps(doc, sort_keys=False, indent=7))
    assert load_reference_dir(tmp_path / "rd")["XB"].versions() == load_reference_dir(ROOT)["XB"].versions()


# --- R4.1, R4.2, R10.2, R10.8: country-keyed lookups --------------------------------------


def test_r4_1_r10_2_same_resource_id_resolves_only_in_its_own_country():
    refs = load_reference_dir(ROOT)
    xa, xb = refs["XA"], refs["XB"]
    shared = [c.resource_id for c in xa.catalogue.components() if xb.catalogue.component(c.resource_id)]
    assert shared, "the demonstration has a resource ID present in both countries"
    rid = shared[0]
    assert xa.catalogue.applications_of(rid) != xb.catalogue.applications_of(rid)
    assert {a.application_id[4:6] for a in xa.catalogue.applications_of(rid)} == {"XA"}
    assert {a.application_id[4:6] for a in xb.catalogue.applications_of(rid)} == {"XB"}
    # A resource catalogued only in XA is unmapped in XB: no fallback.
    only_xa = next(c.resource_id for c in xa.catalogue.components() if not xb.catalogue.component(c.resource_id))
    assert not xb.is_mapped(only_xa)
    assert xb.effective_criticality(only_xa) == "UNKNOWN"
    assert xb.vocabulary_for(only_xa) is BASE_VOCABULARY


def test_r10_8_vocabulary_cache_is_per_country():
    refs = load_reference_dir(ROOT)
    rid = next(c.resource_id for c in refs["XA"].catalogue.components() if refs["XB"].catalogue.component(c.resource_id))
    assert refs["XA"].vocabulary_for(rid).has_application_dictionary
    assert not refs["XB"].vocabulary_for(rid).has_application_dictionary


def test_r4_2_unmapped_resource_is_unknown():
    ref = _ref(catalogue=_small_catalogue())
    assert ref.catalogue.component("nowhere") is None
    assert ref.catalogue.criticality_of("nowhere") == "UNKNOWN"
    assert ref.effective_criticality("nowhere") == "UNKNOWN"
    assert ref.vocabulary_for("nowhere") is BASE_VOCABULARY


def test_empty_reference_has_base_vocabulary_and_global_policy_only():
    ref = empty_reference("ZZ")
    assert ref.catalogue is None and ref.source("x") is None
    assert ref.vocabulary_for("anything") is BASE_VOCABULARY
    pol = ref.resolve_policy("anything", None, Severity.MINOR)
    assert pol.quiet_period == timedelta(minutes=15) and pol.policy_refs == ("POL-GLOBAL v1",)


# --- QA-D-17: effective criticality ------------------------------------------------------


def test_qa_d_17_effective_criticality_includes_transitive_dependants():
    ref = _ref(catalogue=_small_catalogue())
    assert ref.catalogue.criticality_of("c-base") == "TIER3"
    assert ref.effective_criticality("c-base") == "TIER1"  # c-front (TIER1) depends on it via c-mid
    assert ref.effective_criticality("c-front") == "TIER1"
    # Variant: remove the edge and the TIER1 dependant no longer counts.
    doc = _small_catalogue()
    doc["dependencies"] = doc["dependencies"][1:]
    assert _ref(catalogue=doc).effective_criticality("c-base") == "TIER3"


# --- R7.1, R7.2, R7.3, R7.8: validation errors name the file and the field ---------------


def _err(fn):
    with pytest.raises(ReferenceDataError) as exc:
        fn()
    return str(exc.value)


@pytest.mark.parametrize("mutate,field", [
    (lambda d: d["dependencies"].append({"from": "c-front", "to": "c-elsewhere", "type": "calls"}),
     "dependencies[2].to"),
    (lambda d: d["components"].append(copy.deepcopy(d["components"][0])), "components[3].resource_id"),
    (lambda d: d["applications"][0].pop("criticality"), "applications[0].criticality"),
    (lambda d: d["applications"][0].__setitem__("criticality", "GOLD"), "applications[0].criticality"),
    (lambda d: d["components"][0].__setitem__("application_ids", ["APP-ZZ-NOPE"]), "components[0].application_ids[0]"),
    (lambda d: d["applications"][0].__setitem__("application_id", "APP-ZY-A"), "applications[0].application_id"),
    (lambda d: d["dependencies"].append({"from": "c-front", "to": "c-front", "type": "calls"}), "dependencies[2]"),
    (lambda d: d["dependencies"].append({"from": "c-front", "to": "c-mid", "type": "calls"}), "dependencies[2]"),
    (lambda d: d["dependencies"].append({"from": "c-front", "to": "c-mid", "type": "teleports"}), "dependencies[2].type"),
    (lambda d: d["components"][0].__setitem__("oncall_ref", "oncall-1234567"), "components[0].oncall_ref"),
    (lambda d: d["components"][0].__setitem__("owner_team", "someone@example"), "components[0].owner_team"),
    (lambda d: d.__setitem__("extra", 1), "extra"),
    (lambda d: d.__setitem__("country", "ZY"), "country"),
])
def test_r7_1_r7_8_invalid_catalogue_names_file_and_field(mutate, field):
    doc = _small_catalogue()
    mutate(doc)
    msg = _err(lambda: _ref(catalogue=doc))
    assert msg.startswith("ZZ/catalogue.json: ")
    assert f": {field}: " in msg


def test_r7_3_cross_country_edge_is_rejected():
    zz = _small_catalogue()
    zy = K.catalogue("ZY", [K.app("APP-ZY-X")], [K.comp("c-other", ["APP-ZY-X"])])
    zz["dependencies"].append({"from": "c-front", "to": "c-other", "type": "calls"})
    _ref("ZY", catalogue=zy)  # the other country loads on its own
    assert "unknown component 'c-other'" in _err(lambda: _ref(catalogue=zz))


@pytest.mark.parametrize("status,allow,loads", [("APPROVED", False, True), ("DRAFT", False, False),
                                                 ("DRAFT", True, True), ("RETIRED", True, False)])
def test_r7_2_only_approved_files_load(status, allow, loads):
    doc = _small_catalogue()
    doc["approval"]["status"] = status
    if loads:
        _ref(catalogue=doc, allow_draft=allow)
    else:
        assert "approval.status" in _err(lambda: _ref(catalogue=doc, allow_draft=allow))


@pytest.mark.parametrize("a,b", [("submitted_by", "validated_by"), ("submitted_by", "approved_by"),
                                 ("validated_by", "approved_by")])
def test_r7_2_three_distinct_people(a, b):
    doc = _small_catalogue()
    doc["approval"][b] = "  " + doc["approval"][a].upper() + " "
    assert f"approval.{b}" in _err(lambda: _ref(catalogue=doc))


def test_r8_8_cycle_of_placement_edges_is_rejected_logical_cycle_is_reported():
    doc = _small_catalogue()
    doc["dependencies"].append({"from": "c-base", "to": "c-mid", "type": "stores_in"})
    assert "cycle made only of physical edges" in _err(lambda: _ref(catalogue=doc))
    ok = _small_catalogue()
    ok["dependencies"].append({"from": "c-mid", "to": "c-front", "type": "calls"})
    ref = _ref(catalogue=ok)
    assert ref.catalogue.cycles() == (frozenset({"c-front", "c-mid"}),)
    assert ref.catalogue.scc("c-front") == frozenset({"c-front", "c-mid"})
    assert ref.catalogue.scc("c-base") == frozenset({"c-base"})


def test_catalogue_graph_api():
    ref = _ref(catalogue=_small_catalogue())
    cat = ref.catalogue
    assert cat.transitive_providers("c-front") == {"c-mid", "c-base"}
    assert cat.transitive_dependants("c-base") == {"c-mid", "c-front"}
    assert [d.to_id for d in cat.path("c-front", "c-base", 2)] == ["c-mid", "c-base"]
    assert cat.path("c-front", "c-base", 1) is None
    assert cat.path("c-base", "c-front", 5) is None  # directed
    assert cat.path("c-mid", "c-mid", 0) == ()


def test_path_tie_break_is_lexicographic_and_independent_of_file_order():
    comps = [K.comp(r, ["APP-ZZ-A"]) for r in ("a", "m1", "m2", "z")]
    edges = [("a", "m2", "calls"), ("a", "m1", "calls"), ("m2", "z", "calls"), ("m1", "z", "calls")]
    doc = K.catalogue("ZZ", [K.app("APP-ZZ-A")], comps, edges)
    p = _ref(catalogue=doc).catalogue.path("a", "z", 2)
    assert [d.to_id for d in p] == ["m1", "z"]
    doc["dependencies"].reverse()
    assert [d.to_id for d in _ref(catalogue=doc).catalogue.path("a", "z", 2)] == ["m1", "z"]


# --- dictionaries: R7.5, R7.8, R7.10 ------------------------------------------------------


def _dict_ref(*dicts, apps=None):
    apps = apps or [K.app("APP-ZZ-A", dictionary="DICT-ZZ-A"), K.app("APP-ZZ-B", dictionary="DICT-ZZ-B")]
    cat = K.catalogue("ZZ", apps, [K.comp("c-shared", [a["application_id"] for a in apps], category="database"),
                                   K.comp("c-a", [apps[0]["application_id"]], category="database")])
    return _ref(catalogue=cat, dictionaries=list(dicts))


def test_r7_5_vocabulary_is_base_plus_dictionaries_in_application_order():
    da = K.dictionary("DICT-ZZ-A", "ZZ", [K.cond("pool_a", "resource_exhaustion", [["connection", "pool"]])],
                      noise=["alpha"])
    db = K.dictionary("DICT-ZZ-B", "ZZ", [K.cond("lag_b", "replication", [["replication", "lag"]])], noise=["beta"])
    ref = _dict_ref(db, da)  # file order must not matter
    v = ref.vocabulary_for("c-shared")
    assert v.provenance[0] == "BASE v1"
    assert [p.split()[0] for p in v.provenance[1:]] == ["DICT-ZZ-A", "DICT-ZZ-B"]
    assert {"alpha", "beta"} <= v.noise_words and BASE_VOCABULARY.noise_words <= v.noise_words
    assert {c.condition_id for c in v.conditions} == {"pool_a", "lag_b"}
    assert {c.condition_id for c in ref.vocabulary_for("c-a").conditions} == {"pool_a"}


def test_r7_5_conflicting_synonyms_between_dictionaries_fail_at_load_naming_both_files():
    da = K.dictionary("DICT-ZZ-A", "ZZ", synonyms={"txn": "transaction"})
    db = K.dictionary("DICT-ZZ-B", "ZZ", synonyms={"txn": "transfer"})
    msg = _err(lambda: _dict_ref(da, db))
    assert "DICT-ZZ-B.json" in msg and "DICT-ZZ-A.json" in msg and "synonyms.txn" in msg


def test_r7_5_condition_defined_differently_in_two_dictionaries_fails():
    da = K.dictionary("DICT-ZZ-A", "ZZ", [K.cond("pool", "resource_exhaustion", [["connection", "pool"]])])
    db = K.dictionary("DICT-ZZ-B", "ZZ", [K.cond("pool", "latency", [["connection", "pool"]])])
    assert "conditions.pool" in _err(lambda: _dict_ref(da, db))
    same = K.dictionary("DICT-ZZ-B", "ZZ", [K.cond("pool", "resource_exhaustion", [["connection", "pool"]])])
    _dict_ref(da, same)  # identical content is allowed


@pytest.mark.parametrize("mutate,field", [
    (lambda d: d["synonyms"].update({"db": "dbase"}), "synonyms.db"),  # changes a BASE synonym
    (lambda d: d["conditions"].append(K.cond("empty_one", "other", [[]])), "conditions[0].match_tokens[0]"),
    (lambda d: d["conditions"].append(K.cond("empty_two", "other", [])), "conditions[0].match_tokens"),
    (lambda d: d["conditions"].append(K.cond("uses_syn", "other", [["db", "lag"]])), "conditions[0].match_tokens[0]"),
    (lambda d: d["conditions"].append(K.cond("uses_noise", "other", [["high", "lag"]])), "conditions[0].match_tokens[0]"),
    (lambda d: d["recovery_phrases"].append({"text": "Back  Up", "match": "tokens"}), "recovery_phrases[0].text"),
    (lambda d: d["recovery_phrases"].append({"text": "ok", "match": "prefix"}), "recovery_phrases[0].text"),
    (lambda d: (d["recovery_phrases"].append({"text": "spiking", "match": "tokens"}),
                d["problem_phrases"].append({"text": "spiking", "match": "tokens"})), "problem_phrases[0]"),
    (lambda d: d.__setitem__("country", "ZY"), "country"),
    (lambda d: d["conditions"].append(K.cond("bad_class", "weather", [["lag"]])), "conditions[0].condition_class"),
])
def test_r7_8_invalid_dictionary_names_file_and_field(mutate, field):
    d = K.dictionary("DICT-ZZ-A", "ZZ")
    mutate(d)
    msg = _err(lambda: parse_dictionary(d, "ZZ/dictionaries/DICT-ZZ-A.json", "ZZ"))
    assert msg.startswith("ZZ/dictionaries/DICT-ZZ-A.json: ") and f": {field}: " in msg


def test_r7_8_single_token_pattern_and_shared_code_load_with_lint_warnings():
    d = K.dictionary("DICT-ZZ-A", "ZZ", [K.cond("aaa_one", "other", [["iowait"]], codes=["X-1"]),
                                         K.cond("bbb_two", "other", [["queue", "backlog"]], codes=["X-1"])])
    parsed = parse_dictionary(d, "f.json", "ZZ")
    assert any("single-token match pattern 'iowait'" in w for w in parsed.warnings)
    assert any("code 'X-1' is also used by aaa_one" in w for w in parsed.warnings)
    ref = _dict_ref(d, apps=[K.app("APP-ZZ-A", dictionary="DICT-ZZ-A")])
    assert ref.warnings and ref.vocabulary_for("c-a").match_condition(frozenset(), Category.DATABASE, "X-1")[0].condition_id == "aaa_one"


def test_r7_8_application_naming_a_missing_dictionary_fails():
    cat = K.catalogue("ZZ", [K.app("APP-ZZ-A", dictionary="DICT-ZZ-GONE")], [K.comp("c", ["APP-ZZ-A"])])
    assert "dictionary_id" in _err(lambda: _ref(catalogue=cat))


def test_r7_10_removing_a_dictionary_changes_only_that_applications_vocabulary():
    da = K.dictionary("DICT-ZZ-A", "ZZ", [K.cond("pool_a", "resource_exhaustion", [["connection", "pool"]])])
    apps = [K.app("APP-ZZ-A", dictionary="DICT-ZZ-A"), K.app("APP-ZZ-B")]
    cat = K.catalogue("ZZ", apps, [K.comp("c-a", ["APP-ZZ-A"]), K.comp("c-b", ["APP-ZZ-B"])])
    with_dict = _ref(catalogue=cat, dictionaries=[da])
    cat2 = copy.deepcopy(cat)
    cat2["applications"][0]["dictionary_id"] = None
    without = _ref(catalogue=cat2)
    assert with_dict.vocabulary_for("c-b") == without.vocabulary_for("c-b") == BASE_VOCABULARY
    assert with_dict.vocabulary_for("c-a").conditions and not without.vocabulary_for("c-a").conditions


def test_dictionary_canonical_condition_from_frozen_data_uses_state_stripped_tokens():
    xa = load_reference_dir(ROOT)["XA"]
    rid = next(c.resource_id for c in xa.catalogue.components() if c.category is Category.DATABASE)
    v = xa.vocabulary_for(rid)
    s = state_stripped_tokens("Connection pool usage normal", rid, v)
    cond, basis = v.match_condition(s, Category.DATABASE, None)
    assert cond is not None and cond.condition_class == "resource_exhaustion" and basis == "tokens"


def test_merge_of_no_dictionary_is_base():
    assert merge_vocabulary([]) is BASE_VOCABULARY


# --- sources and policies ------------------------------------------------------------------


@pytest.mark.parametrize("interval", [0, -5, "5", 1441, True])
def test_r7_8_source_without_valid_interval_is_rejected(interval):
    doc = K.sources("ZZ", [("mon-a", 1, False)])
    doc["sources"][0]["expected_reporting_interval_minutes"] = interval
    msg = _err(lambda: _ref(catalogue=_small_catalogue(), sources=doc))
    assert msg.startswith("ZZ/sources.json: ") and "expected_reporting_interval_minutes" in msg


def test_source_registry_lookup():
    ref = _ref(catalogue=_small_catalogue(), sources=K.sources("ZZ", [("mon-a", 5, False), ("mon-b", None, True)]))
    assert ref.source("mon-a").expected_reporting_interval == timedelta(minutes=5)
    assert ref.source("mon-b").expected_reporting_interval is None and ref.source("mon-b").stateless
    assert ref.source("missing") is None


def _policy_ref(rows, apps=None):
    d = K.dictionary("DICT-ZZ-A", "ZZ", [K.cond("errs", "error_rate", [["http", "xx"]])])
    apps = apps or [K.app("APP-ZZ-A", "TIER1", dictionary="DICT-ZZ-A"), K.app("APP-ZZ-B", "TIER3")]
    cat = K.catalogue("ZZ", apps, [K.comp("c-a", ["APP-ZZ-A"]), K.comp("c-ab", ["APP-ZZ-A", "APP-ZZ-B"]),
                                   K.comp("c-b", ["APP-ZZ-B"])])
    return _ref(catalogue=cat, dictionaries=[d], policies=K.policies("ZZ", rows))


def test_r1_19_policy_resolved_per_field_condition_then_application_then_global():
    ref = _policy_ref([
        {"policy_id": "POL-ZZ-A", "version": 1, "level": "application", "application_id": "APP-ZZ-A",
         "quiet_period_minutes": 20},
        {"policy_id": "POL-ZZ-A-ERRS", "version": 2, "level": "condition", "application_id": "APP-ZZ-A",
         "condition_id": "errs", "quiet_period_minutes": 5}])
    p = ref.resolve_policy("c-a", "errs", Severity.MAJOR)
    assert p.quiet_period == timedelta(minutes=5)
    assert p.source_of("quiet_period_minutes") == "POL-ZZ-A-ERRS v2 (condition)"
    assert p.source_of("confirmation_required") == "POL-GLOBAL v1 (global)"
    assert p.policy_refs == ("POL-ZZ-A-ERRS v2", "POL-GLOBAL v1")
    p = ref.resolve_policy("c-a", None, Severity.MAJOR)
    assert p.quiet_period == timedelta(minutes=20) and p.source_of("quiet_period_minutes") == "POL-ZZ-A v1 (application)"
    assert ref.resolve_policy("c-b", None, Severity.MAJOR).quiet_period == timedelta(minutes=15)


def test_r1_19_strictest_value_across_applications():
    ref = _policy_ref([
        {"policy_id": "POL-ZZ-A", "version": 1, "level": "application", "application_id": "APP-ZZ-A",
         "quiet_period_minutes": 5},
        {"policy_id": "POL-ZZ-B", "version": 1, "level": "application", "application_id": "APP-ZZ-B",
         "quiet_period_minutes": 30, "confirmation_required": True}])
    p = ref.resolve_policy("c-ab", None, Severity.MINOR)
    assert p.quiet_period == timedelta(minutes=30) and p.confirmation_required
    assert p.source_of("quiet_period_minutes") == "POL-ZZ-B v1 (application)"
    assert not ref.resolve_policy("c-a", None, Severity.MINOR).confirmation_required


def test_qa_d_25_confirmation_by_severity_and_for_unmapped_at_major():
    ref = _policy_ref([])
    assert ref.resolve_policy("c-a", None, Severity.CRITICAL).confirmation_required
    assert not ref.resolve_policy("c-a", None, Severity.MAJOR).confirmation_required  # TIER1 alone: no (D2 v2.1)
    assert ref.resolve_policy("unmapped", None, Severity.MAJOR).confirmation_required
    assert not ref.resolve_policy("unmapped", None, Severity.MINOR).confirmation_required


@pytest.mark.parametrize("row,field", [
    ({"policy_id": "POL-ZZ-X", "version": 1, "level": "application", "application_id": "APP-ZZ-NONE"}, "application_id"),
    ({"policy_id": "POL-ZZ-X", "version": 1, "level": "condition", "application_id": "APP-ZZ-A",
      "condition_id": "no_such"}, "condition_id"),
    ({"policy_id": "POL-ZZ-X", "version": 1, "level": "condition", "application_id": "APP-ZZ-B",
      "condition_id": "errs"}, "condition_id"),
    ({"policy_id": "POL-ZZ-X", "version": 1, "level": "global"}, "level"),
    ({"policy_id": "POL-ZZ-X", "version": 1, "level": "application", "application_id": "APP-ZZ-A",
      "quiet_period_minutes": 0}, "quiet_period_minutes"),
])
def test_r7_8_policy_with_unknown_application_or_condition_is_rejected(row, field):
    msg = _err(lambda: _policy_ref([row]))
    assert "policies" in msg and field in msg


def test_global_policy_file_carries_no_country_data():
    g = K.global_policies()
    g["policies"][0]["application_id"] = "APP-ZZ-A"
    assert "GLOBAL/policies.json" in _err(lambda: _ref(catalogue=_small_catalogue(), global_policies=g))


def test_load_country_reference_with_replacement_catalogue(tmp_path):
    doc = json.loads((ROOT / "XA" / "catalogue.json").read_text())
    doc["version"] = 9
    alt = tmp_path / "cat.json"
    alt.write_text(json.dumps(doc))
    assert load_country_reference(ROOT, "XA", catalogue_path=alt).catalogue.ref == "XA-CAT-9"


def test_invalid_json_names_the_file(tmp_path):
    import shutil
    shutil.copytree(ROOT, tmp_path / "rd")
    (tmp_path / "rd" / "XB" / "sources.json").write_text("{not json")
    assert "sources.json" in _err(lambda: load_reference_dir(tmp_path / "rd"))


# --- sprint-plan 9.3 (W8-1 and recorded readings) -------------------------------------------


def test_w8_dictionary_recovery_policy_is_ignored_with_a_lint_warning():
    d = K.dictionary("DICT-ZZ-A", "ZZ", [K.cond("aaa_one", "other", [["queue", "backlog"]])])
    assert not any("recovery_policy" in w for w in parse_dictionary(d, "f.json", "ZZ").warnings)
    d["conditions"][0]["recovery_policy"] = {"quiet_period_minutes": 99}
    d["default_recovery_policy"] = {"quiet_period_minutes": 77}
    parsed = parse_dictionary(d, "f.json", "ZZ")
    lint = [w for w in parsed.warnings if "recovery_policy in DICT-ZZ-A is ignored; policies come from policies.json" in w]
    assert len(lint) == 2
    assert any("conditions[0].recovery_policy" in w for w in lint) and any("default_recovery_policy" in w for w in lint)
    ref = _dict_ref(d, apps=[K.app("APP-ZZ-A", dictionary="DICT-ZZ-A")])
    assert any("is ignored; policies come from policies.json" in w for w in ref.warnings)


def test_w8_1_mixed_cycle_loads_and_is_reported():
    doc = _small_catalogue()
    doc["dependencies"].append({"from": "c-base", "to": "c-front", "type": "calls"})  # runs_on + calls + calls
    ref = _ref(catalogue=doc)
    assert ref.catalogue.cycles() == (frozenset({"c-front", "c-mid", "c-base"}),)


@pytest.mark.parametrize("missing", ["threshold", "comparison"])
def test_r7_8_impact_field_missing_threshold_or_comparison_names_file_and_field(missing):
    field = {"field": "txn_fail_pct", "description": "failed transactions", "threshold": 5, "comparison": "gt"}
    del field[missing]
    doc = K.catalogue("ZZ", [K.app("APP-ZZ-A", fields=[field])], [K.comp("c-a", ["APP-ZZ-A"])])
    msg = _err(lambda: _ref(catalogue=doc))
    assert msg.startswith("ZZ/catalogue.json: ") and "customer_impact_evidence_fields[0]" in msg and missing in msg


# --- SD-5 (R15.1-R15.4, worked example E): ownership verification --------------------------

from datetime import datetime, timezone  # noqa: E402


def _owner_catalogue(rows):
    comps = []
    for rid, owner, ver in rows:
        k = K.comp(rid, ["APP-ZZ-A"], owner=owner)
        if ver is not None:
            k["ownership_verification"] = ver
        comps.append(k)
    return K.catalogue("ZZ", [K.app("APP-ZZ-A")], comps, version=5)


EXAMPLE_E = [
    ("zz-db11", "ZZ DB Team", {"source": "ZZ-OWN-REG-7", "verified_on": "2025-09-11", "verified_by_role": "service owner"}),
    ("zz-lb11", "ZZ Network Team", {"source": "ZZ-OWN-REG-7", "verified_on": "2025-09-10"}),
    ("zz-app11", "ZZ App Team", {"source": "ZZ-OWN-REG-7"}),
    ("zz-mq11", "ZZ MQ Team", None),
    ("zz-fs11", None, {"source": "ZZ-OWN-REG-7", "verified_on": "2026-03-01"}),
]
AS_OF_E = datetime(2026, 3, 10, 10, 30, tzinfo=timezone.utc)


def test_r15_1_base_catalogue_loads_unchanged_and_field_is_optional():
    from cmon.reference import load_country_reference, default_reference_root
    ref = load_country_reference(default_reference_root(), "XA")
    assert all(c.ownership_verification is None for c in ref.catalogue.components())


@pytest.mark.parametrize("bad", ["2025-13-01", "10/09/2025", 20250910, ""])
def test_r15_1_invalid_verified_on_fails_naming_file_and_field(bad):
    doc = _owner_catalogue([("zz-x", "Team", {"source": "S", "verified_on": bad})])
    msg = _err(lambda: _ref(catalogue=doc))
    assert msg.startswith("ZZ/catalogue.json: ") and "components[0].ownership_verification.verified_on" in msg


def test_r15_1_unknown_key_in_ownership_verification_fails():
    doc = _owner_catalogue([("zz-x", "Team", {"source": "S", "verified_on": "2026-01-01", "by": "x"})])
    assert "ownership_verification.by" in _err(lambda: _ref(catalogue=doc))


def test_r15_2_to_r15_4_worked_example_e_statuses():
    from cmon.reference import ownership_status
    ref = _ref(catalogue=_owner_catalogue(EXAMPLE_E))
    got = {rid: ownership_status(ref.catalogue, rid, AS_OF_E) for rid, _, _ in EXAMPLE_E}
    assert got["zz-db11"].status == "VERIFIED"  # exactly 180 days
    assert got["zz-db11"].basis == "source ZZ-OWN-REG-7, verified 2025-09-11 by service owner, 180 days before as_of; ZZ-CAT-5"
    assert (got["zz-lb11"].status, got["zz-lb11"].reason) == ("NOT VERIFIED", "too old")
    assert got["zz-lb11"].basis == "verified 2025-09-10, 181 days before as_of; maximum 180 days; ZZ-CAT-5"
    assert (got["zz-app11"].status, got["zz-app11"].reason) == ("NOT VERIFIED", "incomplete")
    assert got["zz-app11"].basis == "verification record incomplete: verified_on missing; ZZ-CAT-5"
    assert (got["zz-mq11"].status, got["zz-mq11"].reason) == ("NOT VERIFIED", "missing")
    assert got["zz-mq11"].basis == "no verification record in ZZ-CAT-5"
    assert got["zz-fs11"].status == "UNKNOWN" and got["zz-fs11"].reason == "no owner"
    assert got["zz-db11"].text == ("ownership VERIFIED (source ZZ-OWN-REG-7, verified 2025-09-11 by service owner, "
                                   "180 days before as_of; ZZ-CAT-5)")
    assert got["zz-mq11"].text == "ownership NOT VERIFIED (no verification record in ZZ-CAT-5)"


def test_r15_2_max_age_is_configurable_and_future_date_is_not_verified():
    from cmon.reference import ownership_status
    ref = _ref(catalogue=_owner_catalogue(EXAMPLE_E + [
        ("zz-fut", "ZZ Team", {"source": "ZZ-OWN-REG-7", "verified_on": "2026-03-11"})]))
    assert ownership_status(ref.catalogue, "zz-lb11", AS_OF_E, max_age=timedelta(days=181)).status == "VERIFIED"
    assert ownership_status(ref.catalogue, "zz-db11", AS_OF_E, max_age=timedelta(days=179)).status == "NOT VERIFIED"
    fut = ownership_status(ref.catalogue, "zz-fut", AS_OF_E)
    assert (fut.status, fut.reason) == ("NOT VERIFIED", "date after as_of")
    assert fut.basis == "verification date 2026-03-11 is after as_of; ZZ-CAT-5"
    noby = _ref(catalogue=_owner_catalogue([("zz-n", "T", {"source": "S", "verified_on": "2026-03-10"})]))
    assert ownership_status(noby.catalogue, "zz-n", AS_OF_E).basis == "source S, verified 2026-03-10, 0 days before as_of; ZZ-CAT-5"
    unmapped = ownership_status(ref.catalogue, "not-there", AS_OF_E)
    assert unmapped.status == "UNKNOWN" and unmapped.reason == "not in catalogue"


# --- SD-3 (R14.10): optional mandatory_call policy field --------------------------------------


def test_r14_10_mandatory_call_resolved_per_application_condition_then_application_then_global():
    ref = _policy_ref([
        {"policy_id": "POL-ZZ-A", "version": 2, "level": "application", "application_id": "APP-ZZ-A",
         "mandatory_call": False},
        {"policy_id": "POL-ZZ-A-ERRS", "version": 1, "level": "condition", "application_id": "APP-ZZ-A",
         "condition_id": "errs", "mandatory_call": True}])
    [m] = ref.mandatory_call("c-a", None)
    assert (m.application_id, m.value, m.source) == ("APP-ZZ-A", False, "POL-ZZ-A v2 (application)")
    [m] = ref.mandatory_call("c-a", "errs")
    assert (m.value, m.source) == (True, "POL-ZZ-A-ERRS v1 (condition)")
    both = ref.mandatory_call("c-ab", None)
    assert [(m.application_id, m.value) for m in both] == [("APP-ZZ-A", False), ("APP-ZZ-B", None)]
    assert both[1].source == ""
    [m] = ref.mandatory_call("unmapped", None)
    assert (m.application_id, m.value) == (None, None)


def test_r14_10_mandatory_call_optional_in_global_and_absent_by_default():
    ref = _policy_ref([])
    assert all(m.value is None for m in ref.mandatory_call("c-ab", None))
    g = K.global_policies()
    g["policies"][0]["mandatory_call"] = False
    ref = _ref(catalogue=_small_catalogue(), global_policies=g)
    rid = _small_catalogue()["components"][0]["resource_id"]
    assert [(m.value, m.source) for m in ref.mandatory_call(rid, None)] == [(False, "POL-GLOBAL v1 (global)")]


@pytest.mark.parametrize("bad", ["no", 0, 1, "false", [False]])
def test_r14_10_non_boolean_mandatory_call_fails_to_load_naming_file_and_field(bad):
    with pytest.raises(ReferenceDataError) as e:
        _policy_ref([{"policy_id": "POL-ZZ-A", "version": 1, "level": "application", "application_id": "APP-ZZ-A",
                      "mandatory_call": bad}])
    assert "ZZ/policies.json" in str(e.value) and "policies[0].mandatory_call" in str(e.value)


# --- C2 aliases (sprint-plan 9.10.1, hooks A-3, A-4) --------------------------------------------


def _alias_doc(rows, country="ZZ", status="APPROVED"):
    d = {"schema": "cmon.aliases/1", "country": country, "version": 1, "approval": copy.deepcopy(K.APPROVAL),
         "aliases": rows}
    d["approval"]["status"] = status
    return d


def _alias_ref(rows, **kw):
    return _ref(catalogue=_small_catalogue(), aliases=_alias_doc(rows, **kw))


def _cid():
    return _small_catalogue()["components"][0]["resource_id"]


def test_c2_alias_loads_resolves_exactly_and_adds_a_versions_line():
    from cmon.reference import resolve_resource
    ref = _alias_ref([{"source": "tool-b", "name": "HOST01", "resource_id": _cid()}])
    assert resolve_resource(ref, "tool-b", "HOST01") == (_cid(), "ZZ-ALIAS-1")
    assert resolve_resource(ref, "tool-b", "host01") == ("host01", None)  # exact: no case folding
    assert resolve_resource(ref, "tool-c", "HOST01") == ("HOST01", None)  # per source
    assert resolve_resource(ref, "tool-b", _cid()) == (_cid(), None)
    assert any(v.startswith("aliases ZZ-ALIAS-1 (sha256:") for v in ref.versions())
    assert not any(v.startswith("aliases") for v in _ref(catalogue=_small_catalogue()).versions())


@pytest.mark.parametrize("rows,field", [
    ([{"source": "t", "name": "X1", "resource_id": "xa-other-01"}], "aliases[0].resource_id"),
    ([{"source": "t", "name": "X1", "resource_id": "@C"}, {"source": "t", "name": "X1", "resource_id": "@C"}],
     "aliases[1].name"),
    ([{"source": "t", "name": "@C", "resource_id": "@C"}], "aliases[0].name"),
    ([{"source": "t*", "name": "X1", "resource_id": "@C"}], "aliases[0].source"),
    ([{"name": "X1", "resource_id": "@C"}], "aliases[0]"),
    ([{"source": "t", "name": "user@example", "resource_id": "@C"}], "aliases[0].name"),
])
def test_c2_a3_invalid_alias_fails_naming_file_and_field(rows, field):
    rows = [{k: (_cid() if v == "@C" else v) for k, v in r.items()} for r in rows]
    with pytest.raises(ReferenceDataError) as e:
        _alias_ref(rows)
    assert "ZZ/aliases.json" in str(e.value) and field in str(e.value)


def test_c2_a3_non_approved_or_other_country_file_fails():
    with pytest.raises(ReferenceDataError):
        _alias_ref([{"source": "t", "name": "X1", "resource_id": _cid()}], status="DRAFT")
    with pytest.raises(ReferenceDataError) as e:
        _alias_ref([{"source": "t", "name": "X1", "resource_id": _cid()}], country="ZY")
    assert "country" in str(e.value)


def test_c2_resolve_aliases_rewrites_alerts_and_heartbeats_and_rejects_reserved_attributes():
    from datetime import datetime, timezone
    from cmon.models import Alert, Heartbeat
    from cmon.reference import resolve_aliases
    ref = _alias_ref([{"source": "tool-b", "name": "HOST01", "resource_id": _cid()}])
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    a = Alert(alert_id="x1", timestamp=t, country="ZZ", resource_id="HOST01", source="tool-b",
              category="server", severity="major", title="Disk wait high")
    b = Alert(alert_id="x2", timestamp=t, country="ZZ", resource_id="HOST01", source="tool-c",
              category="server", severity="major", title="Disk wait high")
    [ra, rb], [rh] = resolve_aliases([a, b], [Heartbeat("ZZ", "HOST01", "tool-b", t)], ref)
    assert ra.resource_id == _cid() and ra.alert_id == "x1" and ra.timestamp == t
    assert ra.attribute("cmon_observed_resource_id") == "HOST01" and ra.attribute("cmon_alias_ref") == "ZZ-ALIAS-1"
    assert rb == b and rh.resource_id == _cid()  # A-4: an unaliased foreign name stays as it is
    bad = Alert(alert_id="x3", timestamp=t, country="ZZ", resource_id="HOST01", source="tool-b",
                category="server", severity="major", title="Disk wait high", attributes={"cmon_alias_ref": "x"})
    with pytest.raises(ValueError):
        resolve_aliases([bad], [], ref)
