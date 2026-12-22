"""The local web app: JSON API over the workflow, and the static preview export."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from cmon.web.server import export_preview, load_alerts, make_store, serve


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
    assert req(path + "/review", {"alert_ids": inc["alert_ids"], "analyst": "Analyst A"})[0] == 200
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
    store = make_store(load_alerts("shift"))
    html = export_preview(store, "shift")
    assert html.startswith("<!DOCTYPE html>")
    boot = html.split('<script id="cmon-boot" type="application/json">', 1)[1].split("</script>", 1)[0]
    data = json.loads(boot)
    assert data["mode"] == "preview" and data["state"]["total_alerts"] == 16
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
    req(path + "/review", {"alert_ids": inc["alert_ids"], "analyst": "ana"})
    req(path + "/submit", {"analyst": "ana", "recommendation": "monitor"})
    status, body, _ = req(path + "/decision", {"approver": "bob", "approve": "false", "comment": "meant to return"})
    assert status == 400 and "true or false" in body["error"]


def test_preview_makes_no_external_requests_unless_asked():
    store = make_store(load_alerts("shift"))
    assert "fonts.googleapis.com" not in export_preview(store, "shift")
    assert "fonts.googleapis.com" in export_preview(store, "shift", web_fonts=True)
