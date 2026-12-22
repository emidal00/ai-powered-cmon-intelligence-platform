"""W10b3-01 (High): blank-rendering fillers used as a name separator count as a space (R2.9 W6f);
W10b2-04: opening on a broken chain is refused (R2.10), and a refusal names every reason (R2.8 W6e).
Lara's re-test cases (docs/next-phase/reviews/qa-w10b3-retest.md). Synthetic data only."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import cmon.web.server as srv
import cmon.workflow as wf
from cmon.web.server import load_alerts, make_store
from test_web import NODE, wf_render
from conftest import review_each  # noqa: E402

FILLER_SEPARATED = {"U+2800 braille blank": "Ana\u2800Lee", "U+3164 Hangul filler": "Ana\u3164Lee",
                    "U+FFA0 halfwidth filler": "Ana\uffa0Lee", "U+1160 jungseong filler": "Ana\u1160Lee",
                    "U+115F choseong filler": "Ana\u115fLee", "two U+2800": "Ana\u2800\u2800Lee",
                    "U+3164 and NBSP": "Ana\u3164\u00a0Lee"}


@pytest.mark.parametrize("label", sorted(FILLER_SEPARATED))
def test_w10b3_01_r2_9_filler_as_separator_is_the_same_person(label):
    name = FILLER_SEPARATED[label]
    assert wf.person_key(name) == "ana lee" and wf.same_person(name, "Ana Lee"), label


def test_w10b3_01_r2_9_known_limit_and_blank_only_names_unchanged():
    assert wf.person_key("AnaLee") == "analee" and not wf.same_person("AnaLee", "Ana Lee")
    assert wf.person_key("Ana Lee\u200b") == "ana lee"  # zero-width format characters still removed
    for blank in ("\u3164", "\u2800\u2800", "\u115f", " \u3164 ", "\u3164\u00a0\u2800", "\u1160\uffa0"):
        assert wf.person_key(blank) == "", repr(blank)


def _pending_shift(clock=None):
    store = make_store(load_alerts("shift"), clock=clock) if clock else make_store(load_alerts("shift"))
    g = next(i.group.group_id for i in store.briefing.items if i.group.country == "JO")
    inc = store.open_incident([g], "Ana Lee")
    review_each(store, inc.incident_id, store.alert_ids(inc), "Ana Lee")
    store.submit(inc.incident_id, "Ana Lee", store.system_recommendation(inc).value)
    return store, inc.incident_id


@pytest.mark.parametrize("label", sorted(FILLER_SEPARATED))
def test_w10b3_01_store_refuses_self_approval_with_a_filler_separator(label):
    store, iid = _pending_shift()
    with pytest.raises(wf.WorkflowError, match="different person"):
        store.decide(iid, FILLER_SEPARATED[label], True, "self")
    assert store.get(iid).status is wf.Status.PENDING_APPROVAL
    denied = [e for e in store.ledger.entries("JO", iid) if e.action == "access_denied"]
    assert denied and "different person" in denied[-1].payload["reason"]


def test_w10b3_01_http_refuses_self_approval_with_a_filler_separator():
    store, iid = _pending_shift()
    app = srv.App(store, "shift", None, {})
    with pytest.raises(wf.WorkflowError, match="different person"):
        app.handle("POST", f"/api/incidents/{iid}/decision", {"approver": "Ana\u2800Lee", "approve": True,
                                                               "comment": "ok"})
    assert app.handle("POST", f"/api/incidents/{iid}/decision", {"approver": "Bo Chen", "approve": True,
                                                                  "comment": "ok"})[0] == 200


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_w10b3_01_browser_person_key_matches_python(tmp_path):
    html = Path(srv.__file__).with_name("index.html").read_text(encoding="utf-8")
    js = html[html.index("// Same text rules as cmon/workflow.py"):html.index("const cmp = ")]
    samples = [*FILLER_SEPARATED.values(), "AnaLee", "\u3164", "\u2800\u2800", " \u3164 ", "Ana Lee\u200b",
               "\uff21\uff4e\uff41\u3164\uff2c\uff45\uff45"]
    script = tmp_path / "k.js"
    script.write_text("class WorkflowError extends Error {}\n" + js
                      + "\nconst xs = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
                      + "process.stdout.write(JSON.stringify(xs.map(x => personKey(x))));\n", encoding="utf-8")
    out = subprocess.run([NODE, str(script)], input=json.dumps(samples), capture_output=True, text=True,
                         check=True, timeout=30).stdout
    assert json.loads(out) == [wf.person_key(s) for s in samples]


# --- W10b2-04: R2.10 open on a broken chain; R2.8 W6e one refusal, every reason ------------------


def _break(store, country="JO", index=0):
    body, h = store.ledger._chains[country][index]
    store.ledger._chains[country][index] = (body.replace('"system"', '"systen"', 1), h)
    return store.ledger.verify(country).first_bad_seq


def test_w10b2_04_r2_10_open_on_a_broken_chain_is_refused_naming_the_seq():
    store, iid = _pending_shift()
    seq = _break(store)
    other = next(i.group.group_id for i in store.briefing.items
                 if i.group.country == "JO" and not store.incident_for_group(i.group.group_id))
    n = len(store.ledger._chains["JO"])
    with pytest.raises(wf.WorkflowError, match=f"cannot open a new record: the JO chain failed verification at "
                                               f"seq {seq}"):
        store.open_incident([other], "Bo Chen")
    assert len(store.ledger._chains["JO"]) == n  # 9.8 Q7: nothing appended to the broken chain
    new = [e.to_dict() for e in store.ledger.side_entries("JO")]
    assert [e["action"] for e in new] == ["side_log_opened", "access_denied"]  # no opened entry, one refusal
    new = new[1:]
    assert new[0]["incident_id"] == "open-attempt" and new[0]["payload"]["first_bad_seq"] == seq
    assert list(new[0]["payload"]["group_ids"]) == [other]
    assert wf.incident_id_for((other,)) not in store.incidents
    xa_ok = [c for c in store.ledger._chains if c != "JO"]  # other countries unaffected (R10.4)
    if xa_ok:
        c = xa_ok[0]
        g = next(i.group.group_id for i in store.briefing.items if i.group.country == c)
        assert store.open_incident([g], "Bo Chen").status is wf.Status.DRAFT


def test_w10b2_04_r2_10_open_from_situation_on_a_broken_chain_is_refused():
    rep = srv.load_mobile("T1")
    store = srv.make_country_store(rep, "XA")
    a = rep["XA"].assessments
    s1, s2 = a[0].situation, a[1].situation
    store.open_from_situation(s1.situation_key, list(s1.group_ids), "Ana Lee")
    seq = _break(store, "XA")
    with pytest.raises(wf.WorkflowError, match=f"seq {seq}"):
        store.open_from_situation(s2.situation_key, list(s2.group_ids), "Bo Chen")
    last = store.ledger.side_entries("XA")[-1].to_dict()
    assert last["action"] == "access_denied" and last["payload"]["situation_key"] == s2.situation_key


def test_w10b2_04_r2_8_self_approval_on_a_broken_chain_names_both_reasons_in_one_entry():
    store, iid = _pending_shift()
    seq = _break(store)
    n = len(store.ledger._chains["JO"])
    with pytest.raises(wf.WorkflowError) as e:
        store.decide(iid, "Ana\u2800Lee", True, "self")
    assert "different person" in str(e.value) and f"failed verification at seq {seq}" in str(e.value)
    assert len(store.ledger._chains["JO"]) == n
    new = [e.to_dict() for e in store.ledger.side_entries("JO")][1:]
    assert len(new) == 1 and new[0]["action"] == "access_denied"
    p = new[0]["payload"]
    assert list(p["reasons"]) == ["four_eyes", "broken_chain"] and p["first_bad_seq"] == seq
    assert "different person" in p["reason"] and "read-only" in p["reason"]
    with pytest.raises(wf.WorkflowError, match="read-only"):  # an independent approver: chain reason only
        store.decide(iid, "Bo Chen", True, "")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_w10b3_js_mirror_matches_python_on_filler_names_and_broken_chain_open(tmp_path):
    now = [datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc)]
    store = make_store(load_alerts("shift"), clock=lambda: now[0])
    state = store.to_state()
    gs = [i.group.group_id for i in store.briefing.items if i.group.country == "JO"][:2]
    iid = wf.incident_id_for((gs[0],))
    alerts = list(store.items[gs[0]].group.alert_ids)
    rec = store.items[gs[0]].recommendation.value
    sub = {"analyst": "Ana Lee", "recommendation": rec, "justification": "", "note": ""}
    ops = [
        (lambda: store.open_incident([gs[0]], "Ana Lee"), ["open", [gs[0]], "Ana Lee"]),
        (lambda: review_each(store, iid, alerts, "Ana Lee"), ["__reviewEach", iid, alerts, "Ana Lee"]),
        (lambda: store.submit(iid, "Ana Lee", rec), ["submit", iid, sub]),
        (lambda: store.decide(iid, "Ana\u2800Lee", True, "ok"),
         ["decide", iid, {"approver": "Ana\u2800Lee", "approve": True, "comment": "ok"}]),
        ("advance", ["__advance", 120]),
        ("damage", ["__damage", "JO", 3, 2]),
        (lambda: store.decide(iid, "Ana\u3164Lee", True, "ok"),
         ["decide", iid, {"approver": "Ana\u3164Lee", "approve": True, "comment": "ok"}]),
        (lambda: store.open_incident([gs[1]], "Bo Chen"), ["open", [gs[1]], "Bo Chen"]),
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
    assert [r[:5] for r in results] == ["ok", "ok", "ok", "error", "ok", "ok", "error", "error"]
    assert "cannot open a new record" in results[-1] and "read-only" in results[-2]
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps({"state": state, "now": "2026-01-15T10:00:00+00:00", "ops": [js for _, js in ops]}))
    html = Path(srv.__file__).with_name("index.html")
    out = subprocess.run([NODE, str(Path(__file__).parent / "e2e" / "mirror_parity.js"), str(html), str(inp)],
                         capture_output=True, text=True, timeout=60, check=True)
    js = json.loads(out.stdout)
    assert js["results"] == results
    assert js["chains"] == {c: [list(x) for x in chain] for c, chain in store.ledger._chains.items()}
    assert js["sides"] == {c: {k: [list(x) for x in rows] for k, rows in logs.items()}
                           for c, logs in store.ledger._side.items()}  # 9.8 Q7 side logs match too
    assert js["sides"]["JO"]["side-4"]  # the refusals after the damage are in the side log
    assert js["briefings"][iid] == wf_render(store, iid)
