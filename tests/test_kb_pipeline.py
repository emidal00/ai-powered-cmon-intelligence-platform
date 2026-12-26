"""Real files end to end (kb-contract v2 section 1): xlsx + docx + pdf + csv for one synthetic application,
through cmon.kb.ingest, mapping proposals confirmed by a person, processing, validation, four-eyes approval and
activation, to ActiveKB and the compiled reference. Synthetic data only."""
from __future__ import annotations

import pytest

from kb_fixtures import make_docx, make_pdf, make_xlsx
from cmon.kb.ingest import Ocr
from cmon.kb.model import KnowledgeStore, active_kb
from cmon.kb.model.pipeline import confirm_proposal, ingest_files, mapping_proposals

try:
    import pypdf  # noqa: F401
    HAS_PYPDF = True
except ImportError:  # pragma: no cover
    HAS_PYPDF = False
NO_OCR = Ocr(enabled=False)


def files():
    inv = make_xlsx([{"name": "Servers", "rows": [
        ["Hostname", "Type", "Site", "Owner Team", "Application ID", "OS Version", "Contact Email"],
        ["xa-web01", "server", "XA-DC1", "XA Ops Team", "APP-XA-SHOP", "9.2", "ops@example.org"],
        ["xa-db01", "database", "XA-DC1", "XA DBA Team", "APP-XA-SHOP", "19c", "dba@example.org"],
        ["xa-db02", "database", "XA-DC2", "XA DBA Team", "APP-XA-SHOP", "19c", ""]]}])
    arch = make_docx([("title", "Shop architecture (synthetic)"), ("h1", "1 Application"),
                      ("table", [["Application ID", "Application Name", "Criticality", "Customer Facing",
                                  "Owner Team", "On-call"],
                                 ["APP-XA-SHOP", "Shop", "TIER1", "yes", "XA Shop Team", "oncall-xa-shop"]], {}),
                      ("h1", "2 Flows"), ("p", "The web tier xa-web01 depends on xa-db01."),
                      ("p", "xa-web01 calls xa-pay07 for card payments."),
                      ("p", "Escalate to the duty manager on 0790000000."),
                      ("p", "General remarks without statements.")])
    dr = make_pdf([[("text", 72, 720, "Resilience (synthetic)", 14),
                    ("text", 72, 690, "xa-db01 fails over to xa-db02 (active/standby).", 10)]])
    mon = ("Monitoring Tool,Alert Severity,CMON Severity,Recovery Term\n"
           "netwatch,sev1,CRITICAL,queue drained\nnetwatch,sev3,MINOR,\n").encode()
    return [("XA inventory.xlsx", inv, None), ("XA shop architecture.docx", arch, None),
            ("XA DR.pdf", dr, None), ("XA monitoring.csv", mon, None)]


def store():
    s = KnowledgeStore()
    s.add_user("Ana Editor", ["kb_editor"], ["XA"])
    s.add_user("Val Validator", ["kb_validator"], ["XA"])
    s.add_user("Ben Approver", ["kb_approver"], ["XA"])
    return s


@pytest.mark.skipif(not HAS_PYPDF, reason="optional extra kb (pypdf) not installed")
def test_kb_real_files_end_to_end_to_active_kb():
    s = store()
    out = ingest_files(s, files(), "Ana Editor", ["XA"], ocr=NO_OCR, auto=False)
    assert out["batch_id"] and [d["status"] for d in out["documents"]] == ["uploaded"] * 4
    docs = {d["name"]: d for d in out["documents"]}
    inv = docs["XA inventory.xlsx"]["mapping_proposals"][0]
    assert inv["mapping"]["entity_type"] == "ci" and inv["mapping"]["columns"]["Hostname"] == "id"
    assert inv["mapping"]["columns"]["OS Version"] == "out_of_scope"
    assert inv["mapping"]["columns"]["Contact Email"] == "out_of_scope"
    # manual path (optional since SD-13a, auto=False): nothing is processed until a person confirms each mapping
    run0 = s.process("XA", [d["document_id"] for d in out["documents"]], "Ana Editor")
    inv_items = next(r for r in run0["reconciliation"] if r["document"] == "XA inventory.xlsx")
    assert {i["reason_code"] for b in inv_items["blocks"] for i in b["items"]} == {"NO_MAPPING"}
    for d in out["documents"]:
        for p in mapping_proposals(s, d["document_id"]):
            fix = {"Type": "subtype"} if p["mapping"]["entity_type"] == "ci" else {}
            confirm_proposal(s, d["document_id"], p["block_id"], "Ana Editor", "XA", columns=fix)
    run = s.process("XA", [d["document_id"] for d in out["documents"]], "Ana Editor", reprocess=True)
    for doc in run["reconciliation"]:
        c = doc["counts"]
        assert c["read"] == c["accepted"] + c["rejected"] + c["skipped"] + c["unresolved"]
    arch = next(r for r in run["reconciliation"] if r["document"] == "XA shop architecture.docx")
    codes = [i["reason_code"] for b in arch["blocks"] for i in b["items"]]
    assert "PERSONAL_DATA" in codes and "STATEMENT_NOT_EXTRACTED" in codes
    # no personal data, versions or e-mails anywhere in the store
    dump = "\n".join(str(tuple(r)) for t in ("facts", "provenance", "entities") for r in s.db.execute(f"SELECT * FROM {t}"))
    assert "0790000000" not in dump and "@example.org" not in dump and "19c" not in dump
    # text rules: INFERRED, with the paragraph locator; the unknown xa-pay07 gives one question
    rel = s.db.execute("SELECT fact_id FROM facts WHERE method = 'TEXT_RULE' AND predicate = 'failover_of'").fetchone()
    f = s.fact(rel["fact_id"])
    assert f["evidence_class"] == "INFERRED" and f["attributes"] == {"mode": "active_standby"}
    assert f["provenance"][0]["page"] == 1
    assert [q for q in s.clarifications("XA") if "xa-pay07" in q["question"]]
    # an editor confirms the text-rule facts (INFERRED -> DOCUMENTED); then the version
    inferred = [r["fact_id"] for r in s.db.execute("SELECT fact_id FROM facts WHERE evidence_class = 'INFERRED' "
                                                    "AND status = 'PENDING_REVIEW' AND predicate != 'alias'")]
    s.confirm(inferred, {"name": "Ana Editor", "role": "kb_editor"})
    v = s.create_draft("XA", {"name": "Ana Editor", "role": "kb_editor"})
    s.validate_version(v["version_id"], {"name": "Val Validator", "role": "kb_validator"})
    s.submit(v["version_id"], {"name": "Ana Editor", "role": "kb_editor"})
    s.approve_version(v["version_id"], {"name": "Ben Approver", "role": "kb_approver"})
    s.activate(v["version_id"], {"name": "Ben Approver", "role": "kb_approver"}, reason="first version")
    kb = active_kb(s, "XA")
    ids = {e["identifiers"]["primary"]: e for e in kb.entities()}
    assert {"xa-web01", "xa-db01", "xa-db02", "APP-XA-SHOP"} <= set(ids)
    assert ids["xa-db01"]["subtype"] == "db_instance" and "os_version" not in ids["xa-db01"]["attributes"]
    assert any(n["type"] == "failover_of" for n in kb.neighbours(ids["xa-db02"]["entity_id"]))
    assert kb.monitoring_vocabulary()["netwatch"] == {"severity_map": {"sev1": "CRITICAL", "sev3": "MINOR"},
                                                      "recovery_terms": ["queue drained"]}
    ref = kb.reference()
    assert ref.catalogue is not None, kb.reference_exclusions
    appr = ref.catalogue.approval if hasattr(ref.catalogue, "approval") else None
    assert ref.catalogue.application("APP-XA-SHOP") is not None
    assert appr is None or (appr["validated_by"], appr["approved_by"]) == ("Val Validator", "Ben Approver")
    # monitoring vocabulary reaches vocabulary_for: the recovery term applies to that tool's alerts only
    from datetime import datetime, timezone
    from cmon.classify import classify
    from cmon.grouping import vocabulary_for
    from cmon.models import Alert, Category, Severity
    from cmon.classify import EventType

    def alert(src):
        return Alert("A-1", datetime(2026, 12, 26, 8, tzinfo=timezone.utc), "XA", "xa-web01", src,
                     Category.SERVER, Severity.INFO, "Queue drained on xa-web01")
    with_kb = classify(alert("netwatch"), vocabulary_for(alert("netwatch"), {"XA": ref})).event_type
    other_tool = classify(alert("othermon"), vocabulary_for(alert("othermon"), {"XA": ref})).event_type
    no_kb = classify(alert("netwatch"), vocabulary_for(alert("netwatch"), None)).event_type
    assert with_kb is EventType.RECOVERY and other_tool is not EventType.RECOVERY and no_kb is not EventType.RECOVERY


def test_kb_reupload_of_real_file_is_already_uploaded_and_cache_persists(tmp_path):
    p = str(tmp_path / "kb.sqlite")
    s = KnowledgeStore(p)
    s.add_user("Ana Editor", ["kb_editor"], ["XA"])
    f = files()[0]
    first = ingest_files(s, [f], "Ana Editor", ["XA"], ocr=NO_OCR)
    s.close()
    s2 = KnowledgeStore(p)
    again = ingest_files(s2, [f], "Ana Editor", ["XA"], ocr=NO_OCR)
    assert again["documents"][0]["status"] == "already uploaded"
    assert again["documents"][0]["document_id"] == first["documents"][0]["document_id"]
    assert again["documents"][0]["upload"]["re_upload"] is True  # the persisted registry remembers
    assert s2.db.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 1
    assert s2.db.execute("SELECT COUNT(*) FROM extraction_cache").fetchone()[0] == 1
