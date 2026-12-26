"""SD-14 consolidation: the Knowledge Base as the single source of application, infrastructure and architecture
knowledge, with the legacy ``reference_data`` files kept until migration is independently verified.

- ``import_legacy(store, country, actor)``: the country's ``catalogue.json``, ``dictionaries/*.json``,
  ``aliases.json`` and the monitoring-tool names of ``sources.json`` go through the normal upload path
  (``ingest_files``) and the automatic run. Facts are DOCUMENTED with provenance ``<file> $.<section>[i]``.
  Policies and review profiles are never read (sponsor decision 7). A repeated import uploads the same bytes,
  which are "already uploaded" and "already processed": no duplicate document, fact or version.
- ``upload_and_activate(store, files, actor, country)``: the upload route's work (``ingest_files``) followed by
  the SD-13a automatic run.
- ``activate_automatically``: the SD-13a run (the store's ``auto_run``; see its
  docstring).
- **Precedence** (``with_active_kb``, called by ``cmon.reference.load_country_reference``): with an active KB
  version for the country, KB facts win for the consolidated domains (applications, components, dependencies,
  data centres, business services, dictionaries, monitoring aliases and vocabulary); legacy entries fill only
  what the KB does not hold. With no KB configured, or no active version, the legacy documents are used exactly
  as before (the same call, the same objects): byte-identical output.

Standard library only; no network; deterministic.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Iterable, Mapping

AUTO_ACTOR = "auto (SD-13a)"  # the audit method of the automatic run; the uploader is the actor
AUTO_CHECKS = AUTO_ACTOR  # kept for compatibility: there is no separate validation signature any more
APP_FIELDS = ("name", "criticality", "customer_facing", "owner_team", "oncall_ref", "dictionary_id",
              "customer_impact_evidence_fields")
APP_REQUIRED = ("name", "criticality", "customer_facing", "owner_team", "oncall_ref")
_PATH = re.compile(r": (applications|components|dependencies|business_services|data_centers)\[(\d+)\]")
_DC_ID = re.compile(r"^[A-Z]{2}-[A-Z0-9-]{1,20}$")
_ONCALL = re.compile(r"^oncall-[a-z0-9-]{2,60}$")


# --- legacy import --------------------------------------------------------------------------------------------
def legacy_files(country: str, root: Path | None = None) -> list[tuple[str, bytes, str]]:
    """The country's knowledge files, named ``<CC>/<relative path>``; governance files are not included."""
    from cmon.reference import default_reference_root
    root = Path(root or default_reference_root())
    cdir = root / country.upper()
    paths = [cdir / "catalogue.json"] + sorted((cdir / "dictionaries").glob("*.json")) + \
        [cdir / "aliases.json", cdir / "sources.json"]
    return [(p.relative_to(root).as_posix(), p.read_bytes(), "application/json") for p in paths if p.is_file()]


def import_legacy(store: Any, country: str, actor: Any, root: Path | None = None) -> dict:
    """Bring the legacy knowledge files of one country into the KB (see the module docstring)."""
    return upload_and_activate(store, legacy_files(country, root), actor, country)


def upload_and_activate(store: Any, files: Iterable[tuple[str, bytes, str | None]], actor: Any, country: str,
                        **ingest_kw: Any) -> dict:
    """Upload (the KB upload route's ``ingest_files``), then the automatic run. Returns ``{upload, run}``."""
    from cmon.kb.model.pipeline import ingest_files
    country = country.upper()
    up = ingest_files(store, list(files), actor, [country], **{"auto": False, **ingest_kw})
    docs = [d["document_id"] for d in up["documents"] if d["status"] != "failed"]
    return {"upload": up, "run": activate_automatically(store, country, docs, actor)}


def _high_proposals(store: Any, document_id: str) -> list[dict]:
    """Proposals whose every mapped column the classifier rated HIGH, with nothing to review (SD-13a)."""
    from cmon.kb.model.pipeline import mapping_proposals
    row = store.db.execute("SELECT suggestion FROM document_meta WHERE document_id = ?", (document_id,)).fetchone()
    sugg = json.loads(row["suggestion"]) if row and row["suggestion"] else {}
    conf = {t["block_id"]: [c.get("confidence") for c in t.get("columns", [])] for t in sugg.get("tables", [])}
    out = []
    for p in mapping_proposals(store, document_id):
        if p["confirmed"] or not p["mapping"] or p["needs_review"] or p.get("split_by_type"):
            continue
        levels = conf.get(p["block_id"], [])
        mapped = [lv for name, lv in zip(p["columns"], levels)
                  if p["mapping"]["columns"].get(name) not in ("skip", "out_of_scope")]
        if mapped and all(lv == "HIGH" for lv in mapped):
            out.append(p)
    return out


def activate_automatically(store: Any, country: str, document_ids: Iterable[str], uploader: Any) -> dict:
    """The SD-13a automatic run for the uploaded documents (the store's own run, ``store.auto_run``): safe
    mappings confirmed, processed, checked, and a new ACTIVE version with the previous active facts plus the
    clearly supported new ones. The uploader is the actor of every step (audit ``method: "auto (SD-13a)"``).
    Held items (conflicts, merges, prose and OCR statements, uncertain columns, ...) are left out one by one and
    asked; they never hold the rest of the run. Nothing new: no new version."""
    from cmon.kb.model.pipeline import mapping_proposals
    country = country.upper()
    docs = sorted(set(document_ids))
    before = store.active_version(country)
    res = store.auto_run([{"document_id": d, "status": "uploaded", "mapping_proposals": mapping_proposals(store, d)}
                          for d in docs], uploader, [country]) if docs else {"mappings": {}, "versions": {}}
    vid = res["versions"].get(country)
    after = store.active_version(country)
    out = {"country": country, "method": AUTO_ACTOR, "run_id": None,
           "mappings_confirmed": sorted(m["block_id"] for ms in res["mappings"].values() for m in ms
                                        if m["mapping"] == "confirmed"),
           "activated": isinstance(vid, str), "version_id": after["version_id"] if after else None,
           "held": [{"q_id": q["q_id"], "question": q["question"]} for q in store.clarifications(country)],
           "confirmation_items": store.confirmation_items(country), "reason": None, "auto": res}
    if isinstance(vid, dict):
        out["reason"] = vid.get("skipped")
    elif not isinstance(vid, str):
        out["reason"] = "nothing new to activate"
    run = res.get("runs", {}).get(country)
    if run:
        out["run_id"], out["reconciliation"] = run["run_id"], run["reconciliation"]
    if out["activated"]:
        d = after["diff_summary"] or {}
        out["diff"] = {k: len(v) for k, v in d.items() if isinstance(v, list)}
    elif before is None and after is None:
        out["version_id"] = None
    return out


# --- precedence: active KB first, legacy fills ------------------------------------------------------------------
def _kb_for(country: str):
    import cmon.kb
    try:
        return cmon.kb.active(country)
    except LookupError:
        return None


def _approval(kb: Any) -> dict:
    """The KB approval record (``active.kb_approval``): the KB marker and the real recorded people."""
    from cmon.kb.model.active import kb_approval
    return kb_approval(kb._v)


def _claims_kb_record(doc: Any) -> bool:
    return isinstance(doc, Mapping) and isinstance(doc.get("approval"), Mapping) and "approval" in doc["approval"]


def _bool(v: Any) -> Any:
    return v if isinstance(v, bool) else {"yes": True, "true": True, "y": True, "no": False, "false": False,
                                          "n": False}.get(str(v).strip().lower())  # as ActiveKB.reference()


def _kb_catalogue(kb: Any, country: str) -> dict:
    """What the active KB holds, per catalogue entry, field by field (absent fields are not held)."""
    from cmon.kb.model.active import CATEGORY_OF
    from cmon.reference import DEPENDENCY_TYPES, ROLES
    apps, comps, deps, dcs, svcs = {}, {}, [], {}, {}
    for e in kb.entities("application"):
        if e["country"] != country:
            continue
        a = e["attributes"]
        held = {k: a[k] for k in APP_FIELDS if a.get(k) not in (None, "")}
        if "criticality" in held:
            held["criticality"] = str(held["criticality"]).upper()
        if "customer_facing" in held:
            held["customer_facing"] = _bool(held["customer_facing"])
        apps[e["identifiers"]["primary"]] = held
    eid_of = {}
    for e in kb.entities("ci") + kb.entities("technical_service"):
        if e["country"] not in (country, None):
            continue
        pid, a = e["identifiers"]["primary"], e["attributes"]
        held: dict[str, Any] = {}
        cat = "application" if e["type"] == "technical_service" else CATEGORY_OF.get(e["subtype"] or "")
        if cat:
            held["category"] = cat
        for k in ("name", "owner_team"):
            if a.get(k):
                held[k] = a[k]
        if a.get("role") in ROLES:
            held["role"] = a["role"]
        if _ONCALL.match(str(a.get("oncall_ref") or "")):
            held["oncall_ref"] = a["oncall_ref"]
        nb = kb.neighbours(e["entity_id"])
        dc = sorted(n["identifier"] for n in nb if n["type"] == "located_in" and n["direction"] == "out"
                    and _DC_ID.match(n["identifier"]) and n["identifier"].startswith(country + "-"))
        if dc:
            held["data_center"] = dc[0]
            dcs.setdefault(dc[0], None)
        users = sorted({n["identifier"] for n in nb if n["entity_type"] == "application"})
        if users:
            held["application_ids"] = users
        tools = sorted({n["identifier"] for n in nb if n["type"] == "monitored_as"} | set(a.get("monitored_by", [])))
        if tools:
            held["monitored_by"] = tools
        comps[pid] = held
        eid_of[e["entity_id"]] = pid
    for f in kb.facts():
        if f["kind"] == "relationship" and f["predicate"] in DEPENDENCY_TYPES and f["subject"] in eid_of \
                and f["object"] in eid_of and f["subject"] != f["object"]:
            deps.append({"from": eid_of[f["subject"]], "to": eid_of[f["object"]], "type": f["predicate"]})
    for e in kb.entities("location"):
        pid = e["identifiers"]["primary"]
        if _DC_ID.match(pid) and pid.startswith(country + "-") and (e["subtype"] == "datacenter" or pid in dcs):
            dcs[pid] = e["attributes"].get("name") or dcs.get(pid)
    for e in kb.entities("business_service"):
        if e["country"] != country:
            continue
        a = e["attributes"]
        held = {k: v for k, v in (("name", a.get("name")), ("customer_facing", _bool(a.get("customer_facing"))))
                if v not in (None, "")}
        users = sorted({n["identifier"] for n in kb.neighbours(e["entity_id"], ("supports",))
                        if n["entity_type"] == "application"})
        if users:
            held["application_ids"] = users
        svcs[e["identifiers"]["primary"]] = held
    return {"applications": apps, "components": comps, "dependencies": deps, "data_centers": dcs,
            "business_services": svcs}


def _compose_catalogue(kb: Any, country: str, legacy: Mapping | None, notes: list[dict],
                       dictionaries: list = ()) -> dict | None:
    from cmon.kb.model.active import INFORMATIONAL_FIELDS, NOT_DOCUMENTED, Undocumented, compose_reference
    from cmon.reference import CRITICALITIES, PHYSICAL_TYPES, ReferenceDataError
    held = _kb_catalogue(kb, country)
    base = copy.deepcopy(dict(legacy)) if legacy else None
    if not any(held[k] for k in ("applications", "components")) and base is None:
        return None
    leg = {k: {e[key]: e for e in (base or {}).get(k, [])} for k, key in
           (("applications", "application_id"), ("components", "resource_id"), ("data_centers", "dc_id"),
            ("business_services", "service_id"))}
    origin: dict[tuple[str, str], str] = {}  # (section, id) -> "legacy" | "kb" | "merged"
    apps = dict(leg["applications"])
    for pid, h in sorted(held["applications"].items()):
        if pid in apps:
            apps[pid] = {**apps[pid], **h}
            origin[("applications", pid)] = "merged"
            continue
        info = [k for k in INFORMATIONAL_FIELDS if k not in h or (k == "criticality" and h[k] not in CRITICALITIES)
                or (k == "oncall_ref" and not _ONCALL.match(str(h[k])))
                or (k == "customer_facing" and not isinstance(h[k], bool))]
        # ruling 1: compiled, marked, listed (informational); a missing name is shown as the KB identifier
        h = {**h, **{k: pid[:120] if k == "name" else Undocumented(k) for k in info}}
        miss = [k for k in APP_REQUIRED if k not in h]
        if miss:
            notes.append({"identifier": pid, "reason": f"application not compiled: not supplied: {', '.join(miss)}"})
            continue
        apps[pid] = {"application_id": pid, "dictionary_id": None, "customer_impact_evidence_fields": [], **h}
        origin[("applications", pid)] = "kb"
        if info:
            notes.append({"identifier": pid, "informational": True, "fields": info,
                          "reason": f"Missing information: {', '.join(info)} {NOT_DOCUMENTED}"})
    comps = dict(leg["components"])
    for pid, h in sorted(held["components"].items()):
        h = {**h, "application_ids": [a for a in h.get("application_ids", []) if a in apps]} \
            if "application_ids" in h else h
        if pid in comps:
            same = {k for k in ("application_ids", "monitored_by") if k in h and set(h[k]) == set(comps[pid][k])}
            comps[pid] = {**comps[pid], **{k: v for k, v in h.items() if k not in same}}  # same set: legacy order
            origin[("components", pid)] = "merged"
            continue
        if "category" not in h:
            notes.append({"identifier": pid, "reason": "component not compiled: CI type not stated"})
            continue
        comps[pid] = {"resource_id": pid, "name": pid, "role": "other", "data_center": "", "application_ids": [],
                      "owner_team": None, "oncall_ref": None, "monitored_by": [], **h}
        origin[("components", pid)] = "kb"
    dcs = dict(leg["data_centers"])
    for d, name in sorted(held["data_centers"].items()):
        if d in dcs:
            if name:
                dcs[d] = {**dcs[d], "name": name}
        else:
            dcs[d] = {"dc_id": d, "name": name or d}
    svcs = dict(leg["business_services"])
    for sid, h in sorted(held["business_services"].items()):
        h = {**h, "application_ids": [a for a in h.get("application_ids", []) if a in apps]}
        if sid in svcs:
            svcs[sid] = {**svcs[sid], **{k: v for k, v in h.items() if v not in (None, [])}}
        elif h.get("name") and isinstance(h.get("customer_facing"), bool) and h["application_ids"]:
            svcs[sid] = {"service_id": sid, **h}
        else:
            notes.append({"identifier": sid, "reason": "business service not compiled: name, customer facing or "
                                                       "application not supplied"})
    kb_deps = {(d["from"], d["to"], d["type"]) for d in held["dependencies"]}
    single = {(f, t) for f, _, t in kb_deps if t in PHYSICAL_TYPES and t in ("hosted_on", "runs_on")}
    deps = set(kb_deps)
    for d in (base or {}).get("dependencies", []):
        k = (d["from"], d["to"], d["type"])
        if (d["from"], d["type"]) in single and k not in kb_deps:
            notes.append({"identifier": d["from"], "reason": f"legacy {d['type']} {d['to']} not used: the Knowledge "
                                                             f"Base states another {d['type']}"})
            continue
        deps.add(k)
    for k in sorted(kb_deps):
        origin[("dependencies", "|".join(k))] = "kb" if k not in {(d["from"], d["to"], d["type"]) for d in
                                                               (base or {}).get("dependencies", [])} else "legacy"
    doc = {"schema": "cmon.catalogue/1", "country": country, "version": int(kb._v["number"]),
           "approval": _approval(kb), "data_centers": [dcs[k] for k in sorted(dcs)],
           "applications": [apps[k] for k in sorted(apps)],
           "business_services": [svcs[k] for k in sorted(svcs)],
           "components": [comps[k] for k in sorted(comps)],
           "dependencies": [{"from": f, "to": t, "type": ty} for f, t, ty in sorted(deps)]}
    # anything the validator refuses: a KB-only entry is left out, a merged one goes back to its legacy entry
    for _ in range(len(doc["applications"]) + len(doc["components"]) + len(doc["dependencies"]) + 8):
        try:
            compose_reference(country, doc, dictionaries=list(dictionaries))
            return doc
        except ReferenceDataError as exc:
            msg = str(exc)
            m = _PATH.search(msg)
            if m is None:
                kb_only = {k for k in kb_deps if origin.get(("dependencies", "|".join(k))) == "kb"}
                if "cycle" in msg and kb_only:
                    doc["dependencies"] = [d for d in doc["dependencies"]
                                           if (d["from"], d["to"], d["type"]) not in kb_only]
                    kb_deps -= kb_only
                    notes.append({"reason": f"Knowledge Base dependencies not used: {msg}"})
                    continue
                notes.append({"reason": f"Knowledge Base catalogue not accepted: {msg}"})
                break
            sec, i = m.group(1), int(m.group(2))
            entry = doc[sec][i]
            key = {"applications": "application_id", "components": "resource_id", "data_centers": "dc_id",
                   "business_services": "service_id"}.get(sec)
            ident = entry[key] if key else "|".join((entry["from"], entry["to"], entry["type"]))
            notes.append({"identifier": ident, "reason": f"Knowledge Base value not usable: {msg}"})
            if key and origin.get((sec, ident)) == "merged":
                doc[sec][i] = leg[sec][ident]
                origin[(sec, ident)] = "legacy"
            else:
                del doc[sec][i]
    notes.append({"reason": "Knowledge Base catalogue not usable; the legacy catalogue is used"})
    return legacy


def _compose_dictionaries(kb: Any, country: str, legacy: list, approval: dict, notes: list[dict]) -> list:
    """Per dictionary ID: the legacy document as the base, KB entries win per (section, key), KB owner wins."""
    from cmon.kb.legacy import DICT_SECTIONS
    from cmon.kb.model.active import compose_reference
    from cmon.reference import ReferenceDataError
    by_id = {d.get("dictionary_id"): d for d in legacy if isinstance(d, Mapping)}
    out = dict(by_id)
    for e in kb.entities("cmon_dictionary"):
        did = e["identifiers"]["primary"]
        if e["country"] != country:
            continue
        entries: dict[tuple[str, str], list] = {}
        for f in kb.facts():
            if f["subject"] == e["entity_id"] and f["predicate"] == "dictionary_entry" and isinstance(f["value"], dict):
                v = f["value"]
                entries.setdefault((v.get("section"), str(v.get("key"))), []).append(v.get("item"))
        base = copy.deepcopy(dict(by_id[did])) if did in by_id else None
        a = e["attributes"]
        owner = {"team": a.get("owner_team") or (base or {}).get("owner", {}).get("team"),
                 "contact_ref": a.get("owner_contact_ref") or (base or {}).get("owner", {}).get("contact_ref")}
        if base is None and not (owner["team"] and owner["contact_ref"]):
            notes.append({"identifier": did, "reason": "dictionary not compiled: owner team or contact ref not supplied"})
            continue
        doc = base or {"schema": "cmon.dictionary/1", "dictionary_id": did, "country": country, "version": 1,
                       "synonyms": {}, "noise_words": [], "problem_phrases": [], "recovery_phrases": [],
                       "conditions": []}
        doc.update(owner=owner, approval=approval, version=int(kb._v["number"]))
        for (sec, key), items in sorted(entries.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
            uniq = {json.dumps(x, sort_keys=True) for x in items}
            if sec not in DICT_SECTIONS:
                continue
            if len(uniq) > 1:
                notes.append({"identifier": f"{did} {sec} {key}", "reason": "conflicting Knowledge Base entries; "
                                                                           "not used until the administrator decides"})
                continue
            item = items[0]
            if sec == "synonyms":
                doc["synonyms"][key] = item["means"] if isinstance(item, dict) else item
            elif sec == "noise_words":
                if item not in doc["noise_words"]:
                    doc["noise_words"].append(item)
            else:
                field = "condition_id" if sec == "conditions" else "text"
                doc[sec] = [x for x in doc[sec] if str(x.get(field)) != key] + [item]
                if base is not None:  # keep the legacy order for legacy keys; new keys at the end, by key
                    order = {str(x.get(field)): n for n, x in enumerate(by_id[did].get(sec, []))}
                    doc[sec].sort(key=lambda x: (order.get(str(x.get(field)), len(order)), str(x.get(field))))
        try:
            compose_reference(country, None, dictionaries=[doc], names={did: f"kb {did}"})
            out[did] = doc
        except ReferenceDataError as exc:
            notes.append({"identifier": did, "reason": f"Knowledge Base dictionary not usable: {exc}"})
    return [out[k] for k in sorted(out, key=str)] if set(out) != set(by_id) or out != by_id else list(legacy)


def _compose_aliases(kb: Any, country: str, legacy: Mapping | None, catalogue: Mapping | None, approval: dict,
                     notes: list[dict]) -> Mapping | None:
    """Legacy (source, name) aliases, with the KB's active monitoring aliases winning on the same pair."""
    comps = {c["resource_id"] for c in (catalogue or {}).get("components", [])}
    kb_al = {}
    for f in kb.facts():
        if f["predicate"] == "monitored_as" and f["attributes"].get("resource_id"):
            tool = kb.store._entity(f["subject"])["primary_id"]
            kb_al[(tool, f["attributes"]["resource_id"])] = kb.store._entity(f["object"])["primary_id"]
    if not kb_al:
        return legacy
    entries = {(a["source"], a["name"]): dict(a) for a in (legacy or {}).get("aliases", [])}
    for (src, name), rid in sorted(kb_al.items()):
        if rid not in comps or name in comps or src == name:
            notes.append({"identifier": f"{src} {name}", "reason": "monitoring alias not used: its component is not "
                                                                   "in the catalogue, or the name is a resource ID"})
            continue
        entries[(src, name)] = {"source": src, "name": name, "resource_id": rid}
    return {"schema": "cmon.aliases/1", "country": country, "version": int(kb._v["number"]), "approval": approval,
            "aliases": [entries[k] for k in sorted(entries)]}


def with_active_kb(country: str, documents: dict) -> Any:
    """``reference_from_documents(country, **documents)``, with the country's active KB first (module docstring).

    No KB configured or no active version: exactly the legacy call. With a KB, the result carries
    ``kb_version`` and ``kb_exclusions`` (what could not be compiled, and why)."""
    from cmon.reference import ReferenceDataError, reference_from_documents
    kb = _kb_for(country)
    if kb is None:
        return reference_from_documents(country, **documents)
    from cmon.kb.model.active import compose_reference
    notes: list[dict] = []
    approval = _approval(kb)
    docs = dict(documents)
    # a file can never claim the KB approval record: such a file is left out, with the reason
    for key in ("catalogue", "aliases"):
        if _claims_kb_record(docs.get(key)):
            notes.append({"reason": f"{key} file carries the KB approval record; files keep the three-person check"})
            docs[key] = None
    if any(_claims_kb_record(d) for d in docs.get("dictionaries") or ()):
        notes.append({"reason": "a dictionary file carries the KB approval record; left out"})
        docs["dictionaries"] = [d for d in docs["dictionaries"] if not _claims_kb_record(d)]
    files = dict(docs)
    names = dict(docs.get("names") or {})
    dicts = _compose_dictionaries(kb, country, list(docs.get("dictionaries") or ()), approval, notes)
    cat = _compose_catalogue(kb, country, docs.get("catalogue"), notes, dicts)
    al = _compose_aliases(kb, country, docs.get("aliases"), cat, approval, notes)
    tag = f"KB {kb._v['version_id']}"
    if cat is not docs.get("catalogue"):
        names["catalogue"] = f"{tag} + {names['catalogue']}" if names.get("catalogue") else tag
    for d in dicts:
        if d not in list(docs.get("dictionaries") or ()):
            names[d["dictionary_id"]] = tag
    docs.update(dictionaries=dicts, aliases=al, names=names)
    rest = {k: v for k, v in docs.items() if k != "catalogue"}
    try:
        ref = compose_reference(country, cat, **rest)  # KB-built documents: the KB rule; files: the file rule
    except ReferenceDataError as exc:  # e.g. a review profile naming something the KB changed: never crash analysis
        notes.append({"reason": f"Knowledge Base reference not usable with the other files: {exc}; legacy used"})
        ref = reference_from_documents(country, **files)
    mon = kb.monitoring_vocabulary()
    if mon:
        for bad in ref.add_monitoring(mon, f"kb {kb.version}"):
            notes.append({"reason": f"recovery term not usable as a phrase: {bad}"})
    ref.kb_version = kb.version
    ref.kb_exclusions = notes
    return ref


def kb_reference(country: str, root: Path | None = None) -> Any:
    """The reference data analysis should use for a country when a KB is configured: the country's legacy files
    (if any) composed with its active KB. None when there is no active KB (callers keep their no-KB path)."""
    from cmon.reference import _read_json, default_reference_root, load_country_reference
    country = country.upper()
    if _kb_for(country) is None:
        return None
    root = Path(root or default_reference_root())
    if (root / country).is_dir():
        return load_country_reference(root, country)
    glob, grp = root / "GLOBAL" / "policies.json", root / "GLOBAL" / "review_profiles.json"
    return with_active_kb(country, {"global_policies": _read_json(glob) if glob.exists() else None,
                                    "global_review_profiles": _read_json(grp) if grp.exists() else None})


def main(argv: list[str] | None = None) -> None:
    """``python -m cmon.kb.consolidate --store FILE --country XA --actor NAME``: import the legacy files."""
    import argparse
    from cmon.kb.model import KnowledgeStore
    from cmon.workflow import person_key
    p = argparse.ArgumentParser(description="Import a country's legacy reference files into the KB (SD-14).")
    p.add_argument("--store", required=True, help="SQLite file of the KB store")
    p.add_argument("--country", required=True)
    p.add_argument("--actor", required=True, help="the administrator (prototype roles: typed, not authenticated)")
    p.add_argument("--root", help="reference_data folder (default: the packaged one)")
    a = p.parse_args(argv)
    cc = a.country.upper()
    s = KnowledgeStore(a.store)
    r = s.db.execute("SELECT roles, countries FROM users WHERE person_key = ?", (person_key(a.actor),)).fetchone()
    roles, ccs = (set(json.loads(r["roles"])), set(json.loads(r["countries"]))) if r else (set(), set())
    if "kb_editor" not in roles or cc not in ccs:  # first claim of the role is recorded, as on the KB screen
        s.add_user(a.actor, roles | {"kb_editor"}, ccs | {cc})
    out = import_legacy(s, cc, a.actor, Path(a.root) if a.root else None)
    for d in out["upload"]["documents"]:
        print(f"{d['name']}: {d['status']}")
    run = out["run"]
    print(f"activated: {run['activated']}; version: {run['version_id']}; held: {len(run['held'])}"
          + (f"; {run['reason']}" if run["reason"] else ""))


__all__ = ["AUTO_ACTOR", "AUTO_CHECKS", "activate_automatically", "import_legacy", "kb_reference", "legacy_files",
           "upload_and_activate", "with_active_kb"]


if __name__ == "__main__":
    main()
