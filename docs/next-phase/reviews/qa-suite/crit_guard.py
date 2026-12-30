# Lara: SD-10 guard in review_class: a CRITICAL member is refused even if the class is marked eligible (profile error).
import dataclasses
from cmon.web.server import load_mobile, make_country_store
from cmon.ledger import Ledger
from cmon.workflow import WorkflowError
import cmon.workflow as wf
r = load_mobile("T1"); L = Ledger(); s = make_country_store(r, "XA", ledger=L)
g = next(g for g, it in s.items.items() if "MB-009" in it.group.alert_ids)
orig = wf.IncidentStore.group_classes
wf.IncidentStore.group_classes = lambda self, gid: tuple(dataclasses.replace(c, eligible=True, ineligible_reasons=()) for c in orig(self, gid)) if gid == g else orig(self, gid)
a = next(a for a in s.report.assessments if g in a.situation.group_ids)
A = s.open_from_situation(a.situation.situation_key, list(a.situation.group_ids), "Ana Lee").incident_id
c = s.group_classes(g)[0]; n0 = len(L.entries(country="XA"))
try: s.review_class(A, g, c.class_key, c.chunk_index, list(c.member_alert_ids), "Ana Lee"); res = "ACCEPTED"
except WorkflowError as e: res = "REFUSED: " + str(e)
ok = res.startswith("REFUSED") and "CRITICAL" in res and len(L.entries(country="XA")) == n0
print(("PASS" if ok else "FAIL") + " SD-10 guard: class wrongly marked eligible but holding CRITICAL MB-009 -> refused, not logged  [" + res[:160] + "]")
