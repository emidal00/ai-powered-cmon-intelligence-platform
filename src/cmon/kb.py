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
            alert_resources: Iterable[str] = ()) -> dict:
    """One country's Knowledge Base as ``cmon.kb/1`` JSON. ``alert_resources``: resource IDs seen in that
    country's alerts (optional); one that is not in the catalogue is a MISSING edge."""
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
    edges.sort(key=lambda e: (e["status"], e["from"], e["to"] or "", e["type"] or ""))
    gaps.sort(key=lambda g: (g["code"], g["subject"]))
    count = {s: sum(1 for e in edges if e["status"] == s) for s in ("DOCUMENTED", "INFERRED", "MISSING")}
    return {"schema": SCHEMA, "country": country, "catalogue_ref": cat.version_line if cat else None,
            "versions": list(reference.versions()), "read_only": True,
            "applications": apps, "components": comps, "edges": edges, "gaps": gaps,
            "counts": {"applications": len(apps), "components": len(comps), "documented": count["DOCUMENTED"],
                       "inferred": count["INFERRED"], "missing": count["MISSING"], "gaps": len(gaps)}}
