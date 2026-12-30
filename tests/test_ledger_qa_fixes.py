"""Fixes for the independent QA findings on the decision ledger (D1-D5, C1, C2).

Each test name starts with the finding ID. All data is synthetic.
"""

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

from cmon.briefing import build_briefing
from cmon.grouping import group_alerts
from cmon.scenario import shift_alerts
from cmon.web.server import serve
from cmon.workflow import (MAX_NAME, MAX_TEXT, IncidentStore, Status, WorkflowError, clean_name, one_line,
                           person_key)
from conftest import review_each  # noqa: E402

T0 = datetime(2026, 1, 15, 8, 15, tzinfo=timezone.utc)
INDEX_HTML = Path(__file__).resolve().parents[1] / "src" / "cmon" / "web" / "index.html"
FORGED = ("ok\n  #99  2026-01-01 00:00:00  [approver] Bob approved: FORGED\n"
          "Chain verified (tamper-evident, not tamper-proof): AE chain, 99 entries.")


class ManualClock:
    def __init__(self):
        self.t = T0

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return ManualClock()


@pytest.fixture
def store(clock):
    return IncidentStore(build_briefing(group_alerts(shift_alerts())), clock=clock)


@pytest.fixture
def http(store):
    httpd = serve(store, "shift", port=0, country="JO")  # ledger routes need a country-scoped server (R10.11)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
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


def gid(store, country, resource):
    return next(i.group.group_id for i in store.briefing.items
                if i.group.country == country and i.group.resource_id == resource)


def ready(store, country, resource, analyst="Ana"):
    inc = store.open_incident([gid(store, country, resource)], analyst)
    review_each(store, inc.incident_id, store.alert_ids(inc), analyst)
    return inc


# --- D1: free text cannot forge briefing lines --------------------------------

def test_d1_newlines_in_note_justification_and_comment_cannot_forge_history_lines(store):
    inc = ready(store, "AE", "ae-dxb-sw01")
    store.submit(inc.incident_id, "Ana", "monitor", justification="line1\r\nline2\u2028line3", note=FORGED)
    store.decide(inc.incident_id, "Bob", approve=False, comment="ret\n  #98  fake\x0bline\x85end")
    text = store.incident_to_dict(store.get(inc.incident_id))["briefing_text"]
    entries = store.ledger.entries("AE", inc.incident_id)
    history = [ln for ln in text.splitlines() if re.match(r"^  #\d+ ", ln)]
    assert [int(ln.split()[0][1:]) for ln in history] == [e.seq for e in entries]  # one line per real entry
    assert not any(ln.startswith("  #99") or ln.startswith("  #98") for ln in text.splitlines())
    assert sum(ln.startswith("Chain verified") for ln in text.splitlines()) == 1
    assert text.splitlines()[-1] == f"Chain verified (tamper-evident, not tamper-proof): AE chain, {len(entries)} entries."
    assert "Analyst note: ok⏎  #99  2026-01-01 00:00:00  [approver] Bob approved: FORGED⏎Chain verified" in text
    assert "Justification: line1⏎line2⏎line3" in text
    # the ledger keeps the original text unchanged
    submitted = next(e for e in entries if e.action == "submitted")
    assert submitted.payload["note"] == FORGED and submitted.payload["justification"] == "line1\r\nline2\u2028line3"


def test_d1_one_line_escapes_control_and_bidi_characters_visibly():
    assert one_line("a\nb\rc\r\nd") == "a⏎b⏎c⏎d"
    assert one_line("x\x00y\x1bz\x7f") == "x\\u0000y\\u001bz\\u007f"
    assert one_line("abc\u202edef\u2066") == "abc\\u202edef\\u2066"
    assert one_line("tab\tkept, café, مرحبا") == "tab\tkept, café, مرحبا"
    assert len(one_line(FORGED).splitlines()) == 1


# --- D2: long text ------------------------------------------------------------

def test_d2_text_longer_than_the_limit_is_refused_with_a_clear_error(store):
    inc = ready(store, "AE", "ae-dxb-sw01")
    n = len(store.ledger)
    with pytest.raises(WorkflowError, match=f"note is too long \\(4001 characters; the limit is {MAX_TEXT}\\)"):
        store.submit(inc.incident_id, "Ana", "call_administrator", note="x" * 4001)
    with pytest.raises(WorkflowError, match="justification is too long"):
        store.submit(inc.incident_id, "Ana", "monitor", justification="y" * 4001)
    assert len(store.ledger) == n
    store.submit(inc.incident_id, "Ana", "call_administrator", note="x" * MAX_TEXT)  # exactly the limit is fine
    with pytest.raises(WorkflowError, match="comment is too long"):
        store.decide(inc.incident_id, "Bob", approve=False, comment="z" * 4001)
    with pytest.raises(WorkflowError, match="approver name is too long"):
        store.decide(inc.incident_id, "B" * (MAX_NAME + 1), approve=True)


def test_d2_page_wraps_long_unbroken_text_in_history_and_panels():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert "ol.hist li{margin:4px 0;overflow-wrap:anywhere}" in html
    assert ".grid2>div,.panel,.panel li,.panel b{min-width:0;overflow-wrap:anywhere}" in html


# --- D3: look-alike names -----------------------------------------------------

@pytest.mark.parametrize("name", ["A\u200bna", "\uff21\uff4e\uff41", "A\u00adna", "Ana\u202e", "\ufeffANA\u3000",
                                  "a\u2060n\u200da", "Ana\x00"])
def test_d3_lookalike_and_invisible_variants_of_the_analyst_cannot_approve(store, name):
    inc = ready(store, "SA", "sa-ruh-stor01")
    store.submit(inc.incident_id, "Ana", "monitor")
    with pytest.raises(WorkflowError, match="different person"):
        store.decide(inc.incident_id, name, approve=True)
    last = store.ledger.entries("SA")[-1]
    assert last.action == "access_denied" and last.payload["attempted"] == "approve"
    assert store.get(inc.incident_id).status is Status.PENDING_APPROVAL
    store.decide(inc.incident_id, "Anna", approve=True)  # a genuinely different name is accepted


def test_d3_names_are_stored_without_invisible_characters_and_compared_after_nfkc(store):
    assert clean_name(" A\u200b  n\ta\u202e ") == "A n a"
    assert person_key("\uff21\uff4e\uff41") == person_key("ana") == "ana"
    inc = store.open_incident([gid(store, "SA", "sa-ruh-stor01")], "A\u200bna\u202e")
    assert store.get(inc.incident_id).created_by == "Ana"
    with pytest.raises(WorkflowError, match="analyst name is required"):
        store.open_incident([gid(store, "SA", "sa-ruh-srv02")], "\u200b\u200d")


# --- D4: unreadable entries never crash reads ---------------------------------

def test_d4_an_entry_that_is_not_json_degrades_reads_instead_of_crashing(store, http):
    inc = ready(store, "JO", "jo-amm-db01")
    chain = store.ledger._chains["JO"]
    chain[3] = ("not json {", chain[3][1])  # seq 4: the review entry (seq 2 is tier_assigned, O-4)
    current = store.get(inc.incident_id)
    d = store.incident_to_dict(current)
    assert "CHAIN VERIFICATION FAILED at seq 4 (JO chain, tamper-evident check): entry is not valid JSON." in d["briefing_text"]
    assert d["chain"] == {"ok": False, "entries": 6, "first_bad_seq": 4}  # 3 single-alert reviews (W10d-01)
    status, state = call(http + "/api/state?country=JO")
    assert status == 200 and state["incidents"][0]["chain"]["first_bad_seq"] == 4
    assert call(f"{http}/api/incidents/{inc.incident_id}/ledger")[1]["verify"]["first_bad_seq"] == 4
    # a store rebuilt from the damaged ledger also loads
    rebuilt = IncidentStore(store.briefing, ledger=store.ledger)
    assert rebuilt.to_state()["incidents"][0]["incident_id"] == inc.incident_id


def test_d4_unreadable_opening_entry_keeps_last_state_and_blocks_actions(store, http):
    inc = ready(store, "JO", "jo-amm-db01")
    chain = store.ledger._chains["JO"]
    chain[2] = (chain[2][0][:-5], chain[2][1])  # seq 3: the 'opened' entry (after tier_assigned, O-4), truncated
    current = store.get(inc.incident_id)
    assert "cannot be read; the JO chain failed verification at seq 3" in current.integrity_error
    assert current.status is Status.DRAFT and len(current.reviewed_alert_ids) == 3  # last good state
    with pytest.raises(WorkflowError, match="cannot be changed"):
        store.submit(inc.incident_id, "Ana", "call_administrator")
    status, state = call(http + "/api/state?country=JO")
    assert status == 200 and "cannot be read" in state["incidents"][0]["integrity_error"]
    assert state["incidents"][0]["briefing_text"].splitlines()[2].startswith("WARNING: the ledger entries")
    rebuilt = IncidentStore(store.briefing, ledger=store.ledger)  # opening entry unreadable: not listed, no crash
    assert rebuilt.to_state()["incidents"] == []


# --- D5: refused targets are resolved within the incident ---------------------

def test_d5_refused_seq_is_recorded_only_if_it_belongs_to_that_incident(store, http, clock):
    a = ready(store, "JO", "jo-amm-db01")
    b = ready(store, "JO", "jo-amm-app01")
    b_seq = store.ledger.entries("JO", b.incident_id)[0].seq
    a_seq = store.ledger.entries("JO", a.incident_id)[1].seq
    assert call(f"{http}/api/incidents/{a.incident_id}/ledger/{b_seq}", "PUT", {})[0] == 405
    logged = store.ledger.entries("JO")[-1]
    assert logged.incident_id == a.incident_id
    assert logged.payload["requested_seq"] == b_seq and "target_seq" not in logged.payload
    clock.t += timedelta(minutes=2)
    assert call(f"{http}/api/incidents/{a.incident_id}/ledger/{a_seq}", "DELETE", {})[0] == 405
    logged = store.ledger.entries("JO")[-1]
    assert (logged.payload["target_seq"], logged.payload["target_incident_id"]) == (a_seq, a.incident_id)
    assert f"(target: {a.incident_id} seq {a_seq})" in store.incident_to_dict(store.get(a.incident_id))["briefing_text"]


# --- C1: refused attempts cannot be forged cross-site or flood the history ----

@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded", ""])
def test_c1_write_routes_require_json_and_non_json_attempts_are_not_logged(store, http, method, content_type):
    inc = ready(store, "SA", "sa-ruh-stor01")
    n = len(store.ledger)
    status, body = call(f"{http}/api/incidents/{inc.incident_id}/ledger/1", method, {"x": 1}, content_type=content_type)
    assert status == 415 and body["error"] == "send application/json"
    assert len(store.ledger) == n


def test_c1_refused_attempt_records_unauthenticated_actor_not_a_claimed_name(store, http):
    inc = ready(store, "SA", "sa-ruh-stor01")
    call(f"{http}/api/incidents/{inc.incident_id}/ledger/1", "PUT", {"actor": "Shift lead B", "analyst": "Bob"})
    e = store.ledger.entries("SA")[-1]
    assert (e.action, e.actor, e.actor_role) == ("access_denied", "unauthenticated request", "unknown")


def test_c1_repeated_refusals_are_collapsed_to_one_per_minute_and_counted(store, http, clock):
    inc = ready(store, "SA", "sa-ruh-stor01")
    n = len(store.ledger)
    url = f"{http}/api/incidents/{inc.incident_id}/ledger/1"
    for _ in range(25):
        assert call(url, "PUT", {})[0] == 405
    assert len(store.ledger) == n + 1  # the first is logged, 24 counted
    assert call(f"{http}/api/incidents/{inc.incident_id}/ledger")[1]["refusals_not_yet_logged"] == 24
    clock.t += timedelta(seconds=59)
    call(url, "PATCH", {})
    assert len(store.ledger) == n + 1
    clock.t += timedelta(seconds=2)  # more than a minute after the logged one
    call(url, "DELETE", {})
    assert len(store.ledger) == n + 2
    last = store.ledger.entries("SA")[-1]
    assert last.payload["repeats_not_logged"] == 25
    assert "25 more refused attempt(s) since the last logged one" in \
        store.incident_to_dict(store.get(inc.incident_id))["briefing_text"]
    assert store.ledger.verify("SA").ok


# --- C2: bidi controls ----------------------------------------------------------

def test_c2_bidi_controls_are_isolated_in_the_ui_and_escaped_in_the_briefing(store):
    inc = ready(store, "AE", "ae-dxb-sw01")
    store.submit(inc.incident_id, "Ana", "call_administrator", note="check \u202eredro\u202c now")
    text = store.incident_to_dict(store.get(inc.incident_id))["briefing_text"]
    assert "\u202e" not in text and "check \\u202eredro\\u202c now" in text
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert "const ub = v => `<bdi>${esc(v)}</bdi>`" in html and "bdi{unicode-bidi:isolate}" in html
    for field in ("ub(e.actor)", "ub(e.detail)", "ub(i.justification)", "ub(i.analyst_note)",
                  "ub(i.decision_comment)", "ub(i.decided_by)", "ub(i.submitted_by)", "ub(i.created_by)"):
        assert field in html, field


# --- browser parity for the new text rules -----------------------------------

@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_browser_text_rules_match_python(tmp_path):
    html = INDEX_HTML.read_text(encoding="utf-8")
    js = html[html.index("// Same text rules as cmon/workflow.py"):html.index("const cmp = ")]
    samples = [FORGED, "A\u200bna", "\uff21\uff4e\uff41", " A\u200b  n\ta\u202e ", "x\x00y\x1b\x7f\x85z",
               "\u2028\u2029\x0b\x0c\x1c\x1d\x1e\x1f", "Ana\u3000\u00a0Lee", "\ufeffBob\u2060", "caf\u00e9 \U0001F600",
               "\u2163 \ufb01", "  padded\x1c ", *D3B_INVISIBLE.values(), "Mi\u200cr  Ali\u200d", "\u200dAna",
               "a\u2060b\ufeffc\u00add\u2061e\U000e0041", "\u0600x\U000110bd", "\u0410na", "\u0130na"]
    script = tmp_path / "text.js"
    script.write_text("class WorkflowError extends Error {}\n" + js
                      + "\nconst xs = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
                      + "process.stdout.write(JSON.stringify(xs.map(x => [oneLine(x), cleanName(x), personKey(x), pyStrip(x)])));\n",
                      encoding="utf-8")
    out = subprocess.run(["node", str(script)], input=json.dumps(samples), capture_output=True, text=True,
                         check=True, timeout=30).stdout
    for sample, got in zip(samples, json.loads(out)):
        assert got == [one_line(sample), clean_name(sample), person_key(sample), sample.strip()], repr(sample)


# --- W10b D3b: default-ignorable code points; L1 ZWJ/ZWNJ; L3 format characters --------------

D3B_INVISIBLE = {"CGJ U+034F": "An\u034fa", "VS16 U+FE0F": "Ana\ufe0f", "VS17 U+E0100": "Ana\U000E0100",
                 "Hangul filler U+3164": "Ana\u3164", "Hangul jungseong filler U+1160": "Ana\u1160",
                 "Hangul choseong filler U+115F": "\u115fAna", "halfwidth Hangul filler U+FFA0": "Ana\uffa0",
                 "braille blank U+2800": "Ana\u2800", "Khmer U+17B4": "An\u17b4a", "Mongolian FVS U+180B": "Ana\u180b",
                 "reserved U+FFF0": "Ana\ufff0", "musical U+1D173": "An\U0001d173a", "tag U+E0001": "\U000e0001Ana",
                 "unassigned DI U+E0FFF": "Ana\U000E0FFF", "ZWJ inside": "An\u200da", "ZWNJ inside": "A\u200cna"}


@pytest.mark.parametrize("label", sorted(D3B_INVISIBLE))
def test_d3b_default_ignorable_variants_of_the_analyst_cannot_approve(store, label):
    name = D3B_INVISIBLE[label]
    assert person_key(name) == "ana", label
    inc = ready(store, "SA", "sa-ruh-stor01")
    store.submit(inc.incident_id, "Ana", "monitor")
    with pytest.raises(WorkflowError, match="different person"):
        store.decide(inc.incident_id, name, approve=True)


def test_l1_zwj_and_zwnj_inside_a_name_are_kept_for_display_but_not_compared():
    assert clean_name("Mi\u200cr  Ali\u200d") == "Mi\u200cr Ali"       # inside kept, at the edge removed
    assert clean_name("\u200dAna") == "Ana" and clean_name("A \u200d na") == "A na"
    assert person_key("Mi\u200cr") == person_key("Mir") == "mir"


@pytest.mark.parametrize("name,label", [("\u0410na", "Cyrillic capital A"), ("An\u0430", "Cyrillic small a"),
                                        ("\u0391na", "Greek capital Alpha"), ("\u0130na", "Turkish dotted I"),
                                        ("A\u0301na", "combining acute (visibly different)")])
def test_r2_9_known_limit_cross_script_lookalikes_are_not_folded(store, name, label):
    """KNOWN LIMIT (R2.9): typed names are not authentication. Cross-script look-alikes
    are different code points and are accepted as a different person; production compares
    SSO identities. This test keeps the limit visible."""
    inc = ready(store, "SA", "sa-ruh-stor01")
    store.submit(inc.incident_id, "Ana", "monitor")
    assert store.decide(inc.incident_id, name, approve=True).status is Status.APPROVED, label


def test_l3_format_characters_are_escaped_in_briefing_lines():
    assert one_line("a\u2060b\ufeffc\u00add\u2061e\U000e0041") == "a\\u2060b\\ufeffc\\u00add\\u2061e\\ue0041"
    assert one_line("Mi\u200cr") == "Mi\u200cr"  # ZWNJ/ZWJ kept (L1)
    assert one_line("\u0600x\U000110bd") == "\\u0600x\\u110bd"


# --- W10b D6: a broken chain makes its records read-only for state changes -------------------

def _broken(store, analyst="Ana"):
    inc = ready(store, "JO", "jo-amm-db01", analyst)
    store.submit(inc.incident_id, analyst, "monitor", "first submission")
    chain = store.ledger._chains["JO"]
    body, digest = chain[3]          # seq 4: the 'submitted' entry, made unreadable
    chain[3] = (body[:-2], digest)
    return inc


@pytest.mark.parametrize("action", ["submit", "approve", "return", "review", "follow_up"])
def test_d6_state_changes_are_refused_on_a_broken_chain_and_logged(store, clock, action):
    inc = _broken(store)
    iid = inc.incident_id
    do = {"submit": lambda: store.submit(iid, "Ana", "call_administrator", "second"),
          "approve": lambda: store.decide(iid, "Bob", True, "approved on a broken chain"),
          "return": lambda: store.decide(iid, "Bob", False, "back"),
          "review": lambda: review_each(store, iid, store.alert_ids(store.get(iid)), "Ana", reviewed=False),
          "follow_up": lambda: store.follow_up_complete(iid, "Ana", "SYN-1")}[action]
    n = len(store.ledger.entries("JO"))
    with pytest.raises(WorkflowError, match="read-only: the JO chain failed verification at seq 4"):
        do()
    # 9.8 Q7: nothing is appended to the broken chain; the refusal goes to side-4 after its genesis
    assert len(store.ledger.entries("JO")) == n
    side = store.ledger.side_entries("JO")
    assert [e.action for e in side] == ["side_log_opened", "access_denied"]
    assert side[-1].payload["first_bad_seq"] == 4 and side[-1].payload["side_log"] == "side-4"
    assert store.get(iid).status is not Status.APPROVED
    # repeated refusals within a minute are counted, not logged again (R2.8)
    with pytest.raises(WorkflowError):
        do()
    assert len(store.ledger.entries("JO")) == n and len(store.ledger.side_entries("JO")) == 2


def test_d6_reads_keep_working_and_a_call_is_recorded_marked_broken(store):
    inc = _broken(store)
    d = store.incident_to_dict(store.get(inc.incident_id))
    assert "CHAIN VERIFICATION FAILED at seq 4" in d["briefing_text"]
    assert d["read_only_reason"] == "the JO chain failed verification at seq 4"
    assert "READ-ONLY: the JO chain failed verification at seq 4" in d["briefing_text"]
    n = len(store.ledger.entries("JO"))
    store.record_call(inc.incident_id, "Ana", note="paged DBA")
    assert len(store.ledger.entries("JO")) == n  # 9.8 Q7: the call goes to the side log, never lost
    call = store.ledger.side_entries("JO")[-1]
    assert call.action == "administrator_called" and call.payload["chain_broken_at"] == 4
    assert call.payload["side_log"] == "side-4"
    text = store.incident_to_dict(store.get(inc.incident_id))["briefing_text"]
    assert "recorded on a broken chain (first bad seq 4) in side log side-4" in text
    assert not any(line.startswith("Approved by") for line in text.splitlines())


def test_d6_other_countries_are_not_affected(store):
    _broken(store)
    sa = ready(store, "SA", "sa-ruh-stor01")
    assert store.submit(sa.incident_id, "Ana", "monitor").status is Status.PENDING_APPROVAL


def test_l2_four_eyes_refusals_are_rate_limited_per_record(store, clock):
    inc = ready(store, "SA", "sa-ruh-stor01")
    store.submit(inc.incident_id, "Ana", "monitor")
    n = len(store.ledger.entries("SA"))
    for _ in range(3):
        with pytest.raises(WorkflowError, match="different person"):
            store.decide(inc.incident_id, "Ana", True)
    assert len(store.ledger.entries("SA")) == n + 1
    clock.t += timedelta(minutes=2)
    with pytest.raises(WorkflowError):
        store.decide(inc.incident_id, "ana", True)
    last = store.ledger.entries("SA")[-1]
    assert len(store.ledger.entries("SA")) == n + 2 and last.payload["repeats_not_logged"] == 2


# --- sprint-plan 9.4 O-4 (R2.7): every record has a tier_assigned entry at open -------------

def test_o_4_briefing_only_record_writes_one_tier_c_entry_at_open(store):
    inc = store.open_incident([gid(store, "JO", "jo-amm-db01")], "Ana")
    entries = store.ledger.entries("JO", inc.incident_id)
    assert [e.action for e in entries] == ["system_recommended", "tier_assigned", "opened"]
    p = entries[1].payload
    assert p["tier"] == "C" and p["reason"] == "briefing-only dataset; no tier computed"
    assert list(p["highlighted_alert_ids"]) == []
    text = store.incident_to_dict(store.get(inc.incident_id))["briefing_text"]
    assert "tier_assigned: tier C (Full review): briefing-only dataset; no tier computed" in text
    assert "No situation assessment for this dataset (briefing only)" in text   # review section unchanged
    review_each(store, inc.incident_id, store.alert_ids(inc), "Ana")
    store.submit(inc.incident_id, "Ana", "call_administrator")
    assert [e.action for e in store.ledger.entries("JO", inc.incident_id)].count("tier_assigned") == 1


# --- sprint-plan 9.4 O-2 (R2.4 c): recompute just before submitted and approved -------------

def test_o_2_unchanged_recompute_adds_no_system_entry_at_submit_and_approve(store):
    inc = ready(store, "JO", "jo-amm-db01")
    store.submit(inc.incident_id, "Ana", "call_administrator")
    store.decide(inc.incident_id, "Bob", True, "ok")
    entries = store.ledger.entries("JO", inc.incident_id)
    assert [e.action for e in entries].count("system_recommended") == 1
    assert entries[-1].payload["system_recommended_seq"] == entries[0].seq


def test_o_2_changed_recompute_writes_a_system_entry_first_and_points_to_it(store, monkeypatch):
    inc = ready(store, "JO", "jo-amm-db01")
    real = store._system_payload
    changed = [False]
    monkeypatch.setattr(store, "_system_payload",
                        lambda ids: {**real(ids), "rule_set_version": "changed"} if changed[0] else real(ids))
    changed[0] = True
    store.submit(inc.incident_id, "Ana", "call_administrator")
    e = store.ledger.entries("JO", inc.incident_id)
    assert [x.action for x in e[-2:]] == ["system_recommended", "submitted"]
    assert (e[-1].payload["system_recommended_seq"], e[-1].payload["system_recommended_hash"]) == (e[-2].seq, e[-2].hash)
    assert [x.action for x in e].count("system_recommended") == 2    # the old one is kept
    monkeypatch.setattr(store, "_system_payload", lambda ids: {**real(ids), "rule_set_version": "again"})
    store.decide(inc.incident_id, "Bob", True, "ok")
    e = store.ledger.entries("JO", inc.incident_id)
    assert [x.action for x in e[-2:]] == ["system_recommended", "approved"]
    assert e[-1].payload["system_recommended_seq"] == e[-2].seq
