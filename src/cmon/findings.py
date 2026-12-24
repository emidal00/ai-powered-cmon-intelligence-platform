"""Shared finding schema ``cmon.finding/1`` (contracts 7.1) for the noise and alert-gaps modules.

Standard library only; deterministic. A finding is a plain dict so both modules, the CSV export and the
API share one shape. ``finding_key`` is stable across windows (used for feedback); ``finding_id`` names
one instance in one window. Recommendations are never automatic.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable, Mapping

SCHEMA = "cmon.finding/1"
MODULES = ("noise", "alert-gaps")
METHODS = ("RULE-BASED", "STATISTICAL")
CONFIDENCE_RANK = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
ASSESSMENT_CLASSES = ("CONFIRMED_GAP", "POTENTIAL_GAP", "MISSING_KNOWLEDGE", "INSUFFICIENT_EVIDENCE")
ACTION_KINDS = ("review", "tune", "add_monitoring", "consolidate", "investigate")
EVIDENCE_KINDS = ("alert", "group", "episode", "rule", "kb", "heartbeat")
KNOWLEDGE_BASES = ("NONE", "PARTIAL", "FULL")
SCOPE_FIELDS = ("application_ids", "resource_ids", "sources", "rule_ids", "group_ids")
CAPABILITY_STATUS = ("available", "limited", "unavailable")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def scope(**fields: Iterable[str]) -> dict[str, list[str]]:
    unknown = set(fields) - set(SCOPE_FIELDS)
    if unknown:
        raise ValueError(f"unknown scope fields: {sorted(unknown)}")
    return {f: sorted(set(fields.get(f, ()))) for f in SCOPE_FIELDS}


def finding_key(type_: str, country: str, scope_: Mapping[str, Iterable[str]], rule_version: str) -> str:
    refs = sorted(f"{f}:{r}" for f in SCOPE_FIELDS for r in scope_.get(f, ()))
    return _sha("|".join([type_, country.upper(), ";".join(refs), rule_version]))[:16]


def window_hash(window: Mapping[str, Any] | None) -> str:
    w = window or {}
    return _sha(json.dumps({k: w.get(k) for k in ("preset", "from", "to", "as_of")}, sort_keys=True))[:8]


def evidence(kind: str, ref: str, *, version: str | None = None, label: str = "OBSERVED", text: str = "",
             refs: Iterable[str] = (), code: str | None = None) -> dict[str, Any]:
    if kind not in EVIDENCE_KINDS:
        raise ValueError(f"unknown evidence kind {kind!r}")
    return {"kind": kind, "ref": ref, "version": version,
            "statement": {"label": label, "text": text, "refs": list(refs), "code": code}}


def recommendation(text: str, action_kind: str) -> dict[str, Any]:
    if action_kind not in ACTION_KINDS:
        raise ValueError(f"unknown action_kind {action_kind!r}")
    return {"text": text, "action_kind": action_kind, "automatic": False}


def capability(analysis: str, status: str, reason: str) -> dict[str, str]:
    if status not in CAPABILITY_STATUS:
        raise ValueError(f"unknown capability status {status!r}")
    return {"analysis": analysis, "status": status, "reason": reason}


def make_finding(*, module: str, type_: str, country: str, scope_: Mapping[str, Iterable[str]], title: str,
                 evidence_: list[dict[str, Any]], method: str, confidence: str, recommendation_: dict[str, Any],
                 window: Mapping[str, Any] | None, knowledge_basis: str, rule_version: str,
                 assessment_class: str | None = None, estimate: Mapping[str, Any] | None = None,
                 **extra: Any) -> dict[str, Any]:
    """One validated ``cmon.finding/1`` dict. ``extra`` adds module fields (for example ``affected``,
    ``potential_impact``, ``missing_information``) after the schema fields."""
    sc = scope(**{k: v for k, v in scope_.items()})
    key = finding_key(type_, country, sc, rule_version)
    f = {"schema": SCHEMA, "finding_key": key, "finding_id": f"{key}-{window_hash(window)}", "module": module,
         "type": type_, "country": country.upper(), "scope": sc, "title": title, "evidence": evidence_,
         "method": method, "confidence": confidence, "assessment_class": assessment_class,
         "recommendation": recommendation_, "estimate": dict(estimate) if estimate else None,
         "window": dict(window) if window else None, "knowledge_basis": knowledge_basis,
         "rule_version": rule_version, **extra}
    validate(f)
    return f


def validate(f: Mapping[str, Any]) -> None:
    """Raise ValueError when ``f`` breaks a cmon.finding/1 field rule."""
    problems = []
    if f.get("module") not in MODULES:
        problems.append("module")
    if f.get("method") not in METHODS:
        problems.append("method")
    if f.get("confidence") not in CONFIDENCE_RANK:
        problems.append("confidence")
    if f.get("knowledge_basis") not in KNOWLEDGE_BASES:
        problems.append("knowledge_basis")
    ev = f.get("evidence") or []
    if not ev:
        problems.append("evidence: at least one item")
    for e in ev:
        if e.get("kind") not in EVIDENCE_KINDS or not e.get("ref"):
            problems.append("evidence item")
        if e.get("kind") in ("kb", "rule") and not e.get("version"):
            problems.append("evidence: KB and rule references carry a version")
    rec = f.get("recommendation") or {}
    if rec.get("automatic") is not False or rec.get("action_kind") not in ACTION_KINDS or not rec.get("text"):
        problems.append("recommendation")
    ac = f.get("assessment_class")
    if f.get("module") == "alert-gaps" and ac not in ASSESSMENT_CLASSES:
        problems.append("assessment_class required for alert-gaps")
    if f.get("module") == "noise" and ac is not None:
        problems.append("assessment_class is null for noise")
    if set(f.get("scope", {})) != set(SCOPE_FIELDS):
        problems.append("scope")
    if problems:
        raise ValueError(f"invalid {SCHEMA} finding {f.get('finding_key')}: {', '.join(problems)}")


def sort_findings(findings: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Contracts 7.1 order: (type, -confidence rank, finding_key)."""
    return sorted(findings, key=lambda f: (f["type"], -CONFIDENCE_RANK[f["confidence"]], f["finding_key"]))
