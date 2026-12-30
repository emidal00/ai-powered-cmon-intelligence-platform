"""D-8: a source-reported recovery pairs with its problem when the titles use opposite state words.
Synthetic data only (scenario SC-01 shape, fictional country XA)."""

from __future__ import annotations

import random

import pytest

from cmon.grouping import group_alerts
from cmon.intelligence import analyse, report_to_dict
from cmon.models import alert_from_dict


def _a(aid, hhmm, rid, cat, sev, state, title):
    return alert_from_dict({"alert_id": aid, "timestamp": f"2026-04-18T{hhmm}:00Z", "country": "XA",
                            "resource_id": rid, "source": "synth-mon", "category": cat, "severity": sev,
                            "state": state, "title": title})


@pytest.mark.parametrize("problem,recovery", [
    ("Database instance down", "Database instance up"),
    ("Host unreachable", "Host reachable"),
    ("Database connection timeout", "Database connection OK"),
    ("Backup job failed", "Backup job OK"),
    ("Replication critical", "Replication normal"),
    ("Listener offline", "Listener online"),
])
def test_d8_opposite_state_words_pair_the_recovery(problem, recovery):
    gs = group_alerts([_a("P1", "08:00", "xa-cb-db01", "database", "critical", "PROBLEM", problem),
                       _a("R1", "08:12", "xa-cb-db01", "database", "critical", "OK", recovery)])
    rec = next(g for g in gs if g.is_recovery)
    prob = next(g for g in gs if not g.is_recovery)
    assert rec.linked_group_id == prob.group_id and rec.link_basis in ("antonym", "tokens")


def test_d8_different_condition_or_title_only_recovery_stays_unpaired():
    # a different condition on the same resource: nothing in common after the state words go
    gs = group_alerts([_a("P1", "08:00", "xa-cb-db01", "database", "major", "PROBLEM", "Tablespace usage above 90%"),
                       _a("R1", "08:10", "xa-cb-db01", "database", "major", "OK", "Archive log backup OK")])
    assert next(g for g in gs if g.is_recovery).linked_group_id is None
    # a recovery known only from its title (no source state) is not paired by the antonym rule
    gs = group_alerts([_a("P1", "08:00", "xa-cb-db01", "database", "major", "PROBLEM", "Database instance down"),
                       alert_from_dict({"alert_id": "R1", "timestamp": "2026-04-18T08:10:00Z", "country": "XA",
                                        "resource_id": "xa-cb-db01", "source": "synth-mon", "category": "database",
                                        "severity": "major", "title": "Recovered: database instance up"})])
    assert not any(g.link_basis == "antonym" for g in gs)


def _sc01():
    return [
        _a("C-01", "08:00", "xa-cb-db01", "database", "critical", "PROBLEM", "Database instance down"),
        _a("C-02", "08:01", "xa-cb-db01", "database", "critical", "PROBLEM", "Database instance down"),
        _a("C-04", "08:01", "xa-cb-svc-acct", "application", "major", "PROBLEM", "Database connection timeout"),
        _a("C-06", "08:02", "xa-cb-svc-txn", "application", "major", "PROBLEM", "Database connection timeout"),
        _a("C-10", "08:12", "xa-cb-db01", "database", "critical", "OK", "Database instance up"),
        _a("C-11", "08:14", "xa-cb-svc-acct", "application", "major", "OK", "Database connection OK"),
        _a("C-12", "08:14", "xa-cb-svc-txn", "application", "major", "OK", "Database connection OK"),
    ]


def test_d8_sc01_recovered_critical_database_no_longer_reads_ongoing_and_order_does_not_matter():
    d = report_to_dict(analyse(_sc01())["XA"])
    recs = [g for g in d["groups"] if g["kind"] == "recovery"]
    assert len(recs) == 3 and all(g["linked_group_id"] for g in recs)
    states = {e["resource_id"]: e["state"] for e in d["episodes"]}
    assert all(s.startswith("RECOVERY_") for s in states.values()), states
    first = [(g["group_id"], g["linked_group_id"]) for g in d["groups"]]
    for seed in (1, 2):
        al = _sc01()
        random.Random(seed).shuffle(al)
        assert [(g["group_id"], g["linked_group_id"]) for g in report_to_dict(analyse(al)["XA"])["groups"]] == first


def test_d8_an_existing_token_match_still_wins():
    """The antonym rule is a fallback: a recovery that matched before keeps its link and basis."""
    gs = group_alerts([_a("P1", "08:00", "xa-hr-app01", "server", "warning", "PROBLEM", "CPU usage above 85%"),
                       _a("R1", "08:09", "xa-hr-app01", "server", "warning", "OK", "CPU usage normal")])
    assert next(g for g in gs if g.is_recovery).link_basis == "tokens"
