"""Nour QA: ambiguous, incomplete and misleading alerts (v2 item 3); complements Abd's sc-09..sc-16.

Every case goes through the real upload path: CSV rows in an invented tool format ("PulseMon export"),
then a cmon.mapping/1 document, intake.normalise (row refusal with reasons, duplicate keys),
alert_from_dict, analyse() and noise.assess().

EXPECT was written from ws1-noise-spec, the intake rules and Adam's R1.20 ruling BEFORE any run on
the integrated build. Each result is judged:
  CORRECT          the expected outcome
  SAFELY_DEGRADED  not the ideal outcome, but nothing wrong is asserted and the reason is visible
  WRONG            a wrong finding, a lost alert, a crash, or a confident claim the data does not support
  SPEC_GAP         the spec does not decide; the behaviour is recorded for Abd and Adam

Usage: PYTHONPATH=src python tests/qa_ops/edge_cases.py [--out results.json]
Synthetic data only: invented country QE, resources, tool and titles; no IP addresses.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import random
from datetime import datetime, timedelta, timezone

from cmon import intake, noise, window
from cmon.intelligence import analyse
from cmon.models import alert_from_dict
from cmon.reference import empty_reference

C = "QE"
AS_OF = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
COLS = ["EvtRef", "Raised", "Node", "Origin", "Layer", "Prio", "Text", "Phase"]


def _f(field, col, transform="trim", args=(), vm=None, default=None, req="MIN"):
    return {"cmon_field": field, "required": req, "source_field": col, "transform": transform, "args": list(args),
            "value_map_id": vm, "default": default, "if_absent": "REFUSE_ROW" if req == "MIN" else "VISIBLE"}


MAPPING = {
    "schema": "cmon.mapping/1",
    "header": {"mapping_id": "MAP-QE-PULSE-QA", "source_kind": "actual_alerts", "country": C, "version": 1,
               "source_system": "PulseMon (synthetic)", "source_format": "csv",
               "source_document": "PulseMon event export (synthetic)", "source_document_version": "qa-1",
               "row_meaning": "one alert event", "date_format": "YYYY-MM-DD HH:mm:ss", "time_zone": "+00:00",
               "list_separator": ";", "submitted_by_role": "analyst", "validated_by_role": "application owner",
               "approved_by_role": "knowledge owner", "status": "DRAFT"},
    "value_maps": {
        "VM-PRIO": {"field": "severity", "values": {"P1": "CRITICAL", "P2": "MAJOR", "P3": "MINOR", "P4": "WARNING",
                                                    "P5": "INFO"}, "unlisted": "REFUSE"},
        "VM-PHASE": {"field": "state", "values": {"RAISE": "PROBLEM", "CLEAR": "OK"}, "unlisted": "REFUSE"}},
    "fields": [_f("alert_id", "EvtRef"), _f("timestamp", "Raised", "to_utc", ["YYYY-MM-DD HH:mm:ss", "+00:00"]),
               _f("country", None, "constant", default=C), _f("resource_id", "Node", "lower"),
               _f("source", "Origin", "lower"), _f("category", "Layer", "lower"),
               _f("severity", "Prio", "upper", vm="VM-PRIO"), _f("title", "Text"),
               _f("state", "Phase", "upper", vm="VM-PHASE", req="OPT")]}

EXPECT = {
    "E1 missing fields": "A row without Text, Node or Raised, or with an unlisted priority, is refused with a reason "
                         "naming the field; the other rows load. Nothing is invented or silently dropped.",
    "E2 inconsistent severities": "MINOR, MAJOR then CRITICAL re-notifications of one condition within 5 min form one "
                                  "group (DUPLICATE value 2); the episode is never a FALSE_POSITIVE_CANDIDATE although it "
                                  "recovers in 4 min (max severity CRITICAL).",
    "E3 recovery without problem": "A CLEAR with no RAISE in the data counts as a recovery alert (R=1, P=0); no "
                                   "SELF_RECOVERED and no FP candidate.",
    "E4 look-alike titles": "'Interface Gi1/0/1 down' vs 'Interface Gi1/0/2 down' on one switch, and '/var' vs '/data' "
                            "filesystem alerts on one host, are different conditions: 4 groups, no DUPLICATE.",
    "E5 clock skew and order": "Shuffled input gives identical findings. A CLEAR stamped 1 min before its RAISE does not "
                               "close it (no SELF_RECOVERED). An alert stamped after as_of is excluded, not analysed.",
    "E6 duplicate IDs": "Two rows with the same EvtRef are both refused (DUPLICATE_KEY, MR-7); on the JSON engine path a "
                        "duplicate alert_id raises an error. Never silently merged.",
    "E7 unknown source": "An alert from an unknown tool ('mysteryprobe') is analysed like any other (DUPLICATE 1); "
                         "nothing claims the tool is approved or monitors the resource.",
    "E8 casing and languages": "'DISK USAGE HIGH' and 'disk usage high' within 2 min group together (DUPLICATE). "
                               "'Mémoire élevée' and 'Speicher hoch' stay separate and keep their accents.",
    "E9 near-threshold storms": "19 problem alerts in 4 min: no STORM. 20 within 299 s: one STORM value 20. 20 over 301 s: "
                                "no STORM. 20 over exactly 300 s: SPEC_GAP, behaviour recorded.",
    "E10 flapping at the boundaries": "3 cycles, first recovery exactly at as_of - 60:00: FLAPPING, value 3 (inclusive, "
                                      "timed by recovery). First recovery at as_of - 60:01: no FLAPPING. 2 cycles: no "
                                      "FLAPPING.",
}


class Rows:
    def __init__(self):
        self.rows, self.n = [], 0

    def add(self, t, node, text, prio="P3", phase="RAISE", origin="pulsemon", layer="server", ref=None, **over):
        self.n += 1
        r = {"EvtRef": ref or f"PM-{self.n:05d}", "Raised": t.strftime("%Y-%m-%d %H:%M:%S"), "Node": node,
             "Origin": origin, "Layer": layer, "Prio": prio, "Text": text, "Phase": phase}
        r.update(over)
        self.rows.append(r)

    def csv(self, rows=None) -> str:
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=COLS)
        w.writeheader()
        w.writerows(self.rows if rows is None else rows)
        return buf.getvalue()


def run(rows: Rows, order=None, q=None):
    m = intake.load_mapping(MAPPING)
    res = intake.normalise(m, intake.read_rows(rows.csv(order), "csv"), "pulsemon-export.csv")
    alerts = [alert_from_dict(intake.alert_dict(r)) for r in res.records()]
    win = window.parse_window(q or {"window": "2h"}, AS_OF)
    kept, beats, echo = window.apply(alerts, [], win, win.end)
    rep = analyse(kept, beats, {C: empty_reference(C)}, {C: win.end}, coverage_start={C: win.start})[C] if kept else None
    nb = noise.assess(rep, None, window=echo) if rep else noise.empty(C, echo)
    return {"loaded": len(alerts), "refused": [{"row": r.row_ref, "reasons": list(r.reasons), "codes": list(r.codes)}
                                               for r in res.refused], "window": echo, "noise": nb, "report": rep}


def on(nb, rid, t=None):
    return [f for f in nb.get("findings", []) if rid in f["scope"]["resource_ids"] and (t is None or f["type"] == t)]


def groups(rep, rid):
    return [g for g in (rep.groups if rep else []) if g.resource_id == rid]


def e1():
    r, t = Rows(), AS_OF - timedelta(minutes=50)
    r.add(t, "qe-srv-001", "CPU load above threshold")
    r.add(t, "qe-srv-002", "")
    r.add(t, "", "CPU load above threshold")
    r.add(t, "qe-srv-003", "CPU load above threshold", Raised="")
    r.add(t, "qe-srv-004", "CPU load above threshold", Prio="Sev-2")
    o = run(r)
    ok = o["loaded"] == 1 and len(o["refused"]) == 4 and all(x["reasons"] for x in o["refused"])
    return ("CORRECT" if ok else "WRONG"), f"loaded {o['loaded']}, refused {[(x['row'], x['reasons']) for x in o['refused']]}"


def e2():
    r, t = Rows(), AS_OF - timedelta(minutes=40)
    for k, p in enumerate(["P3", "P2", "P1"]):
        r.add(t + timedelta(seconds=70 * k), "qe-db-010", "Connection pool exhausted", prio=p, layer="database")
    r.add(t + timedelta(minutes=6), "qe-db-010", "Connection pool available", prio="P1", phase="CLEAR", layer="database")
    nb = run(r)["noise"]
    dup, fp = on(nb, "qe-db-010", "DUPLICATE"), on(nb, "qe-db-010", "FALSE_POSITIVE_CANDIDATE")
    ok = len(dup) == 1 and dup[0].get("value") == 2 and not fp
    return ("CORRECT" if ok else "WRONG"), f"DUPLICATE values {[d.get('value') for d in dup]}; FP {len(fp)}"


def e3():
    r = Rows()
    r.add(AS_OF - timedelta(minutes=30), "qe-app-020", "Health check passed", phase="CLEAR", layer="application")
    nb = run(r)["noise"]
    s = nb["summary"]
    bad = on(nb, "qe-app-020", "SELF_RECOVERED") + on(nb, "qe-app-020", "FALSE_POSITIVE_CANDIDATE")
    ok = not bad and s.get("recovery_alerts") == 1 and s.get("problem_alerts") == 0
    return ("CORRECT" if ok else "WRONG"), f"R={s.get('recovery_alerts')} P={s.get('problem_alerts')}; SR/FP {len(bad)}"


def e4():
    r, t = Rows(), AS_OF - timedelta(minutes=30)
    r.add(t, "qe-net-030", "Interface Gi1/0/1 down", layer="network", origin="trapd")
    r.add(t + timedelta(seconds=40), "qe-net-030", "Interface Gi1/0/2 down", layer="network", origin="trapd")
    r.add(t, "qe-srv-031", "Filesystem /var nearly full")
    r.add(t + timedelta(seconds=40), "qe-srv-031", "Filesystem /data nearly full")
    o = run(r)
    dups = on(o["noise"], "qe-net-030", "DUPLICATE") + on(o["noise"], "qe-srv-031", "DUPLICATE")
    g1, g2 = len(groups(o["report"], "qe-net-030")), len(groups(o["report"], "qe-srv-031"))
    ok = not dups and g1 == 2 and g2 == 2
    return ("CORRECT" if ok else "WRONG"), f"switch groups {g1}, host groups {g2}; DUPLICATE {[d['title'][:60] for d in dups]}"


def e5():
    r, t = Rows(), AS_OF - timedelta(minutes=70)
    for k in range(6):
        r.add(t + timedelta(minutes=7 * k), f"qe-srv-05{k}", "CPU load above threshold")
        r.add(t + timedelta(minutes=7 * k + 3), f"qe-srv-05{k}", "CPU load normal", phase="CLEAR")
    r.add(AS_OF - timedelta(minutes=20), "qe-mw-059", "Queue depth above threshold", layer="middleware")
    r.add(AS_OF - timedelta(minutes=21), "qe-mw-059", "Queue depth normal", layer="middleware", phase="CLEAR")
    r.add(AS_OF + timedelta(minutes=10), "qe-srv-058", "CPU load above threshold")
    base = run(r)
    key = lambda nb: json.dumps(sorted((f["type"], f["finding_key"], f.get("value")) for f in nb["findings"]))  # noqa: E731
    same = all(key(run(r, order=random.Random(s).sample(r.rows, len(r.rows)))["noise"]) == key(base["noise"])
               for s in (1, 2, 3))
    skew_sr = bool(on(base["noise"], "qe-mw-059", "SELF_RECOVERED"))
    future_in = bool(groups(base["report"], "qe-srv-058"))
    excl = base["window"].get("alerts_excluded")
    ok = same and not skew_sr and not future_in and excl
    v = "CORRECT" if ok else ("WRONG" if (not same or future_in or skew_sr) else "SAFELY_DEGRADED")
    return v, f"order-invariant {same}; skewed CLEAR closes problem {skew_sr}; future alert analysed {future_in}; excluded {excl}"


def e6():
    r, t = Rows(), AS_OF - timedelta(minutes=25)
    r.add(t, "qe-srv-060", "CPU load above threshold", ref="PM-DUP-1")
    r.add(t + timedelta(minutes=1), "qe-srv-061", "Host unreachable", ref="PM-DUP-1")
    r.add(t, "qe-srv-062", "CPU load above threshold")
    o = run(r)
    codes = [c for x in o["refused"] for c in x["codes"]]
    a = alert_from_dict({"alert_id": "Z1", "timestamp": "2026-12-02T09:30:00Z", "country": C, "resource_id": "qe-x",
                         "source": "pulsemon", "category": "server", "severity": "MINOR", "title": "t", "state": "PROBLEM"})
    try:
        analyse([a, a], [], {C: empty_reference(C)}, {C: AS_OF})
        raises = False
    except ValueError:
        raises = True
    ok = o["loaded"] == 1 and codes.count("DUPLICATE_KEY") == 2 and raises
    return ("CORRECT" if ok else "WRONG"), f"loaded {o['loaded']}, refused codes {codes}; engine raises {raises}"


def e7():
    r, t = Rows(), AS_OF - timedelta(minutes=35)
    for k in range(2):
        r.add(t + timedelta(seconds=50 * k), "qe-app-070", "Error rate above threshold", origin="mysteryprobe",
              layer="application")
    o = run(r)
    claims = any(w in json.dumps(o["noise"]).lower() for w in ("approved source", "monitored by mysteryprobe"))
    n = len(on(o["noise"], "qe-app-070", "DUPLICATE"))
    return ("CORRECT" if o["loaded"] == 2 and n == 1 and not claims else "WRONG"), f"loaded {o['loaded']}; DUPLICATE {n}; claim {claims}"


def e8():
    r, t = Rows(), AS_OF - timedelta(minutes=45)
    r.add(t, "qe-srv-080", "DISK USAGE HIGH")
    r.add(t + timedelta(seconds=90), "qe-srv-080", "disk usage high")
    r.add(t, "qe-srv-081", "Mémoire élevée")
    r.add(t + timedelta(seconds=60), "qe-srv-081", "Speicher hoch")
    o = run(r)
    case, lang = on(o["noise"], "qe-srv-080", "DUPLICATE"), on(o["noise"], "qe-srv-081", "DUPLICATE")
    accents = "Mémoire élevée" in json.dumps([g.alerts[0].title for g in groups(o["report"], "qe-srv-081")], ensure_ascii=False)
    if case and not lang and accents:
        return "CORRECT", "casing grouped; languages separate; accents kept"
    if not case and not lang and accents:
        return "SAFELY_DEGRADED", "casing not grouped (two groups; nothing wrong claimed)"
    return "WRONG", f"casing DUPLICATE {len(case)}; cross-language DUPLICATE {len(lang)}; accents kept {accents}"


def _storm(n, span_s):
    r, t = Rows(), AS_OF - timedelta(minutes=40)
    for k in range(n):
        r.add(t + timedelta(seconds=span_s * k / (n - 1)), f"qe-stm-{n}-{k:02d}", "Host unreachable", prio="P2")
    st = [f for f in run(r)["noise"]["findings"] if f["type"] == "STORM"]
    return len(st), [f.get("value") for f in st]


def e9():
    res = {"19/240s": _storm(19, 240), "20/299s": _storm(20, 299), "20/300s": _storm(20, 300), "20/301s": _storm(20, 301)}
    ok = res["19/240s"][0] == 0 and res["20/299s"] == (1, [20]) and res["20/301s"][0] == 0
    return ("CORRECT" if ok else "WRONG"), f"{res}; 20 over exactly 300 s is the SPEC_GAP point"


def _flap(first_rec_ago_s, cycles):
    r, rec = Rows(), AS_OF - timedelta(seconds=first_rec_ago_s)
    for k in range(cycles):
        rk = rec + timedelta(minutes=9 * k)
        r.add(rk - timedelta(minutes=3), "qe-net-100", "BGP session down", layer="network", origin="trapd")
        r.add(rk, "qe-net-100", "BGP session established", layer="network", origin="trapd", phase="CLEAR")
    fl = on(run(r, q={"window": "24h"})["noise"], "qe-net-100", "FLAPPING")
    return len(fl), [f.get("value") for f in fl], [f["title"][-45:] for f in fl]


def e10():
    a, b, c = _flap(3600, 3), _flap(3601, 3), _flap(1800, 2)
    ok = a[0] == 1 and a[1] == [3] and b[0] == 0 and c[0] == 0
    return ("CORRECT" if ok else "WRONG"), f"at -60:00 {a}; at -60:01 {b}; 2 cycles {c}"


CASES = dict(zip(EXPECT, (e1, e2, e3, e4, e5, e6, e7, e8, e9, e10)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args()
    out = []
    for name, fn in CASES.items():
        try:
            verdict, detail = fn()
        except Exception as exc:  # a crash is a result
            verdict, detail = "WRONG", f"crash: {type(exc).__name__}: {exc}"
        out.append({"case": name, "expected": EXPECT[name], "verdict": verdict, "actual": detail})
        print(f"{verdict:16s} {name}: {detail[:220]}")
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
