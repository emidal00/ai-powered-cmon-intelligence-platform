"""Builders for small synthetic reference documents used by the Dev-2 tests (Tala).

All names are invented and generic (``ZZ``/``ZY`` countries, ``c-*`` components),
so the tests exercise the rules rather than the demonstration scenario.
"""

from __future__ import annotations

import copy
from typing import Iterable

APPROVAL = {"status": "APPROVED", "submitted_by": "Submitter One (synthetic)",
            "validated_by": "Validator Two (synthetic)", "approved_by": "Approver Three (synthetic)",
            "approved_at": "2026-01-01T00:00:00Z", "change_reason": "synthetic test data"}


def app(aid: str, crit: str = "TIER2", dictionary: str | None = None, facing: bool = False,
        fields: Iterable[dict] = ()) -> dict:
    return {"application_id": aid, "name": f"{aid} (synthetic)", "criticality": crit, "customer_facing": facing,
            "owner_team": f"Team {aid}", "oncall_ref": "oncall-" + aid.lower(), "dictionary_id": dictionary,
            "customer_impact_evidence_fields": list(fields)}


def comp(rid: str, apps: Iterable[str], category: str = "application", role: str = "other",
         monitored_by: Iterable[str] = ("mon-a",), owner: str | None = "Team owner", oncall: str | None = "oncall-team",
         dc: str = "") -> dict:
    return {"resource_id": rid, "name": rid, "category": category, "role": role, "data_center": dc,
            "application_ids": list(apps), "owner_team": owner, "oncall_ref": oncall,
            "monitored_by": list(monitored_by)}


def catalogue(country: str, apps: list[dict], comps: list[dict], edges: Iterable[tuple] = (), version: int = 1,
              services: Iterable[dict] = ()) -> dict:
    return {"schema": "cmon.catalogue/1", "country": country, "version": version, "approval": copy.deepcopy(APPROVAL),
            "data_centers": [], "applications": apps, "business_services": list(services), "components": comps,
            "dependencies": [{"from": f, "to": t, "type": ty} for f, t, ty in edges]}


def dictionary(did: str, country: str, conditions: Iterable[dict] = (), synonyms: dict | None = None,
               noise: Iterable[str] = (), problem: Iterable[dict] = (), recovery: Iterable[dict] = ()) -> dict:
    return {"schema": "cmon.dictionary/1", "dictionary_id": did, "country": country, "version": 1,
            "owner": {"team": "Owner team", "contact_ref": "team-owner"}, "approval": copy.deepcopy(APPROVAL),
            "synonyms": dict(synonyms or {}), "noise_words": list(noise), "problem_phrases": list(problem),
            "recovery_phrases": list(recovery), "conditions": list(conditions)}


def cond(cid: str, cls: str, tokens: list[list[str]], categories: Iterable[str] = (), codes: Iterable[str] = (),
         hint: str | None = None) -> dict:
    d = {"condition_id": cid, "name": cid.replace("_", " "), "condition_class": cls, "match_tokens": tokens}
    if categories:
        d["categories"] = list(categories)
    if codes:
        d["codes"] = list(codes)
    if hint:
        d["cause_hint"] = hint
    return d


def sources(country: str, rows: Iterable[tuple]) -> dict:
    return {"schema": "cmon.sources/1", "country": country, "version": 1, "approval": copy.deepcopy(APPROVAL),
            "sources": [{"source_id": s, "expected_reporting_interval_minutes": m, "stateless": st}
                        for s, m, st in rows]}


def global_policies(quiet: int = 15, min_sev: str = "critical") -> dict:
    return {"schema": "cmon.policies/1", "scope": "GLOBAL", "approval": copy.deepcopy(APPROVAL),
            "policies": [{"policy_id": "POL-GLOBAL", "version": 1, "level": "global", "quiet_period_minutes": quiet,
                          "confirmation_required": False, "confirmation_min_severity": min_sev,
                          "generic_check_confirms": False}]}


def policies(country: str, rows: Iterable[dict]) -> dict:
    return {"schema": "cmon.policies/1", "scope": country, "approval": copy.deepcopy(APPROVAL), "policies": list(rows)}


def ack(enabled: bool = True, max_severity: str = "MAJOR", **kw) -> dict:
    return {"enabled": enabled, "max_severity": max_severity, **kw}


def profile(pid: str, application: str, acknowledgement: dict | None = None, follow_up: dict | None = None) -> dict:
    d = {"profile_id": pid, "application": application, "acknowledgement": acknowledgement or ack()}
    if follow_up is not None:
        d["follow_up"] = follow_up
    return d


def review_profiles(country: str | None, rows: Iterable[dict], version: int = 1) -> dict:
    d = {"schema": "cmon.review_profiles/1", "file": "review_profiles", "version": version,
         "approved_by_role": "Service owner (synthetic)", "approval": copy.deepcopy(APPROVAL), "profiles": list(rows)}
    if country is not None:
        d["country"] = country
    return d


def global_profiles(max_severity: str = "WARNING", **ack_kw) -> dict:
    return review_profiles(None, [profile("RP-GLOBAL", "*", ack(True, max_severity, **ack_kw))])
