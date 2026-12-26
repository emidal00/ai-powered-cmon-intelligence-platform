"""The single read interface operational code uses (kb-contract v2 section 4): ``ActiveKB``.

Only facts that are APPROVED, in the country's ACTIVE version and of class DOCUMENTED, APPROVED_ALIAS or
ADMIN_PROVIDED are visible. INFERRED, CONFLICTING, UNKNOWN, pending and rejected facts never are. A shared CI
(``country: null``) is visible to a consuming country through that country's own approved facts about it, with
the CI's facts read from the owning country's active version (read-only for the consumer).
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime
from typing import Any

from cmon.kb.model.normalise import norm_id
from cmon.kb.model.schema import ACTIVE_CLASSES, ADMIN_PROVIDED, APPROVED, DOCUMENTED

_APP_ID = re.compile(r"^APP-[A-Z]{2}-[A-Z0-9-]{1,40}$")
_DC_ID = re.compile(r"^[A-Z]{2}-[A-Z0-9-]{1,20}$")
_ONCALL = re.compile(r"^oncall-[a-z0-9-]{2,60}$")
CATEGORY_OF = {"server": "server", "vm": "server", "host": "server", "cluster": "server",
               "container_platform": "server", "virtualization": "server", "db_instance": "database",
               "middleware": "middleware", "network_device": "network", "load_balancer": "network",
               "storage": "storage"}
# Ruling 1 (SD-13a follow-up): a value the catalogue-file format requires but that is not identity. When the KB does
# not document it the application is still compiled, the value marked "not documented in KB" and listed as
# Missing information (informational, never a blocking question). Identity (the identifier, and the country, which
# is the version's own) is never missing for a compiled application. customer_facing included (coordinator
# addition to ruling 1): customer impact stays UNKNOWN, because no evidence field is ever invented. A missing name
# is shown as the KB identifier.
INFORMATIONAL_FIELDS = ("name", "criticality", "customer_facing", "owner_team", "oncall_ref")
NOT_DOCUMENTED = "not documented in KB"
_APP_FIELD = re.compile(r"^applications\[\d+\]\.(criticality|customer_facing|owner_team|oncall_ref)$")


class Undocumented(str):
    """A required catalogue value the KB does not document: falsy for the owner, on-call and customer-facing fields
    (the engines already report a missing contact; customer impact stays UNKNOWN without an evidence field),
    ``UNKNOWN`` for criticality (never ranked). Only the KB compile path
    (``compose_reference``) accepts it; a file's plain null or empty value is refused exactly as before."""
    __slots__ = ()

    def __new__(cls, field: str) -> "Undocumented":
        return super().__new__(cls, "UNKNOWN" if field == "criticality" else "")

    def __copy__(self) -> "Undocumented":
        return self

    def __deepcopy__(self, memo: dict) -> "Undocumented":
        return self


USAGE = ("depends_on", "calls", "stores_in", "hosted_on", "runs_on", "uses_storage", "routes_via",
         "load_balanced_by", "publishes_to", "consumes_from", "authenticates_via", "communicates_with", "part_of")


class ActiveKB:
    def __init__(self, store: Any, country: str) -> None:
        self.store, self.country = store, country
        v = store.active_version(country)
        if v is None:
            raise LookupError(f"no ACTIVE version for {country}")
        self._v = v
        self.version = f"{v['version_id']} (sha:{store.version_hash(v['version_id'])})"
        own = store.facts(v["fact_ids"])
        facts = {f["fact_id"]: f for f in own if self._visible(f)}
        ids = sorted({e for f in facts.values() for e in (f["subject"], f["object"]) if e})
        shared = {r[0] for r in store.db.execute(
            "SELECT entity_id FROM entities WHERE country IS NULL AND type != 'location' AND entity_id IN "
            "(SELECT value FROM json_each(?))", (json.dumps(ids),))}
        by_owner: dict[str, set] = defaultdict(set)
        for eid in sorted(shared):
            owner = store._owner(eid)
            if owner:
                by_owner[owner].add(eid)
        for owner, eids in sorted(by_owner.items()):  # each owner's version is read once (KB-D4)
            ov = store.active_version(owner)
            if ov is None:
                continue
            mine = [r[0] for r in store.db.execute(
                "SELECT fact_id FROM facts WHERE fact_id IN (SELECT value FROM json_each(?)) AND subject IN "
                "(SELECT value FROM json_each(?)) ORDER BY fact_id", (json.dumps(ov["fact_ids"]),
                                                                       json.dumps(sorted(eids))))]
            for f in store.facts(mine):
                if self._visible(f):
                    facts[f["fact_id"]] = f
        self._facts = facts
        self._by_subject: dict[str, list[dict]] = defaultdict(list)
        self._by_object: dict[str, list[dict]] = defaultdict(list)
        for f in sorted(facts.values(), key=lambda f: f["fact_id"]):
            self._by_subject[f["subject"]].append(f)
            if f["object"]:
                self._by_object[f["object"]].append(f)
        self._ref = None
        self.reference_exclusions: list[dict] = []  # not compiled: asked (identity or customer_facing)
        self.reference_uncertain: list[dict] = []  # compiled without a stated but unusable value: asked
        self.reference_missing: list[dict] = []  # compiled, value not documented in KB: listed (informational)
        # KB application identifier -> the catalogue ID it is analysed under (equal when it already fits
        # APP-<CC>-...; derived by rule otherwise, never left out for its format)
        self.identifier_map: dict[str, str] = {}

    @staticmethod
    def _visible(f: dict) -> bool:
        return f["status"] == APPROVED and f["evidence_class"] in ACTIVE_CLASSES

    @staticmethod
    def confidence(f: dict) -> tuple[str, str]:
        """Business rules 4: a level and its stated basis, never a percentage."""
        docs = sorted({p["document"] for p in f["provenance"] if p.get("document_id")})
        where = "; ".join(f"{p['document']} " + ", ".join(f"{k} {p[k]}" for k in ("sheet", "table", "row", "page",
                                                                                     "section") if k in p)
                          for p in f["provenance"] if p.get("document_id"))
        if f["evidence_class"] == ADMIN_PROVIDED:
            return "HIGH", "ADMIN_PROVIDED"
        if len(docs) >= 2:
            return "HIGH", f"stated in {where}"
        return "MEDIUM", f"stated in {where}" if where else "one source"

    def facts(self) -> list[dict]:
        return [self._facts[k] for k in sorted(self._facts)]

    def entity(self, entity_id: str) -> dict | None:
        fs = self._by_subject.get(entity_id)
        if not fs and entity_id not in self._by_object:
            return None
        e = self.store._entity(entity_id, copy=False)
        attrs: dict[str, Any] = {}
        for f in fs or []:
            if f["kind"] == "attribute":
                if f["predicate"] in ("monitored_by", "ip_address"):
                    attrs.setdefault(f["predicate"], []).append(f["value"])
                else:
                    attrs[f["predicate"]] = f["value"]
        cls = sorted({f["evidence_class"] for f in fs or []})
        aliases = sorted(f["value"] for f in fs or [] if f["predicate"] == "alias")
        isa = next((f["value"] for f in fs or [] if f["kind"] == "entity" and f["value"] != e["type"]), None)
        return {"entity_id": entity_id, "type": e["type"], "subtype": isa or e["subtype"], "country": e["country"],
                "identifiers": {"primary": e["primary_id"], "aliases": aliases}, "name": attrs.get("name"),
                "attributes": attrs, "status": "ACTIVE" if fs else "UNKNOWN",
                "evidence_class": cls[0] if len(cls) == 1 else ("DOCUMENTED" if cls else "UNKNOWN"),
                "owning_country": attrs.get("owning_country"),
                "read_only": e["country"] is None and attrs.get("owning_country") != self.country}

    def entities(self, type: str | None = None) -> list[dict]:
        ids = sorted({f["subject"] for f in self._facts.values() if f["kind"] == "entity"})
        out = [self.entity(i) for i in ids]
        return [x for x in out if x and (type is None or x["type"] == type)]

    def neighbours(self, entity_id: str, types: tuple[str, ...] = ()) -> list[dict]:
        out = []
        for f in self._by_subject.get(entity_id, []) + self._by_object.get(entity_id, []):
            if f["kind"] != "relationship" or (types and f["predicate"] not in types):
                continue
            other = f["object"] if f["subject"] == entity_id else f["subject"]
            o = self.store._entity(other, copy=False)
            out.append({"fact_id": f["fact_id"], "type": f["predicate"],
                        "direction": "out" if f["subject"] == entity_id else "in", "attributes": f["attributes"],
                        "entity_id": other, "entity_type": o["type"], "identifier": o["primary_id"],
                        "evidence_class": f["evidence_class"]})
        return sorted(out, key=lambda x: (x["type"], x["direction"], x["entity_id"]))

    def resolve(self, tool: str, resource_id: str) -> str | None:
        """``monitored_as`` aliases only (APPROVED_ALIAS or ADMIN_PROVIDED, approved, active)."""
        for f in self._facts.values():
            if f["predicate"] == "monitored_as" and f["attributes"].get("resource_id") == resource_id and \
                    self.store._entity(f["subject"], copy=False)["primary_id"] == tool:
                return f["object"]
        return None

    def monitoring_vocabulary(self) -> dict:
        """``monitoring_tool`` facts per tool: ``severity_map`` and ``metric_unit`` (merged dicts) and
        ``recovery_terms`` (sorted list). One fact per entry, so two documents never overwrite each other."""
        out: dict[str, dict] = {}
        for f in sorted(self._facts.values(), key=lambda f: f["fact_id"]):
            e = self.store._entity(f["subject"], copy=False)
            if e["type"] != "monitoring_tool":
                continue
            t = out.setdefault(e["primary_id"], {})
            if f["predicate"] in ("severity_map", "metric_unit") and isinstance(f["value"], dict):
                t.setdefault(f["predicate"], {}).update(f["value"])
            elif f["predicate"] == "recovery_terms":
                t["recovery_terms"] = sorted(set(t.get("recovery_terms", [])) | {str(f["value"])})
        return {k: {p: (dict(sorted(v.items())) if isinstance(v, dict) else v) for p, v in sorted(t.items())}
                for k, t in sorted(out.items())}

    def _vocab(self, etype: str, predicate: str) -> dict:
        out: dict[str, dict] = {}
        for f in sorted(self._facts.values(), key=lambda f: f["fact_id"]):
            e = self.store._entity(f["subject"], copy=False)
            if e["type"] == etype and f["predicate"] == predicate and isinstance(f["value"], dict):
                out.setdefault(e["primary_id"], {}).update(f["value"])
        return {k: dict(sorted(v.items())) for k, v in sorted(out.items())}

    def glossary(self) -> dict:
        """The country's glossary (abbreviation -> meaning), from active ``glossary`` facts (D5)."""
        return self._vocab("glossary", "glossary").get("glossary", {})

    def recovery_pairs(self) -> dict:
        """Per monitoring tool, problem -> recovery wording (D5 Recovery table)."""
        return self._vocab("monitoring_tool", "recovery_pair")

    def understanding(self) -> list[dict]:
        """Contract 6.3: template statements over ACTIVE facts only, each with the fact IDs it rests on."""
        out = []
        for f in self.facts():
            if f["kind"] != "relationship":
                continue
            s, o = self.store._entity(f["subject"], copy=False), self.store._entity(f["object"], copy=False)
            out.append({"label": "OBSERVED", "code": "KB-REL", "refs": [f["fact_id"]],
                        "text": f"{s['type'].replace('_', ' ').capitalize()} {s['primary_id']}"
                                f"{' (' + s['country'] + ')' if s['country'] else ''} {f['predicate'].replace('_', ' ')} "
                                f"{o['type'].replace('_', ' ')} {o['primary_id']}"})
        for e in self.entities("ci"):
            if not any(n["type"] in ("hosted_on", "runs_on", "located_in") and n["direction"] == "out"
                       for n in self.neighbours(e["entity_id"])) and "data_center" not in e["attributes"]:
                out.append({"label": "UNKNOWN", "code": "KB-GAP", "refs": [],
                            "text": f"no hosting or location documented for {e['identifiers']['primary']}"})
        return out

    # --- compiled reference (feeds analyse() unchanged) -----------------------------------------------------
    def owner_team(self, e: dict) -> str | None:
        """The owner team from the owner_team attribute or, failing that, the owned_by relationship (D4)."""
        t = e["attributes"].get("owner_team")
        if t:
            return t
        teams = sorted({n["identifier"] for n in self.neighbours(e["entity_id"], ("owned_by",))
                        if n["direction"] == "out" and n["entity_type"] == "team"})
        return teams[0] if len(teams) == 1 else None

    def reference(self):
        """``ReferenceData`` compiled from the active facts. Items the strict catalogue validator would refuse
        are left out and listed in ``reference_exclusions`` with the reason; nothing is invented to fill a
        required field (customer impact evidence fields stay empty, so impact stays UNKNOWN)."""
        if self._ref is not None:
            return self._ref
        from cmon.reference import ROLES, ReferenceDataError, empty_reference
        ex = self.reference_exclusions
        cc = self.country
        apps, comps, deps, dcs = [], {}, [], {}
        ids = self.identifier_map
        ids.clear()
        teams = {norm_id(t["identifiers"]["primary"]): t for t in self.entities("team")}
        app_ents = sorted(self.entities("application"), key=lambda e: e["identifiers"]["primary"])
        taken = {e["identifiers"]["primary"] for e in app_ents if _APP_ID.match(e["identifiers"]["primary"])
                 and e["identifiers"]["primary"].split("-")[1] == cc}
        for e in app_ents:
            a, kb_id = e["attributes"], e["identifiers"]["primary"]
            pid = catalogue_app_id(kb_id, cc, taken)
            name = a.get("name") or e["name"]
            if pid != kb_id and name:  # the KB identifier stays visible wherever the application is shown
                name = f"{name} [{kb_id}]" if norm_id(name) != norm_id(kb_id) else kb_id
            crit = a.get("criticality")
            need = {"name": name[:120] if name else None,
                    "criticality": str(crit).upper() if crit not in (None, "") else None,
                    "customer_facing": a.get("customer_facing"), "owner_team": self.owner_team(e),
                    "oncall_ref": a.get("oncall_ref")}
            miss = [k for k, v in need.items() if v in (None, "")]
            cf = need["customer_facing"]
            need["customer_facing"] = cf if isinstance(cf, bool) else {"yes": True, "true": True, "y": True,
                                                                       "no": False, "false": False, "n": False
                                                                       }.get(str(cf).strip().lower())
            bad = [k for k, ok in (("criticality", need["criticality"] in ("TIER1", "TIER2", "TIER3")),
                                   ("customer_facing", need["customer_facing"] is not None),
                                   ("oncall_ref", bool(_ONCALL.match(str(need["oncall_ref"])))))
                   if not ok and k not in miss]
            hint = {}
            if "oncall_ref" in miss + bad and need["owner_team"]:  # offered, never applied by itself
                t = teams.get(norm_id(need["owner_team"]))
                if t and _ONCALL.match(str(t["attributes"].get("oncall_ref") or "")):
                    hint["oncall_ref"] = t["attributes"]["oncall_ref"]

            def why(ks):
                return [f"{k} {str(a.get(k) if k != 'oncall_ref' else need[k])!r} is not valid" for k in ks]
            info, unsure = miss, bad  # every required catalogue field is informational (ruling 1)
            if info:  # ruling 1: compiled, listed as Missing information, never asked
                self.reference_missing.append({
                    "entity_id": e["entity_id"], "identifier": kb_id, "application_id": pid, "fields": info,
                    "suggested": {k: v for k, v in hint.items() if k in info},
                    "text": f"{kb_id}: {', '.join(info)} {NOT_DOCUMENTED}" + "".join(
                        f" (its owner team's {k} is {v}; not applied)" for k, v in sorted(hint.items()) if k in info)})
            if unsure:  # a stated value the catalogue cannot use: compiled without it, the value asked
                self.reference_uncertain.append({
                    "entity_id": e["entity_id"], "identifier": kb_id, "fields": unsure,
                    "suggested": {k: v for k, v in hint.items() if k in unsure},
                    "reason": "compiled without it: " + "; ".join(why(unsure))})
            for k in info + unsure:
                need[k] = kb_id[:120] if k == "name" else Undocumented(k)
            ids[kb_id] = pid
            apps.append({"application_id": pid, "dictionary_id": None, "customer_impact_evidence_fields": [], **need})
        app_ids = set(ids)
        by_eid = {}
        for e in self.entities("ci") + self.entities("technical_service"):
            pid = e["identifiers"]["primary"]
            a = e["attributes"]
            cat = CATEGORY_OF.get(e["subtype"] or "", "application" if e["type"] == "technical_service" else None)
            if cat is None:
                ex.append({"entity_id": e["entity_id"], "identifier": pid, "fields": ["is_a"],
                           "reason": "CI type not stated"})
                continue
            dc = ""
            for n in self.neighbours(e["entity_id"], ("located_in",)):
                if n["direction"] == "out" and _DC_ID.match(n["identifier"]) and n["identifier"].startswith(cc + "-"):
                    dc = n["identifier"]
                    dcs[dc] = n["identifier"]
            users = sorted({ids[n["identifier"]] for n in self.neighbours(e["entity_id"])
                            if n["entity_type"] == "application" and n["identifier"] in app_ids})
            tools = sorted({n["identifier"] for n in self.neighbours(e["entity_id"], ("monitored_as",))} |
                           set(a.get("monitored_by", [])))
            role = a.get("role") if a.get("role") in ROLES else "other"
            comps[pid] = {"resource_id": pid, "name": a.get("name") or pid, "category": cat, "role": role,
                          "data_center": dc, "application_ids": users, "owner_team": self.owner_team(e),
                          "oncall_ref": a.get("oncall_ref") if _ONCALL.match(str(a.get("oncall_ref"))) else None,
                          "monitored_by": tools}
            by_eid[e["entity_id"]] = pid
        from cmon.reference import DEPENDENCY_TYPES
        for f in self.facts():
            if f["kind"] == "relationship" and f["predicate"] in DEPENDENCY_TYPES and f["subject"] in by_eid \
                    and f["object"] in by_eid and f["subject"] != f["object"]:
                deps.append({"from": by_eid[f["subject"]], "to": by_eid[f["object"]], "type": f["predicate"]})
        v = self._v
        # SD-13/13a: activated by an authorised administrator alone (or the automatic run on the administrator's
        # upload); the real people are recorded, none is invented
        self.approval = kb_approval(v)
        doc = {"schema": "cmon.catalogue/1", "country": cc, "version": int(v["number"]), "approval": self.approval,
               "data_centers": [{"dc_id": d, "name": d} for d in sorted(dcs)], "applications": apps,
               "business_services": [], "components": [comps[k] for k in sorted(comps)],
               "dependencies": sorted({json.dumps(d, sort_keys=True) for d in deps})}
        doc["dependencies"] = [json.loads(d) for d in doc["dependencies"]]
        for attempt in ("full", "no_dependencies"):
            try:
                self._ref = compose_reference(cc, doc)
                break
            except ReferenceDataError as exc:
                ex.append({"reason": f"catalogue not accepted ({attempt}): {exc}"})
                if attempt == "full":
                    doc["dependencies"] = []
        if self._ref is None:
            self._ref = empty_reference(cc)
        mon = self.monitoring_vocabulary()
        if mon:
            for bad in self._ref.add_monitoring(mon, f"kb {self.version}"):
                ex.append({"reason": f"recovery term not usable as a phrase: {bad}"})
        return self._ref


def catalogue_app_id(kb_id: str, country: str, taken: set) -> str:
    """The catalogue ID an application is analysed under: its own identifier when it fits ``APP-<CC>-...`` for
    this country, else one derived by rule (deterministic, independent of order): ``APP-<CC>-`` + the identifier
    without ``APP-`` and without a segment equal to the country (``APP-ABC-XA`` -> ``APP-XA-ABC``), cleaned to
    the catalogue's characters; a short hash of the KB identifier is added when that is empty, too long or taken.
    ``taken`` collects the IDs given out."""
    import hashlib
    if _APP_ID.match(kb_id) and kb_id.split("-")[1] == country:
        taken.add(kb_id)
        return kb_id
    segs = [s for s in re.split(r"[^A-Z0-9]+", kb_id.upper()) if s]
    if segs and segs[0] == "APP":
        segs = segs[1:]
    rest = [s for s in segs if s != country] or segs
    base = f"APP-{country}-" + "-".join(rest)
    h = hashlib.sha256(kb_id.encode()).hexdigest()[:6].upper()
    pid = base if rest and _APP_ID.match(base) and base not in taken else f"APP-{country}-{'-'.join(rest)[:30]}-{h}" \
        if rest else f"APP-{country}-{h}"
    if not _APP_ID.match(pid) or pid in taken:
        pid = f"APP-{country}-{h}"
    taken.add(pid)
    return pid


# --- the compiled reference, outside the catalogue-file approval check ---------------------------------------------
KB_APPROVAL = "kb_administrator (SD-13/13a)"


def kb_approval(v: dict) -> dict:
    """The approval record of a catalogue compiled from an ACTIVE KB version (SD-13/13a, contract SD-13a)."""
    out = {"status": "APPROVED", "approval": KB_APPROVAL, "submitted_by": v["created_by"],
           "approved_by": v["approved_by"] or v["activated_by"] or v["created_by"],
           "activated_by": v["activated_by"] or v["approved_by"] or v["created_by"],
           "approved_at": v["activated_at"], "kb_version": v["version_id"],
           "change_reason": f"compiled from {v['version_id']}"}
    if v.get("validated_by"):
        out["validated_by"] = v["validated_by"]
    return out


def compose_reference(country: str, catalogue: dict | None, **documents: Any):
    """``ReferenceData`` from a catalogue compiled out of the active KB version.

    Contract SD-13a: the compiled reference is built from the active version, outside the catalogue-file approval
    check, which stays exactly as it is for JSON catalogue and dictionary files. Every other catalogue rule
    (schema, formats, country, references) still applies, because the same parser runs. ``cmon.reference`` is
    not modified: a private copy of its two functions resolves ``_Checker`` to ``_KbChecker``, whose only change
    is the approval rule (the KB marker and real recorded people instead of three signatures).

    ``documents`` (SD-14 legacy merge, ``cmon.kb.consolidate``): the other ``reference_from_documents`` inputs.
    Dictionaries and aliases the KB compiler built carry the KB record and get the KB rule; any document without
    the KB marker (a legacy file passed through unchanged) gets the file's three-person check, unchanged. The
    caller never passes a file that claims the marker (``consolidate`` drops it)."""
    import types
    from cmon import reference as R

    class _KbChecker(R._Checker):
        def string(self, value: Any, path: str, pattern: Any = None, **kw: Any) -> Any:
            if isinstance(value, Undocumented) and _APP_FIELD.match(path):  # ruling 1: KB-compiled only
                return value
            return super().string(value, path, pattern, **kw)

        def boolean(self, value: Any, path: str, nullable: bool = False) -> Any:
            if isinstance(value, Undocumented) and _APP_FIELD.match(path):
                return value
            return super().boolean(value, path, nullable)

        def enum(self, value: Any, path: str, allowed: Any) -> Any:
            if isinstance(value, Undocumented) and _APP_FIELD.match(path):
                return value
            return super().enum(value, path, allowed)

        def approval(self, value: Any, path: str = "approval") -> dict:
            if documents and not (isinstance(value, dict) and "approval" in value):
                return super().approval(value, path)  # a legacy file in the merge: the file rule
            self.obj(value, path, ("status", "approval", "submitted_by", "approved_by", "activated_by",
                                   "approved_at", "kb_version", "change_reason") +
                     (("validated_by",) if isinstance(value, dict) and "validated_by" in value else ()))
            if value["approval"] != KB_APPROVAL:
                raise self.fail(f"{path}.approval", f"must be {KB_APPROVAL!r}")
            self.enum(value["status"], f"{path}.status", ("APPROVED",))
            for key in ("submitted_by", "approved_by", "activated_by", "kb_version"):
                self.string(value[key], f"{path}.{key}")
            ts = self.string(value["approved_at"], f"{path}.approved_at")
            try:
                parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except ValueError:
                raise self.fail(f"{path}.approved_at", "must be an ISO-8601 date-time") from None
            if parsed.tzinfo is None:
                raise self.fail(f"{path}.approved_at", "must include a time zone")
            return value

    g = dict(vars(R), _Checker=_KbChecker)
    g["parse_catalogue"] = types.FunctionType(R.parse_catalogue.__code__, g, "parse_catalogue",
                                              R.parse_catalogue.__defaults__)
    g["parse_catalogue"].__kwdefaults__ = R.parse_catalogue.__kwdefaults__
    for fn in ("parse_dictionary", "parse_aliases") if documents else ():
        f = getattr(R, fn)
        g[fn] = types.FunctionType(f.__code__, g, fn, f.__defaults__)
        g[fn].__kwdefaults__ = f.__kwdefaults__
    build = types.FunctionType(R.reference_from_documents.__code__, g, "reference_from_documents",
                               R.reference_from_documents.__defaults__)
    build.__kwdefaults__ = R.reference_from_documents.__kwdefaults__
    return build(country, catalogue=catalogue, **documents)


def active_kb(store: Any, country: str) -> ActiveKB | None:
    """Cached per country; refreshed on activation or rollback (never per request)."""
    country = country.upper()
    v = store.active_version(country)
    if v is None:
        return None
    hit = store._cache.get(country)
    if hit is None or hit._v["version_id"] != v["version_id"]:
        hit = store._cache[country] = ActiveKB(store, country)
    return hit
