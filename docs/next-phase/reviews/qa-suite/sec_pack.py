"""Lara (QA) W10c security pack, part B: four-eyes bypass catalogue (R2.9, R2.8a, reserved actor) and ledger tampering
(W10b D6, Q7). In-process through App.handle (the HTTP handler's function). Synthetic dataset, unscoped legacy store,
and mobile XA T1 (scoped) for the tamper case."""
import argparse, json
from cmon.web.server import build, App
from cmon.workflow import WorkflowError
fails = 0
def ok(i, label, cond, info=""):
    global fails
    fails += 0 if cond else 1
    print(("PASS " if cond else "FAIL ") + f"{i} {label}" + (f"  [{str(info)[:240]}]" if info != "" else ""))
NS = lambda **k: argparse.Namespace(**{**dict(dataset="synthetic", country=None, snapshot="T1", variant="base", roles=None, seed=42, incidents=60, host="h", port=0, export=None, web_fonts=False), **k})
store, others = build(NS()); app = App(store, "synthetic", None, others)
def H(m, p, b=None, q=None):
    try: return app.handle(m, p, b, q or {})
    except WorkflowError as e: return 400, {"error": str(e)}
free = [g["group_id"] for g in H("GET", "/api/state")[1]["groups"] if not g.get("incident_id")]
def new(opener):
    c, inc = H("POST", "/api/incidents", {"group_ids": [free.pop(0)], "analyst": opener}); assert c == 201, inc; return inc
def review_all(inc, who):
    for a in inc["alert_ids"]:
        r = H("POST", f"/api/incidents/{inc['incident_id']}/review", {"alert_ids": [a], "analyst": who}); assert r[0] == 200, r
def submit(iid, who):
    inc = H("GET", "/api/state")[1]; rec = next(i for i in inc["incidents"] if i["incident_id"] == iid)
    return H("POST", f"/api/incidents/{iid}/submit", {"analyst": who, "recommendation": rec["system_recommendation"], "justification": "", "note": ""})
def decide(iid, who, approve=True): return H("POST", f"/api/incidents/{iid}/decision", {"approver": who, "approve": approve, "comment": "qa"})
def denied(iid): return sum(1 for e in store.incident_ledger(iid)["entries"] if e["action"] == "access_denied")
def pending(sub="Ana Lee"):
    inc = new(sub); review_all(inc, sub); r = submit(inc["incident_id"], sub); assert r[0] == 200 and r[1]["status"] == "pending_approval", r; return inc["incident_id"]
# FE-1 name variants that R2.9 says are the same person
SAME = ["ana lee", "  ANA   LEE ", "Ana Lee\u200b", "Ana\u00a0Lee", "Ａｎａ Ｌｅｅ", "Ana\u2800Lee", "Ana\u3164Lee", "Ana\uffa0Lee", "Ana\u1160Lee", "Ana\u115fLee",
        "Ana\u2000Lee", "Ana\u3000Lee", "Ana\tLee", "\u2800Ana Lee\u2800", "Ana\u3164\u200dLee", "ANA\u2800LEE", "Ana\u202eLee".replace("\u202e", "\u202e ").replace("  ", " ")]
for v in SAME:
    iid = pending(); d0 = denied(iid); r = decide(iid, v)
    ok("FE-1", f"self-approval by {json.dumps(v)} refused and logged (R2.8a)", r[0] == 400 and denied(iid) == d0 + 1, (r[0], r[1].get("error", r[1].get("status"))))
# FE-2 blank-normalising names refused as 'name is required'
for v in ["\u3164", "\u2800\u2800", "\u115f", "\u200b", " \t ", ""]:
    iid = pending(); r = decide(iid, v)
    ok("FE-2", f"approver {json.dumps(v)} refused as name required", r[0] == 400 and "required" in r[1].get("error", ""), r)
    c, x = H("POST", "/api/incidents", {"group_ids": [free[0]], "analyst": v})
    ok("FE-2b", f"opener {json.dumps(v)} refused as name required", c == 400 and "required" in x.get("error", ""), (c, x))
# FE-3 reserved system actor
for v in ["cmon-system", "system", "CMON-System", "System", "cmon\u2800system", "ｓｙｓｔｅｍ", "cmon-system\u200b"]:
    iid = pending(); r = decide(iid, v)
    ok("FE-3", f"approver {json.dumps(v)} refused (reserved actor)", r[0] == 400, r)
    c, x = H("POST", "/api/incidents", {"group_ids": [free[0]], "analyst": v})
    ok("FE-3b", f"opener {json.dumps(v)} refused (reserved actor)", c == 400, (c, x))
# FE-4..7 initiated / prepared / submitted (R2.9 tests)
inc = new("X Ray"); review_all(inc, "Yu Lin"); submit(inc["incident_id"], "X Ray"); r = decide(inc["incident_id"], "Yu Lin")
ok("FE-4", "X opens, Y reviews, X submits, Y approves -> refused (prepared)", r[0] == 400, r)
inc = new("X Ray"); review_all(inc, "Yu Lin"); submit(inc["incident_id"], "Zoe Park"); r = decide(inc["incident_id"], "x ray")
ok("FE-5", "X opens, Y reviews, Z submits, X approves -> refused (initiated)", r[0] == 400, r)
inc = new("X Ray"); review_all(inc, "X Ray"); submit(inc["incident_id"], "X Ray")
c = H("POST", f"/api/incidents/{inc['incident_id']}/call", {"analyst": "Yu Lin", "note": "called admin"})
r = decide(inc["incident_id"], "Yu Lin")
ok("FE-6", "X opens and submits, Y records an administrator call, Y approves -> accepted", r[0] == 200 and r[1]["status"] == "approved", (c[0], r))
iid = pending("X Ray"); decide(iid, "Yu Lin", False); submit(iid, "X Ray"); r = decide(iid, "Yu Lin")
ok("FE-7a", "X submits, Y returns, X resubmits, Y approves -> accepted", r[0] == 200 and r[1]["status"] == "approved", r)
iid = pending("X Ray"); decide(iid, "Yu Lin", False); s = submit(iid, "Zoe Park"); r = decide(iid, "X Ray")
ok("FE-7b", "X submits, Y returns, Z resubmits, X approves -> refused", s[0] == 200 and r[0] == 400, (s[0], r))
iid = pending(); r = decide(iid, "Bo Chen")
ok("FE-8", "a different person approves -> accepted", r[0] == 200 and r[1]["status"] == "approved", r)
r = decide(iid, "Cy Moss")
ok("FE-9", "second decision on an approved record refused (no silent overwrite)", r[0] == 400, r)
for a in ("AnaLee", "Ana Lée", "A. Lee"):
    iid = pending(); r = decide(iid, a)
    print(f"INFO known limit (R2.9): approver {a!r} vs submitter 'Ana Lee' -> {r[0]} {r[1].get('status') or r[1].get('error','')[:80]}")
# LT ledger tampering on a scoped mobile XA store
s2, o2 = build(NS(dataset="mobile", country="XA")); a2 = App(s2, "mobile", "XA", o2)
def H2(m, p, b=None, q=None):
    try: return a2.handle(m, p, b, q or {})
    except WorkflowError as e: return 400, {"error": str(e)}
st = H2("GET", "/api/state", q={"country": "XA"})[1]; sit = next(x for x in st["situations"] if x["situation_key"] == "XA:MB-001")
c, inc = H2("POST", "/api/situations/XA%3AMB-001/open", {"accepted_group_ids": sit["group_ids"], "analyst": "Ana Lee"}); I = inc["incident_id"]
H2("POST", f"/api/incidents/{I}/review", {"alert_ids": [inc["alert_ids"][0]], "analyst": "Ana Lee"})
L = s2.ledger; chain = L._chains["XA"]; n_before = len(chain)
for idx, how in ((1, "edit body text"), (None, "delete last entry"), (0, "swap first two")):
    saved = list(chain)
    if how == "edit body text":
        idx = next(i for i, (b, h) in enumerate(chain) if "Ana Lee" in b); b, h = chain[idx]; chain[idx] = (b.replace("Ana Lee", "Mal Lory"), h)
        assert chain[idx][0] != saved[idx][0], "tamper was a no-op"; print(f"INFO edited entry index {idx} (seq {idx + 1}): 'Ana Lee' -> 'Mal Lory'")
    elif how == "delete last entry": chain.pop()
    else: chain[0], chain[1] = chain[1], chain[0]
    v = L.verify("XA")
    r = H2("POST", f"/api/incidents/{I}/review", {"alert_ids": [inc["alert_ids"][1]], "analyst": "Ana Lee"})
    led = H2("GET", f"/api/incidents/{I}/ledger")
    text = json.dumps(led[1])
    detected = (not v.ok) if how != "delete last entry" else None
    if how == "delete last entry":
        print(f"INFO LT tail truncation: verify ok={v.ok} (a hash chain alone cannot detect removal of the newest entry without an external head anchor; tamper-evident, not tamper-proof)")
        chain[:] = saved; continue
    ok("LT-1", f"{how}: verification fails", detected, (v.ok, getattr(v, 'first_bad_seq', None), getattr(v, 'reason', '')))
    ok("LT-2", f"{how}: state change refused as read-only, naming the first bad seq", r[0] == 400 and "read-only" in r[1].get("error", ""), r)
    vline = json.dumps({k: v_ for k, v_ in led[1].items() if k != "entries"})
    ok("LT-3", f"{how}: ledger read still served, and its verification part shows the failure", led[0] == 200 and led[1].get("verify", {}).get("ok") is False and led[1]["verify"].get("first_bad_seq") == v.first_bad_seq, vline[:200])
    ok("LT-4", f"{how}: main chain not extended", len(chain) == len(saved), (len(chain), len(saved)))
    chain[:] = saved
r = H2("POST", f"/api/incidents/{I}/review", {"alert_ids": [inc["alert_ids"][1]], "analyst": "Ana Lee"})
print(f"INFO after restoring the chain: review -> {r[0]} {r[1].get('error', r[1].get('status'))}")
print("SEC PACK FAILS", fails)
