"""Lara (QA) W10c: held-out correlation accuracy on MY OWN topologies and fault injections (country XC).
Oracle (from correlation-strategy 2.2 L1-L3 and my construction, before any run): the injected root is the leading candidate; the root and every
component that depends on it (transitively) are linked in one situation; the isolated noise component is never linked.
Metrics: precision@1, precision@3, link precision/recall over alert pairs, false grouping (noise linked), determinism.
Usage: python heldout_corr.py [seeds=40]"""
import json, random, sys, itertools, copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cmon.models import Alert
from cmon.intelligence import analyse, report_to_dict
from cmon.reference import reference_from_documents
SEEDS = int(sys.argv[1]) if len(sys.argv) > 1 else 40
MODE = sys.argv[2] if len(sys.argv) > 2 else "plain"   # plain | skew (one dependent alert 45 s before the root: inside lead_tolerance 60 s)
UTC = timezone.utc
ROOT = Path(__file__).resolve().parent.parent / "clone" / "src" / "cmon" / "reference_data"
GLOBAL_POL = json.loads((ROOT / "GLOBAL" / "policies.json").read_text())
APPROVAL = {"status": "APPROVED", "submitted_by": "QA Writer One (synthetic)", "validated_by": "QA Checker Two (synthetic)",
            "approved_by": "QA Approver Three (synthetic)", "approved_at": "2026-03-01T09:00:00Z", "change_reason": "Lara held-out set"}
TITLES = {"database": "Connection pool exhausted", "server": "CPU utilisation high", "storage": "Volume read latency high",
          "network": "Interface errors high", "middleware": "Gateway error rate high", "application": "Response time high"}
SRC = {"database": ["db-mon", "apm-agent"], "server": ["os-agent", "infra-mon"], "storage": ["stor-mon", "array-health"],
       "network": ["net-mon", "snmp-poll"], "middleware": ["gw-mon", "apm-agent"], "application": ["apm-agent", "synthetic-probe"]}
def topology(rng, s):
    comps, edges = [], []
    def c(rid, cat, role, app): comps.append({"resource_id": rid, "name": rid, "category": cat, "role": role, "data_center": "XC-DC1",
                                              "application_ids": [app], "owner_team": "XC Team", "oncall_ref": "oncall-xc", "monitored_by": SRC[cat]})
    p = f"q{s:02d}"
    c(f"{p}-app", "application", "other", "APP-XC-A"); c(f"{p}-gw", "middleware", "api_gateway", "APP-XC-A")
    edges.append((f"{p}-app", f"{p}-gw", "routes_via"))
    nsvc = rng.randint(2, 4)
    for i in range(nsvc):
        c(f"{p}-svc{i}", "application", "microservice", "APP-XC-A"); edges.append((f"{p}-gw", f"{p}-svc{i}", "calls"))
    c(f"{p}-db", "database", "database", "APP-XC-A"); c(f"{p}-host", "server", "os_host", "APP-XC-A")
    c(f"{p}-stor", "storage", "storage_array", "APP-XC-A"); c(f"{p}-net", "network", "network_switch", "APP-XC-A")
    for i in range(nsvc):
        if i != 0 or rng.random() < 0.7: edges.append((f"{p}-svc{i}", f"{p}-db", "stores_in"))
    edges += [(f"{p}-db", f"{p}-host", "runs_on"), (f"{p}-host", f"{p}-stor", "stores_in"), (f"{p}-host", f"{p}-net", "routes_via")]
    shared = rng.random() < 0.5
    if shared:   # second application sharing the storage array
        c(f"{p}-b-svc", "application", "microservice", "APP-XC-B"); c(f"{p}-b-host", "server", "os_host", "APP-XC-B")
        edges += [(f"{p}-b-svc", f"{p}-b-host", "runs_on"), (f"{p}-b-host", f"{p}-stor", "stores_in")]
    c(f"{p}-iso", "server", "batch_host", "APP-XC-C")   # isolated noise component, no edges
    apps = [{"application_id": "APP-XC-A", "name": "A", "criticality": "TIER1", "customer_facing": True, "owner_team": "XC Team", "oncall_ref": "oncall-xc", "dictionary_id": None, "customer_impact_evidence_fields": []},
            {"application_id": "APP-XC-B", "name": "B", "criticality": "TIER2", "customer_facing": False, "owner_team": "XC Team", "oncall_ref": "oncall-xc", "dictionary_id": None, "customer_impact_evidence_fields": []},
            {"application_id": "APP-XC-C", "name": "C", "criticality": "TIER3", "customer_facing": False, "owner_team": "XC Team", "oncall_ref": "oncall-xc", "dictionary_id": None, "customer_impact_evidence_fields": []}]
    cat = {"schema": "cmon.catalogue/1", "country": "XC", "version": 1, "approval": APPROVAL, "data_centers": [{"dc_id": "XC-DC1", "name": "XC DC1"}],
           "applications": apps, "business_services": [], "components": comps,
           "dependencies": [{"from": a, "to": b, "type": t} for a, b, t in edges]}
    return cat, comps, edges, p
def dependents(root, edges):
    out, frontier = set(), {root}
    while frontier:
        nxt = {a for a, b, _ in edges if b in frontier} - out - {root}
        out |= nxt; frontier = nxt
    return out
rows, det_bad, load_err, FN = [], [], [], []
tp = fp = fn = 0
for s in range(SEEDS):
    rng = random.Random(7000 + s)
    cat, comps, edges, p = topology(rng, s)
    gp = copy.deepcopy(GLOBAL_POL)
    try:
        ref = reference_from_documents("XC", catalogue=cat, global_policies=gp)
    except Exception as e:
        load_err.append(str(e)[:200]); continue
    kinds = {c["resource_id"]: c["category"] for c in comps}
    root = rng.choice([f"{p}-db", f"{p}-host", f"{p}-stor", f"{p}-net", f"{p}-gw", f"{p}-svc0"])
    deps = sorted(dependents(root, edges))
    hit = rng.sample(deps, k=min(len(deps), rng.randint(1, 4))) if deps else []
    t0 = datetime(2026, 3, 10, 9, 0, tzinfo=UTC)
    alerts = []
    srcs = SRC[kinds[root]]
    alerts.append(Alert(f"H{s}-R1", t0, "XC", root, srcs[0], kinds[root], rng.choice(["major", "critical"]), TITLES[kinds[root]], state="PROBLEM"))
    alerts.append(Alert(f"H{s}-R2", t0 + timedelta(minutes=1), "XC", root, srcs[1], kinds[root], "major", TITLES[kinds[root]], state="PROBLEM"))
    for j, d in enumerate(hit):
        dt = timedelta(seconds=-45) if (MODE == "skew" and j == 0) else timedelta(minutes=rng.randint(3, 9))
        alerts.append(Alert(f"H{s}-D{j}", t0 + dt, "XC", d, SRC[kinds[d]][0], kinds[d], rng.choice(["minor", "major"]), TITLES[kinds[d]], state="PROBLEM"))
    alerts.append(Alert(f"H{s}-N", t0 + timedelta(minutes=rng.randint(0, 12)), "XC", f"{p}-iso", "os-agent", "server", "major", "Batch job runtime high", state="PROBLEM"))
    as_of = t0 + timedelta(minutes=20)
    rep = analyse(alerts, (), reference={"XC": ref}, as_of={"XC": as_of})["XC"]
    rep2 = analyse(list(reversed(alerts)), (), reference={"XC": ref}, as_of={"XC": as_of})["XC"]
    d1, d2 = report_to_dict(rep), report_to_dict(rep2)
    if json.dumps(d1["situations"], sort_keys=True, default=str) != json.dumps(d2["situations"], sort_keys=True, default=str): det_bad.append(s)
    sits = d1["situations"]
    def sit_of(aid): return next((x["situation_key"] for x in sits if aid in json.dumps(x.get("alert_ids") or x.get("snapshot", {}).get("alert_ids") or x, default=str)), None)
    root_sit = next((x for x in sits if f'"{p}-' in json.dumps(x.get("candidates", [])) and any(f"H{s}-R1" in json.dumps(x, default=str) for _ in [0])), None)
    ranked = sorted(root_sit.get("candidates", []), key=lambda c: c["rank"]) if root_sit else []
    top = [c["resource_id"] for c in ranked]
    p1 = bool(top) and top[0] == root; p3 = root in top[:3]
    # link pairs among problem alerts
    ids = [a.alert_id for a in alerts]
    out_e = {}
    for a_, b_, _ in edges: out_e.setdefault(a_, set()).add(b_)
    def reach(x, k):
        seen, fr = {x}, {x}
        for _ in range(k):
            fr = {y for z in fr for y in out_e.get(z, ())} - seen; seen |= fr
        return seen
    res = sorted({a.resource_id for a in alerts})
    par = {r: r for r in res}
    def find(r):
        while par[r] != r: r = par[r]
        return r
    iv = {r_: (min(a.timestamp for a in alerts if a.resource_id == r_), max(a.timestamp for a in alerts if a.resource_id == r_)) for r_ in res}
    W = timedelta(minutes=10)
    for x, y in itertools.combinations(res, 2):
        near = iv[x][0] <= iv[y][1] + W and iv[y][0] <= iv[x][1] + W      # L2, inclusive
        if near and (y in reach(x, 2) or x in reach(y, 2)): par[find(x)] = find(y)
    comp_of = {a.alert_id: find(a.resource_id) for a in alerts}
    beyond = [d for d in hit if find(d) != find(root)]
    sk = {i: sit_of(i) for i in ids}
    for a, b in itertools.combinations(ids, 2):
        linked = sk[a] is not None and sk[a] == sk[b]
        truth = comp_of[a] == comp_of[b]
        tp += linked and truth; fp += linked and not truth; fn += truth and not linked
        if truth and not linked and len(FN) < 6: FN.append((s, a, b, [(x.alert_id, x.resource_id, x.timestamp.strftime('%H:%M'), x.severity.name) for x in alerts if x.alert_id in (a, b)], sk[a], sk[b]))
    noise_linked = sk[f"H{s}-N"] is not None and sk[f"H{s}-N"] == sk[f"H{s}-R1"]
    rows.append({"seed": s, "root": root, "hit": hit, "top3": top[:3], "p1": p1, "p3": p3, "noise_linked": noise_linked,
                 "beyond_2_hops": beyond})
n = len(rows)
P1 = sum(r["p1"] for r in rows); P3 = sum(r["p3"] for r in rows); NL = sum(r["noise_linked"] for r in rows)
lp = tp / (tp + fp) if tp + fp else 0; lr = tp / (tp + fn) if tp + fn else 0
print(f"[mode {MODE}] Held-out correlation (synthetic test result; Lara's topologies and oracle; {n} cases, load errors {len(load_err)} {load_err[:1]})")
print(f"precision@1 {P1} of {n} ({P1/n:.2f}) | precision@3 {P3} of {n} ({P3/n:.2f}) | link precision {lp:.3f} recall {lr:.3f} (tp {tp}, fp {fp}, fn {fn}) | noise linked {NL} | non-deterministic {det_bad}")
by_root = {}
for r in rows:
    k = r["root"].split("-", 1)[1]; by_root.setdefault(k, [0, 0]); by_root[k][0] += 1; by_root[k][1] += r["p1"]
print("dependents outside the root's situation by the 2-hop rule (oracle, informational):", sum(len(r["beyond_2_hops"]) for r in rows))
print("precision@1 by root kind:", {k: f"{v[1]}/{v[0]}" for k, v in sorted(by_root.items())})
for r in rows:
    if not r["p1"]: print("  miss:", r)
if "--debug" in sys.argv:
    print(sorted(sits[0].keys()))
    for x in sits: print(x["situation_key"], x.get("alert_ids"), x.get("group_ids"))
    print([(a.alert_id, a.resource_id) for a in alerts])

for f in FN: print('  fn pair:', f)
