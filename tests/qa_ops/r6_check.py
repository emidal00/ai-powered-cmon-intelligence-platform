"""QA (Nour), R-6: FP candidates per key, one 24 h window per day. Checks that the keys partition the FP findings
exactly, that the headline MEDIUM count equals the keys at MEDIUM, that a key's level agrees with its findings'
confidence, that keys are unique and that no key holds a CRITICAL alert. Synthetic data only.
Usage: PYTHONPATH=<build>/src python tests/qa_ops/r6_check.py DATASET CC [--kb with|without]"""
import argparse, json, sys, statistics
from datetime import timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import score_ops as so  # noqa: E402
from cmon import window, noise  # noqa: E402
from cmon.intelligence import analyse  # noqa: E402
from cmon.reference import reference_from_documents, empty_reference  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("dataset", type=Path); ap.add_argument("country")
ap.add_argument("--kb", default="with"); a = ap.parse_args(); c = a.country
meta = json.loads((a.dataset / "meta.json").read_text()); end = so.ts(meta["as_of"]); start = so.ts(meta["start"])
al = so.load_country(a.dataset, c); kb = a.kb == "with"
ref = reference_from_documents(c, catalogue=json.loads((a.dataset / "catalogue" / f"{c}.json").read_text())) if kb else empty_reference(c)
bad = 0; rows = []
t = end
while t - timedelta(days=1) >= start - timedelta(minutes=1):
    q = {"from": (t - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), "to": t.strftime("%Y-%m-%dT%H:%M:%SZ")}
    win = window.parse_window(q, end); kept, beats, echo = window.apply(al, [], win, win.end)
    rep = analyse(kept, beats, {c: ref}, {c: win.end}, coverage_start={c: win.start})[c]
    nb = noise.assess(rep, ref if kb else None, window=echo); groups = {g.group_id: g for g in rep.groups}
    fps = {f.get("finding_id") or f.get("id"): f for f in nb["findings"] if f["type"] == "FALSE_POSITIVE_CANDIDATE"}
    keys = nb["fp_candidate_keys"]
    ids = [i for k in keys for i in k["finding_ids"]]
    errs = []
    if sorted(ids) != sorted(fps): errs.append(f"partition: keys {len(ids)} ids vs {len(fps)} FP findings")
    if len(ids) != len(set(ids)): errs.append("a finding sits under two keys")
    kk = [json.dumps([k.get("country"), k.get("resource_id"), k.get("condition_key")]) for k in keys]
    if len(kk) != len(set(kk)): errs.append("duplicate key")
    med = sum(1 for k in keys if k["level"] == "MEDIUM")
    if med != nb["summary"].get("fp_candidate_keys_medium"): errs.append("headline MEDIUM count differs")
    for k in keys:
        conf = {fps[i]["confidence"] for i in k["finding_ids"] if i in fps}
        if conf != {k["level"]}: errs.append(f"level {k['level']} vs findings {sorted(conf)} on {k.get('resource_id')}")
        if any(x.severity.name == "CRITICAL" for i in k["finding_ids"] if i in fps
               for g in fps[i]["scope"]["group_ids"] for x in groups[g].alerts): errs.append("CRITICAL in key")
        if k.get("country") not in (None, c): errs.append("key from another country")
    eps = [k["episodes"] for k in keys]
    rows.append({"day_ending": q["to"], "alerts": len(kept), "fp_episodes": len(fps), "keys": len(keys), "medium": med,
                 "low": len(keys) - med, "max_episodes_per_key": max(eps) if eps else 0, "errors": errs[:5]})
    bad += len(errs); print(json.dumps(rows[-1]), flush=True); t -= timedelta(days=1)
if rows:
    print(json.dumps({"days": len(rows), "medium_per_day": [min(r["medium"] for r in rows), max(r["medium"] for r in rows)],
                      "medium_mean": round(statistics.mean(r["medium"] for r in rows), 1),
                      "fp_episodes_mean": round(statistics.mean(r["fp_episodes"] for r in rows), 1),
                      "keys_mean": round(statistics.mean(r["keys"] for r in rows), 1), "errors": bad}))
sys.exit(1 if bad else 0)
