"""Read-only Knowledge Base view (contracts.md section 2): ``kb_view(reference, proposals) -> cmon.kb/1``.

Every edge carries exactly one status:

* DOCUMENTED: an edge of the country's approved catalogue (``used_by_rules`` true);
* INFERRED: a proposal from the optional ``<CC>/proposals.json`` (``cmon.proposals/1``), "not used until
  approved". The ``reference.py`` loaders and every rule never read that file (``used_by_rules`` false);
* MISSING: a check result, for example a component with no edges or an alerting resource that is not in the
  catalogue (``{"from": rid, "to": null, "type": null}``, the reason in ``evidence``).

A pure function over existing objects: it changes nothing and reads no clock. No network.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterable

from cmon.reference import DEPENDENCY_TYPES, EDGE_CLASS, ReferenceData, ReferenceDataError, canonical_hash, short_hash

SCHEMA = "cmon.kb/1"
PROPOSALS_SCHEMA = "cmon.proposals/1"
NOT_USED = "not used until approved"


def load_proposals(root: Path, country: str) -> dict | None:
    """``root/<CC>/proposals.json`` if present (validated by :func:`kb_view`), else None."""
    path = Path(root) / country / "proposals.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _check_proposals(doc: Any, country: str) -> list[dict]:
    file = f"{country}/proposals.json"
    if not isinstance(doc, dict) or doc.get("schema") != PROPOSALS_SCHEMA:
        raise ReferenceDataError(f"{file}: schema: must be {PROPOSALS_SCHEMA!r}")
    if doc.get("country") != country:
        raise ReferenceDataError(f"{file}: country: {doc.get('country')!r} does not match {country}")
    items = doc.get("proposals")
    if not isinstance(items, list):
        raise ReferenceDataError(f"{file}: proposals: must be an array")
    for i, p in enumerate(items):
        if not isinstance(p, dict) or not all(isinstance(p.get(k), str) and p.get(k) for k in ("from", "to", "type")):
            raise ReferenceDataError(f"{file}: proposals[{i}]: needs text 'from', 'to' and 'type'")
        if p["type"] not in DEPENDENCY_TYPES:
            raise ReferenceDataError(f"{file}: proposals[{i}].type: {p['type']!r} is not a dependency type")
        if p["from"] == p["to"]:
            raise ReferenceDataError(f"{file}: proposals[{i}]: self-loop on {p['from']!r}")
    return items


def _gap(code: str, subject: str, text: str) -> dict:
    return {"code": code, "subject": subject, "label": "UNKNOWN", "text": text}


def _missing(rid: str, evidence: str, ref: str) -> dict:
    return {"from": rid, "to": None, "type": None, "status": "MISSING", "edge_class": None,
            "provenance": {"source": "check", "ref": ref, "document": None, "section": None},
            "evidence": evidence, "used_by_rules": False}


def kb_view(reference: ReferenceData, proposals: dict | None = None, *,
            alert_resources: Iterable[str] = (), enrichment: dict | None = None) -> dict:
    """One country's Knowledge Base as ``cmon.kb/1`` JSON. ``alert_resources``: resource IDs seen in that
    country's alerts (optional); one that is not in the catalogue is a MISSING edge. ``enrichment``: the
    output of :func:`build_enrichment` (draft intake of assets, locations and defined alerts); it adds fields
    and gaps only, and without it the view is unchanged."""
    alert_resources = sorted(set(alert_resources))
    country = reference.country
    cat = reference.catalogue
    edges: list[dict] = []
    gaps: list[dict] = []
    apps: list[dict] = []
    comps: list[dict] = []
    if cat is None:
        gaps.append(_gap("NO_CATALOGUE", country, f"No approved catalogue for {country}: applications, components "
                                                  f"and dependencies are unknown"))
    else:
        prov = {"source": "catalogue", "ref": cat.version_line}
        services: dict[str, list[str]] = {}
        for s in cat.services():
            for aid in s.application_ids:
                services.setdefault(aid, []).append(s.service_id)
        for a in sorted(cat.applications(), key=lambda a: a.application_id):
            apps.append({"application_id": a.application_id, "name": a.name, "criticality": a.criticality,
                         "customer_facing": a.customer_facing, "owner_team": a.owner_team or None,
                         "dictionary_id": a.dictionary_id, "services": sorted(services.get(a.application_id, [])),
                         "provenance": dict(prov)})
            if a.dictionary_id is None:
                gaps.append(_gap("APP_NO_DICTIONARY", a.application_id,
                                 f"{a.application_id} has no application dictionary: its alert conditions are "
                                 f"read with the base vocabulary only"))
        for c in sorted(cat.components(), key=lambda c: c.resource_id):
            comps.append({"resource_id": c.resource_id, "name": c.name, "category": c.category.value, "role": c.role,
                          "application_ids": list(c.application_ids), "data_center": c.data_center,
                          "monitored_by": list(c.monitored_by), "owner_team": c.owner_team,
                          "oncall_ref": c.oncall_ref, "provenance": dict(prov)})
            app_owner = any(cat.application(a) and cat.application(a).owner_team for a in c.application_ids)
            app_oncall = any(cat.application(a) and cat.application(a).oncall_ref for a in c.application_ids)
            if not c.owner_team and not app_owner:
                gaps.append(_gap("COMPONENT_NO_OWNER", c.resource_id, f"{c.resource_id} has no owner team"))
            if not c.oncall_ref and not app_oncall:
                gaps.append(_gap("COMPONENT_NO_ONCALL", c.resource_id, f"{c.resource_id} has no on-call reference"))
            if (not c.owner_team and app_owner) or (not c.oncall_ref and app_oncall):  # contracts 3.5, informational
                gaps.append(_gap("COMPONENT_CONTACT_FROM_APPLICATION", c.resource_id,
                                 f"{c.resource_id} has no contact of its own; its application's owner or on-call "
                                 f"is used"))
            if not c.monitored_by:
                gaps.append(_gap("COMPONENT_UNMONITORED", c.resource_id,
                                 f"{c.resource_id} names no monitoring source (monitored_by is empty)"))
        documented = set()
        touched: set[str] = set()
        for d in cat.dependencies():
            documented.add((d.from_id, d.to_id, d.type))
            touched.update((d.from_id, d.to_id))
            edges.append({"from": d.from_id, "to": d.to_id, "type": d.type, "status": "DOCUMENTED",
                          "edge_class": EDGE_CLASS.get(d.type),
                          "provenance": {**prov, "document": None, "section": None},
                          "evidence": None, "used_by_rules": True})
        for c in cat.components():
            if c.resource_id not in touched:
                edges.append(_missing(c.resource_id, f"No documented dependency for {c.resource_id}",
                                      "KB-CHECK-NO-EDGES"))
        if proposals is not None:
            items = sorted(_check_proposals(proposals, country), key=lambda p: json.dumps(p, sort_keys=True))
            ref = f"{country}-PROP ({short_hash(canonical_hash({**proposals, 'proposals': items}))})"
            seen = set()
            for p in items:
                key = (p["from"], p["to"], p["type"])
                if key in documented or key in seen:
                    continue  # already documented: shown once, as DOCUMENTED
                seen.add(key)
                why = str(p.get("evidence") or "proposal")
                edges.append({"from": p["from"], "to": p["to"], "type": p["type"], "status": "INFERRED",
                              "edge_class": EDGE_CLASS.get(p["type"]),
                              "provenance": {"source": "proposals", "ref": ref, "document": p.get("document"),
                                             "section": p.get("section")},
                              "evidence": f"{why}; {NOT_USED}", "used_by_rules": False})
    known = {c["resource_id"] for c in comps}
    for rid in sorted(set(alert_resources) - known):
        edges.append(_missing(rid, f"Alerting resource {rid} is not in the catalogue (unmapped)",
                              "KB-CHECK-UNMAPPED-RESOURCE"))
    extra: dict[str, Any] = {}
    if enrichment is not None:
        extra = _enrich(enrichment, country, comps, gaps, alert_resources)
    edges.sort(key=lambda e: (e["status"], e["from"], e["to"] or "", e["type"] or ""))
    gaps.sort(key=lambda g: (g["code"], g["subject"]))
    count = {s: sum(1 for e in edges if e["status"] == s) for s in ("DOCUMENTED", "INFERRED", "MISSING")}
    out = {"schema": SCHEMA, "country": country, "catalogue_ref": cat.version_line if cat else None,
           "versions": list(reference.versions()), "read_only": True,
           "applications": apps, "components": comps, "edges": edges, "gaps": gaps,
           "counts": {"applications": len(apps), "components": len(comps), "documented": count["DOCUMENTED"],
                      "inferred": count["INFERRED"], "missing": count["MISSING"], "gaps": len(gaps)}}
    if extra:
        out["enrichment"] = extra.pop("enrichment")
        out["counts"].update(extra)
    return out


# --------------------------------------------------------------------------------------
# Enrichment from draft intakes: assets and lifecycle, hosting location, defined alerts
# --------------------------------------------------------------------------------------

LIFECYCLE_NOTE = "P4 preview: lifecycle is context only and is not used by any rule"
NEAR_EOL_DAYS = 180
_KINDS = {"inventory": "inventory", "location": "location_mapping", "defined_alerts": "defined_alerts"}


def build_enrichment(country: str, as_of: date | datetime, *, inventory: Any = None, location: Any = None,
                     defined_alerts: Any = None, near_eol_days: int = NEAR_EOL_DAYS) -> dict:
    """JSON-ready enrichment for :func:`kb_view` from :class:`cmon.intake.IntakeResult` objects (dry-run output,
    so DRAFT until approved). Each must be this country's and of the right source kind. ``as_of`` is passed in;
    the clock is never read. Loaded records only; refused rows stay in the intake report."""
    day = as_of.date() if isinstance(as_of, datetime) else as_of
    out: dict[str, Any] = {"country": country, "as_of": day.isoformat(), "near_eol_days": near_eol_days,
                           "sources": [], "assets": None, "locations": None, "defined_alerts": None}
    for key, res in (("inventory", inventory), ("location", location), ("defined_alerts", defined_alerts)):
        if res is None:
            continue
        m = res.mapping
        if m.country != country:
            raise ValueError(f"{m.mapping_id} belongs to {m.country}, not {country}")
        if m.kind != _KINDS[key]:
            raise ValueError(f"{m.mapping_id} is a {m.kind} mapping, not {_KINDS[key]}")
        h = m.header
        out["sources"].append({"kind": m.kind, "mapping_id": m.mapping_id, "version": h["version"],
                               "status": h["status"], "document": h["source_document"],
                               "document_version": h["source_document_version"], "phase": res.phase})
        items = [{"record": dict(r.record),
                  "provenance": {"source": "intake", "ref": f"{m.mapping_id} v{h['version']}",
                                 "document": h["source_document"], "document_version": h["source_document_version"],
                                 "row_ref": r.row_ref, "status": h["status"]}} for r in res.loaded]
        out["assets" if key == "inventory" else "locations" if key == "location" else key] = items
    out["sources"].sort(key=lambda s: (s["kind"], s["mapping_id"]))
    return out


def _index(items: list[dict], field: str) -> dict[str, list[dict]]:
    """Name -> items, by the declared matching rule: the exact name, or the first label of a host FQDN."""
    idx: dict[str, list[dict]] = {}
    for it in items:
        name = it["record"].get(field)
        if not isinstance(name, str) or not name or name == "UNKNOWN":
            continue
        keys = {name, name.split(".", 1)[0]}
        for k in keys:
            idx.setdefault(k, []).append(it)
    return idx


def _lifecycle(rec: dict, phase: str, as_of: date, near: int) -> tuple[str, str]:
    if phase < "P4":
        return "UNKNOWN", "Lifecycle unknown: version and EOL fields are ignored before P4"
    eol = rec.get("eol_date")
    if not isinstance(eol, str) or eol == "UNKNOWN":
        return "UNKNOWN", "Lifecycle unknown: no end-of-support date (never read as supported)"
    end = date.fromisoformat(eol[:10])
    if end < as_of:
        return "EOL_PASSED", f"End of support {end.isoformat()} has passed"
    if end <= as_of + timedelta(days=near):
        return "EOL_NEAR", f"End of support {end.isoformat()} is within {near} days"
    return "IN_SUPPORT", f"In support until {end.isoformat()}"


def _enrich(enr: dict, country: str, comps: list[dict], gaps: list[dict], alert_resources: list[str]) -> dict:
    if enr.get("country") != country:
        raise ValueError(f"enrichment for {enr.get('country')} passed to the {country} view")
    as_of = date.fromisoformat(enr["as_of"])
    near = int(enr.get("near_eol_days", NEAR_EOL_DAYS))
    phase = {s["kind"]: s["phase"] for s in enr["sources"]}
    known = {c["resource_id"] for c in comps}
    counts = {"assets": 0, "no_asset": 0, "eol_passed": 0, "eol_near": 0, "lifecycle_unknown": 0, "located": 0,
              "alerting_no_defined_alert": 0, "defined_alert_orphans": 0}
    extra: dict[str, Any] = {"as_of": enr["as_of"], "near_eol_days": near, "sources": list(enr["sources"]),
                             "lifecycle_note": LIFECYCLE_NOTE}
    assets, locs, rules = enr.get("assets"), enr.get("locations"), enr.get("defined_alerts")
    a_idx = _index(assets or [], "hostname")
    l_idx = _index(locs or [], "resource_id")
    r_idx = _index(rules or [], "target")
    for c in comps:
        rid = c["resource_id"]
        if assets is not None:
            found = a_idx.get(rid, [])
            c["asset"], c["lifecycle"] = None, None
            if len(found) > 1:
                gaps.append({"code": "ASSET_AMBIGUOUS", "subject": rid, "label": "UNKNOWN",
                             "text": f"{len(found)} asset records match {rid}: "
                                     f"{', '.join(sorted(f['record']['inventory_id'] for f in found))}"})
            elif not found:
                counts["no_asset"] += 1
                gaps.append({"code": "COMPONENT_NO_ASSET", "subject": rid, "label": "UNKNOWN",
                             "text": f"{rid} has no asset record in the inventory"})
            else:
                rec, prov = found[0]["record"], found[0]["provenance"]
                counts["assets"] += 1
                c["asset"] = {k: rec.get(k) for k in ("inventory_id", "hostname", "ip_addresses", "asset_type",
                                                      "environment", "status", "data_center")}
                c["asset"]["match"] = "hostname" if rec["hostname"] == rid else "fqdn first label"
                c["asset"]["provenance"] = dict(prov)
                state, text = _lifecycle(rec, phase.get("inventory", "P1"), as_of, near)
                c["lifecycle"] = {"product": rec.get("product"), "version": rec.get("version"),
                                  "eol_date": (rec.get("eol_date") or "")[:10] or None, "state": state,
                                  "text": text, "label": "UNKNOWN" if state == "UNKNOWN" else "DERIVED",
                                  "used_by_rules": False, "provenance": dict(prov)}
                if c["lifecycle"]["eol_date"] == "UNKNOWN":
                    c["lifecycle"]["eol_date"] = None
                key = {"EOL_PASSED": "eol_passed", "EOL_NEAR": "eol_near", "UNKNOWN": "lifecycle_unknown"}.get(state)
                if key:
                    counts[key] += 1
                    code = {"eol_passed": "LIFECYCLE_EOL_PASSED", "eol_near": "LIFECYCLE_EOL_NEAR",
                            "lifecycle_unknown": "LIFECYCLE_UNKNOWN"}[key]
                    who = f"{rid} ({rec.get('product') or 'product unknown'} {rec.get('version') or ''})".replace(" )", ")")
                    gaps.append({"code": code, "subject": rid, "label": c["lifecycle"]["label"],
                                 "text": f"{who}: {text}"})
        if locs is not None:
            found = l_idx.get(rid, [])
            c["location"] = None
            if len(found) == 1:
                rec = found[0]["record"]
                counts["located"] += 1
                c["location"] = {k: rec.get(k) for k in ("platform_id", "platform_type", "cluster", "site")}
                c["location"]["provenance"] = dict(found[0]["provenance"])
        if rules is not None:
            c["defined_alert_rules"] = sorted(r["record"]["tool_rule_id"] for r in r_idx.get(rid, []))
    if assets is not None:
        extra["assets_not_in_catalogue"] = sorted(
            {a["record"]["inventory_id"]: a["record"]["hostname"] for a in assets
             if a["record"]["hostname"] not in known and a["record"]["hostname"].split(".", 1)[0] not in known}.items())
        extra["assets_not_in_catalogue"] = [{"inventory_id": i, "hostname": h} for i, h in extra["assets_not_in_catalogue"]]
    if rules is not None:
        orphans = []
        for r in rules:
            t = r["record"].get("target")
            if not t or (t not in known and t.split(".", 1)[0] not in known):
                orphans.append(r["record"]["tool_rule_id"])
                gaps.append({"code": "DEFINED_ALERT_ORPHAN", "subject": r["record"]["tool_rule_id"],
                             "label": "UNKNOWN", "text": f"Defined alert {r['record']['tool_rule_id']} targets "
                                                         f"{t!r}, which is not in the catalogue (MC-9)" if t else
                             f"Defined alert {r['record']['tool_rule_id']} has no target (MC-9)"})
        counts["defined_alert_orphans"] = len(orphans)
        extra["defined_alert_orphans"] = sorted(orphans)
        for rid in alert_resources:
            if rid not in r_idx:
                counts["alerting_no_defined_alert"] += 1
                gaps.append({"code": "ALERTING_RESOURCE_NO_DEFINED_ALERT", "subject": rid, "label": "UNKNOWN",
                             "text": f"{rid} raises alerts but no defined alert rule targets it"})
    return {"enrichment": extra, **counts}


def sample_enrichment(country: str, as_of: date | datetime, *, lifecycle_preview: bool = False) -> dict | None:
    """Enrichment from the bundled synthetic samples of one country, or None. The inventory is read at phase P1,
    so lifecycle shows UNKNOWN (MR-8). ``lifecycle_preview=True`` reads it at P4 for an explicit preview only;
    the portal must not switch it on before P4 is approved."""
    from cmon.intake import intake_samples, load_mapping, normalise
    found: dict[str, Any] = {}
    for s in intake_samples(country)["samples"]:
        m = load_mapping(s["mapping"])
        key = {v: k for k, v in _KINDS.items()}.get(m.kind)
        if key:
            found[key] = normalise(m, s["rows"], phase="P4" if key == "inventory" and lifecycle_preview else "P1")
    return build_enrichment(country, as_of, **found) if found else None


# --- administrator-managed KB: the single read interface (kb-contract v2 section 4) ------------------------------
_STORE = None


def configure(store) -> None:
    """Set the deployment's knowledge store (``cmon.kb.model.KnowledgeStore``), or None for no KB."""
    global _STORE
    _STORE = store


def active(country: str):
    """``ActiveKB`` for the country's ACTIVE version, or None (no store or no active version): today's no-KB
    behaviour, so ``reference=None`` stays valid everywhere."""
    if _STORE is None:
        return None
    from cmon.kb.model import active_kb
    return active_kb(_STORE, country)
