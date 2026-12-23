"""Lara W10g: W7c equivalence-class review (R13.1-R13.11, R3.4, R3.11, R13.9, 9.7.5 Q2). Own multi-class groups:
base T1 + equivalent copies (same signature) + a different-severity copy + a CRITICAL copy, on a tier A/B group
(XA:MB-017, rp-batch-07) and on the tier C situation XA:MB-001."""
import dataclasses, json, random
from datetime import timedelta
from cmon.mobile_scenario import load_bundle
from cmon.intelligence import analyse
from cmon.web.server import make_country_store
from cmon.ledger import Ledger
from cmon.models import Severity
from cmon.workflow import WorkflowError, Status
fails = 0
def check(cid, label, cond, info=""):
    global fails
    if not cond: fails += 1
    print(("PASS " if cond else "FAIL ") + f"{cid} {label}" + (f"  [{str(info)[:420]}]" if info != "" else ""))
def tryit(f):
    try: f(); return "ACCEPTED"
    except WorkflowError as e: return "REFUSED: " + str(e)
b = load_bundle("T1"); base = list(b.alerts)
P17 = next(a for a in base if a.alert_id == "MB-017")
P01 = next(a for a in base if a.alert_id == "MB-009")   # CRITICAL in XA:MB-001
P02 = next(a for a in base if a.alert_id == "MB-002")
def cp(p, aid, sec, **kw): return dataclasses.replace(p, alert_id=aid, timestamp=p.timestamp + timedelta(seconds=sec), **kw)
extra = [cp(P17, "L-E1", 30), cp(P17, "L-E2", 60), cp(P17, "L-E0", 0),          # same timestamp as MB-017: lower ID wins?
         cp(P17, "L-M1", 90, severity=Severity.MINOR), cp(P02, "L-Q1", 20), cp(P02, "L-Q2", 40)]
def mk(alerts, shuffle=None):
    al = list(alerts)
    if shuffle is not None: random.Random(shuffle).shuffle(al)
    return analyse(al, b.heartbeats, reference=b.reference, as_of=b.as_of, coverage_start=b.coverage_start)
r = mk(base + extra); L = Ledger()
s = make_country_store(r, "XA", ledger=L)
def den(): return len([e for e in L.entries(country="XA") if e.action == "access_denied"])
def gid_of(aid): return next(g for g, it in s.items.items() if aid in it.group.alert_ids)
g17 = gid_of("MB-017"); cls = s.group_classes(g17)
print("group", g17, "classes:", [(c.chunk_index, c.representative_alert_id, c.member_alert_ids, c.eligible, c.ineligible_reasons) for c in cls or []])
check("R13.1", "copies with an equal signature share a class; the MINOR copy is its own class", cls and any({"MB-017", "L-E1", "L-E2", "L-E0"} <= set(c.member_alert_ids) for c in cls) and any(c.member_alert_ids == ("L-M1",) for c in cls), [c.member_alert_ids for c in cls or []])
allm = [a for c in cls for a in c.member_alert_ids]
check("R13.7a", "classes partition the group: every alert exactly once", sorted(allm) == sorted(s.items[g17].group.alert_ids), (len(allm), len(set(allm))))
big = next(c for c in cls if "MB-017" in c.member_alert_ids)
check("R13.5", "representative = earliest (timestamp, alert ID): L-E0 ties MB-017 on time, lower ID 'L-E0' < 'MB-017'", big.representative_alert_id == "L-E0", big.representative_alert_id)
a17 = next(a for a in s.report.assessments if g17 in a.situation.group_ids); K = a17.situation.situation_key; print("situation", K)
A = s.open_from_situation(K, list(a17.situation.group_ids), "Ana Lee").incident_id
print("record", A, "tier", s.incident_to_dict(s.get(A))["tier"])
d0, n0 = den(), len(L.entries(country="XA"))
res = {"group_review": tryit(lambda: s.review_group(A, g17, list(s.items[g17].group.alert_ids), "Ana Lee"))}
check("R13.9a", "'Mark group reviewed' on a multi-class group refused, not logged", res["group_review"].startswith("REFUSED") and den() == d0 and len(L.entries(country="XA")) == n0, res)
res["stale"] = tryit(lambda: s.review_class(A, g17, big.class_key + "x", big.chunk_index, list(big.member_alert_ids), "Ana Lee"))
res["chunk"] = tryit(lambda: s.review_class(A, g17, big.class_key, 99, list(big.member_alert_ids), "Ana Lee"))
res["shown_missing"] = tryit(lambda: s.review_class(A, g17, big.class_key, big.chunk_index, list(big.member_alert_ids)[:-1], "Ana Lee"))
res["shown_extra"] = tryit(lambda: s.review_class(A, g17, big.class_key, big.chunk_index, list(big.member_alert_ids) + ["L-M1"], "Ana Lee"))
print("refusals:", json.dumps(res)[:900])
check("R13.9b", "stale/unknown class key and unknown chunk refused, not logged", res["stale"].startswith("REFUSED") and res["chunk"].startswith("REFUSED") and den() == d0 and len(L.entries(country="XA")) == n0)
check("R13.8b", "shown IDs missing a member: refused with the R3.11 message 'Group changed: 1 new alerts', nothing recorded", res["shown_missing"].startswith("REFUSED") and "Group changed: 1 new alerts" in res["shown_missing"] and len(L.entries(country="XA")) == n0, res["shown_missing"])
check("R13.8b2", "shown IDs with an extra alert refused, nothing recorded", res["shown_extra"].startswith("REFUSED") and len(L.entries(country="XA")) == n0, res["shown_extra"])
ok1 = tryit(lambda: s.review_class(A, g17, big.class_key, big.chunk_index, list(big.member_alert_ids), "Ana Lee"))
e = L.entries(country="XA")[-1]; p = dict(e.payload)
check("R13.7b", "one class action -> exactly one group_reviewed entry with basis, class_key, chunk_index, representative, covered IDs listed individually, tier, shown IDs", ok1 == "ACCEPTED" and len(L.entries(country="XA")) == n0 + 1 and e.action == "group_reviewed" and p.get("basis") == "equivalent_evidence" and p.get("class_key") == big.class_key and "chunk_index" in p and p.get("representative_alert_id") == "L-E0" and sorted(p.get("covered_alert_ids")) == sorted(big.member_alert_ids) and p.get("tier") and sorted(p.get("shown_alert_ids")) == sorted(big.member_alert_ids), (ok1, e.action, sorted(p)))
dd = s.incident_to_dict(s.get(A))
check("api 3.4", "classes_reviewed lists the action (stale false)", any(c["class_key"] == big.class_key and not c["stale"] for c in dd.get("classes_reviewed", [])), dd.get("classes_reviewed"))
check("R3.8", "submit refused while L-M1 is not covered", "L-M1" in tryit(lambda: s.submit(A, "Ana Lee", dd["system_recommendation"])))
# R13.8a: a new alert with the same signature arrives
r2 = mk(base + extra + [cp(P17, "L-E3", 120)]); s.update_report(r2["XA"])
dd = s.incident_to_dict(s.get(A))
stale = [c for c in dd.get("classes_reviewed", []) if c["class_key"] == big.class_key]
check("R13.8a", "new same-signature alert: class action shown stale; L-E3 not yet reviewed", stale and stale[0]["stale"] and "L-E3" in json.dumps(dd.get("not_yet_reviewed")), (stale, dd.get("not_yet_reviewed")))
check("R13.8d", "earlier class entry unchanged and never lists L-E3", "L-E3" not in json.dumps([dict(x.payload) for x in L.entries(country="XA") if x.action == "group_reviewed"]))
g17 = gid_of("MB-017"); print("group ID after the new alert:", g17)
big2 = next(c for c in s.group_classes(g17) if "MB-017" in c.member_alert_ids)
for c in s.group_classes(g17):
    if c.eligible: s.review_class(A, g17, c.class_key, c.chunk_index, list(c.member_alert_ids), "Ana Lee")
    else:
        for i in c.member_alert_ids: s.review(A, [i], "Ana Lee")
for i in s.alert_ids(s.get(A)):
    if i not in json.dumps(dd): pass
rs = tryit(lambda: s.submit(A, "Ana Lee", s.incident_to_dict(s.get(A))["system_recommendation"]))
check("R13.4/R3.8", "after covering every class, submit accepted", rs == "ACCEPTED", rs)
ra = tryit(lambda: s.decide(A, "ana  lee", True, "ok"))
check("R2.9", "the class reviewer cannot approve (prepared)", ra.startswith("REFUSED") and "prepared" in ra, ra[:160])
# Tier C: XA:MB-001 with copies L-Q1/L-Q2 of MB-002 and the CRITICAL MB-009
a1 = next(a for a in s.report.assessments if gid_of("MB-009") in a.situation.group_ids); K1 = a1.situation.situation_key; print("situation", K1)
C = s.open_from_situation(K1, list(a1.situation.group_ids), "Bo Chen").incident_id
print("tier C record", C, s.incident_to_dict(s.get(C))["tier"])
crit_res, n_actions, cov = [], 0, set()
d0, nC = den(), len(L.entries(country="XA"))
for g in a1.situation.group_ids:
    for c in s.group_classes(g) or []:
        sev = {x.alert_id: x.severity for x in s.items[g].group.alerts}
        if any(sev[m] is Severity.CRITICAL for m in c.member_alert_ids):
            crit_res.append((c.eligible, tryit(lambda: s.review_class(C, g, c.class_key, c.chunk_index, list(c.member_alert_ids), "Bo Chen"))))
check("SD-10", "a class containing a CRITICAL alert is refused for class review, not logged", crit_res and all(r_.startswith("REFUSED") for _, r_ in crit_res) and den() == d0 and len(L.entries(country="XA")) == nC, crit_res)
qcls = [c for c in s.group_classes(gid_of("MB-002")) if "L-Q1" in c.member_alert_ids][0]
print("MB-002 class:", qcls.member_alert_ids, qcls.eligible, qcls.ineligible_reasons)
rq = tryit(lambda: s.review_class(C, gid_of("MB-002"), qcls.class_key, qcls.chunk_index, list(qcls.member_alert_ids), "Bo Chen"))
check("R13.4", "tier C: one action covers an eligible class (or it is refused with its ineligibility reasons)", rq == "ACCEPTED" or (not qcls.eligible and "individually" in rq), (rq[:200], qcls.eligible))
# R13.11 determinism over 20 shuffles
sig0 = None; bad = 0
for sh in range(20):
    rr = mk(base + extra, shuffle=sh)["XA"]
    sig = json.dumps(sorted((g, [(c.class_key, c.chunk_index, c.representative_alert_id, c.member_alert_ids, c.eligible) for c in cs]) for g, cs in rr.classes.items()), default=str)
    sig0 = sig0 or sig; bad += sig != sig0
check("R13.11", "classes, keys, chunks, representatives, eligibility identical over 20 shuffles", bad == 0, bad)
# R13.3 country: an XB copy with the same resource ID is a different group and class
xbcopy = dataclasses.replace(P17, alert_id="L-XB1", country="XB")
r3 = mk(base + extra + [xbcopy])
xa_m = {m for cs in r3["XA"].classes.values() for c in cs for m in c.member_alert_ids}
check("R13.3", "XB copy never in an XA class", "L-XB1" not in xa_m)
print("FAILS", fails)
