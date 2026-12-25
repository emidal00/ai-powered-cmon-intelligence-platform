"""Alert Gap Analysis v1 (Dev-2): planted cases on the XA mobile sample, the Owner's silent-rule rules, window,
capabilities, determinism, CSV. Synthetic data only; no network."""
from __future__ import annotations

import json

import pytest

from cmon import alert_gaps as ag
from cmon import findings as fx
from cmon import intake

AS_OF = "2026-03-10T09:45:00Z"


def _xa(query=None, **kw):
    return ag.sample_alert_gaps("XA", query, **kw)


def _rule(rule_id, target, metric, cond, op, value, minutes, source, sev="MAJOR", enabled=True):
    thr = {"operator": op, "value": value, "duration_minutes": minutes} if op else None
    return {"record": {"tool_rule_id": rule_id, "target": target, "metric": metric, "condition_id": cond,
                       "threshold": thr, "severity": sev, "enabled": enabled, "source": source,
                       "check_type": "latency", "unit": "UNKNOWN"},
            "provenance": {"mapping_id": "MAP-XA-TEST-1", "version": 1, "source_document": "planted",
                           "source_document_version": "1", "row_ref": "row 1", "status": "APPROVED"}}


def _run(items, window="2h", telemetry=None):
    from cmon.mobile_scenario import load_bundle
    b = load_bundle("T2")
    return ag.alert_gaps_for("XA", b.reference["XA"], b.alerts, b.heartbeats, b.as_of["XA"], window,
                             defined_alerts=items, telemetry=telemetry)


# array-health reports in the window (MB-006); stor-mon reported storage_read_latency on mb-stor-01 at 09:00-09:10.
PLANT = _rule("ah-lat-01", "mb-stor-01", "volume.latency.ms", "storage_read_latency", "gt", "20", 5, "array-health")


def _tele(minutes, value=35, **meta):
    doc = {"source": "planted-metrics", "version": "v1", "interval_seconds": 60,
           "readings": [{"resource_id": "mb-stor-01", "metric": "volume.latency.ms", "value": value,
                         "timestamp": f"2026-03-10T09:{m:02d}:00Z"} for m in range(0, minutes + 1)]}
    doc.update(meta)
    return doc


def _of(body, rule_id, type_="RULE_SILENT"):
    return [f for f in body["findings"] if f["type"] == type_ and rule_id in f["scope"]["rule_ids"]]


def test_ag_xa_sample_shows_every_planted_type_except_behavioural_duplicates():
    body = _xa()
    assert body["schema"] == "cmon.alert-gaps/1" and body["read_only"] is True
    seen = {f["type"] for f in body["findings"]}
    assert {"BLIND_SPOT", "COMPONENT_UNMONITORED", "COVERAGE_MISSING", "ENHANCEMENT", "RULE_CONFLICT",
            "RULE_SILENT", "THRESHOLD_SUSPECT"} <= seen
    titles = " | ".join(f["title"] for f in body["findings"])
    assert "mb-svc-auth, a provider of mb-gw-01" in titles  # catalogue: monitored_by empty
    assert "disk-web-03" in titles and "orphan" in titles
    assert "gw-5xx-01 (MAJOR) and gw-5xx-02 (CRITICAL)" in titles


def test_ag_every_finding_validates_and_has_the_seven_items():
    for body in (_xa(), _xa("15m"), _xa({"from": "2026-03-10T08:00:00Z", "to": "2026-03-10T09:45:00Z"})):
        for f in body["findings"]:
            fx.validate(f)  # raises on a schema break
            assert f["assessment_class"] in ag.CLASSES
            assert f["confidence"] == ag.CLASS_CONFIDENCE[f["assessment_class"]] or (
                f["assessment_class"] == "POTENTIAL_GAP" and f["confidence"] == "LOW")
            assert (f["confidence"] == "HIGH") == (f["assessment_class"] == "CONFIRMED_GAP")
            assert f["affected"]["application"] and f["affected"]["component"]
            assert f["potential_impact"]["customer_impact"] == "UNKNOWN"
            assert f["potential_impact"]["label"] in ("UNKNOWN", "potential (from knowledge)")
            assert f["recommendation"]["automatic"] is False and isinstance(f["missing_information"], list)


def test_ag_owner_silent_rule_telemetry_validated_is_confirmed():
    body = _run([PLANT], telemetry=_tele(8))
    (f,) = _of(body, "ah-lat-01")
    assert (f["assessment_class"], f["confidence"], f["subtype"]) == ("CONFIRMED_GAP", "HIGH", "trigger_validated")
    codes = {e["statement"]["code"] for e in f["evidence"]}
    assert {"TELEMETRY-1", "TELEMETRY-2", "TELEMETRY-3", "TELEMETRY-4"} <= codes, "all four conditions cited (G-5)"
    assert f["missing_information"] == [] and "did not alert although its condition was met per" in f["title"]


@pytest.mark.parametrize("telemetry,why", [
    (_tele(5), "boundary"),                                  # exactly the duration
    (_tele(8, interval_seconds=None), "boundary"),           # interval not stated: needs 2 x 5 min
    (_tele(8, source=None), "telemetry source not named"),
])
def test_ag_g5_boundary_or_unproven_condition_is_potential_medium(telemetry, why):
    (f,) = _of(_run([PLANT], telemetry=telemetry), "ah-lat-01")
    assert (f["assessment_class"], f["confidence"]) == ("POTENTIAL_GAP", "MEDIUM")
    assert any(why in m for m in f["missing_information"])


def test_ag_g5_tool_not_shown_reporting_is_potential():
    r = _rule("x-lat-01", "mb-stor-01", "volume.latency.ms", "storage_read_latency", "gt", "20", 5, "no-such-tool")
    (f,) = _of(_run([r], telemetry=_tele(8)), "x-lat-01")
    assert f["assessment_class"] == "POTENTIAL_GAP" and any("condition 3" in m for m in f["missing_information"])


def test_ag_relevant_tools_exported_rule_component_that_alerts_is_never_confirmed():
    body = _xa()
    cov = {f["affected"]["component"]: f for f in body["findings"]
           if f["type"] in ("BLIND_SPOT", "COMPONENT_UNMONITORED", "COVERAGE_MISSING")}
    for rid in ("mb-net-sw01", "mb-svc-auth", "rp-batch-07", "bk-stor-02"):
        assert cov[rid]["assessment_class"] == "MISSING_KNOWLEDGE", rid
    assert any("export out of date" in m for m in cov["mb-net-sw01"]["missing_information"])
    assert any("svc-mon not supplied" in m for m in cov["mb-svc-auth"]["missing_information"])


def test_ag_owner_related_alerts_only_is_potential_not_confirmed():
    (f,) = _of(_run([PLANT]), "ah-lat-01")
    assert (f["assessment_class"], f["subtype"]) == ("POTENTIAL_GAP", "mc5_related_failure")
    assert any("no telemetry" in m for m in f["missing_information"])
    assert any("supporting evidence only" in e["statement"]["text"] for e in f["evidence"])


@pytest.mark.parametrize("telemetry,why", [(_tele(3), "never met"), (_tele(8, value=15), "never met")])
def test_ag_owner_telemetry_short_or_below_threshold_not_confirmed(telemetry, why):
    (f,) = _of(_run([PLANT], telemetry=telemetry), "ah-lat-01")
    assert f["assessment_class"] == "POTENTIAL_GAP" and any(why in m for m in f["missing_information"])


@pytest.mark.parametrize("op,minutes,word", [(None, None, "threshold"), ("gt", None, "duration missing")])
def test_ag_owner_unvalidatable_trigger_stays_lower_and_names_the_gap(op, minutes, word):
    r = _rule("ah-lat-01", "mb-stor-01", "volume.latency.ms", "storage_read_latency", op, "20", minutes, "array-health")
    (f,) = _of(_run([r], telemetry=_tele(8)), "ah-lat-01")
    assert f["assessment_class"] == "POTENTIAL_GAP" and any(word in m for m in f["missing_information"])


def test_ag_owner_silence_alone_is_one_insufficient_summary_per_source_never_ineffective():
    for w in ("15m", "2h"):
        body = _xa(w, telemetry=[])
        silent = [f for f in body["findings"] if f["type"] == "RULE_SILENT"]
        assert silent and all(f["assessment_class"] == "INSUFFICIENT_EVIDENCE" for f in silent)
        sources = [tuple(f["scope"]["sources"]) for f in silent]
        assert len(sources) == len(set(sources)), "one summary per source"
        assert all("silence alone does not show a rule is ineffective" in f["title"] for f in silent)
        text = json.dumps(body).lower()
        assert "ineffective" not in text.replace("does not show a rule is ineffective", "").replace(
            "not proven ineffective", "").replace("is not evidence that a rule is ineffective", "")
        assert "broken" not in text


def test_ag_sample_bundled_telemetry_without_interval_stays_potential():
    (f,) = _of(_xa(), "dbhost-mem-01")
    assert (f["assessment_class"], f["confidence"]) == ("POTENTIAL_GAP", "MEDIUM")
    assert any("sample interval not stated" in m for m in f["missing_information"])
    assert not [x for x in _xa()["findings"] if x["type"] == "RULE_SILENT" and "stor-pct-01" in x["scope"]["rule_ids"]]
    assert not _of(_xa(telemetry=[]), "dbhost-mem-01") or all(
        x["assessment_class"] == "INSUFFICIENT_EVIDENCE" for x in _of(_xa(telemetry=[]), "dbhost-mem-01"))


def test_ag_window_default_presets_custom_and_errors():
    body = _xa()
    w = body["window"]
    assert {k: w[k] for k in ("preset", "from", "to", "as_of", "defaulted", "kind")} == {
        "preset": "2h", "from": "2026-03-10T07:45:00Z", "to": AS_OF, "as_of": AS_OF, "defaulted": True,
        "kind": "preset"}
    assert (w["alerts_total"], w["alerts_in_window"], w["excluded_outside_window"]) == (26, 26, 0)


def test_ag_window_matches_cmon_window_and_api_noise_errors():
    """Fix 2: windowing is cmon.window's, so presets, boundaries and error messages equal /api/noise's."""
    from datetime import datetime, timezone
    from cmon import window as W
    as_of = datetime(2026, 3, 10, 9, 45, tzinfo=timezone.utc)
    for q in ({"window": "15m"}, {"window": "24H"}, {"from": "2026-03-10T08:00:00+01:00", "to": AS_OF}):
        mine = ag.parse_window(q, as_of)
        assert {k: v for k, v in mine.items() if k != "defaulted"} == W.parse_window(q, as_of).to_dict()
    for bad in ({"window": "3h"}, {"window": "2h", "from": AS_OF, "to": AS_OF}, {"from": AS_OF},
                {"from": "nope", "to": AS_OF}, {"from": AS_OF, "to": "2026-03-10T08:00:00Z"}):
        with pytest.raises(W.WindowError) as mine:
            ag.parse_window(bad, as_of)
        with pytest.raises(W.WindowError) as theirs:
            W.parse_window(bad, as_of)
        assert str(mine.value) == str(theirs.value)
    # boundary: an alert exactly at from is inside (closed interval), as in /api/noise
    edge = _xa({"from": "2026-03-10T09:00:00Z", "to": AS_OF})
    assert edge["window"]["alerts_in_window"] == 26
    short = _xa("15m")
    assert short["summary"]["alerts_in_window"] == 0 and short["excluded_outside_window"] == 26
    assert short["window"]["defaulted"] is False
    for bad in ({"window": "3h"}, {"window": "2h", "from": "2026-03-10T08:00:00Z", "to": AS_OF},
                {"from": AS_OF, "to": "2026-03-10T08:00:00Z"}, {"from": "yesterday", "to": AS_OF},
                {"from": "2026-03-10T08:00:00Z"}):
        with pytest.raises(ValueError):
            _xa(bad)


def test_ag_capabilities_change_with_knowledge_and_window():
    caps = lambda b: {c["analysis"]: (c["status"], c["reason"]) for c in b["capabilities"]}  # noqa: E731
    full = caps(_xa())
    assert sorted(full) == sorted(ag.TYPES)
    assert all(r for s, r in full.values() if s != "available")
    none = caps(_run(None))
    assert none["RULE_SILENT"] == ("unavailable", "needs Defined Alerts")
    assert none["COMPONENT_UNMONITORED"][0] == "limited"


def test_ag_no_defined_alerts_reuses_m2_and_says_what_is_missing():
    body = _run(None)
    assert body["knowledge_basis"] == "PARTIAL" and body["missing_knowledge"][0]["code"] == "MK-DA"
    assert any(f["type"] == "BLIND_SPOT" and f.get("mc") == "M2" and "mb-svc-auth" in f["title"]
               for f in body["findings"])
    assert all(f["assessment_class"] != "CONFIRMED_GAP" for f in body["findings"])


def test_ag_matching_never_crosses_source():
    body = _xa()
    # db-slowq-01 is a dba-probe rule; db-mon's slow_query alerts on mb-db-01 do not match it (ML-0)
    assert any(f["type"] == "ENHANCEMENT" and "from db-mon (slow_query)" in f["title"] and "mb-db-01" in f["title"] for f in body["findings"])


def test_ag_deterministic_shuffled_and_writes_nothing():
    import random
    m, rows, name = intake.load_sample("XA", "MAP-XA-DEFALERTS-1")
    a = _run(intake.normalise(m, rows, name))
    sh = list(rows)
    random.Random(4).shuffle(sh)
    b = _run(intake.normalise(m, sh, name))
    strip = lambda body: [{k: v for k, v in f.items() if k != "evidence"} for f in body["findings"]]  # noqa: E731
    assert strip(a) == strip(b)
    assert json.dumps(_xa(), sort_keys=True) == json.dumps(_xa(), sort_keys=True)


def test_ag_csv_uses_export_py_guard_and_window_row():
    """Fix 3: Tala's cmon.export (contracts 7.4): same columns first, same guard, same window comment row."""
    import csv as _csv
    import io
    from cmon import export
    body = _xa()
    text = ag.to_csv(body)
    rows = list(_csv.reader(io.StringIO(text)))
    assert rows[0] == ["# " + export.window_comment("XA", body["window"])]
    assert tuple(rows[1]) == export.FINDING_COLUMNS + ag.GAP_COLUMNS
    assert len(rows) - 2 == len(body["findings"])
    assert [r[:len(export.FINDING_COLUMNS)] for r in rows[2:]] == list(_csv.reader(io.StringIO(
        export.csv(body["findings"], "XA", body["window"]))))[2:]
    body["findings"][0]["title"] = "=HYPERLINK(1)"
    body["findings"][0]["missing_information"] = ["@SUM(1)"]
    out = ag.to_csv(body)
    assert "'=HYPERLINK(1)" in out and "'@SUM(1)" in out


def test_ag_csv_route_through_handle_like_noise():
    srv, store, app = _app()
    code, data = app.handle("GET", "/api/alert-gaps.csv", None, {"country": "XA", "window": "24h"})
    assert code == 200 and data["_filename"] == "cmon-alert-gaps-XA.csv"
    view = app.handle("GET", "/api/alert-gaps", None, {"country": "XA", "window": "24h"})[1]
    n = len(view["findings"])  # D-9: the comment row also states the filter (none here)
    assert data["_csv"] == ag.to_csv(view, f"filter: none; {n} of {n} findings")
    assert app.handle("GET", "/api/alert-gaps.csv", None, {"country": "XA", "window": "9h"})[0] == 400
    assert app.handle("GET", "/api/alert-gaps.csv", None, {"country": "XB"})[0] == 404


def test_ag_eol_hidden():
    assert "eol_date" not in json.dumps(_xa())


def _app():
    import argparse
    from cmon.web import server as srv
    args = argparse.Namespace(dataset="mobile", country="XA", snapshot="T2", variant="base", roles=None, seed=42,
                              incidents=40)
    store, others = srv.build(args)
    return srv, store, srv.App(store, "mobile", "XA", {**others})


def test_ag_route_country_scoped_window_errors_and_read_only():
    srv, store, app = _app()
    state = json.dumps(store.to_state(), sort_keys=True)
    assert app.handle("GET", "/api/alert-gaps", None, {})[0] == 400
    code, body = app.handle("GET", "/api/alert-gaps", None, {"country": "XA"})
    assert code == 200 and body["schema"] == "cmon.alert-gaps/1" and body["window"]["defaulted"] is True
    assert body == _xa()
    code, short = app.handle("GET", "/api/alert-gaps", None, {"country": "xa", "window": "15m"})
    assert code == 200 and short["window"]["preset"] == "15m"
    assert app.handle("GET", "/api/alert-gaps", None, {"country": "XA", "window": "9h"})[0] == 400
    assert app.handle("GET", "/api/alert-gaps", None, {"country": "XA", "from": AS_OF, "to": AS_OF})[0] == 400
    n = len(store.ledger.entries())
    assert app.handle("GET", "/api/alert-gaps", None, {"country": "XB"})[0] == 404
    assert len(store.ledger.entries()) == n + 1  # another country's data: logged (A-4)
    assert app.handle("GET", "/api/alert-gaps", None, {"country": "ZZ"})[0] == 404
    assert json.dumps(store.to_state(), sort_keys=True) == state  # read only
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert app.handle(method, "/api/alert-gaps", {}, {})[0] in (404, 405)


def test_ag_page_is_packaged_and_makes_no_external_request():
    from importlib import resources
    html = resources.files("cmon.web").joinpath("gaps.html").read_text(encoding="utf-8")
    assert "/api/alert-gaps?" in html and "http://" not in html and "https://" not in html


def test_ag_contract_7_3_silence_summary_names_missing_telemetry_per_target_and_metric():
    (f,) = [x for x in _xa(telemetry=[])["findings"] if x["subtype"] == "silence_summary"
            and x["scope"]["sources"] == ["os-agent"]]
    assert set(f["scope"]["rule_ids"]) == {"dbhost-cpu-01", "dbhost-mem-01", "swap-nodur-01"}
    for metric in ("cpu.used", "mem.used.pct", "swap.used.pct"):
        assert any(m.startswith(f"telemetry for mb-dbhost-01/{metric} not supplied") for m in f["missing_information"])


def test_ag_regression_missing_information_names_the_findings_own_target():
    """Nour S2: auth-lat (svc-mon, mb-svc-auth) was listed under svc-mon's M3 text for mb-svc-accounts."""
    from cmon.mobile_scenario import load_bundle
    rules = [_rule("auth-lat", "mb-svc-auth", "login.latency.ms", "login_latency", "gt", "500", 5, "svc-mon"),
             _rule("acc-to", "mb-svc-accounts", "svc.timeout.rate", "downstream_timeout_x", "gt", "5", 5, "svc-mon")]
    body = _run(rules)
    others = {c.resource_id for c in load_bundle("T2").reference["XA"].catalogue.components()}
    for f in body["findings"]:
        if f["type"] != "RULE_SILENT":
            continue
        own = set(f["scope"]["resource_ids"])
        for m in f["missing_information"] + [f["title"]]:
            named = {r for r in others if r in m}
            assert named <= own, (f["scope"]["rule_ids"], m)
    (auth,) = [f for f in body["findings"] if "auth-lat" in f["scope"]["rule_ids"]]
    assert auth["subtype"] != "tool_not_reporting" and "mb-svc-accounts" not in json.dumps(auth)
    (acc,) = [f for f in body["findings"] if "acc-to" in f["scope"]["rule_ids"]]
    assert acc["subtype"] == "tool_not_reporting" and "mb-svc-accounts" in acc["title"]


def test_ag_route_window_errors_equal_api_noise():
    srv, store, app = _app()
    for bad in ({"window": "9h"}, {"from": AS_OF, "to": AS_OF}, {"from": "x", "to": AS_OF}):
        q = {"country": "XA", **bad}
        gaps, noise = app.handle("GET", "/api/alert-gaps", None, q), app.handle("GET", "/api/noise", None, q)
        assert gaps[0] == noise[0] == 400 and gaps[1] == noise[1], bad


def test_ag_capabilities_key_is_analysis_only():
    """Fix 4 (Adam, 650a528): one key, ``analysis``."""
    for body in (_xa(), _run(None)):
        for c in body["capabilities"]:
            assert set(c) == {"analysis", "status", "reason", "checks"} and "capability" not in c


@pytest.mark.parametrize("meta,item", [
    ({"interval_seconds": None}, "telemetry sample interval not stated for mb-stor-01/volume.latency.ms"),
    ({"version": None}, "telemetry version not stated for mb-stor-01/volume.latency.ms"),
    ({"source": None}, "telemetry source not named for mb-stor-01/volume.latency.ms"),
])
def test_ag_contract_7_3_missing_telemetry_interval_version_listed(meta, item):
    """Fix 5 (Adam, contracts 7.3): a missing telemetry interval, version or source is its own item."""
    (f,) = _of(_run([PLANT], telemetry=_tele(8, **meta)), "ah-lat-01")
    assert any(item in m for m in f["missing_information"]), f["missing_information"]


def test_ag_interval_not_stated_but_twice_duration_shown_is_confirmed_and_says_so():
    (f,) = _of(_run([PLANT], telemetry=_tele(11, interval_seconds=None)), "ah-lat-01")
    assert f["assessment_class"] == "CONFIRMED_GAP"
    assert f["missing_information"] == ["ah-lat-01: telemetry sample interval not stated for "
                                        "mb-stor-01/volume.latency.ms; 2 x the duration was required"]


def test_ag_d2_default_window_follows_declared_mode_like_noise():
    """Nour D-2: V-IMPACT-HI is uploaded, so no window means the whole dataset (as /api/noise)."""
    from cmon.window import scenario_mode
    assert scenario_mode("mobile", "V-IMPACT-HI") == "uploaded"
    up = ag.sample_alert_gaps("XA", None, variant="V-IMPACT-HI")
    assert up["window"]["kind"] == "full" and up["window"]["defaulted"] is True
    assert up["window"]["excluded_outside_window"] == 0
    op = ag.sample_alert_gaps("XA", None, variant="base")
    assert op["window"]["preset"] == "2h" and op["window"]["defaulted"] is True
    srv, store, app = _app()
    import argparse
    st, others = srv.build(argparse.Namespace(dataset="mobile", country="XA", snapshot="T2", variant="V-IMPACT-HI",
                                              roles=None, seed=42, incidents=40))
    hi = srv.App(st, "mobile", "XA", {**others})
    gaps, noise = (hi.handle("GET", p, None, {"country": "XA"})[1]["window"] for p in ("/api/alert-gaps", "/api/noise"))
    assert (gaps["from"], gaps["to"], gaps["excluded_outside_window"]) == \
        (noise["from"], noise["to"], noise["excluded_outside_window"])


def test_ag_d3_window_full_is_the_whole_dataset_in_engine_portal_and_preview():
    """Nour D-3: window=full means the whole dataset (as PortalData.noise), also in the embedded presets."""
    from cmon.web.portal import PortalData
    eng = ag.sample_alert_gaps("XA", {"window": "full"})
    assert eng["window"]["kind"] == "full" and eng["window"]["defaulted"] is False
    assert eng["window"]["from"] == "2026-03-10T09:00:00Z" and eng["window"]["excluded_outside_window"] == 0
    pd = PortalData.from_mobile("T2", "base", "XA")
    full = pd.gaps({"window": "full"})
    assert full["window"]["kind"] == "full" and full["window"]["excluded_outside_window"] == 0
    assert full["summary"]["alerts_in_window"] == eng["summary"]["alerts_in_window"] == 26
    assert pd.gaps_presets()["full"]["window"]["kind"] == "full"
    assert pd.gaps({})["window"]["preset"] == "2h"  # the operational default is unchanged


def test_ag_d1_empty_window_value_is_400_as_noise():
    srv, store, app = _app()
    for q in ({"window": ""}, {"from": "", "to": AS_OF}):
        gaps = app.handle("GET", "/api/alert-gaps", None, {"country": "XA", **q})
        noise = app.handle("GET", "/api/noise", None, {"country": "XA", **q})
        assert gaps[0] == noise[0] == 400 and gaps[1] == noise[1], q


def _run_nocat(items, window="2h"):
    from cmon.mobile_scenario import load_bundle
    from cmon.reference import empty_reference
    b = load_bundle("T2")
    return ag.alert_gaps_for("XA", empty_reference("XA"), b.alerts, b.heartbeats, b.as_of["XA"], window,
                             defined_alerts=items)


def test_ag_d5_no_catalogue_silent_rule_capability_unavailable():
    m, rows, name = intake.load_sample("XA", "MAP-XA-DEFALERTS-1")
    body = _run_nocat(intake.normalise(m, rows, name))
    assert not [f for f in body["findings"] if f["type"] == "RULE_SILENT"]
    cap = {c["analysis"]: c for c in body["capabilities"]}["RULE_SILENT"]
    assert (cap["status"], cap["reason"]) == ("unavailable", "needs an approved catalogue")


def test_ag_d6_no_defined_alerts_component_with_monitored_by_and_no_alerts_is_reported():
    """Nour D-6, option taken: report it as MISSING_KNOWLEDGE (never CONFIRMED without exports)."""
    import copy
    from cmon.intelligence import analyse
    from cmon.kb import kb_view
    from cmon.mobile_scenario import load_bundle
    b = load_bundle("T2")
    rep = analyse(b.alerts, b.heartbeats, reference=b.reference, as_of=b.as_of)["XA"]
    kb = kb_view(b.reference["XA"])
    quiet = copy.deepcopy(next(c for c in kb["components"] if c["resource_id"] == "rp-batch-07"))
    quiet.update(resource_id="xa-quiet-01", monitored_by=["os-agent", "db-mon"])
    bare = copy.deepcopy(quiet)
    bare.update(resource_id="xa-bare-01", monitored_by=[])
    kb["components"] += [quiet, bare]
    body = ag.assess(None, rep, kb, "2h")
    unmon = {f["affected"]["component"]: f for f in body["findings"] if f["type"] == "COMPONENT_UNMONITORED"}
    q = unmon["xa-quiet-01"]
    assert (q["assessment_class"], q["confidence"]) == ("MISSING_KNOWLEDGE", "LOW")
    assert q["missing_information"] == ["Defined Alerts for os-agent not supplied",
                                        "Defined Alerts for db-mon not supplied"]
    assert unmon["xa-bare-01"]["assessment_class"] == "POTENTIAL_GAP"
    assert "rp-batch-07" not in unmon, "a component that sends alerts is never reported unmonitored"
    assert all(f["assessment_class"] != "CONFIRMED_GAP" for f in body["findings"])
    cap = {c["analysis"]: c for c in body["capabilities"]}["COMPONENT_UNMONITORED"]
    assert cap["status"] == "limited" and cap["reason"]


def test_ag_b5_blind_spot_says_a_dependent_alerts_only_when_it_did():
    """Abd B-5: "while <dependent> alerts" only when that dependent alerted in the data."""
    import copy
    from cmon.intelligence import analyse
    from cmon.kb import kb_view
    from cmon.mobile_scenario import load_bundle
    b = load_bundle("T2")
    rep = analyse(b.alerts, b.heartbeats, reference=b.reference, as_of=b.as_of)["XA"]
    kb = kb_view(b.reference["XA"])
    base = next(c for c in kb["components"] if c["resource_id"] == "rp-batch-07")
    dep, prov = copy.deepcopy(base), copy.deepcopy(base)
    dep.update(resource_id="xa-quiet-app", monitored_by=[])
    prov.update(resource_id="xa-quiet-db", monitored_by=[])
    kb["components"] += [dep, prov]
    kb["edges"] = kb["edges"] + [{"from": "xa-quiet-app", "to": "xa-quiet-db", "status": "DOCUMENTED"}]
    rule = _rule("q-01", "xa-quiet-app", "cpu.used", "cpu_usage", "gt", "90", 5, "os-agent")
    body = ag.assess([rule], rep, kb, "2h")
    (quiet,) = [f for f in body["findings"] if f["type"] == "BLIND_SPOT" and f["affected"]["component"] == "xa-quiet-db"]
    assert "a fault there would not be seen; dependents: xa-quiet-app" in quiet["recommendation"]["text"]
    assert "alerts" not in quiet["recommendation"]["text"]
    for f in body["findings"]:
        text = f["recommendation"]["text"]
        if f["type"] == "BLIND_SPOT" and " while " in text:
            dependent = text.split(" while ", 1)[1].split(" alerts", 1)[0]
            assert any(a.resource_id == dependent for a in b.alerts if a.country == "XA"), text


def test_ag_s3_ml0_grouped_per_source_and_condition_and_no_alert_id_lost():
    """Owner S3 item 2: one MC-10 finding per (source, condition), resources and counts inside, every alert ID kept."""
    body = _xa("24h")
    mc10 = [f for f in body["findings"] if f.get("mc") == "MC-10"]
    keys = [(f["scope"]["sources"][0], f["counts"]["condition"]) for f in mc10]
    assert len(keys) == len(set(keys)), "one finding per source and condition"
    ids = [i for f in mc10 for e in f["evidence"] for i in e["statement"]["refs"]]
    sm = body["summary"]
    assert len(ids) == len(set(ids)) == sm["match_levels"]["ML-0"] - sm["ml0_not_linked"] - sm["ml0_recoveries_excluded"], \
        "every ML-0 problem alert that is not an unlinked same-target alert, exactly once (Abd G-A, G-B)"
    svc = next(f for f in mc10 if f["scope"]["sources"] == ["svc-mon"])
    assert svc["scope"]["resource_ids"] == ["mb-svc-accounts", "mb-svc-payments"]
    assert svc["counts"] == {"condition": "downstream_timeout", "alerts": 2, "resources": 2, "critical": False,
                             "per_resource": {"mb-svc-accounts": 1, "mb-svc-payments": 1}}
    assert svc["affected"]["component"] == "mb-svc-accounts;mb-svc-payments"
    for f in mc10:
        assert f["assessment_class"] == "MISSING_KNOWLEDGE" and f["counts"]["alerts"] == sum(
            f["counts"]["per_resource"].values())


def test_ag_s3_ml0_grouping_keeps_all_ids_beyond_fifty():
    from datetime import datetime, timedelta, timezone
    from cmon.mobile_scenario import load_bundle
    from cmon.models import Alert
    b = load_bundle("T2")
    t0 = datetime(2026, 3, 10, 9, 30, tzinfo=timezone.utc)
    extra = [Alert(alert_id=f"SYN-{i:03d}", timestamp=t0 + timedelta(seconds=i), country="XA",
                   resource_id=f"xa-syn-{i % 7:02d}", source="syn-tool", title="Synthetic queue depth high",
                   severity="MAJOR", category="middleware") for i in range(120)]
    m, rows, name = intake.load_sample("XA", "MAP-XA-DEFALERTS-1")
    body = ag.alert_gaps_for("XA", b.reference["XA"], list(b.alerts) + extra, b.heartbeats, b.as_of["XA"], "2h",
                             defined_alerts=intake.normalise(m, rows, name))
    (f,) = [x for x in body["findings"] if x.get("mc") == "MC-10" and x["scope"]["sources"] == ["syn-tool"]]
    assert sorted(i for e in f["evidence"] for i in e["statement"]["refs"]) == sorted(a.alert_id for a in extra)
    assert f["counts"]["resources"] == 7 and "and 2 more" in f["title"]


def test_ag_s3_raw_upload_without_sources_is_200_with_every_capability_unavailable():
    """Owner S3 item 1: the JO shift (a raw upload, no Intake sources) gets a 200 payload, not a 404."""
    import argparse
    from cmon.web import server as srv
    store, others = srv.build(argparse.Namespace(dataset="shift", country="JO", snapshot="T2", variant="base",
                                                 roles=None, seed=42, incidents=40))
    app = srv.App(store, "shift", "JO", {**others})
    state = json.dumps(store.to_state(), sort_keys=True)
    code, body = app.handle("GET", "/api/alert-gaps", None, {"country": "JO"})
    assert code == 200 and body["schema"] == "cmon.alert-gaps/1" and body["available"] is False
    assert body["findings"] == [] and body["reason"]
    assert sorted(c["analysis"] for c in body["capabilities"]) == sorted(ag.TYPES)
    assert all(c["status"] == "unavailable" and c["reason"] == ag.NEEDS_INTAKE for c in body["capabilities"])
    noise = app.handle("GET", "/api/noise", None, {"country": "JO"})[1]
    assert (body["window"]["from"], body["window"]["to"]) == (noise["window"]["from"], noise["window"]["to"]), \
        "same reference time and default window as /api/noise"
    assert app.handle("GET", "/api/alert-gaps", None, {"country": "JO", "window": "9h"})[0] == 400
    code, csv_body = app.handle("GET", "/api/alert-gaps.csv", None, {"country": "JO"})
    assert code == 200 and csv_body["_csv"].count("\r\n") == 2  # comment row + header
    assert json.dumps(store.to_state(), sort_keys=True) == state


def test_ag_s3_raw_upload_with_intake_sources_runs_the_analysis():
    """A raw upload of XA alerts with an explicit Intake load of XA's Defined Alerts and telemetry: gap analysis runs
    (with no catalogue: no coverage or silent-rule assessment), and every rule still applies. Since D-12 the
    samples are applied only when passed explicitly."""
    from cmon.mobile_scenario import load_bundle
    b = load_bundle("T2")
    xa = [a for a in b.alerts if a.country == "XA"]
    as_of = max(a.timestamp for a in xa)  # the upload's reference time, as /api/noise
    body = ag.raw_alert_gaps("XA", xa, [], as_of, sources=ag.intake_sources("XA"))
    assert body["available"] is True and body["knowledge_basis"] == "PARTIAL"
    assert body["window"]["kind"] == "full" and body["window"]["excluded_outside_window"] == 0
    assert {f["type"] for f in body["findings"]} >= {"RULE_CONFLICT", "ENHANCEMENT"}
    assert not [f for f in body["findings"] if f["type"] in ("RULE_SILENT", "COMPONENT_UNMONITORED", "BLIND_SPOT")]
    assert all(f["assessment_class"] != "CONFIRMED_GAP" or f["type"] in ("RULE_CONFLICT", "RULE_DUPLICATE",
                                                                         "THRESHOLD_SUSPECT")
               for f in body["findings"]), "definition-only facts only"
    none = ag.raw_alert_gaps("XA", xa, [], as_of, sources={})
    assert none["available"] is False


def test_ag_s3_portal_raw_upload_gaps():
    from cmon.mobile_scenario import load_bundle
    from cmon.synthetic import generate_dataset
    from cmon.web.portal import PortalData
    jo = PortalData.from_alerts(list(generate_dataset(25, seed=7).alerts), "shift", "JO")
    g = jo.gaps({})
    assert g["available"] is False and all(c["status"] == "unavailable" for c in g["capabilities"])
    assert jo.boot()["gaps_available"] is True
    xa = PortalData.from_alerts(list(load_bundle("T2").alerts), "shift", "XA").gaps({})
    assert xa["available"] is False and not xa["findings"]  # D-12: mobile samples are not this upload's knowledge


def test_ag_s3_missing_knowledge_groups_lara_shape_and_every_finding_once():
    body = _xa()
    groups = body["missing_knowledge_groups"]
    mk = {f["finding_key"] for f in body["findings"] if f["assessment_class"] == "MISSING_KNOWLEDGE"}
    keys = [k for g in groups for k in g["finding_keys"]]
    assert sorted(keys) == sorted(mk) and len(keys) == len(set(keys)), "every MK finding in exactly one group"
    for g in groups:
        assert set(g) == {"tool", "kind", "finding_keys", "components", "conditions", "count", "recommendation"}
        assert g["kind"] in ("TOOL", "EXPORT", "NONE") and g["recommendation"]["automatic"] is False
        assert g["count"] == len(g["finding_keys"]) == sum(g["conditions"].values())
    assert [(-g["count"], g["tool"]) for g in groups] == sorted((-g["count"], g["tool"]) for g in groups)
    by = {g["tool"]: g for g in groups}
    assert by[ag.NO_TOOL]["components"] == ["mb-svc-auth"] and by[ag.NO_TOOL]["conditions"] == {"hop_1": 1}
    assert by[ag.ORPHAN_EXPORT]["kind"] == "EXPORT" and by[ag.ORPHAN_EXPORT]["conditions"] == {"orphan_rule": 2}
    assert by["net-mon"]["components"] == ["mb-net-sw01"]
    assert by[ag.INCOMPLETE_EXPORT]["conditions"] == {"definition_incomplete": 2}  # app-crash-01, ping-legacy-02
    assert len(groups) == 9  # G-B removed the array-health recovery group; G-E added the unreadable-fields export


def test_ag_s3_coverage_block():
    body = _xa()
    cov = body["coverage"]
    assert cov["layers"] == list(ag.LAYERS)
    rows = {r["application_id"]: r["cells"] for r in cov["rows"]}
    st = rows["APP-XA-MB"]["storage"]
    assert st["components"] == ["mb-stor-01"] and st["with_definition"] == 1
    assert sum(st["findings"].values()) == len({f["finding_key"] for f in body["findings"]
                                                if "mb-stor-01" in f["scope"]["resource_ids"]})
    assert rows["APP-XA-BKP"]["storage"]["with_definition"] == 0  # bk-stor-02 has no enabled rule
    assert cov["unmapped"] == {"components": ["xa-lab-srv99"], "alerts": 1}
    empty = _xa("15m")["coverage"]
    assert [r["application_id"] for r in empty["rows"]] == [r["application_id"] for r in cov["rows"]]
    assert {k: v["components"] for k, v in rows["APP-XA-MB"].items()} == \
        {k: v["components"] for k, v in {r["application_id"]: r["cells"] for r in empty["rows"]}["APP-XA-MB"].items()}
    assert _run_nocat(None)["coverage"] is None


def test_ag_s3_performance_gc_restored_signature_kept_and_20k_alerts_fast():
    """S3 item 3: per-rule scans are indexed and the cyclic GC is paused during assess (state restored)."""
    import gc
    import inspect
    import random
    import time
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from cmon.grouping import group_alerts
    from cmon.kb import kb_view
    from cmon.mobile_scenario import load_bundle
    from cmon.models import Alert
    assert {"telemetry", "as_of", "dataset_alerts"} <= set(inspect.signature(ag.assess).parameters)
    b = load_bundle("T2")
    base = [a for a in b.alerts if a.country == "XA"]
    rnd, end = random.Random(5), datetime(2026, 3, 10, 9, 45, tzinfo=timezone.utc)
    alerts = list(base) + [Alert(alert_id=f"P-{i:06d}", timestamp=end - timedelta(seconds=rnd.randrange(7200)),
                                 country="XA", resource_id=a.resource_id if rnd.random() < .6 else f"xa-p-{i % 900}",
                                 source=a.source, title=a.title, severity=a.severity, category=a.category)
                           for i, a in enumerate(rnd.choice(base) for _ in range(20000))]
    rep = SimpleNamespace(groups=group_alerts(alerts), episodes=[], assessments=[], as_of=end, country="XA")
    m, rows, name = intake.load_sample("XA", "MAP-XA-DEFALERTS-1")
    da = intake.normalise(m, rows, name)
    for state in (True, False):
        (gc.enable if state else gc.disable)()
        t = time.perf_counter()
        body = ag.assess(da, rep, kb_view(b.reference["XA"]), "2h", as_of=end, dataset_alerts=alerts)
        took = time.perf_counter() - t
        assert gc.isenabled() is state
    gc.enable()
    assert took < 5, took
    mc10 = [f for f in body["findings"] if f.get("mc") == "MC-10"]
    sm = body["summary"]
    assert sum(f["counts"]["alerts"] for f in mc10) == \
        sm["match_levels"]["ML-0"] - sm["ml0_not_linked"] - sm["ml0_recoveries_excluded"]


def test_ag_s3_kb_inventory_p1_gives_mc14_and_keeps_eol_hidden():
    """KB integration in scope: the Intake inventory (P1, assets only) adds MC-14 to missing_knowledge; no lifecycle."""
    body = _xa()
    mc14 = [m for m in body["missing_knowledge"] if m["code"] == "MC-14"]
    assert [m["refs"] for m in mc14] == [["CI-1007"]] and "xa-old-srv01" in mc14[0]["text"]
    text = json.dumps(body).lower()
    assert "eol" not in text and "lifecycle" not in text
    assert body["summary"]["by_class"] == {"MISSING_KNOWLEDGE": 18, "INSUFFICIENT_EVIDENCE": 6, "POTENTIAL_GAP": 1,
                                           "CONFIRMED_GAP": 3}


# ---- Abd scenarios-v2 (business-validation.md 6a): G-A..G-E ---------------------------------------------------
SCV2 = __import__("pathlib").Path(__file__).parents[1] / "docs/next-phase/sprint-2/validation/scenarios-v2"


def _scenario(name):
    import sys
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent / "qa_scale"))
    import run_abd
    sc = json.loads((SCV2 / name).read_text(encoding="utf-8"))
    from cmon.models import alert_from_dict
    from cmon.reference import empty_reference, reference_from_documents
    alerts = [alert_from_dict(a) for a in sc["alerts"]]
    know = sc.get("knowledge") or {}
    out = {}
    for c in sorted({a.country for a in alerts}):
        cat = run_abd._fix_catalogue(know.get("catalogue"))
        ref = reference_from_documents(c, catalogue=cat) if cat and cat.get("country") == c else empty_reference(c)
        da = run_abd.defined_items(know.get("defined_alerts"), c) if know.get("defined_alerts") else None
        out[c] = ag.alert_gaps_for(c, ref, [a for a in alerts if a.country == c], [], run_abd.ts(sc["as_of"]), "2h",
                                   defined_alerts=da, telemetry=know.get("telemetry"))
    return out


def test_ag_g_a_g_b_g_c_sc14_alerts_not_linked_recoveries_ignored_no_orphans_without_catalogue():
    body = _scenario("sc-14-maintenance-burst.json")["XA"]
    texts = json.dumps([(f["title"], f["recommendation"]["text"]) for f in body["findings"]])
    assert "add the os-agent definition" not in texts.lower() and "retirement" not in texts \
        and "Host reachable" not in texts
    (f,) = body["findings"]
    assert (f["type"], f["assessment_class"], f["subtype"]) == ("ENHANCEMENT", "INSUFFICIENT_EVIDENCE",
                                                                "alert_not_linked")
    assert "could not be linked to mw-ping-01" in f["title"] and "(same source and target)" in f["title"]
    assert f["recommendation"]["text"] == ("Supply tool rule IDs in the feed or an alert dictionary, so these alerts "
                                           "can be linked to their rules; if no listed rule applies, add the "
                                           "definition")  # Abd: both outcomes
    assert f["scope"]["rule_ids"] == [f"mw-ping-0{i}" for i in range(1, 7)]
    enh = {c["analysis"]: c for c in body["capabilities"]}["ENHANCEMENT"]
    assert {"check": "MC-9", "status": "unavailable",
            "reason": "orphan-rule check unavailable: no approved catalogue"} in enh["checks"]


def test_ag_g_a_sc15_th_disk_not_told_to_add_a_definition():
    body = _scenario("sc-15-defined-alerts-missing-thresholds.json")["XA"]
    disk = [f for f in body["findings"] if "xa-th-srv02" in f["scope"]["resource_ids"] and f["type"] == "ENHANCEMENT"]
    assert [f["subtype"] for f in disk] == ["alert_not_linked"] and disk[0]["scope"]["rule_ids"] == ["th-disk-01"]
    assert not [f for f in body["findings"] if f.get("subtype") == "orphan_rule"]


def test_ag_g_b_xa_recovery_alerts_never_alert_without_definition():
    body = _xa("24h")
    rec = {a for g in __import__("cmon.mobile_scenario", fromlist=["x"]).load_bundle("T2").alerts
           for a in [g] if a.title.lower().endswith(("back to normal",))}
    ids = {i for f in body["findings"] if f.get("subtype") == "alert_without_definition"
           for e in f["evidence"] for i in e["statement"]["refs"]}
    assert "MB-006" not in ids and "MB-025" not in ids and not ({a.alert_id for a in rec} & ids)


def test_ag_g_d_sc16_catalogue_contradictions_are_missing_knowledge():
    out = _scenario("sc-16-catalogue-contradicts-alerts.json")
    xa = out["XA"]
    kb = {f["subtype"]: f for f in xa["findings"] if f.get("mc") == "KB-CONTRADICTION"}
    db, app = kb["catalogue_category_mismatch"], kb["catalogue_monitored_by_empty"]
    assert db["scope"]["resource_ids"] == ["xa-ct-db01"] and db["assessment_class"] == "MISSING_KNOWLEDGE"
    assert "catalogue says server" in db["title"] and "as database" in db["title"] and "stale" in db["title"]
    assert "db-mon alerts on xa-ct-db01 but is not in its monitored_by" in db["missing_information"]
    assert app["scope"]["resource_ids"] == ["xa-ct-app01"] and "apm-agent observed but not in monitored_by" in \
        app["missing_information"]
    assert all(f["recommendation"]["text"].startswith("Review the catalogue entry") for f in kb.values())
    assert all(f["assessment_class"] != "CONFIRMED_GAP" for c in out.values() for f in c["findings"])
    assert not [f for f in xa["findings"] if f["type"] == "COMPONENT_UNMONITORED"]
    assert not [f for f in out["XB"]["findings"] if f.get("mc") == "KB-CONTRADICTION"], "XA catalogue not used for XB"
    cap = {c["analysis"]: c for c in xa["capabilities"]}["ENHANCEMENT"]
    assert cap["status"] == "limited" and "catalogue contradictions only" in cap["reason"]


def test_ag_g_e_sc15_every_unreadable_field_named_th_swap_not_dropped_and_r4():
    body = _scenario("sc-15-defined-alerts-missing-thresholds.json")["XA"]
    inc = {f["scope"]["rule_ids"][0]: f for f in body["findings"] if f.get("subtype") == "definition_incomplete"}
    assert sorted(inc) == ["th-cpu-01", "th-disk-01", "th-mem-01", "th-swap-01"]
    m = {k: " | ".join(f["missing_information"]) for k, f in inc.items()}
    assert "'Condition' empty" in m["th-mem-01"]
    assert "'Condition' unparseable ('> for 10m')" in m["th-disk-01"]
    assert "'Condition' non-numeric ('tool default')" in m["th-cpu-01"]
    assert "'Active' blank" in m["th-swap-01"] and "not counted as enabled or disabled" in m["th-swap-01"]
    assert "th-mem-01 threshold unknown; cannot compare with th-mem-02" in m["th-mem-01"]  # R-4
    assert all(f["assessment_class"] == "MISSING_KNOWLEDGE" for f in inc.values())
    assert not [f for f in body["findings"] if f["assessment_class"] == "CONFIRMED_GAP"]
    every = {f for x in body["findings"] for f in x["scope"]["rule_ids"]}
    assert {"th-mem-01", "th-mem-02", "th-disk-01", "th-cpu-01", "th-swap-01", "th-pct-ctl"} - every <= {"th-mem-02"}


def test_ag_g_e_intake_report_unchanged_by_unread_values():
    m, rows, name = intake.load_sample("XA", "MAP-XA-DEFALERTS-1")
    rep = intake.dry_run(m, rows, name)
    assert all("unread" not in r["provenance"] for r in rep["records_preview"])
    res = intake.normalise(m, rows, name)
    crash = next(r for r in res.loaded if r.record["tool_rule_id"] == "app-crash-01")
    assert {"field": "threshold", "column": "Condition", "value": "rises sharply"} in crash.provenance["unread"]


def test_ag_finding_keys_unique_in_every_payload():
    for body in (_xa(), _xa("24h"), _run(None), *_scenario("sc-15-defined-alerts-missing-thresholds.json").values(),
                 *_scenario("sc-14-maintenance-burst.json").values()):
        keys = [f["finding_key"] for f in body["findings"]]
        assert len(keys) == len(set(keys))


def test_ag_r3_percent_unit_comes_from_the_declared_mapping_not_the_metric_name():
    """Abd R-3: CONFIRMED 'can never fire' only when loaded knowledge (VM-UNIT in the mapping) states the unit."""
    import copy
    m, rows, name = intake.load_sample("XA", "MAP-XA-DEFALERTS-1")
    doc = copy.deepcopy(m.doc)
    del doc["value_maps"]["VM-UNIT"]["values"]["volume.used.pct"]
    for da, cls in ((intake.normalise(m, rows, name), "CONFIRMED_GAP"),
                    (intake.normalise(intake.load_mapping(doc), rows, name), "INSUFFICIENT_EVIDENCE")):
        (f,) = [x for x in _run(da)["findings"] if x.get("subtype") == "cannot_fire"]
        assert f["assessment_class"] == cls and f["scope"]["rule_ids"] == ["stor-pct-01"]


# ---- O5-gaps: the operational path reads only the window (Nour PA-1) --------------------------------------------
def _with_history(days):
    """The T2 bundle with ``days`` of synthetic history before it: copies of its alerts shifted back a day at a
    time (new IDs), so the window's contents never change and only stored history grows."""
    import dataclasses
    from datetime import timedelta
    from cmon.mobile_scenario import load_bundle
    b = load_bundle("T2")
    hist = [dataclasses.replace(a, alert_id=f"H{d}-{a.alert_id}", timestamp=a.timestamp - timedelta(days=d))
            for d in range(1, days + 1) for a in b.alerts]
    return b, hist + list(b.alerts)


@pytest.mark.parametrize("window", ["2h", "15m", "24h", "full", {"from": "2026-04-26T07:00:00Z",
                                                                 "to": "2026-04-26T09:30:00Z"}])
def test_ag_o5_gap_history_output_identical_to_full_lists(window):
    import random
    b, alerts = _with_history(3)
    random.Random(7).shuffle(alerts)
    da = intake.normalise(*intake.load_sample("XA", "MAP-XA-DEFALERTS-1"))
    full = ag.alert_gaps_for("XA", b.reference["XA"], alerts, b.heartbeats, b.as_of["XA"], window, defined_alerts=da)
    h = ag.GapHistory("XA", alerts, b.heartbeats)
    fast = ag.alert_gaps_for("XA", b.reference["XA"], h, (), b.as_of["XA"], window, defined_alerts=da)
    assert json.dumps(fast, sort_keys=True, default=str) == json.dumps(full, sort_keys=True, default=str)
    assert fast["window"]["alerts_total"] == sum(a.country == "XA" for a in alerts)


def test_ag_o5_operational_window_does_not_read_history():
    """The 2 h analysis gets only the window's alerts from a GapHistory: analyse() and assess() never see the
    stored history, whatever its size."""
    from unittest import mock
    from cmon import intelligence
    b, alerts = _with_history(5)
    h = ag.GapHistory("XA", alerts, b.heartbeats)
    seen = []
    real = intelligence.analyse
    with mock.patch.object(intelligence, "analyse", lambda a, *x, **k: (seen.append(len(a)), real(a, *x, **k))[1]):
        ag.alert_gaps_for("XA", b.reference["XA"], h, (), b.as_of["XA"], "2h")
    in_2h = [a for a in b.alerts if a.country == "XA" and b.as_of["XA"] - __import__("datetime").timedelta(hours=2) <= a.timestamp
             <= b.as_of["XA"]]
    assert seen == [len(in_2h)]


def test_ag_o5_raw_upload_route_and_portal_use_gap_history_same_payload():
    from cmon.web.portal import PortalData
    b, alerts = _with_history(2)
    rep = b.reference["XA"]
    plain = ag.raw_alert_gaps("XA", alerts, b.heartbeats, b.as_of["XA"], {"window": "2h"}, reference=rep)
    hist = ag.raw_alert_gaps("XA", ag.GapHistory("XA", alerts, b.heartbeats), (), b.as_of["XA"], {"window": "2h"},
                             reference=rep)
    assert json.dumps(hist, sort_keys=True, default=str) == json.dumps(plain, sort_keys=True, default=str)
    none = ag.raw_alert_gaps("XB", ag.GapHistory("XB", [], []), (), None, {"window": "2h"}, sources={})
    assert none["available"] is False and none["window"] is None
    assert hasattr(PortalData, "_gap_history")



def _sc07(g701_at=None):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent / "qa_scale"))
    import run_abd
    from cmon.models import alert_from_dict
    from cmon.reference import reference_from_documents
    sc = json.loads((SCV2.parent / "scenarios" / "sc-07-monitoring-gaps.json").read_text(encoding="utf-8"))
    for a in sc["alerts"]:
        if a["alert_id"] == "G7-01" and g701_at:
            a["timestamp"] = g701_at
    k = sc["knowledge"]
    return ag.alert_gaps_for("XA", reference_from_documents("XA", catalogue=run_abd._fix_catalogue(k["catalogue"])),
                             [alert_from_dict(a) for a in sc["alerts"] if a["country"] == "XA"], [],
                             run_abd.ts(sc["as_of"]), "2h", defined_alerts=run_abd.defined_items(k["defined_alerts"],
                                                                                                 "XA"),
                             telemetry=k.get("telemetry"))


def _silent(body, rule):
    return [f for f in body["findings"] if f["type"] == "RULE_SILENT" and rule in f["scope"]["rule_ids"]]


def test_ag_d11_r5_sc07_unlinked_alert_outside_breach_span_keeps_dbh_mem_confirmed():
    """Nour D-11, Abd R-5: G7-01 (08:30) is outside dbh-mem-01's breach + 5 min grace (08:01-08:17), so
    TELEMETRY-4 holds and dbh-mem-01 stays CONFIRMED as before G-A; dbh-cpu-01 is back in the os-agent summary
    for its own reason; the G-A 'could not be linked' finding stays."""
    body = _sc07()
    assert body["summary"]["by_class"]["CONFIRMED_GAP"] == 5 and body["summary"]["by_class"]["POTENTIAL_GAP"] == 0
    (mem,) = _silent(body, "dbh-mem-01")
    assert (mem["assessment_class"], mem["subtype"]) == ("CONFIRMED_GAP", "trigger_validated")
    assert "TELEMETRY-4" in {e["statement"]["code"] for e in mem["evidence"]}
    assert not [m for m in mem["missing_information"] if "unlinked" in m]
    (cpu,) = _silent(body, "dbh-cpu-01")
    assert (cpu["subtype"], cpu["scope"]["sources"], cpu["scope"]["rule_ids"]) == \
        ("silence_summary", ["os-agent"], ["dbh-cpu-01"])
    assert not [m for m in cpu["missing_information"] if "unlinked" in m]
    (link,) = [f for f in body["findings"] if f.get("subtype") == "alert_not_linked"]
    assert link["scope"]["rule_ids"] == ["dbh-cpu-01", "dbh-mem-01"]
    assert len([f for f in body["findings"] if f["type"] == "RULE_SILENT"]) == 4


def test_ag_d11_r5_sc07_variant_unlinked_alert_inside_breach_span_is_potential_with_caveat():
    body = _sc07("2026-04-20T08:10:00Z")
    (mem,) = _silent(body, "dbh-mem-01")
    assert (mem["assessment_class"], mem["confidence"]) == ("POTENTIAL_GAP", "MEDIUM")
    assert mem["title"] == ("dbh-mem-01: condition met per telemetry; no alert linked; an unlinked os-agent alert "
                            "on the same target may be its alert (no tool rule ID): supply tool rule IDs or an "
                            "alert dictionary to confirm")
    assert "TELEMETRY-4" not in {e["statement"]["code"] for e in mem["evidence"]}
    assert "dbh-mem-01: condition 4 unproven: an unlinked os-agent alert on the same target may be its alert (no " \
           "tool rule ID): supply tool rule IDs or an alert dictionary to confirm" in mem["missing_information"]
    assert body["summary"]["by_class"]["CONFIRMED_GAP"] == 4 and body["summary"]["by_class"]["POTENTIAL_GAP"] == 1
    # the grace edge: breach end 08:12 + 5 min is still inside, one minute later is not
    assert _silent(_sc07("2026-04-20T08:17:00Z"), "dbh-mem-01")[0]["assessment_class"] == "POTENTIAL_GAP"
    assert _silent(_sc07("2026-04-20T08:18:00Z"), "dbh-mem-01")[0]["assessment_class"] == "CONFIRMED_GAP"



def test_ag_d12_synthetic_xa_raw_store_gets_no_mobile_scenario_findings():
    """Tala D-12: a raw XA store or upload with no supplied knowledge falls back to "unavailable, with reason"; the
    bundled mobile Defined Alerts, assets and locations (mb-gw-01, mb-stor-01, ...) are never applied to it."""
    from cmon.briefing import build_briefing
    from cmon.grouping import group_alerts
    from cmon.synthetic import generate_dataset
    from cmon.web import server
    from cmon.web.portal import PortalData
    from cmon.workflow import IncidentStore
    import dataclasses
    xa = [dataclasses.replace(a, country="XA", alert_id=f"XA-{a.alert_id}")
          for a in generate_dataset(200, seed=11).alerts]
    store = IncidentStore(build_briefing(group_alerts(xa)))
    bodies = [server.alert_gaps_payload(store, "XA", q) for q in ({}, {"window": "2h"}, {"window": "full"})]
    bodies.append(PortalData.from_alerts(xa, "shift", "XA").gaps({}))
    bodies.append(ag.raw_alert_gaps("XA", xa, [], max(a.timestamp for a in xa)))
    for b in bodies:
        assert b["available"] is False and b["findings"] == [] and "on this dataset" in b["reason"]
        assert all(c["status"] == "unavailable" for c in b["capabilities"])
        assert "mb-" not in json.dumps(b)
    # an explicit Intake load for the dataset still runs the analysis
    loaded = ag.raw_alert_gaps("XA", xa, [], max(a.timestamp for a in xa), sources=ag.intake_sources("XA"))
    assert loaded["available"] is True
