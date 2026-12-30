# Lara W10d: W8f dependency graph checks (country, integrity, leading path, determinism) on base and variants.
import json, random
from cmon.mobile_scenario import load_bundle, variants
from cmon.intelligence import analyse, report_to_dict, situations_view
fails = 0
def check(cid, label, cond, info=""):
    global fails
    if not cond: fails += 1
    print(("PASS " if cond else "FAIL ") + f"{cid} {label}" + (f"  [{str(info)[:400]}]" if info != "" else ""))
def rep(snap, v, shuffle=False):
    b = load_bundle(snap, v); al, hb = list(b.alerts), list(b.heartbeats)
    if shuffle: random.Random(11).shuffle(al); random.Random(12).shuffle(hb)
    return analyse(al, hb, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start), b
first = True
for v in ("base",) + tuple(x for x in variants() if x.startswith("V-")):
    for snap in ("T1", "T2"):
        r, b = rep(snap, v); r2, _ = rep(snap, v, shuffle=True)
        for c in sorted(r):
            d = report_to_dict(r[c]); d2 = report_to_dict(r2[c])
            for s, s2 in zip(d["situations"], d2["situations"]):
                g = s.get("dependency_graph")
                if g is None:
                    check(f"W8f {v} {snap} {c}", "situation has dependency_graph", False); continue
                if first: print("graph keys:", sorted(g), "node sample:", json.dumps(g["nodes"][0])[:300], "edge sample:", json.dumps((g.get("edges") or [None])[0])[:200]); first = False
                ids = {n["id"] for n in g["nodes"]}
                comps = [n for n in g["nodes"] if n.get("kind", n.get("type")) == "component"]
                bad_country = [n["id"] for n in comps if n.get("country") not in (c, None)]
                dangling = [e for e in g.get("edges", []) if e.get("source", e.get("from")) not in ids or e.get("target", e.get("to")) not in ids]
                cands = [x for x in s.get("candidates", []) if x.get("rank") == 1]
                lead = g.get("leading")
                other = "XB" if c == "XA" else "XA"
                leak = [n["id"] for n in g["nodes"] if n["id"].lower().startswith(other.lower() + "-") or n.get("country") == other]
                ok = not bad_country and not dangling and not leak and json.dumps(g, sort_keys=True) == json.dumps(s2["dependency_graph"], sort_keys=True)
                if cands: ok = ok and lead == cands[0]["resource_id"]
                check(f"W8f {v} {snap} {s['situation_key']}", "graph: same country only, no dangling edge, leading = rank-1, identical under shuffle", ok, {"bad_country": bad_country, "dangling": dangling[:2], "leak": leak, "lead": lead, "rank1": cands[:1]})
print("FAILS", fails)
