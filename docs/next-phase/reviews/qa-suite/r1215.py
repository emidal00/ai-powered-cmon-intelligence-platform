"""Lara W10c: dedicated R12.15b/c case. A approved at T1 (base, XA:MB-001). Update 1: T2 + impact 12 on MB-026 -> F1 (T2).
F1 reviewed one alert per call and submitted. Update 2: V-RECUR T2 (+ same impact) -> a new reason (T4) while PENDING_APPROVAL:
one follow_up_trigger on F1, approval refused naming it with 'return the record to the analyst', logged; status stays pending;
return + resubmit -> approval accepted. Then 10 refiring updates write nothing."""
import dataclasses
from cmon.mobile_scenario import load_bundle
from cmon.intelligence import analyse
from cmon.web.server import make_country_store
from cmon.ledger import Ledger
from cmon.workflow import WorkflowError, Status
fails = 0
def check(cid, label, cond, info=""):
    global fails
    if not cond: fails += 1
    print(("PASS " if cond else "FAIL ") + f"{cid} {label}" + (f"  [{str(info)[:400]}]" if info != "" else ""))
def report(snap, variant="base", attrs=None):
    b = load_bundle(snap, variant); al = list(b.alerts)
    if attrs: al = [dataclasses.replace(a, attributes={**dict(a.attributes or {}), **attrs[a.alert_id]}) if a.alert_id in attrs else a for a in al]
    return analyse(al, b.heartbeats, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
def tryit(f):
    try: f(); return "ACCEPTED"
    except WorkflowError as e: return "REFUSED: " + str(e)
X, Y = "analyst-x", "approver-y"
s = make_country_store(report("T1"), "XA", ledger=Ledger())
K = "XA:MB-001"; a = next(a for a in s.report.assessments if a.situation.situation_key == K)
A = s.open_from_situation(K, list(a.situation.group_ids), X).incident_id
for i in s.alert_ids(s.get(A)): s.review(A, [i], X)
s.submit(A, X, s.incident_to_dict(s.get(A))["system_recommendation"]); s.decide(A, Y, True, "ok")
IMP = {"MB-026": {"business_txn_failure_rate": "12"}}
s.update_report(report("T2", attrs=IMP)["XA"])
fr = s.incident_to_dict(s.get(A))["follow_up_review"]
F = fr.get("record_id") or [r["follow_up_record_id"] for r in fr["required_entries"]][0]
print("F1", F, "codes", [r["codes"] for r in fr["required_entries"]])
for i in s.alert_ids(s.get(F)): s.review(F, [i], X)
print("submit F1:", tryit(lambda: s.submit(F, X, s.incident_to_dict(s.get(F))["system_recommendation"])), s.get(F).status)
nA, nF = len([e for e in s.ledger.entries(country="XA") if e.incident_id == A]), len([e for e in s.ledger.entries(country="XA") if e.incident_id == F])
n_records = len(s._incidents)
s.update_report(report("T2", "V-RECUR", attrs=IMP)["XA"])
fe = [e for e in s.ledger.entries(country="XA") if e.incident_id == F][nF:]
trig = [e for e in fe if e.action == "follow_up_trigger"]
print("entries on F1 after update 2:", [(e.action, dict(e.payload).get("codes")) for e in fe])
check("R12.15a", "exactly one follow_up_trigger on F1 with a new code; no new record; A unchanged", len(trig) == 1 and len(s._incidents) == n_records and len([e for e in s.ledger.entries(country="XA") if e.incident_id == A]) == nA, ([dict(t.payload).get("codes") for t in trig], len(s._incidents) - n_records))
check("R12.15 status", "F1 stays PENDING_APPROVAL", s.get(F).status is Status.PENDING_APPROVAL, s.get(F).status)
den = lambda: len([e for e in s.ledger.entries(country="XA") if e.action == "access_denied"])
d0 = den(); r = tryit(lambda: s.decide(F, Y, True, "ok")); d1 = den()
codes = dict(trig[0].payload).get("codes") if trig else []
check("R12.15b", "approval refused, names the new reason and says 'return the record to the analyst', logged (R2.8 d)", r.startswith("REFUSED") and "return the record to the analyst" in r and all(c in r for c in codes) and d1 == d0 + 1, (r[:300], d1 - d0))
view = s.incident_to_dict(s.get(F))
check("R12.15 view", "approval view lists the trigger written since the last submission", len(s.triggers_since_submission(s.get(F))) == 1 if hasattr(s, "triggers_since_submission") else len(view.get("triggers_since_submission") or view["follow_up_review"].get("since_submission", [])) == 1, view.get("triggers_since_submission"))
print("return:", tryit(lambda: s.decide(F, Y, False, "please re-check T4")))
for i in s.alert_ids(s.get(F)):
    if i not in s.get(F).reviewed_alert_ids: s.review(F, [i], X)
print("resubmit:", tryit(lambda: s.submit(F, X, s.incident_to_dict(s.get(F))["system_recommendation"])))
n2 = len([e for e in s.ledger.entries(country="XA") if e.incident_id == F])
for _ in range(10): s.update_report(report("T2", "V-RECUR", attrs=IMP)["XA"])
check("R12.15 refire", "10 refiring updates write nothing on F1", len([e for e in s.ledger.entries(country="XA") if e.incident_id == F]) == n2)
r = tryit(lambda: s.decide(F, Y, True, "ok"))
check("R12.15c", "after return and resubmit, approval accepted", r == "ACCEPTED" and s.get(F).status is Status.APPROVED, r[:200])
print("FAILS", fails)
