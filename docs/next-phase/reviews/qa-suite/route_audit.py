"""Lara (QA) W10c security pack: route audit R10.11-R10.13 against the route list read from server.py (handle()).
Drives App.handle in-process (the same function the HTTP handler calls)."""
import argparse, json
from pathlib import Path
from cmon.web.server import build, App, _INCIDENT_PATH
from cmon.workflow import WorkflowError
SRC = (Path(__file__).resolve().parent.parent / "clone" / "src" / "cmon" / "web" / "server.py").read_text()
fails = 0
def ok(i, label, cond, info=""):
    global fails
    fails += 0 if cond else 1
    print(("PASS " if cond else "FAIL ") + f"{i} {label}" + (f"  [{str(info)[:260]}]" if info else ""))
def NS(**k):
    d = dict(dataset="mobile", country="XA", snapshot="T1", variant="base", roles=None, seed=42, incidents=40, host="127.0.0.1", port=0, export=None, web_fonts=False); d.update(k); return argparse.Namespace(**d)
def call(app, m, p, body=None, q=None):
    try: return app.handle(m, p, body, q)
    except WorkflowError as e: return 400, {"error": str(e)}
import re
actions = re.search(r"/\((review\|[^)]*)\)\$", _INCIDENT_PATH.pattern).group(1).split("|")
routes = ["GET /", "GET /api/state", "GET /api/ledger/out-of-scope", "GET /api/incidents/<id>/ledger[/<seq>]",
          "POST /api/incidents", "POST /api/situations/<key>/open"] + [f"POST /api/incidents/<id>/{a}" for a in actions] + ["PUT|PATCH|DELETE (refused)"]
print("ROUTES from server.py:", len(routes)); [print("  ", r) for r in routes]
ok("RA-0", "no management summary route yet (Increment 3)", "/api/management" not in SRC)
store, others = build(NS()); app = App(store, "mobile", "XA", others)
oos = lambda: len(store.out_of_scope_ledger("XA")["entries"])
st = call(app, "GET", "/api/state", q={"country": "XA"})[1]
sit = next(s for s in st["situations"] if s["situation_key"] == "XA:MB-001")
c, inc = call(app, "POST", "/api/situations/XA%3AMB-001/open", {"accepted_group_ids": sit["group_ids"], "analyst": "QA One"})
I = inc["incident_id"]; ok("RA-1", "scoped: open from situation 201", c == 201)
xb_g = next(k for k, v in others.items() if v == "XB" and k.startswith("grp-")); xb_s = next(k for k, v in others.items() if v == "XB" and ":" in k)
unknown = "INC-0000ABCD"
n0 = oos(); r_unk = call(app, "GET", f"/api/incidents/{unknown}/ledger"); n1 = oos()
ok("RA-2", "scoped: unknown record ledger -> 404 unknown incident, not logged", r_unk[0] == 404 and n1 == n0, r_unk)
for a in actions:
    r = call(app, "POST", f"/api/incidents/{unknown}/{a}", {"analyst": "QA One", "approver": "QA Two", "approve": True, "group_id": "g", "alert_ids": ["x"]})
    ok(f"RA-3.{a}", f"scoped: POST unknown record /{a} -> refused 'unknown incident', not logged", r[0] in (400, 404) and "unknown incident" in json.dumps(r[1]) and oos() == n0, r)
n0 = oos(); r_f = call(app, "POST", "/api/incidents", {"group_ids": [xb_g], "analyst": "QA One"}); n1 = oos()
r_u = call(app, "POST", "/api/incidents", {"group_ids": ["grp-0000000000000000"], "analyst": "QA One"}); n2 = oos()
ok("RA-4", "scoped: open with a foreign XB group -> same response as an unknown group", r_f[0] == r_u[0] and r_f[1]["error"].replace(xb_g, "<g>") == r_u[1]["error"].replace("grp-0000000000000000", "<g>"), (r_f, r_u))
ok("RA-5", "scoped: foreign open attempt logged in the serving chain, unknown one not", n1 == n0 + 1 and n2 == n1, f"out-of-scope entries {n0}->{n1}->{n2}")
store2, others2 = build(NS()); app2 = App(store2, "mobile", "XA", others2); oos2 = lambda: len(store2.out_of_scope_ledger("XA")["entries"])  # fresh store: R2.8 rate limit
m0 = oos2(); r_fs = call(app2, "POST", f"/api/situations/{xb_s.replace(':', '%3A')}/open", {"accepted_group_ids": [xb_g], "analyst": "QA One"}); m1 = oos2()
r_us = call(app2, "POST", "/api/situations/XA%3ANOPE-1/open", {"accepted_group_ids": [], "analyst": "QA One"}); m2 = oos2()
ok("RA-6", "scoped: foreign XB situation -> same status as unknown key; foreign logged, unknown not", r_fs[0] == r_us[0] and m1 > m0 and m2 == m1, (r_fs, r_us, m0, m1, m2))
r = call(app, "GET", "/api/state", q={"country": "XB"}); ok("RA-7", "scoped: GET /api/state?country=XB -> 404", r[0] == 404, r)
r = call(app, "GET", "/api/state"); ok("RA-8", "scoped: GET /api/state without ?country -> 400", r[0] == 400, r)
r = call(app, "GET", "/api/ledger/out-of-scope", q={"country": "XB"}); ok("RA-9", "scoped: out-of-scope ledger for XB -> 404", r[0] == 404, r)
r = call(app, "GET", "/api/ledger/out-of-scope", q={"country": "XA"}); ok("RA-10", "scoped: out-of-scope ledger for XA -> 200 with entries", r[0] == 200 and r[1]["entries"], len(r[1].get("entries", [])))
r = call(app, "GET", f"/api/incidents/{I}/ledger"); ok("RA-11", "scoped: own record ledger -> 200 with seq/hash", r[0] == 200 and "hash" in json.dumps(r[1]))
for m in ("PUT", "PATCH", "DELETE"):
    r = call(app, m, f"/api/incidents/{I}/ledger/1"); ok(f"RA-12.{m}", f"scoped: {m} ledger entry -> 405 (immutable)", r[0] == 405, r)
r = call(app, "POST", f"/api/incidents/{I}/ledger"); ok("RA-13", "scoped: POST to ledger -> 405", r[0] == 405, r)
r = call(app, "POST", f"/api/incidents/{I}/delete-all", {}); ok("RA-14", "scoped: unlisted action -> 404", r[0] == 404, r)
r = call(app, "GET", "/api/no-such-route"); ok("RA-15", "scoped: GET on an unlisted path -> 404", r[0] == 404, r)
# R16 GET /api/situations (added at 142870e): R10.13 scoping
if 'path == "/api/situations"' in SRC:
    routes.append("GET /api/situations")
    r = call(app, "GET", "/api/situations"); ok("RA-16a", "scoped: GET /api/situations without ?country -> 400", r[0] == 400, r)
    s3, o3 = build(NS()); a3 = App(s3, "mobile", "XA", o3); n3 = lambda: len(s3.out_of_scope_ledger("XA")["entries"])  # fresh: R2.8 rate limit
    s0 = n3(); r = call(a3, "GET", "/api/situations", q={"country": "XB"}); s1 = n3(); call(a3, "GET", "/api/situations", q={"country": "ZZ"}); s2 = n3()
    ok("RA-16b", "scoped: ?country=XB -> 404, logged once in the serving chain (A-4); ?country=ZZ not logged", r == (404, {"error": "not found"}) and s1 == s0 + 1 and s2 == s1, (r, s0, s1, s2))
    r = call(app, "GET", "/api/situations", q={"country": "ZZ"}); ok("RA-16c", "scoped: ?country=ZZ (not in chain) -> 404", r[0] == 404, r)
    r = call(app, "GET", "/api/situations", q={"country": "XA"}); ok("RA-16d", "scoped: ?country=XA -> 200, only XA situations", r[0] == 200 and "XB:" not in json.dumps(r[1]), str(r[1])[:120])
store_u, others_u = build(NS(dataset="shift", country=None)); appu = App(store_u, "shift", None, others_u)
st_u = call(appu, "GET", "/api/state")[1]
ok("RA-20", "unscoped: GET /api/state -> 200 with no situations / intelligence", not st_u.get("situations") and not st_u.get("intelligence"), sorted(st_u)[:20])
r = call(appu, "GET", "/api/ledger/out-of-scope", q={"country": "XA"}); ok("RA-21", "unscoped: out-of-scope ledger -> 404", r[0] == 404, r)
g = st_u["groups"][0]["group_id"]
c, li = call(appu, "POST", "/api/incidents", {"group_ids": [g], "analyst": "QA One"})
LI = li.get("incident_id"); ok("RA-22", "unscoped: legacy open -> 201", c == 201, li.get("error"))
n_before = json.dumps(call(appu, "GET", "/api/state")[1])
r = call(appu, "GET", f"/api/incidents/{LI}/ledger"); ok("RA-23", "unscoped: ledger read of a legacy record -> 404 'not found'", r == (404, {"error": "not found"}), r)
r = call(appu, "POST", "/api/situations/XA%3AMB-001/open", {"accepted_group_ids": [], "analyst": "QA One"}); ok("RA-24", "unscoped: situation open -> 404 'not found'", r == (404, {"error": "not found"}), r)
if 'path == "/api/situations"' in SRC:
    r = call(appu, "GET", "/api/situations"); ok("RA-24c", "unscoped: GET /api/situations -> 404 'not found'", r == (404, {"error": "not found"}), r)
ok("RA-24b", "unscoped: the refused ledger/situation requests left no trace in state", json.dumps(call(appu, "GET", "/api/state")[1]) == n_before)
r = call(appu, "POST", f"/api/incidents/{LI}/review-class", {"group_id": g, "class_key": "k", "chunk_index": 0, "shown_alert_ids": [], "analyst": "QA One"})
ok("RA-25", "unscoped: review-class on a legacy record is refused", r[0] != 200, r)
ev = json.dumps(call(appu, "GET", "/api/state")[1])
ok("RA-26", "unscoped: /api/state carries none of seq, hash, prev_hash, payload", not any(f'"{k}"' in ev for k in ("seq", "hash", "prev_hash", "payload")), [k for k in ("seq", "hash", "prev_hash", "payload") if f'"{k}"' in ev])
ok("RA-27", "unscoped: no 'Chain verified' text in /api/state", "Chain verified" not in ev)
try: App(store, "mobile", None, {}); ok("RA-28", "App refuses an intelligence store without a country", False)
except ValueError as e: ok("RA-28", "App refuses an intelligence store without a country", "R10.11" in str(e), e)
try: build(NS(country=None)); ok("RA-29", "mobile without --country refuses to start", False)
except SystemExit as e: ok("RA-29", "mobile without --country refuses to start", "--country" in str(e), e)
covered = {"review-class", "follow-up", "decision", "remove-groups", "call", "review-group", "review", "submit"}
missing = [a for a in actions if a not in covered]
ok("RA-30", "R10.13: every incident action in the code list is covered by RA-3 (and RA-25 for review-class)", not missing, missing)
print("ROUTE AUDIT FAILS", fails)
