"""Nour QA: precision/recall per finding type from evaluate.py results (full variant, all windows pooled)."""
import json
import sys
from collections import Counter, defaultdict

NOISE = ["DUPLICATE", "REPETITIVE", "STORM", "FLAPPING", "SELF_RECOVERED", "FALSE_POSITIVE_CANDIDATE"]
for path in sys.argv[1:]:
    r = json.load(open(path))
    agg = defaultdict(Counter)
    traps = 0
    missed_n = Counter()
    for x in r["runs"]:
        if x["variant"] != "full":
            continue
        traps += len(x["traps"])
        for t, v in x["noise"].items():
            agg["N:" + t].update(v)
        for m in x["missed"]:
            missed_n["N:" + m.split(": ", 1)[1].split("-")[0]] += 1
        for t, v in x["gaps"].items():
            agg["G:" + t].update(v)
        for m in x["gap_missed"]:
            missed_n["G:" + m.split(": ", 1)[1].split("-X")[0]] += 1
    print(f"## {r['size']} alerts, windows {sorted({x['window'] for x in r['runs']})}, traps {traps}, peak {r['peak_rss_mb']} MB")
    print("| Module | Type | Planted (in scope) | Missed | Recall | Findings | Correct (TP + allowed) | False positive | Precision |")
    print("|---|---|---|---|---|---|---|---|---|")
    for k in sorted(agg):
        v = agg[k]
        pl, ms = v["planted"], missed_n[k]
        tot = v["tp"] + v["allowed"] + v["fp"]
        rec = f"{(pl - ms) / pl:.0%}" if pl else "n/a"
        prec = f"{(v['tp'] + v['allowed']) / tot:.0%}" if tot else "n/a"
        mod, t = k.split(":")
        print(f"| {'Noise' if mod == 'N' else 'Gaps'} | {t} | {pl} | {ms} | {rec} | {tot} | {v['tp'] + v['allowed']} | {v['fp']} | {prec} |")
