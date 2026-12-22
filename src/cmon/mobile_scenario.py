"""The synthetic mobile banking demonstration as data (interface I-15).

``load_bundle(snapshot, variant)`` returns the alerts, heartbeats, per-country
reference data and per-country ``as_of`` for one snapshot (T1 or T2) of the
scenario in docs/next-phase/demonstration-scenario.md, optionally with a
variant applied.

Everything scenario-specific lives in JSON files under
``cmon/scenarios/mobile_banking/`` and ``cmon/reference_data/``. A variant is a
declarative patch (``variants/<NAME>.json``) applied by the generic operations
below; this module contains no scenario names, IDs or expected answers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from cmon.models import Alert, Heartbeat, alert_from_dict, heartbeat_from_dict
from cmon.reference import ReferenceData, default_reference_root, load_country_reference

SCENARIO_DIR = Path(__file__).resolve().parent / "scenarios" / "mobile_banking"
BASE = "base"

_VARIANT_OPS = ("variant", "description", "evaluate_at", "remove_alert_ids", "keep_only_alert_ids", "add_alerts",
                "retime", "set_attributes", "catalogue", "policies", "sources", "aliases", "coverage_start", "drop_heartbeats",
                "add_heartbeats")


@dataclass(frozen=True)
class Bundle:
    alerts: tuple[Alert, ...]
    heartbeats: tuple[Heartbeat, ...]
    reference: Mapping[str, ReferenceData]
    as_of: Mapping[str, datetime]
    snapshot: str = ""
    variant: str = BASE
    # Optional per-country start of the supplied data (SD-3 K3, W6d-Q7): pass to analyse(coverage_start=...).
    coverage_start: Mapping[str, datetime] | None = None


def _ts(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def snapshots(scenario_dir: Path = SCENARIO_DIR) -> dict[str, Any]:
    return _read(scenario_dir / "snapshots.json")


def variants(scenario_dir: Path = SCENARIO_DIR) -> tuple[str, ...]:
    """Names of the variant files (catalogue replacement files are not variants)."""
    return tuple(sorted(p.stem for p in (scenario_dir / "variants").glob("*.json")
                        if "variant" in _read(p)))


def variant_spec(name: str, scenario_dir: Path = SCENARIO_DIR) -> dict[str, Any]:
    path = scenario_dir / "variants" / f"{name}.json"
    if not path.is_file():
        raise ValueError(f"unknown variant {name!r}; known: {', '.join(variants(scenario_dir))}")
    spec = _read(path)
    extra = set(spec) - set(_VARIANT_OPS)
    if extra:
        raise ValueError(f"{path.name}: unknown operation(s) {', '.join(sorted(extra))}")
    return spec


def apply_variant(alert_docs: list[dict], heartbeat_docs: list[dict], spec: Mapping[str, Any]
                  ) -> tuple[list[dict], list[dict]]:
    """Apply a declarative variant patch to raw alert and heartbeat documents (generic operations only)."""
    alerts = [dict(a) for a in alert_docs]
    beats = [dict(h) for h in heartbeat_docs]
    known = {a["alert_id"] for a in alerts}

    def check(ids, op):
        missing = sorted(set(ids) - known)
        if missing:
            raise ValueError(f"variant {spec.get('variant')}: {op} names unknown alert(s) {', '.join(missing)}")

    if "keep_only_alert_ids" in spec:
        check(spec["keep_only_alert_ids"], "keep_only_alert_ids")
        keep = set(spec["keep_only_alert_ids"])
        alerts = [a for a in alerts if a["alert_id"] in keep]
    if "remove_alert_ids" in spec:
        check(spec["remove_alert_ids"], "remove_alert_ids")
        drop = set(spec["remove_alert_ids"])
        alerts = [a for a in alerts if a["alert_id"] not in drop]
    for aid, ts in spec.get("retime", {}).items():
        check([aid], "retime")
        for a in alerts:
            if a["alert_id"] == aid:
                a["timestamp"] = ts
    for aid, attrs in spec.get("set_attributes", {}).items():
        check([aid], "set_attributes")
        for a in alerts:
            if a["alert_id"] == aid:
                a["attributes"] = {**dict(a.get("attributes") or {}), **attrs}
    alerts.extend(dict(a) for a in spec.get("add_alerts", []))
    for rule in spec.get("drop_heartbeats", []):
        after = _ts(rule["after"])
        beats = [h for h in beats if not (h["country"] == rule["country"] and h["source"] == rule["source"]
                                          and _ts(h["timestamp"]) > after
                                          and ("resource_id" not in rule or h["resource_id"] == rule["resource_id"]))]
    beats.extend(dict(h) for h in spec.get("add_heartbeats", []))
    return alerts, beats


def load_bundle(snapshot: str, variant: str = BASE, *, scenario_dir: Path = SCENARIO_DIR,
                reference_root: Path | None = None) -> Bundle:
    """Alerts, heartbeats, reference data and per-country ``as_of`` for one snapshot and variant."""
    snaps = snapshots(scenario_dir)
    if snapshot not in snaps:
        raise ValueError(f"unknown snapshot {snapshot!r}; known: {', '.join(sorted(snaps))}")
    snap = snaps[snapshot]
    alert_docs = _read(scenario_dir / "alerts.json")
    beat_docs = _read(scenario_dir / "heartbeats.json")
    catalogue_override: dict[str, Path] = {}
    policies_override: dict[str, Path] = {}
    sources_override: dict[str, Path] = {}
    aliases_override: dict[str, Path] = {}
    coverage = dict(snap.get("coverage_start") or {})
    if variant != BASE:
        spec = variant_spec(variant, scenario_dir)
        alert_docs, beat_docs = apply_variant(alert_docs, beat_docs, spec)
        catalogue_override = {c: scenario_dir / "variants" / f for c, f in spec.get("catalogue", {}).items()}
        policies_override = {c: scenario_dir / "variants" / f for c, f in spec.get("policies", {}).items()}
        sources_override = {c: scenario_dir / "variants" / f for c, f in spec.get("sources", {}).items()}
        aliases_override = {c: scenario_dir / "variants" / f for c, f in spec.get("aliases", {}).items()}
        coverage.update(spec.get("coverage_start", {}))
    alerts = [alert_from_dict(d) for d in alert_docs]
    if snap.get("cutoff"):
        cutoff = _ts(snap["cutoff"])
        alerts = [a for a in alerts if a.timestamp <= cutoff]
    alerts.sort(key=lambda a: (a.timestamp, a.alert_id))
    beats = sorted((heartbeat_from_dict(d) for d in beat_docs),
                   key=lambda h: (h.country, h.resource_id, h.source, h.timestamp))
    root = Path(reference_root) if reference_root else default_reference_root()
    countries = sorted({a.country for a in alerts})
    reference = {c: load_country_reference(root, c, catalogue_path=catalogue_override.get(c),
                                           policies_path=policies_override.get(c),
                                           sources_path=sources_override.get(c),
                                           aliases_path=aliases_override.get(c)) for c in countries
                 if (root / c).is_dir()}
    as_of = {c: _ts(t) for c, t in snap["as_of"].items() if c in countries}
    starts = {c: _ts(t) for c, t in sorted(coverage.items()) if c in countries}
    return Bundle(tuple(alerts), tuple(beats), reference, as_of, snapshot, variant, starts or None)
