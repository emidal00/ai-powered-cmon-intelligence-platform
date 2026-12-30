"""Lara (QA): R2.8 (g, W6f) repeat class action on a covered class -> 400 'Already reviewed: class <key> covers <n> alerts', ledger +0.
Also: after the class goes stale (a new same-signature alert), a fresh class action is accepted (not over-refused)."""
import dataclasses, re
from datetime import timedelta
from cmon.mobile_scenario import load_bundle
from cmon.intelligence import analyse
from cmon.web.server import make_country_store
from cmon.ledger import Ledger
from cmon.workflow import WorkflowError
fails = 0
def ok(i, l, c, info=""):
    global fails; fails += 0 if c else 1; print(("PASS " if c else "FAIL ") + f"{i} {l}" + (f"  [{str(info)[:240]}]" if info != "" else ""))
b = load_bundle("T1"); base = {a.alert_id: a for a in b.alerts}; R = base["MB-017"]; REF = b.reference["XA"]
cp = lambda aid, sec: dataclasses.replace(R, alert_id=aid, timestamp=R.timestamp + timedelta(seconds=sec))
al = [cp("RG-1", 0), cp("RG-2", 20), cp("RG-3", 40)]
r1 = analyse(al, (), reference={"XA": REF}, as_of={"XA": R.timestamp + timedelta(minutes=2)})
L = Ledger(); s = make_country_store(r1, "XA", ledger=L)
g = next(g for g, it in s.items.items() if "RG-1" in it.group.alert_ids)
sit = next(a for a in s.report.assessments if g in a.situation.group_ids)
I = s.open_from_situation(sit.situation.situation_key, list(sit.situation.group_ids), "QA One").incident_id
c = s.group_classes(g)[0]
n = lambda: len(L.entries("XA"))
s.review_class(I, g, c.class_key, c.chunk_index, list(c.member_alert_ids), "QA One"); n1 = n()
for who in ("QA One", "QA Two"):
    try: s.review_class(I, g, c.class_key, c.chunk_index, list(c.member_alert_ids), who); res = "ACCEPTED"
    except WorkflowError as e: res = str(e)
    ok("R2.8g-1", f"repeat identical class action by {who!r}: 400 'Already reviewed: class ... covers 3 alerts', ledger +0",
       re.match(r"Already reviewed: class .+ covers 3 alerts", res) is not None and n() == n1, (res[:160], n1, n()))
r2 = analyse(al + [cp("RG-4", 60)], (), reference={"XA": REF}, as_of={"XA": R.timestamp + timedelta(minutes=3)})
s.update_report(r2["XA"])
g2 = next(g for g, it in s.items.items() if "RG-1" in it.group.alert_ids); c2 = s.group_classes(g2)[0]; n2 = n()
try: s.review_class(I, g2, c2.class_key, c2.chunk_index, list(c2.member_alert_ids), "QA One"); res = "ACCEPTED"
except WorkflowError as e: res = str(e)
ok("R2.8g-2", "after a new same-signature alert (class stale), a fresh class action with the new members is accepted, ledger +1", res == "ACCEPTED" and n() == n2 + 1, (res[:160], len(c2.member_alert_ids)))
print("FAILS", fails)
