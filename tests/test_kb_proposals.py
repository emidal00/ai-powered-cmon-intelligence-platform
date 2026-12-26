"""KB-D7: mapping proposals agree with their own review notes (kb-omar3).

Reference: docs/next-phase/kb/kb-expected-outcomes.md D1-D8 (Abd). The documents here are synthetic and generic
(no scenario names); their headers follow the reference documents.
"""
from __future__ import annotations

import pytest

from kb_fixtures import make_xlsx
from cmon.kb.ingest import Ocr, ingest
from cmon.kb.model import KnowledgeStore
from cmon.kb.model.extract import validate_mapping
from cmon.kb.model.pipeline import confirm_proposal, ingest_files, mapping_proposals, propose_mapping

NO_OCR = Ocr(enabled=False)

D1 = make_xlsx([
    {"name": "Applications", "rows": [
        ["application_id", "name", "country", "serves_countries", "criticality", "customer_facing", "owner_team",
         "business_service_id", "business_service"],
        ["APP-XA-PAY", "Payments", "XA", "", "TIER1", "Y", "XA Channels", "BS-PAY-XA", "Retail payments"],
        ["APP-XB-PAY", "Payments", "XB", "", "TIER1", "Y", "XB Channels", "BS-PAY-XB", "Retail payments"],
        ["APP-XA-CORE", "Core", "XA", "XA;XB", "TIER1", "N", "Regional Core Team", "", ""]]},
    {"name": "Components", "rows": [["application_id", "resource_id"], ["APP-XA-PAY", "xa-pay-gw01"],
                                    ["APP-XA-PAY", "xa-pay-api01"], ["APP-XB-PAY", "xb-pay-gw01"]]}])
D4 = ("resource_id,hostname,ip,country,data_center,ci_type,environment,owner_team,os_name,os_version,eol_date,status\n"
      "xa-pay-gw01,xa-pay-gw01.xa.example,192.0.2.21,XA,XA-DC1,middleware,PROD,XA Middleware Team,OS-A,9,"
      "2030-01-01,active\n"
      "xa-pay-api01,xa-pay-api01.xa.example,192.0.2.22,XA,XA-DC1,vm,PROD,XA Channels,OS-A,9,2030-01-01,active\n"
      ).encode()
D5 = make_xlsx([
    {"name": "Monitoring IDs", "rows": [["Tool", "monitored_name", "ip", "country", "maps_to"],
                                        ["ToolA", "xa-pay-gw01", "192.0.2.21", "XA", "xa-pay-gw01"],
                                        ["ToolA", "PAYAPI-PRD-1", "192.0.2.22", "XA", ""],
                                        ["ToolA", "xa-pay-api01", "192.0.2.22", "XA", "xa-pay-api01"]]},
    {"name": "Aliases", "rows": [["alias", "maps_to", "country"], ["PAY", "APP-XA-PAY", "XA"],
                                 ["PAY", "APP-XB-PAY", "XB"]]}])
D6 = ("type,id,name,country,oncall_ref,contact_name\n"
      "datacenter,XA-DC1,Primary DC,XA,,Contact A\ndatacenter,XA-DC2,Secondary DC,XA,,Contact B\n"
      "team,XA Channels,XA Channels,XA,oncall-xa-ch,Contact C\nteam,XB Channels,XB Channels,XB,oncall-xb-ch,"
      "Contact D\n").encode()
D7 = ("application_id,name,country,criticality,customer_facing,owner_team,component_ids,vendor_version\n"
      'APP-XC-HR,Payroll,XC,TIER2,N,XC HR Systems,"xc-hr-web01;xc-hr-app01;xc-hr-db01",4.1\n').encode()
ASSETS = ("asset,type,ip,country,owner_team,eol\n"
          "qn-ft-ingest01,ingest server,203.0.113.71,QN,FT-OPS,2030-01-31\n"
          "qn-ft-bus01,message bus node,203.0.113.72,QN,FT-OPS,2030-01-31\n"
          "qn-ft-tsdb01,time-series database,203.0.113.75,,FT-DATA,2030-01-31\n").encode()


def proposals(data, name):
    r = ingest(data, name, ocr=NO_OCR)
    blocks = {b["block_id"]: b for b in r["blocks"]}
    return {str(t["locator"].get("sheet", "table")): (t, propose_mapping(t, blocks[t["block_id"]]))
            for t in r["suggestion"]["tables"]}


def cols(p):
    return p["mapping"]["columns"]


ALL = [(D1, "d1.xlsx"), (D4, "d4.csv"), (D5, "d5.xlsx"), (D6, "d6.csv"), (D7, "d7.csv"), (ASSETS, "assets.csv")]


@pytest.mark.parametrize("data,name", ALL)
def test_d7_a_high_or_medium_column_is_never_skipped_without_a_reason(data, name):
    for table, p in proposals(data, name).values():
        mappings = [p["mapping"]] if p["mapping"] else [v["mapping"] for v in p.get("split_by_type", {}).values()]
        assert mappings, f"{name}: no proposal for {p['locator']}"
        for m in mappings:
            validate_mapping(m)                                     # every proposal is a valid store mapping
        reasons = {r["column"] for r in p["needs_review"] if r.get("used_in")}
        for c in table["columns"]:
            if c["confidence"] in ("HIGH", "MEDIUM") and not c.get("not_extracted"):
                for m in mappings:
                    col = next(n for n in m["columns"] if n == c["header"] or n == c["header"].lower())
                    if c["header"] in reasons or (p.get("split_by_type") and c["field"] == "ci_type"):
                        continue
                    assert m["columns"][col] != "skip", (name, c["header"], c["field"])


def test_d7_d1_applications_keep_name_business_service_and_serves_countries():
    t, p = proposals(D1, "d1.xlsx")["Applications"]
    assert p["mapping"]["entity_type"] == "application"
    assert cols(p)["name"] == "name"
    assert cols(p)["business_service_id"] == "rel:supports:business_service"
    assert cols(p)["serves_countries"] == "attr:serves_countries"
    assert cols(p)["business_service"] == "attr:business_service"
    assert p["needs_review"] == []


def test_d7_d1_components_are_part_of_their_application():
    _, p = proposals(D1, "d1.xlsx")["Components"]
    assert p["mapping"] == {"entity_type": "application",
                            "columns": {"application_id": "id", "resource_id": "rev:part_of:ci"}}
    _, p7 = proposals(D7, "d7.csv")["table"]
    assert cols(p7)["component_ids"] == "rev:part_of:ci" and cols(p7)["vendor_version"] == "out_of_scope"


def test_d7_d4_owner_team_maps_to_owned_by_team():
    # D4 ruling (coordinator, 2026-12-26): ownership is an owned_by relationship to the team; the store also keeps
    # the owner_team attribute (test_kb_model: owner team gives both facts and the catalogue compiles).
    _, p = proposals(D4, "d4.csv")["table"]
    assert cols(p)["owner_team"] == "rel:owned_by:team"
    assert {cols(p)[c] for c in ("os_name", "os_version", "eol_date")} == {"out_of_scope"}


def test_d7_d5_monitoring_ids_give_monitored_as_with_the_tool_from_the_tool_column():
    _, p = proposals(D5, "d5.xlsx")["Monitoring IDs"]
    assert p["mapping"]["entity_type"] == "ci"
    assert cols(p)["maps_to"] == "id" and cols(p)["monitored_name"] == "monitored_as:ToolA"
    assert cols(p)["Tool"] == "skip"
    note = next(r for r in p["needs_review"] if r["column"] == "Tool")
    assert note["used_in"] == "monitored_as:ToolA"


def test_d7_d5_several_tools_in_one_column_need_review_not_a_guess():
    data = make_xlsx([{"name": "M", "rows": [["Tool", "monitored_name", "maps_to"], ["ToolA", "x-01", "x-01"],
                                             ["ToolB", "y-01", "y-01"]]}])
    _, p = proposals(data, "m.xlsx")["M"]
    assert cols(p)["monitored_name"] == "skip"
    assert any("2 tools" in (r.get("note") or "") for r in p["needs_review"])


def test_d7_d5_alias_sheet_names_its_entity():
    _, p = proposals(D5, "d5.xlsx")["Aliases"]
    assert p["mapping"] == {"entity_type": "application",
                            "columns": {"alias": "alias", "maps_to": "id", "country": "country"}}
    # D5 ruling: every target is an application code, so the type is certain (HIGH, nothing to review)
    assert not any("confirm the entity type" in r.get("note", "") for r in p["needs_review"])
    assert p["column_confidence"]["maps_to"]["confidence"] == "HIGH"
    mixed = make_xlsx([{"name": "Aliases", "rows": [["alias", "maps_to", "country"], ["PAY", "APP-XA-PAY", "XA"],
                                                    ["GW", "xa-pay-gw01", "XA"]]}])
    _, q = proposals(mixed, "mixed.xlsx")["Aliases"]  # variant: mixed targets: the type is asked
    assert any("confirm the entity type" in r.get("note", "") for r in q["needs_review"])


def test_d7_d6_mixed_types_get_one_proposal_per_entity_type():
    _, p = proposals(D6, "d6.csv")["table"]
    assert p["mapping"] is None
    split = p["split_by_type"]
    assert sorted(split) == ["location:datacenter", "team"]
    assert split["location:datacenter"]["rows"] == 2 and split["team"]["rows"] == 2
    loc = split["location:datacenter"]["mapping"]
    assert loc["entity_type"] == "location" and loc["columns"]["type"] == "subtype"
    assert loc["columns"]["id"] == "id" and loc["columns"]["name"] == "name"
    assert loc["columns"]["contact_name"] == "out_of_scope"                 # personal data (P-6)
    assert split["team"]["mapping"]["columns"]["oncall_ref"] == "attr:oncall_ref"
    assert "2 entity types" in p["needs_review"][0]["note"]


def test_d7_asset_csv_gets_a_proposal_with_free_text_types_kept_as_an_attribute():
    t, p = proposals(ASSETS, "assets.csv")["table"]
    assert {c["header"]: c["field"] for c in t["columns"]}["asset"] == "hostname"
    assert cols(p) == {"asset": "id", "type": "attr:ci_type", "ip": "attr:ip_address", "country": "country",
                       "owner_team": "rel:owned_by:team", "eol": "out_of_scope"}


@pytest.mark.parametrize("values,want", [(["API gateway", "Application server"], "attr:ci_type"),
                                         (["server", "database", "vm"], "subtype")])
def test_d7_role_or_type_is_a_subtype_only_when_every_value_is_a_ci_type(values, want):
    body = "hostname,Role,ip\n" + "".join(f"h-{i:02d},{v},192.0.2.{i + 1}\n" for i, v in enumerate(values))
    _, p = proposals(body.encode(), "r.csv")["table"]
    assert cols(p)["Role"] == want


def test_d7_end_to_end_part_of_supports_names_and_monitored_as_reach_the_store():
    s = KnowledgeStore()
    s.add_user("Ana Editor", ["kb_editor"], ["XA"])
    out = ingest_files(s, [("d1.xlsx", D1, None), ("d5.xlsx", D5, None)], "Ana Editor", ["XA"], ocr=NO_OCR)
    for d in out["documents"]:
        for p in mapping_proposals(s, d["document_id"]):
            if p["mapping"]:
                confirm_proposal(s, d["document_id"], p["block_id"], "Ana Editor", "XA")
    s.process("XA", [d["document_id"] for d in out["documents"]], "Ana Editor", reprocess=True)
    facts = [tuple(r) for r in s.db.execute("SELECT predicate, value FROM facts")]
    preds = {p for p, _ in facts}
    assert {"part_of", "supports", "monitored_as", "name", "serves_countries"} <= preds, preds
    assert ("name", '"Payments"') in facts                                # values are stored as JSON
    mon = s.db.execute("SELECT evidence_class FROM facts WHERE predicate = 'monitored_as'").fetchall()
    # AP-5 (supersedes I-6 here): a resource ID equal to the CI identifier is DOCUMENTED; the unmapped row
    # (PAYAPI-PRD-1, no maps_to) makes no link at all: it is a held monitoring candidate
    assert mon and {r[0] for r in mon} == {"DOCUMENTED"}
