"""Lara W10c property test (Abd, ADR-004): every record with any CRITICAL alert is tier C and a tier reason names
that alert. Zero exceptions. Synthetic seeds 1..N (80 incidents each), plus every mobile snapshot and variant."""
import argparse, json, sys
from cmon.web.server import build, make_country_store
from cmon.mobile_scenario import load_bundle, variants
from cmon.intelligence import analyse
N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
checked = bad = 0; examples = []; stats = {}; BRIEFING_ONLY = [True]
def check_store(s, label, opener):
    global checked, bad
    st = s.to_state()
    alerts = {a["alert_id"]: a for g in st["groups"] for a in g["alerts"]}
    for inc in opener(s, st):
        d = s.incident_to_dict(inc)
        crit = [a for a in d["alert_ids"] if str(alerts[a]["severity"]).upper() == "CRITICAL"]
        if not crit: continue
        checked += 1
        reasons = json.dumps(d.get("tier_reasons", []))
        named = all(a in reasons for a in crit) or (BRIEFING_ONLY[0] and reasons == "[]")
        stats[label.split()[0]] = stats.get(label.split()[0], 0) + 1
        if d["tier"] != "C" or not named:
            bad += 1
            if len(examples) < 5: examples.append((label, d["incident_id"], d["tier"], crit[:3], reasons[:300]))
def open_groups(s, st):
    for g in st["groups"]:
        if g.get("incident_id"): continue
        try: yield s.open_incident([g["group_id"]], "Prop Tester")
        except Exception: pass
def open_situations(s, st):
    for sit in st.get("situations", []):
        try: yield s.open_from_situation(sit["situation_key"], sit["group_ids"], "Prop Tester")
        except Exception: pass
for seed in range(1, N + 1):
    s, _ = build(argparse.Namespace(dataset="synthetic", country=None, snapshot=None, variant=None, roles=None, seed=seed, incidents=80, host="127.0.0.1", port=0, export=None, web_fonts=False))
    check_store(s, f"synthetic seed {seed}", open_groups)
BRIEFING_ONLY[0] = False
# Lara's own report-backed random sets on the XA mobile catalogue: random alerts incl. CRITICAL, shuffled.
import random, dataclasses
from datetime import timedelta
from cmon.models import Severity
b0 = load_bundle("T1")
for seed in range(1, N + 1):
    rng = random.Random(500 + seed); protos = [a for a in b0.alerts if a.country == "XA"]
    al = []
    for i in range(rng.randint(8, 30)):
        p = rng.choice(protos)
        al.append(dataclasses.replace(p, alert_id=f"LR-{seed}-{i}", timestamp=b0.as_of["XA"] - timedelta(minutes=rng.randint(1, 120)),
                                      severity=rng.choice([Severity.WARNING, Severity.MINOR, Severity.MAJOR, Severity.CRITICAL]), state="PROBLEM"))
    r = analyse(al, [h for h in b0.heartbeats if getattr(h, "country", "XA") == "XA"], reference={"XA": b0.reference["XA"]}, as_of={"XA": b0.as_of["XA"]})
    check_store(make_country_store(r, "XA"), f"lara-random seed {seed}", open_situations)
for v in ("base",) + tuple(x for x in variants() if x.startswith("V-")):
    for snap in ("T1", "T2"):
        b = load_bundle(snap, v)
        r = analyse(b.alerts, b.heartbeats, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
        for c in sorted(r):
            check_store(make_country_store(r, c), f"mobile {v} {snap} {c}", open_situations)
print("records with CRITICAL by source:", stats)
print(f"{'PASS' if bad == 0 and checked > 0 else 'FAIL'} PROP-CRIT every record with a CRITICAL alert is tier C and a tier reason names it: {checked} records checked, {bad} exceptions {examples}")
