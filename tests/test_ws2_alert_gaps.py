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
    "enhancement_mc10": {"xa-lab-srv99"},                    # alerting, not in catalogue, no definition (ML-0 -> MC-10)
    "potential": "dbhost-cpu",                               # silent; related alerts (Disk I/O wait) on mb-dbhost-01
    "confirmed": "dbhost-mem",                               # silent; telemetry shows > 90 for 8 min (planted)
    "unparsed": {"app-crash": "threshold", "swap-nodur": "duration"},
    "no_related": "auth-lat",                                # silent; mb-svc-auth has no alerts
}
AS_OF = datetime(2026, 3, 10, 9, 45, tzinfo=timezone.utc)
# Planted telemetry for the CONFIRMED case: mem.used.pct on mb-dbhost-01, 96% each minute 09:10-09:17 (8 samples).
# Shape as contracts §7.3: {target_id: [{metric, ts (UTC), value}]}, in-window readings only (caller filters).
# Telemetry document (Dev-2 b61caeb, spec §1): a named, versioned source with a stated sample interval, and
# reporting evidence for the rule's tool (os-agent). 60 s samples: 7 min observed >= 5 min duration + 1 interval.
# NOTE: contracts §7.3 still shows {target_id: [{metric, ts, value}]}; Adam to amend to this document.
_T0 = datetime(2026, 3, 10, 9, 10, tzinfo=timezone.utc)
TELEMETRY = {"source": "qa-synth-metrics", "version": "v1", "interval_seconds": 60,
             "readings": [{"resource_id": "mb-dbhost-01", "metric": "mem.used.pct", "value": 96.0,
                           "timestamp": (_T0 + timedelta(minutes=k)).isoformat()} for k in range(8)],
             "reporting": [{"source": "os-agent", "resource_id": "mb-dbhost-01", "interval_minutes": 1,
                            "timestamp": (_T0 + timedelta(minutes=k)).isoformat()} for k in range(8)]}


def _in_window(tel, minutes):
    start = AS_OF - timedelta(minutes=minutes)
    keep = lambda rs: [r for r in rs if start <= datetime.fromisoformat(r["timestamp"]) <= AS_OF]
    return {**tel, "readings": keep(tel["readings"]), "reporting": keep(tel["reporting"])}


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
    # Intake fix (Dev-2, confirmed by Nour): a condition without "for N" keeps operator and value and flags the
    # missing duration, so it is told apart from an unparsable condition.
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
    assert HAND["unmonitored"] <= res and HAND["enhancement_mc10"] <= res and "mb-svc-auth" not in res
    titles = {a.title for a in xa if a.resource_id == "mb-dbhost-01"}
    assert titles == {"Disk I/O wait high"}, "related alerts on mb-dbhost-01 are not cpu/mem/swap"
    assert max(a.timestamp for a in xa) < AS_OF - timedelta(minutes=15), "the 15 min window holds no alerts"
    cat = {c.resource_id for c in b.reference["XA"].catalogue.components()}
    assert HAND["unmonitored"] <= cat and not HAND["enhancement_mc10"] & cat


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
        assert f["potential_impact"]["label"] in {"potential (from knowledge)", "UNKNOWN"}, "potential impact"
        assert f["recommendation"]["text"]
        assert isinstance(f["missing_information"], list), "missing information"
        for e in f["evidence"]:
            if e["kind"] in ("kb", "rule"):
                assert e.get("version"), "KB and rule references carry their version"


def test_g_planted_findings():
    body = _assess(window="2h")
    scope = lambda t: [f for f in body["findings"] if f["type"] == t]
    assert any({"pool-a", "pool-b"} <= set(f["scope"]["rule_ids"]) for f in scope("RULE_DUPLICATE"))
    assert any({"gw-a", "gw-b"} <= set(f["scope"]["rule_ids"]) for f in scope("RULE_CONFLICT"))
    assert any("stor-pct" in f["scope"]["rule_ids"] for f in scope("THRESHOLD_SUSPECT"))
    # ws2 spec §2 "one finding per subject": unmonitored + provider of a monitored component gives BLIND_SPOT only.
    covered = {r for t in ("COMPONENT_UNMONITORED", "COVERAGE_MISSING", "BLIND_SPOT") for f in scope(t)
               for r in f["scope"]["resource_ids"]}
    assert HAND["unmonitored"] <= covered and HAND["disabled_only"] <= covered
    # ws2 spec §2: BLIND_SPOT is MC-2 (catalogue provider); an alert matching no definition is ENHANCEMENT MC-10.
    assert any(HAND["enhancement_mc10"] <= set(f["scope"]["resource_ids"]) for f in scope("ENHANCEMENT"))
    assert not any(HAND["enhancement_mc10"] & set(f["scope"]["resource_ids"]) for f in scope("BLIND_SPOT"))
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
            missing = json.dumps(f["missing_information"]).lower()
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
    no_meta = {"readings": TELEMETRY["readings"]}  # no named source, interval or reporting evidence
    assert not any(f["assessment_class"] == "CONFIRMED_GAP" for f in _by_rule(_assess(telemetry=no_meta), HAND["confirmed"])), \
        "Owner: CONFIRMED needs the available telemetry validated (source, interval, tool reporting)"
    assert not any(f["assessment_class"] == "CONFIRMED_GAP" for f in _by_rule(_assess(telemetry=short), HAND["confirmed"]))
    assert not any(f["assessment_class"] == "CONFIRMED_GAP" for f in _by_rule(_assess(window="15m",
                   telemetry=_in_window(TELEMETRY, 15)), HAND["confirmed"])), "no in-window telemetry in 15 min"


def test_g_without_telemetry_never_confirmed_and_telemetry_listed_missing():
    body = _assess()
    for f in body["findings"]:
        if f["type"] in {"RULE_SILENT", "THRESHOLD_SUSPECT"}:
            # Abd ruling (a): a definition-only impossible threshold (subtype cannot_fire, e.g. > 150 %) is CONFIRMED
            # HIGH from the definition alone. No RULE_SILENT and no behaviour-based THRESHOLD_SUSPECT is CONFIRMED
            # without telemetry.
            definition_only = f["type"] == "THRESHOLD_SUSPECT" and f.get("subtype") == "cannot_fire"
            assert definition_only or f["assessment_class"] != "CONFIRMED_GAP", f["finding_key"]
            if definition_only:
                assert set(f["scope"]["rule_ids"]) <= HAND["threshold_suspect"] and f["evidence"], "cannot_fire cites its definition"
            # Rules with a parseable threshold and duration need telemetry; the finding must say so (contracts §7.3).
            if f["type"] == "RULE_SILENT" and set(f["scope"]["rule_ids"]) & {"dbhost-mem", "dbhost-cpu", "auth-lat"}:
                assert "telemetry" in json.dumps(f["missing_information"]).lower(), \
                    "missing_information lists 'telemetry for <target>/<metric>'"
    mem = [f for f in _by_rule(body, HAND["confirmed"]) if f["type"] == "RULE_SILENT"]
    assert mem and any("mb-dbhost-01/mem.used.pct" in json.dumps(f["missing_information"]) for f in mem)


def test_g_potential_impact_only_from_documented_knowledge():
    for f in _assess(kb=False)["findings"]:
        assert f["potential_impact"]["label"] == "UNKNOWN", "no KB: potential impact UNKNOWN"


def test_g_no_defined_alerts_and_capabilities():
    none = _assess(defined=False)
    assert all(f["assessment_class"] == "MISSING_KNOWLEDGE" for f in none["findings"]
               if f["type"] in {"COVERAGE_MISSING", "RULE_SILENT", "RULE_DUPLICATE", "RULE_CONFLICT", "THRESHOLD_SUSPECT"})
    caps = lambda b: {c.get("analysis", c.get("name")): c for c in b["capabilities"]}
    assert None not in caps(none), "every capability is named"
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
