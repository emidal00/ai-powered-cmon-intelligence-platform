"""O4 (sprint-3 operational architecture): read-only analysis views run outside the App lock and are
cached per query and store state. Synthetic mobile scenario (XA) only."""

from __future__ import annotations

import argparse
import json
import threading

from cmon.web import server as srv


def _app():
    args = argparse.Namespace(dataset="mobile", country="XA", snapshot="T2", variant="base", roles=None,
                              seed=42, incidents=40)
    store, others = srv.build(args)
    return srv.App(store, "mobile", "XA", others), store


def test_o4_cached_response_equals_a_fresh_one_and_is_reused(monkeypatch):
    app, store = _app()
    calls = []
    real = srv.noise_payload
    monkeypatch.setattr(srv, "noise_payload", lambda *a, **k: calls.append(1) or real(*a, **k))
    q = {"country": "XA", "window": "2h"}
    first = app.handle("GET", "/api/noise", None, q)
    second = app.handle("GET", "/api/noise", None, dict(q))
    assert first[0] == second[0] == 200 and len(calls) == 1
    fresh = _app()[0].handle("GET", "/api/noise", None, q)
    assert json.dumps(second[1], sort_keys=True) == json.dumps(fresh[1], sort_keys=True)
    second[1]["schema"] = "changed by a caller"  # callers get their own top-level dict
    assert app.handle("GET", "/api/noise", None, q)[1]["schema"] == "cmon.noise/1"


def test_o4_a_ledger_write_invalidates_the_cache_and_refusals_are_still_logged(monkeypatch):
    app, store = _app()
    calls = []
    real = srv.noise_payload
    monkeypatch.setattr(srv, "noise_payload", lambda *a, **k: calls.append(1) or real(*a, **k))
    q = {"country": "XA", "window": "2h"}
    app.handle("GET", "/api/noise", None, q)
    n = len(store.ledger.entries())
    assert app.handle("GET", "/api/noise", None, {"country": "XB"})[0] == 404  # refusal, under the lock
    assert len(store.ledger.entries()) == n + 1  # logged in the serving chain, as before
    app.handle("GET", "/api/noise", None, q)
    assert len(calls) == 2, "the serving chain changed, so the view is recomputed"


def test_o4_a_slow_analysis_does_not_block_the_incident_screens(monkeypatch):
    app, store = _app()
    entered, release = threading.Event(), threading.Event()
    real = srv.noise_payload

    def slow(*a, **k):
        entered.set()
        release.wait(10)
        return real(*a, **k)

    monkeypatch.setattr(srv, "noise_payload", slow)
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("r", app.handle("GET", "/api/noise", None,
                                                                         {"country": "XA", "window": "2h"})))
    t.start()
    assert entered.wait(10)
    done = threading.Event()
    state = {}

    def screen():
        state["r"] = app.handle("GET", "/api/state", None, {"country": "XA"})
        done.set()

    threading.Thread(target=screen).start()
    assert done.wait(5), "the incident screen waited for the analysis"
    assert state["r"][0] == 200
    release.set()
    t.join(30)
    assert out["r"][0] == 200


def test_o4_non_analysis_and_other_country_requests_take_the_locked_path():
    app, _ = _app()
    q = {"country": "XA"}
    assert app._analysis_key("GET", "/api/state", q) is None  # unwindowed state: the live store
    assert app._analysis_key("POST", "/api/noise", {}) is None
    assert app._analysis_key("GET", "/api/noise", {"country": "XB"}) is None
    assert app._analysis_key("GET", "/api/noise", q) is not None
    assert app._analysis_key("GET", "/api/state", {**q, "window": "2h"}) is not None
