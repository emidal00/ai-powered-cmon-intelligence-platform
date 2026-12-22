"""Sprint-plan 9.8 Q7: while a country's chain fails verification nothing is appended to it.
Refusals and calls go to a per-country side log ``side-<first bad seq>`` with its own hash chain;
its genesis entry records the first bad seq, the broken head and the detection time. R2.8's rate
limit and count rule still apply, and a call is never lost."""
from __future__ import annotations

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
