"""Sprint 1 QA (Nour): group reconciliation on the server and on every export (S1-10, Owner's request).

Rule (Abd, acceptance.md S1-10; R9.1):
  total alert groups = problem groups + recovery groups;
  CALL + MONITOR + NO ACTION over problem groups = problem groups (recovery groups excluded).
Also: every alert ID in exactly one group (R1.10), and group counts add up to the alerts listed.
Synthetic data only. The header wording is checked in the browser by tests/e2e/s1_header_isolation.js.
"""
from __future__ import annotations

import argparse
import json
import re

import pytest

from cmon.mobile_scenario import variants
from cmon.web.server import App, build, export_preview

RECS = ("call_administrator", "monitor", "no_action")


def _ns(dataset, country, snapshot="T2", variant="base"):
    return argparse.Namespace(dataset=dataset, country=country, snapshot=snapshot, variant=variant,
                              roles=None, seed=42, incidents=40)


def _cases():
    out = [("shift", "JO", "T2", "base"), ("demo", "JO", "T2", "base"), ("synthetic", "JO", "T2", "base")]
    for snap in ("T1", "T2"):
        for var in ("base", *variants()):
            for c in ("XA", "XB"):
                out.append(("mobile", c, snap, var))
    return out


def _build(case):
    try:
        return build(_ns(*case))
    except (SystemExit, ValueError) as exc:  # no data for this country, snapshot or variant
        pytest.skip(f"{case}: {exc}")


def check_reconciliation(state: dict, label: str) -> dict:
    groups = state["groups"]
    kinds = {g.get("kind", "problem") for g in groups}
    assert kinds <= {"problem", "recovery"}, f"{label}: unexpected group kinds {kinds}"
    problem = [g for g in groups if g.get("kind", "problem") == "problem"]
    recovery = [g for g in groups if g.get("kind") == "recovery"]
    assert len(groups) == len(problem) + len(recovery), label
    by_rec = {r: sum(g["recommendation"] == r for g in problem) for r in RECS}
    assert sum(by_rec.values()) == len(problem), f"{label}: {by_rec} vs {len(problem)} problem groups"
    ids = [a["alert_id"] for g in groups for a in g["alerts"]]
    assert len(ids) == len(set(ids)), f"{label}: an alert ID is in more than one group"
    assert sum(g["count"] for g in groups) == len(ids), f"{label}: group counts differ from alerts listed"
    return {"total": len(groups), "problem": len(problem), "recovery": len(recovery), **by_rec}


def _server_state(store, case, others):
    app = App(store, case[0], country=case[1], other_ids=others)
    status, state = app.handle("GET", "/api/state", None, {"country": case[1]})
    assert status == 200, state
    return state


@pytest.mark.parametrize("case", _cases(), ids=lambda c: "-".join(c))
def test_server_state_reconciles(case):
    store, others = _build(case)
    state = _server_state(store, case, others)
    assert {g["country"] for g in state["groups"]} <= {case[1]}, "country separation"
    check_reconciliation(state, f"server {case}")


@pytest.mark.parametrize("case", _cases(), ids=lambda c: "-".join(c))
def test_export_boot_reconciles_and_matches_server(case):
    store, others = _build(case)
    html = export_preview(store, case[0], country=case[1])
    raw = re.search(r'<script id="cmon-boot" type="application/json">(.*?)</script>', html, re.S).group(1)
    boot = json.loads(raw.replace("<\\/", "</"))
    exp = check_reconciliation(boot["state"], f"export {case}")
    assert exp == check_reconciliation(_server_state(store, case, others), f"server {case}"), \
        "export and server totals differ"


def test_mobile_t1_t2_hand_counted_totals():
    """Worked example (Nour's hand count): T1 13 = 12 problem (1/10/1) + 1 recovery; T2 20 = 13 + 7."""
    got = {s: check_reconciliation(build(_ns("mobile", "XA", s))[0].to_state(), s) for s in ("T1", "T2")}
    assert got["T1"] == {"total": 13, "problem": 12, "recovery": 1,
                         "call_administrator": 1, "monitor": 10, "no_action": 1}
    assert got["T2"] == {"total": 20, "problem": 13, "recovery": 7,
                         "call_administrator": 1, "monitor": 11, "no_action": 1}
