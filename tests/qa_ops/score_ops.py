"""Nour QA: run both engines on a gen_ops dataset the way the web server does, and score the planted
items in manifest-hidden.json (unseen accuracy set). Precision is measured on planted resources only
(pl-*); findings on background resources are counted, not labelled.

Usage: PYTHONPATH=src python tests/qa_ops/score_ops.py DATASET --countries XA,XF,XH,XK --windows 2h,24h
       [--kb with|without|both] [--out results.json]
"""
from __future__ import annotations

import argparse
import json
import resource
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from cmon import alert_gaps, noise, window
from cmon.intelligence import analyse
from cmon.models import alert_from_dict
from cmon.reference import empty_reference, reference_from_documents


def ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def load_country(d: Path, c: str):
    p = d / "alerts" / f"{c}.jsonl"
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        return [alert_from_dict(json.loads(line)) for line in f if line.strip()]


def run_country(d: Path, c: str, alerts, as_of, q: dict, kb: bool, gap_input=None):
    """Mirror of server.windowed (noise) and alert_gaps_for (gaps). Returns (noise body, gaps body, times)."""
    ref = (reference_from_documents(c, catalogue=json.loads((d / "catalogue" / f"{c}.json").read_text()))
           if kb else empty_reference(c))
    defined = json.loads((d / "defined" / f"{c}.json").read_text()) if kb else None
    t0 = time.perf_counter()
    win = window.parse_window(q, as_of)
    kept, beats, echo = window.apply(alerts, [], win, win.end)
    if kept:
        rep = analyse(kept, beats, {c: ref}, {c: win.end}, coverage_start={c: win.start})[c]
        nb = noise.assess(rep, ref if kb else None, window=echo)
    else:
        nb = noise.empty(c, echo)
    t1 = time.perf_counter()
    # gap_input: an alert_gaps.GapHistory built once outside the timing (what the server holds), when the build has it
    gb = alert_gaps.alert_gaps_for(c, ref, alerts if gap_input is None else gap_input, [], as_of, q, defined_alerts=defined)
    t2 = time.perf_counter()
    return nb, gb, {"noise_s": round(t1 - t0, 3), "gaps_s": round(t2 - t1, 3), "alerts_in_window": len(kept)}


def score(nb: dict, items: list[dict], win, alert_ts: dict) -> dict:
    res = {"tp": Counter(), "planted": Counter(), "missed": [], "fp": [], "traps": [], "folded": 0, "withheld": 0}
    inscope = [it for it in items if all(a in alert_ts and win.contains(alert_ts[a]) for a in it["alert_ids"])]
    by_res = defaultdict(list)
    for it in inscope:
        res["planted"][it["type"]] += it["type"] != "TRAP_CRITICAL_RECOVERY"
        for r in it["resource_ids"]:
            by_res[r].append(it)
    folded = {d["resource_id"] for f in nb.get("findings", []) if f["type"] == "STORM" for d in f.get("duplicates", [])}
    withheld = {w["resource_id"] for w in nb.get("fp_withheld", []) or [] if isinstance(w, dict)}
    hit = set()
    for f in nb.get("findings", []):
        rs = set(f["scope"]["resource_ids"])
        cand = {id(it): it for r in rs for it in by_res.get(r, [])}.values()
        if not cand:
            continue  # background resource: not labelled
        t = f["type"]
        bad = [it["id"] for it in cand if t in it.get("forbidden", [])]
        if bad:
            res["traps"].append(f"{t} on {sorted(rs)[:2]} forbidden by {bad}")
            continue
        tp = [it for it in cand if it["type"] == t]
        if tp:  # counted per planted item below (one storm finding can cover two overlapping planted storms)
            hit.update(it["id"] for it in tp)
        elif not any(t in it.get("allowed", []) for it in cand):
            res["fp"].append(f"{t} {f.get('confidence')} {sorted(rs)[:2]}")
    for it in inscope:
        if it["type"] == "TRAP_CRITICAL_RECOVERY":
            continue
        if it["id"] in hit:
            res["tp"][it["type"]] += 1
            continue
        if it["type"] == "DUPLICATE" and set(it["resource_ids"]) & folded:
            res["folded"] += 1
            res["tp"]["DUPLICATE"] += 1
        elif it["type"] == "FALSE_POSITIVE_CANDIDATE" and set(it["resource_ids"]) & withheld:
            res["withheld"] += 1  # BR-V5 safe degradation without a KB: reported separately, not a miss
        else:
            res["missed"].append(f"{it['id']} {it['resource_ids'][:1]}")
    res["tp"], res["planted"] = dict(res["tp"]), dict(res["planted"])
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--countries", required=True)
    ap.add_argument("--windows", default="15m,1h,2h,24h")
    ap.add_argument("--kb", choices=["with", "without", "both"], default="both")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    meta = json.loads((a.dataset / "meta.json").read_text())
    man = json.loads((a.dataset / "manifest-hidden.json").read_text())
    as_of = ts(meta["as_of"])
    out = {"dataset": str(a.dataset), "generator": meta["generator"], "runs": []}
    for c in a.countries.split(","):
        alerts = load_country(a.dataset, c)
        alert_ts = {x.alert_id: x.timestamp for x in alerts}
        items = [it for it in man["items"] if it["country"] == c]
        for w in a.windows.split(","):
            q = {"window": w} if w != "whole" else {"from": meta["start"], "to": meta["end"]}
            win = window.parse_window(q, as_of)
            for kb in ([True, False] if a.kb == "both" else [a.kb == "with"]):
                nb, gb, tm = run_country(a.dataset, c, alerts, as_of, q, kb)
                s = score(nb, items, win, alert_ts)
                run = {"country": c, "window": w, "kb": kb, **tm, **s,
                       "noise_by_type": (nb.get("summary") or {}).get("by_type") or nb.get("by_type"),
                       "gaps_by_class": (gb.get("summary") or {}).get("by_class"),
                       "window_agree": (nb.get("window") or {}).get("alerts_in_window") ==
                                       (gb.get("window") or {}).get("alerts_in_window")}
                out["runs"].append(run)
                print(f"{c} {w:5s} kb={kb!s:5s} noise {tm['noise_s']:7.2f}s gaps {tm['gaps_s']:7.2f}s "
                      f"planted {sum(s['planted'].values()):3d} tp {sum(s['tp'].values()):3d} missed {len(s['missed'])} "
                      f"fp {len(s['fp'])} traps {len(s['traps'])} folded {s['folded']} withheld {s['withheld']}")
    out["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    if a.out:
        a.out.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
