"""More KB sources through the mapping intake (Sprint 2, Dev-2): Defined Alerts (templates 4.4), Infrastructure
Assets with versions and EOL (4.5, MR-8) and Infrastructure Location Mapping (4.6), feeding kb_view as additive
fields and gaps. Synthetic data only; dry runs only."""

import copy
import json
import random
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from cmon import intake
from cmon.intake import MappingError, dry_run, load_mapping, load_sample, normalise
from cmon.kb import build_enrichment, kb_view, sample_enrichment
from cmon.reference import default_reference_root, load_reference_dir

AS_OF = date(2026, 3, 10)
ALERTING = ["bk-stor-02", "mb-app-mobile", "mb-db-01", "mb-dbhost-01", "mb-gw-01", "mb-net-sw01", "mb-stor-01",
            "mb-svc-accounts", "mb-svc-payments", "rp-batch-07", "xa-lab-srv99"]


@pytest.fixture(scope="module")
def xa():
    return load_reference_dir(default_reference_root())["XA"]


def records(mid, phase="P1"):
    m, rows, _ = load_sample("XA", mid)
    return {r.get("tool_rule_id") or r.get("inventory_id") or r.get("resource_id"): r
            for r in normalise(m, rows, phase=phase).records()}


def view(xa, enrichment=None, resources=ALERTING):
    return kb_view(xa, alert_resources=resources,
                   enrichment=enrichment if enrichment is not None else
                   sample_enrichment("XA", AS_OF, lifecycle_preview=True))  # explicit P4 preview in these tests


def comp(v, rid):
    return next(c for c in v["components"] if c["resource_id"] == rid)


# --- Defined Alerts (templates 4.4) ------------------------------------------------------------------------------

def test_defined_alerts_worked_example_da_xa_04():
    r = records("MAP-XA-DEFALERTS-1")["disk-web-03"]
    assert r["threshold"] == {"operator": "gt", "value": "95", "duration_minutes": 5}
    assert (r["severity"], r["enabled"], r["target"], r["owner_team"]) == \
        ("MINOR", True, "xamiweb03.xa.example", "XA Monitoring")


def test_defined_alerts_parse_threshold_declared_patterns_only():
    recs = records("MAP-XA-DEFALERTS-1")
    assert recs["dbhost-cpu-01"]["threshold"] == {"operator": "ge", "value": "95", "duration_minutes": 10}
    assert recs["app-crash-01"]["threshold"] is None  # "rises sharply": no declared pattern, never guessed
    rep = dry_run(*load_sample("XA", "MAP-XA-DEFALERTS-1"))
    assert {"field": "threshold", "if_absent": "MISSING_KNOWLEDGE", "count": 2} in rep["absent_fields"]


def test_defined_alerts_parse_threshold_second_declared_pattern():
    m, rows, _ = load_sample("XA", "MAP-XA-DEFALERTS-1")
    doc = copy.deepcopy(m.doc)
    next(f for f in doc["fields"] if f["cmon_field"] == "threshold")["args"].append("{op} {value}")
    rows = [dict(rows[0], Condition="< 10")]
    assert normalise(load_mapping(doc), rows).records()[0]["threshold"] == \
        {"operator": "lt", "value": "10", "duration_minutes": None}


def test_defined_alerts_orphan_kept_unknown_priority_refused_foreign_refused():
    rep = dry_run(*load_sample("XA", "MAP-XA-DEFALERTS-1"))
    assert rep["rows_read"] == 16 and rep["rows_loaded"] == 14 and rep["checks"]["rows_add_up"]
    assert records("MAP-XA-DEFALERTS-1")["ping-legacy-02"]["target"] is None  # MC-9 orphan: listed, never dropped
    reasons = [x["reasons"] for x in rep["rows_refused"]]
    assert ["severity 'P9' not in VM-PRIO"] in reasons
    assert rep["checks"]["cross_country_refused"] == 1


def test_defined_alerts_minimum_fields_mr1():
    m, _, _ = load_sample("XA", "MAP-XA-DEFALERTS-1")
    doc = copy.deepcopy(m.doc)
    doc["fields"] = [f for f in doc["fields"] if f["cmon_field"] != "enabled"]
    with pytest.raises(MappingError, match="enabled is a minimum field"):
        load_mapping(doc)


# --- Infrastructure Assets, versions and EOL (templates 4.5, MR-8) ----------------------------------------------

def test_inventory_mr8_p1_output_unchanged_with_p4_columns_present_or_absent():
    m, rows, name = load_sample("XA", "MAP-XA-INV-1")
    stripped = [{k: v for k, v in r.items() if k not in ("OS", "OS Version", "EOS Date")} for r in rows]
    with_p4, without = dry_run(m, rows, name), dry_run(m, stripped, name)
    for rep in (with_p4, without):
        rep.pop("source_sha256")
    assert with_p4 == without
    assert with_p4["phase"] == "P1" and with_p4["phase_ignored_fields"] == ["eol_date", "product", "version"]
    assert "version" not in with_p4["records_preview"][0]["record"]


def test_inventory_p4_reads_version_and_eol():
    recs = records("MAP-XA-INV-1", phase="P4")
    assert (recs["CI-1002"]["product"], recs["CI-1002"]["version"], recs["CI-1002"]["eol_date"]) == \
        ("SynthDB", "12.1", "2025-12-31T00:00:00Z")
    assert recs["CI-1004"]["eol_date"] == "UNKNOWN"
    rep = dry_run(*load_sample("XA", "MAP-XA-INV-1"), phase="P4")
    assert rep["phase_ignored_fields"] == [] and rep["rows_loaded"] == 7
    assert any(x["reasons"] == ["required field hostname is empty (source 'CI Name')"] for x in rep["rows_refused"])


def test_inventory_phase_is_validated():
    m, rows, _ = load_sample("XA", "MAP-XA-INV-1")
    with pytest.raises(ValueError):
        normalise(m, rows, phase="P9")
    doc = copy.deepcopy(m.doc)
    doc["fields"][0]["phase"] = "P7"
    with pytest.raises(MappingError, match="phase"):
        load_mapping(doc)


# --- Infrastructure Location Mapping (templates 4.6) ------------------------------------------------------------

def test_location_mapping_hosting_roles_and_refusals():
    recs = records("MAP-XA-LOC-1")
    assert recs["rp-batch-07"]["platform_type"] == "power_host" and recs["mb-dbhost-01"]["platform_type"] == "hci_node"
    assert recs["mb-gw-01"]["platform_type"] == "other" and recs["mb-gw-01"]["cluster"] == "UNKNOWN"
    rep = dry_run(*load_sample("XA", "MAP-XA-LOC-1"))
    assert {"field": "platform_type", "value": "BLADE CHASSIS", "count": 1, "rule": "OTHER"} in rep["unlisted_values"]
    assert rep["rows_loaded"] == 6 and rep["checks"]["cross_country_refused"] == 1


# --- KB view: asset, version, EOL and location per component, with provenance ------------------------------------

def test_kb_component_shows_asset_lifecycle_location_with_provenance(xa):
    db = comp(view(xa), "mb-dbhost-01")
    assert db["asset"]["inventory_id"] == "CI-1001" and db["asset"]["environment"] == "production"
    assert (db["lifecycle"]["product"], db["lifecycle"]["version"], db["lifecycle"]["eol_date"],
            db["lifecycle"]["state"]) == ("SynthOS", "7.9", "2026-06-30", "EOL_NEAR")
    assert db["lifecycle"]["used_by_rules"] is False
    assert (db["location"]["platform_id"], db["location"]["cluster"], db["location"]["site"]) == \
        ("xa-hci-c1-n03", "xa-hci-c1", "XA-DC1")
    assert db["defined_alert_rules"] == ["dbhost-cpu-01", "dbhost-mem-01", "swap-nodur-01"]
    for part in ("asset", "lifecycle", "location"):
        p = db[part]["provenance"]
        assert p["source"] == "intake" and p["status"] == "DRAFT" and p["row_ref"] and p["document_version"]
    assert db["asset"]["provenance"]["ref"] == "MAP-XA-INV-1 v1"
    assert db["location"]["provenance"]["ref"] == "MAP-XA-LOC-1 v1"


def test_kb_fqdn_first_label_matches_component(xa):
    gw = comp(view(xa), "mb-gw-01")
    assert gw["asset"]["hostname"] == "mb-gw-01.xa.example" and gw["asset"]["match"] == "fqdn first label"


def test_kb_gaps_no_asset_eol_and_no_defined_alert(xa):
    v = view(xa)
    by = {}
    for g in v["gaps"]:
        by.setdefault(g["code"], []).append(g["subject"])
    assert by["COMPONENT_NO_ASSET"] == ["bk-stor-02", "mb-app-mobile", "mb-svc-accounts", "mb-svc-auth",
                                        "mb-svc-payments"]
    assert by["LIFECYCLE_EOL_PASSED"] == ["mb-db-01"] and by["LIFECYCLE_EOL_NEAR"] == ["mb-dbhost-01"]
    assert by["LIFECYCLE_UNKNOWN"] == ["mb-stor-01"]
    assert by["ALERTING_RESOURCE_NO_DEFINED_ALERT"] == ["bk-stor-02", "mb-svc-accounts", "mb-svc-payments",
                                                        "rp-batch-07", "xa-lab-srv99"]
    assert by["DEFINED_ALERT_ORPHAN"] == ["disk-web-03", "ping-legacy-02"]
    c = v["counts"]
    assert (c["assets"], c["no_asset"], c["eol_passed"], c["eol_near"], c["lifecycle_unknown"], c["located"],
            c["alerting_no_defined_alert"], c["defined_alert_orphans"]) == (6, 5, 1, 1, 1, 6, 5, 2)
    assert v["enrichment"]["assets_not_in_catalogue"] == [{"inventory_id": "CI-1007", "hostname": "xa-old-srv01"}]


def test_kb_unknown_lifecycle_is_never_supported(xa):
    stor = comp(view(xa), "mb-stor-01")["lifecycle"]
    assert stor["state"] == "UNKNOWN" and stor["label"] == "UNKNOWN" and "never read as supported" in stor["text"]


def test_kb_lifecycle_before_p4_is_unknown(xa):
    m, rows, _ = load_sample("XA", "MAP-XA-INV-1")
    enr = build_enrichment("XA", AS_OF, inventory=normalise(m, rows))  # phase P1
    v = view(xa, enr)
    assert {c["lifecycle"]["state"] for c in v["components"] if c["lifecycle"]} == {"UNKNOWN"}
    assert v["counts"]["eol_passed"] == 0


def test_kb_change_the_as_of_and_the_eol_answer_changes(xa):
    early = view(xa, sample_enrichment("XA", date(2025, 8, 1), lifecycle_preview=True))
    assert comp(early, "mb-db-01")["lifecycle"]["state"] == "EOL_NEAR"
    assert comp(early, "mb-dbhost-01")["lifecycle"]["state"] == "IN_SUPPORT"
    late = view(xa, sample_enrichment("XA", datetime(2027, 1, 1, tzinfo=timezone.utc), lifecycle_preview=True))
    assert comp(late, "mb-net-sw01")["lifecycle"]["state"] == "EOL_NEAR"


def test_kb_without_enrichment_is_unchanged(xa):
    plain = kb_view(xa, alert_resources=ALERTING)
    assert "enrichment" not in plain and "asset" not in plain["components"][0]
    assert set(plain["counts"]) == {"applications", "components", "documented", "inferred", "missing", "gaps"}
    enriched = view(xa)
    assert enriched["edges"] == plain["edges"]  # enrichment adds no edge and changes no status


def test_kb_enrichment_is_country_scoped(xa):
    m, rows, _ = load_sample("XA", "MAP-XA-INV-1")
    with pytest.raises(ValueError, match="belongs to XA"):
        build_enrichment("XB", AS_OF, inventory=normalise(m, rows))
    with pytest.raises(ValueError, match="not inventory"):
        build_enrichment("XA", AS_OF, inventory=normalise(*load_sample("XA", "MAP-XA-LOC-1")[:2]))
    xb = load_reference_dir(default_reference_root())["XB"]
    with pytest.raises(ValueError, match="enrichment for XA"):
        kb_view(xb, enrichment=sample_enrichment("XA", AS_OF))
    assert sample_enrichment("XB", AS_OF) is None


def test_kb_enrichment_is_deterministic_under_shuffled_sources(xa):
    found = {}
    for key, mid in (("inventory", "MAP-XA-INV-1"), ("location", "MAP-XA-LOC-1"),
                     ("defined_alerts", "MAP-XA-DEFALERTS-1")):
        m, rows, _ = load_sample("XA", mid)
        random.Random(3).shuffle(rows)
        found[key] = normalise(m, rows, phase="P4" if key == "inventory" else "P1")
    shuffled = view(xa, build_enrichment("XA", AS_OF, **found), resources=list(reversed(ALERTING)))
    base = view(xa)
    for v in (shuffled, base):
        for c in v["components"]:
            for part in ("asset", "lifecycle", "location"):
                if c.get(part):
                    c[part]["provenance"].pop("row_ref")
    assert json.dumps(shuffled, sort_keys=True) == json.dumps(base, sort_keys=True)


def test_sample_enrichment_default_is_p1_so_lifecycle_is_unknown(xa):
    """Owner decision 3 and MR-8: no EOL before P4 unless the P4 preview is asked for explicitly."""
    enr = sample_enrichment("XA", AS_OF)
    assert {s["kind"]: s["phase"] for s in enr["sources"]}["inventory"] == "P1"
    v = kb_view(xa, alert_resources=ALERTING, enrichment=enr)
    states = {c["lifecycle"]["state"] for c in v["components"] if c["lifecycle"]}
    assert states == {"UNKNOWN"} and v["counts"]["eol_passed"] == v["counts"]["eol_near"] == 0
    assert all(c["lifecycle"]["version"] is None for c in v["components"] if c["lifecycle"])
    assert not [g for g in v["gaps"] if g["code"] in ("LIFECYCLE_EOL_PASSED", "LIFECYCLE_EOL_NEAR")]


def test_ambiguous_asset_attaches_nothing(xa):
    m, rows, _ = load_sample("XA", "MAP-XA-INV-1")
    rows = rows + [dict(rows[0], **{"CI ID": "CI-2001", "CI Name": "mb-dbhost-01.xa.example"})]
    v = view(xa, build_enrichment("XA", AS_OF, inventory=normalise(m, rows, phase="P4")))
    db = comp(v, "mb-dbhost-01")
    assert db["asset"] is None and db["lifecycle"] is None
    assert any(g["code"] == "ASSET_AMBIGUOUS" and g["subject"] == "mb-dbhost-01" for g in v["gaps"])
