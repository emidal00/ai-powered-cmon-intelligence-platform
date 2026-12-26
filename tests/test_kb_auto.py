"""SD-13a / SD-14 automatic run (business rules §5 AA-1..AA-4, AA-2a, AP-5; contract SD-13a).

Upload by an authorised KB administrator alone is enough: clearly supported knowledge is mapped, approved and
activated automatically; only ambiguous, conflicting or uncertain items are held and asked.
Synthetic data only (192.0.2.x addresses, invented teams and identifiers).
"""
from __future__ import annotations

import json
import itertools

import pytest

from cmon.kb.model import KnowledgeStore, RoleError, active_kb
from cmon.kb.model.active import KB_APPROVAL, compose_reference
from cmon.kb.model.pipeline import ingest_files
from cmon.reference import ReferenceDataError, reference_from_documents

from test_kb_model import Clock, INV_COLS, INV_MAP, table

APPS = (b"application_id,name,country,criticality,customer_facing,owner_team,oncall_ref\n"
        b"APP-XA-PAY,Payments,XA,TIER1,yes,XA Payments Team,oncall-xa-pay\n")
INV = (b"hostname,ip,country,data_center,ci_type,environment,owner_team,application_id\n"
       b"xa-app01,192.0.2.10,XA,XA-DC1,server,production,XA Ops Team,APP-XA-PAY\n"
       b"xa-db01,192.0.2.11,XA,XA-DC1,db_instance,production,XA DBA Team,APP-XA-PAY\n")
INV_B = (b"hostname,ip,country,data_center,ci_type,environment,owner_team,application_id\n"
         b"xa-db01,192.0.2.11,XA,XA-DC1,db_instance,production,XA Storage Team,APP-XA-PAY\n"
         b"xa-web01,192.0.2.12,XA,XA-DC1,server,production,XA Ops Team,APP-XA-PAY\n")
NOTE = (b"Flows\n\nxa-app01 depends on xa-db01. xa-app01 may depend on xa-db02. "
        b"xa-web01 does not depend on xa-db01.\n")


def store():
    s = KnowledgeStore(clock=Clock())
    s.add_user("Ada Admin", ["kb_admin"], ["XA"])
    s.add_user("Bo Admin", ["kb_admin"], ["XB"])
    s.add_user("Ed Editor", ["kb_editor"], ["XA"])
    s.add_user("Vi Viewer", ["kb_viewer"], ["XA"])
    return s


def up(s, files, actor="Ada Admin", countries=("XA",)):
    return ingest_files(s, files, actor, countries)


def ci_names(s, country="XA"):
    k = active_kb(s, country)
    return sorted(e["identifiers"]["primary"] for e in k.entities("ci")) if k else []


def active_set(s, country="XA"):
    """The active facts as (subject, predicate, value-or-object) by identifier: comparable across stores."""
    k = active_kb(s, country)
    if k is None:
        return set()
    out = set()
    for f in s.facts(k._v["fact_ids"]):
        obj = s._name(f["object"]) if f["object"] else json.dumps(f["value"], sort_keys=True)
        out.add((s._name(f["subject"]), f["predicate"], obj, f["evidence_class"]))
    return out


# --- SD-13a 8: a clean upload goes to active with zero clicks --------------------------------------------------------
def test_sd13a_clean_upload_is_active_with_zero_clicks_and_audited_as_auto():
    s = store()
    out = up(s, [("apps.csv", APPS, None), ("inventory.csv", INV, None)])
    assert out["auto"]["versions"] == {"XA": "KB-XA-v1"}  # AA-4: the new version is echoed in the run result
    assert all(m["mapping"] == "confirmed" for ms in out["auto"]["mappings"].values() for m in ms)
    k = active_kb(s, "XA")
    v = k._v
    assert v["status"] == "ACTIVE" and v["created_by"] == v["approved_by"] == v["activated_by"] == "Ada Admin"
    assert ci_names(s) == ["xa-app01", "xa-db01"]
    assert [e["identifiers"]["primary"] for e in k.entities("application")] == ["APP-XA-PAY"]
    steps = [a for a in s.audit_trail() if a["action"] in ("mapping_confirmed", "version_created", "version_status",
                                                         "facts_approved")]
    assert steps and all(a["actor"] == "Ada Admin" and a["detail"]["method"] == "auto (SD-13a)" and a["detail"]["rule"]
                         for a in steps)
    assert s.verify_audit()["ok"]


def test_sd13a_editor_counts_as_administrator_and_viewer_is_refused():
    s = store()
    out = up(s, [("inventory.csv", INV, None)], actor="Ed Editor")  # ruling 1: kb_editor is equivalent to kb_admin
    assert out["auto"]["versions"] == {"XA": "KB-XA-v1"} and active_kb(s, "XA")._v["method"] == "auto (SD-13a)"
    assert active_kb(s, "XA")._v["activated_by"] == "Ed Editor"
    with pytest.raises(RoleError):
        up(s, [("apps.csv", APPS, None)], actor="Vi Viewer")
    with pytest.raises(RoleError):
        up(s, [("apps.csv", APPS, None)], actor="Bo Admin")  # an XB administrator has no XA scope


# --- SD-13a 8 / AA-3: a conflicting upload activates the clear facts and holds the conflict ---------------------------
def test_sd13a_conflicting_upload_activates_clear_facts_and_withdraws_and_holds_the_conflict():
    s = store()
    up(s, [("inventory.csv", INV, None)])
    out = up(s, [("inventory-b.csv", INV_B, None)])
    assert out["auto"]["versions"]["XA"] == "KB-XA-v2"
    assert ci_names(s) == ["xa-app01", "xa-db01", "xa-web01"]  # the clear new CI is active at once
    k = active_kb(s, "XA")
    db01 = next(e for e in k.entities("ci") if e["identifiers"]["primary"] == "xa-db01")
    assert k.owner_team(db01) is None  # AA-3: neither owner is used while the conflict is open
    q = [c for c in s.clarifications("XA") if c["kind"] == "OWNERSHIP_CONFLICT"]
    assert len(q) == 1 and {"XA DBA Team", "XA Storage Team"} <= set(q[0]["options"])
    assert k._v["diff_summary"]["withdrawn"]


def test_sd13a_answering_activates_the_answer_as_admin_provided_in_a_new_version():
    s = store()
    up(s, [("inventory.csv", INV, None)])
    up(s, [("inventory-b.csv", INV_B, None)])
    q = next(c for c in s.clarifications("XA") if c["kind"] == "OWNERSHIP_CONFLICT")
    ans = s.answer(q["q_id"], "Ada Admin", "XA DBA Team")
    assert ans["version"]["version_id"] == "KB-XA-v3" and ans["version"]["status"] == "ACTIVE"
    k = active_kb(s, "XA")
    db01 = next(e for e in k.entities("ci") if e["identifiers"]["primary"] == "xa-db01")
    assert k.owner_team(db01) == "XA DBA Team"
    assert s.fact(ans["facts"][0])["evidence_class"] == "ADMIN_PROVIDED"
    # C-4: a re-upload with the losing value does not withdraw the administrator's answer
    up(s, [("inventory-c.csv", INV_B.replace(b"xa-web01", b"xa-web02"), None)])
    k = active_kb(s, "XA")
    db01 = next(e for e in k.entities("ci") if e["identifiers"]["primary"] == "xa-db01")
    assert ans["facts"][0] in k._v["fact_ids"]


def test_aa3_final_active_set_does_not_depend_on_upload_order():
    files = [("inventory.csv", INV, None), ("inventory-b.csv", INV_B, None), ("apps.csv", APPS, None),
             ("notes.txt", NOTE, None)]
    results = []
    for order in itertools.permutations(files):
        s = store()
        for f in order:
            up(s, [f])
        results.append((active_set(s), sorted((c["kind"], c["question"]) for c in s.clarifications("XA"))))
    assert all(r == results[0] for r in results)


# --- AA-1 / AA-2 / AA-2a: prose --------------------------------------------------------------------------------------
def test_aa2a_explicit_sentence_between_supported_entities_activates_hedged_and_negated_do_not():
    s = store()
    up(s, [("apps.csv", APPS, None), ("inventory.csv", INV_B + b"xa-app01,192.0.2.10,XA,XA-DC1,server,production,"
                                                               b"XA Ops Team,APP-XA-PAY\n", None)])
    up(s, [("notes.txt", NOTE, None)])
    rels = {(a, p, b) for a, p, b, _ in active_set(s) if p == "depends_on"}
    assert ("xa-app01", "depends_on", "xa-db01") in rels  # explicit, exact identifiers: DOCUMENTED (AA-2a)
    assert not any(b == "xa-db02" for _, _, b in rels)  # "may depend on": held
    assert ("xa-web01", "depends_on", "xa-db01") not in rels  # negated: no relationship at all
    f = next(f for f in s.facts(active_kb(s, "XA")._v["fact_ids"])
             if f["predicate"] == "depends_on" and s._name(f["object"]) == "xa-db01" and f["method"] == "TEXT_RULE")
    assert f["evidence_class"] == "DOCUMENTED" and "AA-2a" in f["review_flags"]
    assert f["provenance"][0]["text"] == "xa-app01 depends on xa-db01."  # the sentence is the provenance


def test_aa1_statement_about_an_entity_known_only_from_prose_stays_held_as_one_confirmation_item():
    s = store()
    up(s, [("inventory.csv", INV, None)])
    note = (b"Section\n\nxa-app01 depends on xa-mq09. xa-app01 depends on xa-mq08 over TCP 1414. "
            b"xa-db01 is probably the primary.\n")
    up(s, [("notes.txt", note, None)])
    rels = {(a, p, b) for a, p, b, _ in active_set(s)}
    assert not any(b in ("xa-mq09", "xa-mq08") for _, _, b in rels)  # AA-1.5: xa-mq0x exists only in prose
    items = s.confirmation_items("XA")
    assert len(items) == 1 and items[0]["document"] == "notes.txt"  # one item per document section, not per sentence
    assert len(items[0]["fact_ids"]) >= 3
    r = s.confirm_item(items[0]["key"], "Ada Admin", "confirm all")
    assert r["version"]["status"] == "ACTIVE" and s.confirmation_items("XA") == []
    assert {"xa-mq09", "xa-mq08"} <= {b for _, p, b, _ in active_set(s) if p == "depends_on"}


def test_aa2_missing_knowledge_questions_hold_nothing_active():
    s = store()
    up(s, [("inventory.csv", INV, None)])
    up(s, [("notes.txt", b"Flows\n\nxa-app01 depends on xa-zz01.\n", None)])
    assert ci_names(s) == ["xa-app01", "xa-db01"]
    before = active_set(s)
    assert {k for k in before if k[0] == "xa-app01"}  # QT-3 about xa-zz01 holds none of xa-app01's facts


# --- SD-13a rule 3: a consuming country is never the approver --------------------------------------------------------
def test_sd13a_shared_item_owned_by_another_country_is_never_activated_by_the_consumer():
    s = store()
    s.confirm_mapping(INV_COLS, INV_MAP, "Bo Admin", "XB")
    blocks = [table("t1", INV_COLS, [["rg-esb01", "middleware", "XA", "XA-DC1", "", "Regional Team", "", "", "XA",
                                      "XA; XB"],
                                     ["xb-app01", "server", "XB", "XB-DC1", "", "XB Ops Team", "", "", "", ""]])]
    d = s.upload(json.dumps(blocks).encode(), "XB inventory.xlsx", "json", "Bo Admin", ["XB"])
    s.add_blocks(d["document_id"], blocks)
    run = s.auto_run([{"document_id": d["document_id"], "status": "uploaded", "mapping_proposals": []}], "Bo Admin",
                     ["XB"])
    assert run["versions"]["XB"]
    kb = active_kb(s, "XB")
    shared = [f for f in s.facts(kb._v["fact_ids"]) if f["country"] is None]
    assert shared == []  # owned by XA: XB, the consumer, approves none of it
    assert all(f["approved_by"] != "Bo Admin" for f in s.facts([r[0] for r in s.db.execute(
        "SELECT fact_id FROM facts WHERE country IS NULL")]))
    assert ci_names(s, "XB") == ["xb-app01"]


# --- AP-5: an exact-identifier monitoring link is clearly supported --------------------------------------------------
def test_ap5_exact_identifier_monitored_as_is_auto_approved_similar_name_is_held():
    s = store()
    up(s, [("inventory.csv", INV, None)])
    mon = (b"tool,monitored_name,ip,country,maps_to\n"
           b"SynthMon,xa-db01,192.0.2.11,XA,xa-db01\n"
           b"SynthMon,XADB01-PRD,192.0.2.99,XA,\n")
    out = up(s, [("monitoring.csv", mon, None)])
    assert out["auto"]["versions"]["XA"]
    links = [(a, b) for a, p, b, _ in active_set(s) if p == "monitored_as"]
    assert links and all("XADB01" not in str(x).upper() for x in links)
    assert any(c["kind"] in ("SAME_COMPONENT",) for c in s.clarifications("XA")) or \
        s.listed("XA")  # the unmapped row is a held candidate, asked (QT-4) or listed; never merged


# --- V-2: absent from a new version is kept and asked --------------------------------------------------------------
def test_v2_row_absent_from_new_document_version_stays_active_and_is_asked_keep_or_retire():
    s = store()
    up(s, [("inventory.csv", INV, None)])
    up(s, [("inventory.csv", INV.split(b"\n")[0] + b"\n" + INV.split(b"\n")[1] + b"\n", None)])
    assert "xa-db01" in ci_names(s)  # never deleted because a newer version omits it
    q = [c for c in s.clarifications("XA") if c["kind"] == "ABSENT_FROM_NEW_VERSION"]
    assert len(q) == 1 and q[0]["options"] == ["keep", "retire", "unknown"]
    ans = s.answer(q[0]["q_id"], "Ada Admin", "retire")
    assert ans["version"]["status"] == "ACTIVE" and "xa-db01" not in ci_names(s)


# --- AA-4 / V-4: reject and rollback stay available ------------------------------------------------------------------
def test_aa4_every_auto_version_can_be_rolled_back_and_needs_a_reason():
    s = store()
    up(s, [("inventory.csv", INV, None)])
    up(s, [("inventory-b.csv", INV_B, None)])
    assert "xa-web01" in ci_names(s)
    from cmon.kb.model import KnowledgeError
    with pytest.raises(KnowledgeError):
        s.rollback("KB-XA-v1", "Ada Admin", " ")
    s.rollback("KB-XA-v1", "Ada Admin", "restore before inventory-b")
    assert active_kb(s, "XA").version.startswith("KB-XA-v1") and "xa-web01" not in ci_names(s)
    with pytest.raises(RoleError):
        s.rollback("KB-XA-v2", "Vi Viewer", "no")
    with pytest.raises(KnowledgeError):
        s.reject([active_kb(s, "XA")._v["fact_ids"][0]], "Ada Admin", "incorrect", "")


# --- SD-13a 7: compiled reference outside the JSON catalogue approval check -----------------------------------------
def test_sd13a_reference_compiles_from_one_admin_activation_and_json_catalogue_check_is_unchanged():
    s = store()
    up(s, [("apps.csv", APPS, None), ("inventory.csv", INV, None)])
    k = active_kb(s, "XA")
    ref = k.reference()
    assert k.approval["approval"] == KB_APPROVAL == "kb_administrator (SD-13/13a)"
    assert k.approval["approved_by"] == "Ada Admin" and k.approval["kb_version"] == "KB-XA-v1"
    assert [a.application_id for a in ref.catalogue.applications()] == ["APP-XA-PAY"]
    # the same approval in a JSON catalogue file is refused: the three-person check still applies there
    doc = {"schema": "cmon.catalogue/1", "country": "XA", "version": 1, "approval": dict(k.approval),
           "data_centers": [], "applications": [], "business_services": [], "components": [], "dependencies": []}
    with pytest.raises(ReferenceDataError):
        reference_from_documents("XA", catalogue=doc)
    two = {"status": "APPROVED", "submitted_by": "Ann One", "validated_by": "Ann One", "approved_by": "Bob Two",
           "approved_at": "2026-12-26T08:00:00Z", "change_reason": "two signatures"}
    with pytest.raises(ReferenceDataError, match="three distinct people"):
        reference_from_documents("XA", catalogue={**doc, "approval": two})
    # and the KB path refuses anything but the KB marker
    with pytest.raises(ReferenceDataError):
        compose_reference("XA", {**doc, "approval": {**k.approval, "approval": "someone"}})


# --- SD-14: the store-level API for the consolidation (Omar) ---------------------------------------------------------
def test_sd14_store_api_auto_activate_run_and_compose_active_reference():
    from cmon.kb.model import auto_activate_run, compose_active_reference
    s = store()
    assert compose_active_reference(s, "XA") is None  # no KB: callers keep today's behaviour
    out = ingest_files(s, [("apps.csv", APPS, None)], "Ada Admin", ["XA"], auto=False)
    assert active_kb(s, "XA") is None
    run = auto_activate_run(s, out["documents"], "Ada Admin", ["XA"])
    assert run["versions"] == {"XA": "KB-XA-v1"}
    ref = compose_active_reference(s, "XA")
    assert [a.application_id for a in ref.catalogue.applications()] == ["APP-XA-PAY"]


# --- follow-up (b): a rollback never re-activates facts about an entity re-keyed since ------------------------------
def test_rollback_to_a_version_whose_facts_were_rekeyed_restores_the_current_copies():
    s = store()
    # v1: only the FQDN form is known (from a prose-free table); v2: the inventory documents the short form,
    # which becomes the primary by rule (the entity is re-keyed and its facts copied)
    fq = (b"hostname,ip,country,data_center,ci_type,environment,owner_team\n"
          b"xa-db01.xa.example,192.0.2.11,XA,XA-DC1,db_instance,production,XA DBA Team\n")
    up(s, [("dns-export.csv", fq, None)])
    v1 = active_kb(s, "XA")._v["version_id"]
    assert ci_names(s) == ["xa-db01.xa.example"]
    up(s, [("inventory.csv", INV, None)])
    assert "xa-db01" in ci_names(s) and "xa-db01.xa.example" not in ci_names(s)
    stale = [f for f in s.facts(s._version(v1)["fact_ids"]) if f["status"] == "REJECTED"]
    assert stale  # v1's snapshot now names facts re-keyed since
    s.rollback(v1, "Ada Admin", "restore before the inventory")
    k = active_kb(s, "XA")
    assert ci_names(s) == ["xa-db01"]  # the same component, under its current identifier
    assert all(f["status"] == "APPROVED" for f in s.facts(k._v["fact_ids"]))
    assert k._v["diff_summary"]["rekeyed_on_rollback"]
    assert any(a["action"] == "rollback_rekeyed" for a in s.audit_trail())
    assert "xa-app01" not in ci_names(s)  # variant: what v1 did not hold stays out
