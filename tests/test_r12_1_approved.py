"""R12.1 as corrected by Abd (ba-w6-notes 10.3): R12 rules add only follow_up_required to an APPROVED
record, but the record still accepts a call (R3.12, R12.30), the external follow-up reference (R3.16)
and refusal entries (R2.8). Approval-time evidence is kept by alert ID, and a rebuild from the ledger
gives the same answers (conditions 1-3). Synthetic data only."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

import cmon.workflow as wf
from cmon.ledger import LedgerImmutableError
from test_followup import APP, DB, Scenario, follow_ups, report_from, step1, step2


def _entries(st, iid):
    return [(e.seq, e.hash, e.action) for e in st.ledger.entries("XA", iid)]


def test_r12_1_approved_record_with_an_open_follow_up_still_accepts_call_reference_and_refusals(monkeypatch):
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    step2(sc)  # a follow-up opens; the approved record gains only follow_up_required
    st = sc.store
    (F,) = follow_ups(st)
    before = _entries(st, aid)
    assert before[-1][2] == "follow_up_required"
    st.record_call(aid, "analyst-q", datetime(2026, 3, 10, 11, 55, tzinfo=timezone.utc), "paged DBA")  # R3.12
    st.follow_up_complete(aid, "analyst-q", "SYN-CHG-1001")  # R3.16
    with pytest.raises(wf.WorkflowError, match="reserved system actor"):  # R2.8 (e)
        st.record_call(aid, "System")
    with pytest.raises(LedgerImmutableError):  # R2.8 (c)
        st.ledger.update_entry("XA", before[0][0], actor="Mallory", actor_role="analyst",
                               at=datetime(2026, 3, 10, 12, 6, tzinfo=timezone.utc), payload={})
    after = _entries(st, aid)
    assert after[:len(before)] == before  # earlier entries byte-identical (same seq and hash)
    assert [x[2] for x in after[len(before):]] == ["administrator_called", "follow_up_complete", "access_denied",
                                                     "access_denied"]
    A = st.get(aid)
    assert A.status is wf.Status.APPROVED and len(A.calls) == 1 and A.follow_up["external_ref"] == "SYN-CHG-1001"
    assert st.ledger.verify("XA").ok
    never = {"reviewed", "group_reviewed", "submitted", "returned", "approved", "review_needed", "follow_up_trigger"}
    assert not [x for x in after[len(before):] if x[2] in never]
    text = st.incident_to_dict(A)["briefing_text"]
    assert "Call already placed at 11:55 by analyst-q (paged DBA)" in text
    assert "CMON follow-up complete: SYN-CHG-1001 by analyst-q" in text


def test_r12_1_status_actions_on_an_approved_record_are_refused_and_add_nothing(monkeypatch):
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    st = sc.store
    before = _entries(st, aid)
    for act in (lambda: st.review(aid, ["XT-201"], "analyst-q", reviewed=False),
                lambda: st.submit(aid, "analyst-q", "monitor", "x"),
                lambda: st.decide(aid, "approver-z", True, "again")):
        with pytest.raises(wf.WorkflowError):
            act()
    assert _entries(st, aid) == before


def test_ba_10_3_condition_1_approval_time_evidence_is_kept_by_alert_id(monkeypatch):
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    st = sc.store
    ids = ["XT-201", "XT-202", "XT-203"]
    entries = st.ledger.entries("XA", aid)
    opened = next(e for e in entries if e.action == "opened")
    approved = next(e for e in entries if e.action == "approved")
    baseline = next(e for e in entries if e.seq == approved.payload["system_recommended_seq"])
    assert sorted(opened.payload["alert_ids"]) == ids
    assert sorted(baseline.payload["situations"][0]["alert_ids"]) == ids
    assert sorted(st.get(aid).submitted_alert_ids) == ids


def _view(st, iid):
    d = st.incident_to_dict(st.get(iid))
    return {k: d[k] for k in ("status", "after_approval_alert_ids", "follow_up_review", "alerts_not_loaded")}


def test_ba_10_3_condition_2_rebuild_with_the_same_alerts_gives_identical_answers(monkeypatch):
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    step2(sc)
    st = sc.store
    (F,) = follow_ups(st)
    rebuilt = wf.IncidentStore.from_report(sc.report, ledger=sc.ledger, clock=lambda: sc.now)
    n = len(sc.ledger)
    rebuilt.update_report(sc.report)  # the same alerts re-applied
    assert len(sc.ledger) == n  # nothing new is written: same triggers, no second follow-up
    for iid in (aid, F.incident_id):
        assert _view(rebuilt, iid) == _view(st, iid), iid
    assert [i.incident_id for i in follow_ups(rebuilt)] == [F.incident_id]
    assert _view(rebuilt, aid)["after_approval_alert_ids"] == ["XT-204"]


def test_ba_10_3_condition_3_ledger_only_rebuild_shows_approval_time_alerts_not_zero(monkeypatch):
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    step2(sc)
    empty = report_from([], {"S-XA-1": [APP, DB]}, {"S-XA-1": ("B", ())}, country="XA",
                        as_of=datetime(2026, 3, 10, 9, 30, tzinfo=timezone.utc))
    st = wf.IncidentStore.from_report(empty, ledger=sc.ledger, clock=lambda: sc.now)
    d = st.incident_to_dict(st.get(aid))
    assert d["status"] == "approved" and d["alerts_not_loaded"] == ["XT-201", "XT-202", "XT-203"]
    assert ("Alerts not loaded in this view (rebuilt from the ledger without alert data): 3 approval-time "
            "alert(s) XT-201, XT-202, XT-203; alerts after approval cannot be shown") in d["briefing_text"]
    assert "0 alerts after approval" not in d["briefing_text"]
    # With the alerts loaded the line is absent.
    assert sc.store.incident_to_dict(sc.store.get(aid))["alerts_not_loaded"] == []
