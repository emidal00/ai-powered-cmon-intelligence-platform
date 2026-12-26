"""Quality checks, clarification questions and answers (kb-contract v2 2.4; business rules 2, 3 and 4).

Checks run after processing, after an answer and after a merge decision. Each finding is either listed (an orphan,
a shared component backed by evidence, missing information) or asked as a clarification when business rules
M-2 / Q-1..Q-6 say so:
- conflicts (attribute, single-valued relationship, relationship attributes such as a failover mode, ownership,
  identity, alias, and a document against an admin correction: C-1..C-4);
- a reference no document inventories and no alias candidate explains (M-2);
- a shared component with no owning country or no owner team (Owner 2026-12-25, M-2);
- a stated failover pair missing a value, or a redundancy whose roles are partly stated (M-2);
- the same identifier named in documents of different applications without evidence that it is shared.
Owner question types (business rules 3, KB-D8): QT-1 a database pair with no roles, QT-2 one identifier in
two countries' documents with no shared statement, QT-3 a CI an architecture document names that the supplied
inventory lacks (no inventory: one capability line, N-3), QT-4 a monitoring name with no identifier whose IP or name
matches a known CI, QT-5 the backend of a multi-country application; QC conflicts. Never asked (P-8): what another
document answers, a generic type against its specific type (ci vs vm), references to non-CI items.
Questions are specific (one entity, one attribute or relationship), cite every source, offer the candidate values
plus "other" and "unknown", are never asked twice for the same key, and are ordered shared/TIER1 first, then
conflicts, then unresolved references (Q-6).
"""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Any, Iterable

from cmon.kb.model.normalise import norm_id, norm_key, norm_text, proposal_score
from cmon.kb.model.schema import (ADMIN_PROVIDED, APPROVED, CONFLICTING, MULTI_VALUED_ATTRIBUTES, PENDING_REVIEW,
                                  REJECTED, REQUIRES_CLARIFICATION, SINGLE_VALUED_RELATIONSHIPS)
from cmon.kb.model import extract as X
from cmon.kb.model.extract import _personal
from cmon.kb.model.store import KnowledgeError, j, qin

NOT_USAGE = ("shared_by", "monitored_as", "located_in", "owned_by", "failover_of")
OPTIONS_TAIL = ["other", "unknown"]
# a generic type never conflicts with a more specific one (KB-D8: "ci" vs "vm"; "server" vs "vm")
GENERIC_TYPES = {"ci": None, "server": {"vm", "host", "cluster"}, "location": None}
BACKEND_TYPES = ("db_instance", "middleware", "storage")
# Q-6 groups: shared first, then conflicts, then the rest
GROUP = {"QT-2": 1, "QT-5": 1, "OWNER_UNKNOWN": 1, "SHARED_NO_OWNER_TEAM": 1, "QC": 2}


def _is_generic(value: str, others: set) -> bool:
    if value in GENERIC_TYPES and GENERIC_TYPES[value] is None:
        return bool(others - {value})
    return bool(GENERIC_TYPES.get(value)) and bool(others & GENERIC_TYPES[value])


def _countries(v: Any) -> list[str]:
    return sorted({x.strip().upper() for x in str(v or "").replace(",", ";").split(";") if x.strip()})


def single_valued(kind: str, predicate: str) -> bool:
    if kind == "attribute":
        return predicate not in MULTI_VALUED_ATTRIBUTES and predicate != "alias"
    if kind == "entity":
        return True
    return predicate in SINGLE_VALUED_RELATIONSHIPS


class QualityMixin:
    # --- helpers -------------------------------------------------------------------------------------------
    def _live(self, country: str) -> list[dict]:
        """Live facts (not rejected) of a country plus every shared-CI fact (country NULL)."""
        rows = self.db.execute(f"SELECT fact_id FROM facts WHERE (country = ? OR country IS NULL) AND status != ? "
                               f"ORDER BY fact_id", (country, REJECTED)).fetchall()
        return self.facts([r["fact_id"] for r in rows])

    def _series_of(self, f: dict) -> set:
        """(series_key, seq) per document provenance; ('admin', 0) for an admin item."""
        out = set()
        cc = f["country"] or self._owner(f["subject"])
        for p in f["provenance"]:
            if p["document_id"] is None:
                out.add(("admin", 0))
            else:
                d = self.document(p["document_id"], cc)
                out.add((d["series_key"], d["series_seq"]))
        return out

    def _current(self, facts: list[dict]) -> list[dict]:
        """C-3: within one document series only the latest version speaks; other documents stay as they are."""
        latest: dict[str, int] = {}
        srcs = {f["fact_id"]: self._series_of(f) for f in facts}
        for s in srcs.values():
            for k, q in s:
                latest[k] = max(latest.get(k, 0), q)
        return [f for f in facts if any(latest[k] == q for k, q in srcs[f["fact_id"]])]

    def _name(self, eid: str | None) -> str:
        if eid is None:
            return "?"
        e = self._entity(eid)
        return e["primary_id"]

    def _cite(self, f: dict) -> list[dict]:
        return [{"document": p.get("document") or p.get("ref") or "administrator",
                 "version": p.get("document_version"), "locator": {k: p[k] for k in ("sheet", "table", "row", "page",
                                                                                   "section") if k in p},
                 "text": p.get("text", ""), "value": f["value"] if f["kind"] != "relationship" else
                 self._name(f["object"])} for f_ in [f] for p in f_["provenance"]]

    @staticmethod
    def _shown(f: dict, name) -> Any:
        if f["kind"] == "relationship":
            return name(f["object"]) + (f" ({', '.join(f'{k}={v}' for k, v in sorted(f['attributes'].items()))})"
                                        if f["attributes"] else "")
        return f["value"]

    # --- the checks ----------------------------------------------------------------------------------------
    def run_checks(self, country: str) -> tuple[list[dict], list[dict]]:
        """``(questions, listed)``. Questions carry ``links`` (draft facts held for clarification)."""
        with self.reading():
            return self._run_checks(country)

    def _run_checks(self, country: str) -> tuple[list[dict], list[dict]]:
        facts = self._live(country)
        name = self._name
        questions: list[dict] = []
        listed: list[dict] = []
        answered = {r["key"] for r in self.db.execute("SELECT key FROM clarifications WHERE status != 'OPEN'")}
        corrected = {f["fact_id"] for f in facts for fl in f["review_flags"]
                     if fl.startswith("corrected_by:") or fl == "decided"}  # an answer or an edit already ruled
        live = [f for f in facts if f["fact_id"] not in corrected]
        by_sp = defaultdict(list)
        for f in live:
            if single_valued(f["kind"], f["predicate"]):
                by_sp[(f["kind"], f["subject"], f["predicate"])].append(f)
            if f["kind"] == "relationship":
                by_sp[("rel_attrs", f["subject"], f["predicate"], f["object"])].append(f)
        owner_attr = {f["subject"] for f in live if f["predicate"] == "owner_team"}
        owners = {}
        for f in live:
            if f["kind"] == "attribute" and f["predicate"] == "owning_country":
                owners.setdefault(f["subject"], set()).add(f["value"])
        crit = {f["subject"] for f in live if f["predicate"] == "criticality" and str(f["value"]).upper() == "TIER1"}
        users = defaultdict(set)  # entity -> subjects using it
        for f in live:
            if f["kind"] == "relationship" and f["predicate"] not in NOT_USAGE:
                users[f["object"]].add(f["subject"])

        def prio(eids: Iterable[str], base: int) -> int:
            eids = set(eids)
            hot = any(self._entity(e)["country"] is None for e in eids) or eids & crit or any(users[e] & crit
                                                                                          for e in eids)
            return 0 if hot else base

        # 1. conflicts (C-1..C-4)
        for key, fs in sorted(by_sp.items(), key=lambda kv: j(kv[0])):
            rel_attrs = key[0] == "rel_attrs"
            if rel_attrs:
                variants = {j(f["attributes"]) for f in fs}
                if len(variants) < 2:
                    continue
            if key[0] == "relationship" and key[2] == "owned_by" and key[1] in owner_attr:
                continue  # the owner_team attribute carries the same ownership; one question, not two
            if key[0] == "entity":
                vals = {str(f["value"]) for f in fs}
                fs = [f for f in fs if not _is_generic(str(f["value"]), vals)]
            admin = [f for f in fs if f["evidence_class"] == ADMIN_PROVIDED or f["protected"]]
            cur = self._current([f for f in fs if f not in admin]) + admin
            if key[0] == "entity" and key[2] == "is_a":  # a bare type ("ci", from a dependency list) agrees with
                specific = [f for f in cur if f["value"] != self._entity(key[1])["type"]]  # any subtype of it
                cur = specific or cur
            shown = lambda f: j(f["attributes"]) if rel_attrs else j(self._shown(f, name))  # noqa: E731
            if len({shown(f) for f in cur}) < 2:
                continue
            subj = key[1]
            pred = key[2]
            what = f"{name(subj)}: {pred}" + (f" {name(key[3])}" if rel_attrs else "")
            if admin:  # C-4: a document never overwrites an admin correction
                adm = {shown(f) for f in admin}
                for f in cur:
                    if f in admin or shown(f) in adm:
                        continue
                    k = f"CORRECTION_CONFLICT|{f['fact_id']}"
                    if k in answered:
                        continue
                    questions.append({
                        "key": k, "kind": "CORRECTION_CONFLICT", "about": [subj], "facts": [f["fact_id"]],
                        "links": [f["fact_id"]], "priority": prio([subj], 1),
                        "question": f"{what}: a document now says {self._shown(f, name)}, but an approved admin "
                                    f"correction says {', '.join(str(self._shown(a, name)) for a in admin)}. Keep the "
                                    f"correction or accept the document?",
                        "options": ["keep the correction", "accept the document"] + OPTIONS_TAIL,
                        "asked_reason": "QC (C-4): a document contradicts an admin correction",
                        "evidence": self._cite(f) + [c for a in admin for c in self._cite(a)]})
                continue
            k = "CONFLICT|" + "|".join(str(x) for x in key[1:])
            if k in answered:
                continue
            vals = sorted({str(self._shown(f, name)) if not rel_attrs else
                           ", ".join(f"{a}={b}" for a, b in sorted(f["attributes"].items())) for f in cur})
            kind = "OWNERSHIP_CONFLICT" if pred in ("owning_country", "owner_team", "owned_by") else \
                "IDENTITY_CONFLICT" if pred == "is_a" else "CONFLICT"
            questions.append({
                "key": k, "kind": kind, "about": [subj] + ([key[3]] if rel_attrs else []),
                "facts": [f["fact_id"] for f in cur], "links": [f["fact_id"] for f in cur if f["status"] != APPROVED],
                "priority": prio([subj], 1),
                "question": f"{what}: sources disagree ({' vs '.join(vals)}). Which is correct?",
                "options": vals + OPTIONS_TAIL,
                "asked_reason": "QC (C-2): different documents disagree; no automatic winner",
                "evidence": [c for f in cur for c in self._cite(f)]})

        # 2. alias with two targets in one scope
        for r in self.db.execute("SELECT alias_key, tool, COUNT(DISTINCT entity_id) n FROM aliases WHERE status != "
                                 "'REJECTED' AND (country = ? OR country IS NULL) GROUP BY alias_key, tool HAVING n > 1",
                                 (country,)).fetchall():
            targets = [x["entity_id"] for x in self.db.execute(
                "SELECT entity_id FROM aliases WHERE alias_key = ? AND tool IS ? AND status != 'REJECTED'",
                (r["alias_key"], r["tool"]))]
            k = f"ALIAS_CONFLICT|{r['tool'] or ''}|{r['alias_key']}"
            if k not in answered:
                questions.append({
                    "key": k, "kind": "ALIAS_CONFLICT", "about": sorted(targets), "facts": [], "links": [],
                    "priority": prio(targets, 1),
                    "question": f"Alias {r['alias_key']}" + (f" ({r['tool']})" if r["tool"] else "") +
                                f" points to {' and '.join(sorted(name(t) for t in targets))}. Which is it?",
                    "options": sorted(name(t) for t in targets) + OPTIONS_TAIL,
                    "asked_reason": "QC: an alias has two targets in the same scope", "evidence": []})

        # 3. shared CIs: owning country required (Owner 2026-12-25); owner team (M-2)
        shared = sorted({f["subject"] for f in live if self._entity(f["subject"])["country"] is None
                         and self._entity(f["subject"])["type"] != "location"})
        for eid in shared:
            using = sorted({self._entity(o)["primary_id"] for f in live if f["subject"] == eid
                            and f["predicate"] == "shared_by" for o in [f["object"]]})
            if not owners.get(eid):
                k = f"OWNER_UNKNOWN|{eid}"
                if k not in answered:
                    questions.append({
                        "key": k, "kind": "OWNER_UNKNOWN", "about": [eid], "facts": [], "links": [], "priority": 0,
                        "question": f"{name(eid)} is shared ({', '.join(using) or 'several countries'}) but no "
                                    f"document states its owning country. Which country owns it?",
                        "options": using + OPTIONS_TAIL,
                        "asked_reason": "a shared CI needs an owning country; its approval is blocked until then",
                        "evidence": [c for f in live if f["subject"] == eid for c in self._cite(f)]})

        # 4. QT-3: a CI a document names that the supplied inventory lacks (business rules 3, N-1, N-3)
        self._qt_checks(country, live, questions, listed, answered, prio)

        # 5. shared by evidence (R-6) -> listed; owner team missing on a shared component (M-2) -> asked
        for eid, subs in sorted(users.items()):
            apps = {s for s in subs if self._entity(s)["type"] == "application"}
            ccs = {self._entity(s)["country"] for s in subs} - {None}
            if len(apps) >= 2 or len(ccs) >= 2:
                listed.append({"kind": "SHARED", "about": [eid] + sorted(subs), "evidence_class": "DOCUMENTED",
                               "text": f"{name(eid)} is used directly by {', '.join(sorted(name(s) for s in subs))}"})
                has_team = any(f["subject"] == eid and f["predicate"] in ("owner_team", "owned_by") for f in live)
                k = f"SHARED_NO_OWNER_TEAM|{eid}"
                if not has_team and k not in answered:
                    questions.append({
                        "key": k, "kind": "SHARED_NO_OWNER_TEAM", "about": [eid], "facts": [], "links": [],
                        "priority": 0, "question": f"{name(eid)} is used by {', '.join(sorted(name(s) for s in subs))} "
                                                   f"but no document names its owner team. Which team owns it?",
                        "options": OPTIONS_TAIL, "asked_reason": "M-2: a shared component without an owner team",
                        "evidence": [c for f in live if f["kind"] == "relationship" and f["object"] == eid
                                     for c in self._cite(f)]})
                for f in live:  # reachable only through it: potentially shared (INFERRED, a proposal)
                    if f["kind"] == "relationship" and f["subject"] == eid and f["predicate"] not in NOT_USAGE \
                            and len(users[f["object"]]) < 2:
                        listed.append({"kind": "POTENTIALLY_SHARED", "about": [f["object"], eid],
                                       "evidence_class": "INFERRED",
                                       "text": f"{name(f['object'])} may be shared: reachable through {name(eid)}"})
        scopes = defaultdict(set)
        for f in live:
            for p in f["provenance"]:
                if p["document_id"]:
                    for a in self.document(p["document_id"])["applications"]:
                        scopes[f["subject"]].add(a)
        for eid, apps in sorted(scopes.items()):
            if len(apps) < 2 or len(users.get(eid, ())) >= 2 or self._entity(eid)["type"] == "application" \
                    or any(f["subject"] == eid and f["predicate"] == "shared" for f in live):
                continue
            k = f"SHARED_UNCLEAR|{eid}"
            if k not in answered:
                questions.append({
                    "key": k, "kind": "SHARED_UNCLEAR", "about": [eid], "facts": [], "links": [], "priority": 0,
                    "question": f"{name(eid)} appears in documents for {', '.join(sorted(apps))}. Is it one component "
                                f"shared by them?",
                    "options": ["shared by " + ", ".join(sorted(apps)), "not shared"] + OPTIONS_TAIL,
                    "asked_reason": "QT-2: the same identifier in documents of different applications, with no stated use",
                    "evidence": [c for f in live if f["subject"] == eid for c in self._cite(f)]})

        # 6. failover pairs and redundancy roles (M-2: only when a stated pair is missing a value)
        for f in live:
            if f["kind"] == "relationship" and f["predicate"] == "failover_of" and not f["attributes"].get("mode"):
                k = f"FAILOVER_MODE|{f['subject']}|{f['object']}"
                if k not in answered:
                    questions.append({
                        "key": k, "kind": "FAILOVER_MODE", "about": [f["subject"], f["object"]],
                        "facts": [f["fact_id"]], "links": [], "priority": prio([f["subject"]], 3),
                        "question": f"{name(f['subject'])} is a failover of {name(f['object'])}, but the mode is not "
                                    f"stated. Active/standby or active/active?",
                        "options": ["active_standby", "active_active"] + OPTIONS_TAIL,
                        "asked_reason": ("QT-1" if all(self._entity(e)["subtype"] == "db_instance"
                                                       for e in (f["subject"], f["object"])) else "M-2") +
                                        ": a stated failover pair is missing its mode", "evidence": self._cite(f)})
        role_of = {f["subject"]: f["value"] for f in live if f["predicate"] in ("role", "status", "ha_role")
                   and f["kind"] == "attribute"}
        by_parent = defaultdict(set)
        for f in live:
            if f["kind"] == "relationship" and f["predicate"] not in NOT_USAGE:
                o = self._entity(f["object"])
                if o["type"] == "ci":
                    by_parent[(f["subject"], f["predicate"], o["subtype"])].add(f["object"])
        for (sid, pred, st), objs in sorted(by_parent.items(), key=lambda kv: j(kv[0])):
            if len(objs) < 2:
                continue
            stated = [o for o in objs if o in role_of]
            if not stated:
                listed.append({"kind": "ROLES_NOT_STATED", "about": [sid] + sorted(objs),
                               "text": f"{name(sid)} {pred} {len(objs)} {st or 'CI'} components; roles not stated"})
                continue
            for o in sorted(objs - set(stated)):
                k = f"ROLE_UNKNOWN|{o}"
                if k not in answered:
                    questions.append({
                        "key": k, "kind": "ROLE_UNKNOWN", "about": [o, sid], "facts": [], "links": [],
                        "priority": prio([sid], 3),
                        "question": f"{name(sid)} {pred} {', '.join(sorted(name(x) for x in objs))}; "
                                    f"{', '.join(f'{name(x)} is {role_of[x]}' for x in sorted(stated))}. What is "
                                    f"{name(o)}'s role?",
                        "options": sorted({str(role_of[x]) for x in stated} | {"active", "standby"}) + OPTIONS_TAIL,
                        "asked_reason": "M-2: a redundancy pair with one role stated",
                        "evidence": [c for f in live if f["subject"] in stated and f["predicate"] in role_of.get(
                            f["subject"], ()) for c in self._cite(f)]})

        # 7. orphans (listed, M-2)
        linked = {x for f in live if f["kind"] == "relationship" for x in (f["subject"], f["object"])}
        for f in live:
            if f["kind"] == "entity" and f["subject"] not in linked and self._entity(f["subject"])["type"] in \
                    ("ci", "technical_service", "external_system"):
                listed.append({"kind": "ORPHAN", "about": [f["subject"]],
                               "text": f"{name(f['subject'])} is inventoried but linked to nothing"})
        for q in questions:  # Q-6: shared (QT-2, QT-5) first, then conflicts (QC), then the rest
            g = GROUP.get(q["asked_reason"].split(":")[0].split(" ")[0], GROUP.get(q["kind"], 3))
            q["priority"] = g * 10 + q["priority"]
        questions.sort(key=lambda q: (q["priority"], q["key"]))
        return questions, listed

    def _linked_countries(self, country: str) -> list[str]:
        """Other countries that hold an identifier this country also holds (their questions may change)."""
        return [r[0] for r in self.db.execute(
            "SELECT DISTINCT b.country FROM entities a JOIN entities b ON a.key = b.key AND a.type = b.type WHERE "
            "a.country = ? AND b.country IS NOT NULL AND b.country != ? AND a.type = 'ci' AND a.merged_into IS NULL "
            "AND b.merged_into IS NULL ORDER BY 1", (country, country))]

    def _docs_of(self, facts: Iterable[dict]) -> list[str]:
        return sorted({p.get("document") or "administrator" for f in facts for p in f["provenance"]})

    def _inventoried(self) -> dict[str, set]:
        """Identifier key -> countries whose supplied inventory types it (a documented table row with a specific
        CI type, not a generic flow-table endpoint)."""
        out: dict[str, set] = defaultdict(set)
        for r in self.db.execute(
                "SELECT e.key, e.country FROM facts f JOIN entities e ON e.entity_id = f.subject WHERE f.kind = "
                "'entity' AND f.method = 'TABLE_MAPPING' AND f.status != ? AND e.type = 'ci' AND f.value != '\"ci\"' "
                "AND e.merged_into IS NULL AND e.country IS NOT NULL", (REJECTED,)):
            out[r["key"]].add(r["country"])
        return out

    def _qt_checks(self, country: str, live: list[dict], questions: list, listed: list, answered: set, prio) -> None:
        """Owner question types QT-1..QT-5 and the conflicts they come with (business rules 3; KB-D8)."""
        name = self._name
        ent = self._entity
        inv = self._inventoried()
        has_inventory = any(country in ccs for ccs in inv.values())
        def ask(q: dict) -> None:
            if q["key"] not in answered and not any(x["key"] == q["key"] for x in questions):
                questions.append({"facts": [], "links": [], "evidence": [], "priority": 0, **q})
        by_subj: dict[str, list] = defaultdict(list)
        for f in live:
            by_subj[f["subject"]].append(f)
            if f["object"]:
                by_subj[f["object"]].append(f)
        def attr(eid: str, *preds: str) -> list[dict]:
            return [f for f in by_subj.get(eid, []) if f["subject"] == eid and f["kind"] == "attribute"
                    and f["predicate"] in preds]
        def roles(eid: str) -> set:
            return {str(f["value"]).casefold() for f in attr(eid, "role", "ha_role", "status")}
        shared_said = {f["subject"] for f in live if f["predicate"] in ("shared", "shared_by")}

        # QT-2 and the cross-country ownership conflict: one identifier in two countries' documents (R-6)
        multi = defaultdict(dict)
        for r in self.db.execute("SELECT e.entity_id, e.key, e.country FROM entities e WHERE e.type = 'ci' AND "
                                 "e.country IS NOT NULL AND e.merged_into IS NULL AND EXISTS (SELECT 1 FROM facts f "
                                 "WHERE (f.subject = e.entity_id OR f.object = e.entity_id) AND f.status != ?)",
                                 (REJECTED,)):
            multi[r["key"]][r["country"]] = r["entity_id"]
        for key, per in sorted(multi.items()):
            if len(per) < 2:
                continue
            host = min(inv.get(key) or per)
            if host != country or host not in per:
                continue
            eids = [per[host]] + [per[c] for c in sorted(per) if c != host]
            others = {c: self.facts([r["fact_id"] for r in self.db.execute(
                "SELECT fact_id FROM facts WHERE (subject = ? OR object = ?) AND status != ? ORDER BY fact_id",
                (e, e, REJECTED))]) for c, e in per.items()}
            if any(f["predicate"] in ("shared", "shared_by") and f["subject"] in eids for fs in others.values()
                   for f in fs):
                continue
            owner_facts = {c: [f for f in fs if f["subject"] == per[c] and f["predicate"] == "owner_team"
                               and not any(x.startswith("corrected_by:") or x == "decided" for x in f["review_flags"])]
                           for c, fs in others.items()}
            owning = sorted(c for c, fs in owner_facts.items() if fs)
            where = ", ".join(f"{c} ({'; '.join(self._docs_of(others[c]))})" for c in sorted(per))
            ask({"key": f"QT2|{key}", "kind": "SHARED_UNCLEAR", "about": eids, "priority": 0,
                 "question": f"{name(eids[0])} appears in documents of {where}. Is it shared infrastructure?",
                 "options": [f"shared, owned by {c}" for c in owning] + ["not shared", "unknown"],
                 "asked_reason": "QT-2: the same identifier in two countries' documents, with no shared statement",
                 "evidence": [c for fs in others.values() for f in fs if f["kind"] == "entity" for c in self._cite(f)]})
            vals = defaultdict(list)
            for c, fs in owner_facts.items():
                for f in fs:
                    vals[str(f["value"])].append(f)
            if len(vals) > 1:
                cur = [f for fs in vals.values() for f in fs]
                shown = " vs ".join(f"{v} ({'; '.join(self._docs_of(fs))})" for v, fs in sorted(vals.items()))
                ask({"key": f"CONFLICT|key:{key}|owner_team", "kind": "OWNERSHIP_CONFLICT", "about": eids,
                     "facts": [f["fact_id"] for f in cur], "links": [f["fact_id"] for f in cur if f["status"] != APPROVED],
                     "question": f"{name(eids[0])}: owner team: sources disagree ({shown}). Which is correct?",
                     "options": sorted(vals) + OPTIONS_TAIL,
                     "asked_reason": "QC (C-2): different documents disagree; no automatic winner",
                     "evidence": [c for f in cur for c in self._cite(f)]})

        # QT-3: a CI a document names that the country's supplied inventory lacks (N-3: no inventory, one line)
        cand = {r["entity_id"] for r in self.db.execute("SELECT entity_id FROM aliases WHERE status = 'PROPOSED'")}
        cand |= {x for r in self.db.execute("SELECT a, b FROM merge_proposals WHERE status = 'PROPOSED'")
                 for x in (r["a"], r["b"])}
        admin_said = {f["subject"] for f in live if f["evidence_class"] == ADMIN_PROVIDED}
        missing = []
        for eid in sorted(by_subj):
            e = ent(eid)
            if e["type"] != "ci" or e["country"] != country or country in inv.get(e["key"], ()) \
                    or inv.get(e["key"]) or eid in admin_said:
                continue
            refs = [f for f in by_subj[eid] if f["predicate"] not in NOT_USAGE or f["object"] != eid]
            if not refs:
                continue
            if eid in cand:
                listed.append({"kind": "UNRESOLVED_WITH_CANDIDATE", "about": [eid],
                               "text": f"{e['primary_id']} is not inventoried; an alias or merge candidate is pending"})
                continue
            missing.append((eid, e, refs))
        if missing and not has_inventory:
            listed.append({"kind": "CAPABILITY", "about": [], "text": f"{country}: no infrastructure inventory supplied; "
                           f"{len(missing)} component(s) named in documents are not checked against one"})
        elif missing:
            for eid, e, refs in missing:
                rel = next((f for f in refs if f["kind"] == "relationship" and f["object"] == eid), None)
                kind = next((str(f["value"]) for f in refs if f["kind"] == "entity" and f["subject"] == eid
                             and f["value"] not in ("ci", None)), None)
                user = name(rel["subject"]) if rel else None
                ask({"key": f"UNRESOLVED_REFERENCE|{eid}", "kind": "UNRESOLVED_REFERENCE",
                     "about": [eid] + ([rel["subject"]] if rel else []), "facts": [f["fact_id"] for f in refs],
                     "priority": prio([eid], 2),
                     "question": f"{'; '.join(self._docs_of(refs))} names {(kind.replace('_', ' ') + ' ') if kind else ''}"
                                 f"{e['primary_id']}, which is missing from the {country} inventory. Is it a component"
                                 f"{' of ' + user if user else ''}, and what is it?",
                     "options": [f"a component{' of ' + user if user else ''}", "not a component (reference is wrong)"]
                                + OPTIONS_TAIL,
                     "asked_reason": "QT-3: a document names a component missing from the supplied inventory",
                     "evidence": [c for f in refs for c in self._cite(f)]})

        # QT-5: the backend of an application that serves several countries, with nothing saying who uses it
        standby = {f["subject"] for f in live if f["predicate"] == "failover_of"
                   and f["attributes"].get("mode") == "active_standby"}
        for app in sorted({f["subject"] for f in live if f["predicate"] == "serves_countries"}):
            serves = sorted({c for f in attr(app, "serves_countries") for c in _countries(f["value"])})
            if len(serves) < 2 or ent(app)["type"] != "application":
                continue
            for f in live:
                if f["predicate"] != "part_of" or f["object"] != app:
                    continue
                b = f["subject"]
                if ent(b)["subtype"] not in BACKEND_TYPES or b in standby or b in shared_said:
                    continue
                ask({"key": f"QT5|{b}", "kind": "SHARED_UNCLEAR", "about": [b, app], "facts": [f["fact_id"]],
                     "question": f"I could not determine whether {name(b)}, a backend of {name(app)} (serves "
                                 f"{', '.join(serves)}), is shared across countries.",
                     "options": [f"shared, owned by {ent(app)['country']}", "not shared", "unknown"],
                     "asked_reason": "QT-5: a backend of a multi-country application; nothing states which "
                                     "countries use it",
                     "evidence": self._cite(f) + [c for x in attr(app, "serves_countries") for c in self._cite(x)]})

        # QC: a stated active/active pair against a member documented as standby
        for f in live:
            if f["predicate"] != "failover_of" or f["attributes"].get("mode") != "active_active":
                continue
            for m, other in ((f["subject"], f["object"]), (f["object"], f["subject"])):
                rf = [x for x in attr(m, "role", "ha_role", "status") if str(x["value"]).casefold() in
                      ("standby", "passive")]
                if not rf:
                    continue
                ask({"key": f"QC-FAILOVER|{m}", "kind": "FAILOVER_ROLE_CONFLICT", "about": [m, other],
                     "facts": [f["fact_id"]] + [x["fact_id"] for x in rf],
                     "links": [x["fact_id"] for x in [f] + rf if x["status"] != APPROVED], "priority": prio([m], 1),
                     "question": f"{name(m)}: {'; '.join(self._docs_of([f]))} says {name(f['object'])} and "
                                 f"{name(f['subject'])} run active/active, but {'; '.join(self._docs_of(rf))} says "
                                 f"{name(m)} is {rf[0]['value']}. Which is correct?",
                     "options": ["active_active", f"{name(m)} is {rf[0]['value']} (active_standby)"] + OPTIONS_TAIL,
                     "asked_reason": "QC (C-2): different documents disagree; no automatic winner",
                     "evidence": self._cite(f) + [c for x in rf for c in self._cite(x)]})

        # QC: one tool value mapped to two CMON severities
        sev = defaultdict(lambda: defaultdict(list))
        for f in live:
            if f["predicate"] == "severity_map" and isinstance(f["value"], dict):
                for k, v in f["value"].items():
                    sev[(f["subject"], k)][str(v)].append(f)
        for (tool, k), vals in sorted(sev.items()):
            if len(vals) < 2:
                continue
            cur = [f for fs in vals.values() for f in fs]
            shown = " vs ".join(f"{v} ({'; '.join(self._docs_of(fs))})" for v, fs in sorted(vals.items()))
            scope = sorted({c for f in cur for p in f["provenance"] if p.get("document_id")
                            for c in self.document(p["document_id"])["countries"]}) or [country]
            ask({"key": f"QC-SEV|{name(tool)}|{k}|{j(sorted(vals))}", "kind": "SEVERITY_CONFLICT", "about": [tool],
                 "priority": 1, "country": scope[0],  # one question for a dictionary shared by several countries
                 "facts": [f["fact_id"] for f in cur], "links": [f["fact_id"] for f in cur if f["status"] != APPROVED],
                 "question": f"{name(tool)} {k.upper()}: CMON severity: sources disagree ({shown}). Which is correct?",
                 "options": sorted(vals) + OPTIONS_TAIL,
                 "asked_reason": "QC (C-2): different documents disagree; no automatic winner",
                 "evidence": [c for f in cur for c in self._cite(f)]})

        # QC (ruling 2): one abbreviation given different meanings by the documents (case and spacing aside)
        glo = defaultdict(lambda: defaultdict(list))
        for f in live:
            if f["predicate"] == "glossary" and isinstance(f["value"], dict):
                for k, v in f["value"].items():
                    glo[(f["subject"], norm_text(k).casefold())][norm_text(v).casefold()].append(f)
        for (subj, term), vals in sorted(glo.items()):
            if len(vals) < 2:
                continue
            cur = sorted({f["fact_id"]: f for fs in vals.values() for f in fs}.values(), key=lambda f: f["fact_id"])
            shown_term = min(k for f in cur for k in f["value"] if norm_text(k).casefold() == term)
            meanings = {m: min(norm_text(v) for f in fs for k, v in f["value"].items()
                               if norm_text(k).casefold() == term) for m, fs in vals.items()}
            shown = " vs ".join(f"{meanings[m]} ({'; '.join(self._docs_of(fs))})" for m, fs in sorted(vals.items()))
            scope = sorted({c for f in cur for p in f["provenance"] if p.get("document_id")
                            for c in self.document(p["document_id"])["countries"]}) or [country]
            ask({"key": f"QC-GLOSS|{term}|{j(sorted(vals))}", "kind": "GLOSSARY_CONFLICT", "about": [subj],
                 "priority": 1, "country": scope[0],
                 "facts": [f["fact_id"] for f in cur], "links": [f["fact_id"] for f in cur if f["status"] != APPROVED],
                 "question": f"Glossary {shown_term}: sources give different meanings ({shown}). Which is correct?",
                 "options": [meanings[m] for m in sorted(vals)] + OPTIONS_TAIL,
                 "asked_reason": "QC (C-2, ruling 2): different documents disagree on an abbreviation; no automatic "
                                 "winner",
                 "evidence": [c for f in cur for c in self._cite(f)]})

        # QT-1: database servers grouped as a pair, no failover mode and no active/standby roles in any document
        groups = defaultdict(list)
        for f in live:
            if f["predicate"] == "redundancy_group":
                groups[str(f["value"])].append(f)
        for g, fs in sorted(groups.items()):
            members = sorted({f["subject"] for f in fs}, key=name)
            if len(members) < 2 or any(ent(m)["subtype"] != "db_instance" for m in members):
                continue
            if any(f["predicate"] == "failover_of" and f["attributes"].get("mode") and {f["subject"], f["object"]}
                   <= set(members) for f in live):
                continue
            if sorted(r for m in members for r in roles(m) & {"active", "standby", "passive"}) == ["active", "standby"]:
                continue  # N-1: the inventory states the roles
            a, b = name(members[0]), name(members[1])
            ask({"key": f"QT1|{g}", "kind": "ROLES_UNKNOWN_PAIR", "about": members, "facts": [f["fact_id"] for f in fs],
                 "priority": prio(members, 3),
                 "question": f"I identified two database servers ({', '.join(name(m) for m in members)}) but could "
                             f"not determine their active and standby roles.",
                 "options": [f"{a} active, {b} standby", f"{b} active, {a} standby", "active_active"] + OPTIONS_TAIL,
                 "asked_reason": "QT-1: a database pair with no failover mode or roles in any document",
                 "evidence": [c for f in fs for c in self._cite(f)]})

        # QT-4: a monitoring name with no identifier whose IP or name matches a known CI (R-4: never merged)
        cis = sorted({f["subject"] for f in live if f["kind"] == "entity" and ent(f["subject"])["type"] == "ci"})
        for c in self.db.execute("SELECT * FROM candidates WHERE country = ? AND status = 'PENDING_REVIEW' ORDER BY "
                                 "candidate_id", (country,)).fetchall():
            cl = json.loads(c["claims"])
            if not cl or "monitoring" not in cl[0]:
                continue
            m = cl[0]["monitoring"]
            res, ip = m.get("resource_id") or "", m.get("ip") or ""
            hits = []
            for e in cis:
                ipf = [f for f in attr(e, "ip_address") if ip and str(f["value"]) == ip]
                named = proposal_score(norm_id(res), ent(e)["key"]) is not None
                if ipf or named:
                    hits.append((e, ipf))
            if not hits:
                listed.append({"kind": "MONITORING_UNMAPPED", "about": [], "text": f"{m.get('tool')} name {res} "
                               f"matches no inventory item; held for review"})
                continue
            names = [name(e) for e, _ in hits]
            ask({"key": f"QT4|{m.get('tool')}|{norm_id(res)}", "kind": "SAME_COMPONENT", "about": [e for e, _ in hits],
                 "facts": [f["fact_id"] for _, fs in hits for f in fs], "priority": prio([e for e, _ in hits], 3),
                 "question": f"{m.get('tool')} reports {res}" + (f" (IP {ip})" if ip else "") + ", which no "
                             f"inventory identifier names; the inventory has {', '.join(names)}" +
                             (f" with the same IP {ip}" if any(fs for _, fs in hits) else " with a similar name") +
                             ". Are they the same component?",
                 "options": [f"same component as {n}" for n in names] + ["not the same", "unknown"],
                 "asked_reason": "QT-4: different names in the monitoring dictionary and the inventory, with "
                                 "corroborating attributes",
                 "evidence": [{"document": self.document(c["document_id"])["name"], "locator": json.loads(c["locator"]),
                               "text": c["text"], "value": res}] + [x for _, fs in hits for f in fs
                                                                    for x in self._cite(f)]})

    # --- clarifications ------------------------------------------------------------------------------------
    def refresh_checks(self, country: str, *, actor: str = "system") -> list[dict]:
        with self.tx():
            questions, listed = self.run_checks(country)
            keys = set()
            for q in questions:
                keys.add(q["key"])
                self._open_question(q, country, actor)
            for c in self.db.execute("SELECT q_id, key FROM clarifications WHERE status = 'OPEN' AND (country = ? OR "
                                     "country IS NULL)", (country,)).fetchall():
                if c["key"] not in keys and not c["key"].startswith(("RAISED|", "MAPPING|", "ABSENT|", "REFINVALID|", "INVALID|",
                                                                                "REFNOTACCEPTED|")):
                    self.db.execute("UPDATE clarifications SET status = 'RESOLVED_BY_DOCUMENTS' WHERE q_id = ?",
                                    (c["q_id"],))
                    self.audit(actor, None, country, "clarification_resolved_by_documents", [c["q_id"]])
                    self._release(c["q_id"], actor)
            self._listed = {**getattr(self, "_listed", {}), country: listed}
            self.db.execute("INSERT OR REPLACE INTO listed_findings VALUES (?, ?, ?)", (country, j(listed), self._now()))
            return self.clarifications(country)

    def listed(self, country: str) -> list[dict]:
        """Findings that are listed, not asked (orphans, shared by evidence, roles not stated, ...)."""
        if country not in getattr(self, "_listed", {}):  # recorded by the last check run (KB-D4: not recomputed)
            row = self.db.execute("SELECT listed FROM listed_findings WHERE country = ?", (country,)).fetchone()
            self._listed = {**getattr(self, "_listed", {}),
                            country: json.loads(row["listed"]) if row else self.run_checks(country)[1]}
        return self._listed[country] + self.active_missing(country)

    def _open_question(self, q: dict, country: str, actor: str) -> int:
        row = self.db.execute("SELECT q_id, status FROM clarifications WHERE key = ?", (q["key"],)).fetchone()
        cc = q.get("country") or (country if all(self._entity(e)["country"] is not None for e in q["about"]) else
                                  self._owner(q["about"][0]) or None)
        if row is None:
            qid = self.db.execute(
                "INSERT INTO clarifications (key, kind, country, about, question, options, asked_reason, evidence, "
                "priority, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)",
                (q["key"], q["kind"], cc, j({"entity_ids": q["about"], "fact_ids": q["facts"]}), q["question"],
                 j(q["options"]), q["asked_reason"], j(q["evidence"]), q["priority"], self._now())).lastrowid
            self.audit(actor, None, cc, "clarification_opened", [qid], after={"question": q["question"]})
        else:
            qid = row["q_id"]
            if row["status"] != "OPEN":
                return qid
            # an open question shows the current wording and evidence (names and documents as they are now), so
            # its text does not depend on the order documents arrived in (AA-3); its key and options stay
            self.db.execute("UPDATE clarifications SET question = ?, evidence = ? WHERE q_id = ? AND (question != ? "
                            "OR evidence != ?)", (q["question"], j(q["evidence"]), qid, q["question"], j(q["evidence"])))
        for fid in q["links"]:
            f = self.fact(fid)
            if f["status"] == PENDING_REVIEW:
                base = [x for x in f["review_flags"] if x.startswith("base:")]
                flags = sorted(set(f["review_flags"]) | {f"q:{qid}"} | ({f"base:{f['evidence_class']}"}
                                                                       if not base else set()))
                self._set_fact(fid, actor, f"clarification Q-{qid}", status=REQUIRES_CLARIFICATION,
                               evidence_class=CONFLICTING if q["kind"].endswith("CONFLICT") else f["evidence_class"],
                               review_flags=j(flags))
            elif f["status"] == APPROVED and q["kind"].endswith("CONFLICT"):
                self._set_fact(fid, actor, f"clarification Q-{qid}",
                               review_flags=j(sorted(set(f["review_flags"]) | {"under_conflict", f"q:{qid}"})))
        return qid

    def _owner(self, eid: str) -> str | None:
        vals = {r["value"] for r in self.db.execute("SELECT value FROM facts WHERE subject = ? AND predicate = "
                                                    "'owning_country' AND status != ?", (eid, REJECTED))}
        return json.loads(next(iter(vals))) if len(vals) == 1 else None

    def _release(self, qid: int, actor: str, keep: Iterable[str] = ()) -> None:
        """Facts held for this question go back to review with their own evidence class, unless still held by
        another open question or listed in ``keep`` (they stay CONFLICTING)."""
        keep = set(keep)
        tag = f"q:{qid}"
        for r in self.db.execute("SELECT fact_id FROM facts WHERE review_flags LIKE ?", (f'%"{tag}"%',)).fetchall():
            f = self.fact(r["fact_id"])
            flags = [x for x in f["review_flags"] if x != tag]
            others = [x for x in flags if x.startswith("q:") and self.db.execute(
                "SELECT 1 FROM clarifications WHERE q_id = ? AND status = 'OPEN'", (int(x[2:]),)).fetchone()]
            if f["fact_id"] in keep or others:
                if f["fact_id"] in keep:
                    flags = sorted(set(flags) | {"decided"})
                self._set_fact(f["fact_id"], actor, f"clarification Q-{qid} closed", review_flags=j(flags))
                continue
            base = next((x[5:] for x in flags if x.startswith("base:")), f["evidence_class"])
            flags = [x for x in flags if not x.startswith("base:") and x != "under_conflict"]
            cols: dict[str, Any] = {"review_flags": j(flags), "evidence_class": base}
            if f["status"] == REQUIRES_CLARIFICATION:
                cols["status"] = PENDING_REVIEW
            self._set_fact(f["fact_id"], actor, f"clarification Q-{qid} closed", **cols)

    def clarifications(self, country: str | None = None, status: str = "OPEN") -> list[dict]:
        q, args = "SELECT * FROM clarifications WHERE status = ?", [status]
        if country:
            q, args = q + " AND (country = ? OR country IS NULL)", args + [country]
        rows = [{**dict(r), "about": json.loads(r["about"]), "options": json.loads(r["options"]),
                 "evidence": json.loads(r["evidence"]), "answer": json.loads(r["answer"]) if r["answer"] else None}
                for r in self.db.execute(q + " ORDER BY priority, q_id", args)]
        return rows

    def raise_clarification(self, actor: str, country: str, about: list[str], question: str) -> int:
        """``POST /clarifications`` (Lara ruling 3). A user of a consuming country cannot edit a shared item:
        they raise a question, which is routed to the owning country and audited. Viewers and editors of the
        user's country may raise one about their own country's items or a shared item."""
        country = country.upper()
        self.require(actor, ("kb_viewer", "kb_editor", "kb_validator", "kb_approver"), country)
        question = norm_text(question)
        if not question:
            raise KnowledgeError("a question is required")
        if not about:
            raise KnowledgeError("about: at least one entity_id")
        if _personal(question):
            raise KnowledgeError("the question looks like personal data ('@' or 6+ digits)")
        with self.tx():
            for e in about:
                ent = self._entity(e)
                if ent["country"] not in (None, country):
                    raise KnowledgeError(f"{ent['primary_id']} belongs to {ent['country']}, not {country}")
            shared = [e for e in about if self._entity(e)["country"] is None]
            owner = next((self._owner(e) for e in shared), None)
            route = owner or country
            qid = self.db.execute(
                "INSERT INTO clarifications (key, kind, country, about, question, options, asked_reason, evidence, "
                "priority, status, created_at) VALUES (?, 'RAISED', ?, ?, ?, ?, ?, '[]', ?, 'OPEN', ?)",
                (f"RAISED|{actor}|{self._now()}|{question}", route, j({"entity_ids": about, "fact_ids": []}),
                 question, j(OPTIONS_TAIL), f"raised by {actor} ({country})" + (f"; routed to the owning country "
                                                                               f"{route}" if shared else ""),
                 0 if shared else 1, self._now())).lastrowid
            self.audit(actor, None, country, "clarification_raised", [qid] + list(about),
                       after={"question": question, "routed_to": route, "raised_from": country})
            return qid

    def answer(self, q_id: int, actor: str, choice: str, *, value: Any = None, facts: Iterable[dict] = (),
               note: str = "") -> dict:
        """Answer a question. ``choice`` is one of its options; "other" needs ``value`` (or ``facts``); "unknown"
        records the answer and adds nothing (the items stay CONFLICTING / UNKNOWN). Every value given becomes an
        ADMIN_PROVIDED fact (method CLARIFICATION, provenance "clarification Q-n", protected), PENDING_REVIEW until
        a different person approves it. ``facts``: extra ``{subject, predicate, value | object}`` the answer
        states."""
        with self.tx():
            c = self.db.execute("SELECT * FROM clarifications WHERE q_id = ?", (q_id,)).fetchone()
            if c is None or c["status"] != "OPEN":
                raise KnowledgeError(f"clarification Q-{q_id} is not open")
            about = json.loads(c["about"])
            if c["kind"] in ("MAPPING_UNCERTAIN", "ABSENT_FROM_NEW_VERSION", "REFERENCE_NOT_ACCEPTED", "INVALID_VALUE"):
                return self._answer_admin_item(c, about, actor, choice, value)
            subj = about["entity_ids"][0]
            if self._entity(subj)["country"] is None:  # shared CI: only the owning country answers
                owner = self._owner(subj)
                if owner is None and c["kind"] != "OWNER_UNKNOWN":
                    raise KnowledgeError(f"{self._name(subj)} has no owning country; answer the ownership question first")
                self.require(actor, "kb_editor", owner or (value if c["kind"] == "OWNER_UNKNOWN" else None))
            else:
                self.require(actor, "kb_editor", c["country"])
            options = json.loads(c["options"])
            if choice not in options:
                raise KnowledgeError(f"choose one of {options}")
            prov = {"document_id": None, "locator": {}, "text": c["question"][:500], "method": "CLARIFICATION",
                    "ref": f"clarification Q-{q_id}"}
            made: list[str] = []
            kind = c["kind"]
            keep: list[str] = []
            if choice == "other" and value is None and not facts:
                raise KnowledgeError("'other' needs a value")
            if choice != "unknown":
                made += self._answer_facts(kind, about, choice, value, actor, prov, keep)
            for f in facts:
                made.append(self._admin(f["subject"], f["predicate"], f.get("value"), f.get("object"), actor, prov,
                                        note or c["question"], method="CLARIFICATION"))
            if choice == "unknown":
                keep += about["fact_ids"]
            ans = {"choice": choice, "value": value, "facts": made, "note": note}
            self.db.execute("UPDATE clarifications SET status = 'ANSWERED', answer = ?, answered_by = ?, answered_at = ? "
                            "WHERE q_id = ?", (j(ans), actor, self._now(), q_id))
            self.audit(actor, "kb_editor", c["country"], "clarification_answered", [q_id] + made, after=ans)
            self._release(q_id, actor, keep)
            country = c["country"] or self._owner(subj) or ""
            self.refresh_checks(country, actor=actor)
            # SD-13a rule 5: an administrator's answer is approved and activated at once, in a new version
            ans["version"] = self.after_answer(self._owner(subj) or c["country"] if self._entity(subj)["country"] is None
                                               else c["country"], actor, [])
            return ans

    def _answer_admin_item(self, c: Any, about: dict, actor: str, choice: str, value: Any = None) -> dict:
        """A mapping question, a "not in the new version: keep or retire?" question (SD-13a, V-2) or an invalid
        cell value (KB-D3). A corrected dependency type becomes the ADMIN_PROVIDED relationship it names."""
        self.require(actor, "kb_editor", c["country"])
        options = json.loads(c["options"])
        if choice not in options:
            raise KnowledgeError(f"choose one of {options}")
        docs: list[str] = []
        made: list[str] = []
        if c["kind"] == "INVALID_VALUE" and choice == "other":
            ev = json.loads(c["evidence"])[0]
            cell = ev.get("cell") or {}
            from cmon.reference import DEPENDENCY_TYPES
            t = norm_key(str(value or ""))
            if cell.get("targets"):
                if t not in DEPENDENCY_TYPES:
                    raise KnowledgeError(f"a dependency type is one of {', '.join(DEPENDENCY_TYPES)}")
                prov = {"document_id": None, "locator": {}, "text": c["question"][:500], "method": "CLARIFICATION",
                        "ref": f"clarification Q-{c['q_id']}"}
                src = self._resolve(X.Ref("ci", cell["source"], loose=True), c["country"], shared=False, actor=actor,
                                    create=False)
                for tgt in cell["targets"]:
                    dst = self._resolve(X.Ref("ci", tgt, loose=True), c["country"], shared=False, actor=actor,
                                        create=False)
                    if isinstance(src, tuple) and isinstance(dst, tuple):
                        made.append(self._admin(src[0], t, None, dst[0], actor, prov, f"answer: {t}"))
            elif value in (None, ""):
                raise KnowledgeError("'other' needs a value")
        if c["kind"] == "MAPPING_UNCERTAIN":
            docs = self._answer_mapping(c, choice, actor)
        elif choice == "retire":
            live = [f for f in about["fact_ids"] if f in (self.active_version(c["country"]) or {}).get("fact_ids", [])]
            if live:
                self.request_retirement(live, actor, f"not in the new document version (Q-{c['q_id']})")
        ans = {"choice": choice, "value": value, "facts": made, "note": ""}
        self.db.execute("UPDATE clarifications SET status = 'ANSWERED', answer = ?, answered_by = ?, answered_at = ? "
                        "WHERE q_id = ?", (j(ans), actor, self._now(), c["q_id"]))
        self.audit(actor, "kb_editor", c["country"], "clarification_answered", [c["q_id"]] + made, after=ans)
        ans["version"] = self.after_answer(c["country"], actor, docs)
        return ans

    def _answer_facts(self, kind: str, about: dict, choice: str, value: Any, actor: str, prov: dict,
                      keep: list) -> list[str]:
        subj = about["entity_ids"][0]
        held = [self.fact(f) for f in about["fact_ids"]]
        if kind in ("CONFLICT", "OWNERSHIP_CONFLICT", "IDENTITY_CONFLICT"):
            f0 = held[0]
            if choice == "other":
                chosen = value
            else:
                chosen = choice
            winners = [f for f in held if str(self._shown(f, self._name)) == str(chosen)
                       or ", ".join(f"{a}={b}" for a, b in sorted(f["attributes"].items())) == str(chosen)]
            keep += [f["fact_id"] for f in held if f not in winners]  # losers stay CONFLICTING, never deleted
            if f0["kind"] == "relationship" and winners:
                w = winners[0]
                return [self._admin(w["subject"], w["predicate"], None, w["object"], actor, prov, f"answer: {choice}",
                                    attributes=w["attributes"])]
            return [self._admin(subj, f0["predicate"], winners[0]["value"] if winners else chosen, None, actor, prov,
                                f"answer: {choice}", kind=f0["kind"])]
        if kind == "CORRECTION_CONFLICT":
            if choice == "accept the document":
                f = held[0]
                for c in self.db.execute("SELECT * FROM corrections WHERE subject = ? AND field = ? AND status = "
                                         "'ACTIVE'", (f["subject"], f["predicate"])).fetchall():
                    self.db.execute("UPDATE corrections SET status = 'WITHDRAWN' WHERE correction_id = ?",
                                    (c["correction_id"],))
                    self._set_fact(c["fact_id"], actor, "correction withdrawn: document accepted", protected=0)
                return [self._admin(f["subject"], f["predicate"], f["value"], f["object"], actor, prov,
                                    "answer: accept the document", kind=f["kind"], attributes=f["attributes"])]
            keep += about["fact_ids"]
            return []
        if kind == "OWNER_UNKNOWN":
            return [self._admin(subj, "owning_country", (value or choice).upper(), None, actor, prov,
                                "answer: owning country")]
        if kind == "SHARED_NO_OWNER_TEAM":
            return [self._admin(subj, "owner_team", value, None, actor, prov, "answer: owner team")] if value else []
        if kind == "FAILOVER_MODE":
            f = held[0]
            return [self._admin(f["subject"], "failover_of", None, f["object"], actor, prov, "answer: failover mode",
                                attributes={**f["attributes"], "mode": value or choice})]
        if kind == "ROLE_UNKNOWN":
            return [self._admin(subj, "role", value or choice, None, actor, prov, "answer: role")]
        if kind == "SHARED_UNCLEAR":  # QT-2 / QT-5: "shared, owned by <CC>" also records the owning country
            out = [self._admin(subj, "shared", choice != "not shared", None, actor, prov, f"answer: {choice}")]
            if choice.startswith("shared, owned by "):
                out.append(self._admin(subj, "owning_country", choice.rsplit(" ", 1)[1].upper(), None, actor, prov,
                                       f"answer: {choice}"))
            return out
        if kind == "FAILOVER_ROLE_CONFLICT":  # the stated pair's mode as answered; the other source stays kept
            pair = next(f for f in held if f["predicate"] == "failover_of")
            keep += [f["fact_id"] for f in held]
            mode = "active_active" if choice == "active_active" else "active_standby" if choice != "other" else value
            return [self._admin(pair["subject"], "failover_of", None, pair["object"], actor, prov,
                                f"answer: {choice}", attributes={**pair["attributes"], "mode": mode})]
        if kind == "SEVERITY_CONFLICT":
            chosen = str(value if choice == "other" else choice).upper()
            keys = {k for f in held for k in (f["value"] or {})}
            keep += [f["fact_id"] for f in held if str(next(iter(f["value"].values()))).upper() != chosen]
            return [self._admin(subj, "severity_map", {k: chosen}, None, actor, prov, f"answer: {choice}")
                    for k in sorted(keys)]
        if kind == "GLOSSARY_CONFLICT":  # ruling 2: the chosen meaning; the other sources stay CONFLICTING
            chosen = norm_text(value if choice == "other" else choice)
            terms = sorted({k for f in held for k in (f["value"] or {})})
            keep += [f["fact_id"] for f in held if any(norm_text(v).casefold() != chosen.casefold()
                                                       for v in (f["value"] or {}).values())]
            return [self._admin(subj, "glossary", {min(terms): chosen}, None, actor, prov, f"answer: {choice}")]
        if kind == "ROLES_UNKNOWN_PAIR":  # QT-1
            a, b = about["entity_ids"][:2]
            if choice == "active_active":
                return [self._admin(b, "failover_of", None, a, actor, prov, "answer: active_active",
                                    attributes={"mode": "active_active"})]
            if choice.endswith(" standby") and " active, " in choice:
                act, stb = choice[:-len(" standby")].split(" active, ")
                ids = {self._name(e): e for e in (a, b)}
                return [self._admin(ids[stb], "failover_of", None, ids[act], actor, prov, f"answer: {choice}",
                                    attributes={"mode": "active_standby"}),
                        self._admin(ids[act], "role", "active", None, actor, prov, f"answer: {choice}"),
                        self._admin(ids[stb], "role", "standby", None, actor, prov, f"answer: {choice}")]
            return [self._admin(a, "answer", value or choice, None, actor, prov, f"answer: {choice}")]
        if kind == "SAME_COMPONENT":  # QT-4: "same" adds the tool's name as an alias proposal; never a merge
            key = None
            for c in self.db.execute("SELECT * FROM candidates WHERE status = 'PENDING_REVIEW'").fetchall():
                cl = json.loads(c["claims"])
                if cl and "monitoring" in cl[0] and prov["text"].find(cl[0]["monitoring"]["resource_id"]) >= 0:
                    key = (c, cl[0]["monitoring"])
                    break
            if key is None:
                return []
            c, m = key
            self.db.execute("UPDATE candidates SET status = ?, decided_by = ?, decided_at = ? WHERE candidate_id = ?",
                            ("RESOLVED", actor, self._now(), c["candidate_id"]))
            if not choice.startswith("same component as "):
                return []
            target = next(e for e in about["entity_ids"] if self._name(e) == choice[len("same component as "):])
            tool = self._resolve(X.Ref("monitoring_tool", m["tool"]), self._entity(target)["country"], shared=False,
                                 actor=actor)[0]
            return [self._admin(tool, "monitored_as", None, target, actor, prov, f"answer: {choice}",
                                attributes={"resource_id": m["resource_id"]})]
        if kind == "UNRESOLVED_REFERENCE":
            if choice.startswith("not a component"):
                for f in held:  # the reference is wrong: the draft item is rejected, with this answer as reason
                    if f["status"] in (PENDING_REVIEW, REQUIRES_CLARIFICATION):
                        self._set_fact(f["fact_id"], actor, "clarification: reference is wrong", status=REJECTED,
                                       reject_code="incorrect", reason=prov["ref"])
                return []
            ent = self._entity(subj)
            return [self._admin(subj, "is_a", value or ent["subtype"] or ent["type"], None, actor, prov,
                                f"answer: {choice}", kind="entity")]
        if kind == "REFERENCE_VALUE_INVALID" and choice.startswith("set ") and value not in (None, ""):
            return [self._admin(subj, choice[4:], value, None, actor, prov, f"answer: {choice}")]
        if kind == "REFERENCE_VALUE_INVALID" and choice.startswith("use ") and "=" in choice:
            k, v = choice[4:].split("=", 1)
            return [self._admin(subj, k, v, None, actor, prov, f"answer: {choice}")]
        return [self._admin(subj, "answer", value or choice, None, actor, prov, f"answer: {choice}")]

    def _admin(self, subject: str, predicate: str, value: Any, obj: str | None, actor: str, prov: dict, reason: str,
               *, kind: str | None = None, attributes: dict | None = None, method: str = "CLARIFICATION") -> str:
        kind = kind or ("relationship" if obj else "attribute")
        # contract 10 R-3: admin provenance is {source: admin, actor, reason, ts}
        prov = {**prov, "locator": {"source": "admin", "actor": actor, "reason": reason[:500], "ts": self._now(),
                                    **({"ref": prov["ref"]} if prov.get("ref") else {})}}
        fid = self.put_fact(kind, subject, norm_key(predicate), obj, value, attributes or {}, ADMIN_PROVIDED, method,
                            [actor], prov, confidence="HIGH", protected=True)
        self.db.execute("INSERT INTO corrections (match_key, subject, field, value, object, fact_id, by, reason, at, "
                        "status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE')",
                        (f"{subject}|{norm_key(predicate)}", subject, norm_key(predicate),
                         j(value) if value is not None else None, obj, fid, actor, reason, self._now()))
        return fid
