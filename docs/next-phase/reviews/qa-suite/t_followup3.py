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

def tryit(f):
    try: f(); return "ACCEPTED"
    except WorkflowError as e: return "REFUSED: " + str(e)
den = lambda s: [e for e in s.ledger.entries(country="XA") if e.action == "access_denied"]
s, A, before, rB = fu_call_store(); F = next(f.incident_id for f in fus(s))
s.review(F, s.alert_ids(s.get(F)), X)
n0 = len(den(s)); r = tryit(lambda: s.submit(F, "System", s.incident_to_dict(s.get(F))["system_recommendation"]))
check("R12.18 W6e-b", "submit typed 'System' refused, +1 access_denied", r.startswith("REFUSED") and len(den(s)) == n0 + 1, (r[:150], len(den(s)) - n0))
s2, A2, _, _ = fu_call_store(); F2 = next(f.incident_id for f in fus(s2)); s2.review(F2, s2.alert_ids(s2.get(F2)), X)
for _ in range(6): tryit(lambda: s2.submit(F2, "CMON-System", "call_administrator"))
import cmon.workflow as W
d = den(s2); print("access_denied after 6 attempts:", len(d), [dict(e.payload) for e in d][:1])
# advance logging interval: monkeypatch clock if available
clk = [k for k in dir(s2) if "clock" in k.lower() or "now" in k.lower()]; print("store clock attrs:", clk)
print("FAILS", fails)
import inspect
print(inspect.getsource(type(s2)._now)[:300])
base = s2._now()
s2._clock = lambda: base + timedelta(minutes=2)
tryit(lambda: s2.submit(F2, "CMON-System", "call_administrator"))
d = den(s2); print("after interval:", len(d), dict(d[-1].payload))
check("R12.18 count", "next access_denied after the interval carries the count 5", len(d) == 2 and 5 in [v for v in dict(d[-1].payload).values() if isinstance(v, int)], dict(d[-1].payload))
d = s.incident_to_dict(s.get(F)); dA = s.incident_to_dict(s.get(A))
want = "incident_id, country, group_ids, alert_ids, status, status_label, created_by, created_at, reviewed_alert_ids, system_recommendation, system_at_submission, recommendation, justification, analyst_note, submitted_by, decided_by, decision_comment, customer_impact, customer_impact_basis, events, chain, integrity_error, read_only_reason, tier, tier_reasons, highlighted_alert_ids, group_covered_alert_ids, review_needed, override_direction, calls, follow_up, situation_key, rejected_group_ids, submitters, not_yet_reviewed, new_since_submission, after_approval_alert_ids, new_related_groups, briefing_text".split(", ")
print("CONTRACT 3.4 B keys missing:", [k for k in want if k not in d])
print("CONTRACT 3.4 P keys present:", {k: (k in d) for k in ("follow_up_of", "follow_up_review", "carried_reviewed_ids", "carried_counts", "approval_history", "escalation_banner", "recovery_checks", "contacts")})
print("follow_up_review on A:", json.dumps(dA.get("follow_up_review"), default=str)[:400])
print("follow_ups_required on A:", json.dumps(dA.get("follow_ups_required"), default=str)[:300])
print("extra keys not in contract:", sorted(set(d) - set(want) - {"follow_up_of", "follow_up_review", "carried_reviewed_ids", "carried_counts", "approval_history", "escalation_banner", "recovery_checks", "contacts"}))
print("approval_history[0] keys:", sorted((d.get("approval_history") or [{}])[0]), "contract: incident_id, submitters, returners, approver, approved_at")
from cmon.ledger import ACTIONS
print("ledger ACTIONS has follow_up_required/trigger:", "follow_up_required" in ACTIONS, "follow_up_trigger" in ACTIONS)
