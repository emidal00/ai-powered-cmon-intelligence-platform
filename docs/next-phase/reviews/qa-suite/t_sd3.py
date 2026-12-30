# Lara W10d: SD-3 (R14) on my own variants of V-SD3, built in code from the bundle. Oracle = R14 text.
import copy, dataclasses, json, random, os, tempfile
from pathlib import Path
from datetime import datetime, timedelta, timezone
from cmon.mobile_scenario import load_bundle
from cmon.intelligence import analyse
from cmon.reference import load_country_reference, default_reference_root
from cmon.web.server import make_country_store, load_mobile
from cmon.workflow import WorkflowError
fails = 0
def check(cid, label, cond, info=""):
    global fails
    if not cond: fails += 1
    print(("PASS " if cond else "FAIL ") + f"{cid} {label}" + (f"  [{info}]" if info != "" else ""))
UTC = timezone.utc
T = lambda s: datetime.fromisoformat(s).replace(tzinfo=UTC)
VDIR = os.path.join(os.getcwd(), "src/cmon") + "/scenarios/mobile_banking/variants"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "refs_" + os.path.basename(__file__)[:-3]); os.makedirs(OUT, exist_ok=True)
base = load_bundle("T2", "V-SD3")
def ref_with(cat_edit=None, pol_edit=None):
    cat = json.load(open(f"{VDIR}/XA-catalogue-v4-sd3.json")); pol = json.load(open(f"{VDIR}/XA-policies-sd3.json"))
    if cat_edit: cat_edit(cat)
    if pol_edit: pol_edit(pol)
    cp, pp = f"{OUT}/cat-{random.random()}.json", f"{OUT}/pol-{random.random()}.json"
    json.dump(cat, open(cp, "w")); json.dump(pol, open(pp, "w"))
    r = dict(base.reference); r["XA"] = load_country_reference(default_reference_root(), "XA", catalogue_path=Path(cp), policies_path=Path(pp)); return r
def A(aid, ts, sev, title="Connection pool exhausted", state="PROBLEM", res="loy-db-01", src="db-mon", attrs=None):
    proto = next(a for a in base.alerts if a.alert_id == "SD3-1")
    from cmon.models import Severity
    return dataclasses.replace(proto, alert_id=aid, timestamp=T(ts), severity=Severity[sev], title=title, state=state, resource_id=res, source=src,
                               attributes=attrs if attrs is not None else {})
def run(alerts=None, beats=None, ref=None, coverage="keep", as_of=None, shuffle=False):
    al = list(alerts if alerts is not None else base.alerts); hb = list(beats if beats is not None else base.heartbeats)
    if shuffle: random.Random(7).shuffle(al); random.Random(8).shuffle(hb)
    cov = base.coverage_start if coverage == "keep" else coverage
    ao = dict(base.as_of); 
    if as_of: ao["XA"] = T(as_of)
    rep = analyse(al, hb, reference=ref or base.reference, as_of=ao, coverage_start=cov)
    s = make_country_store(rep, "XA")
    sit = next(a for a in s.report.assessments if "SD3-1" in s._snap(a)["alert_ids"])
    sn = s._snap(sit)
    ks = {k["code"]: k["outcome"] for k in sn.get("recovery_checks") or ()}
    ex = [e["text"] for e in sn["explanation"]]
    return s, sit, sn, ks, ex
def without(*ids): return [a for a in base.alerts if a.alert_id not in ids]
def swap(aid, **kw): return [dataclasses.replace(a, **kw) if a.alert_id == aid else a for a in base.alerts]
ALLP = {f"K{i}": "PASS" for i in range(7)}
# D1
s, sit, sn, ks, ex = run()
check("R14.D1", "V-SD3 (analyse with coverage_start): K0-K6 PASS, MONITOR, Rule 1R", ks == ALLP and sn["recommendation"] == "monitor" and sn["situation_rule"] == "Rule 1R", (ks, sn["recommendation"], sn["situation_rule"]))
check("R14.11", "MONITOR wording with (SD3-1) and exact group line", "MONITOR: recovered CRITICAL, all recovery checks passed (K0–K6). Without these checks this would be CALL ADMINISTRATOR under Rule 1 (SD3-1)." in ex and "Group: CALL ADMINISTRATOR (Rule 1). Situation: MONITOR under Rule 1R (all recovery checks passed; see checklist)." in ex)
check("R14.13", "7 check lines labelled DERIVED", len([e for e in sn["explanation"] if e["code"] == "RCHECK" and e["label"] == "DERIVED"]) == 7)
check("R14.1b", "group itself stays CALL Rule 1", any(g["recommendation"] == "call_administrator" for g in sn["groups"]))
s2, _, sn2, ks2, _ = run(shuffle=True)
check("R14.16", "same inputs shuffled -> same checks, lines and recommendation", ks2 == ks and sn2["recommendation"] == sn["recommendation"] and [e["text"] for e in sn2["explanation"]] == ex)
# no recovery -> no checklist
s, sit, sn, ks, ex = run(alerts=without("SD3-2"))
check("R14.1", "without the recovery SD3-2: no checklist, no Rule 1R", not ks and sn["situation_rule"] != "Rule 1R" and not any("Rule 1R" in e for e in ex), (ks, sn["situation_rule"]))
# D2 TIER1
def tier1(c):
    for a in c["applications"]:
        if a["application_id"] == "APP-XA-LOY": a["criticality"] = "TIER1"
s, sit, sn, ks, ex = run(ref=ref_with(tier1))
lines = [e for e in ex if e.startswith("CALL retained")]
check("R14.D2", "TIER1 -> K1 FAIL, CALL, one line 'CALL retained: K1 FAIL: ...'", ks.get("K1") == "FAIL" and sn["recommendation"] == "call_administrator" and len(lines) == 1 and lines[0].startswith("CALL retained: K1 FAIL:"), (ks, lines))
# unmapped -> K1 UNKNOWN
def unmap(c): c["components"] = [x for x in c["components"] if x["resource_id"] != "loy-db-01"]
s, sit, sn, ks, ex = run(ref=ref_with(unmap))
check("R14.5", "loy-db-01 unmapped -> K1 UNKNOWN, CALL", ks.get("K1") == "UNKNOWN" and sn["recommendation"] == "call_administrator", ks)
# D3 no mandatory_call
def nomand(p):
    for x in p["policies"]:
        x.pop("mandatory_call", None)
s, sit, sn, ks, ex = run(ref=ref_with(pol_edit=nomand))
lines = [e for e in ex if e.startswith("CALL retained")]
alltext = " ".join(ex + [k.get("reason", "") for k in sn["recovery_checks"]])
check("R14.D3", "no mandatory_call -> K6 UNKNOWN, one line", ks.get("K6") == "UNKNOWN" and len(lines) == 1 and lines[0].startswith("CALL retained: K6 UNKNOWN:"), (ks, lines))
check("R14.10", "D3 report states both limits (outside-CMON policies; until owners set false...)", "outside CMON" in alltext and ("cannot give MONITOR" in alltext or "Rule 1R cannot" in alltext), [e for e in ex if "limit" in e.lower() or "outside" in e][:3])
def mtrue(p):
    for x in p["policies"]:
        if x.get("application_id") == "APP-XA-LOY": x["mandatory_call"] = True
s, sit, sn, ks, ex = run(ref=ref_with(pol_edit=mtrue))
check("R14.10b", "mandatory_call true -> K6 FAIL", ks.get("K6") == "FAIL", ks)
def mno(p):
    for x in p["policies"]:
        if x.get("application_id") == "APP-XA-LOY": x["mandatory_call"] = "no"
try:
    ref_with(pol_edit=mno); check("R14.10c", "mandatory_call \"no\" fails to load naming file and field", False, "loaded")
except Exception as e:
    check("R14.10c", "mandatory_call \"no\" fails to load naming file and field", "mandatory_call" in str(e) and "pol-" in str(e), str(e)[:160])
# D4: problem 09:10, recovery 09:22 (12 min), no impact field present
al = [a for a in base.alerts if a.alert_id not in ("SD3-1", "SD3-2")] + [A("SD3-1", "2026-03-10T09:10:00", "CRITICAL"), A("SD3-2", "2026-03-10T09:22:00", "INFO", state="OK")]
hb = [h for h in base.heartbeats if not (h.resource_id == "loy-db-01" and h.healthy)] + [dataclasses.replace(next(h for h in base.heartbeats if h.resource_id == "loy-db-01" and h.healthy), timestamp=T("2026-03-10T09:24:00"))]
s, sit, sn, ks, ex = run(alerts=al, beats=hb)
lines = [e for e in ex if e.startswith("CALL retained")]
check("R14.D4", "12 min, no impact value -> K2 FAIL then K4 UNKNOWN, two lines in K order", ks.get("K2") == "FAIL" and ks.get("K4") == "UNKNOWN" and len(lines) == 2 and lines[0].startswith("CALL retained: K2 FAIL") and lines[1].startswith("CALL retained: K4 UNKNOWN"), (ks, lines))
k2 = next(k for k in sn["recovery_checks"] if k["code"] == "K2")
check("R14.6b", "K2 report shows transient_max used", "10 min" in k2["reason"], k2["reason"])
# K2 boundary: exactly 10 min
al = [a for a in base.alerts if a.alert_id not in ("SD3-1", "SD3-2")] + [A("SD3-1", "2026-03-10T09:10:00", "CRITICAL", attrs={"business_txn_failure_rate": "1"}), A("SD3-2", "2026-03-10T09:20:00", "INFO", state="OK")]
s, sit, sn, ks, ex = run(alerts=al, beats=hb)
check("R14.6", "recovery after exactly 10 min -> K2 PASS", ks.get("K2") == "PASS", ks)
# K4 FAIL 7
s, sit, sn, ks, ex = run(alerts=swap("SD3-1", attributes={"business_txn_failure_rate": "7"}))
check("R14.8", "impact value 7 > 5 -> K4 FAIL", ks.get("K4") == "FAIL" and sn["recommendation"] == "call_administrator", ks)
# D6: no coverage_start -> K3 UNKNOWN with 08:50:00
s, sit, sn, ks, ex = run(coverage=None)
k3 = next(k for k in sn["recovery_checks"] if k["code"] == "K3")
lines = [e for e in ex if e.startswith("CALL retained")]
check("R14.D6", "no coverage_start -> K3 UNKNOWN 'no data before 08:50:00 UTC; 24 h window not covered' (9.9-1)", ks.get("K3") == "UNKNOWN" and lines == ["CALL retained: K3 UNKNOWN: no data before 08:50:00 UTC; 24 h window not covered"], (ks.get("K3"), lines))
s, sit, sn, ks, ex = run(coverage={"XA": T("2026-03-09T09:45:01")})
check("R14.7a", "coverage_start 1 s later than as_of-24h -> UNKNOWN", ks.get("K3") == "UNKNOWN", ks.get("K3"))
# K3 earlier episode exactly at as_of-24h (inclusive) -> FAIL; 1 s earlier -> PASS
for ts, exp in (("2026-03-09T09:45:00", "FAIL"), ("2026-03-09T09:44:59", "PASS")):
    rt = (T(ts) + timedelta(minutes=3)).isoformat()[:19]
    al = list(base.alerts) + [A("L-OLD1", ts, "MAJOR", attrs={"business_txn_failure_rate": "1"}), A("L-OLD2", rt, "INFO", state="OK")]
    s, sit, sn, ks, ex = run(alerts=al, coverage={"XA": T("2026-03-09T09:00:00")})
    check("R14.7 " + ts, f"earlier episode on same key at {ts} -> K3 {exp}", ks.get("K3") == exp, (ks.get("K3"), [k["reason"] for k in sn["recovery_checks"] if k["code"] == "K3"]))
# D5: Rule 2 also applies (MAJOR from a second source)
al = list(base.alerts) + [A("L-R2", "2026-03-10T09:21:00", "MAJOR", src="os-agent", attrs={"business_txn_failure_rate": "1"})]
s, sit, sn, ks, ex = run(alerts=al)
lines = [e for e in ex if e.startswith("CALL retained")]
check("R14.2", "Rule 2 also applies -> CALL, the 'Rule 2 also applies' line, checklist shown, no K line", sn["recommendation"] == "call_administrator" and any(l.startswith("CALL retained: Rule 2 also applies (") and l.endswith("recovery checks cannot change this recommendation.") for l in lines) and not any(l.startswith("CALL retained: K") for l in lines) and len(ks) == 7, (lines, ks))
# D8: an ongoing WARNING episode on the same component, other condition
al = list(base.alerts) + [A("L-W1", "2026-03-10T09:30:00", "WARNING", title="Disk usage high", attrs={})]
s, sit, sn, ks, ex = run(alerts=al)
check("R14.D8", "ONGOING WARNING episode in the situation -> K5 FAIL", ks.get("K5") == "FAIL" and sn["recommendation"] == "call_administrator", (ks, sn["situation_key"]))
# K0 at as_of before quiet period ends (09:30: recovery 09:24 + 15 min)
s, sit, sn, ks, ex = run(as_of="2026-03-10T09:30:00", alerts=list(base.alerts), beats=[h for h in base.heartbeats if h.timestamp <= T("2026-03-10T09:30:00")])
check("R14.4", "as_of 09:30 (quiet period running) -> K0 FAIL", ks.get("K0") == "FAIL", ks)
# R14.3 two CRITICAL components, one TIER1, one UNKNOWN -> K1 FAIL (use mb-db-01 TIER1 is in another situation; simulate with second unmapped crit)
al = list(base.alerts) + [A("L-C2", "2026-03-10T09:20:30", "CRITICAL", res="loy-db-02", attrs={"business_txn_failure_rate": "1"}), A("L-C2R", "2026-03-10T09:23:00", "INFO", res="loy-db-02", state="OK")]
def add_dep(c):
    for a in c["applications"]:
        if a["application_id"] == "APP-XA-LOY": a["criticality"] = "TIER1"
s, sit, sn, ks, ex = run(alerts=al)
print("INFO R14.3 two CRITICAL components (loy-db-02 unmapped):", sn["situation_key"], ks, [k["reason"][:120] for k in sn["recovery_checks"] if k["code"] == "K1"])
# R14.14 override direction against Rule 1R MONITOR (store)
s, sit, sn, ks, ex = run()
inc = s.open_from_situation(sit.situation.situation_key, list(sit.situation.group_ids), "Ana Lee")
d = s.incident_to_dict(inc)
check("R14.14a", "record's system recommendation equals the situation recommendation (MONITOR, Rule 1R)", d["system_recommendation"] == "monitor", d["system_recommendation"])
for aid in s.alert_ids(s.get(inc.incident_id)):
    pass
s.review(inc.incident_id, s.alert_ids(s.get(inc.incident_id)), "Ana Lee")
try:
    s.submit(inc.incident_id, "Ana Lee", "monitor"); r = "ACCEPTED " + str(s.incident_to_dict(s.get(inc.incident_id))["override_direction"])
except WorkflowError as e: r = "REFUSED " + str(e)
check("R14.14b", "analyst chooses MONITOR on a Rule 1R situation -> no override, no reason needed", r.startswith("ACCEPTED") and "None" in r or r.endswith("none"), r)
# demonstration T1 / T2
for snap, exp in (("T1", "none"), ("T2", "checklist")):
    rep = load_mobile(snap); s = make_country_store(rep, "XA")
    with_chk = [(a.situation.situation_key, {k["code"]: k["outcome"] for k in s._snap(a)["recovery_checks"]}, s._snap(a)["recommendation"]) for a in s.report.assessments if s._snap(a).get("recovery_checks")]
    if snap == "T1":
        check("R14.16 T1", "demonstration T1: no checklist", not with_chk, with_chk)
    else:
        k3 = [k["reason"] for a in s.report.assessments for k in (s._snap(a).get("recovery_checks") or ()) if k["code"] == "K3"]
        check("R14.16 T2", "demonstration T2: K3 UNKNOWN 'no data before 08:50:00 UTC', K0 FAIL, CALL retained", with_chk and all(c[1]["K3"] == "UNKNOWN" and c[1]["K0"] == "FAIL" and c[2] == "call_administrator" for c in with_chk) and any("no data before 08:50:00 UTC" in r for r in k3), (with_chk, k3))
# server path for V-SD3
s = make_country_store(load_mobile("T2", "V-SD3"), "XA")
v = [(a.situation.situation_key, s._snap(a)["recommendation"], {k["code"]: k["outcome"] for k in s._snap(a)["recovery_checks"]}) for a in s.report.assessments if "SD3" in a.situation.situation_key]
check("R14.16 server", "web server path (load_mobile T2 V-SD3) gives MONITOR Rule 1R, all PASS", v and v[0][1] == "monitor" and v[0][2] == ALLP, v)
print("FAILS", fails)
