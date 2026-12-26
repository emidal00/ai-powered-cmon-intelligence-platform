"""SD-14 acceptance scenario: an unseen application reaches analysis through the Knowledge Base alone.

    python -m cmon.kb.acceptance            # in-memory store, prints each step
    python -m cmon.kb.acceptance --store kb.sqlite

Steps (synthetic files in ``cmon/kb/samples/consolidation``):

1. Before: the alert on ``ph-db-01`` is analysed with no KB; no application is associated.
2. Upload the application sheet (CSV), the components workbook (XLSX) and the dependencies (CSV) through the
   upload path (``ingest_files``); the automatic run (SD-13a) activates the clearly supported facts.
3. The same alert, through the web app's analysis of uploaded alerts (``PortalData.from_alerts``), is now
   associated with ``APP-XA-PAYHUB``. The legacy ``reference_data`` files are byte-for-byte unchanged and the
   legacy applications are still there (legacy fills what the KB does not hold).
4. An update (a components workbook adding ``ph-mq-01``) activates a new version: an alert on ``ph-mq-01`` is
   now associated too.
5. A rollback to the first version reverts it: ``ph-mq-01`` is no longer associated; ``ph-db-01`` still is.

Standard library only; no network; the same output on every run.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib import resources
from typing import Any

COUNTRY = "XA"
ADMIN = "Ada Admin"  # uploads; acts alone under SD-13/SD-13a
ROLLBACK_ADMIN = "Rae Admin"  # rolls back (the store still applies AP-4 to rollback until SD-13 lands there)
APP = "APP-XA-PAYHUB"
FIRST = ("payhub_applications.csv", "payhub_components.xlsx", "payhub_dependencies.csv")
UPDATE = ("payhub_components_update.xlsx",)


def sample(name: str) -> bytes:
    return resources.files("cmon.kb").joinpath("samples", "consolidation", name).read_bytes()


def alerts() -> list:
    import json
    from cmon.models import alert_from_dict
    return [alert_from_dict(a) for a in json.loads(sample("payhub_alerts.json"))]


def legacy_digest() -> str:
    from cmon.reference import default_reference_root
    root = default_reference_root()
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.json")):
        h.update(p.relative_to(root).as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def associated(resource_id: str) -> list[str]:
    """Applications the web app's analysis of uploaded alerts associates with an alert on ``resource_id``."""
    from cmon.web.portal import PortalData
    mine = [a for a in alerts() if a.resource_id == resource_id]
    rep = PortalData.from_alerts(mine, "upload", COUNTRY).report
    return sorted({d["application_id"] for s in rep.assessments for d in s.affected_application_details
                   if resource_id in d["resource_ids"]})


def run(store: Any = None) -> list[dict]:
    """The five steps; each is ``{step, ...facts}``. Leaves ``cmon.kb`` configured as it found it."""
    import cmon.kb
    from cmon.kb.consolidate import upload_and_activate
    from cmon.kb.model import KnowledgeStore, active_kb
    s = store or KnowledgeStore()
    for name, roles in ((ADMIN, ["kb_editor", "kb_approver"]), (ROLLBACK_ADMIN, ["kb_approver"])):
        s.add_user(name, roles, [COUNTRY])
    before = cmon.kb._STORE
    digest = legacy_digest()
    steps: list[dict] = []
    try:
        cmon.kb.configure(None)
        steps.append({"step": "1 before: no Knowledge Base", "ph-db-01": associated("ph-db-01")})
        cmon.kb.configure(s)
        r = upload_and_activate(s, [(n, sample(n), None) for n in FIRST], ADMIN, COUNTRY)
        kb = active_kb(s, COUNTRY)
        ref = cmon.kb.consolidate.kb_reference(COUNTRY)
        steps.append({"step": "2 upload: automatic run", "documents": [d["status"] for d in r["upload"]["documents"]],
                      "activated": r["run"]["activated"], "version": r["run"]["version_id"],
                      "held": len(r["run"]["held"]), "facts": len(kb.facts())})
        steps.append({"step": "3 analysis uses the new knowledge", "ph-db-01": associated("ph-db-01"),
                      "legacy applications kept": sorted(a for a in ref.catalogue._apps if a != APP),
                      "legacy files unchanged": legacy_digest() == digest})
        r2 = upload_and_activate(s, [(n, sample(n), None) for n in UPDATE], ADMIN, COUNTRY)
        steps.append({"step": "4 update: new version", "activated": r2["run"]["activated"],
                      "version": r2["run"]["version_id"], "ph-mq-01": associated("ph-mq-01")})
        s.rollback(r["run"]["version_id"], ROLLBACK_ADMIN, "acceptance scenario: revert the update")
        steps.append({"step": "5 rollback", "active": s.active_version(COUNTRY)["version_id"],
                      "ph-mq-01": associated("ph-mq-01"), "ph-db-01": associated("ph-db-01"),
                      "legacy files unchanged": legacy_digest() == digest})
    finally:
        cmon.kb.configure(before)
    return steps


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="SD-14 acceptance scenario (synthetic data only).")
    p.add_argument("--store", help="SQLite file for the KB store (default: in memory)")
    args = p.parse_args(argv)
    from cmon.kb.model import KnowledgeStore
    for st in run(KnowledgeStore(args.store) if args.store else None):
        print(st.pop("step"))
        for k, v in st.items():
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
