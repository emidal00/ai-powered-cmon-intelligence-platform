"""Nour's store-side defects KB-D3, D4, D5, D8, D9 and coordinator items D4 (owner_team), D5 row 2, D6 (split).

Each test has a variant that should change the answer. Synthetic data only.
"""
from __future__ import annotations

import json
import time

import pytest

from cmon.kb.model import active_kb
from cmon.kb.model.extract import _personal, FREE, IDENTIFIER, VALUE
from cmon.kb.model.sentences import other_claims, statements

from test_kb_auto import INV, store, up, ci_names, active_set
from test_kb_model import INV_COLS, INV_MAP, make_store, table, upload


def facts_of(s, name):
    eid = next(r[0] for r in s.db.execute("SELECT entity_id FROM entities WHERE primary_id = ?", (name,)))
    return s.facts([r[0] for r in s.db.execute("SELECT fact_id FROM facts WHERE subject = ?", (eid,))])


# --- KB-D3: an invalid value flags only its cell; an unknown subtype is kept for review ------------------------------
def test_d3_unknown_subtype_keeps_row_and_is_kept_as_declared_type_for_review():
    s = make_store()
    s.confirm_mapping(INV_COLS, INV_MAP, "Ana Editor", "XA")
    rows = [["xa-qb01", "quantum_box", "XA", "XA-DC1", "active", "XA Ops Team", "", "", "", ""],
            ["xa-app07", "server", "XA", "XA-DC1", "active", "XA Ops Team", "", "", "", ""]]
    d = upload(s, "inv.xlsx", [table("t1", INV_COLS, rows)])
    s.process("XA", [d], "Ana Editor")
    qb = facts_of(s, "xa-qb01")
    assert any(f["predicate"] == "owner_team" and f["value"] == "XA Ops Team" for f in qb)  # the row is kept
    dt = [f for f in qb if f["predicate"] == "declared_type"]
    assert dt and dt[0]["value"] == "quantum_box" and "UNKNOWN_SUBTYPE" in dt[0]["review_flags"]
    assert not any(f["predicate"] == "declared_type" for f in facts_of(s, "xa-app07"))  # variant: a known subtype


def test_d3_unknown_subtype_is_never_auto_activated():
    s = store()
    inv = INV.replace(b"db_instance", b"quantum_box")
    up(s, [("inventory.csv", inv, None)])
    assert not any(p == "declared_type" for _, p, _, _ in active_set(s))
    assert "xa-db01" in ci_names(s)  # the rest of the row is active


# --- KB-D5: personal data only in free text and person/contact fields --------------------------------------------
@pytest.mark.parametrize("value,kind,flagged", [
    ("qz-perf-000000", IDENTIFIER, False), ("srv-1234567", IDENTIFIER, False), ("192.0.2.10", VALUE, False),
    ("2026-12-26", VALUE, False), ("call 0791234567 for help", FREE, True), ("ana@example.invalid", VALUE, True),
    ("+962 79 123 4567", FREE, True), ("ticket 1234567 raised", FREE, True), ("ticket 12345 raised", FREE, False)])
def test_d5_personal_data_rule_is_limited_to_free_text_contacts_and_patterns(value, kind, flagged):
    assert bool(_personal(value, kind)) is flagged


# --- KB-D9: prose relations ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("xa-db01 fails over to xa-db02.", ("xa-db02", "failover_of", "xa-db01")),
    ("xa-db02 is the standby for xa-db01.", ("xa-db02", "failover_of", "xa-db01")),
    ("xa-api01 runs in XA-DC1.", ("xa-api01", "located_in", "XA-DC1")),
    ("xa-app01 is hosted at site XA-DC2.", ("xa-app01", "located_in", "XA-DC2")),
    ("xa-app01 calls xa-mq01 over TCP 1414.", ("xa-app01", "communicates_with", "xa-mq01")),
])
def test_d9_prose_relation_phrases(text, expected):
    st, _ = statements(text)
    assert expected in [(x.subject, x.predicate, x.object) for x in st]


def test_d9_port_is_carried_on_communicates_with_and_negation_creates_nothing():
    st, _ = statements("xa-app01 calls xa-mq01 over TCP 1414.")
    cw = [x for x in st if x.predicate == "communicates_with"]
    assert cw and dict(cw[0].attributes)["port"] == "1414/tcp"
    st, notes = statements("xa-app01 does not depend on xa-mq01 over TCP 1414.")
    assert st == [] and notes


def test_d9_owned_by_team_and_external_system():
    own = other_claims("xa-app01 is supported by team XA Ops.")
    assert {(c["predicate"], (c.get("object") or {}).get("id"), c.get("value")) for c in own} == {
        ("owned_by", "XA Ops", None), ("owner_team", None, "XA Ops")}
    ext = other_claims("xa-app01 depends on external system Card Network.")
    assert ("xa-app01", "depends_on", "Card Network") in [(c["subject"]["id"], c["predicate"],
                                                         (c.get("object") or {}).get("id")) for c in ext]
    assert other_claims("xa-app01 is not owned by XA Ops.") == []  # variant: negated


# --- D4 (coordinator 1): owner_team is the attribute and the owned_by relationship ----------------------------------
def test_d4_owner_team_column_gives_owned_by_team_and_reference_owner():
    s = store()
    up(s, [("apps.csv", b"application_id,name,country,criticality,customer_facing,owner_team,oncall_ref\n"
                        b"APP-XA-PAY,Payments,XA,TIER1,yes,XA Payments Team,oncall-xa-pay\n", None)])
    rels = active_set(s)
    assert ("APP-XA-PAY", "owned_by", "XA Payments Team", "DOCUMENTED") in rels
    assert any(p == "owner_team" for a, p, _, _ in rels if a == "APP-XA-PAY")
    app = active_kb(s, "XA").reference().catalogue.applications()[0]
    assert app.owner_team == "XA Payments Team"


# --- D5 row 2: a monitoring row with no maps_to is a held candidate, never merged -----------------------------------
def test_d5_monitoring_row_without_target_is_held_and_asked_when_its_ip_matches():
    s = store()
    up(s, [("inventory.csv", INV, None)])
    mon = b"tool,monitored_name,ip,country,maps_to\nSynthMon,XADB-PRD-1,192.0.2.11,XA,\n"
    up(s, [("monitoring.csv", mon, None)])
    q = [c for c in s.clarifications("XA") if c["kind"] == "SAME_COMPONENT"]
    assert len(q) == 1 and "xa-db01" in q[0]["question"]  # QT-4: same component? (IP 192.0.2.11)
    assert not any(p == "monitored_as" for _, p, _, _ in active_set(s))
    # variant: an unknown IP is listed, not asked
    s2 = store()
    up(s2, [("inventory.csv", INV, None)])
    up(s2, [("monitoring.csv", mon.replace(b"192.0.2.11", b"192.0.2.250"), None)])
    assert not [c for c in s2.clarifications("XA") if c["kind"] == "SAME_COMPONENT"]


# --- D6: a mixed-type table is split by type and every type extracts under its own mapping -------------------------
def test_d6_mixed_type_table_is_split_by_type():
    s = store()
    org = (b"type,id,name,country,oncall_ref\n"
           b"datacenter,XA-DC1,XA Main DC,XA,oncall-xa-dc\n"
           b"team,XA Ops Team,XA Ops Team,XA,oncall-xa-ops\n")
    out = up(s, [("org.csv", org, None)])
    p = out["documents"][0]["mapping_proposals"][0]
    assert p["split_by_type"] and p["split_column"] == "type"
    assert out["auto"]["mappings"][out["documents"][0]["document_id"]][0]["mapping"] == "confirmed"
    active = active_set(s)
    assert ("XA-DC1", "is_a", '"datacenter"', "DOCUMENTED") in active  # each row under its own type's mapping
    assert ("XA Ops Team", "is_a", '"team"', "DOCUMENTED") in active


# --- KB-D8: questions follow QT-1..QT-5 and P-8 ------------------------------------------------------------------
def test_d8_generic_type_against_a_specific_type_is_not_a_conflict():
    from cmon.kb.model.quality import _is_generic
    assert _is_generic("ci", {"ci", "vm"}) and _is_generic("server", {"server", "vm"})
    assert not _is_generic("db_instance", {"db_instance", "middleware"})  # variant: two specific types conflict


def test_d8_reference_answered_by_another_document_is_not_asked():
    s = store()
    up(s, [("notes.txt", b"Flows\n\nxa-app01 depends on xa-db01.\n", None)])
    assert any(c["kind"] == "UNRESOLVED_REFERENCE" for c in s.clarifications("XA")) or not s.clarifications("XA")
    up(s, [("inventory.csv", INV, None)])  # the inventory answers it (P-8)
    assert not [c for c in s.clarifications("XA") if c["kind"] == "UNRESOLVED_REFERENCE" and
                "xa-db01" in c["question"]]


# --- KB-D4: performance stays near-linear -------------------------------------------------------------------------
def _inv(n):
    rows = ["hostname,ip,country,data_center,ci_type,environment,owner_team"]
    rows += [f"qz-perf-{i:06d},192.0.2.{i % 250 + 1},XA,XA-DC1,server,production,XA Ops Team" for i in range(n)]
    return ("\n".join(rows) + "\n").encode()


def test_d4_processing_time_grows_near_linearly():
    def run(n):
        s = store()
        t = time.perf_counter()
        up(s, [(f"inv{n}.csv", _inv(n), None)])
        return time.perf_counter() - t, s
    t1, _ = run(250)
    t4, s = run(1000)
    assert len(ci_names(s)) == 1000
    assert t4 < max(8 * t1, 1.0)  # 4x the rows within 8x the time (quadratic would be 16x)


# --- AA-2a rulings: "runs on" / "runs in"; a coordinated sentence is several statements -----------------------------
def test_aa2a_runs_on_a_host_is_hosted_on_and_runs_in_a_site_is_located_in():
    assert [(x.predicate, x.object) for x in statements("xa-app01 runs on xa-host01.")[0]] == [("hosted_on", "xa-host01")]
    assert [(x.predicate, x.object) for x in statements("xa-app01 runs in XA-DC1.")[0]] == [("located_in", "XA-DC1")]


def test_aa2a_coordinated_sentence_is_two_statements_each_qualifying_on_its_own():
    s = store()
    up(s, [("inventory.csv", INV, None)])
    up(s, [("notes.txt", b"Flows\n\nxa-app01 calls xa-db01 and xa-mq07.\n", None)])
    calls = {(a, b) for a, p, b, _ in active_set(s) if p == "calls"}
    assert calls == {("xa-app01", "xa-db01")}  # xa-mq07 is known only from this sentence: held (AA-1.5)
    assert any("xa-app01 calls xa-db01 and xa-mq07." in i["statements"] for i in s.confirmation_items("XA"))


# --- dependency-table Type column (coordinator, Q4/Q5) -----------------------------------------------------------
def test_dependency_table_type_column_is_the_dependency_type_and_an_unknown_value_is_asked_on_its_cell():
    s = store()
    up(s, [("inventory.csv", INV, None)])
    dep = (b"source,target,type,port\n"
           b"xa-app01,xa-db01,stores_in,1521\n"
           b"xa-db01,xa-app01,teleports_to,\n")
    out = up(s, [("deps.csv", dep, None)])
    p = out["documents"][0]["mapping_proposals"][0]
    assert p["mapping"]["columns"]["type"] == "reltype" and p["column_confidence"]["type"]["confidence"] == "HIGH"
    rels = {(a, pr, b) for a, pr, b, _ in active_set(s) if a in ("xa-app01", "xa-db01") and pr != "is_a"}
    assert ("xa-app01", "stores_in", "xa-db01") in rels  # the clear row auto-activates
    assert not any(a == "xa-db01" and b == "xa-app01" for a, _, b in rels)  # the unknown type holds only its edge
    q = [c for c in s.clarifications("XA") if c["kind"] == "INVALID_VALUE"]
    assert len(q) == 1 and "teleports_to" in q[0]["question"] and "row 3" in q[0]["question"]
    ans = s.answer(q[0]["q_id"], "Ada Admin", "other", value="calls")
    assert ans["version"]["status"] == "ACTIVE"
    assert ("xa-db01", "calls", "xa-app01", "ADMIN_PROVIDED") in active_set(s)


# --- D5 vocabulary tables: every recognisable table gets a proposal; the rest is asked -----------------------------
def test_d5_alias_glossary_metric_and_recovery_tables_auto_activate():
    from test_kb_proposals import make_xlsx
    s = store()
    up(s, [("apps.csv", b"application_id,name,country,criticality,customer_facing,owner_team,oncall_ref\n"
                        b"APP-XA-PAY,Payments,XA,TIER1,yes,XA Payments Team,oncall-xa-pay\n", None)])
    book = make_xlsx([
        {"name": "Monitoring IDs", "rows": [["Tool", "monitored_name", "ip", "country", "maps_to"],
                                            ["SynthMon", "xa-pay-gw01", "192.0.2.21", "XA", "xa-pay-gw01"]]},
        {"name": "Aliases", "rows": [["Alias", "Target", "Scope"], ["PAY", "APP-XA-PAY", "XA"]]},
        {"name": "Abbreviations", "rows": [["Abbreviation", "Meaning"], ["LB", "load balancer"]]},
        {"name": "Metrics", "rows": [["Metric", "Unit"], ["mem.used.pct", "percent"]]},
        {"name": "Recovery", "rows": [["Problem", "Recovery"], ["down", "up"]]},
        {"name": "Mystery", "rows": [["Colour", "Flavour"], ["blue", "mint"]]}])
    out = up(s, [("monitoring.xlsx", book, None)])
    held = [m for ms in out["auto"]["mappings"].values() for m in ms if m["mapping"] != "confirmed"]
    k = active_kb(s, "XA")
    assert ("APP-XA-PAY", "alias", '"PAY"', "DOCUMENTED") in active_set(s)
    assert k.glossary() == {"LB": "load balancer"}
    assert k.monitoring_vocabulary()["SynthMon"]["metric_unit"] == {"mem.used.pct": "percent"}
    assert k.recovery_pairs() == {"SynthMon": {"down": "up"}}
    # variant: a table CMON cannot recognise is asked, never only listed
    assert len(held) == 1
    q = [c for c in s.clarifications("XA") if c["kind"] == "MAPPING_UNCERTAIN"]
    assert len(q) == 1 and "Colour" in q[0]["question"]


def test_d5_metric_table_without_a_single_tool_in_the_document_is_held():
    from test_kb_proposals import make_xlsx
    s = store()
    out = up(s, [("metrics.xlsx", make_xlsx([{"name": "Metrics", "rows": [["Metric", "Unit"],
                                                                          ["mem.used.pct", "percent"]]}]), None)])
    rec = out["auto"]["runs"]["XA"]["reconciliation"]
    codes = {i["reason_code"] for d in rec for b in d["blocks"] for i in b["items"]}
    assert "TOOL_NOT_STATED" in codes and (active_kb(s, "XA") is None or not active_kb(s, "XA").monitoring_vocabulary())


# --- follow-up (a): an application identifier outside APP-<CC>-... is mapped by rule, never left out --------------
def test_application_identifier_outside_the_catalogue_format_is_mapped_and_kept_visible():
    from cmon.kb.model.active import catalogue_app_id
    assert catalogue_app_id("APP-MBK-XA", "XA", set()) == "APP-XA-MBK"
    assert catalogue_app_id("APP-XA-PAY", "XA", set()) == "APP-XA-PAY"
    taken = {"APP-XA-MBK"}
    assert catalogue_app_id("MBK", "XA", taken).startswith("APP-XA-MBK-")  # collision: a hash, deterministic
    s = store()
    up(s, [("apps.csv", b"application_id,name,country,criticality,customer_facing,owner_team,oncall_ref\n"
                        b"APP-MBK-XA,Mobile Banking,XA,TIER1,Y,XA Mobile Team,oncall-xa-mbk\n", None)])
    k = active_kb(s, "XA")
    apps = k.reference().catalogue.applications()
    assert [(a.application_id, a.name) for a in apps] == [("APP-XA-MBK", "Mobile Banking [APP-MBK-XA]")]
    assert k.identifier_map == {"APP-MBK-XA": "APP-XA-MBK"} and k.reference_exclusions == []
    assert not [c for c in s.clarifications("XA") if c["kind"].startswith("REFERENCE")]


def test_ruling1_missing_oncall_ref_is_compiled_not_documented_and_listed_never_asked():
    s = store()
    up(s, [("apps.csv", b"application_id,name,country,criticality,customer_facing,owner_team\n"
                        b"APP-MBK-XA,Mobile Banking,XA,TIER1,Y,XA Mobile Team\n", None)])
    k = active_kb(s, "XA")
    (app,) = k.reference().catalogue.applications()
    assert app.application_id == "APP-XA-MBK" and app.oncall_ref == "" and not app.oncall_ref  # never invented
    assert app.criticality == "TIER1" and app.owner_team == "XA Mobile Team" and k.reference_exclusions == []
    assert not [c for c in s.clarifications("XA") if c["kind"].startswith("REFERENCE")]  # not a question
    (m,) = [x for x in s.listed("XA") if x["kind"] == "MISSING_INFORMATION"]
    assert m["informational"] and m["fields"] == ["oncall_ref"] and "oncall_ref not documented in KB" in m["text"]
    # variant: a later document supplies it, the item goes away and nothing was ever asked
    up(s, [("oncall.csv", b"application_id,name,country,criticality,customer_facing,owner_team,oncall_ref\n"
                          b"APP-MBK-XA,Mobile Banking,XA,TIER1,Y,XA Mobile Team,oncall-xa-mbk\n", None)])
    (app,) = active_kb(s, "XA").reference().catalogue.applications()
    assert app.oncall_ref == "oncall-xa-mbk"
    assert not [x for x in s.listed("XA") if x["kind"] == "MISSING_INFORMATION"]


def test_ruling1_missing_criticality_and_owner_are_informational():
    s = store()
    up(s, [("apps.csv", b"application_id,name,country,customer_facing\nAPP-XA-PAY,Payroll,XA,N\n", None)])
    k = active_kb(s, "XA")
    (app,) = k.reference().catalogue.applications()
    assert app.criticality == "UNKNOWN" and app.owner_team == "" and app.oncall_ref == ""
    (m,) = [x for x in s.listed("XA") if x["kind"] == "MISSING_INFORMATION"]
    assert m["fields"] == ["criticality", "owner_team", "oncall_ref"]
    assert not [c for c in s.clarifications("XA") if c["kind"].startswith("REFERENCE")]


def test_ruling1_missing_customer_facing_and_name_are_informational_and_impact_stays_unknown():
    s = store()
    up(s, [("apps.csv", b"application_id,country,criticality\nAPP-XA-PAY,XA,TIER2\n", None)])
    k = active_kb(s, "XA")
    (app,) = k.reference().catalogue.applications()
    assert app.application_id == "APP-XA-PAY" and app.name == "APP-XA-PAY"  # shown as its identifier
    assert app.customer_facing == "" and app.customer_impact_evidence_fields == ()  # impact stays UNKNOWN
    assert k.reference_exclusions == [] and not [c for c in s.clarifications("XA") if c["kind"].startswith("REFER")]
    (m,) = [x for x in s.listed("XA") if x["kind"] == "MISSING_INFORMATION"]
    assert m["informational"] and m["fields"] == ["name", "customer_facing", "owner_team", "oncall_ref"]
    # variant: a stated customer_facing is used as stated
    up(s, [("apps2.csv", b"application_id,name,country,criticality,customer_facing\n"
                         b"APP-XA-PAY,Payroll,XA,TIER2,yes\n", None)])
    (app,) = active_kb(s, "XA").reference().catalogue.applications()
    assert app.customer_facing is True and app.name == "Payroll"
    (m,) = [x for x in s.listed("XA") if x["kind"] == "MISSING_INFORMATION"]
    assert m["fields"] == ["owner_team", "oncall_ref"]


def test_dict_actor_through_the_automatic_run_is_audited_by_name_and_role():
    """Web path defect: an {name, role} actor reached audit() via _reference_questions -> _open_question."""
    from cmon.kb.model.pipeline import ingest_files
    s = store()
    actor = {"name": "Ada Admin", "role": "kb_admin"}
    out = ingest_files(s, [("apps.csv", b"application_id,name,country,criticality,customer_facing,owner_team\n"
                                        b"APP-XA-MBK,Mobile Banking,XA,HIGH,Y,XA Mobile Team\n", None)],
                       actor, ["XA"])
    assert out["auto"]["versions"] == {"XA": "KB-XA-v1"}
    q = [c for c in s.clarifications("XA") if c["kind"] == "REFERENCE_VALUE_INVALID"]
    assert len(q) == 1  # opened through _open_question with the dict actor
    trail = s.audit_trail()
    assert all(isinstance(e["actor"], str) for e in trail)
    opened = [e for e in trail if e["action"] == "clarification_opened" or "clarification" in e["action"]]
    assert opened and all(e["actor"] == "Ada Admin" for e in opened)
    assert s.verify_audit()["ok"]


def test_ruling1_a_stated_but_unusable_value_is_asked_without_holding_the_application_back():
    s = store()
    up(s, [("apps.csv", b"application_id,name,country,criticality,customer_facing,owner_team\n"
                        b"APP-XA-MBK,Mobile Banking,XA,HIGH,Y,XA Mobile Team\n", None)])
    k = active_kb(s, "XA")
    (app,) = k.reference().catalogue.applications()
    assert app.criticality == "UNKNOWN"  # 'HIGH' is not a tier: not guessed, not used
    q = [c for c in s.clarifications("XA") if c["kind"] == "REFERENCE_VALUE_INVALID"]
    assert len(q) == 1 and "set criticality" in q[0]["options"] and "'HIGH'" in q[0]["question"]
    s.answer(q[0]["q_id"], "Ada Admin", "set criticality", value="TIER1")
    (app,) = active_kb(s, "XA").reference().catalogue.applications()
    assert app.criticality == "TIER1"
    assert not [c for c in s.clarifications("XA") if c["kind"] == "REFERENCE_VALUE_INVALID"]


def test_ruling1_a_file_null_oncall_ref_is_still_refused_by_the_file_rule():
    """The JSON catalogue rule is unchanged: only the KB compile path accepts the not-documented marker."""
    import copy
    from cmon.reference import ReferenceDataError, parse_catalogue
    from cmon.kb.model.active import Undocumented, compose_reference
    s = store()
    up(s, [("apps.csv", b"application_id,name,country,criticality,customer_facing,owner_team\n"
                        b"APP-XA-MBK,Mobile Banking,XA,TIER1,Y,XA Mobile Team\n", None)])
    k = active_kb(s, "XA")
    from cmon.kb import consolidate
    doc = consolidate._compose_catalogue(k, "XA", None, [], [])
    assert isinstance(doc["applications"][0]["oncall_ref"], Undocumented)
    compose_reference("XA", copy.deepcopy(doc))  # the KB path accepts it
    plain = copy.deepcopy(doc)
    plain["applications"][0]["oncall_ref"] = None
    with pytest.raises(ReferenceDataError, match="oncall_ref"):
        compose_reference("XA", plain)
    with pytest.raises(ReferenceDataError):
        parse_catalogue(doc, "catalogue.json", "XA")  # the file parser never accepts KB output as a file


def _glossary_book(rows):
    from test_kb_proposals import make_xlsx
    return make_xlsx([{"name": "Abbreviations", "rows": [["Abbreviation", "Meaning"]] + rows}])


def test_ruling2_one_abbreviation_with_two_meanings_across_documents_is_asked():
    s = store()
    up(s, [("apps.csv", b"application_id,name,country,criticality,customer_facing,owner_team,oncall_ref\n"
                        b"APP-XA-PAY,Payments,XA,TIER1,yes,XA Payments Team,oncall-xa-pay\n", None)])
    up(s, [("glossary_a.xlsx", _glossary_book([["LB", "load balancer"], ["SSO", "single sign-on"]]), None)])
    up(s, [("glossary_b.xlsx", _glossary_book([["LB", "local backup"], ["SSO", "Single  Sign-On"]]), None)])
    q = [c for c in s.clarifications("XA") if c["kind"] == "GLOSSARY_CONFLICT"]
    assert len(q) == 1, [c["question"] for c in s.clarifications("XA")]  # SSO differs only in case and spacing
    assert "LB" in q[0]["question"] and "glossary_a.xlsx" in q[0]["question"] and "glossary_b.xlsx" in q[0]["question"]
    assert q[0]["options"][:2] == ["load balancer", "local backup"]
    assert "LB" not in active_kb(s, "XA").glossary()  # no automatic winner while it is open
    assert active_kb(s, "XA").glossary()["SSO"].casefold() == "single sign-on"
    s.answer(q[0]["q_id"], "Ada Admin", "load balancer")
    assert active_kb(s, "XA").glossary()["LB"] == "load balancer"
    assert not [c for c in s.clarifications("XA") if c["kind"] == "GLOSSARY_CONFLICT"]


def test_ruling2_the_same_meaning_in_two_documents_is_not_asked():
    s = store()
    up(s, [("glossary_a.xlsx", _glossary_book([["LB", "load balancer"]]), None)])
    up(s, [("glossary_b.xlsx", _glossary_book([["lb", "Load Balancer"]]), None)])
    assert not [c for c in s.clarifications("XA") if c["kind"] == "GLOSSARY_CONFLICT"]
    assert {k.upper(): v.casefold() for k, v in active_kb(s, "XA").glossary().items()} == {"LB": "load balancer"}
