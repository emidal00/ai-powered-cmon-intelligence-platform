"""Sprint-plan 9.10.6, Omar's part: R16 GET /api/situations (G-7, with groups[].alerts[] for Adam's Q-U4),
`direction` on each follow_up_review.triggers[] item (Nour's Q6), and the O-1 check.

Criteria:
- R16: country-scoped report servers only; ?country= required (400); another country 404 and logged in the
  serving chain (A-4); unscoped 404 (R10.11); payload is situations_view unchanged plus groups as /api/state.
- direction: "increase" for every T row (T6 included), "decrease" for every D row, from TriggerRule.direction.
- O-1: report-backed stores take their groups from report.groups (alias-resolved by analyse); no workflow path
  regroups raw alerts.
"""
from __future__ import annotations

import inspect

import pytest

import cmon.web.server as srv
import cmon.workflow as wf
from cmon.followup import TRIGGER_TABLE
from cmon.intelligence import situations_view


def _app(variant="base", others=None):
    reps = srv.load_mobile("T1", variant)
    store = srv.make_country_store(reps, "XA")
    if others is None:
        others = {g.group_id: c for c, r in reps.items() if c != "XA" for g in r.groups}
    return srv.App(store, "mobile", "XA", others), store


def test_r16_returns_situations_view_unchanged_plus_groups_with_alerts():
    app, store = _app()
    code, body = app.handle("GET", "/api/situations", None, {"country": "XA"})
    assert code == 200
    view = situations_view(store.report)
    assert {k: v for k, v in body.items() if k != "groups"} == view
    state_groups = store.to_state()["groups"]
    assert body["groups"] == state_groups
    assert all(g["alerts"] and g["country"] == "XA" for g in body["groups"])
    in_situations = {g for s in view["situations"] for g in s["group_ids"]}
    assert in_situations <= {g["group_id"] for g in body["groups"]}


def test_r16_route_rules_as_r2():
    app, store = _app()
    assert app.handle("GET", "/api/situations", None, {})[0] == 400
    n = len(store.out_of_scope_ledger("XA")["entries"])
    assert app.handle("GET", "/api/situations", None, {"country": "XB"})[0] == 404
    entries = store.out_of_scope_ledger("XA")["entries"]
    assert len(entries) == n + 1 and entries[-1]["payload"]["target_country"] == "XB"
    assert app.handle("GET", "/api/situations", None, {"country": "QQ"})[0] == 404  # unknown: not logged
    assert len(store.out_of_scope_ledger("XA")["entries"]) == n + 1
    with pytest.raises(ValueError, match="R10.11"):  # a report store is never served unscoped
        srv.App(store, "mobile", None, {})
    shift = srv.App(srv.make_store(srv.load_alerts("shift"), roles={"*": {"JO"}}), "shift", "JO", {})
    assert shift.handle("GET", "/api/situations", None, {"country": "JO"})[0] == 404  # no report
    legacy = srv.App(srv.make_store(srv.load_alerts("shift")), "shift", None, {})
    assert legacy.handle("GET", "/api/situations", None, {"country": "JO"})[0] == 404  # unscoped (R10.11)


def test_9_10_6_trigger_direction_increase_for_t_rows_decrease_for_d_rows():
    assert {r.code: r.direction for r in TRIGGER_TABLE} == wf.TRIGGER_DIRECTION
    assert all(d == ("increase" if c.startswith("T") else "decrease") for c, d in wf.TRIGGER_DIRECTION.items())
    assert wf.TRIGGER_DIRECTION["T6"] == "increase"


def test_9_10_6_follow_up_review_triggers_carry_direction(monkeypatch):
    from test_followup import Scenario, step1, step2
    sc = Scenario(monkeypatch)
    aid = step1(sc)
    step2(sc)
    trig = sc.store.incident_to_dict(sc.store.get(aid))["follow_up_review"]["triggers"]
    assert trig and all(t["direction"] == wf.TRIGGER_DIRECTION[t["code"]] for t in trig)
    assert all(t["direction"] == ("increase" if t["code"].startswith("T") else "decrease") for t in trig)


def test_o_1_report_store_groups_are_the_reports_groups_also_with_aliases():
    for variant in ("base", "V-ALIAS"):
        reps = srv.load_mobile("T1", variant)
        store = srv.make_country_store(reps, "XA")
        assert [i.group for i in store.briefing.items] == list(reps["XA"].briefing.items and
                                                                [i.group for i in reps["XA"].briefing.items])
        assert {i.group.group_id for i in store.briefing.items} <= {g.group_id for g in reps["XA"].groups}
    # no workflow path regroups raw alerts
    src = inspect.getsource(wf)
    assert "group_alerts(" not in src and "build_briefing(" not in src
