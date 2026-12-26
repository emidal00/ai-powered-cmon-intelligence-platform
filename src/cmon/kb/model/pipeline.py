"""Real files end to end: ``cmon.kb.ingest`` readers -> the knowledge store (kb-contract v2 section 1).

    out = ingest_files(store, [(name, bytes, mime), ...], actor, countries=["XA"])
    # out["documents"][i]["mapping_proposals"]: one per table, for the admin to confirm or correct
    confirm_proposal(store, document_id, block_id, actor, country, columns={...overrides})
    store.process("XA", [document_ids], actor)

- Uploads go through ``store.upload`` (blob in SQLite, batch limits, "already uploaded" for the same bytes);
  only new documents are read, with ``ingest_batch`` and an ``ExtractionCache`` kept in the same SQLite file,
  so a reader re-run after a restart is not a re-parse. ``UploadRegistry`` events (re-upload, a changed file
  under the same name) are persisted too.
- ``mapping_proposals`` turn the classifier's column suggestions into store mappings. LOW-confidence and
  unmapped columns are ``skip`` until a person maps them; version, EOL, personal and licence columns are
  ``out_of_scope``. Nothing is processed until a person confirms the mapping.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

from cmon.kb.ingest import ExtractionCache, Limits, UploadRegistry, ingest_batch
from cmon.kb.ingest.classify import FIELDS
from cmon.kb.model.extract import column_names, mapping_signature
from cmon.kb.model.store import KnowledgeError, actor_of, j


class SqliteExtractionCache(ExtractionCache):
    """``ExtractionCache`` persisted in the store's SQLite file (``extraction_cache``)."""

    def __init__(self, store: Any) -> None:
        super().__init__()
        self._db = store.db

    @staticmethod
    def _k(key: tuple) -> str:
        return hashlib.sha256(repr(key).encode()).hexdigest()

    def get(self, key: tuple) -> dict | None:
        r = self._db.execute("SELECT value FROM extraction_cache WHERE key = ?", (self._k(key),)).fetchone()
        if r is None:
            self.misses += 1
            return None
        self.hits += 1
        return json.loads(r["value"])

    def put(self, key: tuple, value: dict) -> None:
        self._db.execute("INSERT OR REPLACE INTO extraction_cache VALUES (?, ?)", (self._k(key), j(value)))


class SqliteUploadRegistry(UploadRegistry):
    """``UploadRegistry`` whose events survive a restart (``ingest_uploads``)."""

    def __init__(self, store: Any) -> None:
        super().__init__()
        self._db = store.db
        for r in self._db.execute("SELECT record FROM ingest_uploads ORDER BY event"):
            ev = json.loads(r["record"])
            self.events.append(ev)
            self._by_sha.setdefault(ev["sha256"], []).append(len(self.events) - 1)
            self._by_name.setdefault(ev["name"].strip().lower(), []).append(len(self.events) - 1)

    def record(self, name: str, sha256: str, **kw: Any) -> dict:
        ev = super().record(name, sha256, **kw)
        self._db.execute("INSERT INTO ingest_uploads VALUES (?, ?)", (ev["event"], j(ev)))
        return ev


# classifier field -> store mapping field, per document class (the id column decides the entity type)
_INVENTORY = {"hostname": "id", "resource_id": "alias", "fqdn": "alias", "ip_address": "attr:ip_address",
              "ci_type": "subtype", "site": "rel:located_in:location:datacenter", "environment": "attr:environment",
              "status": "attr:status", "owner_team": "attr:owner_team", "oncall_ref": "attr:oncall_ref",
              "country": "country", "application_id": "rev:depends_on:application", "alias": "alias",
              # shared CIs (contract v2 §2.1) and the active/standby role (kb-omar2)
              "owning_country": "owning_country", "shared_by": "shared_by", "ha_role": "attr:ha_role"}
_APPS = {"application_id": "id", "application_name": "name", "criticality": "attr:criticality",
         "customer_facing": "attr:customer_facing", "owner_team": "attr:owner_team", "oncall_ref": "attr:oncall_ref",
         "country": "country", "alias": "alias", "hostname": "rel:depends_on:ci", "resource_id": "rel:depends_on:ci"}
_DEPS = {"source": "id", "target": "rel:depends_on:ci", "port": "relattr:port", "protocol": "relattr:protocol",
         "direction": "relattr:direction", "failover_mode": "relattr:mode", "country": "country"}
_MON = {"monitoring_tool": "id", "metric": "vocab:metric", "metric_unit": "vocab:unit",
        "tool_severity": "vocab:tool_severity", "cmon_severity": "vocab:cmon_severity",
        "recovery_term": "vocab:recovery"}


def propose_mapping(table: dict, block: dict) -> dict:
    """One table's proposal: ``{block_id, header_signature, columns, mapping, needs_review, basis}``."""
    fields = {c["col"]: c for c in table["columns"]}
    picked = {c.get("field") for c in table["columns"] if c.get("confidence") in ("HIGH", "MEDIUM")}
    if {"source", "target"} <= picked:
        et, table_map = "ci", _DEPS
    elif "hostname" in picked or ("resource_id" in picked and "application_id" not in picked):
        et, table_map = "ci", dict(_INVENTORY, **({"resource_id": "id"} if "hostname" not in picked else {}))
    elif "monitoring_tool" in picked:
        et, table_map = "monitoring_tool", _MON
    elif "application_id" in picked:
        et, table_map = "application", _APPS
    else:
        et, table_map = None, {}
    names = column_names(block["content"]["headers"])
    cols, review = {}, []
    for h, name in zip(block["content"]["headers"], names):
        s = fields.get(h["col"], {})
        f = s.get("field")
        if s.get("not_extracted"):
            cols[name] = "out_of_scope"
        elif f in table_map and s.get("confidence") in ("HIGH", "MEDIUM"):
            cols[name] = table_map[f]
        else:
            cols[name] = "skip"
            review.append({"column": name, "suggested": f, "confidence": s.get("confidence"),
                           "basis": s.get("basis", [])})
    ok = et is not None and "id" in cols.values()
    return {"block_id": block["block_id"], "locator": block["locator"],
            "header_signature": mapping_signature(block["content"]["headers"]), "columns": names,
            "document_class": table.get("document_class"), "class_basis": table.get("class_basis", []),
            "mapping": {"entity_type": et, "columns": cols} if ok else None,
            "needs_review": review, "confirmed": False, "automatic": False}


def ingest_files(store: Any, files: Iterable[tuple[str, bytes, str | None]], actor: str, countries: Iterable[str],
                 applications: Iterable[str] = (), *, batch_id: str | None = None, limits: Limits = Limits(),
                 ocr: Any = None, pdf: Any = None) -> dict:
    """Upload, read and store several files. Returns ``{batch_id, documents: [...]}`` with, per file, its
    status ("uploaded", "already uploaded", "failed"), the ingest flags and reconciliation, and the mapping
    proposals for its tables."""
    files = [(n, d, m) for n, d, m in files]
    who, _ = actor_of(actor)
    countries = sorted({c.upper() for c in countries})
    reg = SqliteUploadRegistry(store)
    out, new = [], []
    for name, data, mime in sorted(files, key=lambda f: (hashlib.sha256(f[1]).hexdigest(), f[0])):
        up = store.upload(data, name, (name.rsplit(".", 1)[-1] if "." in name else "bin").lower(), actor, countries,
                          applications, batch_id=batch_id)
        batch_id = up["batch_id"]
        with store.tx():
            ev = reg.record(name, hashlib.sha256(data).hexdigest(), uploader=who, at=store._now(),
                            country_scope=tuple(countries))
        if up["duplicate"]:
            out.append({"document_id": up["document_id"], "name": name, "status": "already uploaded",
                        "message": "already uploaded; not extracted again", "upload": ev})
        else:
            new.append((name, data, mime, up["document_id"], ev))
    if new:
        cache = SqliteExtractionCache(store)
        with store.tx():
            results = ingest_batch([(n, d, m) for n, d, m, _, _ in new], limits=limits, ocr=ocr, pdf=pdf,
                                   cache=cache)
        by_id = {r["document"]["document_id"]: r for r in results}
        for name, _, _, doc_id, ev in new:
            r = by_id[doc_id]
            with store.tx():
                store.db.execute("INSERT OR REPLACE INTO document_meta VALUES (?, ?, ?, ?, ?, ?, ?)",
                                 (doc_id, r["document"].get("format"), j(r.get("suggestion")), j(r.get("flags", [])),
                                  j(r.get("reconciliation", {})), j(r.get("run_notes", [])), j(ev)))
                if r["status"] == "EXTRACTED":
                    store.add_blocks(doc_id, r["blocks"], actor="reader")
                else:
                    store.fail_document(doc_id, f"{r['reason_code']}: {r['reason']}", actor="reader")
            out.append({"document_id": doc_id, "name": name, "status": "uploaded" if r["status"] == "EXTRACTED"
                        else "failed", "reason_code": r.get("reason_code"), "reason": r.get("reason"),
                        "flags": r.get("flags", []), "ingest_reconciliation": r.get("reconciliation"),
                        "changed": ev["changed"], "supersedes": ev["supersedes"], "upload": ev})
    for d in out:
        d["mapping_proposals"] = mapping_proposals(store, d["document_id"])
    return {"batch_id": batch_id, "documents": out}


def mapping_proposals(store: Any, document_id: str) -> list[dict]:
    row = store.db.execute("SELECT suggestion FROM document_meta WHERE document_id = ?", (document_id,)).fetchone()
    sugg = json.loads(row["suggestion"]) if row and row["suggestion"] else None
    if not sugg:
        return []
    blocks = {b["block_id"]: b for b in store.blocks(document_id) if b["kind"] == "table"}
    confirmed = store._mappings()
    out = []
    for t in sugg.get("tables", []):
        b = blocks.get(t["block_id"])
        if b is None:
            continue
        p = propose_mapping(t, b)
        if p["header_signature"] in confirmed:
            p["confirmed"], p["mapping"] = True, confirmed[p["header_signature"]]
        out.append(p)
    return out


def confirm_proposal(store: Any, document_id: str, block_id: str, actor: str, country: str, *,
                     columns: dict | None = None, entity_type: str | None = None, subtype: str | None = None) -> str:
    """The admin confirms a proposal, optionally correcting columns (``{column: field}``) or the entity type."""
    p = next((x for x in mapping_proposals(store, document_id) if x["block_id"] == block_id), None)
    if p is None:
        raise KnowledgeError(f"no table {block_id} in {document_id}")
    m = dict(p["mapping"] or {"entity_type": entity_type, "columns": {c: "skip" for c in p["columns"]}})
    m["columns"] = {**m["columns"], **(columns or {})}
    if entity_type:
        m["entity_type"] = entity_type
    if subtype:
        m["subtype"] = subtype
    return store.confirm_mapping(store.blocks_headers(document_id, block_id), m, actor, country)


__all__ = ["SqliteExtractionCache", "SqliteUploadRegistry", "confirm_proposal", "ingest_files", "mapping_proposals",
           "propose_mapping", "FIELDS"]
