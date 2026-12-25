"""P-2 (PA-3/PA-5): the 2 h storm path. Faster and smaller, byte-for-byte the same output. Synthetic data only."""

from __future__ import annotations

import json
import random
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import pytest

from cmon import similarity
from cmon.briefing import BriefingConfig, _concurrent, _minutes, _observations, _span
from cmon.grouping import group_alerts
from cmon.models import alert_from_dict
from cmon.similarity import condition_tokens, jaccard
from cmon.web import server as srv

T0 = datetime(2026, 3, 1, 10, 0, tzinfo=timezone.utc)


def _storm(n: int = 400, seed: int = 9) -> list:
    rnd = random.Random(seed)
    titles = ["Interface down", "Interface flapping down", "BGP session down", "Packet loss high",
              "Disk usage high", "Health check failed"]
    cats = {"Interface down": "network", "Interface flapping down": "network", "BGP session down": "network",
            "Packet loss high": "network", "Disk usage high": "server", "Health check failed": "application"}
    out = []
    for i in range(n):
        t = rnd.choice(titles)
        out.append(alert_from_dict({
            "alert_id": f"XA-S{i:05d}", "timestamp": (T0 + timedelta(seconds=rnd.randint(0, 1800))).isoformat(),
            "country": "XA", "resource_id": f"xa-res-{rnd.randint(0, 120):03d}", "source": rnd.choice(["a-mon", "b-mon"]),
            "category": cats[t], "severity": rnd.choice(["MINOR", "MAJOR", "CRITICAL"]), "title": t,
            "state": "PROBLEM"}))
    return out


def _naive_observations(groups, cfg):
    """The pairwise rule as first written (every pair compared), for the concurrency notes only."""
    notes = {g.group_id: [] for g in groups}
    prob = [g for g in groups if not g.is_recovery]
    tokens = {g.group_id: condition_tokens(g.lead_alert.title, g.resource_id) for g in prob}
    gap = cfg.concurrency_window
    for i, x in enumerate(prob):
        for y in prob[i + 1:]:
            if (x.country == y.country and x.category == y.category and x.resource_id != y.resource_id
                    and _concurrent(x, y, gap) and jaccard(tokens[x.group_id], tokens[y.group_id]) >= cfg.similarity_threshold):
                for a, b in ((x, y), (y, x)):
                    notes[a.group_id].append((b.group_id, (
                        f"Same condition on another {a.country} {a.category.value} resource, "
                        f"{b.resource_id} ({b.group_id}), {_span(b)}, within {_minutes(gap)} of this group. "
                        f"Not established whether related.")))
    return notes


def test_p2_storm_concurrency_notes_equal_the_pairwise_rule():
    groups = group_alerts(_storm())
    cfg = BriefingConfig()
    texts, related = _observations(groups, cfg)
    want = _naive_observations(groups, cfg)
    pairs = sum(len(v) for v in want.values())
    assert pairs > 1000  # a real storm: many concurrent similar pairs
    for g in groups:
        mine = [t for t in texts[g.group_id] if t.startswith("Same condition")]
        assert mine == [t for _, t in sorted(want[g.group_id])]
        assert related[g.group_id] == sorted({o for o, _ in want[g.group_id]})


def test_p2_state_stripped_tokens_cache_returns_the_uncached_answer_and_keys_on_the_vocabulary():
    from cmon.vocabulary import BASE_VOCABULARY
    import dataclasses
    similarity._STRIP_CACHE.clear()
    args = ("Interface Gi1/0/1 down on xa-net-001", "xa-net-001")
    first = similarity.state_stripped_tokens(*args, BASE_VOCABULARY)
    assert similarity.state_stripped_tokens(*args, BASE_VOCABULARY) is first  # served from the cache
    assert first == similarity._state_stripped_tokens(*args, BASE_VOCABULARY, None)
    other = dataclasses.replace(BASE_VOCABULARY, noise_words=frozenset(BASE_VOCABULARY.noise_words) | {"interface"})
    assert "interface" not in similarity.state_stripped_tokens(*args, other)  # another vocabulary, another answer
    assert similarity.state_stripped_tokens(*args, BASE_VOCABULARY) == first


@pytest.mark.parametrize("limit", [0, 10, 1 << 30])
def test_p2_streamed_json_body_is_byte_identical_to_json_dumps(limit):
    data = {"schema": "x/1", "n": 3, "f": 1.5, "nan": float("nan"), "u": "Zürich – ok", "none": None, "t": (1, 2),
            "findings": [{"window": {"a": [1, {"b": "c"}]}, "id": i, "k": {1: "int key"}} for i in range(50)],
            "empty": {}, "list": [], "nested": {"deep": {"deeper": [{"x": 1}]}}, 7: "non-str key at the top"}
    head, rest = srv.json_body(data, limit)
    body = head + b"".join(rest or ())
    assert body == json.dumps(data).encode("utf-8")
    assert (rest is None) == (limit >= len(body))
    small = {"a": [1, 2], "b": {"c": "d"}}
    assert b"".join([srv.json_body(small, 0)[0], *(srv.json_body(small, 0)[1] or ())]) == json.dumps(small).encode()


def test_p2_a_large_response_streams_over_http_intact(monkeypatch):
    monkeypatch.setattr(srv, "STREAM_OVER", 1000)
    monkeypatch.setattr(srv.json_body, "__defaults__", (1000,))
    store = srv.make_store(_storm(300), roles={"*": {"XA"}})
    app = srv.App(store, "demo", country="XA", other_ids={})
    want = json.dumps(app.handle("GET", "/api/noise", None, {"country": "XA"})[1]).encode()
    assert len(want) > 1000
    httpd = srv.serve(store, "demo", "127.0.0.1", 0, "XA", {}, None)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_port}/api/noise?country=XA", timeout=60) as r:
            assert r.headers.get("Content-Length") is None and r.status == 200
            got = r.read()
        with pytest.raises(urllib.error.HTTPError) as err:  # a small (error) body still carries Content-Length
            urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_port}/api/kb?country=XA", timeout=60)
        assert err.value.code == 404 and int(err.value.headers["Content-Length"]) == len(err.value.read())
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert got == want
