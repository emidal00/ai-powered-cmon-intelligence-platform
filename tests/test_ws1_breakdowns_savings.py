"""WS1 noise (Tala's part): breakdown aggregator, savings estimator, CSV export, the /api/noise
composition and the portal Noise tab data. Criteria refer to Abd's ws1-noise-spec (N-x) and contracts 7."""
from datetime import datetime, timedelta, timezone

import pytest

from cmon.breakdown import UNMAPPED, aggregate, check_sums
from cmon.export import FINDING_COLUMNS, csv, guard
from cmon.intelligence import analyse
from cmon.models import Alert, Category, Severity
from cmon.savings import PLACEHOLDER, estimate
from cmon.synthetic import generate_dataset
from cmon.web.portal import PortalData
import argparse

from cmon.web.server import App, build, build_portal

T0 = datetime(2026, 3, 10, 9, 0, tzinfo=timezone.utc)


def _a(i, minute, res, src, title, sev, cat=Category.DATABASE, cc="XA"):
    return Alert(alert_id=f"A{i}", timestamp=T0 + timedelta(minutes=minute), country=cc, resource_id=res,
                 source=src, category=cat, severity=sev, title=title)


def _spec_example():
    """Spec section 3, XA alerts (B1 is XB and is analysed separately)."""
    pool = "DB connection pool exhausted"
    disk = "Disk /var above 90%"
    return [
        _a(1, 0, "xa-ex-db01", "db-mon", pool, Severity.MAJOR), _a(3, 3, "xa-ex-db01", "db-mon", pool, Severity.MAJOR),
        _a(2, 2, "xa-ex-db01", "apm-agent", pool, Severity.MAJOR),
        _a(5, 60, "xa-ex-web01", "os-agent", disk, Severity.WARNING, Category.SERVER),
        _a(7, 70, "xa-ex-web01", "os-agent", disk, Severity.WARNING, Category.SERVER),
        _a(9, 80, "xa-ex-web01", "os-agent", disk, Severity.WARNING, Category.SERVER),
        _a(11, 100, "xa-ex-pay01", "svc-mon", "Payment API unavailable", Severity.CRITICAL, Category.APPLICATION),
        _a(12, 101, "xa-ex-pay01", "svc-mon", "Payment API unavailable", Severity.CRITICAL, Category.APPLICATION),
    ]


def _groups(alerts):
    return analyse(alerts, (), None, {"XA": T0 + timedelta(hours=2)})["XA"].groups


def test_n4_spec_example_severity_and_source_by_lead_alert():
    b = aggregate([], _groups(_spec_example()), None)
    sev = {r["key"]: (r["problem_alerts"], r["problem_groups"], r["duplicates"]) for r in b["dimensions"]["severity"]["rows"]}
    assert sev == {"MAJOR": (3, 1, 2), "WARNING": (3, 3, 0), "CRITICAL": (2, 1, 1)}
    src = {r["key"]: (r["problem_groups"], r["duplicates"]) for r in b["dimensions"]["source"]["rows"]}
    assert src == {"db-mon": (1, 1), "apm-agent": (0, 1), "os-agent": (3, 0), "svc-mon": (1, 1)}
    assert b["totals"] == {"problem_alerts": 8, "problem_groups": 5, "duplicates": 3, "recovery_alerts": 0}
    assert check_sums(b) == []


def test_n4_no_kb_application_unmapped_and_marked_not_additive():
    b = aggregate([], _groups(_spec_example()), None)
    app = b["dimensions"]["application"]
    assert [r["key"] for r in app["rows"]] == [UNMAPPED] and app["additive"] is False and "Knowledge Base" in app["note"]


def test_n4_application_overlap_counts_in_each_and_is_flagged():
    kb = {"available": True, "components": [{"resource_id": "xa-ex-db01", "application_ids": ["APP-A", "APP-B"]}]}
    app = aggregate([], _groups(_spec_example()), kb)["dimensions"]["application"]
    rows = {r["key"]: r["problem_alerts"] for r in app["rows"]}
    assert rows == {"APP-A": 3, "APP-B": 3, UNMAPPED: 5} and "not additive" in app["note"]


@pytest.mark.parametrize("snapshot,variant,cc", [("T1", "base", "XA"), ("T2", "base", "XA"), ("T2", "base", "XB"), ("T2", "V-IMPACT-HI", "XA")])
def test_n4_every_additive_dimension_sums_on_the_scenario(snapshot, variant, cc):
    n = PortalData.from_mobile(snapshot, variant, cc).noise({"window": "full"})
    for b in (n["breakdowns"]["with_kb"], n["breakdowns"]["without_kb"]):
        assert check_sums(b) == []
    assert n["breakdowns"]["without_kb"]["totals"]["problem_alerts"] == n["summary"]["problem_alerts"]


def test_n10_ratio_na_when_no_problem_alerts():
    b = aggregate([], [], None)
    assert b["totals"]["problem_alerts"] == 0 and all(not d["rows"] for d in b["dimensions"].values())


def test_findings_attributed_by_group_lead():
    gs = _groups(_spec_example())
    web = [g.group_id for g in gs if g.resource_id == "xa-ex-web01"]
    f = {"type": "REPETITIVE", "scope": {"group_ids": web, "resource_ids": ["xa-ex-web01"]}}
    rows = {r["key"]: r["findings"]["REPETITIVE"] for r in aggregate([f], gs, None)["dimensions"]["source"]["rows"]}
    assert rows["os-agent"] == 1 and rows["db-mon"] == 0


def test_n11_savings_formula_and_assumptions_echoed():
    s = estimate({"problem_alerts": 8, "problem_groups": 5})
    assert (s["alerts_avoided_review"], s["minutes_saved"]) == (3, 9.0)
    assert s["assumptions"]["source"] == PLACEHOLDER and s["tag"] == "synthetic test result"
    assert s["label"] == "DERIVED" and s["kind"] == "Estimate" and "cost_saved" not in s
    c = estimate({"problem_alerts": 8, "problem_groups": 5}, {"minutes_per_alert_review": "3", "cost_per_hour": "60", "currency": "XYZ"})
    assert c["cost_saved"] == 9.0 and c["assumptions"]["currency"] == "XYZ"
    assert estimate({"problem_alerts": 8, "problem_groups": 5, "review_actions": 2})["alerts_avoided_review"] == 6
    for bad in ({"minutes_per_alert_review": -1}, {"cost_per_hour": "abc"}):
        with pytest.raises(ValueError):
            estimate({"problem_alerts": 1, "problem_groups": 1}, bad)


def test_n18_csv_columns_order_and_injection_guard():
    f = {"finding_id": "x-1", "finding_key": "x", "module": "noise", "type": "STORM", "country": "XA", "title": "=HYPERLINK(1)",
         "confidence": "HIGH", "method": "RULE-BASED", "assessment_class": None,
         "scope": {"application_ids": [], "resource_ids": ["r1", "r2"], "sources": ["+s"], "group_ids": [], "rule_ids": []},
         "recommendation": {"text": "-review", "action_kind": "review", "automatic": False}, "evidence": [{"ref": "@a1"}], "knowledge_basis": "NONE"}
    text = csv([f], "XA", {"preset": "2h", "from": "a", "to": "b"})
    lines = text.split("\r\n")
    assert lines[0] == "# country XA; window 2h a to b" and lines[1] == ",".join(FINDING_COLUMNS)
    assert "'=HYPERLINK(1)" in lines[2] and "r1;r2" in lines[2] and "'+s" in lines[2] and "'-review" in lines[2] and "'@a1" in lines[2]
    assert guard("\tx") == "'\tx" and guard(None) == ""


def _app(dataset="mobile", country="XA"):
    args = argparse.Namespace(dataset=dataset, country=country, snapshot="T2", variant="base", roles=None, seed=42, incidents=40)
    store, others = build(args)
    return App(store, args.dataset, country, others, portal=build_portal(args, store))


def test_api_noise_composes_engine_breakdowns_savings_and_capabilities():
    st, body = _app().handle("GET", "/api/noise", None, {"country": "XA"})
    assert st == 200 and body["schema"] == "cmon.noise/1" and body["window"]["preset"] == "2h" and body["window"]["defaulted"]
    assert body["findings"] and body["engine"] == "merged" and body["capabilities"]
    assert check_sums(body["breakdowns"]["with_kb"]) == [] and body["savings"]["assumptions"]["source"] == PLACEHOLDER
    assert sum(body["summary"]["by_type"].values()) == len(body["findings"])  # N-2


def test_api_noise_scope_window_errors_and_csv():
    app = _app()
    assert app.handle("GET", "/api/noise", None, {})[0] == 400
    assert app.handle("GET", "/api/noise", None, {"country": "XB"})[0] == 404
    assert app.handle("GET", "/api/noise", None, {"country": "XA", "window": "7m"})[0] == 400
    assert app.handle("GET", "/api/noise", None, {"country": "XA", "from": "2026-03-10T09:00:00Z", "to": "2026-03-10T08:00:00Z"})[0] == 400
    assert app.handle("GET", "/api/noise", None, {"country": "XA", "minutes_per_alert_review": "-3"})[0] == 400
    st, body = app.handle("GET", "/api/noise.csv", None, {"country": "XA"})
    assert st == 200 and body["_csv"].startswith("# country XA; window 2h")
    assert app.handle("POST", "/api/noise.csv", {}, {"country": "XA"})[0] == 405


def test_n16_uploaded_defaults_to_whole_dataset_and_no_kb_unmapped():
    st, body = _app("shift", "JO").handle("GET", "/api/noise", None, {"country": "JO"})
    assert st == 200 and body["mode"] == "uploaded" and body["window"] is None and body["breakdowns"]["with_kb"] is None
    assert [r["key"] for r in body["breakdowns"]["without_kb"]["dimensions"]["application"]["rows"]] == [UNMAPPED]
    cap = {c.get("analysis") or c.get("name"): c["status"] for c in body["capabilities"]}
    assert cap  # rendered by the capabilities panel


def test_n14_short_window_no_alerts():
    n = PortalData.from_mobile("T2", "base", "XA").noise({"window": "15m"})
    assert n["empty"] and n["message"] == "No alerts in window" and n["breakdowns"]["without_kb"]["totals"]["problem_alerts"] == 0


def test_n15_shuffled_input_identical_noise_payload():
    al = list(generate_dataset(25, seed=7).alerts)
    a = PortalData.from_alerts(al, "shift", "JO").noise({})
    b = PortalData.from_alerts(list(reversed(al)), "shift", "JO").noise({})
    assert a == b


def test_portal_samples_withhold_other_country_rows():
    s = PortalData.from_mobile("T2", "base", "XA").samples()
    import json
    assert "XB" not in json.dumps(s).replace('"XB-', "")
    assert any(x.get("withheld_other_country_rows") for x in s["samples"])


def test_preview_embeds_noise_for_every_preset():
    b = PortalData.from_mobile("T2", "base", "XA").boot(mode="preview")
    assert set(b["noise"]) == {"default", "full", "15m", "30m", "1h", "2h", "24h"} and b["data_mode"] == "operational"


def test_adam_ruling_component_unmapped_without_kb_and_same_totals_both_halves():
    n = PortalData.from_mobile("T2", "base", "XA").noise({"window": "full"})
    bw, bk = n["breakdowns"]["without_kb"], n["breakdowns"]["with_kb"]
    assert [r["key"] for r in bw["dimensions"]["component"]["rows"]] == [UNMAPPED]
    assert bw["totals"] == bk["totals"] and check_sums(bw) == [] and check_sums(bk) == []
    assert len(bk["dimensions"]["component"]["rows"]) > 1


def test_adam_ruling_with_kb_null_when_basis_none():
    n = PortalData.from_alerts(list(generate_dataset(25, seed=7).alerts), "shift", "JO").noise({})
    assert n["knowledge_basis"] == "NONE" and n["breakdowns"]["with_kb"] is None


def test_gaps_tab_data_mobile_and_unavailable_reason_for_raw():
    g = PortalData.from_mobile("T2", "base", "XA").gaps({})
    assert g["available"] and g["schema"] == "cmon.alert-gaps/1" and all(f["assessment_class"] for f in g["findings"])
    r = PortalData.from_alerts(list(generate_dataset(25, seed=7).alerts), "shift", "JO").gaps({})
    assert r["available"] is False and "Defined Alerts" in r["reason"]


def test_noise_candidate_split_reconciles():
    n = PortalData.from_mobile("T2", "base", "XA").noise({})
    s = n["summary"]
    if "noise_findings" in s:
        assert s["noise_findings"] == sum(1 for f in n["findings"] if f.get("noise_candidate") is not False)
        assert s["self_recovered"]["within_call_or_protected"] == sum(
            1 for f in n["findings"] if f["type"] == "SELF_RECOVERED" and f.get("noise_candidate") is False)


def test_b1_savings_exclude_duplicates_inside_active_incidents():
    """B-1 (Adam, adopted): DUPLICATE findings with noise_candidate false are incident evidence; their
    collapsed alerts do not count as savings and the excluded number is stated."""
    from cmon.savings import excluded_duplicates
    fs = [{"type": "DUPLICATE", "noise_candidate": False, "scope": {"group_ids": ["g1"]}},      # 4 alerts -> 3
          {"type": "DUPLICATE", "noise_candidate": True, "scope": {"group_ids": ["g2"]}},       # counted
          {"type": "SELF_RECOVERED", "noise_candidate": False, "scope": {"group_ids": ["g2"]}},  # not a duplicate
          {"type": "DUPLICATE", "noise_candidate": False, "scope": {}, "value": 2}]              # no group id: value
    ex = excluded_duplicates(fs, {"g1": 4, "g2": 3})
    assert ex == {"excluded_duplicates": 5, "excluded_findings": 2}
    s = estimate({"problem_alerts": 10, "problem_groups": 3, **ex})          # P - G = 7; 7 - 5 = 2
    assert s["alerts_avoided_review"] == 2 and s["minutes_saved"] == 6.0
    assert s["excluded"]["text"] == "5 duplicates inside active incidents not counted"
    assert "duplicates inside active incidents" in s["formula"]
    assert estimate({"problem_alerts": 4, "problem_groups": 1, "excluded_duplicates": 9})["alerts_avoided_review"] == 0
    plain = estimate({"problem_alerts": 10, "problem_groups": 3})
    assert plain["alerts_avoided_review"] == 7 and plain["excluded"]["duplicates"] == 0 and plain["formula"].startswith("(P - G) x")
    with pytest.raises(ValueError):
        estimate({"problem_alerts": 1, "problem_groups": 1, "excluded_duplicates": -1})


def test_b1_sc01_all_duplicates_inside_a_call_give_zero_minutes():
    """Abd's SC-01 view: every XA T2 duplicate sits inside the active CALL situation (Omar flags them
    noise_candidate false), so savings exclude all 6 and estimate 0 minutes. Variant: unflag them and the
    same data gives 6 alerts avoided, so the flag, not the data, drives the answer."""
    pd = PortalData.from_mobile("T2", "base", "XA")
    d = pd.noise({"window": "full"})
    dup = [f for f in d["findings"] if f["type"] == "DUPLICATE"]
    t = d["breakdowns"]["without_kb"]["totals"]
    assert dup and all(f["noise_candidate"] is False for f in dup) and t["duplicates"] == 6
    assert d["savings"]["excluded"]["duplicates"] == 6 and d["savings"]["excluded"]["findings"] == len(dup)
    assert d["savings"]["alerts_avoided_review"] == 0 and d["savings"]["minutes_saved"] == 0
    assert d["savings"]["excluded"]["text"] == "6 duplicates inside active incidents not counted"
    engine = pd.providers["noise_view"]

    def unflagged(*a, **k):
        out = dict(engine(*a, **k))
        out["findings"] = [{**f, "noise_candidate": True} if f["type"] == "DUPLICATE" else f for f in out["findings"]]
        return out
    pd.providers["noise_view"] = unflagged
    v = pd.noise({"window": "full"})["savings"]
    assert v["excluded"]["duplicates"] == 0 and v["alerts_avoided_review"] == 6 and v["minutes_saved"] == 18.0


def test_noise_capabilities_use_the_analysis_key():
    """Contracts 7.2: every capability carries 'analysis' (never 'name'), including the ones the portal adds."""
    caps = PortalData.from_mobile("T2", "base", "XA").noise({})["capabilities"]
    assert caps and all("analysis" in c and "name" not in c for c in caps)
    assert {"breakdown country component source severity", "savings estimate"} <= {c["analysis"] for c in caps}


def test_gaps_confirmed_card_states_the_current_rule():
    """Zain/Adam: the Confirmed gap KPI definition follows the current classification rule."""
    from cmon.web.portal import render_portal
    html = render_portal(PortalData.from_mobile("T2", "base", "XA").boot())
    assert "Proven from rule definitions or validated telemetry, with every relevant tool export supplied." in html
    assert "Documented knowledge plus corroborating evidence" not in html


def test_gaps_defined_alerts_fired_uses_enabled_denominator():
    """Zain: 'Defined alerts fired N of M' divides by the engine's definitions_enabled (13 enabled of 14 loaded
    on XA T2). The page reads that field; the rendered value is checked in tests/e2e/gaps_flow.js."""
    from cmon.web.portal import render_portal
    pd = PortalData.from_mobile("T2", "base", "XA")
    s = pd.gaps({})["summary"]
    assert s["definitions_enabled"] < s["definitions"]          # the case that exposed the wrong denominator
    html = render_portal(pd.boot())
    assert "${s.definitions_fired ?? 0} of ${s.definitions_enabled ?? s.definitions}" in html
    assert "${s.definitions_fired ?? 0} of ${s.definitions}`" not in html


def _csv_rows(text):
    import csv as _c
    import io
    rows = list(_c.reader(io.StringIO(text)))
    return rows[0][0], rows[2:]


def test_d9_gaps_csv_honours_and_states_filters():
    """D-9 (Nour): /api/alert-gaps.csv exports exactly the filtered findings, states the filter, 400 on unknown."""
    app = _app()
    st, full = app.handle("GET", "/api/alert-gaps", None, {"country": "XA"})
    n = len(full["findings"])
    conf = sum(f["assessment_class"] == "CONFIRMED_GAP" for f in full["findings"])
    st, body = app.handle("GET", "/api/alert-gaps.csv", None, {"country": "XA", "class": "CONFIRMED_GAP"})
    comment, rows = _csv_rows(body["_csv"])
    assert st == 200 and len(rows) == conf and 0 < conf < n
    assert comment.startswith("# country XA; window 2h") and comment.endswith(
        f"; filter: classification=CONFIRMED_GAP type=all confidence=all; {conf} of {n} findings")
    assert all(r[8] == "CONFIRMED_GAP" for r in rows)  # assessment_class column, order unchanged
    comment, rows = _csv_rows(app.handle("GET", "/api/alert-gaps.csv", None, {"country": "XA"})[1]["_csv"])
    assert len(rows) == n and comment.endswith(f"; filter: none; {n} of {n} findings")
    high = sum(f["confidence"] == "HIGH" for f in full["findings"])
    assert len(_csv_rows(app.handle("GET", "/api/alert-gaps.csv", None, {"country": "XA", "confidence": "HIGH"})[1]["_csv"])[1]) == high
    for bad in ({"cls": "CONFIRMED_GAP"}, {"classification": "CONFIRMED_GAP"}, {"class": "CONFIRMED"}, {"confidence": "high"}):
        st, err = app.handle("GET", "/api/alert-gaps.csv", None, {"country": "XA", **bad})
        assert st == 400 and "error" in err, bad


def test_d9_noise_csv_honours_and_states_filters():
    app = _app()
    st, full = app.handle("GET", "/api/noise", None, {"country": "XA", "window": "full"})
    src = sorted({s for f in full["findings"] for s in f["scope"]["sources"]})[0]
    want = [f for f in full["findings"] if src in f["scope"]["sources"]]
    st, body = app.handle("GET", "/api/noise.csv", None, {"country": "XA", "window": "full", "source": src})
    comment, rows = _csv_rows(body["_csv"])
    assert st == 200 and len(rows) == len(want) < len(full["findings"])
    assert comment.endswith(f"; filter: source={src} severity=all application=all; {len(want)} of {len(full['findings'])} findings")
    assert sorted(r[0] for r in rows) == sorted(f["finding_id"] for f in want)
    st, body = app.handle("GET", "/api/noise.csv", None, {"country": "XA", "window": "full", "application": "UNMAPPED"})
    assert st == 200 and len(_csv_rows(body["_csv"])[1]) == sum(not f["scope"]["application_ids"] for f in full["findings"])
    sev = {g["group_id"]: g["severity"] for g in full["groups"]}
    crit = [f for f in full["findings"] if "CRITICAL" in {sev.get(g) for g in f["scope"]["group_ids"]}]
    assert len(_csv_rows(app.handle("GET", "/api/noise.csv", None, {"country": "XA", "window": "full", "severity": "CRITICAL"})[1]["_csv"])[1]) == len(crit)
    assert _csv_rows(app.handle("GET", "/api/noise.csv", None, {"country": "XA"})[1]["_csv"])[0].endswith("findings") 
    st, err = app.handle("GET", "/api/noise.csv", None, {"country": "XA", "sources": src})
    assert st == 400 and "unknown parameter" in err["error"]


def test_s1_no_cost_while_minutes_are_the_placeholder():
    """S-1 (Abd): a cost per hour on the placeholder minutes gives no cost (no cost before the D10 baseline);
    the note says what is needed. Measured minutes supplied with the rate give the cost."""
    from cmon.savings import COST_NEEDS_MINUTES
    p = estimate({"problem_alerts": 8, "problem_groups": 5}, {"cost_per_hour": "60", "currency": "XYZ"})
    assert "cost_saved" not in p and p["cost_note"] == COST_NEEDS_MINUTES
    assert p["cost_note"] == "Cost: enter the measured triage minutes (D10) first"
    assert p["assumptions"]["source"] == PLACEHOLDER and p["assumptions"]["cost_source"].startswith("withheld")
    assert "cost" not in p["formula"] and p["minutes_saved"] == 9.0, "time estimate unchanged"
    m = estimate({"problem_alerts": 8, "problem_groups": 5}, {"minutes_per_alert_review": "4", "cost_per_hour": "60"})
    assert m["cost_saved"] == 12.0 and "cost_note" not in m and m["assumptions"]["source"] == "supplied"
    assert "cost_saved" not in estimate({"problem_alerts": 8, "problem_groups": 5}) and "cost_note" not in estimate({"problem_alerts": 8, "problem_groups": 5})


def test_s2_savings_labelled_as_a_floor_and_arithmetic_unchanged():
    """S-2 (Abd): storm and flapping consolidation are not counted, so the estimate says it is a floor.
    Wording only: the numbers are the same as before."""
    from cmon.savings import FLOOR
    s = estimate({"problem_alerts": 8, "problem_groups": 5})
    assert s["scope"] == FLOOR == "Estimated floor: duplicates only; storm and flapping consolidation not yet counted"
    assert (s["alerts_avoided_review"], s["minutes_saved"], s["hours_saved"]) == (3, 9.0, 0.15)
