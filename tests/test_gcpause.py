"""Shared GC pause (S3 performance): reference-counted, so concurrent requests on the threaded server
never re-enable the collector under another request, and the previous state is always restored."""

from __future__ import annotations

import gc
import inspect
import threading

import pytest

from cmon import gcpause
from cmon.gcpause import gc_paused, paused


@pytest.fixture(autouse=True)
def _collector_on():
    gc.enable()
    yield
    gc.enable()


def test_pause_disables_and_restores_including_on_error():
    with gc_paused():
        assert not gc.isenabled()
    assert gc.isenabled()
    with pytest.raises(RuntimeError):
        with gc_paused():
            raise RuntimeError("boom")
    assert gc.isenabled() and gcpause.depth() == 0


def test_a_disabled_collector_stays_disabled():
    gc.disable()
    with gc_paused():
        pass
    assert not gc.isenabled()


def test_nested_and_concurrent_holders_last_one_out_restores():
    inside, release = threading.Event(), threading.Event()

    def worker():
        with gc_paused():
            inside.set()
            release.wait(5)

    t = threading.Thread(target=worker)
    t.start()
    inside.wait(5)
    with gc_paused():
        assert gcpause.depth() == 2
    assert not gc.isenabled(), "the other request is still inside: must stay paused"
    release.set()
    t.join(5)
    assert gc.isenabled() and gcpause.depth() == 0


def test_decorator_keeps_signature_and_routes_use_it():
    from cmon.web import server
    for fn in (server.windowed, server.noise_payload, server.raw_briefing, server.load_mobile):
        assert hasattr(fn, "__wrapped__")
    assert list(inspect.signature(server.windowed).parameters) == ["store", "country", "query"]

    @paused
    def f(a, *, b=2):
        assert not gc.isenabled()
        return a + b
    assert f(1) == 3 and gc.isenabled()
