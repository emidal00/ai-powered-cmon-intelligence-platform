"""Legacy reference files as Knowledge Base documents (SD-14: the KB is the single source; legacy files kept).

The existing ``reference_data/<country>`` files (``cmon.catalogue/1``, ``cmon.dictionary/1``, ``cmon.aliases/1``
and the monitoring-tool names of ``cmon.sources/1``) are read like any other upload:

- **Reader** (``read_legacy``, called by the JSON reader): the file is checked with the existing parsers in
  ``cmon.reference`` (structure only: the file's own approval block is not re-checked, SD-14), then laid out as
  one table block per section (``$.applications``, ``$.components``, ...). The schema fixes the meaning of every
  column, so no mapping is proposed or needed: the class is ``legacy_catalogue``, ``legacy_dictionary``, ...
- **Extraction** (``legacy_items``, called by ``cmon.kb.model.extract.read``): one item per row with DOCUMENTED
  claims (method TABLE_MAPPING, confidence HIGH) whose provenance is the file name and the JSON path of the
  entry (``$.components[3]``). Entity types come from the catalogue category (``application`` -> technical
  service, ``database`` -> db_instance, ...), never from a name.
- Governance files (``cmon.policies/1``, ``cmon.review_profiles/1``) and the reporting intervals of
  ``cmon.sources/1`` are not Knowledge Base content: they stay file-based under sponsor decision 7 and are listed
  as skipped, never silently dropped.

Standard library only, deterministic, no network.
"""
from __future__ import annotations

import json
from typing import Any

CLASSES = {"cmon.catalogue/1": "legacy_catalogue", "cmon.dictionary/1": "legacy_dictionary",
           "cmon.aliases/1": "legacy_aliases", "cmon.sources/1": "legacy_sources"}
GOVERNANCE = ("cmon.policies/1", "cmon.review_profiles/1")
GOVERNANCE_REASON = "governance setting: stays file-based under sponsor decision 7; not Knowledge Base content"
INTERVAL_REASON = "operational threshold: stays in the sources file under sponsor decision 7"
# catalogue category -> (KB entity type, CI subtype); the reverse is cmon.kb.model.active.CATEGORY_OF
CATEGORY_TO_KB = {"application": ("technical_service", None), "database": ("ci", "db_instance"),
                  "middleware": ("ci", "middleware"), "network": ("ci", "network_device"),
                  "server": ("ci", "server"), "storage": ("ci", "storage")}
DICT_SECTIONS = ("synonyms", "noise_words", "problem_phrases", "recovery_phrases", "conditions")
def schema_of(doc: Any) -> str | None:
    """The legacy schema of a parsed JSON document, or None when it is not a CMON reference file."""
    s = doc.get("schema") if isinstance(doc, dict) else None
    return s if s in CLASSES or s in GOVERNANCE else None


def _structure_only(fn_name: str):
    """A private copy of a ``cmon.reference`` parser whose approval and status rules are not applied: an uploaded
    legacy file is checked for structure only (SD-14), never signed by anyone. ``cmon.reference`` is unchanged."""
    import types
    from cmon import reference as R

    class _Structure(R._Checker):
        def approval(self, value, path: str = "approval"):
            return self.obj(value, path, (), tuple(value) if isinstance(value, dict) else ())

    g = dict(vars(R), _Checker=_Structure, _check_status=lambda c, doc, allow_draft: None)
    f = getattr(R, fn_name)
    out = types.FunctionType(f.__code__, g, fn_name, f.__defaults__)
    out.__kwdefaults__ = f.__kwdefaults__
    return out


def check(doc: dict, name: str) -> None:
    """The existing ``cmon.reference`` parser on the file's structure (raises ``ReferenceDataError``)."""
    from cmon.reference import ReferenceDataError
    cc = doc.get("country") if isinstance(doc.get("country"), str) else ""
    s = doc["schema"]
    if s == "cmon.catalogue/1":
        _structure_only("parse_catalogue")(doc, name, cc)
    elif s == "cmon.dictionary/1":
        _structure_only("parse_dictionary")(doc, name, cc)
    elif s == "cmon.sources/1":
        _structure_only("parse_sources")(doc, name, cc)
    elif s == "cmon.aliases/1":  # parse_aliases checks resource IDs against a catalogue; here: shape only
        if not isinstance(doc.get("aliases"), list) or not all(
                isinstance(a, dict) and all(isinstance(a.get(k), str) and a[k] for k in ("source", "name", "resource_id"))
                for a in doc["aliases"]):
            raise ReferenceDataError(f"{name}: aliases: each entry needs source, name and resource_id")


def _cell(v: Any) -> Any:
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        return ", ".join(v)
    if isinstance(v, (dict, list)):
        return json.dumps(v, sort_keys=True, ensure_ascii=False)
    return v


def sections(doc: dict) -> list[tuple[str, list[str], list[dict], dict]]:
    """``(path, headers, rows, meta)`` per table, in a fixed order. Row ``i`` is the entry at ``path[i]``."""
    s, cc = doc["schema"], doc.get("country")
    out: list[tuple[str, list[str], list[dict], dict]] = []
    if s == "cmon.catalogue/1":
        cats = {k["resource_id"]: k["category"] for k in doc["components"]}
        out.append(("$.data_centers", ["dc_id", "name"], doc["data_centers"], {}))
        out.append(("$.applications", ["application_id", "name", "criticality", "customer_facing", "owner_team",
                                       "oncall_ref", "dictionary_id", "customer_impact_evidence_fields"],
                    doc["applications"], {}))
        out.append(("$.business_services", ["service_id", "name", "customer_facing", "application_ids"],
                    doc["business_services"], {}))
        out.append(("$.components", ["resource_id", "name", "category", "role", "data_center", "application_ids",
                                     "owner_team", "oncall_ref", "monitored_by"], doc["components"], {}))
        out.append(("$.dependencies", ["from", "to", "type"], doc["dependencies"], {"categories": cats}))
    elif s == "cmon.dictionary/1":
        meta = {"dictionary_id": doc["dictionary_id"]}
        out.append(("$.owner", ["dictionary_id", "owner_team", "owner_contact_ref"],
                    [{"dictionary_id": doc["dictionary_id"], "owner_team": doc["owner"]["team"],
                      "owner_contact_ref": doc["owner"]["contact_ref"]}], meta))
        for sec in DICT_SECTIONS:
            val = doc[sec]
            entries = [{"key": k, "item": {"word": k, "means": v}} for k, v in val.items()] if sec == "synonyms" \
                else [{"key": w, "item": w} for w in val] if sec == "noise_words" \
                else [{"key": p["condition_id"], "item": p} for p in val] if sec == "conditions" \
                else [{"key": p["text"], "item": p} for p in val]
            if entries:
                out.append((f"$.{sec}", ["dictionary_id", "key", "item"],
                            [{"dictionary_id": doc["dictionary_id"], **e} for e in entries], {**meta, "section": sec}))
    elif s == "cmon.aliases/1":
        out.append(("$.aliases", ["source", "name", "resource_id"], doc["aliases"], {}))
    elif s == "cmon.sources/1":
        out.append(("$.sources", ["source_id", "expected_reporting_interval_minutes", "stateless"], doc["sources"], {}))
    for _, _, _, meta in out:
        meta.update(schema=s, country=cc)
    return out


def read_legacy(doc: dict, x: Any, limits: Any) -> None:
    """The JSON reader's path for a CMON reference file: one table block per section (see module docstring)."""
    from cmon.kb.ingest.model import INVALID_VALUE, cell, tabulate
    from cmon.reference import ReferenceDataError
    s = doc["schema"]
    x.meta["legacy_schema"] = s
    if s in GOVERNANCE:
        x.flag("governance_file", "OUT_OF_SCOPE_FIELD", GOVERNANCE_REASON)
        x.reconciliation.note("section", {"section": "$"}, "skipped", "OUT_OF_SCOPE_FIELD", GOVERNANCE_REASON)
        return
    try:
        check(doc, "uploaded file")
    except (ReferenceDataError, KeyError, TypeError, AttributeError) as exc:
        reason = f"not a valid {s} file: {exc}"
        x.flag("legacy_invalid", INVALID_VALUE, reason)
        x.reconciliation.note("section", {"section": "$"}, "rejected", INVALID_VALUE, reason)
        return
    for n, (path, headers, rows, meta) in enumerate(sections(doc), 1):
        tloc = {"section": path, "table": n}
        grid = [(1, [cell(h, "string", {**tloc, "row": 1, "col": i}) for i, h in enumerate(headers, 1)])]
        for rn, r in enumerate(rows, 2):
            cs = []
            for i, h in enumerate(headers, 1):
                v = _cell(r.get(h))
                vt = "boolean" if isinstance(v, bool) else "number" if isinstance(v, (int, float)) else "string"
                cs.append(cell(v, vt, {**tloc, "row": rn, "col": i}))
            grid.append((rn, cs))
        if not rows:
            x.reconciliation.note("table", tloc, "skipped", "EMPTY", f"{path} is empty")
            continue
        tabulate(x, grid, tloc, limits.max_rows, legacy={**meta, "path": path})
        x.reconciliation.note("table", tloc, "accepted")


def suggestion(extraction: dict) -> dict:
    """The classification of a legacy file: its class from the schema; no column mapping to confirm."""
    s = extraction["meta"]["legacy_schema"]
    cls = CLASSES.get(s, "governance")
    basis = [f"schema {s}: an existing CMON reference file"] + (
        [GOVERNANCE_REASON] if s in GOVERNANCE else ["columns fixed by the schema; no mapping to confirm"])
    return {"schema": "cmon.kb.suggestion/1", "document_id": extraction["document"]["document_id"],
            "document_class": cls, "class_basis": basis, "tables": [], "texts": [], "automatic": True,
            "legacy_schema": s}


# --- extraction: rows -> claims ---------------------------------------------------------------------------------
def _ref(kind: tuple[str, str | None], ident: str):
    from cmon.kb.model.extract import Ref
    return Ref(kind[0], ident, kind[1])


def _list(v: str) -> list[str]:
    return [p.strip() for p in str(v or "").split(",") if p.strip()]


def _bool(v: Any) -> Any:
    return {"true": True, "false": False}.get(str(v).strip().lower(), v)


def _comp_kind(category: str) -> tuple[str, str | None]:
    return CATEGORY_TO_KB.get(str(category), ("ci", None))


def _claims(section: str, row: dict, meta: dict) -> tuple[list, list[str]]:
    """Claims for one row, and the columns read but deliberately not stored (with their reason)."""
    from cmon.kb.model.extract import Claim

    def c(kind, subj, pred, obj=None, value=None, attributes=None):
        return Claim(kind, subj, pred, obj, value, dict(attributes or {}), confidence="HIGH")

    def attrs(subj, names):
        return [c("attribute", subj, n, value=row[n]) for n in names if str(row.get(n) or "").strip()]

    out: list = []
    if section == "$.data_centers":
        s = _ref(("location", "datacenter"), row["dc_id"])
        out = [c("entity", s, "is_a", value="datacenter")] + attrs(s, ["name"])
    elif section == "$.applications":
        s = _ref(("application", None), row["application_id"])
        out = [c("entity", s, "is_a", value="application")] + attrs(s, ["name", "criticality", "owner_team",
                                                                         "oncall_ref", "dictionary_id"])
        if str(row.get("customer_facing") or "").strip():
            out.append(c("attribute", s, "customer_facing", value=_bool(row["customer_facing"])))
        impact = json.loads(row["customer_impact_evidence_fields"]) if row.get("customer_impact_evidence_fields") else []
        if impact:
            out.append(c("attribute", s, "customer_impact_evidence_fields", value=impact))
    elif section == "$.business_services":
        s = _ref(("business_service", None), row["service_id"])
        out = [c("entity", s, "is_a", value="business_service")] + attrs(s, ["name"])
        if str(row.get("customer_facing") or "").strip():
            out.append(c("attribute", s, "customer_facing", value=_bool(row["customer_facing"])))
        out += [c("relationship", _ref(("application", None), a), "supports", s) for a in _list(row["application_ids"])]
    elif section == "$.components":
        k = _comp_kind(row["category"])
        s = _ref(k, row["resource_id"])
        out = [c("entity", s, "is_a", value=k[1] or k[0])] + attrs(s, ["name", "role", "owner_team", "oncall_ref"])
        out += [c("attribute", s, "monitored_by", value=t) for t in _list(row.get("monitored_by"))]
        if str(row.get("data_center") or "").strip():
            out.append(c("relationship", s, "located_in", _ref(("location", "datacenter"), row["data_center"])))
        out += [c("relationship", s, "part_of", _ref(("application", None), a)) for a in _list(row.get("application_ids"))]
    elif section == "$.dependencies":
        cats = meta.get("categories", {})
        out = [c("relationship", _ref(_comp_kind(cats.get(row["from"])), row["from"]), row["type"],
                 _ref(_comp_kind(cats.get(row["to"])), row["to"]))]
    elif section == "$.owner":
        s = _ref(("cmon_dictionary", None), row["dictionary_id"])
        out = [c("entity", s, "is_a", value="cmon_dictionary")] + attrs(s, ["owner_team", "owner_contact_ref"])
    elif section.startswith("$.") and section[2:] in DICT_SECTIONS:
        s = _ref(("cmon_dictionary", None), row["dictionary_id"])
        item = row["item"]
        try:
            item = json.loads(item) if section[2:] != "noise_words" else item
        except (TypeError, ValueError):
            pass
        out = [c("attribute", s, "dictionary_entry", value={"section": section[2:], "key": row["key"], "item": item})]
    elif section == "$.aliases":
        from cmon.kb.model.extract import Ref
        tool = _ref(("monitoring_tool", None), row["source"])
        out = [c("entity", tool, "is_a", value="monitoring_tool"),
               c("relationship", tool, "monitored_as", Ref("ci", row["resource_id"], None, None, True),
                 attributes={"resource_id": row["name"]})]
    elif section == "$.sources":
        tool = _ref(("monitoring_tool", None), row["source_id"])
        return [c("entity", tool, "is_a", value="monitoring_tool")], ["expected_reporting_interval_minutes",
                                                                       "stateless"]
    return out, []


def legacy_items(document_id: str, block: dict, country: str) -> tuple[list, list[dict]]:
    """Items for one legacy table block (``content.legacy``), and the columns not extracted with their reason."""
    from cmon.kb.ingest.model import rows_as_dicts
    from cmon.kb.model.extract import Item
    meta = block["content"]["legacy"]
    bid, path = str(block["block_id"]), meta["path"]
    container = {k: block["locator"][k] for k in ("section", "table") if k in block["locator"]}
    items, skipped_cols = [], set()
    for r, row in zip(block["content"]["rows"], rows_as_dicts(block)):
        loc = {**container, "row": r["row"], "path": f"{path}[{r['row'] - 2}]"}
        text = " | ".join(f"{k}={v}" for k, v in row.items() if v)[:500]
        it = Item(document_id, bid, container, loc, text)
        items.append(it)
        if meta.get("country") != country:
            it.close("skipped", "OUT_OF_SCOPE_COUNTRY", f"file is for {meta.get('country')}; this run is for {country}")
            continue
        try:
            it.claims, cols = _claims(path, row, meta)
        except (KeyError, ValueError, TypeError) as exc:
            it.close("rejected", "INVALID_VALUE", f"{path}: {exc}")
            continue
        skipped_cols.update(cols)
        if not it.claims:
            it.close("skipped", "EMPTY", "nothing stated in this entry")
    not_extracted = [{"block_id": bid, "column": col, "reason": INTERVAL_REASON} for col in sorted(skipped_cols)]
    return items, not_extracted
