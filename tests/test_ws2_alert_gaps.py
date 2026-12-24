"""WS2 Alert Gap Analysis: QA suite (Nour), from contracts §7 and the Owner's clarifications (2026-12-24).

Planted Defined Alerts: tests/fixtures_qa/ws2_planted_defined_alerts.csv (SynthMon export format, MAP-XA-DEFALERTS-1),
observed alerts: mobile T2 XA (as_of 09:45 UTC, alerts 09:00-09:25), knowledge: the XA synthetic catalogue.
Intake accuracy and data quality run now; gap-engine tests skip until cmon.alert_gaps.assess exists (Dev-2).
Abd's G-* IDs are added when his spec lands. Expected values were hand-counted before any run.

Owner rules tested:
- exactly one class per gap finding: CONFIRMED_GAP, POTENTIAL_GAP, INSUFFICIENT_EVIDENCE, MISSING_KNOWLEDGE;
- a silent rule with only related alerts on its component tops out at POTENTIAL_GAP;
- CONFIRMED_GAP only when telemetry in the window shows the rule's own metric, threshold and duration were met;
- unparsed threshold or missing duration: never CONFIRMED_GAP, and missing information names it;
- a silent rule in a 15 min or 2 h window with no related alerts is never above INSUFFICIENT_EVIDENCE;
- no Defined Alerts: MISSING_KNOWLEDGE, and the capability shows "unavailable" with a reason;
- every finding carries the seven required items; capabilities change with the KB and the window length.
Synthetic data only; no network.
"""
from __future__ import annotations

import inspect
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from cmon import intake
from cmon.mobile_scenario import load_bundle

ROOT = Path(__file__).parents[1]
CSV = Path(__file__).parent / "fixtures_qa" / "ws2_planted_defined_alerts.csv"
MAPPING = ROOT / "src/cmon/fixtures/intake/XA/mappings/MAP-XA-DEFALERTS-1.json"
CLASSES = {"CONFIRMED_GAP", "POTENTIAL_GAP", "INSUFFICIENT_EVIDENCE", "MISSING_KNOWLEDGE"}
RANK = {"MISSING_KNOWLEDGE": 0, "INSUFFICIENT_EVIDENCE": 1, "POTENTIAL_GAP": 2, "CONFIRMED_GAP": 3}
GAP_TYPES = {"COVERAGE_MISSING", "COMPONENT_UNMONITORED", "RULE_DUPLICATE", "RULE_CONFLICT", "THRESHOLD_SUSPECT",
             "RULE_SILENT", "BLIND_SPOT", "ENHANCEMENT"}

# Hand-counted expectations (Nour), from the planted CSV and T2 XA alerts:
HAND = {
    "rows_read": 15, "rows_loaded": 12, "refused": {"row 8": "P9", "row 9": "tool_rule_id", "row 10": "XB"},
    "duplicate_pairs": [{"pool-a", "pool-b"}],               # same target, metric, condition, priority
    "conflict_pairs": [{"gw-a", "gw-b"}],                    # same condition, P2 vs P4
    "threshold_suspect": {"stor-pct"},                       # > 150 on a percentage
    "disabled_only": {"mb-net-sw01"},                        # alerts observed; its only rule is Active=N
    "unmonitored": {"bk-stor-02", "mb-svc-accounts", "mb-svc-payments", "rp-batch-07"},  # catalogue, no loaded rule
    "blind_spot": {"xa-lab-srv99"},                          # alerting, not in catalogue, no rule
    "potential": "dbhost-cpu",                               # silent; related alerts (Disk I/O wait) on mb-dbhost-01
    "confirmed": "dbhost-mem",                               # silent; telemetry shows > 90 for 8 min (planted)
    "unparsed": {"app-crash": "threshold", "swap-nodur": "duration"},
    "no_related": "auth-lat",                                # silent; mb-svc-auth has no alerts
}
AS_OF = datetime(2026, 3, 10, 9, 45, tzinfo=timezone.utc)
# Planted telemetry for the CONFIRMED case: mem.used.pct on mb-dbhost-01, 96% each minute 09:10-09:17 (8 samples).
# Dev-2 (spec section 1, 9d6b340): CONFIRMED needs a named, versioned telemetry source with a stated sample interval
# (60 s: 7 min observed >= 5 min + 1 min) and evidence that os-agent reported on mb-dbhost-01 during the breach.
TELEMETRY = {"source": "qa-synth-metrics", "version": "v1", "interval_seconds": 60,
             "readings": [{"resource_id": "mb-dbhost-01", "metric": "mem.used.pct", "value": 96.0,
                           "timestamp": (datetime(2026, 3, 10, 9, 10, tzinfo=timezone.utc)
                                         + timedelta(minutes=k)).isoformat()} for k in range(8)],
             "reporting": [{"source": "os-agent", "resource_id": "mb-dbhost-01", "interval_minutes": 1,
                            "timestamp": (datetime(2026, 3, 10, 9, 10, tzinfo=timezone.utc)
                                          + timedelta(minutes=k)).isoformat()} for k in range(8)]}


def _mapping():
    return intake.load_mapping(json.loads(MAPPING.read_text(encoding="utf-8")))


def _rows():
    return intake.read_rows(CSV.read_text(encoding="utf-8"), "csv")


# ---- intake accuracy and data quality (runs now) --------------------------------------------------------
def test_intake_planted_rows_and_refusals():
    rep = intake.dry_run(_mapping(), _rows(), "ws2-planted")
    assert (rep["rows_read"], rep["rows_loaded"]) == (HAND["rows_read"], HAND["rows_loaded"])
    refused = {r["row_ref"]: " ".join(r["reasons"]) for r in rep["rows_refused"]}
    assert set(refused) == set(HAND["refused"])
    for ref, word in HAND["refused"].items():
        assert word in refused[ref], (ref, refused[ref])
    assert rep["checks"]["cross_country_rows"] == 0 and rep["checks"]["rows_add_up"] is True
    unl = {(u["field"], u["value"]): u["rule"] for u in rep["unlisted_values"]}
    assert unl[("enabled", "maybe")] == "UNKNOWN", "unknown Active value kept as UNKNOWN, row not refused"


def test_intake_thresholds_parsed_as_planned():
    recs = {r["record"]["tool_rule_id"]: r["record"] for r in intake.dry_run(_mapping(), _rows(), "p")["records_preview"]}
    assert recs["dbhost-mem"]["threshold"] == {"operator": "gt", "value": "90", "duration_minutes": 5}
    assert recs["app-crash"]["threshold"] is None, "unparsable condition -> MISSING_KNOWLEDGE, never invented"
    # Dev-2 fix (coordinator, 2026-12-24): a condition without "for N" keeps operator and value and says the duration
    # is missing, so it is told apart from an unparsable condition.
    assert recs["swap-nodur"]["threshold"] == {"operator": "gt", "value": "80", "duration_minutes": None,
                                               "duration_missing": True}
    assert recs["net-port"]["enabled"] is False and recs["stor-lat"]["enabled"] == "UNKNOWN"


def test_intake_shuffle_identical_and_writes_nothing():
    rows = _rows()
    sh = list(rows)
    random.Random(9).shuffle(sh)
    strip = lambda r: {k: v for k, v in r.items() if k not in {"rows_refused", "records_preview", "source_sha256"}}  # row refs follow position
    assert strip(intake.dry_run(_mapping(), rows, "p")) == strip(intake.dry_run(_mapping(), sh, "p"))


def test_observed_data_matches_the_planted_story():
    """Guards the fixture: the facts the gap expectations depend on are true in T2 XA."""
    b = load_bundle("T2")
    xa = [a for a in b.alerts if a.country == "XA"]
    res = {a.resource_id for a in xa}
    assert HAND["unmonitored"] <= res and HAND["blind_spot"] <= res and "mb-svc-auth" not in res
    titles = {a.title for a in xa if a.resource_id == "mb-dbhost-01"}
    assert titles == {"Disk I/O wait high"}, "related alerts on mb-dbhost-01 are not cpu/mem/swap"
    assert max(a.timestamp for a in xa) < AS_OF - timedelta(minutes=15), "the 15 min window holds no alerts"
    cat = {c.resource_id for c in b.reference["XA"].catalogue.components()}
    assert HAND["unmonitored"] <= cat and not HAND["blind_spot"] & cat


# ---- gap engine (contracts §7.3 cmon.alert_gaps.assess), skips until it exists ---------------------------
def _assess(window="2h", defined=True, kb=True, telemetry=None):
    gaps = pytest.importorskip("cmon.alert_gaps", reason="alert_gaps.py not on this branch yet (Dev-2)")
    from cmon.intelligence import analyse
    from cmon.kb import kb_view
    from cmon.reference import empty_reference
    b = load_bundle("T2")
    ref = b.reference["XA"] if kb else empty_reference("XA")
    rep = analyse(b.alerts, b.heartbeats, reference={**b.reference, "XA": ref}, as_of=b.as_of)["XA"]
    records = intake.normalise(_mapping(), _rows(), "ws2-planted") if defined else None
    kw = {}
    params = inspect.signature(gaps.assess).parameters
    if telemetry is not None:
        if "telemetry" not in params:
            pytest.skip("assess() takes no telemetry yet: CONFIRMED_GAP cannot be validated")
        kw["telemetry"] = telemetry
    if "as_of" in params:
        kw["as_of"] = AS_OF
    return gaps.assess(records, rep, kb_view(ref), window, **kw)


def _items(f, *names):
    return next((f[n] for n in names if n in f), KeyError)


def _by_rule(body, rule):
    return [f for f in body["findings"] if rule in f["scope"]["rule_ids"]]


def test_g_every_finding_one_class_and_seven_items():
    body = _assess()
    assert body["schema"] == "cmon.alert-gaps/1" and body["findings"]
    for f in body["findings"]:
        assert f["module"] == "alert-gaps" and f["type"] in GAP_TYPES
        assert f["assessment_class"] in CLASSES, "exactly one class"
        assert f["recommendation"]["automatic"] is False
        # Owner's seven items: finding+classification, evidence, confidence, affected application and component,
        # potential impact, recommended action, missing information (if applicable)
        assert f["title"] and f["type"] and f["evidence"] and f["confidence"] in {"HIGH", "MEDIUM", "LOW"}
        assert "application_ids" in f["scope"] and "resource_ids" in f["scope"]
        assert _items(f, "potential_impact", "impact") is not KeyError, "potential impact field"
        assert f["recommendation"]["text"]
        assert _items(f, "missing_information", "missing") is not KeyError, "missing information field"
        for e in f["evidence"]:
            if e["kind"] in ("kb", "rule"):
                assert e.get("version"), "KB and rule references carry their version"


def test_g_planted_findings():
    body = _assess(window="2h")
    scope = lambda t: [f for f in body["findings"] if f["type"] == t]
    assert any({"pool-a", "pool-b"} <= set(f["scope"]["rule_ids"]) for f in scope("RULE_DUPLICATE"))
    assert any({"gw-a", "gw-b"} <= set(f["scope"]["rule_ids"]) for f in scope("RULE_CONFLICT"))
    assert any("stor-pct" in f["scope"]["rule_ids"] for f in scope("THRESHOLD_SUSPECT"))
    # Abd's spec ("one finding per subject"): a component that is both unmonitored and a provider of a monitored one
    # gets BLIND_SPOT only, so BLIND_SPOT counts as coverage here (Dev-2 adjustment, flagged for Nour).
    covered = {r for t in ("COMPONENT_UNMONITORED", "COVERAGE_MISSING", "BLIND_SPOT") for f in scope(t)
               for r in f["scope"]["resource_ids"]}
    assert HAND["unmonitored"] <= covered and HAND["disabled_only"] <= covered
    # Abd's spec: BLIND_SPOT is MC-2 (an unmonitored provider in the catalogue); an alerting resource that is not in
    # the catalogue and matches no definition is ENHANCEMENT MC-10 (Dev-2 adjustment, flagged for Nour).
    assert any(HAND["blind_spot"] <= set(f["scope"]["resource_ids"]) and f.get("mc") == "MC-10"
               for f in scope("ENHANCEMENT"))
    assert not [f for f in body["findings"] if {"pool-a", "gw-a"} & set(f["scope"]["rule_ids"]) and f["type"] == "RULE_SILENT"], \
        "rules that fired in the window are not silent"


def test_g_silent_rule_classes():
    body = _assess(window="2h")
    pot = [f for f in _by_rule(body, HAND["potential"]) if f["type"] == "RULE_SILENT"]
    assert pot and all(RANK[f["assessment_class"]] <= RANK["POTENTIAL_GAP"] for f in pot), \
        "related alerts only: tops out at POTENTIAL_GAP"
    for rule, what in HAND["unparsed"].items():
        for f in _by_rule(body, rule):
            assert f["assessment_class"] != "CONFIRMED_GAP", rule
            missing = json.dumps(_items(f, "missing_information", "missing")).lower()
            assert "threshold" in missing or what in missing, f"{rule}: missing information names {what}"
    for f in _by_rule(body, HAND["no_related"]):
        assert RANK[f["assessment_class"]] <= RANK["INSUFFICIENT_EVIDENCE"], "silent, no related alerts, 2 h"
    for f in _by_rule(_assess(window="15m"), HAND["potential"]):
        assert RANK[f["assessment_class"]] <= RANK["INSUFFICIENT_EVIDENCE"], "15 min window: no related alerts in it"


def test_g_confirmed_only_with_validated_condition():
    with_t = _assess(window="2h", telemetry=TELEMETRY)
    assert any(f["assessment_class"] == "CONFIRMED_GAP" for f in _by_rule(with_t, HAND["confirmed"])), \
        "telemetry meets metric, threshold and duration: CONFIRMED_GAP"
    short = {**TELEMETRY, "readings": TELEMETRY["readings"][:4]}  # 4 min < 5 min duration
    assert not any(f["assessment_class"] == "CONFIRMED_GAP" for f in _by_rule(_assess(telemetry=short), HAND["confirmed"]))
    assert not any(f["assessment_class"] == "CONFIRMED_GAP" for f in _by_rule(_assess(), HAND["confirmed"])), \
        "without telemetry never CONFIRMED_GAP"
    assert not any(f["assessment_class"] == "CONFIRMED_GAP" for f in _assess(window="15m", telemetry=TELEMETRY)["findings"]
                   if HAND["confirmed"] in f["scope"]["rule_ids"]), "telemetry outside the 15 min window"


def test_g_no_defined_alerts_and_capabilities():
    none = _assess(defined=False)
    assert all(f["assessment_class"] == "MISSING_KNOWLEDGE" for f in none["findings"]
               if f["type"] in {"COVERAGE_MISSING", "RULE_SILENT", "RULE_DUPLICATE", "RULE_CONFLICT", "THRESHOLD_SUSPECT"})
    caps = lambda b: {c.get("capability", c.get("id")): c for c in b["capabilities"]}
    off = [c for c in caps(none).values() if c["status"] == "unavailable"]
    assert off and all(c.get("reason") for c in off), "unavailable with a reason"
    full, no_kb, short = caps(_assess()), caps(_assess(kb=False)), caps(_assess(window="15m"))
    assert {k: v["status"] for k, v in full.items()} != {k: v["status"] for k, v in no_kb.items()}, "KB changes capabilities"
    assert {k: v["status"] for k, v in full.items()} != {k: v["status"] for k, v in short.items()}, \
        "short window limits silent-rule assessment"


def test_g_deterministic_and_eol_hidden():
    a, b = _assess(), _assess()
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert "eol" not in json.dumps(a).lower() or "LIFECYCLE_UNKNOWN" in json.dumps(a), "EOL hidden by default"
