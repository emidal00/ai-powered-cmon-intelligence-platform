"""SD-13a (Owner, 2026-12-26): "Administrator upload alone should be sufficient. Automatically map, validate,
reconcile, approve and activate clearly supported knowledge. No mandatory manual confirmation, review or
activation. Ask the administrator only when information is ambiguous, conflicting or uncertain."

Business rules §5 (AA-1..AA-4, AP-5) and contract SD-13a. One upload by an authorised KB administrator (role
``kb_admin``, scoped to the country) runs the whole pipeline:
- a table mapping is confirmed automatically only when every mapped column is HIGH with a stated basis and no
  HIGH column is skipped without a reason; uncertain columns are held as one question, the safe columns are read;
- processing, reconciliation and quality checks run as before;
- a new ACTIVE version holds the previous active facts plus the facts that are clearly supported (AA-1,
  ``clear``); an auto-activated fact that has since become conflicting is withdrawn while the conflict is open
  (AA-3; an ADMIN_PROVIDED value never is). Every audit entry names the administrator, with ``method: auto
  (SD-13a)`` and the rule that allowed the step (AA-4);
- held items never block the rest: conflicts (QC), similar-name merges, INFERRED prose and OCR statements (one
  confirmation item per document section, AA-2), unknown values, shared items owned by another country or by no
  one, facts absent from a new document version (keep or retire, never deleted). QT-1, QT-3 and QT-5 are missing
  knowledge and hold nothing.
Answering a question or a confirmation item publishes the result the same way. Manual edit, reject, retire,
propose and rollback stay available; validate, submit and approve are no longer required. No mass-change guard
(a proposal awaiting the Owner).
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Iterable

from cmon.kb.model.schema import (ADMIN_EQUIVALENT, ADMIN_PROVIDED, APPROVED, APPROVED_ALIAS, DOCUMENTED, DRAFT, INFERRED,
                                  PENDING_REVIEW, REJECTED)
from cmon.kb.model.store import KnowledgeError, j

AUTO = "auto (SD-13a)"
from cmon.kb.model.active import KB_APPROVAL  # noqa: E402  (re-exported)
HOLD_FLAGS = ("under_conflict", "UNKNOWN_SUBTYPE", "OCR", "TEXT_RULE", "decided")
MISSING_KNOWLEDGE = ("QT-1", "QT-3", "QT-5")  # AA-2: these hold nothing


class NothingToPublish(KnowledgeError):
    pass


class AutoMixin:
    # --- who may run it ---------------------------------------------------------------------------------------
    def is_admin(self, actor: Any, country: str | None) -> bool:
        from cmon.workflow import person_key
        name = actor.get("name") if isinstance(actor, dict) else actor
        r = self.db.execute("SELECT roles, countries FROM users WHERE person_key = ?",
                            (person_key(name or ""),)).fetchone()
        return bool(r) and bool(set(json.loads(r["roles"])) & set(ADMIN_EQUIVALENT)) and \
            (country is None or country.upper() in json.loads(r["countries"]))

    @contextmanager
    def auto_step(self, rule: str):
        """Every audit entry written inside carries ``method: auto (SD-13a)`` and the rule."""
        old = self._auto
        self._auto = rule
        try:
            yield
        finally:
            self._auto = old

    # --- mapping ------------------------------------------------------------------------------------------------
    @staticmethod
    def mapping_decision(p: dict) -> tuple[dict | None, list[dict]]:
        """``(safe mapping or None, uncertain columns)`` for one proposal."""
        conf = p.get("column_confidence") or {}
        nobasis = "no header synonym or value pattern matched"

        def judge(cols: dict) -> tuple[dict, list[dict]]:
            safe, unsure = {}, []
            # a skipped column whose information another mapped field already carries is not lost
            carried = {p.get("split_column")} | ({c for c, cc in conf.items() if cc.get("field") == "monitoring_tool"}
                                                 if any(str(v).startswith("monitored_as:") for v in cols.values())
                                                 else set())
            for c, f in cols.items():
                cc = conf.get(c, {})
                high = cc.get("confidence") == "HIGH" and any(b != nobasis for b in cc.get("basis") or [])
                if f in ("skip", "out_of_scope"):
                    safe[c] = f
                    if f == "skip" and high and c not in carried and cc.get("field"):
                        unsure.append({"column": c, "suggested": None, "proposed": f,
                                       "why": f"rated HIGH as {cc.get('field')} but proposed as skip"})
                elif high:
                    safe[c] = f
                else:
                    safe[c] = "skip"
                    unsure.append({"column": c, "suggested": f, "proposed": f,
                                   "why": f"rated {cc.get('confidence') or 'unrated'}" +
                                          ("" if cc.get("basis") else " with no stated basis")})
            return safe, unsure

        if p.get("split_by_type"):
            types, unsure = {}, []
            for k, t in p["split_by_type"].items():
                cols, u = judge(t["mapping"]["columns"])
                if "id" in cols.values():
                    types[k] = {**t["mapping"], "columns": cols}
                unsure += [{**x, "type": k} for x in u]
            return ({"split_by": p["split_column"], "types": types} if types else None), unsure
        if not p.get("mapping"):
            return None, []
        cols, unsure = judge(p["mapping"]["columns"])
        if "id" not in cols.values() and not (p["mapping"].get("subject") and
                                              any(str(v).startswith("vocab:") for v in cols.values())):
            return None, unsure
        return {**p["mapping"], "columns": cols}, unsure

    def auto_confirm(self, document_id: str, actor: Any, country: str, proposals: list[dict]) -> list[dict]:
        out = []
        for p in proposals:
            if p.get("confirmed"):
                out.append({"block_id": p["block_id"], "mapping": "already confirmed"})
                continue
            safe, unsure = self.mapping_decision(p)
            if safe is None and len(p.get("columns") or []) == 1:
                out.append({"block_id": p["block_id"], "mapping": "one-column table: read as text"})
                continue
            if safe is None and not unsure:  # never just listed: what the table holds is asked (D5 ruling)
                self._table_question(document_id, p, country, actor)
                out.append({"block_id": p["block_id"], "mapping": "held", "held_columns": list(p["columns"])})
                continue
            headers = self.blocks_headers(document_id, p["block_id"])
            if safe is not None:
                with self.auto_step("mapping: every mapped column HIGH with a stated basis; uncertain columns held"):
                    self.confirm_mapping(headers, safe, actor, country)
            if unsure:
                self._mapping_question(document_id, p, unsure, country, actor)
            out.append({"block_id": p["block_id"], "mapping": "confirmed" if safe else "held",
                        "held_columns": [u["column"] for u in unsure]})
        return out

    def _mapping_question(self, document_id: str, p: dict, unsure: list[dict], country: str, actor: Any) -> None:
        doc = self.document(document_id)
        cols = ", ".join(f"{u['column']} ({u['suggested'] or 'no field'}; {u['why']})" for u in unsure)
        with self.tx(), self.auto_step("mapping: uncertain columns are asked, never guessed"):
            self._open_question({
                "key": f"MAPPING|{p['header_signature']}", "kind": "MAPPING_UNCERTAIN", "about": [], "facts": [],
                "links": [], "priority": 30, "country": country,
                "question": f"{doc['name']}: the columns {cols} could not be mapped with certainty. The other columns "
                            f"were read. Use the suggested fields for these columns?",
                "options": ["use the suggested fields", "skip these columns", "unknown"],
                "asked_reason": "SD-13a: a column mapping is uncertain",
                "evidence": [{"document": doc["name"], "document_id": document_id, "block_id": p["block_id"],
                              "columns": unsure}]}, country, actor)

    def _table_question(self, document_id: str, p: dict, country: str, actor: Any) -> None:
        doc = self.document(document_id)
        loc = ", ".join(f"{k} {v}" for k, v in sorted((p.get("locator") or {}).items()))
        with self.tx(), self.auto_step("mapping: a table CMON cannot map is asked, never guessed"):
            self._open_question({
                "key": f"MAPPING|{p['header_signature']}", "kind": "MAPPING_UNCERTAIN", "about": [], "facts": [],
                "links": [], "priority": 30, "country": country,
                "question": f"{doc['name']} ({loc}): CMON could not tell what the table with columns "
                            f"{', '.join(p['columns'])} describes. It was not read. Skip it, or describe it?",
                "options": ["skip these columns", "other", "unknown"],
                "asked_reason": "SD-13a / D5: a table with no mapping is asked, never only listed",
                "evidence": [{"document": doc["name"], "document_id": document_id, "block_id": p["block_id"],
                              "columns": [{"column": c, "suggested": None} for c in p["columns"]]}]},
                country, actor)

    def _invalid_value_questions(self, country: str, reconciliation: list, actor: Any) -> None:
        """KB-D3 / SD-13a: an invalid cell value is asked on that cell (with its locator); the rest of the row and
        the other rows are not held."""
        with self.tx(), self.auto_step("check: an invalid value is asked, never guessed"):
            for d in reconciliation:
                for b in d.get("blocks", []):
                    for i in b.get("items", []):
                        if i.get("reason_code") != "INVALID_VALUE" or i.get("outcome") != "unresolved":
                            continue
                        loc = {k: v for k, v in i["locator"].items() if k != "cell"}
                        where = ", ".join(f"{k} {v}" for k, v in sorted(loc.items()))
                        cell = i["locator"].get("cell") or {}
                        self._open_question({
                            "key": f"INVALID|{d['document_id']}|{b['block_id']}|{j(loc)}", "kind": "INVALID_VALUE",
                            "about": [], "facts": [], "links": [], "priority": 30, "country": country,
                            "question": f"{d['document']} ({where}): {i['reason']}. What is the correct value?",
                            "options": ["other", "skip this value", "unknown"],
                            "asked_reason": "KB-D3: an invalid value is asked on its cell; the rest is kept",
                            "evidence": [{"document": d["document"], "document_id": d["document_id"],
                                          "block_id": b["block_id"], "locator": loc, "cell": cell}]},
                            country, actor)

    def _answer_mapping(self, c: dict, choice: str, actor: Any) -> list[str]:
        ev = json.loads(c["evidence"])[0]
        if choice != "use the suggested fields":
            return []
        from cmon.kb.model import extract as X
        headers = self.blocks_headers(ev["document_id"], ev["block_id"])
        cur = self._mappings().get(X.mapping_signature(headers))
        if cur is None:
            return []
        for u in ev["columns"]:
            if not u.get("suggested"):
                continue
            if "split_by" in cur and u.get("type") in cur["types"]:
                cur["types"][u["type"]]["columns"][u["column"]] = u["suggested"]
            elif "split_by" not in cur:
                cur["columns"][u["column"]] = u["suggested"]
        self.confirm_mapping(headers, cur, actor, c["country"])
        return [ev["document_id"]]

    # --- AA-1: clearly supported ------------------------------------------------------------------------------
    def _holds(self, country: str) -> dict:
        """What holds a fact out of an automatic version, computed once per publish."""
        facts, conflict = set(), set()
        for q in self.clarifications(country):
            if q["asked_reason"].split(":")[0] not in MISSING_KNOWLEDGE and not q["asked_reason"].startswith("QT-2") \
                    and q["kind"] != "SAME_COMPONENT":
                facts |= set(q["about"].get("fact_ids") or [])
            if q["kind"].endswith("CONFLICT"):
                conflict |= set(q["about"].get("fact_ids") or [])
        # owner_team and owned_by -> team state the same thing (D4): a conflict on one holds its twin
        subjects = {r[0] for r in self.db.execute("SELECT subject FROM facts WHERE predicate = 'owner_team' AND fact_id "
                                                  "IN (SELECT value FROM json_each(?))", (j(sorted(conflict)),))}
        conflict |= {r[0] for r in self.db.execute(
            "SELECT fact_id FROM facts WHERE predicate = 'owned_by' AND evidence_class != ? AND subject IN (SELECT "
            "value FROM json_each(?))", (ADMIN_PROVIDED, j(sorted(subjects))))}
        facts |= conflict
        facts |= {r["fact_id"] for r in self.db.execute(
            "SELECT fact_id FROM facts WHERE review_flags LIKE '%\"q:%' AND (country = ? OR country IS NULL)",
            (country,))}
        merging = {x for r in self.db.execute("SELECT a, b FROM merge_proposals WHERE status = 'PROPOSED'")
                   for x in (r["a"], r["b"])}
        av = self.active_version(country)
        active_ents = set()
        if av:
            for r in self.db.execute("SELECT subject, object FROM facts WHERE fact_id IN (SELECT value FROM "
                                     "json_each(?))", (j(av["fact_ids"]),)):
                active_ents |= {r[0], r[1]} - {None}
        # AA-1.5: an entity known only from prose or OCR (every fact it is the subject of is INFERRED)
        prose = {r[0] for r in self.db.execute(
            "SELECT subject FROM facts WHERE status != ? AND (country = ? OR country IS NULL) GROUP BY subject "
            "HAVING SUM(evidence_class != ?) = 0", (REJECTED, country, INFERRED))} - active_ents
        # an entity that is only ever an object (never a subject) is known only from what refers to it
        prose |= {r[0] for r in self.db.execute(
            "SELECT object FROM facts o WHERE object IS NOT NULL AND status != ? AND (country = ? OR country IS NULL) "
            "AND NOT EXISTS (SELECT 1 FROM facts s WHERE s.subject = o.object AND s.status != ?) GROUP BY object "
            "HAVING SUM(evidence_class != ?) = 0", (REJECTED, country, REJECTED, INFERRED))} - active_ents
        return {"facts": facts, "conflict": conflict, "merging": merging, "prose": prose}

    def clear(self, f: dict, country: str, holds: dict) -> str | None:
        """None when the fact is clearly supported (AA-1), else the reason it is held."""
        ec = f["evidence_class"]
        explicit = f["method"] == "TEXT_RULE" and "EXPLICIT" in f["review_flags"] and f["kind"] == "relationship" \
            and ec in (INFERRED, DOCUMENTED)  # DOCUMENTED once AA-2a was applied (a re-keyed copy is judged again)
        if explicit:  # AA-2a: an explicit single sentence naming two exact identifiers of supported entities
            if f["subject"] in holds["prose"] or f["object"] in holds["prose"]:
                return "a statement about an entity known only from prose (AA-2a)"
        elif ec == DOCUMENTED:
            if f["method"] != "TABLE_MAPPING" and not f["confirmed_by"]:
                return "documented only by a text rule"
        elif ec not in (APPROVED_ALIAS, ADMIN_PROVIDED):
            return f"evidence class {ec}"
        if f["status"] not in (PENDING_REVIEW, APPROVED):
            return f"status {f['status']}"
        bad = [x for x in f["review_flags"] if (x in HOLD_FLAGS and not (explicit and x == "TEXT_RULE"))
               or x.startswith(("q:", "corrected_by:"))]
        if bad:
            return f"flagged {bad[0]}"
        if f["fact_id"] in holds["facts"]:
            return "an open question is about it"
        if f["subject"] in holds["merging"] or (f["object"] and f["object"] in holds["merging"]):
            return "a merge proposal is pending"
        if f["object"] and f["object"] in holds["prose"]:
            return "it refers to an entity known only from prose (AA-1.5)"
        if f["country"] is None and self._owner(f["subject"]) != country:
            return "shared item owned by another country or by no one"
        if f["country"] not in (None, country):
            return "another country's fact"
        return None

    # --- AA-2: confirmation items -------------------------------------------------------------------------------
    def confirmation_items(self, country: str) -> list[dict]:
        """INFERRED statements awaiting the administrator: one item per document listing its sections and
        statements ("confirm all, or pick"), never one question per sentence (AA-2, P-8)."""
        country = country.upper()
        rows = self.db.execute(
            "SELECT f.fact_id, p.document_id, p.locator, p.text, d.name FROM facts f JOIN provenance p ON "
            "p.fact_id = f.fact_id JOIN documents d ON d.document_id = p.document_id WHERE f.evidence_class = ? AND "
            "f.status = ? AND (f.country = ? OR f.country IS NULL) ORDER BY p.id", (INFERRED, PENDING_REVIEW, country))
        items: dict[str, dict] = {}
        for r in rows:
            loc = json.loads(r["locator"])
            section = loc.get("section") or (f"page {loc['page']}" if "page" in loc else None) or \
                (f"sheet {loc['sheet']}" if "sheet" in loc else "document")
            key = f"{r['document_id']}|{section}"
            key = r["document_id"]  # one item per document (expected outcomes: one item for D2's sections 2-4)
            it = items.setdefault(key, {"key": key, "document_id": r["document_id"], "document": r["name"],
                                        "sections": [], "fact_ids": [], "statements": [],
                                        "options": ["confirm all", "reject all", "pick"]})
            if section not in it["sections"]:
                it["sections"].append(section)
            if r["fact_id"] not in it["fact_ids"]:
                it["fact_ids"].append(r["fact_id"])
            if r["text"] and r["text"] not in it["statements"]:
                it["statements"].append(r["text"])
        return [items[k] for k in sorted(items)]

    def confirm_item(self, key: str, actor: Any, choice: str, fact_ids: Iterable[str] = (),
                     reason: str = "") -> dict:
        """``confirm all`` / ``reject all`` / ``pick`` (``fact_ids`` confirmed, the rest stay held)."""
        country = None
        item = next((i for cc in self._countries_of(actor) for i in self.confirmation_items(cc) if i["key"] == key),
                    None)
        if item is None:
            raise KnowledgeError(f"no open confirmation item {key}")
        country = self.document(item["document_id"])["countries"][0]
        for cc in self._countries_of(actor):
            if any(i["key"] == key for i in self.confirmation_items(cc)):
                country = cc
                break
        with self.tx():
            if choice == "reject all":
                self.reject(item["fact_ids"], actor, "incorrect", reason or "rejected in the confirmation item")
            elif choice in ("confirm all", "pick"):
                ids = item["fact_ids"] if choice == "confirm all" else [i for i in fact_ids if i in item["fact_ids"]]
                if ids:
                    self.confirm(ids, actor)
                    self.db.execute("UPDATE facts SET review_flags = (SELECT json_group_array(value) FROM json_each("
                                    "facts.review_flags) WHERE value NOT IN ('TEXT_RULE')) WHERE fact_id IN (SELECT "
                                    "value FROM json_each(?))", (j(ids),))
                    self._facts_changed(ids)
            else:
                raise KnowledgeError("choose confirm all, reject all or pick")
            self.refresh_checks(country, actor=actor)
            v = self.auto_publish(country, actor, "publish: statements confirmed by the administrator")
        return {"key": key, "choice": choice, "version": v}

    def _countries_of(self, actor: Any) -> list[str]:
        from cmon.workflow import person_key
        name = actor.get("name") if isinstance(actor, dict) else actor
        r = self.db.execute("SELECT countries FROM users WHERE person_key = ?", (person_key(name or ""),)).fetchone()
        return json.loads(r["countries"]) if r else []

    # --- publish ------------------------------------------------------------------------------------------------
    def auto_publish(self, country: str, actor: Any, rule: str) -> dict | None:
        """A new ACTIVE version (AA-4), or None when nothing changed. Skipped while a manual draft is open."""
        country = country.upper()
        if not self.is_admin(actor, country):
            return self._auto_withdraw(country, actor)
        with self.tx(), self.auto_step(rule):
            if self.db.execute("SELECT 1 FROM kb_versions WHERE country = ? AND status IN (?, ?)",
                               (country, DRAFT, PENDING_REVIEW)).fetchone():
                return {"skipped": f"{country} has a draft or a version under review; finish or return it first"}
            try:
                v = self.create_draft(country, actor, auto=True)
            except NothingToPublish as e:
                if getattr(e, "absent", None):
                    self._absent_questions({"diff_summary": {"absent": e.absent}}, country, actor)
                return None
            self.submit(v["version_id"], actor)
            self.approve_version(v["version_id"], actor, AUTO)
            v = self.activate(v["version_id"], actor, AUTO)
            self._absent_questions(v, country, actor)
            self._reference_questions(country, actor)
            return v

    def _reference_questions(self, country: str, actor: Any) -> None:
        """Active knowledge the analysis cannot use: asked, never left out silently. A format-only difference in an
        application identifier is not one (it is mapped by rule). Ruling 1: a non-identity value the KB does not
        document (criticality, owner team, on-call reference) is not asked; it is listed as Missing information
        (``listed``, kind MISSING_INFORMATION). A stated value the catalogue cannot use is asked without
        holding the application back."""
        from cmon.kb.model.active import active_kb
        k = active_kb(self, country)
        if k is None:
            return
        k.reference()
        self._record_missing(country, k)
        keys = set()
        for x in k.reference_exclusions + k.reference_uncertain:
            keys.add(f"REFINVALID|{x['entity_id']}|{'|'.join(x.get('fields') or [])}" if x.get("entity_id") else
                     f"REFNOTACCEPTED|{country}|{x['reason'][:200]}")
            if x.get("entity_id"):
                fields = x.get("fields") or []
                hint = x.get("suggested") or {}
                self._open_question({
                    "key": f"REFINVALID|{x['entity_id']}|{'|'.join(fields)}", "kind": "REFERENCE_VALUE_INVALID",
                    "about": [x["entity_id"]], "facts": [], "links": [], "priority": 35, "country": country,
                    "question": f"{x['identifier']} is active in the Knowledge Base but analysis cannot use "
                                f"{'it' if x in k.reference_exclusions else ', '.join(fields)}: {x['reason']}." + "".join(f" Its owner team's {k} is {v}." for k, v in hint.items())
                                + " Provide the value?",
                    "options": [f"use {k}={v}" for k, v in sorted(hint.items())] + [f"set {f}" for f in fields]
                               + ["unknown"],
                    "asked_reason": "SD-14: knowledge the analysis cannot use is asked, never left out silently",
                    "evidence": [{"identifier": x["identifier"], "reason": x["reason"]}]}, country, actor)
            else:
                self._open_question({
                    "key": f"REFNOTACCEPTED|{country}|{x['reason'][:200]}", "kind": "REFERENCE_NOT_ACCEPTED",
                    "about": [], "facts": [], "links": [], "priority": 35, "country": country,
                    "question": f"The {country} Knowledge Base could not be fully compiled for analysis: "
                                f"{x['reason']}",
                    "options": ["noted", "unknown"],
                    "asked_reason": "SD-14: knowledge the analysis cannot use is asked, never left out silently",
                    "evidence": [{"reason": x["reason"]}]}, country, actor)
        for c in self.db.execute("SELECT q_id, key FROM clarifications WHERE status = 'OPEN' AND country = ? AND "
                                 "(key LIKE 'REFINVALID|%' OR key LIKE 'REFNOTACCEPTED|%')", (country,)).fetchall():
            if c["key"] not in keys:  # the active knowledge now compiles: the question is closed, audited
                self.db.execute("UPDATE clarifications SET status = 'RESOLVED_BY_DOCUMENTS' WHERE q_id = ?",
                                (c["q_id"],))
                self.audit(actor, None, country, "clarification_resolved_by_documents", [c["q_id"]])

    def _record_missing(self, country: str, k: Any) -> list[dict]:
        """Ruling 1: the active version's Missing information items, kept with the version they describe (read
        by ``listed``; a rollback or a new activation recomputes them)."""
        items = [{"kind": "MISSING_INFORMATION", "about": [x["entity_id"]], "evidence_class": "UNKNOWN",
                  "informational": True, "fields": x["fields"], "identifier": x["identifier"],
                  "suggested": x["suggested"], "text": x["text"]} for x in k.reference_missing]
        self.db.execute("INSERT OR REPLACE INTO listed_findings VALUES (?, ?, ?)",
                        (f"{country}|active", j({"version_id": k._v["version_id"], "items": items}), self._now()))
        return items

    def active_missing(self, country: str) -> list[dict]:
        """Missing information of the country's active version (informational, never asked; ruling 1)."""
        v = self.active_version(country)
        if v is None:
            return []
        row = self.db.execute("SELECT listed FROM listed_findings WHERE country = ?", (f"{country}|active",)).fetchone()
        rec = json.loads(row["listed"]) if row else None
        if rec and rec["version_id"] == v["version_id"]:
            return rec["items"]
        from cmon.kb.model.active import active_kb
        k = active_kb(self, country)
        k.reference()
        return self._record_missing(country, k)

    def _auto_withdraw(self, country: str, actor: Any) -> dict | None:
        """AA-3 for a country outside the uploader's scope: a new version that only withdraws the active facts now
        in conflict (an ADMIN_PROVIDED value never is). Nothing is added or approved, so the consuming country
        never approves anything; the owning country's administrators decide the conflict."""
        from cmon.kb.model.schema import ACTIVE, SUPERSEDED
        parent = self.active_version(country)
        if parent is None or self.db.execute("SELECT 1 FROM kb_versions WHERE country = ? AND status IN (?, ?)",
                                             (country, DRAFT, PENDING_REVIEW)).fetchone():
            return None
        holds = self._holds(country)
        out = sorted(f["fact_id"] for f in self.facts(parent["fact_ids"]) if f["evidence_class"] != ADMIN_PROVIDED
                     and (f["fact_id"] in holds["conflict"] or "under_conflict" in f["review_flags"]))
        if not out:
            return None
        name = actor.get("name") if isinstance(actor, dict) else actor
        with self.tx(), self.auto_step("AA-3: withdraw active facts now in conflict (nothing added or approved)"):
            n = self.db.execute("SELECT MAX(number) FROM kb_versions WHERE country = ?", (country,)).fetchone()[0] + 1
            vid = f"KB-{country}-v{n}"
            keep = sorted(set(parent["fact_ids"]) - set(out))
            diff = {"added": [], "changed": [], "absent": [], "withdrawn": out, "method": AUTO, "held_reasons": {}}
            self.db.execute("INSERT INTO kb_versions (version_id, country, number, status, kind, parent_version, "
                            "diff_summary, created_by, created_at, method) VALUES (?, ?, ?, ?, 'draft', ?, ?, ?, ?, ?)",
                            (vid, country, n, DRAFT, parent["version_id"], j(diff), name, self._now(), AUTO))
            self.db.executemany("INSERT INTO version_facts VALUES (?, ?)", [(vid, f) for f in keep])
            self.audit(name, None, country, "version_created", [vid] + out, after={"facts": len(keep), "withdrawn": len(out)})
            self._vstatus(vid, PENDING_REVIEW, name, None, submitted_by=name)
            self._vstatus(vid, APPROVED, name, AUTO, approved_by=name)
            self._vstatus(parent["version_id"], SUPERSEDED, name)
            self._vstatus(vid, ACTIVE, name, AUTO, activated_at=self._now(), activated_by=name)
            self._cache.clear()
            return self._version(vid)

    def _absent_questions(self, v: dict, country: str, actor: Any) -> None:
        """V-2: facts absent from a newer version of their document stay active and are asked: keep or retire."""
        absent = (v.get("diff_summary") or {}).get("absent") or []
        by_subject: dict[str, list[dict]] = {}
        fs_all = self.facts(absent)
        rows = {f["subject"] for f in fs_all if f["kind"] != "relationship"}
        for f in fs_all:  # one question per absent row: its relationships go with the entity the row described
            key = f["object"] if f["kind"] == "relationship" and f["object"] in rows else f["subject"]
            by_subject.setdefault(key, []).append(f)
        for eid, fs in sorted(by_subject.items()):
            docs = sorted({p.get("document") for f in fs for p in f["provenance"] if p.get("document")})
            self._open_question({
                "key": f"ABSENT|{eid}|" + "|".join(sorted(f["fact_id"] for f in fs)),
                "kind": "ABSENT_FROM_NEW_VERSION", "about": [eid], "facts": [f["fact_id"] for f in fs], "links": [],
                "priority": 30, "country": country,
                "question": f"{self._name(eid)}: not in the newer version of {', '.join(docs)} (still active). "
                            f"Keep or retire?",
                "options": ["keep", "retire", "unknown"],
                "asked_reason": "V-2: absent from a new document version; kept until answered, never deleted",
                "evidence": [c for f in fs for c in self._cite(f)]}, country, actor)

    # --- the whole run after an upload ---------------------------------------------------------------------------
    def auto_run(self, documents: Iterable[dict], actor: Any, countries: Iterable[str]) -> dict:
        """After ``ingest_files`` by an administrator: confirm safe mappings, process, check and publish."""
        countries = sorted({c.upper() for c in countries})
        report: dict[str, Any] = {"method": AUTO, "mappings": {}, "versions": {}, "runs": {}}
        docs = [d for d in documents if d.get("status") in ("uploaded", "already uploaded")]
        remapped = set()
        for d in docs:
            if d.get("mapping_proposals"):
                report["mappings"][d["document_id"]] = self.auto_confirm(d["document_id"], actor, countries[0],
                                                                         d["mapping_proposals"])
                if any(m["mapping"] == "confirmed" for m in report["mappings"][d["document_id"]]):
                    remapped.add(d["document_id"])
        for cc in countries:
            ids = [d["document_id"] for d in docs if cc in self.document(d["document_id"])["countries"]]
            if not ids:
                continue
            with self.auto_step("process: the uploaded documents of the country"):
                # documents read before are read again only when a mapping was confirmed now (idempotent re-runs)
                read_before = {d for d in ids if self.db.execute(
                    "SELECT 1 FROM runs WHERE country = ? AND EXISTS (SELECT 1 FROM json_each(runs.document_ids) "
                    "WHERE value = ?)", (cc, d)).fetchone()}
                pr = self.process(cc, ids, actor, reprocess=False)
                again = sorted(set(ids) & remapped & read_before)
                if again:
                    pr = self.process(cc, again, actor, reprocess=True)
            report["runs"][cc] = {"run_id": pr.get("run_id"), "reconciliation": pr.get("reconciliation")}
            self._invalid_value_questions(cc, pr.get("reconciliation") or [], actor)
        affected = self._affected(countries)
        for _ in range(3):  # a publish can open a question routed to a country published earlier: once more
            before = self._open_count()
            for cc in affected:
                v = self.auto_publish(cc, actor, "publish: previous active facts plus clearly supported new facts")
                if v is not None or cc not in report["versions"]:
                    report["versions"][cc] = v["version_id"] if v and "version_id" in v else v
            if self._open_count() == before:
                break
        return report

    def _open_count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM clarifications WHERE status = 'OPEN'").fetchone()[0]

    def _affected(self, countries: list[str]) -> list[str]:
        out = set(countries)
        for cc in countries:
            out |= set(self._linked_countries(cc))
        return sorted(out)

    def after_answer(self, country: str | None, actor: Any, docs: list[str]) -> dict | None:
        if not country or not self.is_admin(actor, country):
            return None
        if docs:
            with self.auto_step("process: mapping answered by the administrator"):
                self.process(country, docs, actor, reprocess=True)
        return self.auto_publish(country, actor, "publish: the administrator's answer (ADMIN_PROVIDED)")


__all__ = ["AUTO", "AutoMixin", "KB_APPROVAL", "NothingToPublish"]
