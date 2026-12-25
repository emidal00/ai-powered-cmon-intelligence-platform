"""Knowledge Base view (Sprint 1 S1-29..S1-32; contracts.md section 2). Dev-2. Synthetic data only."""

import copy
import json
import shutil
from pathlib import Path

import pytest

from cmon import kb
from cmon.intelligence import analyse, report_to_dict
from cmon.kb import kb_view, load_proposals
from cmon.mobile_scenario import load_bundle
from cmon.reference import ReferenceDataError, default_reference_root, empty_reference, load_reference_dir

FIX = Path(kb.__file__).parents[1] / "fixtures" / "kb"  # cmon/fixtures/kb (kb is a package since the KB ingest layer)


@pytest.fixture(scope="module")
def refs():
    return load_reference_dir(default_reference_root())


@pytest.fixture(scope="module")
def proposals():
    return load_proposals(FIX, "XA")


def test_kb_schema_and_counts_equal_the_catalogue(refs):
    v = kb_view(refs["XA"])
    cat = refs["XA"].catalogue
    assert v["schema"] == "cmon.kb/1" and v["country"] == "XA" and v["catalogue_ref"] == cat.version_line
    assert v["counts"]["documented"] == len(cat.dependencies()) == 9
    assert v["counts"]["applications"] == 3 and v["counts"]["components"] == 11


# --- S1-29: applications, components and dependencies, each with source and version -------------------------

def test_s1_29_every_line_shows_source_and_version(refs, proposals):
    v = kb_view(refs["XA"], proposals)
    for item in v["applications"] + v["components"] + v["edges"]:
        p = item["provenance"]
        assert p["source"] in ("catalogue", "proposals", "check") and p["ref"]
    assert all(i["provenance"]["ref"].startswith("XA-CAT-1 (sha256:") for i in v["applications"] + v["components"])
    assert v["versions"] == list(refs["XA"].versions())


# --- S1-30: exactly one status per edge ------------------------------------------------------------------------

def test_s1_30_each_edge_has_exactly_one_status(refs, proposals):
    v = kb_view(refs["XA"], proposals, alert_resources=["mb-gw-01", "xa-unknown-07"])
    assert {e["status"] for e in v["edges"]} == {"DOCUMENTED", "INFERRED", "MISSING"}
    for e in v["edges"]:
        assert e["used_by_rules"] is (e["status"] == "DOCUMENTED")
    inferred = [e for e in v["edges"] if e["status"] == "INFERRED"]
    assert [(e["from"], e["to"], e["type"]) for e in inferred] == [("mb-svc-auth", "mb-db-01", "stores_in")]
    assert inferred[0]["evidence"].endswith("not used until approved")
    keys = [(e["from"], e["to"], e["type"]) for e in v["edges"]]
    assert len(keys) == len(set(keys))  # a proposal already documented is shown once


def test_s1_30_missing_for_edgeless_component_and_unmapped_alerting_resource(refs):
    v = kb_view(refs["XA"], alert_resources=["xa-unknown-07", "mb-gw-01"])
    missing = {e["from"]: e for e in v["edges"] if e["status"] == "MISSING"}
    assert set(missing) == {"bk-stor-02", "rp-batch-07", "xa-unknown-07"}
    assert missing["bk-stor-02"]["to"] is None and missing["bk-stor-02"]["type"] is None
    assert "not in the catalogue" in missing["xa-unknown-07"]["evidence"]


def test_kb_gaps_and_no_catalogue(refs):
    v = kb_view(refs["XA"])
    assert [(g["code"], g["subject"]) for g in v["gaps"]] == [("APP_NO_DICTIONARY", "APP-XA-BKP"),
                                                              ("COMPONENT_CONTACT_FROM_APPLICATION", "mb-svc-accounts"),
                                                              ("COMPONENT_UNMONITORED", "mb-svc-auth")]
    assert not [g for g in v["gaps"] if g["code"] in ("COMPONENT_NO_OWNER", "COMPONENT_NO_ONCALL")]
    none = kb_view(empty_reference("XC"))
    assert none["catalogue_ref"] is None and none["edges"] == []
    assert [g["code"] for g in none["gaps"]] == ["NO_CATALOGUE"]


def test_kb_sorting_and_determinism(refs, proposals):
    v = kb_view(refs["XA"], proposals, alert_resources=["zz-1", "aa-1"])
    assert v["edges"] == sorted(v["edges"], key=lambda e: (e["status"], e["from"], e["to"] or "", e["type"] or ""))
    assert [a["application_id"] for a in v["applications"]] == sorted(a["application_id"] for a in v["applications"])
    shuffled = copy.deepcopy(proposals)
    shuffled["proposals"].reverse()
    assert json.dumps(kb_view(refs["XA"], shuffled, alert_resources=["aa-1", "zz-1"]), sort_keys=True) == \
        json.dumps(v, sort_keys=True)


def test_proposals_are_validated(refs, proposals):
    bad = copy.deepcopy(proposals)
    bad["country"] = "XB"
    with pytest.raises(ReferenceDataError, match="country"):
        kb_view(refs["XA"], bad)
    bad = copy.deepcopy(proposals)
    bad["proposals"][0]["type"] = "probably_related"
    with pytest.raises(ReferenceDataError, match="dependency type"):
        kb_view(refs["XA"], bad)


# --- S1-31: INFERRED edges are never used ----------------------------------------------------------------------

def _report_json(reference_root):
    b = load_bundle("T2", reference_root=reference_root)
    reports = analyse(b.alerts, b.heartbeats, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
    return json.dumps({c: report_to_dict(r) for c, r in reports.items()}, sort_keys=True)


def test_s1_31_analysis_is_byte_identical_with_proposals_present(tmp_path):
    root = tmp_path / "reference_data"
    shutil.copytree(default_reference_root(), root)
    without = _report_json(root)
    shutil.copy(FIX / "XA" / "proposals.json", root / "XA" / "proposals.json")
    assert _report_json(root) == without
    assert load_reference_dir(root)["XA"].catalogue.dependencies() == \
        load_reference_dir(default_reference_root())["XA"].catalogue.dependencies()
    assert kb_view(load_reference_dir(root)["XA"], load_proposals(root, "XA"))["counts"]["inferred"] == 1


# --- S1-32: the browser is read-only ---------------------------------------------------------------------------

def test_s1_32_kb_view_changes_nothing(refs, proposals):
    ref = refs["XA"]
    deps, before = ref.catalogue.dependencies(), copy.deepcopy(proposals)
    v1 = kb_view(ref, proposals)
    v1["edges"].clear()
    v1["applications"][:] = []
    v2 = kb_view(ref, proposals)
    assert v2["read_only"] is True and v2["counts"]["documented"] == 9
    assert ref.catalogue.dependencies() == deps and proposals == before
    assert [n for n in dir(kb) if n.startswith(("save", "write", "update", "delete", "approve"))] == []
