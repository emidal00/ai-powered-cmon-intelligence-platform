"""Mapping intake and dry run (Sprint 1 S1-21..S1-28; MR-1, MR-2, MR-4..MR-7, MR-9; contracts.md section 3).

Dev-2. All data synthetic; samples live in src/cmon/fixtures/intake/.
"""

import copy
import hashlib
import ipaddress
import json
import random
import re
from pathlib import Path

import pytest

from cmon import intake
from cmon.intake import (MappingError, draft_catalogue, dry_run, dry_run_request, intake_samples, load_mapping,
                         load_sample, normalise, read_rows)
from cmon.models import Severity, alert_from_dict
from cmon.reference import ReferenceDataError, default_reference_root, parse_catalogue

SAMPLES = Path(intake.__file__).with_name("fixtures")
MAPS = SAMPLES / "intake" / "XA" / "mappings"


def sample(mid):
    return load_sample("XA", mid)


def report(mid):
    m, rows, name = sample(mid)
    return dry_run(m, rows, name)


def appdict_doc():
    return json.loads((MAPS / "MAP-XA-APPDICT-1.json").read_text(encoding="utf-8"))


def by_key(result, key):
    return {r[key]: r for r in result.records() if key in r}


# --- S1-21: a mapping applied to CSV and JSON sources ----------------------------------------------------------

def test_s1_21_mapping_applies_to_csv_source():
    m, rows, _ = sample("MAP-XA-ARCH-1")
    assert m.header["source_format"] == "document" and len(rows) == 7
    assert normalise(m, rows).records()[0]["type"] in ("calls", "stores_in", "load_balanced_by")


def test_s1_21_mapping_applies_to_json_source():
    r = report("MAP-XA-SAPM-1")
    assert r["rows_read"] == 5 and r["rows_loaded"] == 3


def test_s1_21_csv_templates_load_to_the_same_mapping_as_json():
    from_csv = load_mapping(MAPS / "MAP-XA-APPDICT-1")
    from_json = load_mapping(MAPS / "MAP-XA-APPDICT-1.json")
    assert from_csv.fields == from_json.fields
    assert from_csv.header == from_json.header
    assert from_csv.value_maps == from_json.value_maps


def test_s1_21_read_rows_accepts_text_and_refuses_xlsx():
    rows = read_rows("A,B\n1,2\n\n3,4\n", "csv")
    assert rows == [{"A": "1", "B": "2"}, {"A": "3", "B": "4"}]
    with pytest.raises(ValueError):
        read_rows("x", "xlsx")


# --- S1-22 / MR-2: the dry-run report and its counts -----------------------------------------------------------

@pytest.mark.parametrize("mid", ["MAP-XA-APPDICT-1", "MAP-XA-ARCH-1", "MAP-XA-SAPM-1", "MAP-XA-SINF-1"])
def test_s1_22_dry_run_counts_add_up_to_rows_read(mid):
    r = report(mid)
    assert r["schema"] == "cmon.intake-report/1" and r["draft"] is True
    assert r["rows_read"] == r["rows_loaded"] + len(r["rows_refused"])
    assert r["checks"]["rows_add_up"] is True
    assert all(x["reasons"] for x in r["rows_refused"])
    assert len(r["records_preview"]) == min(20, r["rows_loaded"])
    for key in ("unlisted_values", "absent_fields", "outcomes", "defaults_used", "source_sha256"):
        assert key in r


def test_s1_22_report_lists_unmapped_values_and_absent_fields():
    r = report("MAP-XA-APPDICT-1")
    assert {"field": "criticality", "value": "Platinum", "count": 1, "rule": "UNKNOWN"} in r["unlisted_values"]
    assert {"field": "hostname", "if_absent": "VISIBLE", "count": 3} in r["absent_fields"]
    assert r["outcomes"]["REFUSE_ROW"] == 1


def test_s1_22_records_carry_provenance_mr3():
    r = report("MAP-XA-APPDICT-1")
    p = r["records_preview"][0]["provenance"]
    assert p["mapping_id"] == "MAP-XA-APPDICT-1" and p["version"] == 1
    assert p["source_document"] == "MB_AppCatalogue.xlsx" and p["source_document_version"] == "2026-12-01"
    assert p["row_ref"] == "Apps row 1" and p["sheet"] == "Apps"


# --- S1-23: the templates 4.1 and 4.2 worked examples ----------------------------------------------------------

def test_s1_23_application_dictionary_example_4_1():
    m, rows, _ = sample("MAP-XA-APPDICT-1")
    res = normalise(m, rows)
    mb = by_key(res, "application_id")["APP-XA-MB"]
    assert (mb["criticality"], mb["owner_team"], mb["name"]) == ("TIER1", "XA Mobile Support", "Mobile Banking (synthetic)")
    assert mb["oncall_ref"] == "oncall-xa-mob-rota" and mb["purpose"] == "Retail mobile payments"
    comps = by_key(res, "resource_id")
    roles = {k: (v["role"], v["category"]) for k, v in comps.items()}
    assert roles["mb-api-01"] == ("api_gateway", "middleware")
    assert roles["mb-auth-01"] == ("microservice", "application")
    assert roles["mb-db-01"] == ("database", "database")
    assert roles["mb-mq-01"] == ("message_queue", "middleware")
    assert roles["mb-vm-01"] == ("os_host", "server")
    assert roles["mb-lb-01"] == ("load_balancer", "network")
    assert comps["mb-db-01"]["ip_addresses"] == ["192.0.2.13", "192.0.2.14"]
    assert comps["mb-api-01"]["application_ids"] == "APP-XA-MB"
    assert comps["xa-tmp-01"]["application_ids"] is None  # VISIBLE: component unassigned


def test_s1_23_architecture_example_4_2():
    m, rows, _ = sample("MAP-XA-ARCH-1")
    edges = {(r["from"], r["to"], r["type"]): r["section"] for r in normalise(m, rows).records()}
    assert edges == {("mb-api-01", "mb-auth-01", "calls"): "§4.1", ("mb-auth-01", "mb-db-01", "stores_in"): "§4.2",
                     ("mb-auth-01", "mb-mq-01", "publishes_to"): "§4.4",
                     ("mb-auth-01", "mb-vm-01", "runs_on"): "§5.1",
                     ("mb-api-01", "mb-lb-01", "load_balanced_by"): "§5.2"}


# --- S1-24: unknown interaction type -> no edge, listed as MISSING with the section ----------------------------

def test_s1_24_unmapped_interaction_type_is_missing_with_section():
    r = report("MAP-XA-ARCH-1")
    saml = [e for e in r["missing_edges"] if e["provenance"]["section"] == "§4.3"]
    assert len(saml) == 1
    e = saml[0]
    assert e["evidence"] == "unmapped interaction type 'SAML redirect' (document v3.2 §4.3)"
    assert (e["status"], e["type"], e["used_by_rules"]) == ("MISSING", None, False)
    assert (e["from"], e["to"]) == ("mb-api-01", "mb-auth-01")
    m, rows, _ = sample("MAP-XA-ARCH-1")
    assert all(rec["type"] is not None for rec in normalise(m, rows).records())


def test_s1_24_edge_without_document_section_is_not_documented():
    r = report("MAP-XA-ARCH-1")
    e = [e for e in r["missing_edges"] if e["provenance"]["section"] is None]
    assert len(e) == 1 and "not DOCUMENTED" in e[0]["evidence"]


# --- S1-25 / MR-1: UNKNOWN criticality; missing key refused and named -------------------------------------------

def test_s1_25_unmapped_criticality_becomes_unknown():
    m, rows, _ = sample("MAP-XA-APPDICT-1")
    assert by_key(normalise(m, rows), "application_id")["APP-XA-RPT"]["criticality"] == "UNKNOWN"


def test_s1_25_row_missing_required_key_is_refused_and_field_named():
    r = report("MAP-XA-APPDICT-1")
    assert {"row_ref": "Apps row 3", "reasons": ["required field application_id is empty (source 'App Code')"],
            "codes": ["MISSING_REQUIRED"]} in r["rows_refused"]


def test_mr1_unaddressed_min_field_is_refused_at_load():
    doc = appdict_doc()
    doc["fields"] = [f for f in doc["fields"] if f["cmon_field"] != "resource_id"]
    with pytest.raises(MappingError, match="resource_id is a minimum field"):
        load_mapping(doc)
    doc = appdict_doc()
    doc["fields"][0]["source_field"] = None
    with pytest.raises(MappingError, match="MR-1"):
        load_mapping(doc)


def test_mr4_default_on_safety_field_is_refused():
    doc = json.loads((MAPS / "MAP-XA-SAPM-1.json").read_text(encoding="utf-8"))
    for name in ("alert_id", "timestamp", "severity", "resource_id"):
        d = copy.deepcopy(doc)
        next(f for f in d["fields"] if f["cmon_field"] == name)["default"] = "x"
        with pytest.raises(MappingError, match="MR-4"):
            load_mapping(d)


def test_mr5_severity_map_must_refuse_unlisted_values():
    doc = json.loads((MAPS / "MAP-XA-SINF-1.json").read_text(encoding="utf-8"))
    doc["value_maps"]["VM-SEV-INFRA"]["unlisted"] = "UNKNOWN"
    with pytest.raises(MappingError, match="MR-5"):
        load_mapping(doc)


def test_mr5_planted_unknown_severity_is_refused_and_named():
    r = report("MAP-XA-SINF-1")
    assert {"field": "severity", "value": "7", "count": 1, "rule": "REFUSE"} in r["unlisted_values"]
    assert any(x["reasons"] == ["severity '7' not in VM-SEV-INFRA"] for x in r["rows_refused"])


@pytest.mark.parametrize("change, match", [
    (lambda d: d["header"].update(country="X1"), "header.country"),
    (lambda d: d["header"].update(validated_by_role="analyst"), "three different roles"),
    (lambda d: d["fields"][0].update(transform="eval"), "not an allowed transform"),
    (lambda d: d["fields"][0].update(value_map_id="VM-NOPE"), "unknown value map"),
    (lambda d: d["fields"].append(dict(d["fields"][1])), "mapped twice"),
    (lambda d: d["header"].update(submitted_by_role="a.b@example.com"), "e-mail"),
])
def test_mapping_validation_names_the_field(change, match):
    doc = appdict_doc()
    change(doc)
    with pytest.raises(ReferenceDataError, match=match):
        load_mapping(doc)


# --- S1-26: a dry run is a draft proposal and writes nothing ---------------------------------------------------

def _tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(str(f.relative_to(root)).encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def test_s1_26_dry_run_changes_no_reference_file():
    before = (_tree_hash(default_reference_root()), _tree_hash(SAMPLES))
    for s in intake_samples("XA")["samples"]:
        m = load_mapping(s["mapping"])
        dry_run(m, s["rows"], "x")
    m, rows, _ = sample("MAP-XA-APPDICT-1")
    a, r2, _ = sample("MAP-XA-ARCH-1")
    draft_catalogue(normalise(m, rows), normalise(a, r2))
    assert (_tree_hash(default_reference_root()), _tree_hash(SAMPLES)) == before


def test_s1_26_draft_catalogue_loads_only_as_draft():
    m, rows, _ = sample("MAP-XA-APPDICT-1")
    a, r2, _ = sample("MAP-XA-ARCH-1")
    doc, notes = draft_catalogue(normalise(m, rows), normalise(a, r2))
    assert doc["approval"]["status"] == "DRAFT"
    with pytest.raises(ReferenceDataError, match="only APPROVED"):
        parse_catalogue(doc, "draft", "XA")
    cat = parse_catalogue(doc, "draft", "XA", allow_draft=True)
    assert len(cat.dependencies()) == 5
    assert [a.application_id for a in cat.applications()] == ["APP-XA-MB"]
    assert "APP-XA-RPT left out: criticality unknown" in notes  # never guessed
    assert cat.application("APP-XA-MB").oncall_ref == "oncall-xa-mob-rota"  # prefix declared in the mapping


def test_s1_26_draft_catalogue_never_rewrites_an_undeclared_oncall_value():
    m, rows, _ = sample("MAP-XA-APPDICT-1")
    doc = copy.deepcopy(m.doc)
    f = next(f for f in doc["fields"] if f["cmon_field"] == "oncall_ref")
    f["transform"], f["args"] = "lower", []
    draft, notes = draft_catalogue(normalise(load_mapping(doc), rows))
    assert draft["applications"] == []
    assert any(n.startswith("APP-XA-MB left out: oncall_ref 'xa-mob-rota' does not match") for n in notes)


# --- S1-27 / MR-6: country fixed per mapping -------------------------------------------------------------------

@pytest.mark.parametrize("mid", ["MAP-XA-APPDICT-1", "MAP-XA-SINF-1"])
def test_s1_27_row_from_another_country_is_refused(mid):
    r = report(mid)
    assert r["checks"]["cross_country_refused"] == 1 and r["checks"]["cross_country_rows"] == 0
    assert any("WRONG_COUNTRY" in x["codes"] for x in r["rows_refused"])
    assert all(p["record"]["country"] == "XA" for p in r["records_preview"])


def test_s1_27_country_default_must_be_the_mappings_country():
    doc = appdict_doc()
    next(f for f in doc["fields"] if f["cmon_field"] == "country")["default"] = "XB"
    with pytest.raises(MappingError, match="MR-6"):
        load_mapping(doc)


# --- S1-28 / MR-9: personal-data check; documentation IPs only ---------------------------------------------

def test_s1_28_personal_data_in_free_text_is_refused_without_echoing_it():
    r = report("MAP-XA-APPDICT-1")
    assert r["checks"]["personal_data_flags"] == 1
    assert "ops.lead" not in json.dumps(r["rows_refused"])
    assert not any("example.com" in json.dumps(p) for p in r["records_preview"])


_DOC_NETS = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]


def test_s1_28_samples_use_documentation_ips_only():
    found = 0
    for f in SAMPLES.rglob("*"):
        if f.is_file():
            for ip in re.findall(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])", f.read_text(encoding="utf-8")):
                found += 1
                assert any(ipaddress.ip_address(ip) in n for n in _DOC_NETS), (f.name, ip)
    assert found > 5


# --- MR-7: same input in any order gives identical records and report ------------------------------------------

@pytest.mark.parametrize("mid", ["MAP-XA-APPDICT-1", "MAP-XA-ARCH-1", "MAP-XA-SINF-1"])
def test_mr7_shuffled_rows_give_identical_result(mid):
    m, rows, name = sample(mid)
    shuffled = rows[:]
    random.Random(7).shuffle(shuffled)
    assert shuffled != rows
    assert normalise(m, rows).records() == normalise(m, shuffled).records()

    def strip(r):
        r = copy.deepcopy(r)
        for x in r["rows_refused"]:
            x.pop("row_ref")
        for p in r["records_preview"]:
            p["provenance"].pop("row_ref")
        return r
    assert strip(dry_run(m, rows, name)) == strip(dry_run(m, shuffled, name))


def test_duplicate_keys_refuse_every_copy():
    m, rows, _ = sample("MAP-XA-SAPM-1")
    r = dry_run(m, rows + [dict(rows[0])], "dup")
    dups = [x for x in r["rows_refused"] if "DUPLICATE_KEY" in x["codes"]]
    assert len(dups) == 2 and r["checks"]["rows_add_up"]


# --- Stretch: actual alerts from two tools (templates 4.7) -------------------------------------------------------

def test_alerts_two_tools_same_incident_normalised():
    sapm = by_key(normalise(*sample("MAP-XA-SAPM-1")[:2]), "alert_id")["SAPM-77120"]
    sinf = by_key(normalise(*sample("MAP-XA-SINF-1")[:2]), "alert_id")["SINF-40551"]
    a, b = alert_from_dict(intake.alert_dict(sapm)), alert_from_dict(intake.alert_dict(sinf))
    assert (a.timestamp.isoformat(), a.severity, a.category.value, a.attribute("tool_rule_id")) == \
        ("2025-12-30T02:10:00+00:00", Severity.MAJOR, "application", "apm-lat-3")
    assert (b.timestamp.isoformat(), b.severity, b.category.value, b.resource_id, b.state.value) == \
        ("2025-12-30T02:11:00+00:00", Severity.CRITICAL, "storage", "192.0.2.21", "PROBLEM")
    assert (b.timestamp - a.timestamp).total_seconds() == 60  # +03:00 local time converted to UTC


def test_alerts_inverted_scale_comes_from_the_value_map_only():
    m, rows, _ = sample("MAP-XA-SINF-1")
    doc = copy.deepcopy(m.doc)
    del doc["value_maps"]["VM-SEV-INFRA"]["values"]["1"]
    r = dry_run(load_mapping(doc), rows, "x")
    assert any(x["reasons"] == ["severity '1' not in VM-SEV-INFRA"] for x in r["rows_refused"])  # never read as INFO


def test_alerts_blank_node_uses_first_non_empty_and_is_listed():
    r = report("MAP-XA-SINF-1")
    assert r["fallbacks_used"] == [{"field": "resource_id", "used": "IP", "count": 1}]


def test_alerts_bad_timestamp_is_refused_not_guessed():
    m, rows, _ = sample("MAP-XA-SINF-1")
    bad = [dict(rows[0], Raised="2025-12-30 05:11")]
    r = dry_run(m, bad, "x")
    assert r["rows_refused"][0]["codes"] == ["BAD_VALUE"]


# --- Route helpers (contracts.md 3.4) ---------------------------------------------------------------------------

def test_dry_run_request_limits_and_errors():
    doc = json.loads((MAPS / "MAP-XA-ARCH-1.json").read_text(encoding="utf-8"))
    ok, rep = dry_run_request({"mapping": doc, "csv": "From,To,Interaction,Doc Section\na,b,JDBC,§1\n"}, "XA")
    assert ok == 200 and rep["rows_loaded"] == 1
    assert dry_run_request({"mapping": doc, "rows": [{}] * 10_001}, "XA")[0] == 413
    assert dry_run_request({"mapping": doc, "rows": []}, "XA", body_bytes=3 * 1024 * 1024)[0] == 413
    assert dry_run_request({"mapping": doc, "rows": []}, "XB")[0] == 400
    assert dry_run_request({"mapping": {"schema": "x"}, "rows": []}, "XA")[0] == 400
    assert dry_run_request({"mapping": doc}, "XA")[0] == 400


def test_intake_samples_lists_kb_sources_first():
    s = intake_samples("XA")
    assert s["schema"] == "cmon.intake-samples/1"
    kinds = [(x["mapping"]["header"]["source_kind"], x["stretch"]) for x in s["samples"]]
    assert kinds[:2] == [("application_dictionary", False), ("application_architecture", False)]
    assert all(stretch == (kind == "actual_alerts") for kind, stretch in kinds)
    assert intake_samples("XB")["samples"] == []


def test_cli_prints_dry_run(capsys):
    src = SAMPLES / "intake" / "XA" / "sources"
    intake.main([str(MAPS / "MAP-XA-ARCH-1.json"), str(src / "MB_Architecture.Interactions.csv")])
    assert json.loads(capsys.readouterr().out)["rows_read"] == 7
