"""SD-14 consolidation (Omar): legacy files into the KB, KB-first precedence, and the Owner's acceptance scenario.

Test names carry the criterion they cover:
- C1 legacy import (DOCUMENTED, legacy provenance, admin upload of the JSON files, idempotent, governance untouched)
- C2 precedence (active KB wins, legacy fills only what the KB does not hold, no KB = unchanged)
- C3 acceptance (unseen application uploaded as xlsx/csv, auto-activated, alert associated; update; rollback)
- C4 four domains (the KB holds no alerts or readings; linked by identities only)
Synthetic data only.
"""
from __future__ import annotations

import json

import pytest

import cmon.kb
from cmon.kb import acceptance
from cmon.kb.consolidate import import_legacy, kb_reference, legacy_files, upload_and_activate
from cmon.kb.model import KnowledgeStore, active_kb
from cmon.kb.model.pipeline import ingest_files
from cmon.reference import default_reference_root, load_country_reference

ROOT = default_reference_root()
ADMIN = "Ada Admin"


def store(*countries: str) -> KnowledgeStore:
    s = KnowledgeStore()
    s.add_user(ADMIN, ["kb_editor", "kb_approver"], list(countries or ("XA",)))
    return s


@pytest.fixture
def configured():
    """Configure cmon.kb with a store for one test; restore whatever was there."""
    before = cmon.kb._STORE
    holder = {}

    def use(s):
        holder["s"] = s
        cmon.kb.configure(s)
        return s
    yield use
    cmon.kb.configure(before)


def counts(s: KnowledgeStore) -> dict:
    return {t: s.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("documents", "facts", "entities", "kb_versions", "provenance")}


def catalogue_view(ref):
    c = ref.catalogue
    return ({k: c._apps[k] for k in sorted(c._apps)}, c.components(), c._deps, c._services, dict(c.data_centers))


# --- C1 legacy import -------------------------------------------------------------------------------------------
def test_c1_legacy_import_facts_are_documented_with_legacy_file_and_path_provenance():
    s = store()
    out = import_legacy(s, "XA", ADMIN)
    assert out["run"]["activated"] and out["run"]["version_id"] == "KB-XA-v1"
    kb = active_kb(s, "XA")
    assert kb.facts() and {f["evidence_class"] for f in kb.facts()} == {"DOCUMENTED"}
    comp = next(e for e in kb.entities() if e["identifiers"]["primary"] == "mb-db-01")
    name = next(f for f in kb.facts() if f["subject"] == comp["entity_id"] and f["predicate"] == "name")
    p = name["provenance"][0]
    legacy = json.loads((ROOT / "XA" / "catalogue.json").read_text())
    idx = [c["resource_id"] for c in legacy["components"]].index("mb-db-01")
    assert (p["document"], p["section"], p["path"]) == ("XA/catalogue.json", "$.components", f"$.components[{idx}]")
    cond = next(f for f in kb.facts() if f["predicate"] == "dictionary_entry"
                and f["value"]["key"] == "db_conn_pool_exhausted")
    assert cond["provenance"][0]["document"] == "XA/dictionaries/DICT-XA-MB.json"
    assert cond["provenance"][0]["path"].startswith("$.conditions[")


def test_c1_legacy_import_is_idempotent_no_duplicates():
    s = store()
    import_legacy(s, "XA", ADMIN)
    first = counts(s)
    again = import_legacy(s, "XA", ADMIN)
    assert {d["status"] for d in again["upload"]["documents"]} == {"already uploaded"}
    assert again["run"]["activated"] is False and again["run"]["reason"] == "nothing new to activate"
    assert counts(s) == first


def test_c1_legacy_import_leaves_policies_review_profiles_and_thresholds_file_based():
    names = [n for n, _, _ in legacy_files("XA")]
    assert names == ["XA/catalogue.json", "XA/dictionaries/DICT-XA-MB.json", "XA/dictionaries/DICT-XA-RPT.json",
                     "XA/sources.json"]
    s = store()
    out = import_legacy(s, "XA", ADMIN)
    src = next(r for r in out["run"]["reconciliation"] if r["document"] == "XA/sources.json")
    assert {x["column"] for x in src["not_extracted"]} == {"expected_reporting_interval_minutes", "stateless"}
    assert not s.db.execute("SELECT 1 FROM facts WHERE predicate LIKE '%interval%' OR predicate = 'stateless'").fetchone()
    assert {e["identifiers"]["primary"] for e in active_kb(s, "XA").entities("monitoring_tool")} >= {"apm-agent", "db-mon"}


def test_c1_admin_upload_of_legacy_json_is_classified_and_runs_automatically():
    s = store()
    files = [(n, d, m) for n, d, m in legacy_files("XA") if n.endswith("catalogue.json")]
    up = ingest_files(s, files, ADMIN, ["XA"])
    doc = up["documents"][0]
    meta = s.db.execute("SELECT suggestion FROM document_meta WHERE document_id = ?", (doc["document_id"],)).fetchone()
    assert json.loads(meta["suggestion"])["document_class"] == "legacy_catalogue"
    assert doc["mapping_proposals"] == []  # the schema fixes every column: nothing to confirm
    assert up["auto"]["versions"] == {"XA": "KB-XA-v1"}  # the administrator's upload alone ran it (SD-13a)
    out = upload_and_activate(s, files, ADMIN, "XA")  # same bytes: already uploaded, nothing new
    assert out["run"]["version_id"] == "KB-XA-v1" and out["run"]["held"] == []


def test_c1_governance_file_uploaded_to_kb_is_listed_not_stored():
    s = store()
    pol = (ROOT / "XA" / "policies.json").read_bytes()
    out = upload_and_activate(s, [("XA policies.json", pol, None)], ADMIN, "XA")
    assert any(f["kind"] == "governance_file" for f in out["upload"]["documents"][0]["flags"])
    assert out["run"]["activated"] is False and counts(s)["facts"] == 0


def test_c1_invalid_legacy_file_is_rejected_with_its_reason():
    s = store("XB")
    bad = json.loads((ROOT / "XB" / "catalogue.json").read_text())
    bad["components"][0]["category"] = "mainframe"
    out = upload_and_activate(s, [("bad catalogue.json", json.dumps(bad).encode(), None)], ADMIN, "XB")
    flags = out["upload"]["documents"][0]["flags"]
    assert [f["reason_code"] for f in flags] == ["INVALID_VALUE"] and "category" in flags[0]["reason"]
    assert counts(s)["facts"] == 0


# --- C2 precedence ----------------------------------------------------------------------------------------------
def test_c2_no_kb_reference_is_unchanged(configured):
    legacy = load_country_reference(ROOT, "XA")
    configured(store())  # a store with no active version for XA
    again = load_country_reference(ROOT, "XA")
    assert again.catalogue.content_hash == legacy.catalogue.content_hash
    assert not hasattr(again, "kb_version") and kb_reference("XA") is None


def test_c2_imported_legacy_knowledge_is_functionally_equivalent(configured):
    from cmon.intelligence import analyse
    from cmon.mobile_scenario import load_bundle
    legacy = load_country_reference(ROOT, "XA")
    s = configured(store())
    import_legacy(s, "XA", ADMIN)
    kbref = load_country_reference(ROOT, "XA")
    assert kbref.kb_version.startswith("KB-XA-v1") and kbref.kb_exclusions == []
    assert catalogue_view(kbref) == catalogue_view(legacy)
    for did, d in legacy.dictionaries.items():
        k = kbref.dictionaries[did]
        assert (k.conditions, k.recovery_phrases, k.problem_phrases, dict(k.synonyms), k.noise_words) == \
            (d.conditions, d.recovery_phrases, d.problem_phrases, dict(d.synonyms), d.noise_words)
    b = load_bundle("T2", "base")
    xa = [a for a in b.alerts if a.country == "XA"]
    beats = [h for h in b.heartbeats if h.country == "XA"]
    r1 = analyse(xa, beats, {"XA": legacy}, {"XA": b.as_of["XA"]})["XA"]
    r2 = analyse(xa, beats, {"XA": kbref}, {"XA": b.as_of["XA"]})["XA"]
    assert [g.group_id for g in r1.groups] == [g.group_id for g in r2.groups]
    assert [s.affected_application_details for s in r1.assessments] == \
        [s.affected_application_details for s in r2.assessments]


def test_c2_active_kb_fact_wins_over_legacy_file_and_legacy_fills_the_rest(configured):
    s = configured(store())
    sheet = ("Application ID,Application Name,Criticality,Customer Facing,Owner Team,On-call\n"
             "APP-XA-MB,Mobile Banking (synthetic),TIER3,yes,XA Mobile App Support,oncall-xa-mobile-app\n").encode()
    out = upload_and_activate(s, [("XA apps.csv", sheet, None)], ADMIN, "XA")
    assert out["run"]["activated"]
    ref = load_country_reference(ROOT, "XA")
    app = ref.catalogue.application("APP-XA-MB")
    assert app.criticality == "TIER3"  # the KB
    legacy_doc = json.loads((ROOT / "XA" / "catalogue.json").read_text())
    assert legacy_doc["applications"][0]["criticality"] == "TIER1"  # the file still says TIER1, unchanged
    assert app.dictionary_id == "DICT-XA-MB" and app.customer_impact_evidence_fields  # filled from legacy
    assert ref.catalogue.component("mb-db-01") is not None  # legacy components kept


def test_c2_conflicting_documents_are_held_for_the_administrator_not_settled_by_a_file(configured):
    s = configured(store())
    import_legacy(s, "XA", ADMIN)
    sheet = ("Application ID,Application Name,Criticality,Customer Facing,Owner Team,On-call\n"
             "APP-XA-RPT,Reporting renamed (synthetic),TIER2,no,XA Reporting Team,oncall-xa-reporting\n").encode()
    out = upload_and_activate(s, [("XA reporting.csv", sheet, None)], ADMIN, "XA")
    assert any("APP-XA-RPT: name: sources disagree" in q["question"] for q in out["run"]["held"])
    ref = load_country_reference(ROOT, "XA")
    assert ref.catalogue.application("APP-XA-RPT").name != "Reporting renamed (synthetic)"  # held, not activated


# --- C3 acceptance (Owner's essential scenario) ------------------------------------------------------------------
def test_c3_unseen_application_from_xlsx_csv_is_auto_activated_and_alert_associated():
    steps = {st["step"].split(" ")[0]: st for st in acceptance.run()}
    assert steps["1"]["ph-db-01"] == []
    assert steps["2"]["documents"] == ["uploaded"] * 3 and steps["2"]["activated"] and steps["2"]["held"] == 0
    assert steps["3"]["ph-db-01"] == ["APP-XA-PAYHUB"]
    assert steps["3"]["legacy files unchanged"] is True
    assert steps["3"]["legacy applications kept"] == ["APP-XA-BKP", "APP-XA-MB", "APP-XA-RPT"]


def test_c3_update_is_reflected_in_analysis_and_rollback_reverts_it():
    steps = {st["step"].split(" ")[0]: st for st in acceptance.run()}
    assert steps["4"]["activated"] and steps["4"]["version"] == "KB-XA-v2"
    assert steps["4"]["ph-mq-01"] == ["APP-XA-PAYHUB"]
    assert steps["5"]["active"] == "KB-XA-v1" and steps["5"]["ph-mq-01"] == []
    assert steps["5"]["ph-db-01"] == ["APP-XA-PAYHUB"] and steps["5"]["legacy files unchanged"] is True


def test_c3_acceptance_is_deterministic():
    strip = lambda steps: json.dumps(steps, sort_keys=True)  # noqa: E731
    assert strip(acceptance.run()) == strip(acceptance.run())


def test_c3_country_without_legacy_files_gets_its_reference_from_the_kb(configured):
    s = configured(store("XC"))
    apps = ("Application ID,Application Name,Criticality,Customer Facing,Owner Team,On-call\n"
            "APP-XC-LEDGER,Ledger (synthetic),TIER2,no,XC Ledger Team,oncall-xc-ledger\n").encode()
    inv = ("Hostname,CI Type,Site,Owner Team,Application ID,IP Address\n"
           "xc-led-db01,database,XC-DC1,XC Ledger Team,APP-XC-LEDGER,198.51.100.7\n").encode()
    out = upload_and_activate(s, [("XC apps.csv", apps, None), ("XC inventory.csv", inv, None)], ADMIN, "XC")
    assert out["run"]["activated"]
    assert not (ROOT / "XC").exists()
    ref = kb_reference("XC")
    assert [a.application_id for a in ref.catalogue.applications_of("xc-led-db01")] == ["APP-XC-LEDGER"]


# --- C4 four domains --------------------------------------------------------------------------------------------
def test_c4_kb_holds_no_alerts_or_readings_and_links_by_identity_only():
    s = store()
    acceptance.run(s)
    dump = "\n".join(str(tuple(r)) for t in ("facts", "entities", "provenance") for r in s.db.execute(f"SELECT * FROM {t}"))
    assert "PH-A-0001" not in dump and "Connection pool exhausted" not in dump  # no Actual Alerts in the KB
    assert not s.db.execute("SELECT 1 FROM facts WHERE predicate IN ('threshold', 'reading', 'metric_value')").fetchone()
    # the link is the identity: the alert's resource_id is the KB component's primary identifier
    assert s.db.execute("SELECT 1 FROM entities WHERE primary_id = 'ph-db-01'").fetchone()


# --- Q4: KB dependencies reach analysis (generic depends_on) ----------------------------------------------------
ORDER_APP = ("Application ID,Application Name,Criticality,Customer Facing,Owner Team,On-call\n"
             "APP-XA-ORD,Ordering (synthetic),TIER2,yes,XA Ordering Team,oncall-xa-ordering\n").encode()
ORDER_INV = ("Hostname,CI Type,Site,Owner Team,Application ID,IP Address\n"
             "ord-web-01,server,XA-DC1,XA Ordering Team,APP-XA-ORD,203.0.113.10\n"
             "ord-db-01,database,XA-DC1,XA Data Team,,203.0.113.11\n").encode()
ORDER_DEPS = "Source,Target,Port\nord-web-01,ord-db-01,5432\n".encode()  # no type column: the generic dependency


def test_q4_depends_on_is_a_generic_runtime_dependency_type():
    from cmon.reference import DEPENDENCY_TYPES, EDGE_CLASS, PHYSICAL_TYPES
    assert "depends_on" in DEPENDENCY_TYPES and EDGE_CLASS["depends_on"] == EDGE_CLASS["calls"] == "runtime"
    assert "depends_on" not in PHYSICAL_TYPES


def test_q4_alert_on_a_dependency_target_reaches_the_dependent_application_through_the_kb(configured):
    from datetime import datetime, timezone
    from cmon.models import Alert, Category, Severity
    from cmon.web.portal import PortalData
    s = configured(store())
    out = upload_and_activate(s, [("XA ord apps.csv", ORDER_APP, None), ("XA ord inventory.csv", ORDER_INV, None),
                                  ("XA ord flows.csv", ORDER_DEPS, None)], ADMIN, "XA")
    assert out["run"]["held"] == [], out["run"]["held"]
    ref = kb_reference("XA")
    assert [(d.from_id, d.to_id, d.type) for d in ref.catalogue._deps if d.from_id == "ord-web-01"] == \
        [("ord-web-01", "ord-db-01", "depends_on")]
    assert ref.catalogue.applications_of("ord-db-01") == ()  # not itself a component of the application
    a = Alert("ORD-A-1", datetime(2026, 12, 26, 9, tzinfo=timezone.utc), "XA", "ord-db-01", "db-mon",
              Category.DATABASE, Severity.MAJOR, "Connection pool exhausted on ord-db-01")
    rep = PortalData.from_alerts([a], "upload", "XA").report
    got = sorted({(d["application_id"], d["relation"]) for st in rep.assessments
                  for d in st.affected_application_details})
    assert got == [("APP-XA-ORD", "dependant")]


# --- Q5: the KB approval record; JSON files keep the three-person check ------------------------------------------
def _catalogue(sub, val, app):
    return {"schema": "cmon.catalogue/1", "country": "XA", "version": 1,
            "approval": {"status": "APPROVED", "submitted_by": sub, "validated_by": val, "approved_by": app,
                         "approved_at": "2026-12-26T10:00:00Z", "change_reason": "synthetic boundary test"},
            "data_centers": [], "applications": [], "business_services": [],
            "components": [{"resource_id": "bnd-01", "name": "bnd-01", "category": "server", "role": "other",
                            "data_center": "", "application_ids": [], "owner_team": None, "oncall_ref": None,
                            "monitored_by": []}], "dependencies": []}


def test_q5_json_catalogue_file_signed_by_two_people_is_still_rejected(tmp_path):
    from cmon.reference import ReferenceDataError, load_reference_dir, reference_from_documents
    assert reference_from_documents("XA", catalogue=_catalogue("Ana", "Eli", "Ben")).catalogue is not None
    for two in (_catalogue("Ana", "Eli", "Ana"), _catalogue("Ana", "ana", "Ben")):
        with pytest.raises(ReferenceDataError, match="three distinct people"):
            reference_from_documents("XA", catalogue=two)
    (tmp_path / "XA").mkdir()
    (tmp_path / "XA" / "catalogue.json").write_text(json.dumps(_catalogue("Ana", "Eli", "Ana")))
    with pytest.raises(ReferenceDataError, match="three distinct people"):
        load_reference_dir(tmp_path)


def test_q5_a_legacy_file_claiming_the_kb_record_is_left_out_during_the_merge(configured):
    from cmon.kb.model.active import kb_approval
    s = configured(store())
    upload_and_activate(s, [(n, acceptance.sample(n), None) for n in acceptance.FIRST], ADMIN, "XA")
    fake = _catalogue("Ana", "Eli", "Ben")
    fake["approval"] = kb_approval(s.active_version("XA"))
    from cmon.kb.consolidate import with_active_kb
    ref = with_active_kb("XA", {"catalogue": fake})
    assert ref.catalogue.component("bnd-01") is None and ref.catalogue.application("APP-XA-PAYHUB") is not None
    assert any("three-person check" in n["reason"] for n in ref.kb_exclusions)


def test_q5_merged_reference_records_the_real_administrator_and_no_pseudo_signatures(configured, monkeypatch):
    from cmon.kb.model import active as A
    seen = []
    real = A.compose_reference

    def spy(country, catalogue, **docs):
        seen.append([(catalogue or {}).get("approval")] + [d["approval"] for d in docs.get("dictionaries") or ()])
        return real(country, catalogue, **docs)
    monkeypatch.setattr(A, "compose_reference", spy)
    s = configured(store())
    s.add_user("Solo Admin", ["kb_editor", "kb_approver"], ["XA"])
    import_legacy(s, "XA", "Solo Admin")
    ref = load_country_reference(ROOT, "XA")
    v = s.active_version("XA")
    assert ref.catalogue.application("APP-XA-MB") is not None and ref.kb_exclusions == []
    recs = [r for call in seen for r in call if r]
    assert recs and all(r["approval"] == "kb_administrator (SD-13/13a)" and r["kb_version"] == v["version_id"]
                        for r in recs)
    people = {r[k] for r in recs for k in ("submitted_by", "approved_by", "activated_by", "validated_by") if k in r}
    assert people <= {"Solo Admin", v["activated_by"], v["approved_by"], v.get("validated_by")} - {None}
    assert not any(" by " in p or "check" in p for p in people)  # no descriptive pseudo-names
