"""The local web app: JSON API over the workflow, and the static preview export."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from cmon.web.server import export_preview, load_alerts, make_store, serve
from conftest import review_each  # noqa: E402


@pytest.fixture
def base_url():
    httpd = serve(make_store(load_alerts("shift")), "shift", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


def req(url, body=None, content_type="application/json"):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(url, data=data, method="GET" if body is None else "POST",
                               headers={"Content-Type": content_type})
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, json.loads(resp.read() or b"{}"), resp.headers
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), e.headers


def test_page_is_served_without_external_resources(base_url):
    with urllib.request.urlopen(base_url + "/") as resp:
        html = resp.read().decode()
        assert "default-src 'self'" in resp.headers["Content-Security-Policy"]
    assert '"mode":"server"' in html
    # the local app loads nothing from other hosts (no fonts, scripts or styles)
    assert 'src="http' not in html and 'href="http' not in html


def test_full_flow_over_http(base_url):
    status, state, _ = req(base_url + "/api/state")
    assert status == 200 and state["total_alerts"] == 16 and len(state["groups"]) == 9
    db01 = next(g for g in state["groups"] if g["country"] == "JO" and g["resource_id"] == "jo-amm-db01")
    status, inc, _ = req(base_url + "/api/incidents", {"group_ids": [db01["group_id"], *db01["related_group_ids"]],
                                                       "analyst": "Analyst A"})
    assert status == 201 and inc["status"] == "draft" and len(inc["alert_ids"]) == 4
    path = f"{base_url}/api/incidents/{inc['incident_id']}"
    status, body, _ = req(path + "/submit", {"analyst": "Analyst A", "recommendation": "call_administrator"})
    assert status == 400 and "review every alert" in body["error"]
    # W10d-01: tier C refuses one action that marks several alerts; the UI ticks one at a time
    status, body, _ = req(path + "/review", {"alert_ids": inc["alert_ids"], "analyst": "Analyst A"})
    assert status == 400 and "reviewed individually" in body["error"]
    for a in inc["alert_ids"]:
        assert req(path + "/review", {"alert_ids": [a], "analyst": "Analyst A"})[0] == 200
    status, inc, _ = req(path + "/submit", {"analyst": "Analyst A", "recommendation": "call_administrator"})
    assert status == 200 and inc["status"] == "pending_approval"
    status, body, _ = req(path + "/decision", {"approver": "Analyst A", "approve": True})
    assert status == 400 and "different person" in body["error"]
    status, inc, _ = req(path + "/decision", {"approver": "Shift lead B", "approve": True})
    assert status == 200 and inc["status"] == "approved"
    assert req(base_url + "/api/state")[1]["incidents"][0]["status"] == "approved"


def test_rejects_non_json_posts_and_bad_bodies(base_url):
    assert req(base_url + "/api/incidents", {"group_ids": []}, content_type="text/plain")[0] == 415
    r = urllib.request.Request(base_url + "/api/incidents", data=b"[1,2]", method="POST",
                               headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(r)
    assert exc.value.code == 400


def test_unknown_routes(base_url):
    assert req(base_url + "/api/nope")[0] == 404
    assert req(base_url + "/api/incidents/INC-00000000/review", {"alert_ids": [], "analyst": "A"})[0] == 400
    assert req(base_url + "/api/incidents/../x", {"analyst": "A"})[0] == 404


def test_country_separation_over_http(base_url):
    state = req(base_url + "/api/state")[1]
    jo = next(g for g in state["groups"] if g["country"] == "JO")
    iq = next(g for g in state["groups"] if g["country"] == "IQ")
    status, body, _ = req(base_url + "/api/incidents", {"group_ids": [jo["group_id"], iq["group_id"]], "analyst": "A"})
    assert status == 400 and "cannot mix countries" in body["error"]


def test_export_preview_embeds_state_safely():
    store = make_store([a for a in load_alerts("shift") if a.country == "JO"])  # exports need --country (R10.3 d)
    html = export_preview(store, "shift", country="JO")
    assert html.startswith("<!DOCTYPE html>")
    boot = html.split('<script id="cmon-boot" type="application/json">', 1)[1].split("</script>", 1)[0]
    data = json.loads(boot)
    assert data["mode"] == "preview" and data["state"]["total_alerts"] == 6
    assert "</" not in boot  # embedded JSON cannot close the script tag early


@pytest.mark.parametrize("dataset", ["shift", "demo", "synthetic"])
def test_datasets_load(dataset):
    assert load_alerts(dataset, incidents=10)


def raw(base_url, path, data, headers):
    import http.client, urllib.parse
    u = urllib.parse.urlparse(base_url)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=5)
    c.putrequest("POST", path)
    for k, v in headers.items():
        c.putheader(k, v)
    c.endheaders()
    if data:
        c.send(data)
    r = c.getresponse()
    return r.status, json.loads(r.read() or b"{}")


@pytest.mark.parametrize("length", ["abc", "-1"])
def test_bad_content_length_gets_400_not_a_hang(base_url, length):
    status, body = raw(base_url, "/api/incidents", b"{}", {"Content-Type": "application/json", "Content-Length": length})
    assert status == 400 and "Content-Length" in body["error"]


def test_malformed_fields_get_400_not_a_dropped_connection(base_url):
    gid = req(base_url + "/api/state")[1]["groups"][0]["group_id"]
    for body in ({"group_ids": [gid], "analyst": 123}, {"group_ids": [["x"]], "analyst": "a"}, {"group_ids": "abc", "analyst": "a"}):
        status, resp, _ = req(base_url + "/api/incidents", body)
        assert status == 400 and resp["error"]
    # the server is still healthy afterwards
    assert req(base_url + "/api/state")[0] == 200


def test_string_false_does_not_approve(base_url):
    state = req(base_url + "/api/state")[1]
    g = next(x for x in state["groups"] if x["resource_id"] == "sa-ruh-stor01")
    inc = req(base_url + "/api/incidents", {"group_ids": [g["group_id"]], "analyst": "ana"})[1]
    path = f"{base_url}/api/incidents/{inc['incident_id']}"
    assert req(path + "/review", {"alert_ids": inc["alert_ids"], "analyst": "ana", "reviewed": "false"})[0] == 400
    for a in inc["alert_ids"]:
        req(path + "/review", {"alert_ids": [a], "analyst": "ana"})
    req(path + "/submit", {"analyst": "ana", "recommendation": "monitor"})
    status, body, _ = req(path + "/decision", {"approver": "bob", "approve": "false", "comment": "meant to return"})
    assert status == 400 and "true or false" in body["error"]


def test_preview_makes_no_external_requests_unless_asked():
    store = make_store([a for a in load_alerts("shift") if a.country == "JO"])
    assert "fonts.googleapis.com" not in export_preview(store, "shift", country="JO")
    assert "fonts.googleapis.com" in export_preview(store, "shift", web_fonts=True, country="JO")


# --- I-15: country-scoped server (R10.3 amended, R10.9, W5b-3) ----------------------------

import argparse  # noqa: E402

import cmon.web.server as srv  # noqa: E402
import cmon.workflow as srv_wf  # noqa: E402


def scoped(country="JO"):
    args = argparse.Namespace(dataset="shift", seed=42, incidents=40, country=country, roles=None,
                              snapshot="T2", variant="base")
    store, others = srv.build(args)
    return srv.App(store, "shift", country, others)


def test_r10_3_state_needs_country_param():
    app = scoped()
    assert app.handle("GET", "/api/state", None, {})[0] == 400
    assert len(app.store.ledger.entries()) == 0  # R10.3 a: no ledger entry for a missing ?country=
    code, body = app.handle("GET", "/api/state", None, {"country": "jo"})
    assert code == 200 and {g["country"] for g in body["groups"]} == {"JO"} and body["country"] == "JO"


def test_r10_3_other_country_state_is_404_and_logged_in_its_chain():
    app = scoped()
    code, body = app.handle("GET", "/api/state", None, {"country": "IQ"})
    nowhere = app.handle("GET", "/api/state", None, {"country": "ZZ"})
    assert (code, body) == nowhere == (404, {"error": "not found"})
    # A-4 (R2.8 b W6e): a single-country server logs it in its OWN chain under "out-of-scope"
    jo = app.store.ledger.entries("JO", "out-of-scope")
    assert [e.action for e in jo] == ["access_denied"] and not app.store.ledger.entries("IQ")
    assert jo[0].payload["actor_scope"] == ("JO",) and jo[0].payload["target_country"] == "IQ"
    assert not app.store.ledger.entries("ZZ")


def test_r10_3_other_country_group_gets_same_error_and_is_logged():
    app = scoped()
    foreign = next(g for g, c in app.other_ids.items() if c == "IQ")
    with pytest.raises(srv.WorkflowError) as e1:
        app.handle("POST", "/api/incidents", {"group_ids": [foreign], "analyst": "Ana"})
    with pytest.raises(srv.WorkflowError) as e2:
        app.handle("POST", "/api/incidents", {"group_ids": ["grp-0000000000000000"], "analyst": "Ana"})
    assert str(e1.value).split(":")[0] == str(e2.value).split(":")[0] == "unknown alert group"
    # A-4: logged in the serving (JO) chain, the foreign group ID only as a hash
    assert not app.store.ledger.entries("IQ")
    (e,) = app.store.ledger.entries("JO", "out-of-scope")
    assert e.actor == "Ana" and e.payload["target_country"] == "IQ"
    assert list(e.payload["requested_id_hashes"]) == [srv_wf.scope_hash("IQ", foreign)]
    assert foreign not in json.dumps(e.to_dict())


def test_r10_3_legacy_view_unchanged_without_country():
    app = srv.App(make_store(load_alerts("shift")), "shift")
    code, body = app.handle("GET", "/api/state", None, {})
    assert code == 200 and len({g["country"] for g in body["groups"]}) == 4


def test_r10_3_mobile_needs_country_and_export_needs_country():
    args = argparse.Namespace(dataset="mobile", seed=42, incidents=40, country=None, roles=None,
                              snapshot="T2", variant="base")
    with pytest.raises(SystemExit, match="needs --country"):
        srv.build(args)
    with pytest.raises(ValueError, match="needs --country"):
        export_preview(make_store(load_alerts("shift")), "mobile")


def test_r10_3_scoped_export_contains_one_country():
    store, _ = srv.build(argparse.Namespace(dataset="shift", seed=42, incidents=40, country="AE", roles=None,
                                            snapshot="T2", variant="base"))
    html = export_preview(store, "shift", country="AE")
    assert '"country":"AE"' in html and '"JO-1001"' not in html and '"AE-3001"' in html


def test_new_workflow_routes_over_app(monkeypatch):
    import cmon.workflow as wf
    from dev1_stubs import alert, report_from
    from cmon.labels import Label, Statement
    monkeypatch.setattr(wf, "_snapshot", lambda a: {"candidates": []})
    r = Statement(Label.DERIVED, "stub", ("rules",), "TIER")
    rep = report_from([alert("A1", 0, "Response time high", "WARNING"),
                       alert("A2", 1, "Response time high", "WARNING", source="probe")],
                      {"XA-S1": ["xa-app01"]}, {"XA-S1": ("A", (r,))})
    app = srv.App(srv.make_country_store({"XA": rep}, "XA"), "mobile", "XA", {"XB-S1": "XB"})
    g = rep.groups[0].group_id
    code, inc = app.handle("POST", "/api/situations/XA-S1/open", {"accepted_group_ids": [g], "analyst": "Ana"})
    assert code == 201 and inc["tier"] == "A"
    iid = inc["incident_id"]
    base = f"/api/incidents/{iid}"
    assert app.handle("POST", base + "/review-group", {"group_id": g, "shown_alert_ids": ["A1", "A2"],
                                                       "analyst": "Ana"})[0] == 200
    assert app.handle("POST", base + "/call", {"analyst": "Ana", "at": "2026-01-15T09:00:00+00:00"})[0] == 200
    assert app.handle("POST", base + "/submit", {"analyst": "Ana", "recommendation": "monitor"})[0] == 200
    assert app.handle("POST", base + "/decision", {"approver": "Bo", "approve": True})[0] == 200
    code, inc = app.handle("POST", base + "/follow-up", {"analyst": "Ana", "external_ref": "SYN-1"})
    assert code == 200 and inc["follow_up"]["external_ref"] == "SYN-1" and len(inc["calls"]) == 1
    with pytest.raises(srv.WorkflowError, match="unknown situation"):
        app.handle("POST", "/api/situations/XB-S1/open", {"accepted_group_ids": [], "analyst": "Ana"})
    # A-4: logged in the serving XA chain under "out-of-scope"
    assert [e.action for e in app.store.ledger.entries("XA", "out-of-scope")] == ["access_denied"]
    assert not app.store.ledger.entries("XB")


# --- the browser workflow mirror gives the same ledger entries and hashes (report store) ---

import os  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

NODE = shutil.which("node") or ("/opt/node22/bin/node" if os.path.exists("/opt/node22/bin/node") else None)


def _parity_case(monkeypatch, tier):
    import cmon.workflow as wf
    from cmon.labels import Label, Statement
    from dev1_stubs import alert, at, beats, report_from
    monkeypatch.setattr(wf, "_snapshot", lambda a: {"situation_key": a.situation.situation_key,
                                                    "candidates": [{"resource_id": "xa-app01", "rank": 1}]})
    r = Statement(Label.DERIVED, f"stub reason {tier}", ("Review tier rules v2.1",), "TIER")
    alerts = [alert("A1", 0, "Response time high", "WARNING", source="apm"),
              alert("A2", 1, "Response time high", "WARNING", source="probe"),
              alert("A3", 2, "Response time high", "WARNING", source="apm"),
              alert("R1", 6, "Response time normal", "INFO", source="apm"),
              alert("D1", 0, "Disk usage high", "WARNING", resource="xa-db01")]
    rep = report_from(alerts, {"XA-S1": ["xa-app01", "xa-db01"]}, {"XA-S1": (tier, (r,))},
                      heartbeats=beats(("apm", "probe"), 0, 40), as_of=at(30))
    now = datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc)
    store = wf.IncidentStore.from_report(rep, clock=lambda: now)
    state = store.to_state()
    app = next(g.group_id for g in rep.groups if g.resource_id == "xa-app01" and not g.is_recovery)
    members = list(store.items[app].group.alert_ids)
    iid = wf.incident_id_for((app,))
    py_ops = [
        ("open_from_situation", ("XA-S1", [app], "Ana"), ("openSituation", "XA-S1", [app], "Ana")),
        ("review_group", (iid, app, members[:2], "Ana"), ("reviewGroup", iid, app, members[:2], "Ana")),
        ("review", (iid, ["A1", "A2"], "Ana"), ("review", iid, ["A1", "A2"], "Ana", True)),
        ("review_group", (iid, app, members, "Ana"), ("reviewGroup", iid, app, members, "Ana")),
        ("record_call", (iid, "Ana", datetime(2026, 1, 15, 9, 55, tzinfo=timezone.utc), "DBA paged"),
         ("recordCall", iid, "Ana", "2026-01-15T09:55:00+00:00", "DBA paged")),
        ("submit", (iid, "Ana", "no_action", "batch job", ""),
         ("submit", iid, {"analyst": "Ana", "recommendation": "no_action", "justification": "batch job", "note": ""})),
        ("review", (iid, ["A3"], "Ana"), ("review", iid, ["A3"], "Ana", True)),
        ("submit", (iid, "Ana", "no_action", "batch job", ""),
         ("submit", iid, {"analyst": "Ana", "recommendation": "no_action", "justification": "batch job", "note": ""})),
        ("decide", (iid, " ana ", True, ""), ("decide", iid, {"approver": " ana ", "approve": True, "comment": ""})),
        ("decide", (iid, "Bo", True, "ok"), ("decide", iid, {"approver": "Bo", "approve": True, "comment": "ok"})),
        ("follow_up_complete", (iid, "Ana", "SYN-42"), ("followUp", iid, "Ana", "SYN-42")),
    ]
    results = []
    for name, args, _ in py_ops:
        try:
            getattr(store, name)(*args)
            results.append("ok")
        except wf.WorkflowError as e:
            results.append(f"error: {e}")
    return store, state, now, [js for _, _, js in py_ops], results, iid


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("tier", ["A", "B", "C"])
def test_js_mirror_matches_python_ledger_and_briefing(monkeypatch, tmp_path, tier):
    store, state, now, js_ops, py_results, iid = _parity_case(monkeypatch, tier)
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"state": state, "now": now.isoformat(), "ops": js_ops}))
    html = Path(srv.__file__).with_name("index.html")
    out = subprocess.run([NODE, str(Path(__file__).parent / "e2e" / "mirror_parity.js"), str(html), str(inp)],
                         capture_output=True, text=True, timeout=60, check=True)
    js = json.loads(out.stdout)
    assert js["results"] == py_results
    assert js["chains"] == {c: [list(x) for x in chain] for c, chain in store.ledger._chains.items()}
    assert js["sides"] == {c: {k: [list(x) for x in rows] for k, rows in logs.items()}
                           for c, logs in store.ledger._side.items()}  # 9.8 Q7 side logs match too
    assert js["briefings"][iid] == wf_render(store, iid)


def wf_render(store, iid):
    import cmon.workflow as wf
    return wf.render_incident_briefing(store, store.get(iid))


def test_i_15_mobile_dataset_one_country_with_real_modules():
    args = argparse.Namespace(dataset="mobile", seed=42, incidents=40, country="XA", roles=None,
                              snapshot="T2", variant="base")
    store, others = srv.build(args)
    app = srv.App(store, "mobile", "XA", others)
    code, st = app.handle("GET", "/api/state", None, {"country": "XA"})
    assert code == 200 and {g["country"] for g in st["groups"]} == {"XA"} and st["situations"]
    assert app.handle("GET", "/api/state", None, {})[0] == 400
    key = st["situations"][0]["situation_key"]
    code, inc = app.handle("POST", f"/api/situations/{key}/open",
                           {"accepted_group_ids": st["situations"][0]["group_ids"], "analyst": "Ana"})
    assert code == 201 and inc["situation_key"] == key and inc["tier"] in ("A", "B", "C")
    xb_key = next(k for k, c in others.items() if c == "XB")
    with pytest.raises(srv.WorkflowError):
        app.handle("POST", "/api/incidents", {"group_ids": [xb_key], "analyst": "Ana"})
    assert [e.action for e in store.ledger.entries("XA", "out-of-scope")] == ["access_denied"]  # A-4
    html = export_preview(store, "mobile", country="XA")
    assert '"situations":{' in html and not any(k in html for k in others)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_js_mirror_matches_python_on_broken_chain_and_name_key_rules(tmp_path):
    """W10b D6 (read-only on a broken chain, marked call), D3b (default-ignorable names),
    L2 (rate-limited four-eyes refusals): identical entries, hashes, refusals and briefing."""
    from datetime import timedelta
    import cmon.workflow as wf
    now = [datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc)]
    store = make_store(load_alerts("shift"), clock=lambda: now[0])
    state = store.to_state()
    g = next(i.group.group_id for i in store.briefing.items if i.group.resource_id == "jo-amm-db01"
             and i.group.country == "JO")
    iid = wf.incident_id_for((g,))
    alerts = list(store.items[g].group.alert_ids)
    sub = {"analyst": "Ana", "recommendation": "call_administrator", "justification": "", "note": ""}
    ops = [
        (lambda: store.open_incident([g], "Ana"), ["open", [g], "Ana"]),
        (lambda: review_each(store, iid, alerts, "Ana"), ["__reviewEach", iid, alerts, "Ana"]),
        (lambda: store.submit(iid, "Ana", "call_administrator"), ["submit", iid, sub]),
        (lambda: store.decide(iid, "Ana\u3164", True), ["decide", iid, {"approver": "Ana\u3164", "approve": True}]),
        (lambda: store.decide(iid, "An\u034fa", True), ["decide", iid, {"approver": "An\u034fa", "approve": True}]),
        ("advance", ["__advance", 120]),
        (lambda: store.decide(iid, "Ana\ufe0f", True), ["decide", iid, {"approver": "Ana\ufe0f", "approve": True}]),
        ("damage", ["__damage", "JO", 3, 2]),
        (lambda: store.decide(iid, "Bob", True, "on a broken chain"),
         ["decide", iid, {"approver": "Bob", "approve": True, "comment": "on a broken chain"}]),
        (lambda: store.submit(iid, "Ana", "monitor", "again"),
         ["submit", iid, {**sub, "recommendation": "monitor", "justification": "again"}]),
        (lambda: store.record_call(iid, "Ana", None, "paged DBA"), ["recordCall", iid, "Ana", None, "paged DBA"]),
    ]
    results = []
    for py, _ in ops:
        if py == "advance":
            now[0] += timedelta(seconds=120)
            results.append("ok")
        elif py == "damage":
            body, h = store.ledger._chains["JO"][3]
            store.ledger._chains["JO"][3] = (body[:-2], h)
            results.append("ok")
        else:
            try:
                py()
                results.append("ok")
            except wf.WorkflowError as e:
                results.append(f"error: {e}")
    assert results[3].startswith("error") and results[8].startswith("error: incident") and results[10] == "ok"
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"state": state, "now": datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc).isoformat(),
                               "ops": [js for _, js in ops]}))
    html = Path(srv.__file__).with_name("index.html")
    out = subprocess.run([NODE, str(Path(__file__).parent / "e2e" / "mirror_parity.js"), str(html), str(inp)],
                         capture_output=True, text=True, timeout=60, check=True)
    js = json.loads(out.stdout)
    assert js["results"] == results
    assert js["chains"] == {c: [list(x) for x in chain] for c, chain in store.ledger._chains.items()}
    assert js["sides"] == {c: {k: [list(x) for x in rows] for k, rows in logs.items()}
                           for c, logs in store.ledger._side.items()}  # 9.8 Q7 side logs match too
    assert js["briefings"][iid] == wf_render(store, iid)


# --- R10.10, R10.11, R10.3 (amended) d: sprint-plan 9.4 O-1 ---------------------------------

BANNER = "Multi-country demonstration view: not country-segregated (prototype only)"


def test_r10_10_banner_on_unscoped_page_not_on_scoped_page_or_export():
    unscoped = srv.render_page(srv.page_boot(srv.App(make_store(load_alerts("shift")), "shift")))
    assert BANNER in unscoped
    app = scoped("JO")
    assert BANNER not in srv.render_page(srv.page_boot(app))
    assert BANNER not in export_preview(app.store, "shift", country="JO")
    assert BANNER in srv.UNSCOPED_BANNER and 'id="scope-banner"' in srv.render_page({})  # rendered slot exists


def test_r10_10_banner_is_rendered_above_the_content_in_the_page():
    html = Path(srv.__file__).with_name("index.html").read_text(encoding="utf-8")
    assert html.index('id="scope-banner"') < html.index('id="view"')


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/incidents/INC-00000000/ledger"),
    ("POST", "/api/incidents/INC-00000000/ledger"),
    ("DELETE", "/api/incidents/INC-00000000/ledger/1"),
    ("POST", "/api/situations/S1/open"),
])
def test_r10_11_unscoped_server_serves_no_intelligence_routes(method, path):
    app = srv.App(make_store(load_alerts("shift")), "shift")
    inc = app.store.open_incident([app.store.briefing.items[0].group.group_id], "Ana")
    path = path.replace("INC-00000000", inc.incident_id)
    n = len(app.store.ledger.entries())
    code, body = app.handle(method, path, {"analyst": "Ana", "accepted_group_ids": []}, {})
    assert code == 404 and body == {"error": "not found"}
    assert inc.incident_id not in json.dumps(body) and len(app.store.ledger.entries()) == n


def test_r10_11_report_store_requires_a_country_scoped_server(monkeypatch):
    import cmon.workflow as wf
    from dev1_stubs import alert, report_from
    monkeypatch.setattr(wf, "_snapshot", lambda a: {"candidates": []})
    rep = report_from([alert("A1", 0, "Response time high", "WARNING")], {"S1": ["xa-app01"]}, {"S1": ("A", ())})
    store = srv.make_country_store({"XA": rep}, "XA")
    with pytest.raises(ValueError, match="country-scoped"):
        srv.App(store, "mobile")
    assert srv.App(store, "mobile", "XA").handle("GET", "/api/state", None, {"country": "XA"})[0] == 200


def test_r10_3_d_every_preview_export_requires_country():
    with pytest.raises(ValueError, match="needs --country"):
        export_preview(make_store(load_alerts("shift")), "shift")


# --- W10-01: situation keys contain a colon; the browser percent-encodes it ------------------

@pytest.mark.parametrize("encoded", [False, True])
def test_w10_01_open_from_situation_with_colon_key_raw_and_encoded(monkeypatch, encoded):
    import urllib.parse
    import cmon.workflow as wf
    from dev1_stubs import alert, report_from
    from cmon.labels import Label, Statement
    monkeypatch.setattr(wf, "_snapshot", lambda a: {"candidates": []})
    r = Statement(Label.DERIVED, "stub", ("rules",), "TIER")
    rep = report_from([alert("A1", 0, "Response time high", "WARNING")], {"XA:MB-017": ["xa-app01"]},
                      {"XA:MB-017": ("A", (r,))})
    app = srv.App(srv.make_country_store({"XA": rep}, "XA"), "mobile", "XA")
    key = urllib.parse.quote("XA:MB-017", safe="") if encoded else "XA:MB-017"
    assert ("%3A" in key) is encoded
    code, inc = app.handle("POST", f"/api/situations/{key}/open",
                           {"accepted_group_ids": [rep.groups[0].group_id], "analyst": "Ana"})
    assert code == 201 and inc["situation_key"] == "XA:MB-017"


def test_w10_01_encoded_slash_or_bad_escape_is_not_a_situation_route():
    app = scoped("JO")
    for path in ("/api/situations/XA%2FMB/open", "/api/situations/XA%ZZ/open", "/api/situations/%00/open",
                 "/api/situations/%FF/open"):
        assert app.handle("POST", path, {"analyst": "Ana"}, {})[0] in (400, 404)


# --- W10-02: the decision record shows the situation's customer-impact status and basis ------

def _impact_record(variant):
    from datetime import timedelta
    now = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
    store = srv.make_country_store(srv.load_mobile("T1", variant), "XA", clock=lambda: now)
    state = store.to_state()
    sit = next(s for s in state["situations"] if s["situation_key"] == "XA:MB-001")
    store.open_from_situation("XA:MB-001", sit["group_ids"], "Ana")
    import cmon.workflow as wf
    return store, state, now, sit, wf.incident_id_for(tuple(sorted(sit["group_ids"])))


def test_w10_02_record_shows_observed_impact_with_field_alert_and_threshold():
    store, _, _, _, iid = _impact_record("V-IMPACT-HI")
    d = store.incident_to_dict(store.get(iid))
    line = next(x for x in d["briefing_text"].splitlines() if x.startswith("Customer impact:"))
    assert line.startswith("Customer impact: OBSERVED - Customer-impact evidence present for ")
    assert "business_txn_failure_rate = 12 on MB-014 (threshold > 5)" in line
    assert "no customer, service or business-impact data in alerts" not in d["briefing_text"]
    assert d["customer_impact"] == "OBSERVED" and "MB-014" in d["customer_impact_basis"]


def test_w10_02_base_variant_stays_unknown_with_the_reports_basis():
    store, _, _, _, iid = _impact_record("base")
    d = store.incident_to_dict(store.get(iid))
    line = next(x for x in d["briefing_text"].splitlines() if x.startswith("Customer impact:"))
    assert line.startswith("Customer impact: UNKNOWN - ") and d["customer_impact"] == "UNKNOWN"
    assert "no customer, service or business-impact data in alerts" not in line


def test_w10_02_briefing_only_record_keeps_the_unknown_basis():
    store = make_store(load_alerts("shift"))
    inc = store.open_incident([store.briefing.items[0].group.group_id], "Ana")
    d = store.incident_to_dict(inc)
    assert "Customer impact: UNKNOWN - no customer, service or business-impact data in alerts." in d["briefing_text"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("variant", ["V-IMPACT-HI", "base"])
def test_w10_02_js_mirror_shows_the_same_customer_impact(tmp_path, variant):
    store, state, now, sit, iid = _impact_record(variant)
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"state": state, "now": now.isoformat(),
                               "ops": [["openSituation", "XA:MB-001", sit["group_ids"], "Ana"]]}))
    html = Path(srv.__file__).with_name("index.html")
    out = subprocess.run([NODE, str(Path(__file__).parent / "e2e" / "mirror_parity.js"), str(html), str(inp)],
                         capture_output=True, text=True, timeout=60, check=True)
    js = json.loads(out.stdout)
    assert js["results"] == ["ok"]
    assert js["briefings"][iid] == wf_render(store, iid)
    assert js["chains"] == {c: [list(x) for x in chain] for c, chain in store.ledger._chains.items()}
    assert js["sides"] == {c: {k: [list(x) for x in rows] for k, rows in logs.items()}
                           for c, logs in store.ledger._side.items()}  # 9.8 Q7 side logs match too


# --- W10b2-01 (High): a name whose comparison key is empty is refused and logged ----------

BLANK_NAMES = ["\u3164", "\u2800\u2800", "\u115f", "\U000e0100"]


@pytest.mark.parametrize("blank", BLANK_NAMES)
def test_w10b2_01_lara_repro_on_mobile_xa_blank_name_cannot_open_or_self_approve(blank):
    """Lara's repro (qa-w10b-retest.md): T1, --country XA, open XA:MB-017 as U+3164,
    group review, submit, approve as the same name. Each step by the blank name is refused
    and logged; a real analyst's record cannot be approved by a blank name either."""
    import cmon.workflow as wf
    args = argparse.Namespace(dataset="mobile", seed=42, incidents=40, country="XA", roles=None,
                              snapshot="T1", variant="base")
    store, others = srv.build(args)
    app = srv.App(store, "mobile", "XA", others)
    sit = next(s for s in store.to_state()["situations"] if s["situation_key"] == "XA:MB-017")
    gid = sit["group_ids"][0]
    before = len(store.ledger.entries("XA"))
    with pytest.raises(wf.WorkflowError, match="analyst name is required"):
        app.handle("POST", "/api/situations/XA%3AMB-017/open", {"accepted_group_ids": [gid], "analyst": blank})
    xa = store.ledger.entries("XA")
    assert len(xa) == before + 1 and xa[-1].action == "access_denied" and xa[-1].incident_id == "open-attempt"
    assert not store.incidents
    # A real analyst opens and submits; the blank name cannot review, submit, approve or call.
    code, inc = app.handle("POST", "/api/situations/XA%3AMB-017/open", {"accepted_group_ids": [gid], "analyst": "Ana"})
    iid = inc["incident_id"]
    base = f"/api/incidents/{iid}"
    members = inc["alert_ids"]
    for path, body in [("/review-group", {"group_id": gid, "shown_alert_ids": members, "analyst": blank}),
                       ("/review", {"alert_ids": members, "analyst": blank}),
                       ("/submit", {"analyst": blank, "recommendation": "monitor"}),
                       ("/call", {"analyst": blank})]:
        with pytest.raises(wf.WorkflowError, match="name is required"):
            app.handle("POST", base + path, body)
    assert app.handle("POST", base + "/review", {"alert_ids": members, "analyst": "Ana"})[0] == 200
    assert app.handle("POST", base + "/submit", {"analyst": "Ana", "recommendation": "monitor"})[0] == 200
    with pytest.raises(wf.WorkflowError, match="approver name is required"):
        app.handle("POST", base + "/decision", {"approver": blank, "approve": True, "comment": "ok"})
    d = store.incident_to_dict(store.get(iid))
    assert d["status"] == "pending_approval" and "Approved by" not in d["briefing_text"]
    denied = [e for e in store.ledger.entries("XA", iid) if e.action == "access_denied"]
    assert denied and all("no visible characters" in e.payload["reason"] for e in denied)
    assert app.handle("POST", base + "/decision", {"approver": "Bo", "approve": True, "comment": "ok"})[0] == 200


@pytest.mark.parametrize("blank", BLANK_NAMES)
def test_w10b2_01_store_level_blank_names_never_pass_four_eyes(blank):
    import cmon.workflow as wf
    assert wf.person_key(blank) == "" and not wf.same_person(blank, blank)
    store = make_store(load_alerts("shift"))
    g = store.briefing.items[0].group.group_id
    with pytest.raises(wf.WorkflowError, match="name is required"):
        store.open_incident([g], blank)
    inc = store.open_incident([g], "Ana")
    review_each(store, inc.incident_id, store.alert_ids(inc), "Ana")
    store.submit(inc.incident_id, "Ana", store.system_recommendation(inc).value)
    for act in (lambda: store.decide(inc.incident_id, blank, True, "ok"),
                lambda: store.decide(inc.incident_id, blank, False, "no"),
                lambda: store.follow_up_complete(inc.incident_id, blank, "SYN-1")):
        with pytest.raises(wf.WorkflowError, match="name is required"):
            act()
    assert store.get(inc.incident_id).status is wf.Status.PENDING_APPROVAL


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_w10b2_01_js_mirror_refuses_blank_names_like_python(tmp_path):
    from datetime import timedelta
    import cmon.workflow as wf
    now = [datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc)]
    store = make_store(load_alerts("shift"), clock=lambda: now[0])
    state = store.to_state()
    g = next(i.group.group_id for i in store.briefing.items if i.group.country == "JO")
    iid = wf.incident_id_for((g,))
    alerts = list(store.items[g].group.alert_ids)
    rec = store.items[g].recommendation.value
    sub = {"analyst": "Ana", "recommendation": rec, "justification": "", "note": ""}
    ops = [
        (lambda: store.open_incident([g], "\u3164"), ["open", [g], "\u3164"]),
        (lambda: store.open_incident([g], "Ana"), ["open", [g], "Ana"]),
        (lambda: review_each(store, iid, alerts, "\u2800\u2800"), ["__reviewEach", iid, alerts, "\u2800\u2800"]),
        (lambda: review_each(store, iid, alerts, "Ana"), ["__reviewEach", iid, alerts, "Ana"]),
        (lambda: store.submit(iid, "\u115f", rec), ["submit", iid, {**sub, "analyst": "\u115f"}]),
        (lambda: store.submit(iid, "Ana", rec), ["submit", iid, sub]),
        (lambda: store.record_call(iid, "\U000e0100", None, ""), ["recordCall", iid, "\U000e0100", None, ""]),
        (lambda: store.decide(iid, "\u3164", True, "ok"), ["decide", iid, {"approver": "\u3164", "approve": True, "comment": "ok"}]),
        (lambda: store.decide(iid, "\u3164", True, "ok"), ["decide", iid, {"approver": "\u3164", "approve": True, "comment": "ok"}]),
        ("advance", ["__advance", 120]),
        (lambda: store.decide(iid, "\u3164", True, "ok"), ["decide", iid, {"approver": "\u3164", "approve": True, "comment": "ok"}]),
        (lambda: store.decide(iid, "Bob", True, "ok"), ["decide", iid, {"approver": "Bob", "approve": True, "comment": "ok"}]),
    ]
    results = []
    for py, _ in ops:
        if py == "advance":
            now[0] += timedelta(seconds=120)
            results.append("ok")
            continue
        try:
            py()
            results.append("ok")
        except wf.WorkflowError as e:
            results.append(f"error: {e}")
    assert [r.startswith("error") for r in results] == [True, False, True, False, True, False, True, True, True,
                                                        False, True, False]
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"state": state, "now": datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc).isoformat(),
                               "ops": [js for _, js in ops]}))
    html = Path(srv.__file__).with_name("index.html")
    out = subprocess.run([NODE, str(Path(__file__).parent / "e2e" / "mirror_parity.js"), str(html), str(inp)],
                         capture_output=True, text=True, timeout=60, check=True)
    js = json.loads(out.stdout)
    assert js["results"] == results
    assert js["chains"] == {c: [list(x) for x in chain] for c, chain in store.ledger._chains.items()}
    assert js["sides"] == {c: {k: [list(x) for x in rows] for k, rows in logs.items()}
                           for c, logs in store.ledger._side.items()}  # 9.8 Q7 side logs match too
    assert js["briefings"][iid] == wf_render(store, iid)


# --- W10b2-03, -04, -05, -07 (Low) -----------------------------------------------------------


def test_w10b2_03_cross_country_opens_log_one_open_attempt_entry_each():
    args = argparse.Namespace(dataset="mobile", seed=42, incidents=40, country="XA", roles=None,
                              snapshot="T2", variant="base")
    store, others = srv.build(args)
    app = srv.App(store, "mobile", "XA", others)
    xb_groups = sorted(k for k, c in others.items() if c == "XB" and k.startswith("grp-"))[:2]
    with pytest.raises(srv.WorkflowError):
        app.handle("POST", "/api/incidents", {"group_ids": xb_groups, "analyst": "Ana"})
    # A-4: one entry in the serving XA chain under "out-of-scope", the XB IDs hashed; nothing in XB
    assert not store.ledger.entries("XB")
    (e,) = store.ledger.entries("XA", "out-of-scope")
    assert list(e.payload["requested_id_hashes"]) == [srv_wf.scope_hash("XB", g) for g in xb_groups]
    with pytest.raises(srv.WorkflowError):
        app.handle("POST", "/api/situations/XB%3AMB-101/open", {"accepted_group_ids": xb_groups[:1], "analyst": "Ana"})
    assert len(store.ledger.entries("XA", "out-of-scope")) == 1
    assert store._scope_refusals[("XA", "out-of-scope", "scope")][1] == 1  # rate-limited, counted


def test_w10b2_03_situation_open_is_logged_with_its_key():
    args = argparse.Namespace(dataset="mobile", seed=42, incidents=40, country="XA", roles=None,
                              snapshot="T2", variant="base")
    store, others = srv.build(args)
    app = srv.App(store, "mobile", "XA", others)
    with pytest.raises(srv.WorkflowError):
        app.handle("POST", "/api/situations/XB%3AMB-101/open", {"accepted_group_ids": [], "analyst": "Ana"})
    (e,) = store.ledger.entries("XA", "out-of-scope")  # A-4
    assert e.payload["requested_id_hashes"] == (srv_wf.scope_hash("XB", "XB:MB-101"),)
    assert "XB:MB-101" not in json.dumps(e.to_dict()) and "XB%3AMB-101" not in json.dumps(e.to_dict())
    assert e.payload["attempted"] == "POST /api/situations/<id>/open" and e.payload["target_country"] == "XB"


def test_w10b2_04_self_approval_on_a_broken_chain_is_logged_as_four_eyes():
    import cmon.workflow as wf
    store = make_store(load_alerts("shift"))
    g = next(i.group.group_id for i in store.briefing.items if i.group.country == "JO")
    inc = store.open_incident([g], "Ana")
    review_each(store, inc.incident_id, store.alert_ids(inc), "Ana")
    store.submit(inc.incident_id, "Ana", store.system_recommendation(inc).value)
    body, h = store.ledger._chains["JO"][0]
    store.ledger._chains["JO"][0] = (body.replace('"system"', '"systen"', 1), h)
    with pytest.raises(wf.WorkflowError, match="different person"):
        store.decide(inc.incident_id, "ana", True, "")
    denied = [e.to_dict() for e in store.ledger.side_entries("JO") if e.action == "access_denied"]  # 9.8 Q7
    assert any("different person" in d["payload"]["reason"] for d in denied)
    with pytest.raises(wf.WorkflowError, match="read-only"):
        store.decide(inc.incident_id, "Bob", True, "")


def test_w10b2_05_export_without_country_is_a_clean_message(tmp_path):
    with pytest.raises(SystemExit) as e:
        srv.main(["--dataset", "shift", "--export", str(tmp_path / "x.html")])
    assert "needs --country" in str(e.value.code) and not (tmp_path / "x.html").exists()


def test_w10b2_07_customer_impact_status_is_not_repeated():
    import cmon.workflow as wf
    assert wf.impact_basis_text("UNKNOWN", "Customer impact UNKNOWN: no x field.") == "no x field"
    assert wf.impact_basis_text("UNKNOWN", "UNKNOWN: no customer-impact field configured for A") == \
        "no customer-impact field configured for A"
    assert wf.impact_basis_text("OBSERVED", "Customer-impact evidence present for A") == \
        "Customer-impact evidence present for A"
    args = argparse.Namespace(dataset="mobile", seed=42, incidents=40, country="XA", roles=None,
                              snapshot="T2", variant="base")
    store, _ = srv.build(args)
    for s in store.to_state()["situations"]:
        inc = store.open_from_situation(s["situation_key"], s["group_ids"], "Ana")
        text = store.incident_to_dict(inc)["briefing_text"]
        assert "UNKNOWN - Customer impact UNKNOWN" not in text and "UNKNOWN - UNKNOWN" not in text


# --- W7b-1: the browser mirror follows SD-9, remove_groups and the cmon-system rule, and never
# creates a follow-up (R12.17, R12.13 d, R12.18, R12.20) ---------------------------------------


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_w7b1_js_mirror_matches_python_on_sd9_remove_groups_and_system_actor(monkeypatch, tmp_path):
    import cmon.workflow as wf
    from cmon.labels import Label, Statement
    from dev1_stubs import alert, at, report_from
    monkeypatch.setattr(wf, "_snapshot", lambda a: {"situation_key": a.situation.situation_key,
                                                    "candidates": [{"resource_id": "xa-app01", "rank": 1}]})
    r = Statement(Label.DERIVED, "stub reason C", ("Review tier rules v2.1",), "TIER")
    alerts = [alert("A1", 0, "Response time high", "MAJOR"), alert("A2", 1, "Response time high", "MAJOR"),
              alert("D1", 0, "Disk usage high", "WARNING", resource="xa-db01")]
    rep = report_from(alerts, {"XA-S1": ["xa-app01", "xa-db01"]}, {"XA-S1": ("C", (r,))}, as_of=at(30))
    now = datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc)
    store = wf.IncidentStore.from_report(rep, clock=lambda: now)
    state = store.to_state()
    gids = sorted(g.group_id for g in rep.groups)
    db = next(g.group_id for g in rep.groups if g.resource_id == "xa-db01")
    iid = wf.incident_id_for(tuple(gids))
    rec = lambda: store.system_recommendation(store.get(iid)).value
    sub = lambda who: {"analyst": who, "recommendation": rec(), "justification": "", "note": ""}
    plan = [
        (("open_from_situation", ("XA-S1", gids, "Ana")), lambda: ("openSituation", "XA-S1", gids, "Ana")),
        (("remove_groups", (iid, [db], "Rev", " ")), lambda: ("removeGroups", iid, [db], "Rev", " ")),
        (("remove_groups", (iid, [db], "Rev", "different service")),
         lambda: ("removeGroups", iid, [db], "Rev", "different service")),
        (("review", (iid, ["A1"], "Ana")), lambda: ("review", iid, ["A1"], "Ana", True)),
        (("review", (iid, ["A2"], "Ana")), lambda: ("review", iid, ["A2"], "Ana", True)),
        (("submit", (iid, "CMON-System", "monitor")), lambda: ("submit", iid, {**sub("CMON-System")})),
        (("submit", None), lambda: ("submit", iid, sub("Ana"))),
        (("decide", (iid, " rev ", True, "")), lambda: ("decide", iid, {"approver": " rev ", "approve": True})),
        (("decide", (iid, "Bo", True, "ok")), lambda: ("decide", iid, {"approver": "Bo", "approve": True, "comment": "ok"})),
    ]
    results, js_ops = [], []
    for (name, args), js in plan:
        js_ops.append(list(js()))
        try:
            if name == "submit" and args is None:
                store.submit(iid, "Ana", rec())
            else:
                getattr(store, name)(*args)
            results.append("ok")
        except wf.WorkflowError as e:
            results.append(f"error: {e}")
    assert results[1].startswith("error: a reason is required") and results[5].startswith("error: 'cmon-system'")
    assert "this approver prepared it" in results[7] and results[8] == "ok"
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"state": state, "now": now.isoformat(), "ops": js_ops}))
    html = Path(srv.__file__).with_name("index.html")
    out = subprocess.run([NODE, str(Path(__file__).parent / "e2e" / "mirror_parity.js"), str(html), str(inp)],
                         capture_output=True, text=True, timeout=60, check=True)
    js = json.loads(out.stdout)
    assert js["results"] == results
    assert js["chains"] == {c: [list(x) for x in chain] for c, chain in store.ledger._chains.items()}
    assert js["sides"] == {c: {k: [list(x) for x in rows] for k, rows in logs.items()}
                           for c, logs in store.ledger._side.items()}  # 9.8 Q7 side logs match too
    assert js["briefings"][iid] == wf_render(store, iid)
    entries = [json.loads(body) for chain in js["chains"].values() for body, _ in chain]
    # the mirror never creates a follow-up (R12.17); cmon-system now writes every system entry (W10d-02)
    assert not [e for e in entries if (e["actor"] == "cmon-system" and e["action"] == "opened")
                or e["action"].startswith("follow_up_")]
    assert {e["actor"] for e in entries if e["actor_role"] == "system"} == {"cmon-system"}
    assert any("report_as_of" in e["payload"] for e in entries if e["action"] == "approved")
