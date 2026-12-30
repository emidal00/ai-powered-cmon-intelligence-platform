"""Knowledge store: persistence, prototype roles, audit, documents, processing runs and entity resolution.

kb-contract v2 sections 1, 2, 3 and 5; business rules sections 1, 2 and 4. Review, versions and the read
interface are in :mod:`cmon.kb.model.review` and :mod:`cmon.kb.model.active`; quality checks and clarifications
in :mod:`cmon.kb.model.quality`.

Determinism: documents are processed in ``(document sha256, block order, row)`` order, fact IDs are content
hashes (``kind|subject|predicate|object|value|attributes``) and entity IDs are ``type|country|key`` hashes, so
the same documents, mappings and corrections give the same entities, facts and diff whatever the upload order.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

from cmon.kb.model import extract as X
from cmon.kb.model.normalise import (DEFAULT_PROPOSAL_THRESHOLD, first_label, norm_id, norm_key, norm_text,
                                     proposal_block, proposal_score, short_hash)
from cmon.kb.model.schema import (ADMIN_PROVIDED, APPROVED, APPROVED_ALIAS, DOC_EXTRACTED, DOC_FAILED, DOC_PROCESSING,
                                  DOC_UPLOADED, DOCUMENTED, INFERRED, MIGRATIONS, PENDING_REVIEW, REJECTED, ROLES,
                                  ADMIN_COVERS, ADMIN_EQUIVALENT)
from cmon.workflow import person_key

GENESIS = "0" * 64
LIVE = (PENDING_REVIEW, "REQUIRES_CLARIFICATION", APPROVED)


class KnowledgeError(ValueError):
    """A refused request. ``http_status`` is what the KB routes return (400 by default)."""
    http_status = 400


class FourEyesError(KnowledgeError):
    http_status = 403


class RoleError(KnowledgeError):
    """A prototype-role check failed (kb-contract 6.2, OP-1: names are typed in, not authenticated)."""
    http_status = 403


class NotFound(KnowledgeError):
    http_status = 404


BATCH_IDLE_MINUTES = 60  # contract 10 R-4


def actor_of(actor: Any) -> tuple[str, str | None]:
    """``actor: {name, role}`` (contract 10 R-2) or a plain name -> ``(name, role)``."""
    if isinstance(actor, dict):
        name, role = norm_text(actor.get("name") or ""), actor.get("role")
        if not name:
            raise KnowledgeError("actor.name is required")
        if role is not None and role not in ROLES:
            raise KnowledgeError(f"actor.role must be one of {', '.join(ROLES)}")
        return name, role
    if not isinstance(actor, str) or not norm_text(actor):
        raise KnowledgeError("an actor is required")
    return norm_text(actor), None


def j(v: Any) -> str:
    return json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha(v: Any) -> str:
    return hashlib.sha256(j(v).encode()).hexdigest()


def _fact_copy(f: dict) -> dict:
    """A caller's own copy of a cached fact (its lists, dicts and provenance items are its own)."""
    d = dict(f)
    for k in ("makers", "edited_by", "confirmed_by", "review_flags"):
        d[k] = list(d[k])
    d["attributes"] = dict(d["attributes"])
    v = d["value"]
    if isinstance(v, (dict, list)):
        d["value"] = json.loads(json.dumps(v))
    if "provenance" in d:
        d["provenance"] = [dict(p) for p in d["provenance"]]
    return d


def qin(values: Iterable[str]) -> str:
    return "(" + ",".join("'" + str(v).replace("'", "''") + "'" for v in values) + ")"


class StoreBase:
    def __init__(self, path: str = ":memory:", *, clock: Callable[[], datetime] | None = None,
                 proposal_threshold: float = DEFAULT_PROPOSAL_THRESHOLD) -> None:
        self.path = str(path)
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self.proposal_threshold = proposal_threshold
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        if self.path != ":memory:":
            self.db.execute("PRAGMA journal_mode = WAL")
        self._depth = 0
        self._roles: list[str | None] = []  # the acting role of the current mutation (actor.role)
        self._cache: dict[str, Any] = {}
        self._last_hash: str | None = None  # audit chain head (reset on rollback)
        self._bulk: list | None = None  # fact IDs created in the current run (one audit entry)
        self._auto: str | None = None  # SD-13a: the rule of the automatic step being audited
        self._memo: dict | None = None  # read-only memo for entities and documents during one check run
        self._ents: dict[str, dict] = {}  # entity rows (KB-D4); every entity UPDATE drops its entry, rollback all
        self._rcache: dict | None = None  # identifier resolutions inside one run's accept loop (KB-D4)
        self._rstable = False
        # parsed facts with provenance from the last load (KB-D4): every fact write in this store drops or updates
        # its entry; a rollback, or a commit by another connection (PRAGMA data_version), drops them all
        self._fcache: dict[str, dict] = {}
        self._fver: int | None = None
        self._migrate()

    def _migrate(self) -> None:
        self.db.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at TEXT)")
        have = self.db.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()[0]
        for n, ddl in MIGRATIONS:  # forward only
            if n > have:
                self.db.executescript("BEGIN;" + ddl + f"INSERT INTO schema_version VALUES ({n}, '{self._now()}');"
                                      "COMMIT;")
        missing = self.db.execute("SELECT entity_id, key FROM entities WHERE block IS NULL").fetchall()
        if missing:  # migration 6 backfill
            self.db.executemany("UPDATE entities SET block = ? WHERE entity_id = ?",
                                [(proposal_block(m["key"]), m["entity_id"]) for m in missing])

    def close(self) -> None:
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    @contextmanager
    def tx(self):
        if self._depth:
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return
        self.db.execute("BEGIN IMMEDIATE")
        self._depth = 1
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            self._last_hash = None
            self._ents = {}
            self._rcache = None
            self._fcache = {}
            raise
        else:
            self.db.execute("COMMIT")
        finally:
            self._depth = 0

    @contextmanager
    def reading(self):
        """A read-only scope (one web request, one check run): entity and document lookups are memoised. No write
        may happen inside it."""
        outer = self._memo is None
        if outer:
            self._memo = {}
        try:
            yield self
        finally:
            if outer:
                self._memo = None

    def _now(self) -> str:
        return self._clock().astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    # --- prototype roles (contract 6.2) --------------------------------------------------------------------
    def add_user(self, name: str, roles: Iterable[str], countries: Iterable[str]) -> None:
        roles, countries = sorted(set(roles)), sorted({c.upper() for c in countries})
        bad = [r for r in roles if r not in ROLES]
        if bad or not person_key(name):
            raise KnowledgeError(f"unknown role {bad}" if bad else "a user needs a name")
        with self.tx():
            self.db.execute("INSERT OR REPLACE INTO users VALUES (?, ?, ?, ?)",
                            (person_key(name), norm_text(name), j(roles), j(countries)))
            self.audit(name, None, None, "user_set", [person_key(name)], after={"roles": roles,
                                                                               "countries": countries})

    @property
    def acting_role(self) -> str | None:
        return next((r for r in reversed(self._roles) if r), None)

    def require(self, actor: str, role: str | tuple[str, ...], country: str | None) -> str:
        """The role the actor uses for this action (one of ``role``). When the request names ``actor.role``,
        that role must be held and must be one the action accepts."""
        need = (role,) if isinstance(role, str) else tuple(role)
        r = self.db.execute("SELECT * FROM users WHERE person_key = ?", (person_key(actor),)).fetchone()
        held = set(json.loads(r["roles"])) if r else set()
        if held & set(ADMIN_EQUIVALENT):  # SD-13/13a: an authorised administrator holds every KB role in scope
            held |= set(ADMIN_COVERS) | {"kb_admin"}
        acting = self.acting_role
        if acting == "kb_admin" and "kb_admin" in held:
            acting = next((x for x in need if x in held), acting)
        if acting is not None:
            if acting not in held:
                raise RoleError(f"{actor} does not have the {acting} role (prototype roles)")
            if acting not in need:
                raise RoleError(f"acting as {acting}; this action needs {' or '.join(need)} (prototype roles)")
            use = acting
        else:
            use = next((x for x in need if x in held), None)
        if use is None:
            raise RoleError(f"{actor} does not have the {' or '.join(need)} role (prototype roles)")
        if country is not None and country not in json.loads(r["countries"]):
            raise RoleError(f"{actor} is not scoped to {country} (prototype roles)")
        return use

    # Refusal wording per rule (Tala's run: each refusal states its own rule).
    SEPARATION_RULES = {
        "approve": "{checker} made, edited, validated or submitted part of {what}, so cannot approve it (four-eyes)",
        "validate": "{checker} created {what}, so cannot validate it: the validator is a different person from the "
                    "creator (contract 10 R-1)",
        "activate": "{checker} created or acted as a maker on {what}, so cannot activate it (AP-4: the activator "
                    "is not the creator, and acts in no maker role on the same version)",
        "rollback": "{checker} created or acted as a maker on {what}, so cannot roll back to it (AP-4: a rollback "
                    "is not made by the target version's creator or makers)",
    }

    @classmethod
    def four_eyes(cls, checker: str, makers: Iterable[str], what: str, rule: str = "approve") -> None:
        if not person_key(checker):
            raise FourEyesError(f"{what}: the person must be named")
        clash = sorted({m for m in makers if m and person_key(m) == person_key(checker)})
        if clash:
            raise FourEyesError(cls.SEPARATION_RULES[rule].format(checker=checker, what=what))

    # --- audit (append-only, hash-chained) ---------------------------------------------------------------
    def audit(self, actor: str, role: str | None, country: str | None, action: str, object_ids: list,
              before: Any = None, after: Any = None, reason: str | None = None, **detail: Any) -> None:
        if not isinstance(actor, str):  # an {name, role} actor (web path): its name is recorded, its role kept
            actor, own_role = actor_of(actor)
            role = role or own_role
        role = self.acting_role or role
        if self._bulk is not None and action == "fact_created":  # one audit entry per run for created facts
            self._bulk.append(object_ids[0])
            return
        if self._last_hash is None:
            last = self.db.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
            self._last_hash = last["hash"] if last else GENESIS
        prev = self._last_hash
        if self._auto:
            detail = {**detail, "method": "auto (SD-13a)", "rule": self._auto}
        row = [self._now(), actor, role, country, action, j(object_ids),
               sha(before) if before is not None else None, sha(after) if after is not None else None, reason,
               j(detail)]
        h = hashlib.sha256(j([prev] + row).encode()).hexdigest()
        self.db.execute("INSERT INTO audit (ts, actor, role, country, action, object_ids, before_hash, after_hash, "
                        "reason, detail, prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        row + [prev, h])
        self._last_hash = h

    def verify_audit(self) -> dict:
        prev, n = GENESIS, 0
        for r in self.db.execute("SELECT * FROM audit ORDER BY seq"):
            n += 1
            row = [r["ts"], r["actor"], r["role"], r["country"], r["action"], r["object_ids"], r["before_hash"],
                   r["after_hash"], r["reason"], r["detail"]]
            if r["prev_hash"] != prev or r["hash"] != hashlib.sha256(j([prev] + row).encode()).hexdigest():
                return {"ok": False, "entries": n, "first_bad_seq": r["seq"]}
            prev = r["hash"]
        return {"ok": True, "entries": n, "first_bad_seq": None}

    def audit_trail(self, actor: str | None = None, object_id: str | None = None) -> list[dict]:
        out = []
        for r in self.db.execute("SELECT * FROM audit ORDER BY seq"):
            d = {**dict(r), "object_ids": json.loads(r["object_ids"]), "detail": json.loads(r["detail"])}
            if actor and person_key(d["actor"]) != person_key(actor):
                continue
            if object_id and object_id not in [str(x) for x in d["object_ids"]]:
                continue
            out.append(d)
        return out


class KnowledgeStoreCore(StoreBase):
    # --- documents ------------------------------------------------------------------------------------------
    def upload(self, content: bytes, name: str, type: str, actor: str, countries: Iterable[str],
               applications: Iterable[str] = (), title: str | None = None, *, batch_id: str | None = None) -> dict:
        """Store an uploaded file as a blob (never written to a path). The same sha256 is the same document: a
        new upload event is recorded and no duplicate is created. ``countries`` and ``applications`` are the
        admin's scope tag (business rules P-5): ADMIN_PROVIDED context, never identity."""
        countries = sorted({c.upper() for c in countries})
        if not countries:
            raise KnowledgeError("an upload is tagged with at least one country")
        for c in countries:
            self.require(actor, "kb_editor", c)
        digest = hashlib.sha256(content).hexdigest()
        doc_id = "D-" + digest[:16]  # cmon.kb.ingest.model.document_id: one ID for the same bytes, team-wide
        with self.tx():
            batch_id = self._batch(batch_id, actor, countries, len(content))
            old = self.db.execute("SELECT * FROM documents WHERE document_id = ?", (doc_id,)).fetchone()
            self.db.execute("INSERT INTO uploads (document_id, actor, at) VALUES (?, ?, ?)", (doc_id, actor,
                                                                                           self._now())) \
                if old else None
            stem = norm_key((title or name).rsplit(".", 1)[0])
            if old:
                self.audit(actor, "kb_editor", countries[0], "upload_repeated", [doc_id])
                added = [c for c in countries if self._link(doc_id, c, stem, applications, actor)]
                if added:  # the same bytes from another country: its own link; existing links unchanged
                    self.audit(actor, "kb_editor", added[0], "document_scope_added", [doc_id] + added,
                               after={"countries": added})
                return {**self.document(doc_id), "duplicate": True, "batch_id": batch_id, "scope_added": added,
                        "message": "already uploaded" + (f"; scope {', '.join(added)} added" if added else "")}
            series = j([countries, stem])
            seq = (self.db.execute("SELECT MAX(series_seq) FROM documents WHERE series_key = ?", (series,))
                   .fetchone()[0] or 0) + 1
            self.db.execute("INSERT INTO documents (document_id, name, size, type, uploaded_by, uploaded_at, countries, "
                            "applications, series_key, series_seq, status, reason, sha256, batch_id) VALUES (?, ?, ?, "
                            "?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)",
                            (doc_id, norm_text(name), len(content), type, actor, self._now(), j(countries),
                             j(sorted({norm_text(a) for a in applications})), series, seq, DOC_UPLOADED, digest,
                             batch_id))
            self.db.execute("INSERT INTO blobs VALUES (?, ?)", (doc_id, content))
            for c in countries:
                self._link(doc_id, c, stem, applications, actor)
            self.db.execute("INSERT INTO uploads (document_id, actor, at) VALUES (?, ?, ?)", (doc_id, actor,
                                                                                           self._now()))
            self.audit(actor, "kb_editor", countries[0], "uploaded", [doc_id], after={"name": name, "size": len(content)})
            return {**self.document(doc_id), "duplicate": False, "message": "uploaded", "batch_id": batch_id}

    # --- batches (contract 10 R-4) -----------------------------------------------------------------------
    def _batch(self, batch_id: str | None, actor: str, countries: list, size: int) -> str:
        from cmon.kb.ingest.safety import Limits
        lim = Limits()
        if size > lim.max_file_bytes:
            raise KnowledgeError(f"file is {size} bytes; the limit is {lim.max_file_bytes} per file")
        now = self._now()
        self._expire_batches(now)
        if batch_id is None:
            n = self.db.execute("SELECT COUNT(*) FROM batches").fetchone()[0] + 1
            batch_id = f"B-{short_hash(actor, now, n, n=12)}"
            self.db.execute("INSERT INTO batches VALUES (?, ?, ?, ?, ?, 0, 0, 'OPEN', NULL)",
                            (batch_id, actor, j(countries), now, now))
            self.audit(actor, "kb_editor", countries[0], "batch_opened", [batch_id])
        b = self.db.execute("SELECT * FROM batches WHERE batch_id = ?", (batch_id,)).fetchone()
        if b is None:
            raise NotFound(f"no batch {batch_id}")
        if b["status"] != "OPEN":
            raise KnowledgeError(f"batch {batch_id} is closed ({b['closed_reason']}); start a new batch")
        if person_key(b["actor"]) != person_key(actor):
            raise KnowledgeError(f"batch {batch_id} belongs to another uploader")
        if b["files"] + 1 > lim.max_batch_files:
            raise KnowledgeError(f"batch {batch_id}: the limit is {lim.max_batch_files} files per batch")
        if b["bytes"] + size > lim.max_batch_bytes:
            raise KnowledgeError(f"batch {batch_id}: the limit is {lim.max_batch_bytes} bytes per batch")
        self.db.execute("UPDATE batches SET files = files + 1, bytes = bytes + ?, last_at = ? WHERE batch_id = ?",
                        (size, now, batch_id))
        return batch_id

    def _expire_batches(self, now: str) -> None:
        from datetime import timedelta
        t = datetime.fromisoformat(now.replace("Z", "+00:00")) - timedelta(minutes=BATCH_IDLE_MINUTES)
        cut = t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        self.db.execute("UPDATE batches SET status = 'CLOSED', closed_reason = 'idle for 60 minutes' WHERE status = "
                        "'OPEN' AND last_at < ?", (cut,))

    def batch(self, batch_id: str) -> dict:
        self._expire_batches(self._now())
        b = self.db.execute("SELECT * FROM batches WHERE batch_id = ?", (batch_id,)).fetchone()
        if b is None:
            raise NotFound(f"no batch {batch_id}")
        return {**dict(b), "countries": json.loads(b["countries"]),
                "document_ids": [r[0] for r in self.db.execute("SELECT document_id FROM documents WHERE batch_id = ? "
                                                               "ORDER BY document_id", (batch_id,))]}

    def _link(self, doc_id: str, country: str, stem: str, applications: Iterable[str], actor: str) -> bool:
        """A per-country document link; its series (C-3: a newer version of the same document) is per country."""
        if self.db.execute("SELECT 1 FROM document_scopes WHERE document_id = ? AND country = ?",
                           (doc_id, country)).fetchone():
            return False
        series = j([country, stem])
        seq = (self.db.execute("SELECT MAX(series_seq) FROM document_scopes WHERE series_key = ?",
                               (series,)).fetchone()[0] or 0) + 1
        self.db.execute("INSERT INTO document_scopes VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (doc_id, country, j(sorted({norm_text(a) for a in applications})), series, seq, actor,
                         self._now()))
        return True

    def document(self, doc_id: str, country: str | None = None) -> dict:
        """The document with its per-country ``scopes``. ``countries`` and ``applications`` are the union of
        the links; with ``country``, ``series_key``/``series_seq``/``applications`` are that country's link."""
        if self._memo is not None and ("d", doc_id, country) in self._memo:
            return self._memo[("d", doc_id, country)]
        r = self.db.execute("SELECT * FROM documents WHERE document_id = ?", (doc_id,)).fetchone()
        if r is None:
            raise NotFound(f"no document {doc_id}")
        scopes = [{**dict(s), "applications": json.loads(s["applications"])} for s in self.db.execute(
            "SELECT * FROM document_scopes WHERE document_id = ? ORDER BY country", (doc_id,))]
        d = {**dict(r), "scopes": scopes, "countries": [s["country"] for s in scopes],
             "applications": sorted({a for s in scopes for a in s["applications"]})}
        link = next((s for s in scopes if s["country"] == country), None)
        if link:
            d.update(series_key=link["series_key"], series_seq=link["series_seq"], applications=link["applications"])
        if self._memo is not None:
            self._memo[("d", doc_id, country)] = d
        return d

    def add_blocks(self, doc_id: str, blocks: list[dict], actor: str = "reader") -> None:
        """The reader's output (``cmon.kb.ingest``): UPLOADED -> PROCESSING -> EXTRACTED."""
        with self.tx():
            d = self.document(doc_id)
            if d["status"] != DOC_UPLOADED:
                raise KnowledgeError(f"document {doc_id[:12]} is {d['status']}; blocks are added once")
            self._doc_status(doc_id, DOC_PROCESSING, actor)
            for i, b in enumerate(blocks):
                if b.get("document_id") not in (None, doc_id):
                    raise KnowledgeError(f"block {b.get('block_id')} belongs to another document")
                self.db.execute("INSERT INTO blocks (document_id, block_id, kind, locator, content, ord, method, "
                                "confidence) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                (doc_id, str(b["block_id"]), b["kind"], j(b.get("locator") or {}),
                                 j(b.get("content") or {}), i, b.get("method"), b.get("confidence")))
            self._doc_status(doc_id, DOC_EXTRACTED, actor)

    def fail_document(self, doc_id: str, reason: str, actor: str = "reader") -> None:
        with self.tx():
            self._doc_status(doc_id, DOC_FAILED, actor, reason)
            self.db.execute("UPDATE documents SET reason = ? WHERE document_id = ?", (reason, doc_id))

    def _doc_status(self, doc_id: str, new: str, actor: str, reason: str | None = None) -> None:
        old = self.document(doc_id)["status"]
        ok = {DOC_UPLOADED: {DOC_PROCESSING, DOC_FAILED}, DOC_PROCESSING: {DOC_EXTRACTED, DOC_FAILED}}
        if new not in ok.get(old, set()):
            raise KnowledgeError(f"document {doc_id[:12]}: {old} -> {new} is not allowed")
        self.db.execute("UPDATE documents SET status = ? WHERE document_id = ?", (new, doc_id))
        self.audit(actor, None, None, "document_status", [doc_id], before=old, after=new, reason=reason)

    def blocks(self, doc_id: str) -> list[dict]:
        return [{"block_id": r["block_id"], "document_id": doc_id, "kind": r["kind"],
                 "locator": json.loads(r["locator"]), "content": json.loads(r["content"]), "method": r["method"],
                 "confidence": r["confidence"]}
                for r in self.db.execute("SELECT * FROM blocks WHERE document_id = ? ORDER BY ord", (doc_id,))]

    def blocks_headers(self, doc_id: str, block_id: str) -> list:
        b = next((x for x in self.blocks(doc_id) if x["block_id"] == block_id), None)
        if b is None or b["kind"] != "table":
            raise NotFound(f"no table {block_id} in {doc_id}")
        return b["content"].get("headers") or b["content"].get("columns") or []

    def confirm_mapping(self, columns: list, mapping: dict, actor: str, country: str) -> str:
        """The admin's confirmed mapping for a header set; reused for every table with the same headers."""
        self.require(actor, "kb_editor", country)
        m = X.validate_mapping(mapping)
        have = {norm_text(x) for x in X.column_names(columns)}
        subs = list(m["types"].values()) if "split_by" in m else [m]
        unknown = sorted({c for s in subs for c in s["columns"] if c not in have} |
                         ({m["split_by"]} - have if "split_by" in m else set()))
        if unknown:
            raise X.MappingError(f"mapped columns not in the table: {', '.join(unknown)}")
        sig = X.mapping_signature(columns)
        with self.tx():
            old = self.db.execute("SELECT mapping FROM mappings WHERE signature = ?", (sig,)).fetchone()
            prev = json.loads(old["mapping"]) if old else {}
            if "split_by" in m and prev.get("split_by") == m["split_by"]:  # D6: types are confirmed one at a time
                m = {"split_by": m["split_by"], "types": dict(sorted({**prev["types"], **m["types"]}.items()))}
            self.db.execute("INSERT OR REPLACE INTO mappings VALUES (?, ?, ?, ?)", (sig, j(m), actor, self._now()))
            self.audit(actor, "kb_editor", country, "mapping_confirmed", [sig],
                       before=json.loads(old["mapping"]) if old else None, after=m)
        return sig

    def _mappings(self) -> dict:
        return {r["signature"]: json.loads(r["mapping"]) for r in self.db.execute("SELECT * FROM mappings")}

    # --- processing --------------------------------------------------------------------------------------
    def process(self, country: str, document_ids: Iterable[str], actor: str, *, reprocess: bool = False) -> dict:
        """One run: extraction from confirmed mappings and text-rule candidates, entity resolution, facts with
        provenance, quality checks and clarifications. Writes a reconciliation in which every read item is
        accepted, rejected, skipped or unresolved, with a reason code (nothing silently ignored). A document
        already processed for this country is not extracted again (listed under ``already_processed``) unless
        ``reprocess`` is set, for example after a new mapping was confirmed."""
        country = country.upper()
        self.require(actor, "kb_editor", country)
        with self.tx():
            if self.db.execute("SELECT 1 FROM runs WHERE country = ? AND status = 'RUNNING'", (country,)).fetchone():
                raise KnowledgeError(f"a run for {country} is already in progress")
            docs = sorted({str(d) for d in document_ids})
            for d in docs:
                doc = self.document(d, country)
                if country not in doc["countries"]:
                    raise KnowledgeError(f"document {d[:12]} is not tagged for {country}")
                if doc["status"] != DOC_EXTRACTED:
                    raise KnowledgeError(f"document {d[:12]} is {doc['status']}, not {DOC_EXTRACTED}")
            for b in sorted({self.document(d)["batch_id"] for d in docs} - {None}):
                self.db.execute("UPDATE batches SET status = 'CLOSED', closed_reason = 'processing started' WHERE "
                                "batch_id = ? AND status = 'OPEN'", (b,))
            run = self.db.execute("INSERT INTO runs (country, document_ids, status, actor, started_at) VALUES "
                                  "(?, ?, 'RUNNING', ?, ?)", (country, j(docs), actor, self._now())).lastrowid
            self.audit(actor, "kb_editor", country, "run_started", [run], after={"documents": docs})
            mappings = self._mappings()
            recon = []
            done = set()
            if not reprocess:
                for r in self.db.execute("SELECT document_ids FROM runs WHERE country = ? AND status = 'DONE'",
                                         (country,)):
                    done |= set(json.loads(r["document_ids"]))
            skipped_docs = [d for d in docs if d in done]
            docs = [d for d in docs if d not in done]
            self._bulk = []
            try:
                for d in docs:
                    doc = self.document(d, country)
                    items, not_extracted = X.read(d, self.blocks(d), mappings, country, tuple(doc["countries"]))
                    self._rcache = {}
                    for it in items:
                        if it.outcome is None:
                            self._accept(it, doc, country, run, actor)
                    self._rcache = None
                    recon.append(_reconcile(doc, items, not_extracted))
                self._reevaluate(country, actor)
                created, self._bulk = self._bulk, None
            finally:
                self._bulk = None
                self._rcache = None
            if created:
                self.audit(actor, "kb_editor", country, "facts_created", [run] + sorted(created),
                           after={"facts": len(created)})
            self.db.execute("UPDATE runs SET status = 'DONE', finished_at = ?, reconciliation = ? WHERE run_id = ?",
                            (self._now(), j(recon), run))
            self.audit(actor, "kb_editor", country, "run_done", [run],
                       after={"documents": len(docs), "read": sum(r["counts"]["read"] for r in recon)})
            clar = self.refresh_checks(country, actor=actor)
            for other in self._linked_countries(country):  # cross-country questions (QT-2) live in one country
                self.refresh_checks(other, actor=actor)
            return {"run_id": run, "country": country, "reconciliation": recon, "clarifications": clar,
                    "merge_proposals": self.merge_proposals(country),
                    "already_processed": [{"document_id": d, "document": self.document(d)["name"],
                                           "message": "already processed; not extracted again"}
                                          for d in skipped_docs]}

    def reconciliation(self, run_id: int) -> list[dict]:
        r = self.db.execute("SELECT reconciliation FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return json.loads(r["reconciliation"]) if r and r["reconciliation"] else []

    def _accept(self, it: X.Item, doc: dict, country: str, run: int, actor: str) -> None:
        refs: dict[X.Ref, tuple[str, str]] = {}
        shared = any(c.predicate in ("owning_country", "shared_by") for c in it.claims)
        subject = it.claims[0].subject if it.claims else None
        ocr = any("OCR" in c.flags for c in it.claims)
        if it.held:
            cur = self.db.execute("INSERT OR IGNORE INTO candidates (country, document_id, block_id, locator, text, "
                                  "claims, method, reason, run_id, created_at) VALUES (?, ?, ?, ?, ?, ?, "
                                  "'TABLE_MAPPING', ?, ?, ?)",
                                  (country, doc["document_id"], it.block_id, j(it.locator), str(it.text or "")[:500],
                                   j([{"monitoring": it.held}]), "monitoring name with no inventory identifier", run,
                                   self._now()))
            if cur.rowcount:
                self.audit(actor, "kb_editor", country, "monitoring_candidate_held",
                           [doc["document_id"], it.block_id], after=it.held)
            it.close("unresolved", "MONITORING_UNMAPPED",
                     f"{it.held['tool']} name {it.held['resource_id']!r} has no inventory identifier; held as a "
                     f"candidate for review (never merged automatically)")
            return
        if it.labels and not it.claims:  # OCR identifier labels: matched against known entities, never trusted
            known, unknown = [], []
            for tok in it.labels:
                res = self._resolve(X.Ref("ci", tok, loose=True), country, shared=False, actor=actor, create=False)
                (known if isinstance(res, tuple) else unknown).append(tok)
            if unknown:
                self._ocr_candidate(it, doc, country, run, actor, ", ".join(unknown))
            else:
                it.close("skipped", "OCR_LABEL_ONLY", f"OCR label(s) {', '.join(known)} match known entities; "
                                                      f"nothing new is stated")
            return
        for c in it.claims:
            for ref in (c.subject, c.object):
                if ref is None or ref in refs:
                    continue
                res = self._resolve(ref, country, shared=shared and ref == subject, actor=actor, create=not ocr)
                if res is None:  # OCR identifier matching nothing known: a candidate, never a new component
                    self._ocr_candidate(it, doc, country, run, actor, ref.id)
                    return
                if isinstance(res, str):  # ambiguity: never guess
                    it.close("unresolved", "AMBIGUOUS_IDENTITY", res)
                    return
                refs[ref] = res
        prov = {"document_id": doc["document_id"], "document_version": doc["series_seq"], "block_id": it.block_id,
                "locator": it.locator, "text": it.text, "run_id": run}
        makers = sorted({doc["uploaded_by"], actor})
        for c in it.claims:
            sid, s_cls = refs[c.subject]
            oid, o_cls = refs[c.object] if c.object is not None else (None, None)
            cls = c.evidence_class
            if cls == DOCUMENTED and APPROVED_ALIAS in (s_cls, o_cls):
                cls = APPROVED_ALIAS
            self.put_fact(c.kind, sid, c.predicate, oid, c.value, c.attributes, cls, c.method, makers,
                          {**prov, "method": c.method, **({"text": c.sentence} if c.sentence else {})},
                          confidence=c.confidence, flags=c.flags)
            if c.kind == "entity" and c.subject.subtype and cls != INFERRED:  # a documented type fills a blank one
                if self.db.execute("UPDATE entities SET subtype = ? WHERE entity_id = ? AND subtype IS NULL",
                                   (c.subject.subtype, sid)).rowcount:
                    self._entity_changed(sid)
            if c.predicate == "alias" and c.kind == "attribute":
                self._alias(sid, str(c.value), None, None, makers[0], f"document {doc['name']}")
            if c.predicate == "monitored_as":
                self._alias(oid, c.attributes.get("resource_id", ""), self._entity(sid)["primary_id"],
                            c.attributes.get("resource_id"), makers[0], f"document {doc['name']}")
        it.close("accepted")

    def _ocr_candidate(self, it: X.Item, doc: dict, country: str, run: int, actor: str, ident: str) -> None:
        claims = j([{"kind": c.kind, "subject": vars(c.subject), "predicate": c.predicate,
                     "object": vars(c.object) if c.object else None, "value": c.value, "attributes": c.attributes}
                    for c in it.claims] or [{"labels": it.labels, "locator": it.locator}])
        cur = self.db.execute("INSERT OR IGNORE INTO candidates (country, document_id, block_id, locator, text, claims, "
                              "method, reason, run_id, created_at) VALUES (?, ?, ?, ?, ?, ?, 'OCR', ?, ?, ?)",
                              (country, doc["document_id"], it.block_id, j(it.locator), str(it.text or "")[:500],
                               claims, f"OCR identifier {ident!r} matches no known entity", run, self._now()))
        if cur.rowcount:
            self.audit(actor, "kb_editor", country, "ocr_candidate_held", [doc["document_id"], it.block_id],
                       after={"identifier": ident})
        it.close("unresolved", "OCR_IDENTIFIER_UNVERIFIED",
                 f"OCR read {ident!r}, which matches no known entity; kept as an INFERRED candidate for review")

    # --- order independence (Tala's run) -------------------------------------------------------------------
    def _reevaluate(self, country: str, actor: str) -> dict:
        """After every run, held items are judged again against the current entities, so the same documents in
        any processing order give the same facts and entity IDs:
        - a component named only by text rules (no inventory row yet) whose identifier is now inventoried as
          another entity type in the same country: its INFERRED facts move to that entity (``merged_into``);
        - an OCR candidate whose identifiers now all match known entities: its statement becomes an INFERRED
          fact with its original provenance, or (labels only) it is resolved with nothing new stated."""
        moved, resolved = 0, 0
        for _ in range(10):  # to a fixed point; each pass can only shrink the held set
            n = self._retype_loose(country, actor) + self._canonicalise(country, actor) + \
                self._resolve_candidates(country, actor)
            if not n:
                break
            moved, resolved = moved + n, resolved
        return {"changed": moved}

    def _retype_loose(self, country: str, actor: str) -> int:
        n = 0
        rows = self.db.execute(
            "SELECT e.* FROM entities e WHERE e.type = 'ci' AND e.merged_into IS NULL AND (e.country = ? OR "
            "e.country IS NULL) AND NOT EXISTS (SELECT 1 FROM facts f WHERE (f.subject = e.entity_id OR f.object = "
            "e.entity_id) AND (f.method NOT IN ('TEXT_RULE', 'OCR') OR f.status = 'APPROVED')) ORDER BY e.entity_id",
            (country,)).fetchall()
        for e in rows:
            twins = [t for t in self.db.execute(
                "SELECT e.* FROM entity_keys k JOIN entities e ON e.entity_id = k.entity_id WHERE k.key = ? AND "
                "k.kind = 'primary' AND e.merged_into IS NULL AND e.entity_id != ? AND e.type NOT IN ('ci', "
                "'location', 'monitoring_tool') AND e.country IS ?", (e["key"], e["entity_id"], e["country"]))]
            if len({t["type"] for t in twins}) != 1:
                continue
            target = twins[0]["entity_id"]
            self._repoint(e["entity_id"], target, actor, f"re-pointed to {twins[0]['primary_id']}")
            self.audit(actor, None, country, "entity_retyped", [e["entity_id"], target],
                       reason="named by text rules first; now inventoried as " + twins[0]["type"])
            n += 1
        return n

    def _repoint(self, old: str, target: str, actor: str, why: str) -> None:
        """Move an entity's unapproved facts, aliases and keys to ``target``; ``old`` keeps ``merged_into``."""
        for f in self.db.execute("SELECT * FROM facts WHERE (subject = ? OR object = ?) AND status != ?",
                                 (old, old, REJECTED)).fetchall():
            s = target if f["subject"] == old else f["subject"]
            o = target if f["object"] == old else f["object"]
            for p in self.db.execute("SELECT * FROM provenance WHERE fact_id = ? ORDER BY id",
                                     (f["fact_id"],)).fetchall():
                nid = self.put_fact(f["kind"], s, f["predicate"], o, json.loads(f["value"]) if f["value"] else None,
                                    json.loads(f["attributes"]), f["evidence_class"], f["method"],
                                    json.loads(f["makers"]), {**dict(p), "locator": json.loads(p["locator"])},
                                    confidence=f["confidence"], flags=json.loads(f["review_flags"]))
                if nid and nid != f["fact_id"]:  # re-keyed back to an earlier key: revive its duplicate copy
                    self.db.execute("UPDATE facts SET status = ?, reject_code = NULL, reason = NULL WHERE fact_id = ? "
                                    "AND status = ? AND reject_code = 'duplicate'", (PENDING_REVIEW, nid, REJECTED))
                    self._facts_changed([nid])
            self._set_fact(f["fact_id"], actor, why, status=REJECTED, reject_code="duplicate", reason=why)
        for k in self.db.execute("SELECT key, kind FROM entity_keys WHERE entity_id = ?", (old,)).fetchall():
            self.db.execute("INSERT OR IGNORE INTO entity_keys VALUES (?, ?, ?)", (k["key"], target, k["kind"]))
        for fm in self.db.execute("SELECT * FROM entity_forms WHERE entity_id = ?", (old,)).fetchall():
            self.db.execute("INSERT INTO entity_forms VALUES (?, ?, ?, ?) ON CONFLICT (entity_id, key) DO UPDATE SET "
                            "documented = MAX(documented, excluded.documented)",
                            (target, fm["key"], fm["display"], fm["documented"]))
        self.db.execute("UPDATE aliases SET entity_id = ? WHERE entity_id = ?", (target, old))
        self.db.execute("UPDATE entities SET merged_into = ? WHERE entity_id = ?", (target, old))
        self.db.execute("UPDATE entities SET subtype = (SELECT subtype FROM entities WHERE entity_id = ?) WHERE "
                        "entity_id = ? AND subtype IS NULL", (old, target))
        self._entity_changed(old, target)
        self.db.execute("UPDATE merge_proposals SET status = 'WITHDRAWN' WHERE status = 'PROPOSED' AND (a = ? OR b = ?)",
                        (old, old))

    def _canonicalise(self, country: str, actor: str) -> int:
        """An entity named by several forms of one identifier (``xa-db01`` and ``xa-db01.xa.example``, joined by
        the first-label rule I-1) gets its primary by rule, not by processing order: a form a documented
        inventory row used, then the shortest normalised form, then lexical order. The entity ID follows the
        primary (``type|country|key``). Entities with facts a person approved, confirmed or provided are never
        re-keyed; facts approved only by the automatic run (SD-13a) are, so the active set does not depend on
        upload order (AA-3): the re-keyed facts leave the next automatic version and their copies enter it."""
        n = 0
        rows = self.db.execute("SELECT * FROM entities WHERE merged_into IS NULL AND (country = ? OR country IS NULL) "
                               "AND entity_id IN (SELECT entity_id FROM entity_forms GROUP BY entity_id HAVING "
                               "COUNT(*) > 1) ORDER BY entity_id", (country,)).fetchall()
        for e in rows:
            forms = self.db.execute("SELECT * FROM entity_forms WHERE entity_id = ?", (e["entity_id"],)).fetchall()
            best = min(forms, key=lambda f: (-f["documented"], len(f["key"]), f["key"]))
            if best["key"] == e["key"] or self.db.execute(
                    "SELECT 1 FROM facts WHERE (subject = ? OR object = ?) AND status = ? AND (evidence_class = ? OR "
                    "protected = 1 OR confirmed_by != '[]' OR NOT EXISTS (SELECT 1 FROM version_facts vf JOIN "
                    "kb_versions v ON v.version_id = vf.version_id WHERE vf.fact_id = facts.fact_id AND v.method = ?))",
                    (e["entity_id"], e["entity_id"], APPROVED, ADMIN_PROVIDED, "auto (SD-13a)")).fetchone():
                continue
            target = short_hash(e["type"], e["country"] or "", best["key"])
            t = self.db.execute("SELECT * FROM entities WHERE entity_id = ?", (target,)).fetchone()
            if t is None:
                self.db.execute("INSERT INTO entities (entity_id, type, subtype, country, primary_id, key, name, "
                                "created_at, merged_into, block) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)",
                                (target, e["type"], e["subtype"], e["country"], best["display"], best["key"],
                                 e["name"], self._now(), proposal_block(best["key"])))
                self.db.execute("INSERT OR IGNORE INTO entity_keys VALUES (?, ?, 'primary')", (best["key"], target))
            elif t["merged_into"] is not None:
                self.db.execute("UPDATE entities SET merged_into = NULL WHERE entity_id = ?", (target,))
                self._entity_changed(target)
            self._repoint(e["entity_id"], target, actor, f"primary identifier is {best['display']} (by rule)")
            self.audit(actor, None, country, "entity_rekeyed", [e["entity_id"], target],
                       reason=f"primary identifier chosen by rule: {best['display']}")
            n += 1
        return n

    def _resolve_candidates(self, country: str, actor: str) -> int:
        n = 0
        for c in self.db.execute("SELECT * FROM candidates WHERE country = ? AND status = 'PENDING_REVIEW' ORDER BY "
                                 "candidate_id", (country,)).fetchall():
            claims = json.loads(c["claims"])
            if claims and "monitoring" in claims[0]:
                continue  # decided only by an answer to its QT-4 question
            if claims and "labels" in claims[0]:
                if all(isinstance(self._resolve(X.Ref("ci", t, loose=True), country, shared=False, actor=actor,
                                                create=False), tuple) for t in claims[0]["labels"]):
                    self._close_candidate(c, actor, "labels now match known entities; nothing new is stated")
                    n += 1
                continue
            built = [X.Claim(x["kind"], X.Ref(**x["subject"]), x["predicate"],
                             X.Ref(**x["object"]) if x["object"] else None, x["value"], x["attributes"],
                             method="OCR", evidence_class=INFERRED, confidence="LOW", flags=("OCR",)) for x in claims]
            refs = {}
            for cl in built:
                for ref in (cl.subject, cl.object):
                    if ref is not None and ref not in refs:
                        refs[ref] = self._resolve(ref, country, shared=False, actor=actor, create=False)
            if not all(isinstance(v, tuple) for v in refs.values()):
                continue
            doc = self.document(c["document_id"], country)
            run = self.db.execute("SELECT actor FROM runs WHERE run_id = ?", (c["run_id"],)).fetchone()
            makers = sorted({doc["uploaded_by"], run["actor"] if run else actor})
            prov = {"document_id": c["document_id"], "document_version": doc["series_seq"], "block_id": c["block_id"],
                    "locator": json.loads(c["locator"]), "text": c["text"], "run_id": c["run_id"], "method": "OCR"}
            for cl in built:
                self.put_fact(cl.kind, refs[cl.subject][0], cl.predicate, refs[cl.object][0] if cl.object else None,
                              cl.value, cl.attributes, INFERRED, "OCR", makers, prov, confidence="LOW", flags=("OCR",))
            self._close_candidate(c, actor, "identifiers now match known entities; held as an INFERRED fact")
            n += 1
        return n

    def _close_candidate(self, c: Any, actor: str, why: str) -> None:
        self.db.execute("UPDATE candidates SET status = 'RESOLVED', decided_by = ?, decided_at = ?, reason = ? WHERE "
                        "candidate_id = ?", (actor, self._now(), why, c["candidate_id"]))
        self.audit(actor, None, c["country"], "ocr_candidate_resolved", [c["candidate_id"], c["document_id"]],
                   reason=why)

    def candidates(self, country: str, status: str = "PENDING_REVIEW") -> list[dict]:
        """OCR candidates awaiting review (they never create components, merges or questions on their own)."""
        return [{**dict(r), "locator": json.loads(r["locator"]), "claims": json.loads(r["claims"])}
                for r in self.db.execute("SELECT * FROM candidates WHERE country = ? AND status = ? ORDER BY "
                                         "candidate_id", (country.upper(), status))]

    # --- facts --------------------------------------------------------------------------------------------
    def put_fact(self, kind: str, subject: str, predicate: str, obj: str | None, value: Any, attributes: dict,
                 evidence_class: str, method: str, makers: list[str], prov: dict, *, confidence: str | None = None,
                 flags: Iterable[str] = (), protected: bool = False, country: str | None = "subject") -> str:
        """Insert a fact, or add a provenance item to the identical fact (C-1: identical values corroborate).
        Never resurrects a rejected fact. Returns the fact ID."""
        val = j(value) if value is not None else None
        attrs = j(attributes or {})
        # an admin item is its own fact (protected, own provenance), even when a document states the same value
        fid = short_hash(kind, subject, predicate, obj, val, attrs, *(["admin"] if evidence_class == ADMIN_PROVIDED
                                                                       else []))
        if country == "subject":  # a fact belongs to its subject's country; None for a shared CI (owning country)
            country = self._entity(subject, copy=False)["country"]
        old = self.db.execute("SELECT makers, review_flags, evidence_class FROM facts WHERE fact_id = ?",
                              (fid,)).fetchone()
        now = self._now()
        if old is None:
            self.db.execute(
                "INSERT INTO facts (fact_id, kind, subject, predicate, object, value, attributes, country, "
                "evidence_class, status, confidence, method, protected, makers, edited_by, confirmed_by, review_flags, "
                "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', '[]', ?, ?)",
                (fid, kind, subject, predicate, obj, val, attrs, country, evidence_class, PENDING_REVIEW, confidence,
                 method, int(protected), j(sorted(set(makers))), j(sorted(set(flags))), now))
            if self._bulk is not None:  # one audit entry per run (``audit``), without building each detail
                self._bulk.append(fid)
            else:
                self.audit(makers[0], None, country, "fact_created", [fid],
                           after={"kind": kind, "subject": subject, "predicate": predicate, "object": obj,
                                  "value": value, "evidence_class": evidence_class})
        else:
            upd = {"makers": j(sorted(set(json.loads(old["makers"])) | set(makers))),
                   "review_flags": j(sorted(set(json.loads(old["review_flags"])) | set(flags)))}
            if old["evidence_class"] == INFERRED and evidence_class == DOCUMENTED:
                # now stated in a document as well; method and confidence follow the documented statement, so
                # the result does not depend on which came first
                upd.update(evidence_class=DOCUMENTED, method=method, confidence=confidence)
            self.db.execute("UPDATE facts SET " + ", ".join(f"{k} = ?" for k in upd) + " WHERE fact_id = ?",
                            list(upd.values()) + [fid])
        self._facts_changed([fid])
        self.db.execute("INSERT OR IGNORE INTO provenance (fact_id, document_id, document_version, block_id, locator, "
                        "text, method, extracted_at, run_id, ref) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (fid, prov.get("document_id"), prov.get("document_version"), prov.get("block_id"),
                         j(prov.get("locator") or {}), str(prov.get("text") or "")[:500], prov.get("method", method),
                         now, prov.get("run_id"), prov.get("ref")))
        return fid

    def fact(self, fid: str) -> dict:
        r = self.db.execute("SELECT * FROM facts WHERE fact_id = ?", (fid,)).fetchone()
        if r is None:
            raise KnowledgeError(f"no fact {fid}")
        d = self._fact_row(r)
        d["provenance"] = self.provenance(fid)
        return d

    @staticmethod
    def _fact_row(r: sqlite3.Row) -> dict:
        d = dict(r)
        for k in ("attributes", "makers", "edited_by", "confirmed_by", "review_flags"):
            s = d[k]
            d[k] = [] if s == "[]" else {} if s == "{}" else json.loads(s)
        v = d["value"]
        d["value"] = None if v is None else (v[1:-1] if v[:1] == '"' and '\\' not in v and v.count('"') == 2
                                             else json.loads(v))
        d["protected"] = bool(d["protected"])
        return d

    @staticmethod
    def _prov_row(r: sqlite3.Row) -> dict:
        return {"document_id": r["document_id"], "document": r["name"], "document_version": r["document_version"],
                "block_id": r["block_id"], **json.loads(r["locator"]), "text": r["text"], "method": r["method"],
                "extracted_at": r["extracted_at"], **({"ref": r["ref"]} if r["ref"] else {})}

    def facts(self, fids: Iterable[str], *, provenance: bool = True) -> list[dict]:
        """Many facts in two queries (KB-D4), in the order given. Same shape as ``fact()``."""
        ids = list(fids)
        if not ids:
            return []
        memo = self._memo
        if memo is not None:  # a read-only scope: each fact is built once
            def got(i):
                return memo.get(("f", i, provenance)) or (memo.get(("f", i, True)) if not provenance else None)
            want = [i for i in dict.fromkeys(ids) if got(i) is None]
            if want:
                for f in self._facts_load(want, provenance):
                    memo[("f", f["fact_id"], provenance)] = f
            return [got(i) for i in ids]
        return self._facts_load(ids, provenance)

    def _facts_changed(self, ids: Iterable[str] | None = None, **cols: Any) -> None:
        """A fact write: the cached copies are dropped, or (``cols``, a plain column update) brought up to date."""
        if ids is None:
            self._fcache = {}
            return
        for i in ids:
            if cols and i in self._fcache:
                self._fcache[i].update(cols)
            else:
                self._fcache.pop(i, None)

    def _facts_load(self, ids: list[str], provenance: bool) -> list[dict]:
        if not provenance:
            return self._facts_read(ids, False)
        ver = self.db.execute("PRAGMA data_version").fetchone()[0]
        if ver != self._fver:  # another connection committed: nothing cached is trusted
            self._fcache, self._fver = {}, ver
        cache = self._fcache
        want = [i for i in dict.fromkeys(ids) if i not in cache]
        got = {i: cache[i] for i in dict.fromkeys(ids) if i in cache}
        if want:
            got.update(zip(want, self._facts_read(want, True)))
        self._fcache = got  # the last load only: memory stays bounded by one load
        return [_fact_copy(got[i]) for i in ids]

    def _facts_read(self, ids: list[str], provenance: bool) -> list[dict]:
        """Same rows as ``_fact_row`` / ``_prov_row`` give, built from plain tuples (KB-D4): a JSON list of
        names (makers, flags) repeated across facts is parsed once and each fact gets its own copy."""
        arg = j(sorted(set(ids)))
        cur = self.db.cursor()
        cur.row_factory = None
        cur.execute("SELECT * FROM facts WHERE fact_id IN (SELECT value FROM json_each(?))", (arg,))
        cols = [c[0] for c in cur.description]
        lists = [cols.index(k) for k in ("makers", "edited_by", "confirmed_by", "review_flags")]
        i_attr, i_val, i_prot, i_id = (cols.index(k) for k in ("attributes", "value", "protected", "fact_id"))
        flat: dict[str, list] = {}
        loads = json.loads
        got = {}
        for row in cur:
            d = dict(zip(cols, row))
            for i in lists:
                s = row[i]
                if s == "[]":
                    d[cols[i]] = []
                    continue
                p = flat.get(s)
                if p is None:
                    p = loads(s)
                    if isinstance(p, list) and all(isinstance(x, str) for x in p):
                        flat[s] = p
                        p = list(p)
                else:
                    p = list(p)
                d[cols[i]] = p
            s = row[i_attr]
            d["attributes"] = {} if s == "{}" else loads(s)
            v = row[i_val]
            d["value"] = None if v is None else (v[1:-1] if v[:1] == '"' and '\\' not in v and v.count('"') == 2
                                                 else loads(v))
            d["protected"] = bool(row[i_prot])
            got[row[i_id]] = d
        missing = [i for i in ids if i not in got]
        if missing:
            raise KnowledgeError(f"no fact {missing[0]}")
        if provenance:
            for d in got.values():
                d["provenance"] = []
            cur = self.db.cursor()
            cur.row_factory = None
            cur.execute("SELECT p.fact_id, p.document_id, d.name, p.document_version, p.block_id, p.locator, p.text, "
                        "p.method, p.extracted_at, p.ref FROM provenance p LEFT JOIN documents d ON d.document_id = "
                        "p.document_id WHERE p.fact_id IN (SELECT value FROM json_each(?)) ORDER BY p.id", (arg,))
            for fid, did, name, dver, blk, loc, text, meth, at, ref in cur:
                p = {"document_id": did, "document": name, "document_version": dver, "block_id": blk}
                if loc != "{}":
                    p.update(loads(loc))
                p.update(text=text, method=meth, extracted_at=at)
                if ref:
                    p["ref"] = ref
                got[fid]["provenance"].append(p)
        return [got[i] for i in ids]

    def fact_counts(self, country: str) -> dict:
        """Counts of the facts a country sees (its own, and shared-CI facts), by status, evidence class and kind,
        computed in SQLite (KB-D4: summaries never load every fact)."""
        out: dict[str, dict] = {"status": {}, "evidence_class": {}, "kind": {}}
        base = ("FROM facts f LEFT JOIN entities e ON e.entity_id = f.subject WHERE f.country = ? OR "
                "(f.country IS NULL AND e.country IS NULL)")
        for col in out:
            for r in self.db.execute(f"SELECT f.{col} AS k, COUNT(*) AS n {base} GROUP BY f.{col} ORDER BY 1",
                                     (country,)):
                out[col][r["k"]] = r["n"]
        r = self.db.execute(f"SELECT COUNT(*) AS n, SUM(f.kind = 'relationship' AND f.status != 'REJECTED') AS rel, "
                            f"SUM(f.evidence_class = 'INFERRED' AND f.status != 'REJECTED') AS inf {base}",
                            (country,)).fetchone()
        out.update(total=r["n"], relationships=r["rel"] or 0, unconfirmed=r["inf"] or 0)
        return out

    def provenance(self, fid: str) -> list[dict]:
        return [self._prov_row(r) for r in self.db.execute(
            "SELECT p.*, d.name FROM provenance p LEFT JOIN documents d ON d.document_id = p.document_id "
            "WHERE p.fact_id = ? ORDER BY p.id", (fid,))]

    def _set_fact(self, fid: str, actor: str, why: str | None = None, /, **cols: Any) -> None:
        before = {k: v for k, v in dict(self.db.execute("SELECT * FROM facts WHERE fact_id = ?", (fid,)).fetchone())
                  .items() if k in cols}
        if before == cols:
            return
        self.db.execute("UPDATE facts SET " + ", ".join(f"{k} = ?" for k in cols) + " WHERE fact_id = ?",
                        list(cols.values()) + [fid])
        self._facts_changed([fid])
        self.audit(actor, None, self.db.execute("SELECT country FROM facts WHERE fact_id = ?", (fid,)).fetchone()[0],
                   "fact_updated", [fid], before=before, after=cols, reason=why)

    # --- entity resolution (contract 3, business rules 2) --------------------------------------------------
    def _entity(self, eid: str, *, copy: bool = True) -> dict:
        if self._memo is not None and ("e", eid) in self._memo:
            return self._memo[("e", eid)]
        d = self._ents.get(eid)
        if d is None:
            r = self.db.execute("SELECT * FROM entities WHERE entity_id = ?", (eid,)).fetchone()
            if r is None:
                raise KnowledgeError(f"no entity {eid}")
            d = self._ents[eid] = dict(r)
        if self._memo is not None:
            self._memo[("e", eid)] = dict(d)
            return self._memo[("e", eid)]
        return dict(d) if copy else d

    def _entity_changed(self, *eids: str) -> None:
        for e in eids:
            self._ents.pop(e, None)

    def _follow(self, eid: str) -> str:
        seen = set()
        while eid not in seen:
            seen.add(eid)
            nxt = self._entity(eid)["merged_into"]
            if nxt is None:
                return eid
            eid = nxt
        return eid

    def _resolve(self, ref: X.Ref, country: str, *, shared: bool, actor: str,
                 create: bool = True) -> tuple[str, str] | str | None:
        """``(entity_id, evidence_class)`` or an ambiguity reason. Exact key in the same country, then a shared
        CI by exact key, then the first FQDN label (I-1, ambiguity -> ASSET_AMBIGUOUS), then an APPROVED alias
        (R-2). Otherwise a new entity; similar identifiers in the same country only get a merge PROPOSAL.
        Inside one run's accept loop an exact-key hit or a created entity is remembered per (ref, country, shared)
        (KB-D4): nothing in that loop merges, re-keys or approves an alias, and no second entity can take the same
        exact key, so the answer cannot change. First-label, alias and text-rule (loose) answers are never
        remembered: an entity created later in the loop can make them ambiguous."""
        rc = self._rcache
        if rc is not None and not ref.loose:
            hit = rc.get((ref, country, shared))
            if hit is not None:
                return hit
            self._rstable = False
            res = self._resolve_uncached(ref, country, shared=shared, actor=actor, create=create)
            if self._rstable and isinstance(res, tuple):
                rc[(ref, country, shared)] = res
            return res
        return self._resolve_uncached(ref, country, shared=shared, actor=actor, create=create)

    def _resolve_uncached(self, ref: X.Ref, country: str, *, shared: bool, actor: str,
                          create: bool = True) -> tuple[str, str] | str | None:
        key = norm_id(ref.id)
        if not key:
            return "empty identifier"
        if ref.type == "location" and ref.subtype == "country":  # noqa: SIM102
            cc = key.upper()
            self._rstable = True
            return self._create(ref, cc, cc.casefold(), actor), DOCUMENTED
        cc = None if shared else (ref.country or country)
        scopes = [cc] if cc is None else [cc, None]

        def by_key(k: str, kind: str | None = None) -> list[dict]:
            q = ("SELECT e.* FROM entity_keys k JOIN entities e ON e.entity_id = k.entity_id WHERE k.key = ? AND "
                 "e.type = ? AND e.merged_into IS NULL" + (" AND k.kind = ?" if kind else ""))
            rows = [dict(r) for r in self.db.execute(q, (k, ref.type) + ((kind,) if kind else ()))]
            return [r for r in rows if r["country"] in scopes]

        exact = [e for e in by_key(key, "primary")]
        if ref.loose and not exact:  # text rule: the type comes from a known entity with this exact key
            rows = [dict(x) for x in self.db.execute(
                "SELECT e.* FROM entity_keys k JOIN entities e ON e.entity_id = k.entity_id WHERE k.key = ? AND "
                "k.kind = 'primary' AND e.merged_into IS NULL AND e.type NOT IN ('location', 'monitoring_tool')",
                (key,))]
            rows = [x for x in rows if x["country"] in scopes]
            if len({x["type"] for x in rows}) > 1:
                return f"ASSET_AMBIGUOUS: {ref.id} is known as {', '.join(sorted({x['type'] for x in rows}))}"
            exact = rows
        for scope in scopes:
            hit = [e for e in exact if e["country"] == scope]
            if hit:
                if hit[0]["key"] != key and not ref.loose:  # a documented form of a re-keyed entity (AA-3)
                    self._form(hit[0]["entity_id"], key, ref)
                self._rstable = True
                return hit[0]["entity_id"], DOCUMENTED
        label = first_label(key)
        cands = {e["entity_id"]: e for e in (by_key(label, "primary") if label else [])}
        cands.update({e["entity_id"]: e for e in by_key(key, "first_label")})
        if len(cands) > 1:
            return (f"ASSET_AMBIGUOUS: {ref.id} matches {', '.join(sorted(e['primary_id'] for e in cands.values()))} "
                    f"by its first label")
        if len(cands) == 1:
            eid = next(iter(cands))
            self._form(eid, key, ref)  # remembered, so the primary identifier is chosen by rule, not by order
            return eid, DOCUMENTED
        al = [dict(r) for r in self.db.execute(
            "SELECT e.* FROM aliases a JOIN entities e ON e.entity_id = a.entity_id WHERE a.alias_key = ? AND "
            "a.status = 'APPROVED' AND a.tool IS NULL AND e.type = ?", (key, ref.type))]
        al = {self._follow(e["entity_id"]) for e in al if e["country"] in scopes}
        if len(al) > 1:
            return f"{ref.id} is an approved alias of several entities"
        if al:
            return next(iter(al)), APPROVED_ALIAS
        if not create:
            return None
        self._rstable = True
        return self._create(ref, cc, key, actor), DOCUMENTED

    def _create(self, ref: X.Ref, cc: str | None, key: str, actor: str) -> str:
        eid = short_hash(ref.type, cc or "", key)
        if self.db.execute("SELECT 1 FROM entities WHERE entity_id = ?", (eid,)).fetchone():
            return eid
        self.db.execute("INSERT INTO entities (entity_id, type, subtype, country, primary_id, key, name, created_at, "
                        "merged_into, block) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)",
                        (eid, ref.type, ref.subtype, cc, norm_text(ref.id), key, None, self._now(),
                         proposal_block(key)))
        self.db.execute("INSERT INTO entity_keys VALUES (?, ?, 'primary')", (key, eid))
        self._form(eid, key, ref)
        lab = first_label(key)
        if lab and lab != key:
            self.db.execute("INSERT OR IGNORE INTO entity_keys VALUES (?, ?, 'first_label')", (lab, eid))
        self.audit(actor, None, cc, "entity_created", [eid], after={"type": ref.type, "subtype": ref.subtype,
                                                                     "country": cc, "identifier": ref.id})
        if cc is not None and ref.type != "location":  # I-2b: never across countries, never for shared CIs
            for o in self.db.execute("SELECT * FROM entities WHERE type = ? AND country = ? AND block = ? AND "
                                     "entity_id != ? AND merged_into IS NULL",
                                     (ref.type, cc, proposal_block(key), eid)).fetchall():
                s = proposal_score(key, o["key"], self.proposal_threshold)
                if s:
                    a, b = sorted((eid, o["entity_id"]))
                    cur = self.db.execute("INSERT OR IGNORE INTO merge_proposals (a, b, score, basis, status, "
                                          "proposed_by, created_at) VALUES (?, ?, ?, ?, 'PROPOSED', ?, ?)",
                                          (a, b, s[0], s[1], actor, self._now()))
                    if cur.rowcount:
                        self.audit("system", None, cc, "merge_proposed", [cur.lastrowid, a, b],
                                   after={"score": s[0], "basis": s[1]})
        return eid

    def _form(self, eid: str, key: str, ref: X.Ref) -> None:
        documented = 0 if ref.loose else 1
        self.db.execute("INSERT INTO entity_forms VALUES (?, ?, ?, ?) ON CONFLICT (entity_id, key) DO UPDATE SET "
                        "documented = MAX(documented, excluded.documented)", (eid, key, norm_text(ref.id), documented))

    def _alias(self, eid: str | None, alias: str, tool: str | None, resource_id: str | None, maker: str,
               source: str) -> None:
        """R-3 / I-6: a document alias or monitoring alias is a PROPOSAL; approving its fact approves it."""
        if eid is None or not norm_id(alias):
            return
        self.db.execute("INSERT OR IGNORE INTO aliases (entity_id, alias_key, alias_text, tool, resource_id, country, "
                        "status, maker, source, created_at) VALUES (?, ?, ?, ?, ?, ?, 'PROPOSED', ?, ?, ?)",
                        (eid, norm_id(alias), norm_text(alias), tool, resource_id, self._entity(eid)["country"],
                         maker, source, self._now()))

    def merge_proposals(self, country: str | None = None, status: str = "PROPOSED") -> list[dict]:
        out = []
        for r in self.db.execute("SELECT * FROM merge_proposals WHERE status = ? ORDER BY a, b", (status,)):
            a, b = self._entity(r["a"]), self._entity(r["b"])
            if country and a["country"] != country:
                continue
            out.append({**dict(r), "a_id": a["primary_id"], "b_id": b["primary_id"], "type": a["type"],
                        "country": a["country"]})
        return out

    def decide_merge(self, proposal_id: int, actor: str, decision: str, reason: str) -> None:
        """Confirm or reject a merge proposal. Confirming moves b's facts to a (as ADMIN-confirmed merges keep
        provenance), records b's key as an approved alias of a, and keeps b (``merged_into``)."""
        if decision not in ("confirm", "reject") or not norm_text(reason):
            raise KnowledgeError("decision is confirm or reject, with a reason")
        with self.tx():
            p = self.db.execute("SELECT * FROM merge_proposals WHERE id = ?", (proposal_id,)).fetchone()
            if p is None or p["status"] != "PROPOSED":
                raise KnowledgeError(f"merge proposal {proposal_id} is not open")
            a, b = self._entity(p["a"]), self._entity(p["b"])
            self.require(actor, "kb_editor", a["country"])
            if decision == "confirm":
                for f in self.db.execute("SELECT fact_id FROM facts WHERE (subject = ? OR object = ?) AND status != ?",
                                         (b["entity_id"], b["entity_id"], REJECTED)).fetchall():
                    old = self.fact(f["fact_id"])
                    s = a["entity_id"] if old["subject"] == b["entity_id"] else old["subject"]
                    o = a["entity_id"] if old["object"] == b["entity_id"] else old["object"]
                    for pv in old["provenance"]:
                        self.put_fact(old["kind"], s, old["predicate"], o, old["value"], old["attributes"],
                                      old["evidence_class"], old["method"], old["makers"] + [actor],
                                      {**pv, "locator": {k: pv[k] for k in ("sheet", "table", "row", "page", "section")
                                                         if k in pv}, "ref": f"merge proposal {proposal_id}"})
                    if old["status"] != APPROVED:
                        self._set_fact(old["fact_id"], actor, f"merged into {a['primary_id']}", status=REJECTED,
                                       reject_code="duplicate", reason=f"merge proposal {proposal_id}")
                self.db.execute("UPDATE entities SET merged_into = ? WHERE entity_id = ?", (a["entity_id"],
                                                                                          b["entity_id"]))
                self._entity_changed(b["entity_id"])
                self.db.execute("INSERT OR IGNORE INTO aliases (entity_id, alias_key, alias_text, country, status, "
                                "maker, approved_by, source, created_at) VALUES (?, ?, ?, ?, 'APPROVED', ?, ?, ?, ?)",
                                (a["entity_id"], b["key"], b["primary_id"], a["country"], p["proposed_by"], actor,
                                 f"merge proposal {proposal_id}", self._now()))
            self.db.execute("UPDATE merge_proposals SET status = ?, decided_by = ?, decided_at = ?, reason = ? WHERE "
                            "id = ?", ("CONFIRMED" if decision == "confirm" else "REJECTED", actor, self._now(),
                                       reason, proposal_id))
            self.audit(actor, "kb_editor", a["country"], f"merge_{decision}ed", [proposal_id, a["entity_id"],
                                                                                b["entity_id"]], reason=reason)
            self.refresh_checks(a["country"], actor=actor)


def _reconcile(doc: dict, items: list[X.Item], not_extracted: list) -> dict:
    """Per document, block and row: ``read = accepted + rejected + skipped + unresolved``."""
    def counts(xs):
        c = {"read": len(xs), "accepted": 0, "rejected": 0, "skipped": 0, "unresolved": 0}
        for x in xs:
            c[x.outcome] += 1
        return c
    blocks = []
    for bid in dict.fromkeys(i.block_id for i in items):
        xs = [i for i in items if i.block_id == bid]
        blocks.append({"block_id": bid, "container": xs[0].container, "counts": counts(xs),
                       "items": [{"locator": x.locator, "outcome": x.outcome, "reason_code": x.reason_code,
                                  "reason": x.reason} for x in xs if x.outcome != "accepted"]})
    return {"document_id": doc["document_id"], "document": doc["name"], "counts": counts(items), "blocks": blocks,
            "not_extracted": not_extracted}
