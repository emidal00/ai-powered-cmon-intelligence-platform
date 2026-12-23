"""Sprint-plan 9.8 Q7: while a country's chain fails verification nothing is appended to it.
Refusals and calls go to a per-country side log ``side-<first bad seq>`` with its own hash chain;
its genesis entry records the first bad seq, the broken head and the detection time. R2.8's rate
limit and count rule still apply, and a call is never lost."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from cmon.briefing import build_briefing
from cmon.grouping import group_alerts
from cmon.ledger import GENESIS_HASH, ChainBrokenError, Ledger
from cmon.scenario import shift_alerts
from cmon.workflow import SYSTEM_ACTOR, IncidentStore, WorkflowError
from conftest import review_each  # noqa: E402

T0 = datetime(2026, 1, 15, 8, 15, tzinfo=timezone.utc)


class Clock:
    def __init__(self):
        self.t = T0

    def __call__(self):
        return self.t


def _store():
    clock = Clock()
    return IncidentStore(build_briefing(group_alerts(shift_alerts())), clock=clock), clock


def _gid(store, country, resource):
    return next(i.group.group_id for i in store.briefing.items
                if i.group.country == country and i.group.resource_id == resource)


def _broken_pending(store):
    inc = store.open_incident([_gid(store, "JO", "jo-amm-db01")], "Ana")
    review_each(store, inc.incident_id, store.alert_ids(inc), "Ana")
    store.submit(inc.incident_id, "Ana", "monitor", "first submission")
    chain = store.ledger._chains["JO"]
    body, digest = chain[3]
    chain[3] = (body[:-2], digest)  # seq 4 made unreadable
    return inc


def test_q7_genesis_records_first_bad_seq_heads_and_detection_time():
    store, clock = _store()
    inc = _broken_pending(store)
    stored_head = store.ledger._chains["JO"][-1][1]
    last_good = store.ledger.verify("JO").head_hash
    clock.t = T0 + timedelta(minutes=5)
    with pytest.raises(WorkflowError, match="read-only"):
        store.decide(inc.incident_id, "Bob", True, "")
    assert store.ledger.side_logs("JO") == ["side-4"]
    genesis, refusal = store.ledger.side_entries("JO")
    assert (genesis.seq, genesis.prev_hash, genesis.action) == (1, GENESIS_HASH, "side_log_opened")
    assert (genesis.actor, genesis.actor_role, genesis.incident_id) == (SYSTEM_ACTOR, "system", "side-log")
    p = genesis.payload
    assert p["first_bad_seq"] == 4 and p["side_log"] == "side-4"
    assert p["last_good_hash"] == last_good and p["stored_head_hash"] == stored_head
    assert p["detected_at"] == "2026-01-15T08:20:00+00:00"
    assert (refusal.seq, refusal.prev_hash) == (2, genesis.hash)
    assert refusal.incident_id == inc.incident_id and refusal.payload["side_log"] == "side-4"


def test_q7_side_log_has_its_own_verifiable_hash_chain_and_tampering_shows():
    store, clock = _store()
    inc = _broken_pending(store)
    for n in range(3):
        clock.t += timedelta(minutes=2)
        store.record_call(inc.incident_id, "Ana", note=f"call {n}")
    v = store.ledger.verify_side("JO", "side-4")
    assert v.ok and v.entries == 4
    side = store.ledger._side["JO"]["side-4"]
    body, digest = side[2]
    side[2] = (body.replace("call 1", "call X"), digest)
    v = store.ledger.verify_side("JO", "side-4")
    assert not v.ok and v.first_bad_seq == 3


def test_q7_nothing_is_appended_to_the_broken_chain():
    store, clock = _store()
    inc = _broken_pending(store)
    before = list(store.ledger._chains["JO"])
    for act in (lambda: store.decide(inc.incident_id, "Bob", True, ""),
                lambda: store.submit(inc.incident_id, "Ana", "call_administrator", "x"),
                lambda: store.record_call(inc.incident_id, "Ana", note="paged")):
        clock.t += timedelta(minutes=2)
        try:
            act()
        except WorkflowError:
            pass
    assert store.ledger._chains["JO"] == before
    with pytest.raises(ChainBrokenError, match="seq 4"):  # the ledger itself refuses any other action
        store.ledger.append(country="JO", incident_id=inc.incident_id, actor=SYSTEM_ACTOR, actor_role="system",
                            action="system_recommended", payload={}, at=clock.t)


def test_q7_call_is_never_lost_shown_on_the_record_and_marked():
    store, clock = _store()
    inc = _broken_pending(store)
    store.record_call(inc.incident_id, "Ana", note="paged DBA")
    rec = store.get(inc.incident_id)
    assert rec.calls[-1]["note"] == "paged DBA" and rec.calls[-1]["side_log"] == "side-4"
    d = store.incident_to_dict(rec)
    assert "recorded on a broken chain (first bad seq 4) in side log side-4" in d["briefing_text"]
    assert any(e["action"] == "administrator_called" and e["payload"]["side_log"] == "side-4" for e in d["events"])


def test_q7_rate_limit_and_count_rule_apply_in_the_side_log():
    store, clock = _store()
    inc = _broken_pending(store)
    for _ in range(3):
        with pytest.raises(WorkflowError):
            store.decide(inc.incident_id, "Bob", True, "")
    assert [e.action for e in store.ledger.side_entries("JO")] == ["side_log_opened", "access_denied"]
    clock.t += timedelta(minutes=2)
    with pytest.raises(WorkflowError):
        store.decide(inc.incident_id, "Bob", True, "")
    last = store.ledger.side_entries("JO")[-1]
    assert last.action == "access_denied" and last.payload["repeats_not_logged"] == 2


def test_q7_other_countries_keep_their_chain():
    store, _ = _store()
    _broken_pending(store)
    sa = store.open_incident([_gid(store, "SA", "sa-ruh-stor01")], "Ana")
    assert store.ledger.entries("SA", sa.incident_id)[-1].action == "opened"
    assert store.ledger.side_logs("SA") == [] and store.ledger.verify("SA").ok


def test_q7_update_briefing_on_a_broken_chain_appends_nothing_and_keeps_the_alerts():
    store, _ = _store()
    inc = _broken_pending(store)
    before = list(store.ledger._chains["JO"])
    alerts = set(store.alert_ids(store.get(inc.incident_id)))
    store.update_briefing(build_briefing(group_alerts(shift_alerts())))
    assert store.ledger._chains["JO"] == before
    assert set(store.alert_ids(store.get(inc.incident_id))) == alerts


def test_q7_empty_or_intact_chain_appends_normally():
    led = Ledger()
    e = led.append(country="JO", incident_id="X", actor="a", actor_role="analyst", action="opened",
                   payload={"group_ids": [], "alert_ids": []}, at=T0)
    assert e.seq == 1 and led.side_logs("JO") == []


# --- Q7a (Adam, W5h, answering Lara's Q7-11): a side log that itself fails verification ---------------

def _calls(store, iid, n, clock):
    for k in range(n):
        clock.t += timedelta(minutes=2)
        store.record_call(iid, "Ana", note=f"call {k}")


def test_q7a_tampered_side_log_opens_a_successor_and_no_call_is_lost():
    from cmon.ledger import side_file_sha256
    store, clock = _store()
    inc = _broken_pending(store)
    _calls(store, inc.incident_id, 35, clock)            # side-4: genesis + 35 calls
    side = store.ledger._side["JO"]["side-4"]
    body, digest = side[4]                               # side seq 5 (a call) is changed
    side[4] = (body.replace("call 3", "call X"), digest)
    before = list(side)
    v = store.ledger.verify_side("JO", "side-4")
    assert not v.ok and v.first_bad_seq == 5
    _calls(store, inc.incident_id, 1, clock)            # the next call goes to the successor
    assert store.ledger.side_logs("JO") == ["side-4", "side-4-2"]
    assert store.ledger._side["JO"]["side-4"] == before  # the broken side log stays unchanged (evidence)
    g, call = store.ledger._side["JO"]["side-4-2"][0], store.ledger._side["JO"]["side-4-2"][1]
    gen = json.loads(g[0])["payload"]
    assert gen["side_log"] == "side-4-2" and gen["predecessor"] == "side-4"
    assert gen["predecessor_first_bad_seq"] == 5 and gen["predecessor_last_verified_seq"] == 4
    assert gen["predecessor_sha256"] == side_file_sha256(before) and gen["first_bad_seq"] == 4
    assert json.loads(call[0])["payload"]["side_log"] == "side-4-2"
    assert store.ledger.verify_side("JO", "side-4-2").ok
    rec = store.get(inc.incident_id)
    assert len(rec.calls) == 36                          # every call shown
    text = store.incident_to_dict(rec)["briefing_text"]
    assert text.count("(side log side-4 failed verification at seq 5; not verifiable)") == 35
    calls = [ln for ln in text.splitlines() if ln.startswith("Call already placed")]
    assert len(calls) == 36 and sum("in side log side-4-2" in ln for ln in calls) == 1
    _calls(store, inc.incident_id, 1, clock)            # later calls keep going to the newest verified log
    assert store.ledger.side_logs("JO") == ["side-4", "side-4-2"]
    assert len(store.ledger._side["JO"]["side-4-2"]) == 3


def test_q7a_a_broken_successor_opens_the_next_one():
    store, clock = _store()
    inc = _broken_pending(store)
    _calls(store, inc.incident_id, 2, clock)
    s1 = store.ledger._side["JO"]["side-4"]
    s1[1] = (s1[1][0].replace("call 0", "call Y"), s1[1][1])
    _calls(store, inc.incident_id, 2, clock)
    s2 = store.ledger._side["JO"]["side-4-2"]
    s2[1] = (s2[1][0].replace("call 0", "call Z"), s2[1][1])
    _calls(store, inc.incident_id, 1, clock)
    assert store.ledger.side_logs("JO") == ["side-4", "side-4-2", "side-4-3"]
    assert json.loads(store.ledger._side["JO"]["side-4-3"][0][0])["payload"]["predecessor"] == "side-4-2"
    assert len(store.get(inc.incident_id).calls) == 5


def test_q7a_js_mirror_matches_python_on_a_broken_side_log(tmp_path):
    import subprocess
    from pathlib import Path
    import cmon.web.server as srv
    from cmon.workflow import incident_id_for
    from test_web import NODE, wf_render
    if NODE is None:
        pytest.skip("node is not installed")
    store, clock = _store()
    state = store.to_state()
    g = _gid(store, "JO", "jo-amm-db01")
    iid = incident_id_for((g,))
    alerts = list(store.items[g].group.alert_ids)
    rec = store.items[g].recommendation.value
    store.open_incident([g], "Ana")
    review_each(store, iid, alerts, "Ana")
    store.submit(iid, "Ana", rec)
    ops = [["open", [g], "Ana"], ["__reviewEach", iid, alerts, "Ana"],
           ["submit", iid, {"analyst": "Ana", "recommendation": rec, "justification": "", "note": ""}],
           ["__damage", "JO", 3, 2]]
    body, digest = store.ledger._chains["JO"][3]
    store.ledger._chains["JO"][3] = (body[:-2], digest)
    for k in range(2):
        clock.t += timedelta(minutes=2)
        ops.append(["__advance", 120])
        store.record_call(iid, "Ana", note=f"call {k}")
        ops.append(["recordCall", iid, "Ana", None, f"call {k}"])
    side = store.ledger._side["JO"]["side-4"]
    side[1] = (side[1][0].replace("call 0", "call Y"), side[1][1])
    ops.append(["__damageSide", "JO", "side-4", 1, "call 0", "call Y"])
    clock.t += timedelta(minutes=2)
    ops.append(["__advance", 120])
    store.record_call(iid, "Ana", note="call 2")
    ops.append(["recordCall", iid, "Ana", None, "call 2"])
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"state": state, "now": T0.isoformat(), "ops": ops}))
    out = subprocess.run([NODE, str(Path(__file__).parent / "e2e" / "mirror_parity.js"),
                          str(Path(srv.__file__).with_name("index.html")), str(inp)],
                         capture_output=True, text=True, timeout=60, check=True)
    js = json.loads(out.stdout)
    assert set(js["results"]) == {"ok"}
    assert js["chains"] == {c: [list(x) for x in chain] for c, chain in store.ledger._chains.items()}
    assert js["sides"] == {c: {k: [list(x) for x in rows] for k, rows in logs.items()}
                           for c, logs in store.ledger._side.items()}
    assert list(js["sides"]["JO"]) == ["side-4", "side-4-2"]
    assert js["briefings"][iid] == wf_render(store, iid)
