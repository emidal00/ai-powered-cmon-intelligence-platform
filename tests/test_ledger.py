"""Append-only decision ledger (backlog B-01): R2.1-R2.6, R10.4 and QA-HIS-01..06.

The hash chain is tamper-evident, not tamper-proof; the tests below show both
halves of that statement.
"""

import dataclasses
import json
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from cmon.briefing import Recommendation, build_briefing
from cmon.grouping import group_alerts
from cmon.ledger import (GENESIS_HASH, Ledger, LedgerEntry, LedgerError, LedgerImmutableError, canonical_json,
                         sha256_hex)
from cmon.models import Alert, Category, Severity
from cmon.scenario import SHIFT_START, shift_alerts
from cmon.web.server import App, serve
from cmon.workflow import IncidentStore, Status, WorkflowError, project_incident
from conftest import review_each  # noqa: E402

T0 = datetime(2026, 1, 15, 8, 15, tzinfo=timezone.utc)
INDEX_HTML = Path(__file__).resolve().parents[1] / "src" / "cmon" / "web" / "index.html"


class Clock:
    """A synthetic clock that advances one minute per reading."""

    def __init__(self):
        self.n = 0

    def __call__(self):
        self.n += 1
        return T0 + timedelta(minutes=self.n)


@pytest.fixture
def store():
    return IncidentStore(build_briefing(group_alerts(shift_alerts())), clock=Clock())


def gid(store, country, resource):
    return next(i.group.group_id for i in store.briefing.items
                if i.group.country == country and i.group.resource_id == resource)


def actions(store, inc):
    return [e.action for e in store.ledger.entries(country=inc.country, incident_id=inc.incident_id)]


def his01(store):
    """QA-HIS-01: Ana overrides CALL with MONITOR (X1), Bob returns (Y1), Ana resubmits CALL (Z1), Bob approves (W1)."""
    inc = store.open_incident([gid(store, "JO", "jo-amm-db01")], "Ana")
    review_each(store, inc.incident_id, store.alert_ids(inc), "Ana")
    store.submit(inc.incident_id, "Ana", "monitor", justification="X1")
    store.decide(inc.incident_id, "Bob", approve=False, comment="Y1")
    store.submit(inc.incident_id, "Ana", "call_administrator", note="Z1")
    store.decide(inc.incident_id, "Bob", approve=True, comment="W1")
    return inc


# --- R2.1: one entry per action, with actor, role, UTC time and payload ------

def test_r2_1_every_action_adds_exactly_one_entry_with_actor_role_time_payload(store):
    led = store.ledger
    inc = store.open_incident([gid(store, "SA", "sa-ruh-srv02")], "Ana")
    assert actions(store, inc) == ["system_recommended", "tier_assigned", "opened"]  # recorded when first computed, then opened (O-4)
    steps = [
        (lambda: review_each(store, inc.incident_id, ["SA-4001"], "Ana"), "reviewed", "Ana", "analyst"),
        # tier C: one alert per review action (W10d-01), each one entry
        *[(lambda a=a: store.review(inc.incident_id, [a], "Ana"), "reviewed", "Ana", "analyst")
          for a in store.alert_ids(inc) if a != "SA-4001"],
        (lambda: store.submit(inc.incident_id, "Ana", "monitor"), "submitted", "Ana", "analyst"),
        (lambda: store.decide(inc.incident_id, "Bob", approve=False, comment="Check again"), "returned", "Bob", "approver"),
        (lambda: store.submit(inc.incident_id, "Ana", "monitor", note="Checked"), "submitted", "Ana", "analyst"),
        (lambda: store.decide(inc.incident_id, "Bob", approve=True), "approved", "Bob", "approver"),
    ]
    for do, action, actor, role in steps:
        before = len(led)
        do()
        assert len(led) == before + 1
        e = led.entries("SA")[-1]
        assert (e.action, e.actor, e.actor_role, e.country, e.incident_id) == (action, actor, role, "SA", inc.incident_id)
        assert datetime.fromisoformat(e.at).utcoffset() == timedelta(0) and e.at.endswith("+00:00")
        assert isinstance(e.payload, type(led.entries("SA")[0].payload))
    first = led.entries("SA")[0]
    assert (first.actor, first.actor_role) == ("cmon-system", "system")  # W10d-02


def test_r2_1_a_review_that_changes_nothing_adds_no_entry(store):
    inc = store.open_incident([gid(store, "SA", "sa-ruh-stor01")], "Ana")
    review_each(store, inc.incident_id, ["SA-4005"], "Ana")
    n = len(store.ledger)
    review_each(store, inc.incident_id, ["SA-4005"], "Ana")
    assert len(store.ledger) == n


def test_r2_1_qa_his_06_four_eyes_refusals_are_rejected_and_logged(store):
    inc = store.open_incident([gid(store, "SA", "sa-ruh-srv02")], "Ana")
    review_each(store, inc.incident_id, store.alert_ids(inc), "Ana")
    store.submit(inc.incident_id, "Cy", "monitor")
    for name in ("Ana", "ANA ", "ana  ", "cy", " CY "):
        n = len(store.ledger)
        with pytest.raises(WorkflowError, match="different person"):
            store.decide(inc.incident_id, name, approve=True)
        e = store.ledger.entries("SA")[-1]
        assert len(store.ledger) == n + 1
        assert (e.action, e.actor_role, e.payload["attempted"]) == ("access_denied", "approver", "approve")
    assert store.get(inc.incident_id).status is Status.PENDING_APPROVAL


# --- R2.2 / QA-HIS-02: no change or delete; attempts fail and are logged ------

def test_r2_2_ledger_offers_no_mutation_api_and_attempts_are_logged(store):
    inc = his01(store)
    led = store.ledger
    before = [e.to_dict() for e in led.entries("JO")]
    with pytest.raises(LedgerImmutableError):
        led.update_entry("JO", 3, actor="Mallory", actor_role="analyst", at=T0, payload={"justification": "edited"})
    with pytest.raises(LedgerImmutableError):
        led.delete_entry("JO", 3, actor="Mallory", actor_role="analyst", at=T0)
    after = [e.to_dict() for e in led.entries("JO")]
    assert after[:len(before)] == before  # nothing earlier changed
    denied = after[len(before):]
    assert [d["action"] for d in denied] == ["access_denied", "access_denied"]
    assert [d["payload"]["attempted"] for d in denied] == ["update ledger entry", "delete ledger entry"]
    assert all(d["payload"]["target_seq"] == 3 and d["incident_id"] == inc.incident_id for d in denied)
    assert led.verify("JO").ok
    # No public method changes or removes entries.
    public = {m for m in dir(Ledger) if not m.startswith("_")}
    assert public == {"append", "countries", "delete_entry", "entries", "entry", "record_denied",
                      "update_entry", "verify", "verify_all",
                      "side_entries", "side_logs", "verify_side"}  # read-only side-log views (9.8 Q7)
    assert not hasattr(Ledger, "__setitem__") and not hasattr(Ledger, "__delitem__")


def test_r2_2_entries_are_read_only_views_and_payloads_are_deep_copies(store):
    payload = {"comment": "original", "nested": {"ids": ["A-1"]}}
    led = Ledger()
    e = led.append(country="JO", incident_id="INC-00000001", actor="Ana", actor_role="analyst",
                   action="returned", payload=payload, at=T0)
    payload["comment"] = "changed by caller"
    payload["nested"]["ids"].append("A-2")
    with pytest.raises(dataclasses.FrozenInstanceError):
        e.actor = "Mallory"
    with pytest.raises(TypeError):
        e.payload["comment"] = "x"
    with pytest.raises(TypeError):
        e.payload["nested"]["ids"] = []
    copy = e.to_dict()
    copy["payload"]["comment"] = "edited copy"
    stored = led.entries("JO")[0]
    assert stored.payload["comment"] == "original" and list(stored.payload["nested"]["ids"]) == ["A-1"]
    assert led.verify("JO").ok


def test_r2_2_ledger_rejects_unknown_actions_and_roles():
    led = Ledger()
    with pytest.raises(LedgerError, match="unknown ledger action"):
        led.append(country="JO", incident_id="I", actor="a", actor_role="analyst", action="edited", payload={}, at=T0)
    with pytest.raises(LedgerError, match="unknown actor role"):
        led.append(country="JO", incident_id="I", actor="a", actor_role="admin", action="opened", payload={}, at=T0)
    assert len(led) == 0


@pytest.fixture
def http_store():
    st = IncidentStore(build_briefing(group_alerts(shift_alerts())), clock=Clock())
    httpd = serve(st, "shift", port=0, country="JO")  # ledger routes need a country-scoped server (R10.11)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield st, f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


def call(url, method="GET", body=None, content_type="application/json"):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": content_type})
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_r2_2_qa_his_02_every_api_route_refuses_to_change_entry_3_and_logs_it(http_store):
    st, base = http_store
    inc = his01(st)
    path = f"{base}/api/incidents/{inc.incident_id}"
    before = [e.to_dict() for e in st.ledger.entries("JO")]
    attempts = [(m, path + suffix) for m in ("PUT", "PATCH", "DELETE")
                for suffix in ("/ledger/3", "/ledger", "", "/submit", "/decision", "/review")]
    attempts += [("POST", path + "/ledger/3"), ("POST", path + "/ledger")]
    for method, url in attempts:
        status, body = call(url, method, {"actor": "Mallory", "payload": {"justification": "edited"}})
        assert status == 405, (method, url)
        assert "cannot be changed or deleted" in body["error"]
    # QA fix C1: a non-JSON request is rejected with 415 before routing and is not logged
    assert call(path + "/ledger/3", "POST", {"x": 1}, content_type="text/plain")[0] == 415
    after = [e.to_dict() for e in st.ledger.entries("JO")]
    assert after[:len(before)] == before
    denied = after[len(before):]
    assert len(denied) == len(attempts)  # the test clock moves 1 minute per reading, so none is collapsed
    # QA fix C1: the actor is never a name claimed in the request body
    assert all(d["action"] == "access_denied" and d["actor"] == "unauthenticated request" for d in denied)
    assert denied[0]["payload"]["target_seq"] == 3 and denied[0]["payload"]["target_incident_id"] == inc.incident_id
    status, led = call(path + "/ledger")
    assert status == 200 and led["verify"]["ok"] and led["entries"][2] == {**before[2], "detail": led["entries"][2]["detail"]}


def test_r2_2_ledger_route_returns_entries_and_verification(http_store):
    st, base = http_store
    inc = his01(st)
    status, body = call(f"{base}/api/incidents/{inc.incident_id}/ledger")
    assert status == 200
    assert body["assurance"] == "tamper-evident, not tamper-proof"
    assert [e["seq"] for e in body["entries"]] == list(range(1, 11))  # 10: O-4 tier_assigned, 3 single-alert reviews (W10d-01)
    assert body["verify"] == {"country": "JO", "ok": True, "entries": 10, "first_bad_seq": None, "reason": "",
                              "head_hash": st.ledger.entries("JO")[-1].hash,
                              "assurance": "tamper-evident, not tamper-proof"}
    assert call(f"{base}/api/incidents/INC-00000000/ledger")[0] == 404
    assert call(f"{base}/api/incidents/INC-00000000/ledger/1", "DELETE")[0] == 404


# --- R2.3 / QA-HIS-01: nothing is lost on resubmission -----------------------

def test_r2_3_qa_his_01_x1_y1_z1_w1_kept_in_ledger_and_briefing_with_actor_and_time(store):
    inc = his01(store)
    entries = store.ledger.entries(country="JO", incident_id=inc.incident_id)
    assert [e.action for e in entries] == ["system_recommended", "tier_assigned", "opened", "reviewed", "reviewed",
                                           "reviewed", "submitted", "returned", "submitted", "approved"]  # O-4; W10d-01
    sysrec, _tier, opened, reviewed, _r2, _r3, sub1, ret, sub2, appr = entries
    assert sysrec.payload["recommendation"] == "call_administrator"
    assert (sub1.actor, sub1.payload["recommendation"], sub1.payload["justification"], sub1.payload["overrides_system"]) \
        == ("Ana", "monitor", "X1", True)
    assert (ret.actor, ret.payload["comment"]) == ("Bob", "Y1")
    assert (sub2.actor, sub2.payload["recommendation"], sub2.payload["note"], sub2.payload["overrides_system"]) \
        == ("Ana", "call_administrator", "Z1", False)
    assert (appr.actor, appr.payload["comment"]) == ("Bob", "W1")
    assert all(e.at and e.actor for e in entries)

    text = store.incident_to_dict(store.get(inc.incident_id))["briefing_text"]
    history = text.split("Decision history (UTC, append-only ledger):\n", 1)[1].splitlines()
    stamp = r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d"
    for who, action, value in (("Ana", "submitted", "X1"), ("Bob", "returned", "Y1"),
                               ("Ana", "submitted", "Z1"), ("Bob", "approved", "W1")):
        assert any(re.match(rf"  #\d+\s+{stamp}  \[\w+\] {who} {action}: .*{value}", line) for line in history), value
    assert "[analyst] Ana submitted: MONITOR (overrides system) instead of CALL ADMINISTRATOR; justification: X1" in text
    assert "[approver] Bob returned: Y1" in text
    assert "[analyst] Ana submitted: CALL ADMINISTRATOR; note: Z1" in text
    assert "[approver] Bob approved: W1" in text
    assert history[-1] == "Chain verified (tamper-evident, not tamper-proof): JO chain, 10 entries."
    # current state shows the latest decision
    current = store.get(inc.incident_id)
    assert (current.status, current.recommendation, current.analyst_note, current.decision_comment) == \
        (Status.APPROVED, Recommendation.CALL_ADMINISTRATOR, "Z1", "W1")


# --- R2.4 / QA-HIS-04: system recommendation recorded and kept when it changes ---

def _sa_with_extra(extra):
    return shift_alerts() + extra


def test_r2_4_system_recommendation_recorded_with_rule_version_and_evidence(store):
    db01, db02 = gid(store, "JO", "jo-amm-db01"), gid(store, "JO", "jo-amm-db02")
    inc = store.open_incident([db01, db02], "Ana")
    e = store.ledger.entries("JO")[0]
    assert e.action == "system_recommended"
    p = e.payload
    assert p["recommendation"] == "call_administrator" and p["rule_id"] == "R1"
    assert p["rule_set_version"] == store.briefing.rule_set_version
    assert p["rule_set_version"].startswith("briefing-rules-v1+")
    assert list(p["evidence_alert_ids"]) == list(store.items[db01].group.alert_ids)  # the CRITICAL group
    assert sorted(p["alert_ids"]) == ["JO-1001", "JO-1002", "JO-1003", "JO-1004"]
    assert list(p["group_ids"]) == sorted([db01, db02])


def test_r2_4_qa_his_04_new_alert_changes_recommendation_while_pending_and_both_entries_kept(store):
    srv = gid(store, "SA", "sa-ruh-srv02")
    other = store.open_incident([gid(store, "SA", "sa-ruh-stor01")], "Ana")
    inc = store.open_incident([srv], "Ana")
    review_each(store, inc.incident_id, store.alert_ids(inc), "Ana")
    store.submit(inc.incident_id, "Ana", "monitor")
    assert store.get(inc.incident_id).system_recommendation is Recommendation.MONITOR
    new_alert = Alert(alert_id="SA-4006", timestamp=SHIFT_START + timedelta(minutes=5), country="SA",
                      resource_id="sa-ruh-srv02", source="infra-monitor", category=Category.SERVER,
                      severity=Severity.CRITICAL, title="High CPU usage", description="Synthetic shift alert")
    changed = store.update_briefing(build_briefing(group_alerts(_sa_with_extra([new_alert]))))
    assert changed == [inc.incident_id]  # the storage incident's recommendation did not change
    sysrecs = [e for e in store.ledger.entries("SA", inc.incident_id) if e.action == "system_recommended"]
    assert [e.payload["recommendation"] for e in sysrecs] == ["monitor", "call_administrator"]
    assert [e.payload["rule_id"] for e in sysrecs] == ["R3", "R1"]
    assert "SA-4006" in sysrecs[1].payload["evidence_alert_ids"] and "SA-4006" not in sysrecs[0].payload["alert_ids"]
    current = store.get(inc.incident_id)
    assert current.status is Status.PENDING_APPROVAL and "SA-4006" in store.alert_ids(current)
    # the approver sees the change
    text = store.incident_to_dict(current)["briefing_text"]
    assert "System recommendation: CALL ADMINISTRATOR" in text
    assert "the system recommendation changed from MONITOR to CALL ADMINISTRATOR after this was submitted" in text
    assert text.count("system_recommended:") == 2
    assert [e.action for e in store.ledger.entries("SA", other.incident_id)].count("system_recommended") == 1
    # recomputing with nothing new adds nothing
    n = len(store.ledger)
    assert store.update_briefing(store.briefing) == [] and len(store.ledger) == n


def test_r2_4_update_that_would_lose_evidence_is_refused(store):
    inc = store.open_incident([gid(store, "SA", "sa-ruh-stor01")], "Ana")
    alerts = [a for a in shift_alerts() if a.alert_id != "SA-4005"]
    n = len(store.ledger)
    with pytest.raises(WorkflowError, match="lose evidence"):
        store.update_briefing(build_briefing(group_alerts(alerts)))
    assert len(store.ledger) == n and store.alert_ids(store.get(inc.incident_id)) == ["SA-4005"]


# --- R2.5 / QA-HIS-03: verification; tamper-evident only -----------------------

def test_r2_5_chain_verifies(store):
    his01(store)
    v = store.ledger.verify("JO")
    assert v.ok and v.entries == 10 and v.first_bad_seq is None  # O-4 tier_assigned; 3 single-alert reviews
    entries = store.ledger.entries("JO")
    assert entries[0].prev_hash == GENESIS_HASH
    for a, b in zip(entries, entries[1:]):
        assert b.prev_hash == a.hash
    for e in entries:
        body = {k: v for k, v in e.to_dict().items() if k != "hash"}
        assert sha256_hex(canonical_json(body)) == e.hash


@pytest.mark.parametrize("seq", [1, 4, 7])
def test_r2_5_qa_his_03_one_changed_byte_fails_verification_at_that_seq(store, seq):
    inc = his01(store)
    chain = store.ledger._chains["JO"]  # reach into storage, as an attacker with database access would
    body, digest = chain[seq - 1]
    i = body.index('"actor":"') + len('"actor":"')
    chain[seq - 1] = (body[:i] + chr(ord(body[i]) ^ 1) + body[i + 1:], digest)
    v = store.ledger.verify("JO")
    assert not v.ok and v.first_bad_seq == seq and "hash does not match" in v.reason
    text = store.incident_to_dict(store.get(inc.incident_id))["briefing_text"]
    assert f"CHAIN VERIFICATION FAILED at seq {seq} (JO chain, tamper-evident check)" in text


def test_r2_5_removed_or_reordered_entry_fails_verification(store):
    his01(store)
    chain = store.ledger._chains["JO"]
    removed = list(chain)
    del chain[3]
    assert store.ledger.verify("JO").first_bad_seq == 4
    chain[:] = removed
    chain[2], chain[3] = chain[3], chain[2]
    assert store.ledger.verify("JO").first_bad_seq == 3


def test_r2_5_tamper_evident_not_tamper_proof_a_full_rewrite_is_not_detected(store):
    """Documents the limit: rewriting the whole chain and recomputing every hash passes.

    Detecting this needs the production controls (insert-only writer,
    independent copies, external anchoring of chain heads).
    """
    his01(store)
    original_head = store.ledger.verify("JO").head_hash
    chain = store.ledger._chains["JO"]
    prev, rewritten = GENESIS_HASH, []
    for body, _ in chain:
        d = json.loads(body)
        if d["action"] == "returned":
            d["payload"]["comment"] = "rewritten"
        d["prev_hash"] = prev
        b = canonical_json(d)
        prev = sha256_hex(b)
        rewritten.append((b, prev))
    chain[:] = rewritten
    v = store.ledger.verify("JO")
    assert v.ok  # undetected by the chain alone...
    assert v.head_hash != original_head  # ...but detectable against an externally anchored head


def test_r2_5_docstrings_say_tamper_evident_not_tamper_proof():
    import cmon.ledger
    import cmon.workflow
    for doc in (cmon.ledger.__doc__, cmon.workflow.__doc__, Ledger.verify.__doc__):
        assert "tamper-evident" in doc.replace("\n", " ").lower()
    assert "not tamper-proof" in cmon.ledger.__doc__.lower()


# --- R2.6 / QA-HIS-05: state rebuilt from the ledger equals UI and API -------

def _projection_view(st, inc):
    return {"incident_id": inc.incident_id, "country": inc.country, "group_ids": list(inc.group_ids),
            "status": inc.status.value, "created_by": inc.created_by, "created_at": inc.created_at.isoformat(),
            "reviewed_alert_ids": sorted(inc.reviewed_alert_ids),
            "system_recommendation": inc.system_recommendation.value,
            "recommendation": inc.recommendation.value if inc.recommendation else None,
            "justification": inc.justification, "analyst_note": inc.analyst_note,
            "submitted_by": inc.submitted_by, "decided_by": inc.decided_by,
            "decision_comment": inc.decision_comment}


def test_r2_6_qa_his_05_state_from_ledger_equals_api_and_ui_state(http_store):
    st, base = http_store
    a = his01(st)
    b = st.open_incident([gid(st, "SA", "sa-ruh-srv02")], "Ana")
    review_each(st, b.incident_id, ["SA-4001"], "Ana")
    state = call(base + "/api/state?country=JO")[1]
    api = {i["incident_id"]: i for i in state["incidents"]}
    for inc in (a, b):
        rebuilt = project_incident(st.ledger.entries(country=inc.country, incident_id=inc.incident_id))
        view = _projection_view(st, rebuilt)
        assert {k: api[inc.incident_id][k] for k in view} == view
        assert _projection_view(st, st.get(inc.incident_id)) == view
        assert api[inc.incident_id]["events"] == call(f"{base}/api/incidents/{inc.incident_id}/ledger")[1]["entries"]
    # The UI renders /api/state; its groups point at the same incidents.
    by_group = {g["group_id"]: g["incident_id"] for g in state["groups"]}
    assert by_group[gid(st, "SA", "sa-ruh-srv02")] == b.incident_id


def test_r2_6_store_rebuilt_from_an_existing_ledger_has_identical_state(store):
    his01(store)
    inc = store.open_incident([gid(store, "AE", "ae-dxb-sw01")], "Ana")
    review_each(store, inc.incident_id, store.alert_ids(inc), "Ana")
    rebuilt = IncidentStore(store.briefing, clock=Clock(), ledger=store.ledger)
    assert rebuilt.to_state() == store.to_state()


def test_r2_6_changing_a_returned_incident_object_does_not_change_api_state(store):
    inc = store.open_incident([gid(store, "SA", "sa-ruh-stor01")], "Ana")
    inc.status = Status.APPROVED  # a stray write to the projection object
    assert store.incident_to_dict(inc)["status"] == "draft"  # state comes from the ledger


# --- R10.4: one chain per country --------------------------------------------

def test_r10_4_one_chain_per_country_verified_without_other_countries(store):
    his01(store)
    sa = store.open_incident([gid(store, "SA", "sa-ruh-srv02")], "Ana")
    review_each(store, sa.incident_id, ["SA-4001"], "Ana")
    assert store.ledger.countries() == ["JO", "SA"]
    assert [e.seq for e in store.ledger.entries("JO")] == list(range(1, 11))  # O-4 tier_assigned; 3 single-alert reviews
    assert [e.seq for e in store.ledger.entries("SA")] == [1, 2, 3, 4]
    assert all(e.country == "SA" for e in store.ledger.entries("SA"))
    # JO verifies from JO data alone
    jo_only = Ledger()
    jo_only._chains["JO"] = list(store.ledger._chains["JO"])
    assert jo_only.verify("JO") == store.ledger.verify("JO")
    # tampering SA leaves JO verified
    body, digest = store.ledger._chains["SA"][0]
    store.ledger._chains["SA"][0] = (body.replace("system", "systen", 1), digest)
    assert store.ledger.verify("JO").ok and store.ledger.verify("SA").first_bad_seq == 1


# --- determinism and browser parity ------------------------------------------

def test_same_actions_and_clock_give_identical_hashes():
    s1 = IncidentStore(build_briefing(group_alerts(shift_alerts())), clock=Clock())
    s2 = IncidentStore(build_briefing(group_alerts(list(reversed(shift_alerts())))), clock=Clock())
    his01(s1)
    his01(s2)
    assert [e.hash for e in s1.ledger.entries("JO")] == [e.hash for e in s2.ledger.entries("JO")]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_browser_canonical_json_and_sha256_match_python(tmp_path):
    html = INDEX_HTML.read_text(encoding="utf-8")
    js = html[html.index("// ---- Decision ledger"):html.index("const ACTOR_ROLES")]
    samples = [
        {"seq": 1, "at": "2026-01-15T08:16:00+00:00", "payload": {"b": [1, True, None], "a": "x"}},
        {"text": "caf\u00e9 \u2028 \u0645\u0631\u062d\u0628\u0627 \U0001F600 tab\t nl\n quote\" back\\ del\x7f ctrl\x01 /"},
        {"empty": "", "list": [], "obj": {}, "n": -42},
        {"long": "y" * 200},
    ]
    script = tmp_path / "parity.js"
    script.write_text("const cmp = (a, b) => a < b ? -1 : a > b ? 1 : 0;\n" + js
                      + "\nconst xs = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
                      + "process.stdout.write(JSON.stringify(xs.map(x => [canon(x), sha256hex(canon(x))])));\n",
                      encoding="utf-8")
    out = subprocess.run(["node", str(script)], input=json.dumps(samples), capture_output=True, text=True,
                         check=True, timeout=30).stdout
    for sample, (canon, digest) in zip(samples, json.loads(out)):
        assert canon == canonical_json(sample)
        assert digest == sha256_hex(canonical_json(sample))


def test_app_has_no_route_that_mutates_the_ledger():
    st = IncidentStore(build_briefing(group_alerts(shift_alerts())), clock=Clock())
    inc = his01(st)
    app = App(st, "shift", "JO")  # ledger routes need a country-scoped server (R10.11)
    before = [e.to_dict() for e in st.ledger.entries("JO")]
    for method in ("PUT", "PATCH", "DELETE"):
        assert app.handle(method, f"/api/incidents/{inc.incident_id}/ledger/3", {})[0] == 405
    assert [e.to_dict() for e in st.ledger.entries("JO")][:len(before)] == before
