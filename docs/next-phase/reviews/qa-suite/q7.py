"""Lara W10g: Q7 broken-chain side log (sprint-plan 9.8 Q7, R2.10, R2.8 f). Store level, my own sequences."""
import json
from datetime import datetime, timedelta, timezone
from cmon.web.server import load_mobile, make_country_store
from cmon.ledger import Ledger
from cmon.workflow import WorkflowError
fails = 0
def check(cid, label, cond, info=""):
    global fails
    if not cond: fails += 1
    print(("PASS " if cond else "FAIL ") + f"{cid} {label}" + (f"  [{str(info)[:420]}]" if info != "" else ""))
def tryit(f):
    try: f(); return "ACCEPTED"
    except WorkflowError as e: return "REFUSED: " + str(e)
r = load_mobile("T1"); L = Ledger(); t = [datetime(2026, 3, 10, 9, tzinfo=timezone.utc)]
def clock(): t[0] += timedelta(seconds=7); return t[0]
xa = make_country_store(r, "XA", ledger=L, clock=clock); xb = make_country_store(r, "XB", ledger=L, clock=clock)
S = {a.situation.situation_key: a for a in xa.report.assessments}
A = xa.open_from_situation("XA:MB-017", list(S["XA:MB-017"].situation.group_ids), "Ana Lee").incident_id
B = xa.open_from_situation("XA:MB-018", list(S["XA:MB-018"].situation.group_ids), "Ana Lee").incident_id
ch = L._chains["XA"]; n_main = len(ch); orig = ch[2]
ch[2] = (orig[0].replace('"Ana Lee"', '"Eve Mallory"', 1), orig[1])   # tamper seq 3 (content changed, hash kept)
v = L.verify("XA"); print("verify:", v.ok, v.first_bad_seq, v.reason)
check("Q7-0", "tampered XA chain fails verification at seq 3", not v.ok and v.first_bad_seq == 3, (v.ok, v.first_bad_seq))
# state changes refused; calls accepted
res = {"open": tryit(lambda: xa.open_from_situation("XA:MB-019", list(S["XA:MB-019"].situation.group_ids), "Bo Chen")),
       "review": tryit(lambda: xa.review(A, xa.alert_ids(xa.get(A))[:1], "Bo Chen")),
       "remove": tryit(lambda: xa.remove_groups(B, list(S["XA:MB-018"].situation.group_ids)[:1], "Bo Chen", "why")) if hasattr(xa, "remove_groups") else "n/a",
       "call": tryit(lambda: xa.record_call(A, "Bo Chen", note="phoned the DBA"))}
print("actions on broken chain:", res)
check("Q7-1", "R2.10: open and review refused naming seq 3; call accepted", res["open"].startswith("REFUSED") and "seq 3" in res["open"] and res["review"].startswith("REFUSED") and res["call"] == "ACCEPTED", res)
check("Q7-2", "nothing appended to the broken chain", len(ch) == n_main, (n_main, len(ch)))
logs = L.side_logs("XA"); se = L.side_entries("XA")
print("side logs:", logs, [(e.seq, e.action, e.actor, e.incident_id) for e in se])
g = se[0] if se else None
check("Q7-3", "one side log 'side-3'; genesis side_log_opened by cmon-system with first_bad_seq, head hashes, detection time", logs == ["side-3"] and g and g.action == "side_log_opened" and g.actor == "cmon-system" and all(k in dict(g.payload) for k in ("first_bad_seq", "last_good_hash", "stored_head_hash", "detected_at")) and dict(g.payload)["first_bad_seq"] == 3, dict(g.payload) if g else None)
check("Q7-4", "side log is its own valid hash chain", L.verify_side("XA", "side-3").ok, L.verify_side("XA", "side-3"))
acts = [e.action for e in se]
check("Q7-5", "(f) refusals and the call are in the side log (access_denied x>=2, administrator_called x1)", acts.count("access_denied") >= 2 and acts.count("administrator_called") == 1, acts)
# rate limit in the side log: 5 more identical refusals within the interval add none
n0 = len(L.side_entries("XA"))
for _ in range(5): tryit(lambda: xa.review(A, xa.alert_ids(xa.get(A))[:1], "Bo Chen"))
check("Q7-6", "R2.8 rate limit applies in the side log: 5 repeats add 0 entries", len(L.side_entries("XA")) == n0, len(L.side_entries("XA")) - n0)
# calls never lost: 30 calls from 3 people, all present, record shows the broken-chain mark
for i in range(30): xa.record_call(A if i % 2 else B, ["Bo Chen", "Cy Diaz", "Di Eng"][i % 3], note=f"call {i}")
calls = [e for e in L.side_entries("XA") if e.action == "administrator_called"]
check("Q7-7", "31 calls accepted on the broken chain, all 31 in the side log, main chain still unchanged", len(calls) == 31 and len(ch) == n_main, (len(calls), len(ch) - n_main))
d = xa.incident_to_dict(xa.get(A)); txt = d.get("briefing_text", "")
mark = [l for l in txt.splitlines() if "recorded on a broken chain" in l]
check("Q7-8", "record view marks the calls 'recorded on a broken chain (first bad seq 3) in side log side-3'", mark and "first bad seq 3" in mark[0] and "side-3" in mark[0] and len(d.get("calls", [])) >= 16, (mark[:1], len(d.get("calls", []))))
check("Q7-9", "record view shows 'Read-only: the XA chain failed verification at seq 3'", "Read-only: the XA chain failed verification at seq 3" in json.dumps(d), d.get("read_only_reason"))
# other country unaffected
nb = len(L._chains.get("XB", []))
rb = tryit(lambda: xb.open_from_situation(xb.report.assessments[0].situation.situation_key, list(xb.report.assessments[0].situation.group_ids), "Bo Chen"))
check("Q7-10", "XB unaffected: open accepted, XB chain grows, XB has no side log", rb == "ACCEPTED" and len(L._chains["XB"]) > nb and L.side_logs("XB") == [] and L.verify("XB").ok, (rb, L.side_logs("XB")))
# tamper the side log itself
side = L._side["XA"]["side-3"]; so = side[3]; side[3] = (so[0].replace("Bo Chen", "Eve Mallory", 1), so[1])
vs = L.verify_side("XA", "side-3"); print("side log verify after tamper:", vs.ok, vs.first_bad_seq)
ns = len(side); rc = tryit(lambda: xa.record_call(A, "Bo Chen", note="after side tamper"))
print("call after side-log tamper:", rc, "side entries", ns, "->", len(side), "side logs", L.side_logs("XA"))
check("Q7-11", "a tampered side log is detected and not silently extended (never extend untrusted history)", not vs.ok and (len(side) == ns or len(L.side_logs("XA")) > 1), (vs.ok, ns, len(side), L.side_logs("XA")))
side[3] = so
# restore the original main entry: unlock (R2.10 as written until the offline command exists)
ch[2] = orig
print("after restore verify:", L.verify("XA").ok)
rr = tryit(lambda: xa.review(A, xa.alert_ids(xa.get(A))[:1], "Bo Chen"))
d2 = xa.incident_to_dict(xa.get(A))
check("Q7-12", "after restoring the entry: actions accepted, appended to the main chain; side logs kept (side-3, and side-3-2 under Q7a)", rr == "ACCEPTED" and len(ch) > n_main and L.side_logs("XA")[0] == "side-3" and set(L.side_logs("XA")) <= {"side-3", "side-3-2"}, (rr, len(ch) - n_main))
check("Q7-13", "side-log calls still visible on the record after restore (calls never lost)", len(d2.get("calls", [])) >= 16, len(d2.get("calls", [])))
print("FAILS", fails)
