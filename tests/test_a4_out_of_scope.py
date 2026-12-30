"""A-4 (R2.8 b, W6e; sprint-plan 9.7.5 Q17) and R17: a single-country server logs a request for
another country's record in its OWN chain under "out-of-scope", with the target country code
and the requested ID only as a truncated SHA-256; QA reads it with GET /api/ledger/out-of-scope.
Synthetic data only."""

from __future__ import annotations

import argparse
import hashlib
import json

import pytest

import cmon.web.server as srv
import cmon.workflow as wf

XB_RECORD = "INC-0000ABCD"


def _app():
    args = argparse.Namespace(dataset="mobile", seed=42, incidents=40, country="XA", roles=None,
                              snapshot="T2", variant="base")
    store, others = srv.build(args)
    return srv.App(store, "mobile", "XA", {**others, XB_RECORD: "XB"}), store


def test_a4_r2_8_b_xb_record_request_adds_one_out_of_scope_entry_to_the_xa_chain():
    app, store = _app()
    code, body = app.handle("GET", f"/api/incidents/{XB_RECORD}/ledger", None)
    assert (code, body) == (404, {"error": f"unknown incident: {XB_RECORD}"})
    (e,) = store.ledger.entries("XA", wf.OUT_OF_SCOPE)
    assert e.action == "access_denied" and e.country == "XA" and not store.ledger.entries("XB")
    chain_text = json.dumps([list(x) for x in store.ledger._chains["XA"]])
    assert "XB" in chain_text and XB_RECORD not in chain_text  # code yes, raw ID never
    expected = hashlib.sha256(f"XB\x1f{XB_RECORD}".encode("utf-8")).hexdigest()[:16]
    assert e.payload["requested_id_hashes"] == (expected,) == (wf.scope_hash("XB", XB_RECORD),)
    assert e.payload["target_country"] == "XB" and e.payload["actor_scope"] == ("XA",)
    assert e.payload["attempted"] == "GET /api/incidents/<id>/ledger"
    assert store.ledger.verify("XA").ok


def test_a4_post_actions_on_a_foreign_record_are_rate_limited_and_counted():
    app, store = _app()
    for _ in range(3):
        with pytest.raises(wf.WorkflowError, match="unknown incident"):
            app.handle("POST", f"/api/incidents/{XB_RECORD}/submit", {"analyst": "Ana", "recommendation": "monitor"})
    assert len(store.ledger.entries("XA", wf.OUT_OF_SCOPE)) == 1
    assert store._scope_refusals[("XA", wf.OUT_OF_SCOPE, "scope")][1] == 2


def test_r17_out_of_scope_ledger_route():
    app, store = _app()
    app.handle("GET", "/api/state", None, {"country": "XB"})
    code, led = app.handle("GET", "/api/ledger/out-of-scope", None, {"country": "XA"})
    assert code == 200 and led["incident_id"] == "out-of-scope" and led["country"] == "XA"
    assert [e["action"] for e in led["entries"]] == ["access_denied"] and led["verify"]["ok"]
    assert led["entries"][0]["payload"]["target_country"] == "XB"
    assert app.handle("GET", "/api/ledger/out-of-scope", None, {})[0] == 400
    assert app.handle("GET", "/api/ledger/out-of-scope", None, {"country": "XB"}) == (404, {"error": "not found"})
    assert app.handle("GET", "/api/ledger/out-of-scope", None, {"country": "ZZ"}) == (404, {"error": "not found"})
    legacy = srv.App(srv.make_store(srv.load_alerts("shift")), "shift", None, {})
    assert legacy.handle("GET", "/api/ledger/out-of-scope", None, {"country": "JO"})[0] == 404
