"""Nour QA: compare run_abd.py output with Abd's expected counts (summary, by_type business/spec, by_class)."""
import json
import sys
from pathlib import Path

d, actual = Path(sys.argv[1]), json.load(open(sys.argv[2]))
SUMKEYS = ("alerts", "problem_alerts", "recovery_alerts", "problem_groups", "recovery_groups", "duplicates", "episodes",
           "situations_with_problem", "grouping_reduction", "situation_reduction", "alerts_per_situation")
rows = []


def cmp(sid, label, exp, act_n, act_g):
    s, a = exp.get("summary") or {}, act_n["summary"] if act_n else {}
    for k in SUMKEYS:
        if k in s:
            ak = "situations" if k == "situations_with_problem" else k
            av = a.get(ak)
            ev = s[k]
            if isinstance(ev, str) and ev.endswith("%") and isinstance(av, (int, float)):
                av = f"{av * 100:.1f}%"
            rows.append((sid, label, f"summary.{k}", ev, av, "OK" if str(ev) == str(av) else "DIFF"))
    for key, tag in (("by_type", "spec+business"), ("by_type_current_spec", "spec"), ("by_type_business", "business"),
                     ("by_type_ruled", "ruled")):
        if key in exp and act_n:
            for t, ev in exp[key].items():
                av = (act_n.get("by_type") or {}).get(t, 0)
                rows.append((sid, label, f"noise.{t} [{tag}]", ev, av, "OK" if ev == av else "DIFF"))
    for key in ("by_type", "by_class"):
        g = exp.get("_gaps") or {}
        if key in g and act_g:
            for t, ev in g[key].items():
                av = (act_g.get(key) or {}).get(t, 0)
                rows.append((sid, label, f"gaps.{key}.{t}", ev, av, "OK" if ev == av else "DIFF"))


for f in sorted(d.glob("sc-*.json")):
    sc = json.load(open(f))
    sid, e = sc["scenario_id"], sc["expected"]
    if sid == "SC-08":
        for k, lab in (("a_noise_no_kb", "a (sc-01, no KB)"),):
            r = actual[sid][lab]["XA 2h"]
            cmp(sid, lab, e[k], r["noise"], None)
            rows.append((sid, lab, "noise.FALSE_POSITIVE_CANDIDATE [business]", e[k].get("false_positive_candidates_business"),
                         r["noise"]["by_type"].get("FALSE_POSITIVE_CANDIDATE"), ""))
            rows.append((sid, lab, "noise.FALSE_POSITIVE_CANDIDATE [spec]", e[k].get("false_positive_candidates_current_spec"),
                         r["noise"]["by_type"].get("FALSE_POSITIVE_CANDIDATE"), ""))
        continue
    acts = actual[sid]
    n, g = e.get("noise") or {}, e.get("alert_gaps") or {}
    for key, r in acts.items():
        c, w = key.split(" ", 1)
        cand = [n.get(w), n.get(c), n.get({"custom 06:00Z-09:00Z": "custom_06_09"}.get(w, w))]
        ne = next((x for x in cand if isinstance(x, dict) and ("summary" in x or "by_type" in x or "by_type_business" in x)), None)
        if ne is None and ("summary" in n or "by_type" in n) and len(acts) == 1:
            ne = n
        ge = g.get(w) if isinstance(g.get(w), dict) else (g if "by_type" in g else None)
        exp = dict(ne or {})
        if ge:
            exp["_gaps"] = ge
        cmp(sid, key, exp, r["noise"], r["alert_gaps"])
w = max(len(r[2]) for r in rows)
for r in rows:
    print(f"{r[0]:6s} {r[1][:26]:26s} {r[2]:{w}s} expected={str(r[3]):8s} actual={str(r[4]):8s} {r[5]}")
print("DIFF", sum(r[5] == "DIFF" for r in rows), "of", len(rows))
