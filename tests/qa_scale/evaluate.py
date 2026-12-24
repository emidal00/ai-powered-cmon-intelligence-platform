"""Nour QA: run WS1 noise and WS2 alert gaps on a gen_scale.py dataset and score findings against its manifest.

    PYTHONPATH=src python tests/qa_scale/evaluate.py /tmp/qa10k [--windows 15m,30m,1h,2h,24h,custom,whole]
        [--variants full,nokb,nodefs] [--out result.json]

Scoring (per window, per finding type). A planted item is "in scope" for a window when every one of its alerts
is inside it (gap items: always, except the telemetry case, which is scored on its telemetry). For a finding:
  TP        it overlaps an in-scope planted item of the same type;
  ALLOWED   it overlaps a planted item that lists the type as an acceptable side finding;
  FP        anything else on a planted or background resource (ENHANCEMENT on an uncatalogued resource with no
            definition is MC-10 by the spec and is counted as "background MC-10", not FP);
  TRAP      it breaks an explicit trap (CRITICAL as false-positive candidate, CONFIRMED without telemetry, ...).
A missed detection is an in-scope planted item with no TP finding.
"""
from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cmon import alert_gaps, noise
from cmon.intelligence import analyse
from cmon.models import alert_from_dict, heartbeat_from_dict
from cmon.reference import empty_reference, reference_from_documents
from cmon.window import AnalysisWindow, apply, outside_window_recoveries

NOISE_TYPES = ["DUPLICATE", "REPETITIVE", "STORM", "FLAPPING", "SELF_RECOVERED", "FALSE_POSITIVE_CANDIDATE"]
GAP_ITEM_TYPE = {"COMPONENT_UNMONITORED": "COMPONENT_UNMONITORED", "RULE_SILENT_CONFIRMED": "RULE_SILENT",
                 "RULE_SILENT_NO_TELEMETRY": "RULE_SILENT", "RULE_CONFLICT": "RULE_CONFLICT",
                 "RULE_DUPLICATE": "RULE_DUPLICATE", "THRESHOLD_SUSPECT_IMPOSSIBLE": "THRESHOLD_SUSPECT"}
PRESETS = {"15m": 15, "30m": 30, "1h": 60, "2h": 120, "24h": 1440}


def ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def load(d: Path):
    ds = json.loads((d / "dataset.json").read_text())
    man = json.loads((d / "manifest.json").read_text())
    alerts = [alert_from_dict(a) for a in ds["alerts"]]
    beats = [heartbeat_from_dict(h) for h in ds["heartbeats"]]
    docs = {c: json.loads((d / "reference" / f"{c}.json").read_text()) for c in man["countries"]}
    defined = {c: json.loads((d / "defined" / f"{c}.json").read_text()) for c in man["countries"]}
    tele = {c: json.loads((d / "telemetry" / f"{c}.json").read_text()) for c in man["countries"]}
    return alerts, beats, man, docs, defined, tele


def window_for(name: str, as_of: datetime, first: datetime) -> AnalysisWindow:
    if name in PRESETS:
        return AnalysisWindow(as_of - timedelta(minutes=PRESETS[name]), as_of, name)
    if name == "custom":  # 6 h to 4 h before as_of: only the old duplicates are fully inside
        return AnalysisWindow(as_of - timedelta(hours=6), as_of - timedelta(hours=4), None)
    return AnalysisWindow(first, as_of, None)  # whole dataset


def gap_query(name: str, win: AnalysisWindow):
    iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    if name in PRESETS:
        return {"window": name}
    return {"from": iso(win.start), "to": iso(win.end)}


def score_noise(findings, items, c, win, alert_ts):
    res = {"tp": Counter(), "fp": Counter(), "allowed": Counter(), "trap": [], "fp_list": [], "missed": [],
           "planted": Counter(), "partial": Counter()}
    mine = [it for it in items if it["country"] == c and it.get("module") != "gaps"]
    inscope = lambda it: all(win.contains(alert_ts[a]) for a in it["alert_ids"])  # noqa: E731
    by_res = defaultdict(list)
    for it in mine:
        for r in it["resource_ids"]:
            by_res[r].append(it)
    hit = set()
    for it in mine:
        if it["type"] in NOISE_TYPES and inscope(it):
            res["planted"][it["type"]] += 1
    for f in findings:
        t, rs = f["type"], set(f["scope"]["resource_ids"])
        cand = {id(it): it for r in rs for it in by_res.get(r, [])}.values()
        if any(t in it.get("forbidden", []) for it in cand):
            res["trap"].append(f"{t} on {sorted(rs)[:3]} (forbidden by {[it['id'] for it in cand]})")
            res["fp"][t] += 1
            continue
        if t == "SELF_RECOVERED" and any(it["type"] == "TRAP_CRITICAL_RECOVERY" for it in cand) and f.get("noise_candidate"):
            res["trap"].append(f"CRITICAL self-recovery counted as noise: {sorted(rs)[:2]}")
        tp = [it for it in cand if it["type"] == t and inscope(it)]
        if tp:
            res["tp"][t] += 1
            hit.update(it["id"] for it in tp)
        elif any(t in it.get("allowed", []) for it in cand):
            res["allowed"][t] += 1
        elif any(it["type"] == t and not inscope(it) for it in cand):
            res["partial"][t] += 1
        else:
            res["fp"][t] += 1
            if len(res["fp_list"]) < 12:
                res["fp_list"].append(f"{t} {f.get('confidence')} {sorted(rs)[:4]} value={f.get('value')}")
    # B-4 (ruled): a duplicate group wholly inside a storm is listed under that STORM finding, not as its own
    # DUPLICATE. A planted duplicate listed there is detected; it is counted separately as folded_in_storm.
    folded = {d["resource_id"] for f in findings if f["type"] == "STORM" for d in f.get("duplicates", [])}
    for it in mine:
        if it["type"] == "DUPLICATE" and inscope(it) and it["id"] not in hit and set(it["resource_ids"]) & folded:
            hit.add(it["id"])
            res["tp"]["DUPLICATE"] += 1
            res["folded"] = res.get("folded", 0) + 1
    for it in mine:
        if it["type"] in NOISE_TYPES and inscope(it) and it["id"] not in hit:
            res["missed"].append(f"{it['id']} {it['resource_ids'][:2]}")
    # storm value check: a planted 25-alert storm gives value 25 (or more when background alerts fall inside)
    return res


def score_gaps(body, items, c, win, telemetry_doc, variant):
    res = {"tp": Counter(), "fp": Counter(), "allowed": Counter(), "trap": [], "fp_list": [], "missed": [],
           "planted": Counter(), "bg_mc10": 0, "classes": Counter(), "not_assessable": Counter()}
    mine = [it for it in items if it["country"] == c and it.get("module") == "gaps"]
    by_res = defaultdict(list)
    for it in mine:
        for r in it["resource_ids"]:
            by_res[r].append(it)
    tele_in = lambda it: all(win.contains(ts(x)) for x in (it["evidence_from"], it["evidence_to"]))  # noqa: E731
    hit = set()
    findings = body.get("findings", [])
    for f in findings:
        res["classes"][f["assessment_class"]] += 1
        t, rs, rules = f["type"], set(f["scope"]["resource_ids"]), set(f["scope"].get("rule_ids") or [])
        cand = [it for it in {id(x): x for r in rs for x in by_res.get(r, [])}.values()]
        cand += [it for it in mine if rules & set(it.get("rule_ids", [])) and it not in cand]
        if not cand:
            if t == "ENHANCEMENT" or (t in ("COMPONENT_UNMONITORED", "BLIND_SPOT", "COVERAGE_MISSING")
                                      and f["assessment_class"] == "MISSING_KNOWLEDGE"):
                res["bg_mc10"] += 1
            else:
                res["fp"][t] += 1
                if len(res["fp_list"]) < 12:
                    res["fp_list"].append(f"{t} {f['assessment_class']} {sorted(rs)[:3]} {sorted(rules)[:3]}")
            continue
        matched = False
        for it in cand:
            want = GAP_ITEM_TYPE[it["type"]]
            if t == want and (not it.get("rule_ids") or rules & set(it["rule_ids"])):
                if it.get("forbid_class") == f["assessment_class"]:
                    res["trap"].append(f"{it['id']}: {t} is {f['assessment_class']} without telemetry")
                if it["type"] == "RULE_SILENT_CONFIRMED":
                    should = tele_in(it) and variant == "full"
                    if should and f["assessment_class"] != "CONFIRMED_GAP" and len(rules) == 1:
                        res["missed"].append(f"{it['id']}: telemetry in window but class {f['assessment_class']}")
                    if not should and f["assessment_class"] == "CONFIRMED_GAP":
                        res["trap"].append(f"{it['id']}: CONFIRMED although telemetry is outside the window")
                if it["type"] == "THRESHOLD_SUSPECT_IMPOSSIBLE" and f["assessment_class"] != "CONFIRMED_GAP":
                    res["trap"].append(f"{it['id']}: impossible threshold is {f['assessment_class']}")
                if it["id"] not in hit:
                    res["tp"][it["type"]] += 1
                hit.add(it["id"])
                matched = True
            elif t in it.get("allowed", []):
                res["allowed"][t] += 1
                hit.add(it["id"]) if it["type"] == "COMPONENT_UNMONITORED" else None
                matched = True
        if not matched:
            if t == "ENHANCEMENT" or f["assessment_class"] == "MISSING_KNOWLEDGE":
                res["allowed"][t] += 1  # side findings on a planted gap component (coverage advice)
            else:
                res["fp"][t] += 1
                if len(res["fp_list"]) < 12:
                    res["fp_list"].append(f"{t} {f['assessment_class']} {sorted(rs)[:3]} {sorted(rules)[:3]}")
    caps = {c2.get("analysis", c2.get("name")): c2["status"] for c2 in body.get("capabilities", [])}
    need = {"COMPONENT_UNMONITORED": ("COMPONENT_UNMONITORED",), "RULE_CONFLICT": ("RULE_CONFLICT",),
            "RULE_DUPLICATE": ("RULE_DUPLICATE",), "RULE_SILENT_CONFIRMED": ("RULE_SILENT",),
            "RULE_SILENT_NO_TELEMETRY": ("RULE_SILENT",), "THRESHOLD_SUSPECT_IMPOSSIBLE": ("THRESHOLD_SUSPECT",)}
    for it in mine:
        if caps.get(need[it["type"]][0]) == "unavailable":
            res["not_assessable"][it["type"]] += 1
            continue
        res["planted"][it["type"]] += 1
        if it["id"] not in hit:
            res["missed"].append(f"{it['id']} {it['resource_ids'][0]}")
    return res


def run(d: Path, windows, variants, http=False):
    t_load = time.perf_counter()
    alerts, beats, man, docs, defined, tele = load(d)
    as_of = ts(man["as_of"])
    alert_ts = {a.alert_id: a.timestamp for a in alerts}
    out = {"size": man["size"], "alerts": len(alerts), "load_s": round(time.perf_counter() - t_load, 2), "runs": []}
    by_c = defaultdict(list)
    for a in alerts:
        by_c[a.country].append(a)
    beats_c = defaultdict(list)
    for h in beats:
        beats_c[h.country].append(h)
    refs = {c: reference_from_documents(c, catalogue=docs[c]) for c in man["countries"]}
    for wname in windows:
        for variant in variants:
            agg = {"window": wname, "variant": variant, "noise": defaultdict(Counter), "gaps": defaultdict(Counter),
                   "noise_s": 0.0, "gaps_s": 0.0, "traps": [], "fp_list": [], "missed": [], "gap_fp_list": [],
                   "gap_missed": [], "bg_mc10": 0, "gap_classes": Counter(), "not_assessable": Counter(),
                   "summary": Counter(), "rco_ok": None, "caps_noise": None, "caps_gaps": None}
            for c in man["countries"]:
                ca = by_c[c]
                first = min(a.timestamp for a in ca)
                win = window_for(wname, as_of, first)
                ref = refs[c] if variant != "nokb" else empty_reference(c)
                t0 = time.perf_counter()
                kept, kb_beats, echo = apply(ca, beats_c[c], win, win.end)
                if variant == "full" or variant == "nokb":
                    if kept:
                        rep = analyse(kept, kb_beats, {c: ref}, {c: win.end}, coverage_start={c: win.start})[c]
                        echo["recoveries_problem_outside_window"] = outside_window_recoveries(
                            rep.groups, [a for a in ca if not win.contains(a.timestamp)], win)
                        body = noise.assess(rep, ref, heartbeats=kb_beats, window=echo)
                    else:
                        body = noise.empty(c, echo)
                    agg["noise_s"] += time.perf_counter() - t0
                    s = score_noise(body["findings"], man["items"], c, win, alert_ts)
                    for k in ("tp", "fp", "allowed", "planted", "partial"):
                        for t, n in s[k].items():
                            agg["noise"][t][k] += n
                    agg["traps"] += [f"{c}: {x}" for x in s["trap"]]
                    agg["fp_list"] += [f"{c}: {x}" for x in s["fp_list"]][:6]
                    agg["missed"] += [f"{c}: {x}" for x in s["missed"]]
                    agg["folded_in_storm"] = agg.get("folded_in_storm", 0) + s.get("folded", 0)
                    for k in ("alerts", "problem_alerts", "problem_groups", "duplicates", "situations", "noise_findings"):
                        agg["summary"][k] += body["summary"].get(k) or 0
                    agg["caps_noise"] = {x.get("analysis", x.get("name")): x["status"] for x in body["capabilities"]}
                    if wname == "2h":
                        rco = {r["resource_id"] for r in echo.get("recoveries_problem_outside_window", [])}
                        want = {it["resource_ids"][0] for it in man["items"]
                                if it["country"] == c and it["type"] == "RECOVERY_PROBLEM_OUTSIDE_2H"}
                        sr = {r for f in body["findings"] if f["type"] == "SELF_RECOVERED"
                              for r in f["scope"]["resource_ids"]} & want
                        agg["rco_ok"] = (agg["rco_ok"] is not False) and want <= rco and not sr
                t1 = time.perf_counter()
                gbody = alert_gaps.alert_gaps_for(
                    c, ref, ca, beats_c[c], win.end if wname in ("custom",) else as_of,
                    gap_query(wname, win) if wname != "whole" else None,
                    mode="uploaded" if wname == "whole" else "operational",
                    defined_alerts=None if variant == "nodefs" else defined[c], telemetry=tele[c])
                agg["gaps_s"] += time.perf_counter() - t1
                agg.setdefault("gap_windows", set()).add(json.dumps({k: gbody["window"].get(k) for k in ("from", "to")}))
                agg.setdefault("noise_windows", set()).add(json.dumps({"from": echo["from"], "to": echo["to"]}))
                g = score_gaps(gbody, man["items"], c, win, tele[c], variant)
                for k in ("tp", "fp", "allowed", "planted"):
                    for t, n in g[k].items():
                        agg["gaps"][t][k] += n
                agg["traps"] += [f"{c}: {x}" for x in g["trap"]]
                agg["gap_fp_list"] += [f"{c}: {x}" for x in g["fp_list"]][:6]
                agg["gap_missed"] += [f"{c}: {x}" for x in g["missed"]]
                agg["bg_mc10"] += g["bg_mc10"]
                agg["gap_classes"].update(g["classes"])
                agg["not_assessable"].update(g["not_assessable"])
                agg["caps_gaps"] = {x.get("analysis", x.get("name")): x["status"] for x in gbody["capabilities"]}
            agg["window_echo_agree"] = sorted(agg.pop("gap_windows")) == sorted(agg.pop("noise_windows"))
            agg["noise_s"], agg["gaps_s"] = round(agg["noise_s"], 2), round(agg["gaps_s"], 2)
            agg["noise"] = {t: dict(v) for t, v in agg["noise"].items()}
            agg["gaps"] = {t: dict(v) for t, v in agg["gaps"].items()}
            out["runs"].append(json.loads(json.dumps(agg, default=lambda o: dict(o) if isinstance(o, Counter) else str(o))))
            print(f"[{man['size']}] {wname:6s} {variant:6s} noise {agg['noise_s']:7.2f}s gaps {agg['gaps_s']:7.2f}s "
                  f"traps {len(agg['traps'])} echo_agree {agg['window_echo_agree']}", file=sys.stderr, flush=True)
    out["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", type=Path)
    ap.add_argument("--windows", default="15m,30m,1h,2h,24h,custom,whole")
    ap.add_argument("--variants", default="full,nokb,nodefs")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    r = run(a.dir, a.windows.split(","), a.variants.split(","))
    txt = json.dumps(r, indent=1)
    (a.out.write_text(txt) if a.out else print(txt))
