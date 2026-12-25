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
from typing import Any, Iterable

from cmon.kb.model.normalise import norm_key, norm_text
from cmon.kb.model.quality import single_valued
from cmon.kb.model.schema import (ACTIVE, ADMIN_PROVIDED, APPROVED, APPROVED_ALIAS, CONFLICTING, DOCUMENTED, DRAFT,
                                  INFERRED, PENDING_REVIEW, REJECT_CODES, REJECTED, REQUIRES_CLARIFICATION,
                                  SUPERSEDED, VERSION_TRANSITIONS)
from cmon.kb.model.store import FourEyesError, KnowledgeError, j, sha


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
                self.four_eyes(approver, f["makers"] + f["edited_by"] + f["confirmed_by"], f"fact {fid}")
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
        r = self.db.execute("SELECT * FROM kb_versions WHERE version_id = ?", (vid,)).fetchone()
        if r is None:
            raise KnowledgeError(f"no KB version {vid}")
        d = dict(r)
        d["diff_summary"] = json.loads(d["diff_summary"]) if d["diff_summary"] else None
        d["fact_ids"] = [x["fact_id"] for x in self.db.execute("SELECT fact_id FROM version_facts WHERE version_id = ?"
                                                               " ORDER BY fact_id", (vid,))]
        return d

    def active_version(self, country: str) -> dict | None:
        r = self.db.execute("SELECT version_id FROM kb_versions WHERE country = ? AND status = ?",
                            (country, ACTIVE)).fetchone()
        return self._version(r["version_id"]) if r else None

    def versions(self, country: str) -> list[dict]:
        return [self._version(r["version_id"]) for r in self.db.execute(
            "SELECT version_id FROM kb_versions WHERE country = ? ORDER BY number", (country,))]

    def _vstatus(self, vid: str, new: str, actor: str, reason: str | None = None, **cols: Any) -> None:
        v = self._version(vid)
        if new not in VERSION_TRANSITIONS[v["status"]]:
            raise KnowledgeError(f"{vid}: {v['status']} -> {new} is not allowed")
        sets = {"status": new, **cols}
        self.db.execute("UPDATE kb_versions SET " + ", ".join(f"{k} = ?" for k in sets) + " WHERE version_id = ?",
                        list(sets.values()) + [vid])
        self.audit(actor, None, v["country"], "version_status", [vid], before=v["status"], after=new, reason=reason)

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

    def create_draft(self, country: str, actor: str, *, run_id: int | None = None) -> dict:
        """A DRAFT version: the active facts, plus pending and approved candidates, minus what a newer version of
        the same document changed (C-3), what an admin correction replaced and what is retired. CONFLICTING,
        INFERRED (unconfirmed) and held facts stay out and are listed. Absent facts are carried forward."""
        country = country.upper()
        self.require(actor, "kb_editor", country)
        with self.tx():
            if self.db.execute("SELECT 1 FROM kb_versions WHERE country = ? AND status IN (?, ?)",
                               (country, DRAFT, PENDING_REVIEW)).fetchone():
                raise KnowledgeError(f"{country} already has a draft or a version under review")
            parent = self.active_version(country)
            pset = set(parent["fact_ids"]) if parent else set()
            cands, blocked = self._candidates(country)
            held, proposals, chosen = [], [], {f["fact_id"]: f for f in (self.fact(x) for x in pset)}
            for f in cands:
                if f["fact_id"] in pset:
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
            n = (self.db.execute("SELECT MAX(number) FROM kb_versions WHERE country = ?", (country,)).fetchone()[0]
                 or 0) + 1
            vid = f"KB-{country}-v{n}"
            diff = self._diff(parent, final, replaced, held, proposals, blocked, retired=[])
            self.db.execute("INSERT INTO kb_versions (version_id, country, number, status, kind, created_from_run, "
                            "parent_version, diff_summary, created_by, created_at) VALUES (?, ?, ?, ?, 'draft', ?, ?, "
                            "?, ?, ?)", (vid, country, n, DRAFT, run_id, parent["version_id"] if parent else None,
                                         j(diff), actor, self._now()))
            self.db.executemany("INSERT INTO version_facts VALUES (?, ?)", [(vid, f) for f in sorted(final)])
            self.audit(actor, "kb_editor", country, "version_created", [vid],
                       after={"facts": len(final), "diff": {k: len(v) for k, v in diff.items()}})
            return self._version(vid)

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
              retired: list) -> dict:
        pset = set(parent["fact_ids"]) if parent else set()
        added = sorted(set(final) - pset)
        changed = sorted({(old, new) for old, new in replaced.items() if old in pset and new in final})
        newer = {}
        for fid in added:
            for p in self.fact(fid)["provenance"]:
                if p["document_id"]:
                    d = self.document(p["document_id"])
                    newer[d["series_key"]] = max(newer.get(d["series_key"], 0), d["series_seq"])
        absent = []
        for fid in sorted(pset & set(final)):
            prov = [p for p in self.fact(fid)["provenance"] if p["document_id"]]
            docs = [self.document(p["document_id"]) for p in prov]
            if docs and all(newer.get(d["series_key"], 0) > d["series_seq"] for d in docs):
                absent.append(fid)  # V-2: "absent from new version: review"; carried forward, never removed
        ents = sorted({self.fact(f)["subject"] for f in added if self.fact(f)["kind"] == "entity"})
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
                self.db.execute("DELETE FROM version_facts WHERE version_id = ? AND fact_id = ?", (version_id, fid))
                self.db.execute("INSERT OR REPLACE INTO retirements VALUES (?, ?, ?, ?, ?)",
                                (version_id, fid, actor, reason, self._now()))
                self.audit(actor, "kb_editor", v["country"], "fact_retired", [version_id, fid], reason=reason)
            diff = v["diff_summary"]
            diff["retired"] = sorted(set(diff["retired"]) | set(fact_ids))
            diff["absent"] = [x for x in diff["absent"] if x not in diff["retired"]]
            self.db.execute("UPDATE kb_versions SET diff_summary = ? WHERE version_id = ?", (j(diff), version_id))
            return self._version(version_id)

    def submit(self, version_id: str, actor: str) -> dict:
        with self.tx():
            v = self._version(version_id)
            self.require(actor, "kb_editor", v["country"])
            self._vstatus(version_id, PENDING_REVIEW, actor, submitted_by=actor)
            return self._version(version_id)

    def _version_makers(self, v: dict) -> list[str]:
        d = v["diff_summary"] or {}
        makers = [v["created_by"]] + [v["submitted_by"] or ""]
        if v["kind"] == "rollback":
            return makers  # restores facts approved before; their makers are not part of this change
        for fid in list(d.get("added", [])) + [c["to"] for c in d.get("changed", [])]:
            f = self.fact(fid)
            makers += f["makers"] + f["edited_by"] + f["confirmed_by"]
        makers += [r["by"] for r in self.db.execute("SELECT by FROM retirements WHERE version_id = ?",
                                                    (v["version_id"],))]
        return makers

    def approve_version(self, version_id: str, approver: str, reason: str = "") -> dict:
        """Four-eyes approval of a version under review: every pending fact in its set becomes APPROVED."""
        with self.tx():
            v = self._version(version_id)
            self.require(approver, "kb_approver", v["country"])
            if v["status"] != PENDING_REVIEW:
                raise KnowledgeError(f"{version_id} is {v['status']}, not {PENDING_REVIEW}")
            self.four_eyes(approver, self._version_makers(v), version_id)
            for fid in v["fact_ids"]:
                f = self.fact(fid)
                if f["country"] is None and self._owner(f["subject"]) != v["country"]:
                    raise FourEyesError(f"{fid}: shared CI owned by {self._owner(f['subject'])}; only its approver "
                                        f"may approve it")
                if f["status"] == PENDING_REVIEW:
                    self._approve_fact(f, approver)
                elif f["status"] != APPROVED:
                    raise KnowledgeError(f"fact {fid} is {f['status']}; it cannot be approved in {version_id}")
            self._vstatus(version_id, APPROVED, approver, reason or None, approved_by=approver)
            return self._version(version_id)

    def return_version(self, version_id: str, approver: str, comments: str) -> dict:
        """A-4: back to the maker (DRAFT), with the approver's comments."""
        if not norm_text(comments):
            raise KnowledgeError("a return needs comments")
        with self.tx():
            v = self._version(version_id)
            self.require(approver, "kb_approver", v["country"])
            self._vstatus(version_id, DRAFT, approver, comments)
            return self._version(version_id)

    def reject_version(self, version_id: str, approver: str, reason_code: str, reason: str) -> dict:
        if reason_code not in REJECT_CODES or not norm_text(reason):
            raise KnowledgeError(f"a rejection needs a reason code ({', '.join(REJECT_CODES)}) and a reason")
        with self.tx():
            v = self._version(version_id)
            self.require(approver, "kb_approver", v["country"])
            self._vstatus(version_id, REJECTED, approver, f"{reason_code}: {reason}")
            return self._version(version_id)

    def activate(self, version_id: str, actor: str) -> dict:
        """Atomic: the APPROVED version becomes ACTIVE and the previous one SUPERSEDED; the read cache is
        refreshed. The activator is an approver of the country and not the version's creator (AP-4)."""
        with self.tx():
            v = self._version(version_id)
            self.require(actor, "kb_approver", v["country"])
            if v["status"] != APPROVED:
                raise KnowledgeError(f"{version_id} is {v['status']}, not {APPROVED}")
            self.four_eyes(actor, [v["created_by"]] + ([self._version(v["rollback_of"])["created_by"]]
                                                       if v["rollback_of"] else []), f"activate {version_id}")
            old = self.active_version(v["country"])
            if old:
                self._vstatus(old["version_id"], SUPERSEDED, actor)
            self._vstatus(version_id, ACTIVE, actor, activated_at=self._now())
            self._cache.clear()  # consumers of a shared CI read the owner's version too
            return self._version(version_id)

    def propose_rollback(self, target_version_id: str, actor: str, reason: str) -> dict:
        """V-4: a rollback is a maker-checker change. A new DRAFT holding the target version's fact set; it is
        submitted, approved and activated like any version (the activator is neither its creator nor the
        target's creator). History is never erased."""
        if not norm_text(reason):
            raise KnowledgeError("a rollback needs a reason")
        with self.tx():
            t = self._version(target_version_id)
            self.require(actor, "kb_editor", t["country"])
            if t["status"] not in (SUPERSEDED, ACTIVE):
                raise KnowledgeError(f"{target_version_id} was never active; only an earlier active version can be "
                                     f"restored")
            if self.db.execute("SELECT 1 FROM kb_versions WHERE country = ? AND status IN (?, ?)",
                               (t["country"], DRAFT, PENDING_REVIEW)).fetchone():
                raise KnowledgeError(f"{t['country']} already has a draft or a version under review")
            parent = self.active_version(t["country"])
            n = self.db.execute("SELECT MAX(number) FROM kb_versions WHERE country = ?", (t["country"],)).fetchone()[0] + 1
            vid = f"KB-{t['country']}-v{n}"
            final = set(t["fact_ids"])
            pset = set(parent["fact_ids"]) if parent else set()
            diff = {"added": sorted(final - pset), "changed": [], "absent": [], "retired": sorted(pset - final),
                    "added_entities": [], "pending_clarification": [], "inferred_proposals": [],
                    "blocked_owner_unknown": [], "rollback_to": target_version_id}
            self.db.execute("INSERT INTO kb_versions (version_id, country, number, status, kind, parent_version, "
                            "rollback_of, diff_summary, created_by, created_at, reason) VALUES (?, ?, ?, ?, 'rollback', "
                            "?, ?, ?, ?, ?, ?)", (vid, t["country"], n, DRAFT, parent["version_id"] if parent else None,
                                                  target_version_id, j(diff), actor, self._now(), reason))
            self.db.executemany("INSERT INTO version_facts VALUES (?, ?)", [(vid, f) for f in sorted(final)])
            self.audit(actor, "kb_editor", t["country"], "rollback_proposed", [vid, target_version_id], reason=reason,
                       after={"facts": len(final)})
            return self._version(vid)

    def version_hash(self, version_id: str) -> str:
        return sha(self._version(version_id)["fact_ids"])[:12]
