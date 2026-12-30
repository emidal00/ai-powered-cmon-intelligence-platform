# Lara W10d: W8e explainability - verify each "what would change it" item by re-running the rules on my modified inputs.
import dataclasses, json
from datetime import timedelta
from cmon.mobile_scenario import load_bundle
from cmon.intelligence import analyse, report_to_dict
from cmon.models import Severity
fails = 0; verified = 0; total = 0
def check(cid, label, cond, info=""):
    global fails
    if not cond: fails += 1
    print(("PASS " if cond else "FAIL ") + f"{cid} {label}" + (f"  [{str(info)[:400]}]" if info != "" else ""))
ORDER = ["no_action", "monitor", "call_administrator"]
def rec_of(rep, aid):
    d = report_to_dict(rep)
    for s in d["situations"]:
        if aid in json.dumps(s, default=str): return s["explainability"]["recommendation"], s.get("situation_key")
    return None, None
for snap in ("T1", "T2"):
    b = load_bundle(snap); base = analyse(b.alerts, b.heartbeats, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
    for c in ("XA", "XB"):
        d = report_to_dict(base[c])
        for s in d["situations"]:
            e = s["explainability"]; key = s.get("situation_key"); rec = e["recommendation"]
            mine = set(s.get("alert_ids") or []) or {a.alert_id for a in b.alerts if a.country == c and key.split(":")[1] == a.alert_id}
            sit_alerts = [a for a in b.alerts if a.country == c and a.alert_id in json.dumps(s, default=str)]
            # why_not covers every other level
            alts = {w["alternative"] for w in e.get("why_not", [])}
            check(f"EX-1 {snap} {key}", f"why_not covers every level other than {rec}", alts == set(ORDER) - {rec}, sorted(alts))
            for w in e.get("what_would_change", []):
                t = w["text"]; total += 1
                al = list(b.alerts); ok = None; how = ""
                ids = {a.alert_id for a in sit_alerts}
                anchor = key.split(":")[1]
                if t.startswith("Without a CRITICAL alert this situation would be "):
                    target = t.split("would be ")[1].split(":")[0].strip().lower().replace(" ", "_").replace("call_administrator", "call_administrator")
                    al = [dataclasses.replace(a, severity=Severity.MAJOR) if a.alert_id in ids and a.severity == Severity.CRITICAL else a for a in al]
                    r = analyse(al, b.heartbeats, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
                    got, _ = rec_of(r[c], anchor); ok = got == {"monitor": "monitor", "no_action": "no_action"}.get(target, target); how = f"capped CRITICAL->MAJOR: {got} (claimed {target})"
                elif t.startswith("Without an alert at WARNING or higher this situation would be NO ACTION"):
                    al = [dataclasses.replace(a, severity=Severity.INFO) if a.alert_id in ids else a for a in al]
                    r = analyse(al, b.heartbeats, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
                    got, _ = rec_of(r[c], anchor); ok = got == "no_action"; how = f"all to INFO: {got}"
                elif t.startswith("Watching "):
                    res = t.split("Watching ")[1].split(".")[0]
                    proto = next(a for a in sit_alerts if a.resource_id == res and a.state != "OK")
                    crit = dataclasses.replace(proto, alert_id="L-CF-C", severity=Severity.CRITICAL, timestamp=proto.timestamp + timedelta(seconds=30))
                    r = analyse(al + [crit], b.heartbeats, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
                    g1, _ = rec_of(r[c], anchor)
                    other = "os-agent" if proto.source != "os-agent" else "apm-agent"
                    maj = dataclasses.replace(proto, alert_id="L-CF-M", severity=Severity.MAJOR, source=other, timestamp=proto.timestamp + timedelta(seconds=30))
                    maj0 = dataclasses.replace(proto, alert_id="L-CF-M0", severity=Severity.MAJOR, timestamp=proto.timestamp + timedelta(seconds=20))
                    r2 = analyse(al + [maj, maj0], b.heartbeats, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
                    g2, _ = rec_of(r2[c], anchor)
                    ok = g1 == "call_administrator" and g2 == "call_administrator"; how = f"+CRITICAL: {g1}; +MAJOR from 2 sources: {g2}"
                elif t.startswith("Nothing needs watching yet"):
                    proto = sit_alerts[0]
                    w_ = dataclasses.replace(proto, alert_id="L-CF-W", severity=Severity.WARNING, state="PROBLEM", timestamp=proto.timestamp + timedelta(seconds=30))
                    r = analyse(al + [w_], b.heartbeats, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
                    got, _ = rec_of(r[c], anchor); ok = got == "monitor"; how = f"+WARNING problem: {got}"
                elif t.startswith("MONITOR under Rule 1R if"):
                    ok = None; how = "conditional on K0-K6 (covered by the SD-3 tests)"
                if ok is None:
                    print(f"INFO {snap} {key}: not re-run: {t[:90]} ({how})"); total -= 1; continue
                verified += bool(ok)
                check(f"EX-2 {snap} {key}", f"'{t[:70]}...' verified by re-running the rules", ok, how)
print(f"EK-1 (my run): {verified} of {total} 'what would change it' items verified by re-running the rules")
# W8e snapshot keys present and typed
from cmon.web.server import make_country_store
b = load_bundle("T2", "V-IMPACT-HI"); r = analyse(b.alerts, b.heartbeats, reference=b.reference, as_of=b.as_of)
s = make_country_store(r, "XA")
for a in s.report.assessments:
    sn = s._snap(a)
    miss = [k for k in ("max_severity", "effective_criticality", "affected_applications", "affected_application_details") if k not in sn]
    ci = sn["customer_impact"]
    if ci.get("status") == "observed":
        print("INFO observed customer_impact entry:", json.dumps(ci)[:400])
        has_val = all(("value" in o and "threshold" in o) for o in ci.get("observed", [])) or ("value" in ci and "threshold" in ci)
        check("W8e impact", "observed impact in the snapshot carries value and threshold", has_val, ci)
    check(f"W8e keys {sn['situation_key']}", "snapshot has max_severity, effective_criticality, affected_applications, affected_application_details", not miss, miss)
print("FAILS", fails)
