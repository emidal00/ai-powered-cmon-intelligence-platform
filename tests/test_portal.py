"""Sprint 1 portal (contracts.md section 4; acceptance S1-1..S1-11, S1-17, S1-32, S1-33, S1-36).

Browser checks (375 px, tap targets, no external requests, drill-down and Back, storage isolation)
are in tests/e2e/portal_flow.js and tests/e2e/storage_isolation.js.
"""

from __future__ import annotations

import json
import random
import re
import threading
import urllib.error
import urllib.request
from dataclasses import replace

import pytest

from cmon.intelligence import analyse
from cmon.mobile_scenario import load_bundle
from cmon.web import server as srv
from cmon.web.portal import (LABELS, PortalData, export_portal, reconciliation, render_portal,
                             storage_namespace)

NONE = {k: None for k in ("progressive_view", "kb_comparison", "kb_view", "load_proposals", "dry_run_request",
                          "intake_samples")}


def portal(snapshot="T2", variant="base", country="XA", **providers):
    return PortalData.from_mobile(snapshot, variant, country, providers={**NONE, **providers})


def boot_of(html: str) -> dict:
    m = re.search(r'<script id="cmon-boot" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(m.group(1).replace("<\\/", "</"))


# ---- S1-10 reconciliation ---------------------------------------------------------------------

@pytest.mark.parametrize("snapshot,country", [("T1", "XA"), ("T2", "XA"), ("T2", "XB")])
def test_s1_10_reconciliation_identities_hold_on_the_mobile_scenario(snapshot, country):
    r = portal(snapshot, country=country).boot()["reconciliation"]
    assert r["groups"] == r["problem_groups"] + r["recovery_groups"] and r["groups_add_up"]
    assert r["call"] + r["monitor"] + r["no_action"] == r["problem_groups"] and r["recommendations_add_up"]
    assert re.fullmatch(r"\d+ problem alerts \u2192 \d+ groups \(\d+ problem \+ \d+ recovery\) \u2192 \d+ situations",
                        r["text"])


def test_s1_10_reconciliation_flags_totals_that_do_not_add_up():
    bad = reconciliation({"groups": 5, "problem_groups": 3, "recovery_groups": 1, "groups_call_administrator": 1,
                          "groups_monitor": 1, "groups_no_action": 0})
    assert not bad["groups_add_up"] and not bad["recommendations_add_up"]


# ---- S1-8, S1-9 order and CRITICAL ------------------------------------------------------------

def test_s1_8_cards_ordered_call_monitor_no_action_then_first_alert_then_situation_id():
    cards = portal().boot()["cards"]
    rank = {"call_administrator": 0, "monitor": 1, "no_action": 2}
    keys = [(rank[c["recommendation"]], c["first_alert"], c["situation_id"]) for c in cards]
    assert keys == sorted(keys) and cards[0]["recommendation"] == "call_administrator"


def test_s1_8_s1_19_card_order_and_payload_identical_for_shuffled_input():
    b = load_bundle("T2")
    base = json.dumps(portal().boot(), sort_keys=True)
    for seed in range(3):
        alerts = list(b.alerts)
        random.Random(seed).shuffle(alerts)
        rep = analyse(alerts, b.heartbeats, b.reference, b.as_of, coverage_start=b.coverage_start)["XA"]
        p = PortalData.from_mobile("T2", "base", "XA", rep, providers=dict(NONE))
        p = replace(p, alerts=tuple(a for a in alerts if a.country == "XA"))
        assert json.dumps(p.boot(), sort_keys=True) == base


def test_s1_9_every_situation_with_a_critical_alert_is_a_card_and_is_call():
    cards = portal().boot()["cards"]
    crit = [c for c in cards if c["critical"]]
    assert crit and all(c["recommendation"] == "call_administrator" for c in crit)
    assert len(cards) == len(portal().report.assessments)  # one card per situation, none hidden


# ---- S1-1..S1-7 card answers from the report --------------------------------------------------

def test_s1_2_s1_3_s1_4_answers_come_from_the_report():
    card = portal().boot()["cards"][0]
    a = card["answers"]
    assert a["root_cause"]["resource_id"] and a["root_cause"]["method"] == "RULE-BASED"
    assert a["root_cause"]["statement"]["label"] == "INFERRED"
    assert a["customer_impact"]["state"] == "UNKNOWN"  # no evidence field in the base scenario
    assert all(g["code"] in ("M2", "M3") for g in a["monitoring_gaps"]) and a["monitoring_gaps"]
    assert all(g["code"] not in ("M2", "M3") for g in a["missing_knowledge"])


def test_s1_3_customer_impact_observed_only_with_the_evidence_field():
    card = portal("T1", "V-IMPACT-HI").boot()["cards"][0]
    ci = card["answers"]["customer_impact"]
    assert ci["state"] == "OBSERVED" and "business_txn_failure_rate" in ci["statement"]["text"]


def test_s1_2_no_candidate_reads_unknown_with_the_reason():
    cards = portal().boot()["cards"]
    unmapped = next(c for c in cards if c["answers"]["unmapped"])
    rc = unmapped["answers"]["root_cause"]
    assert rc["resource_id"] is None and rc["statement"]["label"] == "UNKNOWN"


def test_s1_7_operator_labels_are_the_r3_18_words():
    assert LABELS == {"OBSERVED": "Seen in alerts", "DERIVED": "Calculated by rule",
                      "INFERRED": "Inferred, not confirmed", "UNKNOWN": "Unknown"}
    for c in portal().boot()["cards"]:
        for h in c["evidence"]:
            assert all(s["label"] in LABELS for s in h["statements"])


def test_s1_6_evidence_holds_the_full_r9_11_report():
    titles = [h["title"] for h in portal().boot()["cards"][0]["evidence"]]
    assert titles == ["What happened", "Related events", "Affected applications",
                      "Probable root cause candidates (INFERRED, not a verified cause)",
                      "Supporting and conflicting evidence", "Recommendation", "Why this recommendation",
                      "Missing information", "Recovery"]


def test_s1_5_call_card_lists_suggested_contacts():
    card = portal().boot()["cards"][0]
    assert card["recommendation"] == "call_administrator"
    assert any(c["owner_team"] for c in card["contacts"])


# ---- S1-17 with and without the Knowledge Base ------------------------------------------------

def test_s1_17_same_alerts_with_and_without_kb_as_counts():
    from cmon.progressive import kb_comparison
    cmp = portal(kb_comparison=kb_comparison).boot()["comparison"]
    assert cmp["available"] and cmp["tag"] == "synthetic test result"
    rows = {r["name"]: (r["without"], r["with"]) for r in cmp["rows"]}
    assert rows["situations"][1] < rows["situations"][0]
    assert rows["linked_groups"][0] == 0 == rows["ranked_candidates"][0] == rows["affected_applications"][0]
    assert rows["affected_applications"][1] > 0


def test_s1_17_raw_alerts_have_only_the_without_kb_column():
    from cmon.progressive import kb_comparison
    p = PortalData.from_alerts(srv.load_alerts("shift"), "shift", "JO", providers={**NONE, "kb_comparison": kb_comparison})
    cmp = p.boot()["comparison"]
    assert not cmp["available"] and {r["name"]: r["without"] for r in cmp["rows"]}["affected_applications"] == 0


def test_lara_s4_counts_and_headline_have_no_parenthesised_plurals():
    b = portal().boot()
    texts = [b["reconciliation"]["text"], b["reconciliation"]["legend"]] + \
        [c["counts_text"] for c in b["cards"]] + [c["headline"]["text"] for c in b["cards"]]
    assert not any("(s)" in t or re.search(r"\b1 \w+s\b", t) for t in texts), texts
    assert b["cards"][0]["counts_text"].endswith("recovery alerts, 17 groups")
    assert re.fullmatch(r"\d+ problem groups?: \d+ call administrator, \d+ monitor, \d+ no action \u00b7 "
                        r"\d+ recovery groups? \(no recommendation\)", b["reconciliation"]["legend"])


def test_lara_m1_headline_is_plain_language_and_derived():
    h = portal().boot()["cards"][0]["headline"]
    assert h["label"] == "DERIVED" and h["method"] == "RULE-BASED"
    assert re.match(r"\d+ problem alerts on \d+ components across \d+ layers \(", h["text"]) and "group(s)" not in h["text"]


# ---- providers: contract views pass through; absent modules are said to be absent -------------

def test_absent_modules_are_reported_not_invented():
    b = portal().boot()
    for k in ("progressive", "kb", "samples"):
        assert b[k]["available"] is False and "not installed" in b[k]["reason"]


def test_contract_views_pass_through_with_operator_labels():
    stub = lambda report, ref, heartbeats=(): {"schema": "cmon.progressive/1", "country": report.country,  # noqa: E731
                                "overview": [{"situation_key": "k", "what_happened": {"label": "DERIVED", "text": "t",
                                                                                     "refs": [], "code": "X"}}]}
    p = portal(progressive_view=stub, kb_view=lambda ref, props, alert_resources=(): {"schema": "cmon.kb/1", "country": ref.country})
    b = p.boot()
    assert b["progressive"]["available"] and b["progressive"]["overview"][0]["what_happened"]["operator_label"] == \
        "Calculated by rule"
    assert b["kb"] == {"schema": "cmon.kb/1", "country": "XA", "available": True}


def _intake(**kw):
    def request(body, country, nbytes=0):
        if not isinstance(body, dict) or "header" not in body.get("mapping", {}):
            return 400, {"error": "mapping: header: missing"}
        return 200, {"schema": "cmon.intake-report/1", "rows_read": len(body.get("rows", [])), "country": country}
    return dict(dry_run_request=request,
                intake_samples=lambda country: {"schema": "cmon.intake-samples/1", "country": country, "samples": [
                    {"title": "s", "mapping": {"header": {}}, "sources": [{"file": "f.csv"}], "rows": [{"a": 1}]}]},
                **kw)


def test_intake_dry_run_delegates_to_the_intake_module():
    p = portal(**_intake())
    assert p.dry_run({"mapping": {"header": {}}, "rows": [{}, {}]}) == (200, {"schema": "cmon.intake-report/1",
                                                                              "rows_read": 2, "country": "XA"})
    assert p.dry_run({"mapping": {}, "rows": []}) == (400, {"error": "mapping: header: missing"})
    assert portal().dry_run({"mapping": {}, "rows": []})[0] == 501


def test_real_kb_and_intake_modules_when_installed():
    pytest.importorskip("cmon.kb")
    pytest.importorskip("cmon.intake")
    b = PortalData.from_mobile("T2", "base", "XA").boot(mode="preview")
    assert b["kb"]["available"] and b["kb"]["schema"] == "cmon.kb/1"
    assert {e["status"] for e in b["kb"]["edges"]} <= {"DOCUMENTED", "INFERRED", "MISSING"}
    assert all(not e["used_by_rules"] for e in b["kb"]["edges"] if e["status"] != "DOCUMENTED")
    assert b["samples"]["available"] and b["samples"]["samples"]
    for smp in b["samples"]["samples"]:
        rep = smp["report"]
        assert rep and rep["rows_read"] == rep["rows_loaded"] + len(rep["rows_refused"]), smp["title"]


def test_preview_embeds_sample_dry_runs():
    b = boot_of(export_portal(portal(**_intake()), app_href="xa.html"))
    assert b["mode"] == "preview" and b["app_href"] == "xa.html"
    assert b["samples"]["samples"][0]["report"]["rows_read"] == 1


# ---- page: self-contained, storage namespace (S1-11, S1-36) -----------------------------------

def test_s1_11_portal_page_makes_no_external_requests():
    html = export_portal(portal(), app_href="xa.html")
    assert not re.search(r"(src|href)\s*=\s*[\"']?https?:|@import|url\(\s*[\"']?https?:", html)
    assert "fonts.googleapis.com" not in html


def test_s1_36_portal_storage_namespace_follows_ex_1():
    assert storage_namespace("portal", "mobile", "XA", "T1", "base") == "cmon:portal:mobile:XA:T1:base"
    assert boot_of(export_portal(portal("T1")))["storage_ns"] == "cmon:portal:mobile:XA:T1:base"
    assert boot_of(export_portal(portal("T1", "V-IMPACT-HI")))["storage_ns"] == "cmon:portal:mobile:XA:T1:V-IMPACT-HI"


# ---- routes (contracts sections 0 and 4) ------------------------------------------------------

@pytest.fixture()
def portal_server():
    reports = srv.load_mobile("T2")
    store = srv.make_country_store(reports, "XA")
    others = {g.group_id: "XB" for g in reports["XB"].groups}
    httpd = srv.serve(store, "mobile", port=0, country="XA", other_ids=others,
                      portal=PortalData.from_mobile("T2", "base", "XA", store.report, providers=_intake()))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}", store
    httpd.shutdown()
    httpd.server_close()


def _req(url, method="GET", body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_portal_routes_are_country_scoped_and_read_only(portal_server):
    base, store = portal_server
    status, page = _req(base + "/portal")
    assert status == 200 and b'id="portal-js"' in page
    for path in ("/api/kb", "/api/intake/samples"):
        assert _req(base + path)[0] == 400
        assert _req(base + path + "?country=XA")[0] == 200
        assert _req(base + path + "?country=ZZ")[0] == 404
        assert _req(base + path + "?country=XA", "POST", {})[0] == 405  # S1-32: no writes
    before = len(store.out_of_scope_ledger("XA")["entries"]) if "entries" in store.out_of_scope_ledger("XA") else None
    assert _req(base + "/api/kb?country=XB")[0] == 404  # another country: same 404, logged
    after = store.out_of_scope_ledger("XA")
    assert "XB" in json.dumps(after) and (before is None or len(after["entries"]) == before + 1)
    status, body = _req(base + "/api/intake/dry-run?country=XA", "POST", {"mapping": {"header": {}}, "rows": [{}]})
    assert status == 200 and json.loads(body)["rows_read"] == 1
    assert _req(base + "/api/intake/dry-run?country=XA", "POST", {"mapping": {}})[0] == 400
    assert _req(base + "/api/intake/dry-run?country=XA")[0] == 405


def test_existing_page_and_routes_unchanged_when_portal_present(portal_server):
    base, store = portal_server
    status, page = _req(base + "/")
    expected = srv.render_page(srv.page_boot(srv.App(store, "mobile", "XA")))
    assert status == 200 and page.decode() == expected
    assert _req(base + "/api/situations?country=XA")[0] == 200


def test_portal_routes_404_on_unscoped_or_portal_less_servers():
    app = srv.App(srv.make_store(srv.load_alerts("shift")), "shift")
    assert app.handle("GET", "/api/progressive", None, {"country": "JO"})[0] == 404
    scoped = srv.App(srv.make_store([a for a in srv.load_alerts("shift") if a.country == "JO"]), "shift", "JO")
    assert scoped.handle("GET", "/api/kb", None, {"country": "JO"})[0] == 404


def test_render_portal_escapes_the_boot_payload():
    html = render_portal({"x": "</script><script>alert(1)</script>"})
    assert "</script><script>alert(1)" not in html
