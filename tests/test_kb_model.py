"""Unified knowledge model (kb-contract v2, business rules): end to end on extracted blocks. Synthetic data only.

Countries XA (owns the shared middleware) and XB (consumes it). Generic names; nothing here is a real system.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from cmon.kb.model import FourEyesError, KnowledgeError, KnowledgeStore, RoleError, active_kb
from cmon.kb.model.normalise import first_label, norm_id, proposal_score

INV_COLS = ["Hostname", "Type", "Country", "Data Centre", "Role", "Owner Team", "EOL Date", "Applications",
            "Owning Country", "Shared By"]
INV_MAP = {"entity_type": "ci", "columns": {
    "Hostname": "id", "Type": "subtype", "Country": "country", "Data Centre": "rel:located_in:location:datacenter",
    "Role": "attr:role", "Owner Team": "attr:owner_team", "EOL Date": "attr:eol_date",
    "Applications": "rev:depends_on:application", "Owning Country": "owning_country", "Shared By": "shared_by"}}
APP_COLS = ["Application ID", "Name", "Criticality", "Customer Facing", "Owner Team", "On-call", "Depends On"]
APP_MAP = {"entity_type": "application", "columns": {
    "Application ID": "id", "Name": "name", "Criticality": "attr:criticality", "Customer Facing": "attr:customer_facing",
    "Owner Team": "attr:owner_team", "On-call": "attr:oncall_ref", "Depends On": "rel:depends_on:ci:middleware"}}


def inv_rows(db01_role="active", with_app01=True, extra=()):
    rows = [["xa-app01", "server", "XA", "XA-DC1", "active", "XA Ops Team", "2027-01-01", "APP-XA-PAY", "", ""]] \
        if with_app01 else []
    rows += [["xa-db01", "db_instance", "XA", "XA-DC1", db01_role, "XA DBA Team", "2027-01-01", "APP-XA-PAY", "", ""],
             ["xa-db02", "db_instance", "XA", "XA-DC1", "", "XA DBA Team", "", "APP-XA-PAY", "", ""],
             ["rg-esb01", "middleware", "XA", "XA-DC1", "", "Regional Integration Team", "", "APP-XA-PAY", "XA",
              "XA; XB"],
             ["xa-db02", "db_instance", "XA", "XA-DC1", "", "XA DBA Team", "", "APP-XA-PAY", "", ""],  # duplicate
             ["", "", "", "", "", "", "", "", "", ""],  # empty
             ["xb-host9", "server", "XB", "XB-DC1", "", "XB Ops Team", "", "", "", ""]]  # other country
    return rows + list(extra)


def table(bid, cols, rows, sheet="Sheet1"):
    return {"block_id": bid, "kind": "table", "locator": {"sheet": sheet, "table": 1},
            "content": {"columns": cols, "rows": rows}}


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 26, 8, 0, tzinfo=timezone.utc)

    def __call__(self):
        self.t += timedelta(seconds=1)
        return self.t


def make_store(path=":memory:"):
    s = KnowledgeStore(path, clock=Clock())
    s.add_user("Ana Editor", ["kb_editor", "kb_approver"], ["XA"])
    s.add_user("Ben Approver", ["kb_approver"], ["XA"])
    s.add_user("Cai Approver", ["kb_approver"], ["XB"])
    s.add_user("Dee Editor", ["kb_editor"], ["XB"])
    s.add_user("Eli Editor", ["kb_editor", "kb_approver"], ["XA"])
    s.add_user("Val Validator", ["kb_validator"], ["XA"])
    s.add_user("Vic Validator", ["kb_validator"], ["XB"])
    return s


def upload(s, name, blocks, actor="Ana Editor", countries=("XA",), apps=()):
    d = s.upload(json.dumps(blocks, sort_keys=True).encode(), name, "json", actor, countries, apps)
    if not d["duplicate"]:
        s.add_blocks(d["document_id"], blocks)
    return d["document_id"]


def xa_docs(s):
    s.confirm_mapping(INV_COLS, INV_MAP, "Ana Editor", "XA")
    s.confirm_mapping(APP_COLS, APP_MAP, "Ana Editor", "XA")
    d1 = upload(s, "XA inventory.xlsx", [table("t1", INV_COLS, inv_rows())], apps=["APP-XA-PAY"])
    d2 = upload(s, "XA payments architecture.docx", [
        table("t1", APP_COLS, [["APP-XA-PAY", "Payments", "TIER1", "yes", "XA Payments Team", "oncall-xa-pay", ""]]),
        {"block_id": "p3", "kind": "text", "locator": {"page": 2, "section": "2 Flows"},
         "content": {"text": "Push notifications go through xa-push01.",
                     "candidates": [{"subject": {"type": "application", "id": "APP-XA-PAY"}, "predicate": "depends_on",
                                     "object": {"type": "ci", "subtype": "middleware", "id": "xa-push01"}}]}},
        {"block_id": "p4", "kind": "text", "locator": {"page": 3}, "content": {"text": "General remarks."}},
        {"block_id": "i1", "kind": "image", "locator": {"page": 4}, "content": {"diagram": True,
                                                                                "reason": "Tesseract not installed"}},
    ], apps=["APP-XA-PAY"])
    return d1, d2


def approve_active(s, country, editor, approver, activator=None):
    v = s.create_draft(country, editor)
    s.validate_version(v["version_id"], "Val Validator" if country == "XA" else "Vic Validator")
    s.submit(v["version_id"], editor)
    s.approve_version(v["version_id"], approver)
    return s.activate(v["version_id"], activator or approver)


def by(s, kind, country="XA"):
    return [c for c in s.clarifications(country) if c["kind"] == kind]


# --- identity rules ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("a,b", [("gi1/0/1", "gi1/0/2"), ("/var", "/var/log"), ("ora_prd1", "ora_prd2"),
                                 ("xa-api01", "xa-api02"), ("db-a", "db-b"), ("xa-sso01", "xb-sso01"),
                                 ("192.0.2.10", "192.0.2.10 "), ("xa-mbk-api", "xa-mbk-web")])
def test_kb_identity_never_proposes_numbered_path_country_or_word_variants(a, b):
    assert proposal_score(norm_id(a), norm_id(b)) is None


def test_kb_identity_proposes_only_formatting_variants_and_tries_first_fqdn_label():
    assert proposal_score("xa_db01", "xa-db01")[0] == 1.0
    assert first_label(norm_id("XA-X01.xa.example")) == "xa-x01" and first_label("192.0.2.10") is None
    assert norm_id(" Gi1/0/1 ") == "gi1/0/1"


# --- pipeline, reconciliation, out of scope -------------------------------------------------------------------------
def test_kb_process_reconciles_every_item_and_never_stores_eol():
    s = make_store()
    d1, d2 = xa_docs(s)
    run = s.process("XA", [d1, d2], "Ana Editor")
    for doc in run["reconciliation"]:
        c = doc["counts"]
        assert c["read"] == c["accepted"] + c["rejected"] + c["skipped"] + c["unresolved"]
        for b in doc["blocks"]:
            bc = b["counts"]
            assert bc["read"] == bc["accepted"] + bc["rejected"] + bc["skipped"] + bc["unresolved"]
    inv = next(d for d in run["reconciliation"] if d["document_id"] == d1)
    codes = sorted(i["reason_code"] for b in inv["blocks"] for i in b["items"])
    assert codes == ["DUPLICATE_ROW", "EMPTY", "OUT_OF_SCOPE_COUNTRY"]
    assert inv["not_extracted"] == [{"block_id": "t1", "column": "EOL Date", "reason": "out of scope (P-6)"}]
    arch = next(d for d in run["reconciliation"] if d["document_id"] == d2)
    assert sorted(i["reason_code"] for b in arch["blocks"] for i in b["items"]) == \
        ["DIAGRAM_EDGES_NOT_READ", "IMAGE_NOT_READ", "STATEMENT_NOT_EXTRACTED"]
    assert not s.db.execute("SELECT 1 FROM facts WHERE predicate LIKE '%eol%'").fetchone()
    assert all(s.fact(r["fact_id"])["provenance"] for r in s.db.execute("SELECT fact_id FROM facts"))
    text_fact = next(s.fact(r["fact_id"]) for r in s.db.execute("SELECT fact_id FROM facts WHERE method = 'TEXT_RULE'"))
    assert text_fact["evidence_class"] == "INFERRED" and text_fact["provenance"][0]["page"] == 2


def test_kb_no_mapping_means_no_extraction_and_same_upload_is_not_duplicated():
    s = make_store()
    d = upload(s, "inv.xlsx", [table("t1", ["Server", "Notes"], [["xa-x1", "n"]])])
    again = s.upload(json.dumps([table("t1", ["Server", "Notes"], [["xa-x1", "n"]])], sort_keys=True).encode(),
                     "inv copy.xlsx", "json", "Ana Editor", ["XA"])
    assert again["duplicate"] is True and again["document_id"] == d
    run = s.process("XA", [d], "Ana Editor")
    assert run["reconciliation"][0]["counts"] == {"read": 1, "accepted": 0, "rejected": 0, "skipped": 1,
                                                  "unresolved": 0}
    assert run["reconciliation"][0]["blocks"][0]["items"][0]["reason_code"] == "NO_MAPPING"
    assert s.db.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 1
    assert s.db.execute("SELECT COUNT(*) FROM uploads").fetchone()[0] == 2


def test_kb_deterministic_ids_whatever_the_processing_order():
    ids = []
    for order in (0, 1):
        s = make_store()
        d1, d2 = xa_docs(s)
        s.process("XA", [d2, d1] if order else [d1, d2], "Ana Editor")
        ids.append(sorted(r["fact_id"] for r in s.db.execute("SELECT fact_id FROM facts")))
    assert ids[0] == ids[1]


# --- clarifications --------------------------------------------------------------------------------------------------
def test_kb_questions_are_specific_evidence_linked_and_not_asked_when_answered_elsewhere():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    unresolved = by(s, "UNRESOLVED_REFERENCE")
    assert len(unresolved) == 1 and "xa-push01" in unresolved[0]["question"]
    assert unresolved[0]["evidence"][0]["locator"] == {"page": 2, "section": "2 Flows"}
    role = by(s, "ROLE_UNKNOWN")
    assert len(role) == 1 and "xa-db02" in role[0]["question"] and "xa-db01 is active" in role[0]["question"]
    assert role[0]["options"][-2:] == ["other", "unknown"]
    # the inventory answers "is xa-push01 a component?" -> the question is resolved by documents, not asked again
    d3 = upload(s, "XA push inventory.xlsx", [table("t1", INV_COLS, [
        ["xa-push01", "middleware", "XA", "XA-DC1", "", "XA Ops Team", "", "APP-XA-PAY", "", ""]])])
    s.process("XA", [d3], "Ana Editor")
    assert not by(s, "UNRESOLVED_REFERENCE")
    assert s.clarifications("XA", status="RESOLVED_BY_DOCUMENTS")[0]["kind"] == "UNRESOLVED_REFERENCE"


def test_kb_conflict_between_documents_is_one_question_and_the_answer_is_admin_provided_needing_approval():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    d4 = upload(s, "XA DR runbook.xlsx", [table("t1", INV_COLS, [
        ["xa-db01", "db_instance", "XA", "XA-DC1", "standby", "XA DBA Team", "", "APP-XA-PAY", "", ""]])])
    s.process("XA", [d4], "Ana Editor")
    q = by(s, "CONFLICT")
    assert len(q) == 1 and "xa-db01: role" in q[0]["question"] and q[0]["options"] == ["active", "standby", "other",
                                                                                      "unknown"]
    assert {e["document"] for e in q[0]["evidence"]} == {"XA inventory.xlsx", "XA DR runbook.xlsx"}
    held = [s.fact(f) for f in q[0]["about"]["fact_ids"]]
    assert {f["evidence_class"] for f in held} == {"CONFLICTING"} and {f["status"] for f in held} == \
        {"REQUIRES_CLARIFICATION"}
    ans = s.answer(q[0]["q_id"], "Ana Editor", "standby")
    admin = s.fact(ans["facts"][0])
    assert (admin["evidence_class"], admin["status"], admin["protected"]) == ("ADMIN_PROVIDED", "PENDING_REVIEW", True)
    assert admin["provenance"][0]["ref"] == f"clarification Q-{q[0]['q_id']}"
    with pytest.raises(FourEyesError):
        s.approve_facts([admin["fact_id"]], "Ana Editor")
    s.approve_facts([admin["fact_id"]], "Ben Approver")
    assert not by(s, "CONFLICT") and not by(s, "CORRECTION_CONFLICT")


# --- versions, four-eyes, shared CIs, read interface ---------------------------------------------------------------
def test_kb_end_to_end_versions_four_eyes_shared_ci_and_active_read():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    assert active_kb(s, "XA") is None  # nothing active yet: today's no-KB behaviour
    v1 = s.create_draft("XA", "Ana Editor")
    assert v1["status"] == "DRAFT" and v1["diff_summary"]["added"]
    assert v1["diff_summary"]["inferred_proposals"]  # the text-rule flow stays a proposal
    with pytest.raises(KnowledgeError):
        s.submit(v1["version_id"], "Ana Editor")  # contract 10 R-1: validate first
    with pytest.raises(FourEyesError):
        s.validate_version(v1["version_id"], "Ana Editor")  # not by the creator
    v1 = s.validate_version(v1["version_id"], {"name": "Val Validator", "role": "kb_validator"})
    assert v1["validated_by"] == "Val Validator" and v1["quality_checks"]["ruleset_version"]
    assert "reconciliation_balanced" in v1["quality_checks"]["passed"]
    s.submit(v1["version_id"], "Ana Editor")
    with pytest.raises(FourEyesError):
        s.approve_version(v1["version_id"], "Ana Editor")
    with pytest.raises(RoleError):
        s.approve_version(v1["version_id"], "Cai Approver")  # XB approver: not scoped to XA
    s.add_user("Val Validator", ["kb_validator", "kb_approver"], ["XA"])
    with pytest.raises(FourEyesError):
        s.approve_version(v1["version_id"], "Val Validator")  # three distinct people
    with pytest.raises(RoleError):
        s.approve_version(v1["version_id"], {"name": "Eli Editor", "role": "kb_editor"})  # acting as editor
    s.approve_version(v1["version_id"], "Ben Approver")
    with pytest.raises(FourEyesError):
        s.activate(v1["version_id"], "Ana Editor")  # AP-4: the creator does not activate
    s.activate(v1["version_id"], {"name": "Ben Approver", "role": "kb_approver"}, reason="first version")
    v1 = s._version(v1["version_id"])
    assert (v1["created_by"], v1["validated_by"], v1["approved_by"], v1["activated_by"], v1["reason"]) == \
        ("Ana Editor", "Val Validator", "Ben Approver", "Ben Approver", "first version")
    assert any(a["role"] == "kb_approver" and a["action"] == "version_status" for a in s.audit_trail("Ben Approver"))
    kb = active_kb(s, "XA")
    assert kb.version.startswith("KB-XA-v1 (sha:")
    db01 = s.db.execute("SELECT entity_id FROM entities WHERE key = 'xa-db01'").fetchone()[0]
    e = kb.entity(db01)
    assert e["attributes"]["role"] == "active" and e["subtype"] == "db_instance" and "eol_date" not in e["attributes"]
    esb = s.db.execute("SELECT entity_id, country FROM entities WHERE key = 'rg-esb01'").fetchone()
    assert esb["country"] is None and kb.entity(esb["entity_id"])["owning_country"] == "XA"
    assert not any(f["evidence_class"] not in ("DOCUMENTED", "APPROVED_ALIAS", "ADMIN_PROVIDED") for f in kb.facts())
    ref = kb.reference()
    assert ref.catalogue is not None and ref.catalogue.component("xa-db01") is not None and ref.catalogue.application("APP-XA-PAY")

    # XB: same application name, different country -> distinct; the shared CI is read-only for XB
    s.confirm_mapping(APP_COLS, APP_MAP, "Dee Editor", "XB")
    d5 = upload(s, "XB payments.xlsx", [table("t1", APP_COLS, [
        ["APP-XB-PAY", "Payments", "TIER1", "yes", "XB Payments Team", "oncall-xb-pay", "rg-esb01"]])],
        actor="Dee Editor", countries=("XB",))
    s.process("XB", [d5], "Dee Editor")
    assert not s.merge_proposals()  # never across countries, never on a name
    xb = s.create_draft("XB", "Dee Editor")
    assert all(s.fact(f)["country"] == "XB" for f in xb["fact_ids"])  # no shared-CI facts in the consumer's version
    esb_fact = next(r["fact_id"] for r in s.db.execute("SELECT fact_id FROM facts WHERE subject = ? AND predicate = "
                                                       "'owner_team'", (esb["entity_id"],)))
    with pytest.raises(RoleError):
        s.edit(esb_fact, "Dee Editor", "XB thinks otherwise", value="XB Team")  # consumer: read-only
    s.validate_version(xb["version_id"], "Vic Validator")
    s.submit(xb["version_id"], "Dee Editor")
    s.approve_version(xb["version_id"], "Cai Approver")
    s.activate(xb["version_id"], "Cai Approver")
    kbx = active_kb(s, "XB")
    shared = kbx.entity(esb["entity_id"])
    assert shared["read_only"] is True and shared["attributes"]["owner_team"] == "Regional Integration Team"
    apps = {e["identifiers"]["primary"]: e["entity_id"] for e in kbx.entities("application")}
    assert list(apps) == ["APP-XB-PAY"]
    assert s.verify_audit()["ok"] is True


def test_kb_new_document_version_changed_absent_retire_and_rollback():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    v1 = approve_active(s, "XA", "Ana Editor", "Ben Approver")
    d1b = upload(s, "XA inventory.xlsx", [table("t1", INV_COLS, inv_rows(db01_role="standby", with_app01=False))],
                 apps=["APP-XA-PAY"])
    s.process("XA", [d1b], "Ana Editor")
    assert not by(s, "CONFLICT")  # C-3: a newer version of the same document supersedes, not contradicts
    v2 = s.create_draft("XA", "Ana Editor")
    diff = v2["diff_summary"]
    changed = [(s.fact(c["from"])["value"], s.fact(c["to"])["value"]) for c in diff["changed"]]
    assert ("active", "standby") in changed
    absent = [s.fact(f) for f in diff["absent"]]
    app01 = s.db.execute("SELECT entity_id FROM entities WHERE key = 'xa-app01'").fetchone()[0]
    assert absent and all(f["subject"] == app01 or f["object"] == app01 for f in absent)
    assert set(diff["absent"]) <= set(v2["fact_ids"])  # carried forward, never removed automatically
    with pytest.raises(KnowledgeError):
        s.retire(v2["version_id"], diff["absent"][:1], "Ana Editor", " ")
    s.retire(v2["version_id"], diff["absent"], "Eli Editor", "xa-app01 decommissioned (change C-1)")
    assert s._version(v2["version_id"])["editors"] == ["Eli Editor"]
    s.validate_version(v2["version_id"], "Val Validator")
    s.submit(v2["version_id"], "Ana Editor")
    with pytest.raises(FourEyesError):
        s.approve_version(v2["version_id"], "Eli Editor")  # the retirer cannot approve
    s.approve_version(v2["version_id"], "Ben Approver")
    s.activate(v2["version_id"], "Ben Approver")
    kb = active_kb(s, "XA")
    assert kb.entity(app01) is None
    # an open draft while the rollback happens stays a draft, flagged
    d3 = upload(s, "XA extra.xlsx", [table("t1", INV_COLS, [
        ["xa-app05", "server", "XA", "XA-DC1", "", "XA Ops Team", "", "APP-XA-PAY", "", ""]])])
    s.process("XA", [d3], "Ana Editor")
    v3 = s.create_draft("XA", "Ana Editor")
    s.validate_version(v3["version_id"], "Val Validator")
    # rollback re-activates v1's stored snapshot (Lara ruling 2); reason required; not v1's creator
    with pytest.raises(KnowledgeError):
        s.rollback(v1["version_id"], "Ben Approver", " ")
    with pytest.raises(FourEyesError):
        s.rollback(v1["version_id"], "Ana Editor", "v2 retired the wrong host")
    back = s.rollback(v1["version_id"], "Ben Approver", "v2 retired the wrong host")
    assert back["status"] == "ACTIVE" and back["fact_ids"] == v1["fact_ids"] and back["activated_by"] == "Ben Approver"
    assert active_kb(s, "XA").entity(app01) is not None and active_kb(s, "XA").version.startswith("KB-XA-v1 ")
    assert [v["status"] for v in s.versions("XA")] == ["ACTIVE", "SUPERSEDED", "DRAFT"]
    v3 = s._version(v3["version_id"])
    assert v3["validated_by"] is None and v3["flags"][0].startswith("base version changed by rollback: review")
    with pytest.raises(KnowledgeError):
        s.submit(v3["version_id"], "Ana Editor")
    assert s.audit_trail(object_id=v1["version_id"])[-1]["action"] in ("rollback", "draft_flagged", "version_status")


def test_kb_correction_is_protected_against_a_reupload():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    approve_active(s, "XA", "Ana Editor", "Ben Approver")
    db01 = s.db.execute("SELECT entity_id FROM entities WHERE key = 'xa-db01'").fetchone()[0]
    role = next(r["fact_id"] for r in s.db.execute("SELECT fact_id FROM facts WHERE subject = ? AND predicate = 'role'",
                                                   (db01,)))
    new = s.edit(role, "Eli Editor", "DBA confirmed xa-db01 is the primary", value="primary")
    s.approve_facts([new], "Ben Approver")
    d1b = upload(s, "XA inventory.xlsx", [table("t1", INV_COLS, inv_rows(db01_role="standby"))], apps=["APP-XA-PAY"])
    s.process("XA", [d1b], "Ana Editor")
    q = by(s, "CORRECTION_CONFLICT")
    assert len(q) == 1 and "primary" in q[0]["question"] and "standby" in q[0]["question"]
    v = approve_active(s, "XA", "Ana Editor", "Ben Approver")
    assert active_kb(s, "XA").entity(db01)["attributes"]["role"] == "primary"
    assert v["status"] == "ACTIVE"


def test_kb_shared_ci_without_owner_blocks_approval_and_asks_the_owner():
    s = make_store()
    s.confirm_mapping(INV_COLS, INV_MAP, "Ana Editor", "XA")
    d = upload(s, "regional.xlsx", [table("t1", INV_COLS, [
        ["rg-mq01", "middleware", "XA", "XA-DC1", "", "Regional Team", "", "APP-XA-PAY", "", "XA; XB"]])])
    s.process("XA", [d], "Ana Editor")
    q = by(s, "OWNER_UNKNOWN")
    assert len(q) == 1 and q[0]["options"] == ["XA", "XB", "other", "unknown"] and q[0]["priority"] == 0
    v = s.create_draft("XA", "Ana Editor")
    assert v["diff_summary"]["blocked_owner_unknown"]
    mq = s.db.execute("SELECT entity_id FROM entities WHERE key = 'rg-mq01'").fetchone()[0]
    fid = next(r["fact_id"] for r in s.db.execute("SELECT fact_id FROM facts WHERE subject = ?", (mq,)))
    with pytest.raises(KnowledgeError):
        s.approve_facts([fid], "Ben Approver")


def test_kb_persists_across_restart_and_audit_is_append_only(tmp_path):
    p = tmp_path / "kb.sqlite"
    s = make_store(str(p))
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    approve_active(s, "XA", "Ana Editor", "Ben Approver")
    before = active_kb(s, "XA").version
    s.close()
    s2 = KnowledgeStore(str(p))
    assert active_kb(s2, "XA").version == before and s2.verify_audit()["ok"]
    with pytest.raises(sqlite3.DatabaseError):
        s2.db.execute("DELETE FROM audit")
    s2.close()


def test_kb_rejection_needs_reason_code_and_reason():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    fid = s.db.execute("SELECT fact_id FROM facts WHERE status = 'PENDING_REVIEW' LIMIT 1").fetchone()[0]
    with pytest.raises(KnowledgeError):
        s.reject([fid], "Ana Editor", "incorrect", "")
    with pytest.raises(KnowledgeError):
        s.reject([fid], "Ana Editor", "because", "wrong")
    s.reject([fid], "Ana Editor", "incorrect", "not this host")
    assert s.fact(fid)["status"] == "REJECTED"


# --- QA rulings 2026-12-26 -----------------------------------------------------------------------------------------
def ocr_block(bid, subj, obj, pred="depends_on"):
    return {"block_id": bid, "kind": "image", "locator": {"page": 5},
            "content": {"text": f"{subj} -> {obj}", "candidates": [
                {"subject": {"type": "application", "id": subj}, "predicate": pred,
                 "object": {"type": "ci", "subtype": "server", "id": obj}}]}}


def test_kb_ocr_identifier_never_creates_component_merge_or_question():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    n_ent = s.db.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
    n_q = len(s.clarifications("XA"))
    d = upload(s, "XA scan.png", [ocr_block("i1", "APP-XA-PAY", "xa-app0l"), ocr_block("i2", "APP-XA-PAY", "xa-0O1")])
    run = s.process("XA", [d], "Ana Editor")
    items = [i for b in run["reconciliation"][0]["blocks"] for i in b["items"]]
    assert [i["reason_code"] for i in items] == ["OCR_IDENTIFIER_UNVERIFIED"] * 2
    assert s.db.execute("SELECT COUNT(*) FROM entities").fetchone()[0] == n_ent
    assert not s.merge_proposals() and len(s.clarifications("XA")) == n_q
    cands = s.candidates("XA")
    assert len(cands) == 2 and {c["evidence_class"] for c in cands} == {"INFERRED"}
    assert cands[0]["locator"] == {"page": 5}
    # an OCR statement about known components is a fact, INFERRED and flagged for review
    d6 = upload(s, "XA scan 2.png", [ocr_block("i1", "APP-XA-PAY", "xa-app01", "calls")])
    s.process("XA", [d6], "Ana Editor")
    f = s.fact(next(r["fact_id"] for r in s.db.execute("SELECT fact_id FROM facts WHERE method = 'OCR'")))
    assert f["evidence_class"] == "INFERRED" and "OCR" in f["review_flags"]


def test_kb_confirming_inferred_fact_makes_it_documented_keeping_provenance_and_confirmer():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    fid = next(r["fact_id"] for r in s.db.execute("SELECT fact_id FROM facts WHERE method = 'TEXT_RULE'"))
    before = s.fact(fid)["provenance"]
    s.confirm([fid], "Eli Editor")
    f = s.fact(fid)
    assert f["evidence_class"] == "DOCUMENTED" and f["confirmed_by"] == ["Eli Editor"]
    assert f["provenance"] == before and f["provenance"][0]["page"] == 2
    with pytest.raises(FourEyesError):
        s.approve_facts([fid], "Eli Editor")  # the confirmer is a maker for four-eyes


def test_kb_byte_identical_reupload_is_already_uploaded_and_not_extracted_again():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    facts = s.db.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
    prov = s.db.execute("SELECT COUNT(*) FROM provenance").fetchone()[0]
    again = s.upload(json.dumps([table("t1", INV_COLS, inv_rows())], sort_keys=True).encode(), "XA inventory.xlsx",
                     "json", "Eli Editor", ["XA"])
    assert again["duplicate"] is True and again["message"] == "already uploaded" and again["document_id"] == d1
    run = s.process("XA", [d1], "Ana Editor")
    assert run["reconciliation"] == [] and run["already_processed"][0]["document_id"] == d1
    assert s.db.execute("SELECT COUNT(*) FROM facts").fetchone()[0] == facts
    assert s.db.execute("SELECT COUNT(*) FROM provenance").fetchone()[0] == prov
    assert s.db.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 2


# --- contract 10 (Adam) and Lara's store rulings ---------------------------------------------------------------------
def ent(s, key):
    return s.db.execute("SELECT entity_id FROM entities WHERE key = ?", (key,)).fetchone()[0]


def test_kb_retire_action_is_pending_until_an_approved_version_is_active():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    approve_active(s, "XA", "Ana Editor", "Ben Approver")
    fid = next(r["fact_id"] for r in s.db.execute("SELECT fact_id FROM facts WHERE subject = ? AND predicate = "
                                                   "'owner_team'", (ent(s, "xa-db02"),)))
    out = s.fact_actions({"action": "retire", "fact_ids": [fid], "reason": "team merged",
                          "actor": {"name": "Eli Editor", "role": "kb_editor"}})
    assert out["retirements"][0]["status"] == "PENDING"
    assert fid in {f["fact_id"] for f in active_kb(s, "XA").facts()}  # still active until a version says so
    with pytest.raises(KnowledgeError):
        s.fact_actions({"action": "retire", "fact_ids": [fid], "reason": "again", "actor": "Eli Editor"})
    v = s.create_draft("XA", "Ana Editor")
    assert fid in v["diff_summary"]["retired"] and fid not in v["fact_ids"] and "Eli Editor" in v["editors"]
    s.validate_version(v["version_id"], "Val Validator")
    s.submit(v["version_id"], "Ana Editor")
    with pytest.raises(FourEyesError):
        s.approve_version(v["version_id"], "Eli Editor")
    s.approve_version(v["version_id"], "Ben Approver")
    assert s.pending_retirements("XA")[0]["status"] == "PENDING"
    s.activate(v["version_id"], "Ben Approver")
    assert s.pending_retirements("XA")[0]["status"] == "APPLIED"
    assert fid not in {f["fact_id"] for f in active_kb(s, "XA").facts()}
    assert s.fact(fid)["status"] == "APPROVED"  # never deleted


def test_kb_propose_action_needs_existing_entities_and_is_a_protected_admin_fact():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    with pytest.raises(KnowledgeError) as e:
        s.fact_actions({"action": "propose", "kind": "relationship", "subject": ent(s, "xa-app01"),
                        "predicate": "depends_on", "object": "nope", "reason": "map edge", "actor": "Ana Editor"})
    assert e.value.http_status == 400
    out = s.fact_actions({"action": "propose", "kind": "relationship", "subject": ent(s, "xa-app01"),
                          "predicate": "depends_on", "object": ent(s, "xa-db02"), "reason": "drawn on the map",
                          "actor": {"name": "Ana Editor", "role": "kb_editor"}})
    f = s.fact(out["fact_id"])
    assert (f["evidence_class"], f["status"], f["method"], f["protected"]) == ("ADMIN_PROVIDED", "PENDING_REVIEW",
                                                                               "ADMIN", True)
    p = f["provenance"][0]
    assert (p["source"], p["actor"], p["reason"]) == ("admin", "Ana Editor", "drawn on the map") and p["ts"]
    assert s.db.execute("SELECT COUNT(*) FROM corrections WHERE fact_id = ?", (f["fact_id"],)).fetchone()[0] == 1
    v = s.create_draft("XA", "Eli Editor")
    assert f["fact_id"] in v["fact_ids"] and "Ana Editor" in v["editors"]
    s.validate_version(v["version_id"], "Val Validator")
    s.submit(v["version_id"], "Eli Editor")
    with pytest.raises(FourEyesError):  # holds kb_approver, but acted as editor on this version (Lara ruling 1)
        s.approve_version(v["version_id"], "Ana Editor")


def test_kb_batches_span_uploads_with_limits_and_close_on_processing_or_idle():
    s = make_store()
    a = s.upload(b"one", "a.txt", "txt", "Ana Editor", ["XA"])
    b = s.upload(b"two", "b.txt", "txt", "Ana Editor", ["XA"], batch_id=a["batch_id"])
    assert a["batch_id"] == b["batch_id"] and s.batch(a["batch_id"])["files"] == 2
    with pytest.raises(KnowledgeError):
        s.upload(b"x", "c.txt", "txt", "Eli Editor", ["XA"], batch_id=a["batch_id"])  # another uploader
    s.add_blocks(a["document_id"], [])
    s.process("XA", [a["document_id"]], "Ana Editor")
    assert s.batch(a["batch_id"])["status"] == "CLOSED"
    with pytest.raises(KnowledgeError):
        s.upload(b"three", "d.txt", "txt", "Ana Editor", ["XA"], batch_id=a["batch_id"])
    c = s.upload(b"four", "e.txt", "txt", "Ana Editor", ["XA"])
    s._clock.t += timedelta(minutes=61)
    assert s.batch(c["batch_id"])["closed_reason"] == "idle for 60 minutes"
    many = s.upload(b"f0", "f0.txt", "txt", "Ana Editor", ["XA"])
    for i in range(1, 50):
        s.upload(f"f{i}".encode(), f"f{i}.txt", "txt", "Ana Editor", ["XA"], batch_id=many["batch_id"])
    with pytest.raises(KnowledgeError):
        s.upload(b"f50", "f50.txt", "txt", "Ana Editor", ["XA"], batch_id=many["batch_id"])


def test_kb_consuming_country_raises_a_clarification_routed_to_the_owner():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    s.add_user("Xen Viewer", ["kb_viewer"], ["XB"])
    esb = ent(s, "rg-esb01")
    qid = s.raise_clarification({"name": "Xen Viewer", "role": "kb_viewer"}, "XB", [esb],
                                "Is rg-esb01 also used for XB card traffic?")
    q = next(c for c in s.clarifications("XA") if c["q_id"] == qid)
    assert q["country"] == "XA" and "routed to the owning country XA" in q["asked_reason"]
    raised = [a for a in s.audit_trail(object_id=str(qid)) if a["action"] == "clarification_raised"]
    assert raised and raised[0]["role"] == "kb_viewer" and raised[0]["country"] == "XB"
    with pytest.raises(KnowledgeError):  # an XA-only item is not XB's to ask about
        s.raise_clarification("Xen Viewer", "XB", [ent(s, "xa-db01")], "What is this?")
    with pytest.raises(RoleError):  # the consumer cannot answer for the owner
        s.answer(qid, "Dee Editor", "unknown")
    s.answer(qid, "Ana Editor", "unknown")


def test_kb_personal_data_value_is_dropped_row_kept_and_identifiers_with_digits_allowed():
    """KB-D5: e-mail and phone numbers never stored; the 6-digit rule only on free text and person fields,
    never on identifiers such as qz-perf-000000. Only the offending value is dropped (KB-D3)."""
    s = make_store()
    s.confirm_mapping(INV_COLS, INV_MAP, "Ana Editor", "XA")
    d = upload(s, "inv.xlsx", [table("t1", INV_COLS, [
        ["xa-x07", "server", "XA", "XA-DC1", "", "call 0790000000", "", "", "", ""],
        ["xa-x08", "server", "XA", "XA-DC1", "", "ops.lead@example.org", "", "", "", ""],
        ["qz-perf-000000", "server", "XA", "XA-DC1", "", "Perf Team", "", "", "", ""]])])
    run = s.process("XA", [d], "Ana Editor")
    rec = run["reconciliation"][0]
    items = [i for b in rec["blocks"] for i in b["items"]]
    assert [(i["reason_code"], i["locator"]["column"]) for i in items] == [("PERSONAL_DATA", "Owner Team")] * 2
    c = rec["counts"]
    assert c["read"] == c["accepted"] + c["rejected"] + c["skipped"] + c["unresolved"] and c["accepted"] == 3
    keys = {r[0] for r in s.db.execute("SELECT key FROM entities")}
    assert {"xa-x07", "xa-x08", "qz-perf-000000"} <= keys
    dump = " ".join(str(tuple(r)) for t in ("facts", "provenance", "entities") for r in s.db.execute(f"SELECT * FROM {t}"))
    assert "0790000000" not in dump and "example.org" not in dump


def test_kb_one_invalid_value_keeps_the_row_and_its_other_fields():
    """KB-D3: an unknown type flags that cell only; the row, its site, environment and status are kept."""
    s = make_store()
    s.confirm_mapping(INV_COLS, INV_MAP, "Ana Editor", "XA")
    d = upload(s, "inv.xlsx", [table("t1", INV_COLS, [
        ["xa-gw07", "API gateway", "XA", "XA-DC1", "active", "XA Ops Team", "", "", "", ""],
        ["xa-gw08", "server", "X1", "XA-DC1", "standby", "XA Ops Team", "", "", "", ""]])])
    run = s.process("XA", [d], "Ana Editor")
    rec = run["reconciliation"][0]
    items = [i for b in rec["blocks"] for i in b["items"]]
    assert [(i["outcome"], i["reason_code"], i["locator"]["column"]) for i in items] == [
        ("unresolved", "INVALID_VALUE", "Type"), ("unresolved", "INVALID_VALUE", "Country")]
    assert rec["counts"]["accepted"] == 2
    gw = ent(s, "xa-gw07")
    preds = {r[0]: r[1] for r in s.db.execute("SELECT predicate, value FROM facts WHERE subject = ?", (gw,))}
    assert json.loads(preds["declared_type"]) == "API gateway" and json.loads(preds["role"]) == "active"
    assert "located_in" in preds and "owner_team" in preds


def test_kb_ingest_ocr_text_block_labels_match_known_entities_only():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    n = s.db.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
    blk = {"block_id": "D-x:B0002", "kind": "text", "locator": {"page": 2}, "method": "OCR", "confidence": "LOW",
           "content": {"paragraphs": [{"index": 1, "text": "xa-db01", "locator": {"page": 2, "line": 1}},
                                      {"index": 2, "text": "xa-0O1", "locator": {"page": 2, "line": 2}},
                                      {"index": 3, "text": "xa-app0l depends on xa-db01", "locator": {"page": 2,
                                                                                                    "line": 3}}],
                       "text": "xa-db01\nxa-0O1\nxa-app0l depends on xa-db01"}}
    d = upload(s, "scan.png", [blk])
    run = s.process("XA", [d], "Ana Editor")
    codes = [i["reason_code"] for b in run["reconciliation"][0]["blocks"] for i in b["items"]]
    assert codes == ["OCR_LABEL_ONLY", "OCR_IDENTIFIER_UNVERIFIED", "OCR_IDENTIFIER_UNVERIFIED"]
    assert s.db.execute("SELECT COUNT(*) FROM entities").fetchone()[0] == n and not s.merge_proposals()
    assert len(s.candidates("XA")) == 2


# --- Tala's run: order independence, refusal reasons, per-country document scope -------------------------------------
SVC_COLS = ["Service ID", "Owner Team"]
SVC_MAP = {"entity_type": "technical_service", "columns": {"Service ID": "id", "Owner Team": "attr:owner_team"}}


def mixed_docs(s):
    s.confirm_mapping(INV_COLS, INV_MAP, "Ana Editor", "XA")
    s.confirm_mapping(SVC_COLS, SVC_MAP, "Ana Editor", "XA")
    inv = upload(s, "inv.xlsx", [table("t1", INV_COLS, [
        ["xa-web01", "server", "XA", "XA-DC1", "", "XA Ops Team", "", "", "", ""],
        ["xa-db01", "db_instance", "XA", "XA-DC1", "active", "XA DBA Team", "", "", "", ""],
        ["xa-db02", "db_instance", "XA", "XA-DC1", "standby", "XA DBA Team", "", "", "", ""]])])
    svc = upload(s, "services.xlsx", [table("t1", SVC_COLS, [["xa-auth09", "XA Identity Team"]])])
    arch = upload(s, "arch.docx", [{"block_id": "b1", "kind": "text", "locator": {"section": "Flows"},
                                    "method": "PARSE", "content": {"paragraphs": [
                                        {"index": 1, "text": "xa-web01 calls xa-auth09.",
                                         "locator": {"section": "Flows", "paragraph": 1}}],
                                        "text": "xa-web01 calls xa-auth09."}}])
    scan = upload(s, "scan.png", [{"block_id": "b1", "kind": "text", "locator": {"image": 1}, "method": "OCR",
                                   "content": {"paragraphs": [
                                       {"index": 1, "text": "xa-web01 depends on xa-db01",
                                        "locator": {"image": 1, "line": 1}},
                                       {"index": 2, "text": "xa-db02", "locator": {"image": 1, "line": 2}}],
                                       "text": "xa-web01 depends on xa-db01\nxa-db02"}}])
    dns = upload(s, "dns.xlsx", [table("t1", INV_COLS, [  # the FQDN form of an inventoried host (I-1 first label)
        ["xa-db01.xa.example", "db_instance", "XA", "XA-DC1", "", "XA DBA Team", "", "", "", ""],
        ["xa-mq01.xa.example", "middleware", "XA", "XA-DC1", "", "XA Ops Team", "", "", "", ""]])])
    return [inv, svc, arch, scan, dns]


def state(s):
    facts = sorted(tuple(r) for r in s.db.execute(
        "SELECT fact_id, kind, subject, predicate, object, value, attributes, evidence_class, method, status "
        "FROM facts WHERE status != 'REJECTED'"))
    ents = sorted(tuple(r) for r in s.db.execute(
        "SELECT entity_id, type, subtype, country FROM entities WHERE merged_into IS NULL"))
    held = s.db.execute("SELECT COUNT(*) FROM candidates WHERE status = 'PENDING_REVIEW'").fetchone()[0]
    return facts, ents, held


def test_kb_any_processing_order_gives_the_same_facts_and_entity_ids():
    from itertools import permutations
    seen = set()
    for order in permutations(range(5)):
        s = make_store()
        docs = mixed_docs(s)
        for i in order:  # one run per document, in this order
            s.process("XA", [docs[i]], "Ana Editor")
        seen.add(repr(state(s)))
    s = make_store()
    docs = mixed_docs(s)
    s.process("XA", docs, "Ana Editor")  # and all in one run
    seen.add(repr(state(s)))
    assert len(seen) == 1
    facts, ents, held = state(s)
    assert held == 0  # the OCR identifiers matched the inventory, whatever came first
    svc = s.db.execute("SELECT entity_id FROM entities WHERE key = 'xa-auth09' AND merged_into IS NULL").fetchone()[0]
    assert s.db.execute("SELECT type FROM entities WHERE entity_id = ?", (svc,)).fetchone()[0] == "technical_service"
    assert any(f[3] == "calls" and f[4] == svc and f[7] == "INFERRED" for f in facts)
    assert any(f[3] == "depends_on" and f[8] == "OCR" and f[7] == "INFERRED" for f in facts)
    # primary identifier by rule: the shortest documented form; a FQDN seen alone stays the primary
    prim = {r[0] for r in s.db.execute("SELECT primary_id FROM entities WHERE merged_into IS NULL")}
    assert "xa-db01" in prim and "xa-db01.xa.example" not in prim and "xa-mq01.xa.example" in prim


def test_kb_each_refusal_states_its_own_rule():
    s = make_store()
    d1, d2 = xa_docs(s)
    s.process("XA", [d1, d2], "Ana Editor")
    v = s.create_draft("XA", "Ana Editor")
    with pytest.raises(FourEyesError, match=r"cannot validate it.*R-1"):
        s.validate_version(v["version_id"], "Ana Editor")
    s.validate_version(v["version_id"], "Val Validator")
    s.submit(v["version_id"], "Ana Editor")
    with pytest.raises(FourEyesError, match=r"cannot approve it \(four-eyes\)"):
        s.approve_version(v["version_id"], "Ana Editor")
    s.approve_version(v["version_id"], "Ben Approver")
    with pytest.raises(FourEyesError, match=r"cannot activate it \(AP-4"):
        s.activate(v["version_id"], "Ana Editor")
    s.activate(v["version_id"], "Ben Approver")
    v2 = approve_active(s, "XA", "Eli Editor", "Ben Approver")
    with pytest.raises(FourEyesError, match=r"cannot roll back to it \(AP-4"):
        s.rollback(v["version_id"], "Ana Editor", "restore")
    assert v2["status"] == "ACTIVE"


def test_kb_same_document_from_another_country_adds_its_own_scope():
    s = make_store()
    blocks = [table("t1", APP_COLS, [["APP-XA-PAY", "Payments", "TIER1", "yes", "XA Team", "oncall-xa-pay", ""]])]
    content = json.dumps(blocks, sort_keys=True).encode()
    a = s.upload(content, "Regional design.docx", "json", "Ana Editor", ["XA"], ["APP-XA-PAY"])
    s.add_blocks(a["document_id"], blocks)
    before = s.document(a["document_id"])["scopes"]
    b = s.upload(content, "Regional design.docx", "json", "Dee Editor", ["XB"], ["APP-XB-PAY"])
    assert b["duplicate"] and b["scope_added"] == ["XB"] and "scope XB added" in b["message"]
    d = s.document(a["document_id"])
    assert d["countries"] == ["XA", "XB"]
    assert [x for x in d["scopes"] if x["country"] == "XA"] == before  # XA's link unchanged
    xb = next(x for x in d["scopes"] if x["country"] == "XB")
    assert (xb["added_by"], xb["applications"]) == ("Dee Editor", ["APP-XB-PAY"])
    assert s.document(a["document_id"], "XB")["applications"] == ["APP-XB-PAY"]
    again = s.upload(content, "Regional design.docx", "json", "Dee Editor", ["XB"])
    assert again["scope_added"] == [] and again["message"] == "already uploaded"
    s.confirm_mapping(APP_COLS, APP_MAP, "Dee Editor", "XB")
    run = s.process("XB", [a["document_id"]], "Dee Editor")  # XB may now process it; nothing re-extracted
    assert run["reconciliation"][0]["counts"]["read"] == 1
    assert s.db.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 1
