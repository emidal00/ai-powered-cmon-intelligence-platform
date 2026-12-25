"""Nour QA: run Abd's business validation scenarios (docs/next-phase/sprint-2/validation/scenarios) on the engine
and print the actual results beside his expectations. No engine change: sc-07's 'Tool' column is renamed to
'Alert Source' in a copy before intake, as the coordinator instructed.

    PYTHONPATH=src python tests/qa_scale/run_abd.py <scenario dir> [--out actual.json]
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from cmon import alert_gaps, intake, noise
from cmon.intelligence import analyse
from cmon.models import alert_from_dict, heartbeat_from_dict
from cmon.reference import empty_reference, reference_from_documents
from cmon.window import AnalysisWindow, apply, outside_window_recoveries, parse_window

import cmon as _cmon
MAPPING = Path(_cmon.__file__).parent / "fixtures" / "intake" / "XA" / "mappings" / "MAP-XA-DEFALERTS-1.json"


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def window(name: str, as_of: datetime, first: datetime):
    m = re.match(r"custom (\d\d:\d\d)Z-(\d\d:\d\d)Z", name)
    if m:
        day = as_of.strftime("%Y-%m-%d")
        return AnalysisWindow(ts(f"{day}T{m.group(1)}:00Z"), ts(f"{day}T{m.group(2)}:00Z"), None), \
            {"from": f"{day}T{m.group(1)}:00Z", "to": f"{day}T{m.group(2)}:00Z"}
    if name in ("whole", "full"):
        return AnalysisWindow(first, as_of, None), None
    return parse_window({"window": name}, as_of), {"window": name}


def defined_items(da, country):
    if not da:
        return None
    rows = [{("Alert Source" if k == "Tool" else k): v for k, v in r.items()} for r in da["rows"]]
    import csv
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    m = intake.load_mapping(json.loads(MAPPING.read_text()))
    res = intake.normalise(m, intake.read_rows(buf.getvalue(), "csv"), "abd-scenario")
    return res


FIXES: list[str] = []


def _fix_catalogue(cat):
    """Runner adaptation (reported to Abd): a scenario value the catalogue schema rejects is mapped to the
    nearest allowed value in a copy, and the change is listed in the output."""
    if not cat:
        return cat
    from cmon.reference import DEPENDENCY_TYPES, ROLES
    cat = json.loads(json.dumps(cat))
    for comp in cat.get("components", []):
        if comp.get("role") not in ROLES:
            new = {"db_host": "os_host"}.get(comp["role"], "other")
            FIXES.append(f"{cat['country']} {comp['resource_id']}: role {comp['role']!r} -> {new!r}")
            comp["role"] = new
    for d in cat.get("dependencies", []):
        if d.get("type") not in DEPENDENCY_TYPES:
            FIXES.append(f"{cat['country']} {d['from']}->{d['to']}: type {d['type']!r} not allowed; kept out")
    cat["dependencies"] = [d for d in cat.get("dependencies", []) if d.get("type") in DEPENDENCY_TYPES]
    return cat


def compact_noise(b):
    s = b["summary"]
    return {"summary": {k: s.get(k) for k in ("alerts", "problem_alerts", "recovery_alerts", "problem_groups",
                                               "recovery_groups", "duplicates", "episodes", "situations", "line",
                                               "noise_findings", "message")}
            | {"grouping_reduction": (s.get("grouping_reduction") or {}).get("text"),
               "situation_reduction": (s.get("situation_reduction") or {}).get("text"),
               "alerts_per_situation": s.get("alerts_per_situation")},
            "by_type": s.get("by_type"),
            "findings": [{"type": f["type"], "components": f["scope"]["resource_ids"], "value": f.get("value"),
                          "confidence": f["confidence"], "noise_candidate": f.get("noise_candidate"),
                          # every referenced alert (B-9: an earlier [:12] cap here was a QA-runner truncation, not the engine)
                          "alerts": sorted({e.get("ref") for e in f.get("evidence", []) if e.get("ref")}),
                          "title": f["title"][:160], "recommendation": f["recommendation"]["text"][:160]}
                         for f in b["findings"]],
            "capabilities": {c.get("analysis"): c["status"] for c in b.get("capabilities", [])},
            "unpaired_recoveries": [x.get("text") for x in b.get("unpaired_recoveries") or []],
            "missing_knowledge": [m.get("text", m)[:140] if isinstance(m, dict) else str(m)[:140]
                                  for m in b.get("missing_knowledge", [])]}


def compact_gaps(b):
    return {"window": {k: (b.get("window") or {}).get(k) for k in ("preset", "from", "to")},
            "by_type": (b.get("summary") or {}).get("by_type"), "by_class": (b.get("summary") or {}).get("by_class"),
            "findings": [{"type": f["type"], "class": f["assessment_class"], "confidence": f["confidence"],
                          "subtype": f.get("subtype"), "components": f["scope"]["resource_ids"],
                          "rules": f["scope"].get("rule_ids"), "title": f["title"][:170],
                          "recommendation": f["recommendation"]["text"][:140], "action_kind": f["recommendation"]["action_kind"],
                          "potential_impact": f["potential_impact"]["text"][:120],
                          "missing_information": [m[:120] for m in f["missing_information"]]} for f in b["findings"]],
            "capabilities": {c.get("analysis"): c["status"] for c in b.get("capabilities", [])},
            "unpaired_recoveries": [x.get("text") for x in b.get("unpaired_recoveries") or []],
            "missing_knowledge": [m.get("text", m)[:140] if isinstance(m, dict) else str(m)[:140]
                                  for m in b.get("missing_knowledge", [])]}


def run_one(alerts_raw, know, as_of, windows):
    alerts = [alert_from_dict(a) for a in alerts_raw]
    beats = [heartbeat_from_dict(h) for h in (know.get("heartbeats") or [])]
    out = {}
    for c in sorted({a.country for a in alerts}):
        ca = [a for a in alerts if a.country == c]
        bc = [h for h in beats if h.country == c]
        cat = _fix_catalogue(know.get("catalogue"))
        ref = reference_from_documents(c, catalogue=cat) if cat and cat.get("country") == c else empty_reference(c)
        first = min(a.timestamp for a in ca)
        for w in windows:
            win, q = window(w, as_of, first)
            kept, kb, echo = apply(ca, bc, win, win.end)
            if kept:
                rep = analyse(kept, kb, {c: ref}, {c: win.end}, coverage_start={c: win.start})[c]
                echo["recoveries_problem_outside_window"] = outside_window_recoveries(
                    rep.groups, [a for a in ca if not win.contains(a.timestamp)], win)
                nb = noise.assess(rep, ref, heartbeats=kb or None, window=echo)
            else:
                nb = noise.empty(c, echo)
            r = {"noise": compact_noise(nb),
                 "recoveries_problem_outside_window": [x["text"] for x in echo.get("recoveries_problem_outside_window", [])]}
            da = defined_items(know.get("defined_alerts"), c) if know.get("defined_alerts") else None
            gb = alert_gaps.alert_gaps_for(c, ref, ca, bc, as_of if q is None or "window" in (q or {}) else win.end, q,
                                           mode="uploaded" if q is None else "operational", defined_alerts=da,
                                           telemetry=know.get("telemetry"))
            r["alert_gaps"] = compact_gaps(gb)
            out[f"{c} {w}"] = r
    return out


SINF = Path(_cmon.__file__).parent / "fixtures" / "intake" / "XA" / "mappings" / "MAP-XA-SINF-1.json"


def run_intake(sc: dict) -> dict:
    """SC-09: dry run of the raw CSV through MAP-XA-SINF-1, then analysis of the accepted rows (whole dataset)."""
    m = intake.load_mapping(json.loads(SINF.read_text()))
    raw = sc["raw_csv"] if isinstance(sc["raw_csv"], str) else "\n".join(sc["raw_csv"]) + "\n"
    r = intake.normalise(m, intake.read_rows(raw, "csv"), "sc-09.csv")
    dry = {"rows_read": len(r.rows), "accepted": len(r.loaded), "refused": len(r.refused),
           "accepted_rows": {x.record.get("alert_id"): {k: x.record.get(k) for k in
                                                         ("resource_id", "severity", "category", "timestamp")}
                             for x in r.loaded},
           "refused_rows": {x.row_ref: list(x.reasons) for x in r.refused}}
    alerts = [intake.alert_dict(x) for x in r.records()]
    out = {"intake_dry_run": dry}
    if alerts:
        out.update(run_one(alerts, sc.get("knowledge") or {}, ts(sc.get("as_of") or "2026-04-21T09:00:00Z"), ["whole"]))
    return out


def main(d: Path):
    res = {}
    for f in sorted(d.glob("sc-*.json")):
        sc = json.loads(f.read_text())
        sid = sc["scenario_id"]
        if sid == "SC-08":
            s1 = json.loads((d / "sc-01-db-outage-cascade.json").read_text())
            s7 = json.loads((d / "sc-07-monitoring-gaps.json").read_text())
            k7 = s7["knowledge"]
            res[sid] = {"a (sc-01, no KB)": run_one(s1["alerts"], {}, ts(s1["as_of"]), ["2h"]),
                        "b (sc-07, no telemetry)": run_one(s7["alerts"], {**k7, "telemetry": None}, ts(s7["as_of"]), ["2h"]),
                        "c (sc-07, no catalogue, no Defined Alerts)": run_one(
                            s7["alerts"], {"telemetry": k7.get("telemetry")}, ts(s7["as_of"]), ["2h"])}
            continue
        if sid == "SC-09":  # v2: the raw CSV goes through the intake path (MAP-XA-SINF-1), then the engine
            res[sid] = run_intake(sc)
            continue
        res[sid] = run_one(sc["alerts"], sc.get("knowledge") or {}, ts(sc["as_of"]), sc["windows_to_run"])
        if sid == "SC-12":  # v2: output must be identical under 3 seeded shuffles of the input
            import random
            base = json.dumps(res[sid], sort_keys=True, default=str)
            diffs = []
            for seed in (1, 2, 3):
                al = list(sc["alerts"])
                random.Random(seed).shuffle(al)
                other = json.dumps(run_one(al, sc.get("knowledge") or {}, ts(sc["as_of"]), sc["windows_to_run"]),
                                   sort_keys=True, default=str)
                diffs.append({"seed": seed, "identical": other == base})
            res[sid]["_shuffle_check"] = diffs
    res["_runner_adaptations"] = sorted(set(FIXES))
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    txt = json.dumps(main(a.dir), indent=1, default=str)
    (a.out.write_text(txt) if a.out else print(txt))
