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
import re
from typing import Any, Iterable

from cmon.kb.ingest import ExtractionCache, Limits, UploadRegistry, ingest_batch
from cmon.kb.ingest.classify import FIELDS
from cmon.kb.model.extract import MappingError, _subtype, column_names, entity_kind, mapping_signature
from cmon.kb.model.normalise import norm_key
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
# Ownership (D4 ruling): an owned_by relationship to the team; the store also keeps the owner_team attribute.
_INVENTORY = {"hostname": "id", "resource_id": "alias", "fqdn": "alias", "ip_address": "attr:ip_address",
              "ci_type": "subtype", "site": "rel:located_in:location:datacenter", "environment": "attr:environment",
              "status": "attr:status", "owner_team": "rel:owned_by:team", "oncall_ref": "attr:oncall_ref",
              "country": "country", "application_id": "rev:depends_on:application", "alias": "alias",
              "entity_name": "name", "ha_role": "attr:ha_role",
              # shared CIs (contract v2 §2.1)
              "owning_country": "owning_country", "shared_by": "shared_by"}
_APPS = {"application_id": "id", "application_name": "name", "entity_name": "name", "criticality": "attr:criticality",
         "customer_facing": "attr:customer_facing", "owner_team": "rel:owned_by:team", "oncall_ref": "attr:oncall_ref",
         "country": "country", "alias": "alias", "serves_countries": "attr:serves_countries",
         "business_service_id": "rel:supports:business_service", "business_service": "attr:business_service",
         # components belonging to the application: the CI is part_of it (expected outcomes D1, D7)
         "hostname": "rev:part_of:ci", "resource_id": "rev:part_of:ci", "components": "rev:part_of:ci"}
_DEPS = {"source": "id", "target": "rel:depends_on:ci", "port": "relattr:port", "protocol": "relattr:protocol",
         "direction": "relattr:direction", "failover_mode": "relattr:mode", "country": "country"}
_MON = {"monitoring_tool": "id", "metric": "vocab:metric", "metric_unit": "vocab:unit",
        "tool_severity": "vocab:tool_severity", "cmon_severity": "vocab:cmon_severity",
        "recovery_term": "vocab:recovery"}
# a monitoring-IDs table: the inventory item is the row; the tool's name for it is a monitored_as proposal
_MON_IDS = {"maps_to": "id", "hostname": "id", "resource_id": "id", "ip_address": "attr:ip_address",
            "country": "country", "alias": "alias"}
_ENTITY = {"entity_id": "id", "entity_name": "name", "country": "country", "oncall_ref": "attr:oncall_ref",
           "owner_team": "rel:owned_by:team"}
# Fields that never fall back to an attribute (they are relationship ends or identifiers of another entity).
_NO_ATTR = {"source", "target", "hostname", "resource_id", "application_id", "maps_to", "monitoring_id",
            "monitoring_tool", "entity_id", "components", "personal"}
_CONFIDENT = ("HIGH", "MEDIUM")
# The catalogue's application identifier prefix (cmon.catalogue/1 "APP-..."): the only signal used to tell an
# alias that names an application from one that names a CI. The admin confirms the entity type.
_APP_CODE = re.compile(r"^APP-[A-Z0-9][A-Z0-9-]*$", re.I)


_MEANING_WORDS = ("meaning", "definition", "description", "expansion", "stands_for", "full_name", "full_form")
_PROBLEM_WORDS = ("problem", "symptom", "condition", "failure", "alarm", "alert", "issue", "state", "status")
_CC = re.compile(r"^[A-Z]{2}$")


def _country_codes(table: dict, block: dict, fields: dict, what: str) -> None:
    """A country column the classifier was unsure of (a "Scope" header) whose values are all two-letter codes."""
    for c in table["columns"]:
        if c.get("field") == "country" and c.get("confidence") not in _CONFIDENT:
            vals = _column_values(block, c["col"])
            if vals and all(_CC.match(v) for v in vals):
                fields[c["col"]] = {**c, "confidence": "HIGH", "basis": list(c.get("basis") or []) + [
                    f"{what}: every value is a two-letter country code"]}


def _pair(table: dict, block: dict, names: list, field: str, words: tuple, fields: dict, key_to: str,
          other_to: str, extra: dict, what: str) -> bool:
    """A two-column vocabulary table: the recognised column and exactly one other column whose header is one
    of ``words`` (D5). Both become HIGH with the stated basis; False when the other header is not clear."""
    cols = [c for c in table["columns"] if not c.get("not_extracted")]
    key = next((c for c in cols if c.get("field") == field), None)
    rest = [c for c in cols if c is not key]
    if key is None or len(rest) != 1:
        return False
    by_col = dict(zip((h["col"] for h in block["content"]["headers"]), names))
    if not any(w in norm_key(by_col[rest[0]["col"]]) for w in words):
        return False
    for c, to in ((key, key_to), (rest[0], other_to)):
        fields[c["col"]] = {**c, "field": to.split(":")[1], "confidence": "HIGH",
                            "basis": list(c.get("basis") or []) + [f"{what}: header {by_col[c['col']]!r}"]}
        extra[by_col[c["col"]]] = to
    return True


def _column_values(block: dict, col: int, limit: int = 200) -> list[str]:
    out = []
    for r in block["content"]["rows"]:
        for c in r["cells"]:
            if c["col"] == col and c["value"] not in (None, "") and str(c["value"]).strip():
                out.append(str(c["value"]).strip())
                break
        if len(out) >= limit:
            break
    return out


def _subtype_ok(entity_type: str, values: list[str]) -> bool:
    """True when every value is in the store's subtype vocabulary (directly or by its synonyms)."""
    try:
        return bool(values) and all(_subtype(entity_type, v) for v in values)
    except MappingError:
        return False


_entity_kind = entity_kind  # shared with the store's per-row type split (extract.entity_kind)


def _split_by_type(table: dict, block: dict, names: list[str]) -> dict | None:
    """For a table whose type column holds several entity types (for example locations and teams in one
    sheet), one proposed mapping per type. A mapping has one entity type, so the admin splits the sheet or
    confirms one type at a time; nothing is guessed per row."""
    cols = {c["col"]: c for c in table["columns"]}
    by_name = dict(zip((h["col"] for h in block["content"]["headers"]), names))
    type_col = next((c for c in table["columns"] if c.get("field") == "ci_type"), None)
    id_col = next((c for c in table["columns"] if c.get("field") == "entity_id" and c.get("confidence") in _CONFIDENT),
                  None)
    if type_col is None or id_col is None:
        return None
    kinds: dict[tuple[str, str | None], int] = {}
    for v in _column_values(block, type_col["col"]):
        k = _entity_kind(v)
        if k is None:
            return None
        kinds[k] = kinds.get(k, 0) + 1
    if len({et for et, _ in kinds}) < 2:
        return None
    out = {}
    for (et, st), n in sorted(kinds.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
        m = {}
        for col, c in cols.items():
            name = by_name[col]
            if c.get("not_extracted"):
                m[name] = "out_of_scope"
            elif col == type_col["col"]:
                m[name] = "subtype" if st else "skip"
            elif c.get("field") in _ENTITY and c.get("confidence") in _CONFIDENT:
                m[name] = _ENTITY[c["field"]]
            else:
                m[name] = "skip"
        out[f"{et}:{st}" if st else et] = {"rows": n, "mapping": {"entity_type": et, "columns": m}}
    return out


def propose_mapping(table: dict, block: dict) -> dict:
    """One table's proposal: ``{block_id, header_signature, columns, mapping, needs_review, basis}``.

    A column the classifier rates HIGH or MEDIUM is never proposed as ``skip`` without a stated reason: it is
    mapped, kept as an attribute (``attr:<field>``, listed for review), or used inside another field (the Tool
    column of a monitoring-IDs table names the tool in ``monitored_as:<tool>``)."""
    fields = {c["col"]: c for c in table["columns"]}
    picked = {c.get("field") for c in table["columns"] if c.get("confidence") in _CONFIDENT}
    names = column_names(block["content"]["headers"])
    by_col = dict(zip((h["col"] for h in block["content"]["headers"]), names))
    used: dict[str, str] = {}   # column -> field it was folded into
    extra: dict[str, str] = {}  # column -> field set outside the table map
    review: list[dict] = []
    split = None
    subject = None
    if {"source", "target"} <= picked:
        et, table_map = "ci", dict(_DEPS, reltype="reltype")
        for c in table["columns"]:  # a Type column of a dependency table is the dependency type, not a CI type
            if c.get("field") == "ci_type":
                fields[c["col"]] = {**c, "field": "reltype", "confidence": "HIGH", "basis": list(
                    c.get("basis") or []) + ["dependency table (source, target): Type is the dependency type"]}
    elif "monitoring_id" in picked and picked & {"maps_to", "hostname", "resource_id"}:
        et, table_map = "ci", dict(_MON_IDS)
        mon = next(c for c in table["columns"] if c.get("field") == "monitoring_id")
        tool = next((c for c in table["columns"] if c.get("field") == "monitoring_tool"), None)
        tools = sorted(set(_column_values(block, tool["col"]))) if tool else []
        if len(tools) == 1:
            extra[by_col[mon["col"]]] = f"monitored_as:{tools[0]}"
            used[by_col[tool["col"]]] = f"monitored_as:{tools[0]}"
        else:
            review.append({"column": by_col[mon["col"]], "suggested": "monitored_as:<tool>",
                           "confidence": mon.get("confidence"), "basis": mon.get("basis", []),
                           "note": ("no Tool column" if not tools else f"{len(tools)} tools in one column "
                                    f"({', '.join(tools[:5])}); confirm one mapping per tool")})
            used[by_col[mon["col"]]] = "monitored_as:<tool>"
            if tool:
                used[by_col[tool["col"]]] = "monitored_as:<tool>"
    elif "alias" in picked and picked & {"maps_to", "target"}:
        # an alias table: the row is the entity the alias names; its type follows the identifier format the
        # text rules use (an application code is an application, anything else a CI)
        target = next(c for c in table["columns"] if c.get("field") in ("maps_to", "target"))
        vals = _column_values(block, target["col"])
        et = "application" if vals and all(_APP_CODE.match(v) for v in vals) else "ci"
        table_map = {"maps_to": "id", "target": "id", "alias": "alias", "country": "country"}
        if et == "application":  # D5: every target is an application code, so the entity type is certain
            fields[target["col"]] = {**target, "confidence": "HIGH", "basis": list(target.get("basis") or []) + [
                f"alias table: all {len(vals)} target(s) are application codes"]}
        else:
            review.append({"column": by_col[target["col"]], "suggested": f"id of a {et}", "confidence": "MEDIUM",
                           "basis": [f"{len(vals)} value(s); entity type from the identifier format"],
                           "note": "confirm the entity type the aliases name"})
        _country_codes(table, block, fields, "alias table")
    elif "alias" in picked and _pair(table, block, names, "alias", _MEANING_WORDS, fields, "vocab:term",
                                     "vocab:meaning", extra, "glossary table (abbreviation and meaning)"):
        et, table_map, subject = "glossary", {}, "@glossary"
    elif {"metric", "metric_unit"} <= picked and "monitoring_tool" not in picked:
        et, table_map, subject = "monitoring_tool", dict(_MON), "@document_tool"
    elif "recovery_term" in picked and "monitoring_tool" not in picked:
        et, table_map, subject = "monitoring_tool", dict(_MON), "@document_tool"
        _pair(table, block, names, "recovery_term", _PROBLEM_WORDS, fields, "vocab:recovery", "vocab:problem", extra,
              "recovery table (problem and recovery)")
    elif "hostname" in picked or ("resource_id" in picked and "application_id" not in picked):
        et, table_map = "ci", dict(_INVENTORY, **({"resource_id": "id"} if "hostname" not in picked else {}))
    elif "monitoring_tool" in picked:
        et, table_map = "monitoring_tool", dict(_MON)
        if "cmon_severity" in picked and "tool_severity" not in picked:
            # a severity table (tool, <value>, CMON severity): the one other column is the tool's own value
            rest = [c for c in table["columns"] if c.get("field") not in ("monitoring_tool", "cmon_severity")
                    and not c.get("not_extracted")]
            if len(rest) == 1:
                extra[by_col[rest[0]["col"]]] = "vocab:tool_severity"
                fields[rest[0]["col"]] = {**rest[0], "field": "tool_severity", "confidence": "HIGH",
                                          "basis": list(rest[0].get("basis") or []) + [
                                              "severity table: the only other column beside the tool and the CMON "
                                              "severity holds the tool's own value"]}
    elif "application_id" in picked:
        et, table_map = "application", _APPS
    elif "entity_id" in picked:
        split = _split_by_type(table, block, names)
        et, table_map = None, {}
    else:
        et, table_map = None, {}
    cols = {}
    for h, name in zip(block["content"]["headers"], names):
        s = fields.get(h["col"], {})
        f = s.get("field")
        conf = s.get("confidence")
        if s.get("not_extracted"):
            cols[name] = "out_of_scope"
        elif name in extra:
            cols[name] = extra[name]
        elif name in used:
            cols[name] = "skip"
            if not used[name].endswith("<tool>"):
                review.append({"column": name, "suggested": f, "confidence": conf, "basis": s.get("basis", []),
                               "note": f"its value names the tool in {used[name]}", "used_in": used[name]})
        elif f == "ci_type" and table_map.get(f) == "subtype" and conf in _CONFIDENT \
                and not _subtype_ok(et, _column_values(block, h["col"])):
            cols[name] = "attr:ci_type"  # free-text types ("API gateway") stay as data, not an invalid subtype
            review.append({"column": name, "suggested": "attr:ci_type", "confidence": conf,
                           "basis": s.get("basis", []), "note": "values are not all CI types in the store "
                                                                "vocabulary; kept as an attribute"})
        elif f in table_map and conf in _CONFIDENT:
            cols[name] = table_map[f]
        elif et is not None and f in FIELDS and f not in _NO_ATTR and conf in _CONFIDENT:
            cols[name] = f"attr:{f}"
            review.append({"column": name, "suggested": f"attr:{f}", "confidence": conf, "basis": s.get("basis", []),
                           "note": "rated HIGH/MEDIUM but not part of this table type; kept as an attribute"})
        else:
            cols[name] = "skip"
            review.append({"column": name, "suggested": f, "confidence": conf, "basis": s.get("basis", [])})
    ok = et is not None and ("id" in cols.values() or (subject is not None and any(
        str(v).startswith("vocab:") for v in cols.values())))
    conf = {name: {"field": fields.get(h["col"], {}).get("field"), "confidence": fields.get(h["col"], {}).get("confidence"),
                   "basis": list(fields.get(h["col"], {}).get("basis") or [])}
            for h, name in zip(block["content"]["headers"], names)}
    out = {"block_id": block["block_id"], "locator": block["locator"], "column_confidence": conf,
           "header_signature": mapping_signature(block["content"]["headers"]), "columns": names,
           "document_class": table.get("document_class"), "class_basis": table.get("class_basis", []),
           "mapping": ({"entity_type": et, "columns": cols, **({"subject": subject} if subject else {})}
                       if ok else None),
           "needs_review": review, "confirmed": False, "automatic": False}
    if split:
        out["split_by_type"] = split
        out["split_column"] = next(n for c, n in by_col.items() if fields.get(c, {}).get("field") == "ci_type")
        out["needs_review"] = [{"column": next(n for c, n in by_col.items()
                                               if fields.get(c, {}).get("field") == "ci_type"),
                                "suggested": "split by type", "confidence": "HIGH",
                                "note": f"rows hold {len(split)} entity types ({', '.join(split)}); a mapping has one "
                                        "entity type: confirm one mapping per type (split_by_type)"}]
    return out


def ingest_files(store: Any, files: Iterable[tuple[str, bytes, str | None]], actor: str, countries: Iterable[str],
                 applications: Iterable[str] = (), *, batch_id: str | None = None, limits: Limits = Limits(),
                 ocr: Any = None, pdf: Any = None, auto: bool | None = None) -> dict:
    """Upload, read and store several files. Returns ``{batch_id, documents: [...]}`` with, per file, its
    status ("uploaded", "already uploaded", "failed"), the ingest flags and reconciliation, and the mapping
    proposals for its tables.

    SD-13a: when the uploader is an authorised KB administrator of every country in scope (``auto=None``), or
    ``auto=True``, the whole run follows at once (``store.auto_run``) and its result is under ``auto``: safe
    mappings confirmed, processed, checked, and a new ACTIVE version per affected country."""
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
    result = {"batch_id": batch_id, "documents": out}
    if auto is None:
        auto = bool(countries) and all(store.is_admin(actor, c) for c in countries)
    if auto:
        result["auto"] = store.auto_run(out, actor, countries)
    return result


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
        got = confirmed.get(p["header_signature"])
        if got and "split_by" in got:
            p["confirmed_types"] = sorted(got["types"])
            p["confirmed"] = bool(p.get("split_by_type")) and set(p["split_by_type"]) <= set(got["types"])
        elif got:
            p["confirmed"], p["mapping"] = True, got
        out.append(p)
    return out


def confirm_proposal(store: Any, document_id: str, block_id: str, actor: str, country: str, *,
                     columns: dict | None = None, entity_type: str | None = None, subtype: str | None = None,
                     type_key: str | None = None) -> str:
    """The admin confirms a proposal, optionally correcting columns (``{column: field}``) or the entity type.
    For a mixed-type table (``split_by_type``) the admin confirms one entity type at a time (``type_key``);
    rows of a type not yet confirmed stay unresolved (TYPE_NOT_CONFIRMED)."""
    p = next((x for x in mapping_proposals(store, document_id) if x["block_id"] == block_id), None)
    if p is None:
        raise KnowledgeError(f"no table {block_id} in {document_id}")
    if p.get("split_by_type"):
        if type_key not in p["split_by_type"]:
            raise KnowledgeError(f"table {block_id} holds several entity types; confirm one with type_key "
                                 f"({', '.join(p['split_by_type'])})")
        sub = dict(p["split_by_type"][type_key]["mapping"])
        sub["columns"] = {**sub["columns"], **(columns or {})}
        return store.confirm_mapping(store.blocks_headers(document_id, block_id),
                                     {"split_by": p["split_column"], "types": {type_key: sub}}, actor, country)
    m = dict(p["mapping"] or {"entity_type": entity_type, "columns": {c: "skip" for c in p["columns"]}})
    m["columns"] = {**m["columns"], **(columns or {})}
    if entity_type:
        m["entity_type"] = entity_type
    if subtype:
        m["subtype"] = subtype
    return store.confirm_mapping(store.blocks_headers(document_id, block_id), m, actor, country)


__all__ = ["SqliteExtractionCache", "SqliteUploadRegistry", "confirm_proposal", "ingest_files", "mapping_proposals",
           "propose_mapping", "FIELDS"]
