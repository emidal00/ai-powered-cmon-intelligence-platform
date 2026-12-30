"""WS1 noise detection: ``cmon.noise/1`` (contracts 7.2; ws1-noise-spec N-1..N-19) for one country's window.

Standard library only; deterministic; no network. It never regroups: groups, episodes and situations
come only from ``analyse()`` (via ``report_to_dict`` and ``progressive_view``). It only recommends:
nothing is suppressed, acknowledged, closed or delayed, and ``recommendation.automatic`` is always false.

Finding types (one ``cmon.finding/1`` each, ``module`` "noise"), all RULE-BASED:

* DUPLICATE: one per problem group with 2+ alerts; value = alerts - 1; total D = P - G.
* REPETITIVE: one per (resource, condition key) with 2+ episodes, else per episode with 2+ problem groups.
* STORM: every maximal interval where a sliding ``storm_span`` holds ``storm_min_alerts``+ problem alerts.
* FLAPPING: one per episode the lifecycle marks flapping (R1.20).
* SELF_RECOVERED: one per non-flapping episode ending in an engine-paired recovery with no ledger action
  (no ledger: "no action check: ledger not read"); "recovery confirmed"
  only when the lifecycle validated it (V1-V5), otherwise "recovery reported, not confirmed".
* FALSE_POSITIVE_CANDIDATE ("potentially non-actionable"): below CRITICAL, not mandatory escalation,
  every problem group recovered within ``fp_transient_max``, no impact evidence field, MONITOR or NO
  ACTION. LOW; MEDIUM with 3+ such episodes on the key; HIGH needs approved feedback (not built).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Iterable, Mapping

from cmon import findings as F
from cmon.models import Severity

SCHEMA = "cmon.noise/1"
RULE_VERSION = "noise-v1"
TYPES = ("DUPLICATE", "FALSE_POSITIVE_CANDIDATE", "FLAPPING", "REPETITIVE", "SELF_RECOVERED", "STORM")
UNKNOWN_IMPACT = {"label": "UNKNOWN", "criticality": None,
                  "text": "Potential impact UNKNOWN: no catalogue entry for the affected component"}
_CRIT = {"low": 1, "medium": 2, "high": 3, "critical": 4}


@dataclass(frozen=True)
class NoiseConfig:
    """ws1-noise-spec section 1 parameters; storm default confirmed by Adam (20 in 5 min, one country)."""
    storm_min_alerts: int = 20
    storm_span: timedelta = timedelta(minutes=5)
    fp_transient_max: timedelta = timedelta(minutes=15)
    fp_link_guard: timedelta = timedelta(minutes=10)  # BR-V5: no KB, FP withheld this close to CRITICAL/CALL

    def to_dict(self) -> dict[str, Any]:
        return {"storm_min_alerts": self.storm_min_alerts,
                "storm_span_minutes": self.storm_span.total_seconds() / 60,
                "fp_transient_max_minutes": self.fp_transient_max.total_seconds() / 60,
                "fp_link_guard_minutes": self.fp_link_guard.total_seconds() / 60}


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.isoformat().replace("+00:00", "Z")


def _ts(text: str | None) -> datetime | None:
    return None if text is None else datetime.fromisoformat(text.replace("Z", "+00:00"))


def _mins(td: timedelta) -> str:
    s = int(td.total_seconds())
    return f"{s // 60} min" if s % 60 == 0 else f"{s // 60} min {s % 60} s"


def _crit_rank(c: str | None) -> int:
    return _CRIT.get(str(c).lower(), 0)


class _Ctx:
    def __init__(self, report: Any, reference: Any, view: Mapping[str, Any], d: Mapping[str, Any],
                 window: Mapping[str, Any] | None, cfg: NoiseConfig, ledger: Iterable[Any] | None = None):
        self.report, self.ref, self.view, self.d, self.window, self.cfg = report, reference, view, d, window, cfg
        # Groups with a recorded ledger action (an incident that names them); None: the ledger was not read.
        self.actioned: dict[str, str] | None = None
        if ledger is not None:
            self.actioned = {}
            for en in ledger:
                if getattr(en, "country", report.country) != report.country:
                    continue
                for gid in (getattr(en, "payload", {}) or {}).get("group_ids", ()) or ():
                    self.actioned.setdefault(gid, f"{en.action} on {en.incident_id} (ledger seq {en.seq})")
        self.basis = view["knowledge"]["basis"]
        self.cat = getattr(reference, "catalogue", None)
        self.groups = {g["group_id"]: g for g in d["groups"]}
        self.category_of: dict[str, str] = {}
        for g in d["groups"]:  # first group per resource, as the former scan returned
            self.category_of.setdefault(g["resource_id"], g["category"])
        self.sit_of: dict[str, dict] = {}
        for s in d["situations"]:
            for gid in s["group_ids"]:
                self.sit_of[gid] = s
        self.mandatory = {a.situation.situation_key for a in report.assessments if a.mandatory_call}
        self.withheld: list[dict] = []  # BR-V5 FP labels withheld, with the reason
        self.fp_keys: list[dict] = []  # R-6: FP candidates presented per key (detection unchanged)

    def protected(self, gids: Iterable[str]) -> str | None:
        """Why these groups may never be noise-actioned (None: they may): CRITICAL, mandatory, CALL."""
        for gid in sorted(gids):
            if self.groups[gid]["max_severity"].upper() == "CRITICAL":
                return "it has a CRITICAL alert"
            s = self.sit_of.get(gid)
            if s is not None and s["situation_key"] in self.mandatory:
                return f"part of mandatory-escalation situation {s['situation_key']}"
            if s is not None and s["recommendation"] == "call_administrator":
                return f"part of CALL situation {s['situation_key']}"
        return None

    def _comp(self, rid: str) -> Any:
        return self.cat.component(rid) if self.cat is not None else None

    def affected(self, rids: list[str]) -> dict[str, Any]:
        comps, apps = [], {}
        for rid in rids:
            c = self._comp(rid)
            cat_name = self.category_of.get(rid)
            comps.append({"resource_id": rid, "name": c.name if c else None, "category": cat_name,
                          "mapped": c is not None})
            if c is not None:
                for a in self.cat.applications_of(rid):
                    apps[a.application_id] = a
        return {"application_ids": sorted(apps), "applications": [apps[k].name for k in sorted(apps)],
                "components": comps}

    def impact(self, rids: list[str]) -> dict[str, Any]:
        mapped = [r for r in rids if self._comp(r) is not None]
        if not mapped:
            return dict(UNKNOWN_IMPACT)
        crit = max((self.cat.criticality_of(r) for r in mapped), key=_crit_rank)
        apps = sorted({a.name for r in mapped for a in self.cat.applications_of(r)})
        return {"label": "potential (from knowledge)", "criticality": crit,
                "text": f"Potential impact (from knowledge): {', '.join(apps) or 'no application'}, criticality "
                        f"{crit}. Customer impact UNKNOWN unless a named evidence field supports it"}

    def missing(self, rids: list[str]) -> list[dict[str, Any]]:
        off = [r for r in rids if self._comp(r) is None]
        if self.cat is None:
            return [{"label": "UNKNOWN", "code": "MAP", "refs": off,
                     "text": "Knowledge missing: catalogue. Affected application and potential impact are UNKNOWN"}]
        if off:
            return [{"label": "UNKNOWN", "code": "MAP", "refs": off,
                     "text": f"Not in catalogue {self.cat.ref}: {', '.join(off)}; application and impact UNKNOWN"}]
        return []

    def finding(self, type_: str, *, rids: Iterable[str], gids: Iterable[str], title: str, evidence: list[dict],
                confidence: str, rec: tuple[str, str], value: int, extra_missing: list[dict] | None = None,
                **extra: Any) -> dict[str, Any]:
        rids, gids = sorted(set(rids)), sorted(set(gids))
        aff = self.affected(rids)
        ev = list(evidence)
        mapped = [r for r in rids if self._comp(r) is not None]
        if mapped:  # N-12: knowledge used for the affected/impact fields is cited with its version
            ev.append(F.evidence("kb", self.cat.ref, version=self.cat.ref, label="DOCUMENTED",
                                 text=f"Catalogue entries for {', '.join(mapped)}", refs=mapped, code="KB"))
        extra.setdefault("noise_candidate", True)
        return F.make_finding(
            module="noise", type_=type_, country=self.report.country,
            scope_={"resource_ids": rids, "group_ids": gids, "sources": _srcs(self, gids),
                    "application_ids": aff["application_ids"]},
            title=title, evidence_=ev, method="RULE-BASED", confidence=confidence,
            recommendation_=F.recommendation(*rec), window=self.window, knowledge_basis=self.basis,
            rule_version=RULE_VERSION, value=value, affected=aff, potential_impact=self.impact(rids),
            missing_information=self.missing(rids) + (extra_missing or []), **extra)


def _srcs(x: _Ctx, gids: Iterable[str]) -> list[str]:
    return sorted({s for g in gids for s in x.groups[g]["sources"]})


def _quote(title: str) -> str:
    return f'"{title}"'


def _alert_title(x: _Ctx, gids: Iterable[str]) -> str:
    """B-3: the alert title operators know (the earliest problem group's lead title), never an internal
    condition key such as "tokens:gi link"."""
    gs = sorted((x.groups[g] for g in gids if g in x.groups and x.groups[g]["kind"] != "recovery"),
                key=lambda g: (g["first_seen"], g["group_id"]))
    return _quote(gs[0]["lead_title"]) if gs else "the alert"


def _group_ev(g: Mapping[str, Any], text: str, code: str) -> dict[str, Any]:
    return F.evidence("group", g["group_id"], text=text, refs=sorted(g["alert_ids"]), code=code)


# --- detectors (ws1-noise-spec section 2) -------------------------------------------------------------

def _duplicates(x: _Ctx) -> list[dict]:
    out = []
    for g in sorted((g for g in x.d["groups"] if g["kind"] != "recovery" and g["problem_count"] > 1),
                    key=lambda g: g["group_id"]):
        n, srcs = g["problem_count"], g["sources"]
        if len(srcs) > 1:
            rec = (f"{len(srcs)} sources ({', '.join(srcs)}) report the same alert {_quote(g['lead_title'])} on "
                   f"{g['resource_id']}: "
                   f"review for consolidation", "consolidate")
        else:
            rec = (f"Source {srcs[0]} repeats {_quote(g['lead_title'])} on {g['resource_id']} {n} times: review its "
                   f"re-notification", "consolidate")
        text = (f"{n} problem alerts grouped as duplicates on {g['resource_id']} from {len(srcs)} source(s) "
                f"between {g['first_seen'][11:16]} and {g['last_seen'][11:16]}")
        sit = x.sit_of.get(g["group_id"])
        extra: dict[str, Any] = {}
        if sit is not None and sit["recommendation"] == "call_administrator":
            # B-1: still listed (no evidence lost), but not noise and not a saving
            rec = (f"No notification change: duplicates of active CALL incident {sit['situation_key']}",
                   "review")
            extra = {"noise_candidate": False, "label": "duplicates of an active CALL incident; no notification change",
                     "situation_key": sit["situation_key"]}
        out.append(x.finding("DUPLICATE", rids=[g["resource_id"]], gids=[g["group_id"]], title=text,
                             evidence=[_group_ev(g, text, "DUP")], confidence="HIGH", rec=rec, value=n - 1,
                             cross_source=len(srcs) > 1, **extra))
    return out


def _repetitive(x: _Ctx) -> list[dict]:
    """Key level first: one finding per (resource, condition key) with 2+ episodes, using the engine's
    recurrence key (progressive.episode_key_map; works with no dictionary). An episode with 2+ problem
    groups gets its own finding only when its key has no key-level finding (one finding per episode).
    BR-V1: flapping episodes are left to FLAPPING and never counted here."""
    from cmon.progressive import episode_key_map
    eps = {e["episode_id"]: e for e in x.d["episodes"]}
    keymap = episode_key_map(x.d)
    by_key: dict[tuple[str, str], list[dict]] = {}
    for eid, k in keymap.items():
        if eps[eid]["flapping"]:  # BR-V1: a flapping episode is reported once, as FLAPPING
            continue
        by_key.setdefault(k, []).append(eps[eid])
    out, covered = [], set()
    for (rid, ckey), es in sorted(by_key.items()):
        if len(es) < 2:
            continue
        es = sorted(es, key=lambda e: (e["first_problem_at"], e["episode_id"]))
        covered |= {e["episode_id"] for e in es}
        gids = sorted({g for e in es for g in e["problem_group_ids"]})
        cond = _alert_title(x, gids)
        text = f"{cond} on {rid} raised in {len(es)} separate episodes in the window"
        ev = [F.evidence("episode", e["episode_id"], text=f"episode from {e['first_problem_at'][11:16]}",
                         refs=sorted(e["problem_group_ids"]), code="RKEY") for e in es]
        out.append(x.finding("REPETITIVE", rids=[rid], gids=gids, title=text, evidence=ev, confidence="HIGH",
                             value=len(es), basis="episodes on one key", condition_key=ckey,
                             rec=(f"Investigate the recurring {cond} on {rid}: it cleared and returned "
                                  f"{len(es) - 1} time(s)", "investigate")))
    for e in sorted((e for e in eps.values() if len(e["problem_group_ids"]) > 1 and e["episode_id"] not in covered
                     and not e["flapping"]),
                    key=lambda e: e["episode_id"]):
        gs = sorted(e["problem_group_ids"])
        cond = _alert_title(x, gs)
        text = (f"{cond} on {e['resource_id']} raised {len(gs)} problem groups in one episode "
                f"({e['first_problem_at'][11:16]}-{e['last_problem_at'][11:16]})")
        out.append(x.finding("REPETITIVE", rids=[e["resource_id"]], gids=gs, title=text,
                             evidence=[F.evidence("episode", e["episode_id"], text=text, refs=gs, code="REP")],
                             confidence="HIGH", value=len(gs), basis="groups in one episode",
                             condition_key=keymap[e["episode_id"]][1],
                             rec=(f"Review why {cond} on {e['resource_id']} re-raises within one open problem",
                                  "review")))
    return out


def _problem_alerts(x: _Ctx) -> list[tuple[datetime, str, str]]:
    rec_ids = {c.alert_id for g in x.report.groups for c in g.classifications
               if str(getattr(c.event_type, "value", c.event_type)).lower() == "recovery"}
    return sorted(((a.timestamp, a.alert_id, g.group_id) for g in x.report.groups if not g.is_recovery
                   for a in g.alerts if a.alert_id not in rec_ids), key=lambda t: (t[0], t[1]))


def _storms(x: _Ctx) -> list[dict]:
    cfg, alerts = x.cfg, _problem_alerts(x)
    spans: list[list[int]] = []
    j = 0
    for i in range(len(alerts)):
        while alerts[i][0] - alerts[j][0] > cfg.storm_span:
            j += 1
        if i - j + 1 >= cfg.storm_min_alerts:
            if spans and j <= spans[-1][1]:
                spans[-1][1] = i  # overlapping spans merge into one storm
            else:
                spans.append([j, i])
    out = []
    w_from = _ts((x.window or {}).get("from"))
    for lo, hi in spans:
        part = alerts[lo:hi + 1]
        gids = sorted({t[2] for t in part})
        per_res: dict[str, int] = {}
        for t in part:
            r = x.groups[t[2]]["resource_id"]
            per_res[r] = per_res.get(r, 0) + 1
        top = sorted(per_res.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        sits = sorted({x.sit_of[g]["situation_key"] for g in gids if g in x.sit_of})
        edge = w_from is not None and part[0][0] - w_from < cfg.storm_span
        text = (f"Alert storm: {len(part)} problem alerts {_iso(part[0][0])[11:16]}-{_iso(part[-1][0])[11:16]} "
                f"on {len(per_res)} resource(s), touching {len(sits)} situation(s)"
                + ("; may continue before the window start" if edge else ""))
        ev = [F.evidence("alert", t[1], text=_iso(t[0]), refs=[t[2]], code="STORM") for t in part]
        out.append(x.finding("STORM", rids=per_res, gids=gids, title=text, evidence=ev, confidence="HIGH",
                             value=len(part), start=_iso(part[0][0]), end=_iso(part[-1][0]),
                             # B-9: every alert ID of the storm, in time order, with the count, so no ID is hidden
                             alert_ids=[t[1] for t in part], alerts_total=len(part),
                             top_resources=[{"resource_id": r, "alerts": n} for r, n in top], situations=sits,
                             may_continue_before_from=edge,
                             rec=(f"Review the storm's leading situations first: {', '.join(sits[:3]) or 'none'}; "
                                  f"check for a planned change", "investigate")))
    return out


def _fold_storm_duplicates(x: _Ctx, dups: list[dict], storms: list[dict]) -> list[dict]:
    """B-4: a duplicate group whose alerts all fall inside a storm is listed under that storm, not as its
    own DUPLICATE finding (one recommendation for the burst, not one per resource). D = P - G still
    reconciles: summary.duplicates = DUPLICATE values + each storm's ``duplicate_alerts``."""
    keep = []
    for f in dups:
        g = x.groups[f["scope"]["group_ids"][0]]
        home = next((st for st in storms if st["start"] <= _iso(_ts(g["first_seen"]))
                     and _iso(_ts(g["last_seen"])) <= st["end"]), None)
        if home is None:
            keep.append(f)
            continue
        home.setdefault("duplicates", []).append({
            "group_id": g["group_id"], "resource_id": g["resource_id"], "title": g["lead_title"],
            "value": f["value"], "sources": g["sources"], "finding_key": f["finding_key"]})
    for st in storms:
        st["duplicates"] = sorted(st.get("duplicates", []), key=lambda d: (d["resource_id"], d["group_id"]))
        st["duplicate_alerts"] = sum(d["value"] for d in st["duplicates"])
    return keep


def _flapping(x: _Ctx) -> list[dict]:
    """One per flapping episode. The stated cycle count is the one the engine decided on (R1.20):
    recoveries in the flap window before as_of, over the episodes of this key and condition."""
    out = []
    eobj = {e.episode_id: e for e in x.report.episodes}
    for e in sorted((e for e in x.d["episodes"] if e["flapping"]), key=lambda e: e["episode_id"]):
        gids = sorted(e["problem_group_ids"] + e["recovery_group_ids"])
        cond = _alert_title(x, e["problem_group_ids"])
        ob = eobj[e["episode_id"]]
        need, win = ob.flap_rule
        mins = int(win.total_seconds() // 60)
        text = (f"{cond} on {e['resource_id']} is flapping: {ob.flap_cycles} problem-recovery cycles in the "
                f"{mins} min before as_of")
        how = (f"A cycle is counted when a recovery arrives within [as_of - {mins} min, as_of], both ends included; "
               f"{need} or more cycles is flapping (R1.20). The problem came back after recovering "
               f"{e['flap_count']} time(s).")
        out.append(x.finding("FLAPPING", rids=[e["resource_id"]], gids=gids, title=text, confidence="HIGH",
                             evidence=[F.evidence("episode", e["episode_id"], text=f"{text}. {how}", refs=gids,
                                                  code="FLAP")],
                             rec=(f"Investigate the flapping check on {e['resource_id']}", "investigate"),
                             value=ob.flap_cycles, cycles=ob.flap_cycles, recurrences=e["flap_count"],
                             counting=how))
    return out


def _recovered(e: Mapping[str, Any]) -> bool:
    return bool(e["recovery_group_ids"]) and e["state"] in ("RECOVERY_DETECTED", "RECOVERY_VALIDATED")


def _self_recovered(x: _Ctx) -> list[dict]:
    """Non-flapping episodes ending in an engine-paired recovery with no ledger action on their groups.
    Without a ledger the action check is not made, and the finding says so."""
    out = []
    no_ledger = {"label": "UNKNOWN", "code": "LEDGER", "refs": [],
                 "text": "No action check: ledger not read; a recorded action would remove this finding"}
    for e in sorted((e for e in x.d["episodes"] if _recovered(e) and not e["flapping"]),
                    key=lambda e: e["episode_id"]):
        gids = sorted(e["problem_group_ids"] + e["recovery_group_ids"])
        if x.actioned is not None and any(g in x.actioned for g in gids):
            continue  # an analyst acted on it: not a self-recovery
        confirmed = e["state"] == "RECOVERY_VALIDATED"
        dur = _ts(e["recovery_at"]) - _ts(e["first_problem_at"])
        cond = _alert_title(x, e["problem_group_ids"])
        status = "recovery confirmed" if confirmed else "recovery reported, not confirmed"
        action = "with no recorded action" if x.actioned is not None else "(no action check: ledger not read)"
        text = f"{cond} on {e['resource_id']} recovered after {_mins(dur)} {action} ({status})"
        blockers = [{"label": b.get("label", "UNKNOWN"), "text": b.get("text", ""), "code": b.get("code"),
                     "refs": b.get("refs", [])} for b in e.get("blockers", [])]
        why = x.protected(e["problem_group_ids"])
        if why:  # CRITICAL, mandatory escalation or CALL: the recovery is incident evidence, never noise
            rec = (f"No notification change for {cond} on {e['resource_id']} ({why}); record the recovery "
                   f"in the incident", "review")
        elif confirmed:
            rec = (f"Review whether {cond} on {e['resource_id']} needs to notify: it cleared in {_mins(dur)} "
                   f"{action}", "review")
        else:
            rec = (f"Verify the recovery of {cond} on {e['resource_id']} before treating it as noise", "investigate")
        missing = ([] if confirmed else blockers) + ([] if x.actioned is not None else [dict(no_ledger)])
        out.append(x.finding("SELF_RECOVERED", rids=[e["resource_id"]], gids=gids, title=text,
                             evidence=[F.evidence("episode", e["episode_id"], text=f"{e['state_text']}; {status}",
                                                  refs=gids, code="SELF")],
                             confidence="HIGH" if confirmed else "MEDIUM", rec=rec, value=1,
                             extra_missing=missing, status=status, confirmed=confirmed, protected=why,
                             noise_candidate=why is None,
                             label="incident evidence, not noise" if why else "self-recovered noise candidate",
                             action_check="ledger" if x.actioned is not None else "not made: ledger not read",
                             duration_minutes=round(dur.total_seconds() / 60, 1)))
    return out


def _fp_episode(x: _Ctx, e: Mapping[str, Any], rec_first: Mapping[str, datetime]) -> bool:
    gids = e["problem_group_ids"]
    if not gids or e["max_severity"].upper() == "CRITICAL":
        return False
    if e["flapping"]:  # BR-V2: flapping is an unstable condition or threshold to review, not a false alert
        return False
    for gid in gids:
        if gid not in rec_first or rec_first[gid] - _ts(x.groups[gid]["first_seen"]) > x.cfg.fp_transient_max:
            return False
        s = x.sit_of.get(gid)
        if s is None or s["situation_key"] in x.mandatory or s["recommendation"] not in ("monitor", "no_action"):
            return False
        ci = s.get("customer_impact") or {}
        if ci.get("refs") or ci.get("label") not in (None, "UNKNOWN"):
            return False  # an impact evidence field is present
    return x.protected(gids) is None


def _flapping_limited(window: Mapping[str, Any] | None) -> bool:
    mins = _window_minutes(window)
    return mins is not None and mins < 60


def _false_positive_candidates(x: _Ctx) -> list[dict]:
    if _flapping_limited(x.window):  # BR-V6: see capabilities()
        return []
    rec_first: dict[str, datetime] = {}
    for g in x.d["groups"]:
        if g["kind"] == "recovery" and g["linked_group_id"]:
            t = _ts(g["first_seen"])
            rec_first[g["linked_group_id"]] = min(t, rec_first.get(g["linked_group_id"], t))
    eps = sorted((e for e in x.d["episodes"] if _fp_episode(x, e, rec_first)), key=lambda e: e["episode_id"])
    per_key: dict[tuple[str, str | None], int] = {}
    for e in eps:
        k = (e["resource_id"], e["condition_id"])
        per_key[k] = per_key.get(k, 0) + 1
    out = []
    guards = _fp_guards(x) if x.cat is None else []
    keys: dict[tuple[str, str | None], dict[str, Any]] = {}  # R-6: per key, in first-episode order
    for e in eps:
        k = keys.setdefault((e["resource_id"], e["condition_id"]), {"episodes": [], "findings": []})
        k["episodes"].append(e)
    for e in eps:
        gids = sorted(e["problem_group_ids"])
        near = _near_guard(x, e, guards)
        if near is not None:  # BR-V5: nothing is linked; the label is withheld and the reason recorded
            x.withheld.append({"episode_id": e["episode_id"], "resource_id": e["resource_id"], "group_ids": gids,
                               "near_episode_id": near["episode_id"], "near_resource_id": near["resource_id"],
                               "reason": f"within {_mins(x.cfg.fp_link_guard)} of {near['episode_id']} on "
                                         f"{near['resource_id']} ({near['why']}); no KB to rule out a link",
                               "label": "FP label withheld", "linked": False, "method": "RULE-BASED"})
            continue
        cond = _alert_title(x, e["problem_group_ids"])
        on_key = per_key[(e["resource_id"], e["condition_id"])]
        text = (f"Potentially non-actionable: {cond} on {e['resource_id']} ({e['max_severity']}) recovered each "
                f"time within {_mins(x.cfg.fp_transient_max)}; no impact field; MONITOR or NO ACTION")
        out.append(x.finding("FALSE_POSITIVE_CANDIDATE", rids=[e["resource_id"]], gids=gids, title=text,
                             evidence=[F.evidence("episode", e["episode_id"], text=text, refs=gids, code="FP")],
                             confidence="MEDIUM" if on_key >= 3 else "LOW",
                             rec=(f"Review whether this alert needs action: {cond} on {e['resource_id']}", "review"),
                             value=sum(x.groups[g]["problem_count"] for g in gids),
                             label="potentially non-actionable", episodes_on_key=on_key))
        keys[(e["resource_id"], e["condition_id"])]["findings"].append(out[-1])
    x.fp_keys = _fp_candidate_keys(x, keys, rec_first)
    return out


def _fp_candidate_keys(x: _Ctx, keys: Mapping[tuple[str, str | None], Mapping[str, Any]],
                       rec_first: Mapping[str, datetime]) -> list[dict]:
    """Abd R-6 (business-validation §6b): the FP candidates presented per key, the unit an owner decides on
    ("does this alert definition need action?"). The key is the one the per-key LOW/MEDIUM already uses (ws1 §2):
    this country's (resource, condition); the sources that alerted on it are listed. ``episodes`` is the same count
    as the findings' ``episodes_on_key`` (it includes episodes whose label is withheld, BR-V5), so ``level`` always
    equals the findings' confidence. ``median_recovery_min``: per episode, the longest time from a problem group's
    first alert to its first linked recovery (the quantity fp_transient_max bounds). Detection is unchanged; a key
    whose every episode is withheld lists no line."""
    from statistics import median
    rows = []
    for (rid, cond_id), k in keys.items():
        if not k["findings"]:
            continue
        eps = k["episodes"]
        n = len(eps)
        rec = [max((rec_first[g] - _ts(x.groups[g]["first_seen"])).total_seconds() for g in e["problem_group_ids"]) / 60
               for e in eps]
        med = round(median(rec), 1)
        srcs = sorted({s for f in k["findings"] for s in f["scope"]["sources"]})
        title = _alert_title(x, eps[0]["problem_group_ids"])
        level = "MEDIUM" if n >= 3 else "LOW"
        rows.append({"country": x.report.country, "sources": srcs, "resource_id": rid, "condition_key": cond_id,
                     "title": title, "episodes": n, "median_recovery_min": med, "level": level,
                     "finding_ids": [f["finding_id"] for f in k["findings"]],
                     "withheld_episodes": n - len(k["findings"]),
                     "text": (f"Review whether {title} on {rid} from {', '.join(srcs) or 'an unknown source'} needs "
                              f"action: {n} transient episode{'s' if n != 1 else ''}, median {med:g} min"),
                     "label": "potentially non-actionable", "method": "RULE-BASED"})
    return sorted(rows, key=lambda r: (r["level"] != "MEDIUM", -r["episodes"], r["resource_id"],
                                       r["condition_key"] or ""))


def _span(e: Mapping[str, Any]) -> tuple[datetime, datetime]:
    return _ts(e["first_problem_at"]), _ts(e["recovery_at"] or e["last_problem_at"])


def _fp_guards(x: _Ctx) -> list[dict]:
    """Episodes that are CRITICAL or in a CALL situation (BR-V5), in this country's report."""
    out = []
    for e in sorted(x.d["episodes"], key=lambda e: e["episode_id"]):
        if e["max_severity"].upper() == "CRITICAL":
            out.append({**e, "why": "CRITICAL"})
        elif any((x.sit_of.get(g) or {}).get("recommendation") == "call_administrator" for g in e["problem_group_ids"]):
            out.append({**e, "why": "CALL"})
    return out


def _near_guard(x: _Ctx, e: Mapping[str, Any], guards: list[dict]) -> dict | None:
    """The nearest CRITICAL/CALL episode within ``fp_link_guard``, for an episode that is a possible
    symptom: at or above the correlation minimum severity, so the topology rule could have linked it
    had the KB been supplied. Lower severities are never linked, so the guard does not apply to them."""
    cfg = x.report.correlation_config
    min_sev = getattr(cfg, "min_severity", None)
    if min_sev is not None and Severity[e["max_severity"].upper()] < min_sev:
        return None
    a0, a1 = _span(e)
    best = None
    for gd in guards:
        if gd["episode_id"] == e["episode_id"]:
            continue
        b0, b1 = _span(gd)
        gap = max(b0 - a1, a0 - b1, timedelta(0))
        if gap <= x.cfg.fp_link_guard and (best is None or (gap, gd["episode_id"]) < best[0]):
            best = ((gap, gd["episode_id"]), gd)
    return None if best is None else best[1]


# --- capabilities, ratios, entry point ----------------------------------------------------------------

def _window_minutes(window: Mapping[str, Any] | None) -> float | None:
    if not window or not window.get("from") or not window.get("to"):
        return None
    return (_ts(window["to"]) - _ts(window["from"])).total_seconds() / 60


# Item 5: trend buckets. The width is the first step that gives at most TREND_MAX_BUCKETS buckets over the
# span, so it depends only on the window (15m, 30m: 1 min; 1h: 2 min; 2h: 5 min; 24h: 30 min).
TREND_STEPS = (1, 2, 5, 10, 15, 30, 60, 120, 240, 360, 720, 1440, 2880, 10080)
TREND_MAX_BUCKETS = 48


def _iso_z(t: datetime) -> str:
    return t.isoformat().replace("+00:00", "Z")


def trend(groups: Iterable[Any], start: datetime | None, end: datetime | None,
          noise_groups: Iterable[str] = ()) -> dict[str, Any]:
    """``{bucket_minutes, buckets[{start, problem, recovery, noise_candidate, critical}]}`` over [start, end].
    Bucket i covers [start + i*w, start + (i+1)*w); the last one also holds ``end``. ``problem`` and
    ``recovery`` count alerts; ``noise_candidate`` counts problem alerts of groups named by a finding with
    noise_candidate true; ``critical`` counts CRITICAL problem alerts. Deterministic for the same window."""
    if start is None or end is None or end < start:
        return {"bucket_minutes": None, "buckets": []}
    span = max((end - start).total_seconds() / 60, 1e-9)
    width = next((m for m in TREND_STEPS if span / m <= TREND_MAX_BUCKETS), TREND_STEPS[-1])
    n = max(1, int(-(-span // width)))
    step = timedelta(minutes=width)
    rows = [{"start": _iso_z(start + i * step), "problem": 0, "recovery": 0, "noise_candidate": 0, "critical": 0}
            for i in range(n)]
    noisy = set(noise_groups)
    for g in groups:
        rec = g.is_recovery
        for a in g.alerts:
            if not start <= a.timestamp <= end:
                continue
            row = rows[min(int((a.timestamp - start) / step), n - 1)]
            if rec:
                row["recovery"] += 1
                continue
            row["problem"] += 1
            if g.group_id in noisy:
                row["noise_candidate"] += 1
            if a.severity >= Severity.CRITICAL:
                row["critical"] += 1
    return {"bucket_minutes": width, "buckets": rows}


def _trend_span(window: Mapping[str, Any] | None, groups: list[Any], as_of: Any) -> tuple[Any, Any]:
    if window and window.get("from") and window.get("to"):
        return _ts(window["from"]), _ts(window["to"])
    first = min((a.timestamp for g in groups for a in g.alerts), default=None)
    end = _ts(as_of) if isinstance(as_of, str) else as_of
    return first, end


def unpaired_recoveries(groups: Iterable[Any], window: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """B-8: recovery groups with no linked problem, explained for the operator. One whose problem was excluded
    before the window start is already explained by the window echo (S2-10) and is not repeated here."""
    outside = {r["group_id"] for r in (window or {}).get("recoveries_problem_outside_window") or ()}
    out = []
    for g in sorted(groups, key=lambda g: g.group_id):
        if not g.is_recovery or g.linked_group_id is not None or g.group_id in outside:
            continue
        ids = sorted(a.alert_id for a in g.alerts)
        out.append({"group_id": g.group_id, "resource_id": g.resource_id, "alert_ids": ids, "confirmed": False,
                    "label": "OBSERVED", "method": "RULE-BASED",
                    "text": f"Recovery with no matching problem in the data on {g.resource_id} ({', '.join(ids)}): "
                            "counted as a recovery alert; not evidence that anything recovered"})
    return out


def capabilities(view: Mapping[str, Any], window: Mapping[str, Any] | None) -> list[dict]:
    """N-19: each analysis with available / limited (reason) / unavailable (what would enable it)."""
    kb = view["knowledge"]
    mins = _window_minutes(window)
    short = _flapping_limited(window)
    cat, partial = kb["catalogue_ref"] is not None, kb["basis"] == "PARTIAL"
    confirm = bool(kb["heartbeats"]) or kb["sources"]
    dic = bool(kb["dictionaries"])
    # Condition matching (grouping, episodes, recovery pairing) uses dictionary condition codes when a
    # dictionary is supplied; without one it falls back to title words, so differently worded titles of one
    # condition stay apart and some recoveries may not pair.
    words = ("no alert dictionary: conditions are matched from title words, so differently worded titles "
             "of the same condition {what}")
    caps = [
        F.capability("DUPLICATE", "available" if dic else "limited",
                     "rule-based; dictionary condition codes" if dic else words.format(what="are not grouped together")),
        F.capability("REPETITIVE", "available" if dic else "limited",
                     "rule-based; episodes on the engine's condition key" if dic else
                     words.format(what="count as separate keys")),
        F.capability("SELF_RECOVERED", "available" if dic else "limited",
                     "rule-based; recoveries paired by condition" if dic else
                     words.format(what="may leave a recovery unpaired (opposite state words are handled)")),
        F.capability("STORM", "available", "rule-based count of problem alerts; needs no knowledge or history"),
    ]
    # BR-V6: while flapping is limited by a short window, no FP labels are given (a flap may be hidden).
    # BR-V5: without a catalogue, FP labels near a CRITICAL or CALL episode are withheld.
    fp_reason = ("rule-based; runs with no knowledge and no history" if cat else
                 "no catalogue: FP labels within the link guard of a CRITICAL or CALL episode are withheld "
                 "(BR-V5), because a link cannot be ruled out")
    caps.append(F.capability("FALSE_POSITIVE_CANDIDATE", "limited" if short or not cat else "available",
                             f"no FP labels while flapping is limited: flap window 60 min exceeds analysis window "
                             f"{mins:g} min, so a flapping check cannot be ruled out" if short else fp_reason))
    caps.append(F.capability("FLAPPING", "limited" if short or not dic else "available",
                             f"flap window 60 min exceeds analysis window {mins:g} min; counted within the window"
                             if short else ("R1.20: 3+ cycles in the 60 min before as_of" if dic else
                                            words.format(what="are not counted as one flapping check"))))
    caps += [
        F.capability("SELF_RECOVERED confirmation", "available" if confirm else "limited",
                     "V1-V5 validation with heartbeats or the source registry" if confirm else
                     "no source registry or heartbeats: recoveries read 'recovery reported, not confirmed'"),
        F.capability("FALSE_POSITIVE_CANDIDATE at HIGH confidence", "unavailable",
                     "needs approved administrator feedback (LC-1), not built"),
        F.capability("cascading", "limited" if partial else ("available" if cat else "unavailable"),
                     "only along fully catalogued paths" if partial else
                     ("catalogue topology" if cat else "needs catalogue")),
        F.capability("application breakdown", "limited" if partial else ("available" if cat else "unavailable"),
                     "unmapped resources go to UNMAPPED" if partial else
                     ("catalogue applications" if cat else "application breakdown unavailable: needs catalogue")),
        # B-10 (Abd, SC-14): no change calendar is an input yet, so bursts are never matched to a planned change.
        F.capability("change correlation", "unavailable",
                     "no change calendar supplied: a storm or burst cannot be matched to a planned change or "
                     "maintenance window; check for one manually"),
        F.capability("potential impact", "available" if cat else "unavailable",
                     "catalogue criticality, labelled potential (from knowledge)" if cat else
                     "needs catalogue; reads UNKNOWN"),
    ]
    return sorted(caps, key=lambda c: c["analysis"])


def _ratio(num: int, p: int, reason: str) -> dict[str, Any]:
    if p == 0:
        return {"value": None, "text": "n/a", "reason": "no problem alerts in the window", "method": "STATISTICAL"}
    v = 1 - num / p
    return {"value": round(v, 4), "text": f"{v * 100:.1f}%", "reason": reason, "method": "STATISTICAL"}


def problem_situations(d: Mapping[str, Any]) -> int:
    """Situations with at least one problem alert (recovery-only situations are not counted)."""
    kinds = {g["group_id"]: g["kind"] for g in d["groups"]}
    return sum(1 for s in d["situations"] if any(kinds.get(g) != "recovery" for g in s["group_ids"]))


def supplied_knowledge(reference: Any, resources: Iterable[str], heartbeats: bool) -> dict[str, Any]:
    """Item 6: what the supplied knowledge covers, over the whole country dataset rather than the window,
    so every window (an empty one included) states the same knowledge_basis and capabilities.
    ``resources``: the resource IDs of the country's stored alerts; ``heartbeats``: whether any are stored.
    basis: NONE without a catalogue; FULL when it maps every resource; else PARTIAL."""
    from cmon.progressive import knowledge
    from types import SimpleNamespace
    kb = knowledge(SimpleNamespace(groups=[]), reference, heartbeats)
    rids = sorted(set(resources))
    if kb["catalogue_ref"] is not None:
        kb["basis"] = "FULL" if all(reference.is_mapped(r) for r in rids) else "PARTIAL"
    kb["scope"] = "country dataset"
    return kb


def _with_supplied(view: dict[str, Any], supplied: Mapping[str, Any] | None) -> dict[str, Any]:
    """The view whose knowledge block states the supplied knowledge (basis, heartbeats), keeping the
    window's mapped/unmapped group counts."""
    if supplied is None:
        return view
    kb = {**view["knowledge"], "basis": supplied["basis"], "heartbeats": supplied["heartbeats"]}
    return {**view, "knowledge": kb}


def assess(report: Any, reference: Any = None, *, heartbeats: Iterable[Any] | None = None,
           window: Mapping[str, Any] | None = None, config: NoiseConfig | None = None,
           ledger: Iterable[Any] | None = None, supplied: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """``cmon.noise/1`` for one country's report (already built over the window by ``analyse()``).
    ``ledger``: the country's ledger entries, for the SELF_RECOVERED action check (None: not read).
    ``supplied``: ``supplied_knowledge(...)`` for the country dataset; knowledge_basis and capabilities then
    describe it whatever the window holds (item 6). None: they describe the window's groups (as before)."""
    from cmon.intelligence import report_to_dict
    from cmon.progressive import knowledge_view
    cfg = config or NoiseConfig()
    d = report_to_dict(report)
    # D-10: only the knowledge blocks of the progressive view are used here (same function, same checks).
    view = _with_supplied(knowledge_view(report, reference, heartbeats=heartbeats), supplied)
    x = _Ctx(report, reference, view, d, window, cfg, ledger)
    storms = _storms(x)
    dups = _fold_storm_duplicates(x, _duplicates(x), storms)
    found = F.sort_findings(dups + _repetitive(x) + storms + _flapping(x) + _self_recovered(x)
                            + _false_positive_candidates(x))
    t = d["totals"]
    p, g, r = t["problem_alerts"], t["problem_groups"], t["recovery_alerts"]
    s = problem_situations(d)
    summary = {
        "findings": len(found), "by_type": {k: sum(1 for f in found if f["type"] == k) for k in TYPES},
        # Only noise_candidate findings count as noise; protected/CALL self-recoveries are incident evidence.
        "noise_findings": sum(1 for f in found if f["noise_candidate"]),
        "noise_by_type": {k: sum(1 for f in found if f["type"] == k and f["noise_candidate"]) for k in TYPES},
        "self_recovered": {"total": sum(1 for f in found if f["type"] == "SELF_RECOVERED"),
                           "within_call_or_protected": sum(1 for f in found if f["type"] == "SELF_RECOVERED"
                                                           and not f["noise_candidate"])},
        "fp_withheld": len(x.withheld),
        "fp_candidate_keys_medium": sum(1 for k in x.fp_keys if k["level"] == "MEDIUM"),  # R-6: the headline count
        "recoveries_without_problem": len(unpaired := unpaired_recoveries(report.groups, window)),
        "duplicates_in_storms": sum(f.get("duplicate_alerts", 0) for f in found if f["type"] == "STORM"),
        "duplicates_within_call": {
            "findings": sum(1 for f in found if f["type"] == "DUPLICATE" and not f["noise_candidate"]),
            "alerts": sum(f["value"] for f in found if f["type"] == "DUPLICATE" and not f["noise_candidate"])},
        "alerts": t["alerts"], "problem_alerts": p, "recovery_alerts": r, "problem_groups": g,
        "recovery_groups": t["recovery_groups"], "duplicates": p - g, "episodes": len(d["episodes"]),
        "situations": s, "line": f"{p} problem alerts -> {g} groups -> {s} situations",
        "grouping_reduction": _ratio(g, p, "1 - problem groups / problem alerts"),
        "situation_reduction": _ratio(s, p, "1 - situations with a problem alert / problem alerts"),
        "alerts_per_situation": None if s == 0 else round((p + r) / s, 2),
        "message": "No alerts in window" if t["alerts"] == 0 else None, "tag": "synthetic test result"}
    groups = list(report.groups)
    noisy = {gid for f in found if f["noise_candidate"] for gid in f["scope"]["group_ids"]}
    return {"schema": SCHEMA, "country": report.country, "as_of": d["as_of"],
            "window": dict(window) if window else None, "knowledge_basis": x.basis, "rule_version": RULE_VERSION,
            "config": cfg.to_dict(), "capabilities": capabilities(view, window), "summary": summary,
            "trend": trend(groups, *_trend_span(window, groups, d["as_of"]), noisy),
            "breakdowns": {}, "findings": found, "fp_withheld": x.withheld, "fp_candidate_keys": x.fp_keys,
            "unpaired_recoveries": unpaired,
            "missing_knowledge": view["missing_knowledge"],
            "policy": "Recommendations only: nothing is suppressed, acknowledged, closed or delayed."}


def empty(country: str, window: Mapping[str, Any] | None, config: NoiseConfig | None = None, *,
          reference: Any = None, supplied: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """cmon.noise/1 for a window with no alerts (edge case: every count 0, ratios n/a, no finding).
    With ``supplied`` (item 6) knowledge_basis, capabilities and missing knowledge describe the supplied
    knowledge exactly as a non-empty window of the same dataset does; without it they are not stated."""
    from cmon.progressive import _missing_knowledge
    from types import SimpleNamespace
    cfg = config or NoiseConfig()
    z = _ratio(0, 0, "")
    basis, caps, missing = None, [], []
    if supplied is not None:
        kb = {**supplied, "mapped_problem_groups": 0, "unmapped_problem_groups": 0}
        kb.pop("scope", None)
        basis, caps = kb["basis"], capabilities({"knowledge": kb}, window)
        missing = _missing_knowledge(SimpleNamespace(groups=[]), reference, kb)
    return {"schema": SCHEMA, "country": country, "as_of": (window or {}).get("as_of"),
            "window": dict(window) if window else None, "knowledge_basis": basis, "rule_version": RULE_VERSION,
            "config": cfg.to_dict(), "capabilities": caps,
            "summary": {"findings": 0, "by_type": {k: 0 for k in TYPES}, "noise_findings": 0,
                        "noise_by_type": {k: 0 for k in TYPES},
                        "self_recovered": {"total": 0, "within_call_or_protected": 0}, "fp_withheld": 0,
                        "fp_candidate_keys_medium": 0, "recoveries_without_problem": 0,
                        "duplicates_in_storms": 0, "duplicates_within_call": {"findings": 0, "alerts": 0},
                        "alerts": 0, "problem_alerts": 0,
                        "recovery_alerts": 0, "problem_groups": 0, "recovery_groups": 0, "duplicates": 0,
                        "episodes": 0, "situations": 0, "line": "0 problem alerts -> 0 groups -> 0 situations",
                        "grouping_reduction": z, "situation_reduction": dict(z), "alerts_per_situation": None,
                        "message": "No alerts in window", "tag": "synthetic test result"},
            "trend": trend((), *_trend_span(window, [], None)),
            "breakdowns": {}, "findings": [], "fp_withheld": [], "fp_candidate_keys": [], "unpaired_recoveries": [],
            "missing_knowledge": missing,
            "policy": "Recommendations only: nothing is suppressed, acknowledged, closed or delayed."}
