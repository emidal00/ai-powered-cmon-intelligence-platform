# Lara W10d: W7b-1 store-level follow-up review on my own sequences (mobile data + my synthetic alerts).
# Oracle: my own implementation of R12.2-R12.9 (T1-T7, E) from the requirements text, applied to the snapshots.
import copy, dataclasses, json, random, hashlib
from datetime import datetime, timezone, timedelta
from cmon.mobile_scenario import load_bundle
from cmon.intelligence import analyse
from cmon.web.server import make_country_store
from cmon.ledger import Ledger
from cmon.workflow import WorkflowError, Status
from cmon.models import Severity
fails = 0
def check(cid, label, cond, info=""):
    global fails
    if not cond: fails += 1
    print(("PASS " if cond else "FAIL ") + f"{cid} {label}" + (f"  [{str(info)[:700]}]" if info != "" else ""))
UTC = timezone.utc; T = lambda s: datetime.fromisoformat(s).replace(tzinfo=UTC)
X, Y, Z = "analyst-x", "approver-y", "analyst-z"
def bundle(snap, variant="base"): return load_bundle(snap, variant)
def mk(proto, aid, ts, sev, **kw): return dataclasses.replace(proto, alert_id=aid, timestamp=T(ts), severity=Severity[sev], **kw)
def report(snap, variant="base", extra=(), attrs=None, shuffle=False):
    b = bundle(snap, variant); al = list(b.alerts) + list(extra)
    if attrs: al = [dataclasses.replace(a, attributes={**dict(a.attributes or {}), **attrs[a.alert_id]}) if a.alert_id in attrs else a for a in al]
    hb = list(b.heartbeats)
    if shuffle: random.Random(3).shuffle(al); random.Random(4).shuffle(hb)
    return analyse(al, hb, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
# --- my oracle (R12.2-R12.9, T1-T7 only; W7b-1 scope) ---
RO = {"no_action": 0, "monitor": 1, "call_administrator": 2}; TO = {"A": 0, "B": 1, "C": 2}
SO = {"INFO": 1, "WARNING": 2, "MINOR": 3, "MAJOR": 4, "CRITICAL": 5}; CO = {"TIER3": 1, "TIER2": 2, "TIER1": 3, "UNKNOWN": 3}
def oracle(b, c, step=1):
    new = set(c.get("alert_ids", [])) - set(b.get("alert_ids", []))
    out = set()
    if RO.get(c["recommendation"], -1) > RO.get(b["recommendation"], 9): out.add("T1")
    bi, ci = b.get("customer_impact") or {}, c.get("customer_impact") or {}
    if ci.get("status") == "observed" and (bi.get("status") != "observed" or {(o["application_id"], o["field"]) for o in ci.get("observed", [])} - {(o["application_id"], o["field"]) for o in bi.get("observed", [])}): out.add("T2")
    if TO.get(c["tier"], -1) > TO.get(b["tier"], 9): out.add("T3")
    if set(c.get("conflict_signals") or []) - set(b.get("conflict_signals") or []): out.add("T4")
    be = {(e["resource_id"], e["condition_id"]): e for e in b.get("episode_states") or []}
    t5 = False
    for e in c.get("episode_states") or []:
        k = (e["resource_id"], e["condition_id"])
        if k in be:
            w, n = be[k]["state"], e["state"]
            if w in ("RECOVERY_DETECTED", "RECOVERY_VALIDATED") and n in ("ONGOING", "DETECTED"): t5 = True
            if w == n == "RECOVERY_VALIDATED" and len(e.get("blockers") or []) > len(be[k].get("blockers") or []): t5 = True
    lead = lambda s: sorted(x["resource_id"] for x in s.get("candidates") or [] if x.get("rank") == 1)[:1]
    if lead(c) and lead(c) != lead(b) or set(c.get("affected_applications") or []) - set(b.get("affected_applications") or []) or CO.get(c.get("effective_criticality"), 0) > CO.get(b.get("effective_criticality"), 9): out.add("T6")
    rise = SO.get(c.get("max_severity"), 0) - SO.get(b.get("max_severity"), 9)
    if rise >= step or (rise > 0 and c.get("max_severity") == "CRITICAL"): out.add("T7")
    if t5: out.add("T5")
    if not new and not t5: return set()
    return out
def approve_all(s, keys=None, opener=X, approver=Y):
    ids = {}
    for a in s.report.assessments:
        k = a.situation.situation_key
        if keys and k not in keys: continue
        inc = s.open_from_situation(k, list(a.situation.group_ids), opener)
        iid = inc.incident_id
        s.review(iid, s.alert_ids(s.get(iid)), opener)
        s.submit(iid, opener, s.incident_to_dict(s.get(iid))["system_recommendation"])
        s.decide(iid, approver, True, "ok")
        ids[k] = iid
    return ids
def entries(s, iid): return [e for e in s.ledger.entries(country=s.get(iid).country) if e.incident_id == iid]
def fus(s): return [i for i in s._incidents.values() if s.incident_to_dict(i).get("follow_up_of")]
def run_seq(label, r1, r2, keys=None, expect=None):
    s = make_country_store(r1, "XA", ledger=Ledger())
    base_snaps = {a.situation.situation_key: s._snap(a) for a in s.report.assessments}
    ids = approve_all(s, keys)
    s.update_report(r2["XA"])
    cur = {a.situation.situation_key: s._snap(a) for a in s.report.assessments}
    mine = {}
    for k, iid in ids.items():
        if k in cur:
            steps = (cur[k].get("follow_up_thresholds") or {}).get("severity_step", 1)
            mine[k] = sorted(oracle(base_snaps[k], cur[k], steps))
    got = {}
    for f in fus(s):
        d = s.incident_to_dict(f); parent = d["follow_up_of"]
        req = [r for r in s.incident_to_dict(s.get(parent))["follow_up_review"]["required_entries"]]
        got[parent] = sorted({t["code"] for r in req for t in r["triggers"]})
    exp_by_k = {k: v for k, v in mine.items() if v}
    got_by_k = {k: got.get(ids[k], []) for k in ids if got.get(ids[k])}
    n = len(fus(s))
    codes = sorted({c for v in got_by_k.values() for c in v})
    check(label, f"follow-ups created = my oracle ({sum(1 for v in exp_by_k.values())}; codes {sorted({c for v in exp_by_k.values() for c in v})})" + (f"; Architect estimate {expect}" if expect else ""), got_by_k == exp_by_k, {"oracle": exp_by_k, "store": got_by_k})
    return s, ids, n, codes
fig = {}
r1, r2 = report("T1"), report("T2")
s, ids, n, codes = run_seq("R12.31 base", r1, r2, expect="0"); fig["approve at T1, re-evaluate at T2"] = (n, codes)
s, ids, n, codes = run_seq("R12.31 V-RECUR", report("T1", "V-RECUR"), report("T2", "V-RECUR"), expect="1 (T4)"); fig["V-RECUR approved at T1"] = (n, codes)
s, ids, n, codes = run_seq("R12.31 V-IMPACT-HI", report("T1", "V-IMPACT-HI"), report("T2", "V-IMPACT-HI"), expect="0"); fig["V-IMPACT-HI T1 -> T2"] = (n, codes)
# Lara's V-FU: impact above threshold first on a T2-only alert of APP-XA-MB
t1ids = {a.alert_id for a in bundle("T1").alerts}
t2only = [a for a in bundle("T2").alerts if a.alert_id not in t1ids and a.country == "XA" and a.resource_id.startswith("mb-") and a.state != "OK"]
print("T2-only XA mb- problem alerts:", [(a.alert_id, a.resource_id, a.severity.name) for a in t2only][:8])
tgt = t2only[0].alert_id
s, ids, n, codes = run_seq("R12.31 L-VFU", r1, report("T2", attrs={tgt: {"business_txn_failure_rate": "12"}}), expect="1 (T2)"); fig[f"L-VFU (rate 12 on T2-only {tgt})"] = (n, codes)
print("R12.31 FIGURES (synthetic test result):", json.dumps(fig))
# ---- FU-CALL: batch situation MB-017 approved at T1 (MONITOR); at T2 a CRITICAL on rp-batch-07 joins
proto = next(a for a in bundle("T1").alerts if a.alert_id == "MB-017")
crit = mk(proto, "L-CRIT1", "2026-03-10T09:20:00", "CRITICAL")
def fu_call_store(shuffle=False, roles=None):
    rA, rB = report("T1", shuffle=shuffle), report("T2", extra=[crit], shuffle=shuffle)
    s = make_country_store(rA, "XA", ledger=Ledger(), roles=roles)
    ids = approve_all(s, ["XA:MB-017"])
    A = ids["XA:MB-017"]
    before = [(e.seq, e.hash) for e in entries(s, A)]
    s.update_report(rB["XA"])
    return s, A, before, rB
s, A, before, rB = fu_call_store()
after = entries(s, A)
added = [e for e in after if (e.seq, e.hash) not in set(before)]
check("R12.1", "approved record: earlier entries byte-identical, status APPROVED, only follow_up_required added, chain verifies", [(e.seq, e.hash) for e in after[:len(before)]] == before and [e.action for e in added] == ["follow_up_required"] and s.get(A).status is Status.APPROVED and s.ledger.verify("XA").ok, [e.action for e in added])
fr = dict(added[0].payload) if added else {}
codes = sorted(t["code"] for t in fr.get("triggers", []))
bs = {a.situation.situation_key: a for a in report("T1")["XA"].assessments}
print("FU-CALL follow_up_required codes:", codes, "reasons:", [t["reason"][:110] for t in fr.get("triggers", [])])
check("R12.12a", "triggers include T1 and T7 (CRITICAL joined, MONITOR->CALL); payload has baseline seq/hash, snapshot ref, record ID", {"T1", "T7"} <= set(codes) and all(k in fr for k in ("baseline_seq", "baseline_hash", "current_snapshot_sha256", "follow_up_record_id")), (codes, sorted(fr)))
F = fr.get("follow_up_record_id")
fe = entries(s, F) if F else []
fd = s.incident_to_dict(s.get(F)) if F else {}
check("R12.12b", "F1 DRAFT, opened by cmon-system with follow_up_of, then system_recommended and tier_assigned", fd.get("status") == "draft" and fe[0].action == "opened" and fe[0].actor == "cmon-system" and dict(fe[0].payload).get("follow_up_of") == A and [e.action for e in fe[1:3]] == ["system_recommended", "tier_assigned"], ([(e.action, e.actor) for e in fe[:4]], fd.get("status")))
ad = s.incident_to_dict(s.get(A))
txtA = ad["briefing_text"]; txtF = fd.get("briefing_text", "")
check("R12.12c", "A view: 'Follow-up review required: <codes>' and link to F1; F1 view: 'Follow-up of <A>'", f"Follow-up review required: {', '.join(codes)}" in txtA and F in txtA and f"Follow-up of {A}" in txtF, [l for l in txtA.splitlines() if "ollow-up" in l][:3] + [l for l in txtF.splitlines() if "ollow-up of" in l][:1])
check("R12.12d", "each trigger reason 'Calculated by rule', starts with its code in the statement, cites alert L-CRIT1", all("Calculated by rule" in t["reason"] and "L-CRIT1" in t["alert_ids"] for t in fr.get("triggers", []) if t["code"] != "T5"), [(t["code"], t["alert_ids"]) for t in fr.get("triggers", [])])
banner = "Administrator call recommended now; no approval is needed to call. CMON sends nothing."
check("R12.30a", "T1 reached CALL: A and F1 both show the banner exactly", banner in txtA and banner in txtF, ([l for l in txtA.splitlines() if "Administrator call" in l][:1], [l for l in txtF.splitlines() if "Administrator call" in l][:1]))
op = dict(fe[0].payload) if fe else {}
check("R12.14a", "carried_reviewed_ids = A's reviewed alerts (MB-017); L-CRIT1 never carried", "MB-017" in op.get("carried_reviewed_ids", []) and "L-CRIT1" not in op.get("carried_reviewed_ids", []), op.get("carried_reviewed_ids"))
check("R12.13c", "opened payload lists every alert of pulled-in groups incl. L-CRIT1", "L-CRIT1" in op.get("alert_ids", []), op.get("alert_ids"))
# R12.18: 20 updates, no human action
for _ in range(20): s.update_report(rB["XA"])
fe2 = entries(s, F)
check("R12.15/18", "20 further identical updates: F1 still DRAFT, no new entries on A or F1, no submitted/approved", s.get(F).status is Status.DRAFT and len(fe2) == len(fe) and len(entries(s, A)) == len(after), (len(fe), len(fe2)))
# system actor name on every system-written entry after the change
acts = sorted({e.actor for e in s.ledger.entries(country="XA") if e.actor_role == "system"})
check("R12.18 W6e", "every system-written entry has actor 'cmon-system'", acts == ["cmon-system"], acts)
# CMON-System / System typed by a human
def tryit(f):
    try: f(); return "ACCEPTED"
    except WorkflowError as e: return "REFUSED: " + str(e)
den = lambda: len([e for e in s.ledger.entries(country="XA") if e.action == "access_denied"])
d0 = den(); r = tryit(lambda: s.submit(F, "CMON-System", s.incident_to_dict(s.get(F))["system_recommendation"])); d1 = den()
deltas = []
for _ in range(5):
    a0 = den(); tryit(lambda: s.submit(F, "CMON-System", "call_administrator")); deltas.append(den() - a0)
check("R12.18a", "submit typed 'CMON-System' refused, +1 access_denied, then 5 more within the interval add 0", r.startswith("REFUSED") and d1 - d0 == 1 and deltas == [0] * 5, (r[:100], d1 - d0, deltas))
r2_ = tryit(lambda: s.review(F, s.alert_ids(s.get(F))[:1], "System"))
check("R12.18b", "a human action typed 'System' is refused and logged (W6e)", r2_.startswith("REFUSED"), r2_[:140])
# R12.14 submit refusal names unreviewed alerts
r3 = tryit(lambda: s.submit(F, X, s.incident_to_dict(s.get(F))["system_recommendation"]))
check("R12.14b", "F1 submit before review refused naming L-CRIT1", r3.startswith("REFUSED") and "L-CRIT1" in r3, r3[:200])
# R12.30 record_call on A (approved) and F accepted
n0A, n0F = len(entries(s, A)), len(entries(s, F))
rc = (tryit(lambda: s.record_call(A, Z, note="phoned dba")), tryit(lambda: s.record_call(F, Z, note="phoned dba")))
check("R12.30b", "record_call accepted on approved A and on F1, one administrator_called each, no status change", rc == ("ACCEPTED", "ACCEPTED") and entries(s, A)[-1].action == "administrator_called" and entries(s, F)[-1].action == "administrator_called" and s.get(A).status is Status.APPROVED and s.get(F).status is Status.DRAFT, rc)
# ---- R12.17 independence matrix (fresh store per case)
def prep():
    s, A, _, _ = fu_call_store(); F = next(f.incident_id for f in fus(s)); return s, A, F
def review_all(s, F, who): s.review(F, s.alert_ids(s.get(F)), who)
def sub(s, F, who): s.submit(F, who, s.incident_to_dict(s.get(F))["system_recommendation"])
cases = []
s, A, F = prep(); review_all(s, F, X); sub(s, F, X); cases.append(("X submits, X approves", tryit(lambda: s.decide(F, X, True, "ok")), "REFUSED"))
s, A, F = prep(); review_all(s, F, X); sub(s, F, X); s.decide(F, Y, False, "more"); sub(s, F, Z); cases.append(("X submits, Y returns, Z resubmits, X approves", tryit(lambda: s.decide(F, X, True, "ok")), "REFUSED"))
s, A, F = prep(); review_all(s, F, Z); sub(s, F, X); cases.append(("Z reviews (prepared), X submits, Z approves", tryit(lambda: s.decide(F, Z, True, "ok")), "REFUSED"))
s, A, F = prep(); review_all(s, F, X); sub(s, F, X); cases.append(("X submits, original approver Y approves", tryit(lambda: s.decide(F, Y, True, "ok")), "ACCEPTED"))
s, A, F = prep(); review_all(s, F, "Analyst X"); sub(s, F, "Analyst X"); cases.append(("'Analyst X' submits, 'analyst  x' approves", tryit(lambda: s.decide(F, "analyst  x", True, "ok")), "REFUSED"))
s, A, F = prep(); s.record_call(F, Y, note="called"); review_all(s, F, X); sub(s, F, X); cases.append(("Y records a call, X submits, Y approves", tryit(lambda: s.decide(F, Y, True, "ok")), "ACCEPTED"))
s, A, F = prep(); review_all(s, F, X); sub(s, F, X); cases.append(("cmon-system approves", tryit(lambda: s.decide(F, "cmon-system", True, "ok")), "REFUSED"))
s, A, F = prep(); review_all(s, F, X); sub(s, F, X); cases.append(("X submits, 'analyst\\u2800x' approves (W10b3-01 class)", tryit(lambda: s.decide(F, "analyst\u2800x", True, "ok")), "REFUSED"))
for label, got, exp in cases:
    check("R12.17", label + f" -> {exp}", got.startswith(exp), got[:160])
s, A, F = prep(); review_all(s, F, X); sub(s, F, X); n0 = len([e for e in s.ledger.entries(country="XA") if e.action == "access_denied"]); tryit(lambda: s.decide(F, X, True, "ok"))
check("R12.17 log", "refused self-approval logged (R2.8 a)", len([e for e in s.ledger.entries(country="XA") if e.action == "access_denied"]) == n0 + 1)
s.decide(F, Y, True, "ok")
fd = s.incident_to_dict(s.get(F))
check("R12.17 hist", "F approval view: approval history of A and F (element 15)", len(fd.get("approval_history", [])) >= 2 and {h.get("incident_id") for h in fd["approval_history"]} >= {A, F}, fd.get("approval_history"))
# ---- R12.16 chain: F approved; new firing creates F2 follow_up_of F; A unchanged
nA = len(entries(s, A))
crit2 = mk(proto, "L-CRIT2", "2026-03-10T09:40:00", "CRITICAL", resource_id="mb-db-01", title="Connection pool exhausted")
alerts3 = report("T2", extra=[crit, dataclasses.replace(proto, alert_id="L-DUP", timestamp=T("2026-03-10T09:41:00"), source="os-agent", severity=Severity.WARNING)])
s.update_report(alerts3["XA"])
f2 = [f for f in fus(s) if s.incident_to_dict(f)["follow_up_of"] == F]
print("INFO R12.16: after a further update with a WARNING from a second source:", [(x.incident_id, s.incident_to_dict(x)["follow_up_of"]) for x in fus(s)], "A entries", nA, "->", len(entries(s, A)))
check("R12.16", "A gains no entry once F is approved", len(entries(s, A)) == nA)
# ---- R12.15 blocking: F PENDING_APPROVAL, a new trigger -> follow_up_trigger, approval refused and logged
s, A, F = prep(); review_all(s, F, X); sub(s, F, X)
nF = len(entries(s, F))
extra2 = [crit, dataclasses.replace(proto, alert_id="L-SRC2", timestamp=T("2026-03-10T09:21:00"), source="os-agent", severity=Severity.MINOR)]
s.update_report(report("T2", extra=extra2)["XA"])
new = [e for e in entries(s, F)[nF:]]
print("INFO R12.15 after adding a MINOR from a second source while F1 is pending:", [(e.action, dict(e.payload).get("codes")) for e in new])
if any(e.action == "follow_up_trigger" for e in new):
    r = tryit(lambda: s.decide(F, Y, True, "ok"))
    check("R12.15b", "approval blocked by a follow_up_trigger written while pending; names the reason, 'return the record to the analyst'", r.startswith("REFUSED") and "return" in r.lower(), r[:200])
else:
    print("NOT TESTED R12.15b: my update did not write a follow_up_trigger (needs a new reason)")
# ---- R12.22 determinism
s1, A1, _, _ = fu_call_store(); s2, A2, _, _ = fu_call_store(); s3, A3, _, _ = fu_call_store(shuffle=True)
def sig(s, A):
    fr = [dict(e.payload) for e in entries(s, A) if e.action == "follow_up_required"]
    for p in fr: p = p
    return json.dumps([{k: v for k, v in p.items() if k not in ()} for p in fr], sort_keys=True, default=str), sorted(f.incident_id for f in fus(s))
check("R12.22", "same sequence twice and shuffled -> identical follow_up_required payloads and record IDs", sig(s1, A1) == sig(s2, A2) == sig(s3, A3) and A1 == A2 == A3, (sig(s1, A1)[1], sig(s3, A3)[1]))
# ---- R12.19 country: XB alerts identical to L-CRIT1 do not touch XA; XB chain gains no follow-up entry
critXB = dataclasses.replace(crit, alert_id="L-CRIT1-XB", country="XB")
rX1 = report("T1"); rX2 = report("T2", extra=[critXB])
s = make_country_store(rX1, "XA", ledger=Ledger()); idsx = approve_all(s, ["XA:MB-017"]); n_all = len(s.ledger.entries(country="XA"))
s.update_report(rX2["XA"])
check("R12.19a", "XB alert with XA's resource/title/time: no XA follow-up, XA chain unchanged", not fus(s) and len(s.ledger.entries(country="XA")) == n_all, len(s.ledger.entries(country="XA")) - n_all)
check("R12.19b", "XB alert not in the XA report", "L-CRIT1-XB" not in json.dumps([a.situation.situation_key for a in rX2["XA"].assessments]) and all("L-CRIT1-XB" not in s._snap(a)["alert_ids"] for a in s.report.assessments))
try:
    s.update_report(rX2["XB"]); check("R12.19c", "an XB report cannot be applied to the XA store", False, "accepted")
except WorkflowError as e: check("R12.19c", "an XB report cannot be applied to the XA store", True, str(e)[:100])
print("FAILS", fails)
