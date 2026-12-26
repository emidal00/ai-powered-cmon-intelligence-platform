"""Review actions, KB versions, approval, activation, retirement and rollback (kb-contract v2 2.3, 2.5, 6.2;
business rules 5).

- Facts: ``confirm`` (an editor's review; an INFERRED text-rule or OCR fact becomes DOCUMENTED, a monitoring alias
  APPROVED_ALIAS), ``edit`` (a protected admin correction, re-applied to every later draft), ``reject`` (reason code
  and reason required), ``approve_facts`` (single or group, four-eyes).
- Versions, one per country: ``create_draft`` (frozen fact set and a diff ``{added, changed, absent, retired}``
  against the active version), ``retire`` (explicit, with a reason, inside a draft, so four-eyes applies),
  ``submit``, ``approve_version`` / ``return_version`` / ``reject_version``, ``activate`` (atomic, previous ACTIVE
  becomes SUPERSEDED), ``propose_rollback`` (a new draft holding an earlier version's facts).
- Four-eyes: the approver of a version is none of the makers, editors, confirmers, answerers or retirers of its
  diff, nor its creator; whoever activates a version or rolls back to it is not its creator (AP-4).
- Shared CIs: facts of a CI with ``country: null`` go into the draft of its owning country only, are approved
  only by an approver of that country, and are blocked while the owner is unknown or conflicting.
"""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Any, Iterable

from cmon.kb.model.normalise import norm_key, norm_text
from cmon.kb.model.quality import single_valued
from cmon.kb.model.schema import (ACTIVE, ADMIN_PROVIDED, APPROVED, APPROVED_ALIAS, CONFLICTING, DOCUMENTED, DRAFT,
                                  INFERRED, PENDING_REVIEW, REJECT_CODES, REJECTED, REQUIRES_CLARIFICATION,
                                  SUPERSEDED, VERSION_TRANSITIONS)
from cmon.kb.model.extract import _personal
from cmon.kb.model.schema import OUT_OF_SCOPE_HEADERS, RELATIONSHIP_TYPES
from cmon.kb.model.store import FourEyesError, KnowledgeError, j, sha


class _ReadPhase:
    """A read-only memo (``store.reading``) for the part of an operation before its first write."""

    def __init__(self, store):
        self.store, self.own = store, False

    def __enter__(self):
        if self.store._memo is None:
            self.store._memo, self.own = {}, True
        return self

    def end(self) -> None:
        if self.own:
            self.store._memo, self.own = None, False

    def __exit__(self, *exc):
        self.end()
        return False


class ReviewMixin:
    # --- fact actions -------------------------------------------------------------------------------------
    def _fact_country(self, f: dict) -> str | None:
        """The country whose roles govern a fact: its own, or the owning country of a shared CI."""
        if f["country"] is not None:
            return f["country"]
        return self._owner(f["subject"])

    def _editable(self, f: dict, actor: str) -> str:
        cc = self._fact_country(f)
        if cc is None:
            raise KnowledgeError(f"fact {f['fact_id']} is about a shared CI with no owning country; answer the "
                                 f"ownership question first")
        self.require(actor, "kb_editor", cc)  # a consuming country is read-only: it raises a clarification
        return cc

    def confirm(self, fact_ids: Iterable[str], actor: str) -> list[str]:
        with self.tx():
            out = []
            for fid in fact_ids:
                f = self.fact(fid)
                cc = self._editable(f, actor)
                if f["status"] not in (PENDING_REVIEW, APPROVED):
                    raise KnowledgeError(f"fact {fid} is {f['status']}; it cannot be confirmed")
                cols: dict[str, Any] = {"confirmed_by": j(sorted(set(f["confirmed_by"]) | {actor}))}
                if f["evidence_class"] == INFERRED:
                    cols["evidence_class"] = APPROVED_ALIAS if f["predicate"] in ("monitored_as", "alias") else DOCUMENTED
                self._set_fact(fid, actor, "confirmed", **cols)
                self.audit(actor, "kb_editor", cc, "fact_confirmed", [fid])
                out.append(fid)
            return out

    def reject(self, fact_ids: Iterable[str], actor: str, reason_code: str, reason: str) -> list[str]:
        if reason_code not in REJECT_CODES or not norm_text(reason):
            raise KnowledgeError(f"a rejection needs a reason code ({', '.join(REJECT_CODES)}) and a reason")
        with self.tx():
            out = []
            for fid in fact_ids:
                f = self.fact(fid)
                cc = self._editable(f, actor)
                if f["status"] not in (PENDING_REVIEW, REQUIRES_CLARIFICATION):
                    raise KnowledgeError(f"fact {fid} is {f['status']}; only pending facts are rejected (an approved "
                                         f"fact is retired instead)")
                self._set_fact(fid, actor, reason, status=REJECTED, reject_code=reason_code, reason=reason)
                self.audit(actor, "kb_editor", cc, "fact_rejected", [fid], reason=reason, code=reason_code)
                out.append(fid)
            return out

    def edit(self, fact_id: str, actor: str, reason: str, *, value: Any = None, object: str | None = None) -> str:
        """A protected admin correction (``corrections`` + an ADMIN_PROVIDED fact). The corrected fact is kept,
        marked ``corrected_by``; a later document that differs raises a question, never overwrites (C-4)."""
        if not norm_text(reason):
            raise KnowledgeError("an edit needs a reason")
        with self.tx():
            f = self.fact(fact_id)
            cc = self._editable(f, actor)
            prov = {"document_id": None, "locator": {}, "text": reason[:500], "method": "ADMIN",
                    "ref": f"correction of {fact_id}"}
            new = self._admin(f["subject"], f["predicate"], value if f["kind"] != "relationship" else None,
                              object if f["kind"] == "relationship" else None, actor, prov, reason, kind=f["kind"],
                              attributes=f["attributes"], method="ADMIN")
            self._set_fact(new, actor, reason, edited_by=j([actor]))
            self._set_fact(fact_id, actor, reason, review_flags=j(sorted(set(f["review_flags"]) |
                                                                          {f"corrected_by:{new}"})))
            if f["status"] in (PENDING_REVIEW, REQUIRES_CLARIFICATION):
                self._set_fact(fact_id, actor, reason, status=REJECTED, reject_code="incorrect",
                               reason=f"corrected by {actor}: {reason}")
            self.audit(actor, "kb_editor", cc, "fact_edited", [fact_id, new], before=f["value"] or f["object"],
                       after=value if value is not None else object, reason=reason)
            self.refresh_checks(cc, actor=actor)
            return new

    def approve_facts(self, fact_ids: Iterable[str], approver: str) -> list[str]:
        """Single or group approval of pending facts (four-eyes against each fact's makers, editors and
        confirmers; an approver of the fact's country, or the owning country for a shared CI)."""
        with self.tx():
            out = []
            for fid in fact_ids:
                f = self.fact(fid)
                cc = self._fact_country(f)
                if cc is None:
                    raise KnowledgeError(f"fact {fid}: shared CI with no owning country; approval is blocked")
                self.require(approver, "kb_approver", cc)
                if f["status"] != PENDING_REVIEW:
                    raise KnowledgeError(f"fact {fid} is {f['status']}, not {PENDING_REVIEW}")
                self._approve_fact(f, approver)
                out.append(fid)
            return out

    def _approve_fact(self, f: dict, approver: str) -> None:
        self._set_fact(f["fact_id"], approver, "approved", status=APPROVED, approved_by=approver)
        if f["predicate"] in ("alias", "monitored_as"):  # R-2 / I-6: the alias now resolves
            if f["predicate"] == "alias":
                self.db.execute("UPDATE aliases SET status = 'APPROVED', approved_by = ? WHERE entity_id = ? AND "
                                "alias_key = ? AND tool IS NULL", (approver, f["subject"],
                                                                   norm_text(f["value"]).casefold()))
            else:
                self.db.execute("UPDATE aliases SET status = 'APPROVED', approved_by = ? WHERE entity_id = ? AND "
                                "resource_id = ?", (approver, f["object"], f["attributes"].get("resource_id")))

    # --- versions -----------------------------------------------------------------------------------------
    def _version(self, vid: str) -> dict:
        if self._memo is not None and ("v", vid) in self._memo:
            return self._memo[("v", vid)]
        r = self.db.execute("SELECT * FROM kb_versions WHERE version_id = ?", (vid,)).fetchone()
        if r is None:
            raise KnowledgeError(f"no KB version {vid}")
        d = dict(r)
        d["diff_summary"] = json.loads(d["diff_summary"]) if d["diff_summary"] else None
        d["quality_checks"] = json.loads(d["quality_checks"]) if d.get("quality_checks") else None
        d["fact_ids"] = [x["fact_id"] for x in self.db.execute("SELECT fact_id FROM version_facts WHERE version_id = ?"
                                                               " ORDER BY fact_id", (vid,))]
        key = (vid, d["status"], len(d["fact_ids"]))
        cache = self.__dict__.setdefault("_editors_cache", {})
        if d["status"] != DRAFT and key in cache:  # a version's editors are fixed once it leaves DRAFT
            d["editors"] = list(cache[key])
        else:
            d["editors"] = self._editors(d)
            if d["status"] != DRAFT:
                cache[key] = tuple(d["editors"])
        d["flags"] = (d["diff_summary"] or {}).get("flags", [])
        if self._memo is not None:
            self._memo[("v", vid)] = d
        return d

    def _editors(self, v: dict) -> list[str]:
        """Contract 10 R-2: everyone who edited, corrected, answered, confirmed or retired anything in the
        version's diff; sorted and de-duplicated."""
        d = v["diff_summary"] or {}
        if v["kind"] == "rollback":
            return []
        names = set(self._people(list(d.get("added", [])) + [c["to"] for c in d.get("changed", [])],
                                 ("edited_by", "confirmed_by"), admin_makers=True))
        names |= {r["by"] for r in self.db.execute("SELECT by FROM retirements WHERE version_id = ?",
                                                   (v["version_id"],))}
        return sorted(names, key=lambda n: (n.casefold(), n))

    def _people(self, fids: list[str], cols: tuple, *, admin_makers: bool = False) -> list[str]:
        """Distinct names in the JSON list columns ``cols`` of these facts, computed in SQLite (KB-D4)."""
        if not fids:
            return []
        want = set(fids)
        # the few facts that name a person in these columns, then the intersection (cost follows the edited
        # facts, not the version size: KB-D4 at 60k rows)
        parts = [f"SELECT f.fact_id, n.value FROM facts f, json_each(f.{c}) n WHERE f.{c} != '[]'" for c in cols]
        if admin_makers:
            parts.append(f"SELECT f.fact_id, n.value FROM facts f, json_each(f.makers) n WHERE f.evidence_class = "
                         f"'{ADMIN_PROVIDED}'")
        return sorted({r[1] for r in self.db.execute(" UNION ".join(parts)) if r[0] in want})

    def active_version(self, country: str) -> dict | None:
        r = self.db.execute("SELECT version_id FROM kb_versions WHERE country = ? AND status = ?",
                            (country, ACTIVE)).fetchone()
        return self._version(r["version_id"]) if r else None

    def versions(self, country: str) -> list[dict]:
        return [self._version(r["version_id"]) for r in self.db.execute(
            "SELECT version_id FROM kb_versions WHERE country = ? ORDER BY number", (country,))]

    def _vstatus(self, vid: str, new: str, actor: str, why: str | None = None, /, **cols: Any) -> None:
        v = self._version(vid)
        if new == ACTIVE and v["status"] == SUPERSEDED and not cols.get("reason"):
            raise KnowledgeError(f"{vid}: re-activation is a rollback and needs a reason")
        if new not in VERSION_TRANSITIONS[v["status"]]:
            raise KnowledgeError(f"{vid}: {v['status']} -> {new} is not allowed")
        sets = {"status": new, **cols}
        self.db.execute("UPDATE kb_versions SET " + ", ".join(f"{k} = ?" for k in sets) + " WHERE version_id = ?",
                        list(sets.values()) + [vid])
        self.audit(actor, None, v["country"], "version_status", [vid], before=v["status"], after=new, reason=why)

    def _candidates(self, country: str) -> tuple[list[dict], list[dict]]:
        """Facts that may enter this country's next version, and those blocked (shared CI owner unknown)."""
        ok, blocked = [], []
        for f in self._live(country):
            if f["country"] is None:
                owner = self._owner(f["subject"])
                if owner is None:
                    blocked.append(f)
                    continue
                if owner != country:
                    continue  # consuming country: read-only, the owner's version carries it
            ok.append(f)
        return ok, blocked

    def create_draft(self, country: str, actor: str, *, run_id: int | None = None, auto: bool = False) -> dict:
        """A DRAFT version: the active facts, plus pending and approved candidates, minus what a newer version of
        the same document changed (C-3), what an admin correction replaced and what is retired. CONFLICTING,
        INFERRED (unconfirmed) and held facts stay out and are listed. Absent facts are carried forward.

        ``auto`` (SD-13a, AA-1/AA-3): only clearly supported candidates enter (the others are listed under
        ``held`` with the reason); an active fact that has since come under conflict is withdrawn while the
        conflict is open, unless it is ADMIN_PROVIDED; raises ``NothingToPublish`` when nothing would change."""
        country = country.upper()
        self.require(actor, "kb_editor", country)
        with self.tx(), _ReadPhase(self) as phase:  # KB-D4: facts are built once while the draft is computed
            if self.db.execute("SELECT 1 FROM kb_versions WHERE country = ? AND status IN (?, ?)",
                               (country, DRAFT, PENDING_REVIEW)).fetchone():
                raise KnowledgeError(f"{country} already has a draft or a version under review")
            parent = self.active_version(country)
            pset = set(parent["fact_ids"]) if parent else set()
            cands, blocked = self._candidates(country)
            held, proposals, chosen = [], [], {f["fact_id"]: f for f in self.facts(sorted(pset))}
            withdrawn, why = [], {}
            if auto:
                holds = self._holds(country)
                for fid, f in list(chosen.items()):
                    if f["status"] == REJECTED:  # re-keyed by rule (the copy is a candidate) or rejected since
                        withdrawn.append(fid)
                        del chosen[fid]
                        continue
                    if ("under_conflict" in f["review_flags"] or fid in holds["conflict"]) and \
                            f["evidence_class"] != ADMIN_PROVIDED:
                        withdrawn.append(fid)  # AA-3: out while the conflict is open
                        del chosen[fid]
            for f in cands:
                if f["fact_id"] in pset:
                    continue
                if auto and (f["evidence_class"] != INFERRED or "EXPLICIT" in f["review_flags"]) and \
                        f["evidence_class"] != CONFLICTING and f["status"] != REQUIRES_CLARIFICATION:
                    why[f["fact_id"]] = self.clear(f, country, holds)
                    if why[f["fact_id"]]:
                        held.append(f)
                        continue
                    if f["evidence_class"] == INFERRED:  # AA-2a explicit statement, clearly supported
                        chosen[f["fact_id"]] = f
                        continue
                if f["status"] == REQUIRES_CLARIFICATION or f["evidence_class"] == CONFLICTING:
                    held.append(f)
                elif f["evidence_class"] == INFERRED:
                    proposals.append(f)
                elif any(x.startswith("corrected_by:") or x == "decided" for x in f["review_flags"]):
                    continue
                elif f["status"] in (PENDING_REVIEW, APPROVED):
                    chosen[f["fact_id"]] = f
            replaced = self._replaced(list(chosen.values()))
            final = {k: v for k, v in chosen.items() if k not in replaced}
            pending = [x for x in self.db.execute("SELECT * FROM pending_retirements WHERE country = ? AND status = "
                                                  "'PENDING' ORDER BY fact_id", (country,))]
            n = (self.db.execute("SELECT MAX(number) FROM kb_versions WHERE country = ?", (country,)).fetchone()[0]
                 or 0) + 1
            vid = f"KB-{country}-v{n}"
            diff = self._diff(parent, final, replaced, held, proposals, blocked, retired=[], country=country)
            if auto:
                from cmon.kb.model.auto import NothingToPublish
                if set(final) == pset and not any(p["fact_id"] in final for p in pending):
                    e = NothingToPublish(f"{country}: nothing new is clearly supported")
                    e.absent = list(diff.get("absent") or [])  # V-2: still asked, against the active version
                    raise e
                diff["withdrawn"] = sorted(withdrawn)
                diff["method"] = "auto (SD-13a)"
            phase.end()  # writes follow: no memo past this point
            if auto:
                for fid, f in sorted(final.items()):  # AA-2a: an explicit statement is clearly supported, DOCUMENTED
                    if f["evidence_class"] == INFERRED:
                        self._set_fact(fid, actor, "AA-2a explicit single-sentence statement", evidence_class=DOCUMENTED,
                                       review_flags=j(sorted((set(f["review_flags"]) - {"TEXT_RULE"}) | {"AA-2a"})))
                diff["held_reasons"] = {k: v for k, v in sorted(why.items()) if v}
            self.db.execute("INSERT INTO kb_versions (version_id, country, number, status, kind, created_from_run, "
                            "parent_version, diff_summary, created_by, created_at) VALUES (?, ?, ?, ?, 'draft', ?, ?, "
                            "?, ?, ?)", (vid, country, n, DRAFT, run_id, parent["version_id"] if parent else None,
                                         j(diff), actor, self._now()))
            if auto:
                self.db.execute("UPDATE kb_versions SET method = ? WHERE version_id = ?", ("auto (SD-13a)", vid))
            self.db.executemany("INSERT INTO version_facts VALUES (?, ?)", [(vid, f) for f in sorted(final)])
            self.audit(actor, "kb_editor", country, "version_created", [vid],
                       after={"facts": len(final), "diff": {k: len(v) for k, v in diff.items()}})
            for p in pending:  # AP-3: a pending retirement enters the next draft and is approved with it
                if p["fact_id"] in final:
                    self._retire_in(vid, p["fact_id"], p["by"], p["reason"])
            self._set_checks(vid)
            return self._version(vid)

    # --- automated checks and validation (contract 10 R-1) ------------------------------------------------
    RULESET_VERSION = "cmon-kb-checks/1"

    def quality_checks(self, version_id: str) -> dict:
        """``{ruleset_version, passed[], failed[]}``: automated, recorded on the version, never a person."""
        v = self._version(version_id)
        d = v["diff_summary"] or {}
        open_q = self.clarifications(v["country"])
        held = set(d.get("pending_clarification", []))
        facts = [dict(x) for x in self.db.execute(
            "SELECT fact_id, evidence_class FROM facts WHERE fact_id IN (SELECT value FROM json_each(?)) "
            "ORDER BY fact_id", (j(v["fact_ids"]),))]
        runs = [json.loads(x["reconciliation"]) for x in self.db.execute(
            "SELECT reconciliation FROM runs WHERE country = ? AND status = 'DONE' AND reconciliation IS NOT NULL",
            (v["country"],))]
        def unbalanced():
            out = []
            for rec in runs:
                for doc in rec:
                    c = doc["counts"]
                    if c["read"] != c["accepted"] + c["rejected"] + c["skipped"] + c["unresolved"]:
                        out.append(doc["document"])
            return out
        checks = {
            "reconciliation_balanced": unbalanced(),
            "no_conflicting_facts": [f["fact_id"] for f in facts if f["evidence_class"] == CONFLICTING],
            "no_inferred_facts": [f["fact_id"] for f in facts if f["evidence_class"] == INFERRED],
            "shared_owner_known": list(d.get("blocked_owner_unknown", [])),
            "no_open_clarifications": [f"Q-{q['q_id']}" for q in open_q],
            "no_held_facts": sorted(held),
            "absent_facts_reviewed": list(d.get("absent", [])),
            "base_version_current": [x for x in d.get("flags", []) if x.startswith("base version changed")],
        }
        return {"ruleset_version": self.RULESET_VERSION, "passed": sorted(k for k, x in checks.items() if not x),
                "failed": [{"check": k, "count": len(x), "items": x[:50]} for k, x in sorted(checks.items()) if x]}

    def _set_checks(self, vid: str) -> None:
        self.db.execute("UPDATE kb_versions SET quality_checks = ? WHERE version_id = ?",
                        (j(self.quality_checks(vid)), vid))

    def _invalidate(self, vid: str, why: str, actor: str) -> None:
        v = self._version(vid)
        if v["validated_by"]:
            self.db.execute("UPDATE kb_versions SET validated_by = NULL, validated_at = NULL WHERE version_id = ?",
                            (vid,))
            self.audit(actor, None, v["country"], "validation_cleared", [vid], reason=why)

    def validate_version(self, version_id: str, actor: str, note: str = "") -> dict:
        """``POST /versions/{id}/validate``: optional (SD-13). Whoever reviews the reconciliation and conflicts
        (the administrator, a validator or an editor; the creator may) records it; the automated
        ``quality_checks`` are refreshed and kept on the version. It also clears "base version changed"."""
        with self.tx():
            v = self._version(version_id)
            self.require(actor, ("kb_validator", "kb_editor"), v["country"])
            if v["status"] != DRAFT:
                raise KnowledgeError(f"{version_id} is {v['status']}; only a draft is validated")
            diff = v["diff_summary"]
            diff["flags"] = [x for x in diff.get("flags", []) if not x.startswith("base version changed")]
            self.db.execute("UPDATE kb_versions SET diff_summary = ? WHERE version_id = ?", (j(diff), version_id))
            self._set_checks(version_id)
            qc = self._version(version_id)["quality_checks"]
            self.db.execute("UPDATE kb_versions SET validated_by = ?, validated_at = ? WHERE version_id = ?",
                            (actor, self._now(), version_id))
            self.audit(actor, None, v["country"], "version_validated", [version_id], reason=note or None,
                       after={"quality_checks": qc})
            return self._version(version_id)

    def _replaced(self, facts: list[dict]) -> dict[str, str]:
        """fact_id -> the fact that replaces it: an admin correction, or the newer version of the same document
        for a single-valued predicate (C-3). Different documents never replace each other (C-2)."""
        out: dict[str, str] = {}
        groups: dict[tuple, list[dict]] = {}
        for f in facts:
            if single_valued(f["kind"], f["predicate"]):
                groups.setdefault((f["kind"], f["subject"], f["predicate"]), []).append(f)
        for fs in groups.values():
            if len(fs) < 2:
                continue
            admin = [f for f in fs if f["evidence_class"] == ADMIN_PROVIDED]
            if admin:
                win = max(admin, key=lambda f: f["created_at"])
                out.update({f["fact_id"]: win["fact_id"] for f in fs if f is not win})
                continue
            series = {f["fact_id"]: self._series_of(f) for f in fs}
            for f in fs:
                for g in fs:
                    if f is g:
                        continue
                    fk = {k for k, _ in series[f["fact_id"]]}
                    if fk and fk == {k for k, _ in series[g["fact_id"]]} and \
                            max(q for _, q in series[f["fact_id"]]) < max(q for _, q in series[g["fact_id"]]):
                        out[f["fact_id"]] = g["fact_id"]
        return out

    def _diff(self, parent: dict | None, final: dict, replaced: dict, held: list, proposals: list, blocked: list,
              retired: list, country: str | None = None) -> dict:
        pset = set(parent["fact_ids"]) if parent else set()
        cc = country
        added = sorted(set(final) - pset)
        changed = sorted({(old, new) for old, new in replaced.items() if old in pset and new in final})
        newer = {}
        docs_memo: dict[str, dict] = {}
        def doc(did):
            if did not in docs_memo:
                docs_memo[did] = self.document(did, cc)
            return docs_memo[did]
        # every processed document counts, also a re-upload whose rows are all unchanged (V-2)
        for r in self.db.execute("SELECT DISTINCT document_id FROM provenance WHERE document_id IS NOT NULL"):
            try:
                d = doc(r[0])
            except Exception:  # another country's document
                continue
            newer[d["series_key"]] = max(newer.get(d["series_key"], 0), d["series_seq"])
        absent = []
        kept = sorted(pset & set(final))
        by_fact: dict[str, list] = defaultdict(list)
        for r in self.db.execute("SELECT fact_id, document_id FROM provenance WHERE document_id IS NOT NULL AND "
                                 "fact_id IN (SELECT value FROM json_each(?)) ORDER BY id", (j(kept),)):
            by_fact[r[0]].append(doc(r[1]))
        for fid in kept:
            docs = by_fact.get(fid)
            if docs and all(newer.get(d["series_key"], 0) > d["series_seq"] for d in docs):
                absent.append(fid)  # V-2: "absent from new version: review"; carried forward, never removed
        ents = sorted({r[0] for r in self.db.execute(
            "SELECT subject FROM facts WHERE kind = 'entity' AND fact_id IN (SELECT value FROM json_each(?))",
            (j(added),))})
        return {"added": added, "changed": [{"from": a, "to": b} for a, b in changed], "absent": absent,
                "retired": retired, "added_entities": ents,
                "pending_clarification": sorted(f["fact_id"] for f in held),
                "inferred_proposals": sorted(f["fact_id"] for f in proposals),
                "blocked_owner_unknown": sorted(f["fact_id"] for f in blocked)}

    def retire(self, version_id: str, fact_ids: Iterable[str], actor: str, reason: str) -> dict:
        """Explicit retirement of active facts inside a DRAFT (AP-3): they leave the draft's set and appear under
        ``retired``; the version's approver must be someone else (four-eyes). Nothing is deleted."""
        if not norm_text(reason):
            raise KnowledgeError("retiring needs a reason")
        with self.tx():
            v = self._version(version_id)
            self.require(actor, "kb_editor", v["country"])
            if v["status"] != DRAFT:
                raise KnowledgeError(f"{version_id} is {v['status']}; retire inside a draft")
            parent = self._version(v["parent_version"]) if v["parent_version"] else None
            for fid in fact_ids:
                if parent is None or fid not in parent["fact_ids"]:
                    raise KnowledgeError(f"fact {fid} is not in the active version")
                self._retire_in(version_id, fid, actor, reason)
            return self._version(version_id)

    def _retire_in(self, version_id: str, fid: str, actor: str, reason: str) -> None:
        v = self._version(version_id)
        self.db.execute("DELETE FROM version_facts WHERE version_id = ? AND fact_id = ?", (version_id, fid))
        self.db.execute("INSERT OR REPLACE INTO retirements VALUES (?, ?, ?, ?, ?)",
                        (version_id, fid, actor, reason, self._now()))
        self.db.execute("UPDATE pending_retirements SET version_id = ? WHERE fact_id = ? AND status = 'PENDING'",
                        (version_id, fid))
        self.audit(actor, "kb_editor", v["country"], "fact_retired", [version_id, fid], reason=reason)
        diff = v["diff_summary"]
        diff["retired"] = sorted(set(diff["retired"]) | {fid})
        diff["absent"] = [x for x in diff["absent"] if x not in diff["retired"]]
        self.db.execute("UPDATE kb_versions SET diff_summary = ? WHERE version_id = ?", (j(diff), version_id))
        self._invalidate(version_id, "draft changed (retirement)", actor)
        self._set_checks(version_id)

    def request_retirement(self, fact_ids: Iterable[str], actor: str, reason: str) -> list[dict]:
        """``POST /facts/actions {action: "retire", fact_ids[], reason}`` (contract 10 R-2, AP-3): a pending
        retirement of active facts. It enters the country's open draft (or the next one) and takes effect only
        when that version is approved and active."""
        if not norm_text(reason):
            raise KnowledgeError("retiring needs a reason")
        fact_ids = list(dict.fromkeys(fact_ids))
        if not fact_ids:
            raise KnowledgeError("fact_ids is required")
        with self.tx():
            out = []
            for fid in fact_ids:
                f = self.fact(fid)
                cc = self._editable(f, actor)
                av = self.active_version(cc)
                if f["status"] != APPROVED or av is None or fid not in av["fact_ids"]:
                    raise KnowledgeError(f"fact {fid} is not active knowledge; only active facts are retired")
                if self.db.execute("SELECT 1 FROM pending_retirements WHERE fact_id = ? AND status = 'PENDING'",
                                   (fid,)).fetchone():
                    raise KnowledgeError(f"fact {fid} already has a pending retirement")
                now = self._now()
                self.db.execute("INSERT INTO pending_retirements VALUES (?, ?, ?, ?, ?, 'PENDING', NULL)",
                                (fid, cc, actor, reason, now))
                self.audit(actor, "kb_editor", cc, "retirement_requested", [fid], reason=reason)
                draft = self.db.execute("SELECT version_id FROM kb_versions WHERE country = ? AND status = ?",
                                        (cc, DRAFT)).fetchone()
                if draft and fid in self._version(draft["version_id"])["fact_ids"]:
                    self._retire_in(draft["version_id"], fid, actor, reason)
                out.append({"fact_id": fid, "status": "PENDING", "version_id": draft["version_id"] if draft else None})
            return out

    def pending_retirements(self, country: str) -> list[dict]:
        return [dict(x) for x in self.db.execute("SELECT * FROM pending_retirements WHERE country = ? ORDER BY at, "
                                                 "fact_id", (country.upper(),))]

    def submit(self, version_id: str, actor: str) -> dict:
        with self.tx():
            v = self._version(version_id)
            self.require(actor, "kb_editor", v["country"])
            if any(x.startswith("base version changed") for x in v["flags"]):  # version handling, not a signature
                raise KnowledgeError(f"{version_id}: base version changed by rollback: review it, then record the "
                                     f"review (POST /versions/{version_id}/validate) or create a new draft")
            self._vstatus(version_id, PENDING_REVIEW, actor, submitted_by=actor)
            return self._version(version_id)

    def _version_makers(self, v: dict) -> list[str]:
        """Everyone who acted in a maker role on the version (informational since SD-13: one administrator may
        make, approve and activate a version alone)."""
        d = v["diff_summary"] or {}
        makers = [v["created_by"], v["submitted_by"] or "", v["validated_by"] or ""] + v["editors"]
        if v["kind"] == "rollback":
            return makers  # restores facts approved before; their makers are not part of this change
        makers += self._people(list(d.get("added", [])) + [c["to"] for c in d.get("changed", [])],
                               ("makers", "edited_by", "confirmed_by"))
        makers += [r["by"] for r in self.db.execute("SELECT by FROM retirements WHERE version_id = ?",
                                                    (v["version_id"],))]
        return makers

    def approve_version(self, version_id: str, approver: str, reason: str = "") -> dict:
        """Approval of a version under review by an authorised administrator of the country, alone (SD-13): every
        pending fact in its set becomes APPROVED. Shared-CI facts: only the owning country approves them."""
        with self.tx():
            v = self._version(version_id)
            self.require(approver, "kb_approver", v["country"])
            if v["status"] != PENDING_REVIEW:
                raise KnowledgeError(f"{version_id} is {v['status']}, not {PENDING_REVIEW}")
            if any(x.startswith("base version changed") for x in v["flags"]):
                raise KnowledgeError(f"{version_id}: base version changed by rollback: return it for review")
            rows = [dict(x) for x in self.db.execute(
                "SELECT fact_id, country, subject, status, predicate FROM facts WHERE fact_id IN "
                "(SELECT value FROM json_each(?)) ORDER BY fact_id", (j(v["fact_ids"]),))]
            bulk = []
            for f in rows:
                fid = f["fact_id"]
                if f["country"] is None and self._owner(f["subject"]) != v["country"]:
                    raise FourEyesError(f"{fid}: shared CI owned by {self._owner(f['subject'])}; only its approver "
                                        f"may approve it")
                if f["status"] == PENDING_REVIEW:
                    if f["predicate"] in ("alias", "monitored_as"):
                        self._approve_fact(self.fact(fid), approver)
                    else:
                        bulk.append(fid)
                elif f["status"] != APPROVED:
                    raise KnowledgeError(f"fact {fid} is {f['status']}; it cannot be approved in {version_id}")
            if bulk:  # one statement and one audit entry naming every fact (KB-D4)
                self.db.execute("UPDATE facts SET status = ?, approved_by = ? WHERE fact_id IN "
                                "(SELECT value FROM json_each(?))", (APPROVED, approver, j(bulk)))
                self._facts_changed(bulk, status=APPROVED, approved_by=approver)
                self.audit(approver, None, v["country"], "facts_approved", [version_id] + bulk,
                           before={"status": PENDING_REVIEW}, after={"status": APPROVED, "approved_by": approver})
            self._vstatus(version_id, APPROVED, approver, reason or None, approved_by=approver)
            return self._version(version_id)

    def _rekey_snapshot(self, vid: str, actor: str) -> list[dict]:
        """A restored version whose facts were re-keyed by rule since (``_canonicalise``: the same knowledge under
        the entity's new primary identifier) gets the current copies instead of the stale ones, so a rollback never
        re-activates facts about an entity that no longer exists. Audited with the old -> new fact IDs; a stale
        fact with no current copy stays out and is listed."""
        stale = [dict(r) for r in self.db.execute(
            "SELECT f.* FROM facts f JOIN version_facts vf ON vf.fact_id = f.fact_id WHERE vf.version_id = ? AND "
            "f.status = ? AND f.reject_code = 'duplicate' ORDER BY f.fact_id", (vid, REJECTED))]
        if not stale:
            return []
        moved, lost = [], []
        for f in stale:
            s, o = self._follow(f["subject"]), (self._follow(f["object"]) if f["object"] else None)
            row = self.db.execute(
                "SELECT fact_id, status FROM facts WHERE kind = ? AND subject = ? AND predicate = ? AND object IS ? "
                "AND value IS ? AND status != ? ORDER BY fact_id LIMIT 1",
                (f["kind"], s, f["predicate"], o, f["value"], REJECTED)).fetchone()
            if row is None:
                lost.append(f["fact_id"])
                self.db.execute("DELETE FROM version_facts WHERE version_id = ? AND fact_id = ?", (vid, f["fact_id"]))
                continue
            self.db.execute("INSERT OR IGNORE INTO version_facts VALUES (?, ?)", (vid, row["fact_id"]))
            self.db.execute("DELETE FROM version_facts WHERE version_id = ? AND fact_id = ?", (vid, f["fact_id"]))
            if row["status"] != APPROVED:
                self.db.execute("UPDATE facts SET status = ?, approved_by = ? WHERE fact_id = ?",
                                (APPROVED, actor, row["fact_id"]))
                self._facts_changed([row["fact_id"]], status=APPROVED, approved_by=actor)
            moved.append({"from": f["fact_id"], "to": row["fact_id"]})
        v = self._version(vid)
        diff = v["diff_summary"] or {}
        diff["rekeyed_on_rollback"] = moved
        diff["stale_not_restored"] = lost
        self.db.execute("UPDATE kb_versions SET diff_summary = ? WHERE version_id = ?", (j(diff), vid))
        self.audit(actor, "kb_approver", v["country"], "rollback_rekeyed", [vid] + [m["to"] for m in moved],
                   before={"facts": [m["from"] for m in moved] + lost}, after={"facts": [m["to"] for m in moved]},
                   reason="facts re-keyed by rule since this version: their current copies are restored")
        return moved

    def return_version(self, version_id: str, approver: str, comments: str) -> dict:
        """A-4: back to the maker (DRAFT), with the approver's comments."""
        if not norm_text(comments):
            raise KnowledgeError("a return needs comments")
        with self.tx():
            v = self._version(version_id)
            self.require(approver, "kb_approver", v["country"])
            self._vstatus(version_id, DRAFT, approver, comments)
            self._invalidate(version_id, "returned to the maker", approver)
            return self._version(version_id)

    def reject_version(self, version_id: str, approver: str, reason_code: str, reason: str) -> dict:
        if reason_code not in REJECT_CODES or not norm_text(reason):
            raise KnowledgeError(f"a rejection needs a reason code ({', '.join(REJECT_CODES)}) and a reason")
        with self.tx():
            v = self._version(version_id)
            self.require(approver, "kb_approver", v["country"])
            self._vstatus(version_id, REJECTED, approver, f"{reason_code}: {reason}")
            return self._version(version_id)

    def activate(self, version_id: str, actor: str, reason: str = "") -> dict:
        """Atomic: the APPROVED version becomes ACTIVE and the previous one SUPERSEDED; the read cache is
        refreshed. The activator is an authorised administrator (or approver) of the country; they may be the
        version's creator (SD-13). Pending retirements in the version take effect now."""
        with self.tx():
            v = self._version(version_id)
            self.require(actor, "kb_approver", v["country"])
            if v["status"] != APPROVED:
                raise KnowledgeError(f"{version_id} is {v['status']}, not {APPROVED}")
            old = self.active_version(v["country"])
            if old:
                self._vstatus(old["version_id"], SUPERSEDED, actor)
            self._vstatus(version_id, ACTIVE, actor, reason or None, activated_at=self._now(), activated_by=actor,
                          reason=norm_text(reason) or None)
            for fid in (v["diff_summary"] or {}).get("retired", []):
                self.db.execute("UPDATE pending_retirements SET status = 'APPLIED', version_id = ? WHERE fact_id = ? "
                                "AND status = 'PENDING'", (version_id, fid))
            self._cache.clear()  # consumers of a shared CI read the owner's version too
            return self._version(version_id)

    def rollback(self, target_version_id: str, actor: str, reason: str) -> dict:
        """``POST /versions/{id}/rollback`` (Lara ruling 2, AP-4): the stored snapshot of an earlier version is
        re-activated as it was approved; the current version becomes SUPERSEDED. A reason is required and
        audited; the actor is an authorised administrator (or approver) of the country (SD-13). An open draft
        stays a draft, flagged "base version changed by rollback: review" (it must be validated again)."""
        if not norm_text(reason):
            raise KnowledgeError("a rollback needs a reason")
        with self.tx():
            t = self._version(target_version_id)
            self.require(actor, "kb_approver", t["country"])
            if t["status"] != SUPERSEDED:
                raise KnowledgeError(f"{target_version_id} is {t['status']}; only an earlier active version "
                                     f"(SUPERSEDED) can be restored")
            cur = self.active_version(t["country"])
            if cur:
                self._vstatus(cur["version_id"], SUPERSEDED, actor, reason)
            self._vstatus(target_version_id, ACTIVE, actor, reason, activated_at=self._now(), activated_by=actor,
                          reason=norm_text(reason))
            self.audit(actor, "kb_approver", t["country"], "rollback", [target_version_id] +
                       ([cur["version_id"]] if cur else []), reason=reason)
            self._rekey_snapshot(target_version_id, actor)
            for d in self.db.execute("SELECT version_id FROM kb_versions WHERE country = ? AND status IN (?, ?)",
                                     (t["country"], DRAFT, PENDING_REVIEW)).fetchall():
                dv = self._version(d["version_id"])
                diff = dv["diff_summary"]
                flag = f"base version changed by rollback: review (now {target_version_id})"
                diff["flags"] = sorted(set(diff.get("flags", [])) | {flag})
                self.db.execute("UPDATE kb_versions SET diff_summary = ? WHERE version_id = ?",
                                (j(diff), d["version_id"]))
                self._invalidate(d["version_id"], "base version changed by rollback", actor)
                self.audit(actor, "kb_approver", t["country"], "draft_flagged", [d["version_id"]], reason=flag)
            self._cache.clear()
            return self._version(target_version_id)

    # --- facts/actions (contract 6.1 and 10 R-2/R-3) ------------------------------------------------------
    def propose_fact(self, actor: str, reason: str, *, kind: str, subject: str, predicate: str,
                     object: str | None = None, value: Any = None, attributes: dict | None = None) -> str:
        """``{action: "propose", kind, subject, predicate, object, attributes, reason}``: an ADMIN_PROVIDED,
        PENDING_REVIEW fact with method ADMIN and provenance ``{source: admin, actor, reason, ts}``, stored as a
        protected correction so later drafts keep it. Subject and object must be existing entities (else 400)."""
        if not norm_text(reason):
            raise KnowledgeError("a proposal needs a reason")
        if kind not in ("relationship", "attribute"):
            raise KnowledgeError("kind is relationship or attribute")
        pred = norm_key(predicate)
        if pred in OUT_OF_SCOPE_HEADERS:
            raise KnowledgeError(f"{predicate} is not extracted (P-6)")
        if kind == "relationship" and (pred not in RELATIONSHIP_TYPES or not object):
            raise KnowledgeError(f"a relationship needs an object and one of {', '.join(RELATIONSHIP_TYPES)}")
        for eid in [subject] + ([object] if kind == "relationship" else []):
            if not self.db.execute("SELECT 1 FROM entities WHERE entity_id = ? AND merged_into IS NULL",
                                   (eid,)).fetchone():
                raise KnowledgeError(f"{eid} is not an existing entity; propose the entity first")
        if isinstance(value, str) and _personal(value):
            raise KnowledgeError("value looks like personal data ('@' or 6+ digits)")
        with self.tx():
            e = self._entity(subject)
            cc = e["country"] or self._owner(subject)
            if cc is None:
                raise KnowledgeError(f"{e['primary_id']} is shared and has no owning country yet")
            self.require(actor, "kb_editor", cc)
            prov = {"document_id": None, "text": reason[:500], "method": "ADMIN", "ref": "admin proposal"}
            fid = self._admin(subject, pred, None if kind == "relationship" else value,
                              object if kind == "relationship" else None, actor, prov, reason, kind=kind,
                              attributes=attributes or {}, method="ADMIN")
            self._set_fact(fid, actor, reason, edited_by=j([actor]))
            self.audit(actor, "kb_editor", cc, "fact_proposed", [fid], reason=reason,
                       after={"kind": kind, "subject": subject, "predicate": pred, "object": object, "value": value})
            self.refresh_checks(cc, actor=actor)
            return fid

    def fact_actions(self, body: dict) -> dict:
        """``POST /facts/actions``: ``{action, fact_ids[], reason, actor: {name, role}, ...}``."""
        a, actor = body.get("action"), body.get("actor")
        ids = list(body.get("fact_ids") or [])
        if a == "confirm":
            return {"confirmed": self.confirm(ids, actor)}
        if a == "reject":
            return {"rejected": self.reject(ids, actor, body.get("reason_code") or "", body.get("reason") or "")}
        if a == "edit":
            if len(ids) != 1:
                raise KnowledgeError("edit takes one fact_id")
            return {"fact_id": self.edit(ids[0], actor, body.get("reason") or "", value=body.get("value"),
                                         object=body.get("object"))}
        if a == "approve":
            return {"approved": self.approve_facts(ids, actor)}
        if a == "retire":
            return {"retirements": self.request_retirement(ids, actor, body.get("reason") or "")}
        if a == "propose":
            return {"fact_id": self.propose_fact(actor, body.get("reason") or "", kind=body.get("kind") or "",
                                                 subject=body.get("subject") or "", predicate=body.get("predicate")
                                                 or "", object=body.get("object"), value=body.get("value"),
                                                 attributes=body.get("attributes"))}
        raise KnowledgeError("action is one of confirm, reject, edit, approve, retire, propose")

    def entity_view(self, entity_id: str) -> dict:
        """An entity for the workspace (draft and active facts, with status). ``owning_country`` is always present;
        it is required (not null) for a shared CI before anything about it can be approved."""
        e = self._entity(entity_id)
        return {"entity_id": e["entity_id"], "type": e["type"], "subtype": e["subtype"], "country": e["country"],
                "identifier": e["primary_id"], "owning_country": e["country"] or self._owner(entity_id),
                "shared": e["country"] is None, "merged_into": e["merged_into"]}

    def version_hash(self, version_id: str) -> str:
        return sha(self._version(version_id)["fact_ids"])[:12]
