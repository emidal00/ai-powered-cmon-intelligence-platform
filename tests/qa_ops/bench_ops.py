"""Nour QA: performance harness for the Owner's volume profile (v2). Acceptance lines: Adam's PA-1..PA-11
(docs/next-phase/sprint-3/operational-vs-historical-architecture.md), with XA as the dominant country.

Modes (each measurement runs in its own subprocess, so peak memory is per case):
  oper  operational 15m/1h/2h for --countries, with the store holding --history days (a list) of the same
        dataset: the last 2 h are identical for every history size, so only stored history varies (PA-1, PA-5).
        Times /api/noise, /api/noise.csv and /api/alert-gaps through the app's own handler (median of --reps),
        plus Alert Gaps through the engine with the catalogue and Defined Alerts.
  hist  historical windows 24h, 7d, 30d, whole with a per-case timeout; reports where each becomes impractical.
  conc  one server process per country over real HTTP; --countries polled in parallel --rounds times;
        latency per request (p50/p95/max) and the summed peak RSS of the servers (PA-4).

Usage:
  PYTHONPATH=src python tests/qa_ops/bench_ops.py oper DATASET --countries XA,XF --history 0.0833,1,7,30,365
  PYTHONPATH=src python tests/qa_ops/bench_ops.py hist DATASET --countries XA --windows 24h,7d,30d,whole --timeout 900
  PYTHONPATH=src python tests/qa_ops/bench_ops.py conc DATASET --countries all --rounds 5 --history 7
Results are printed as JSON lines and appended to --out. A 2h operational time over 5 s is flagged.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLAG_2H_S = 5.0


def case_oper(d: Path, c: str, days: float | None, reps: int) -> dict:
    """Runs inside a subprocess: build the store from `days` of history, then time the operational routes."""
    import resource
    sys.path.insert(0, str(HERE))
    from serve_ops import build_app
    from score_ops import load_country, run_country, ts

    t = time.perf_counter()
    app, n, build = build_app(d, c, days)
    load = time.perf_counter() - t - build
    out = {"mode": "oper", "country": c, "history_days": days, "stored_alerts": n, "load_s": round(load, 2),
           "store_build_s": round(build, 2), "windows": {}}
    meta = json.loads((d / "meta.json").read_text())
    alerts = None
    for w in ("15m", "1h", "2h"):
        row = {}
        for path in ("/api/noise", "/api/noise.csv", "/api/alert-gaps"):
            times, status = [], None
            for _ in range(reps):
                t = time.perf_counter()
                status, body = app.handle("GET", path, None, {"country": c, "window": w})
                times.append(time.perf_counter() - t)
            # the App caches a result per window: the first call is the real (cold) cost, the rest are cache hits
            row[path] = {"status": status, "cold_s": round(times[0], 3), "median_s": round(times[0], 3),
                         "warm_median_s": round(statistics.median(times[1:]), 3) if len(times) > 1 else None}
            if path == "/api/noise" and isinstance(body, dict):
                row["alerts_in_window"] = (body.get("window") or {}).get("alerts_in_window")
        if alerts is None:  # engine path for Alert Gaps with KB (the raw store has no portal: L-2)
            alerts = load_country(d, c)
            if days is not None:
                from datetime import timedelta
                cut = ts(meta["end"]) - timedelta(days=days)
                alerts = [a for a in alerts if a.timestamp >= cut]
        if "gap_input" not in out:
            from cmon import alert_gaps as _ag
            gh = _ag.GapHistory(c, alerts, []) if hasattr(_ag, "GapHistory") else None  # built once, untimed
            out["gap_input"] = "GapHistory" if gh is not None else "full alert list"
        times = []
        for _ in range(reps):
            _, gb, tm = run_country(d, c, alerts, ts(meta["as_of"]), {"window": w}, True, gap_input=gh)
            times.append(tm["gaps_s"])
        row["gaps_engine_with_kb"] = {"median_s": round(statistics.median(times), 3),
                                      "findings": (gb.get("summary") or {}).get("findings")}
        if w == "2h":
            row["flag_over_5s"] = any(v.get("median_s", 0) > FLAG_2H_S for k, v in row.items() if isinstance(v, dict))
        out["windows"][w] = row
    out["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    return out


def case_hist(d: Path, c: str, w: str, kb: bool) -> dict:
    import resource
    sys.path.insert(0, str(HERE))
    from score_ops import load_country, run_country, ts
    meta = json.loads((d / "meta.json").read_text())
    t = time.perf_counter()
    alerts = load_country(d, c)
    load = time.perf_counter() - t
    if w == "whole":
        q = {"from": meta["start"], "to": meta["end"]}
    elif w.endswith("d"):  # 7d / 30d are not presets: ask for the equivalent custom window ending at as_of
        from datetime import timedelta
        end = ts(meta["as_of"])
        q = {"from": (end - timedelta(days=float(w[:-1]))).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "to": end.strftime("%Y-%m-%dT%H:%M:%SZ")}
    else:
        q = {"window": w}
    nb, gb, tm = run_country(d, c, alerts, ts(meta["as_of"]), q, kb)
    return {"mode": "hist", "country": c, "window": w, "kb": kb, "stored_alerts": len(alerts), "load_s": round(load, 2),
            **tm, "noise_findings": len(nb.get("findings", [])), "gap_findings": len(gb.get("findings", [])),
            "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)}


def sub(args: list[str], timeout: float) -> dict:
    cmd = [sys.executable, str(Path(__file__).resolve()), "_case", *args]
    t = time.perf_counter()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=os.environ)
    except subprocess.TimeoutExpired:
        return {"timeout_s": timeout, "impractical": True, "args": args}
    lines = [x for x in p.stdout.splitlines() if x.startswith("{")]
    if p.returncode or not lines:
        return {"error": (p.stderr or p.stdout)[-600:], "args": args}
    r = json.loads(lines[-1])
    r["wall_s"] = round(time.perf_counter() - t, 2)
    return r


def conc(d: Path, countries: list[str], rounds: int, days: float | None, window_name: str) -> dict:
    procs, ports = {}, {}
    try:
        for c in countries:
            cmd = [sys.executable, str(HERE / "serve_ops.py"), str(d), c] + (["--days-history", str(days)] if days else [])
            procs[c] = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=os.environ)
        for c, p in procs.items():
            line = p.stdout.readline().split()
            ports[c] = int(line[1])
        lat = {c: [] for c in countries}
        statuses = {c: set() for c in countries}

        # The App caches each response per query; live ingestion changes the store, so a real poll is a cold
        # analysis. Each request asks for a distinct custom window (2 h plus k seconds, ending at as_of), which
        # forces a fresh analysis of the same operational slice.
        from datetime import datetime, timedelta
        end = datetime.fromisoformat(json.loads((d / "meta.json").read_text())["as_of"].replace("Z", "+00:00"))
        span = {"15m": 900, "1h": 3600, "2h": 7200}.get(window_name, 7200)
        seq = iter(range(1, 10 ** 6))
        fmt = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")

        def hit(c):
            k = next(seq)
            url = (f"http://127.0.0.1:{ports[c]}/api/noise?country={c}"
                   f"&from={fmt(end - timedelta(seconds=span + k))}&to={fmt(end)}")
            t = time.perf_counter()
            with urllib.request.urlopen(url, timeout=600) as r:
                r.read()
                statuses[c].add(r.status)
            lat[c].append(time.perf_counter() - t)

        t0 = time.perf_counter()
        for _ in range(rounds):
            ts_ = [threading.Thread(target=hit, args=(c,)) for c in countries]
            for t in ts_:
                t.start()
            for t in ts_:
                t.join()
        total = time.perf_counter() - t0
        rss = {}
        for c, p in procs.items():
            with open(f"/proc/{p.pid}/status") as f:
                rss[c] = next(int(x.split()[1]) for x in f if x.startswith("VmHWM")) / 1024
        per = {c: {"p50_s": round(statistics.median(v), 3), "p95_s": round(sorted(v)[max(0, int(len(v) * 0.95) - 1)], 3),
                   "max_s": round(max(v), 3), "status": sorted(statuses[c])} for c, v in lat.items()}
        return {"mode": "conc", "window": window_name, "fresh_analysis_per_request": True, "history_days": days, "countries": countries, "rounds": rounds,
                "per_country": per, "slowest_p95_s": max(x["p95_s"] for x in per.values()),
                "servers_peak_rss_mb_total": round(sum(rss.values()), 1),
                "servers_peak_rss_mb": {c: round(v, 1) for c, v in rss.items()}, "elapsed_s": round(total, 2)}
    finally:
        for p in procs.values():
            p.terminate()


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "_case":
        kind, d, c, x, y = sys.argv[2:7]
        r = (case_oper(Path(d), c, None if x == "none" else float(x), int(y)) if kind == "oper"
             else case_hist(Path(d), c, x, y == "kb"))
        print(json.dumps(r))
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["oper", "hist", "conc"])
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--countries", default="XA")
    ap.add_argument("--history", default="none", help="comma list of days of stored history, or none (all)")
    ap.add_argument("--windows", default="24h,7d,30d,whole")
    ap.add_argument("--window", default="2h", help="conc: the window polled")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--timeout", type=float, default=900)
    ap.add_argument("--kb", choices=["kb", "nokb"], default="kb")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    meta = json.loads((a.dataset / "meta.json").read_text())
    countries = sorted(meta["per_country"]) if a.countries == "all" else a.countries.split(",")
    results = []
    if a.mode == "oper":
        for c in countries:
            for h in a.history.split(","):
                results.append(sub(["oper", str(a.dataset), c, h, str(a.reps)], a.timeout))
                print(json.dumps(results[-1]), flush=True)
    elif a.mode == "hist":
        for c in countries:
            for w in a.windows.split(","):
                r = sub(["hist", str(a.dataset), c, w, a.kb], a.timeout)
                results.append(r)
                print(json.dumps(r), flush=True)
                if r.get("impractical"):
                    break  # longer windows will not be faster
    else:
        h = None if a.history == "none" else float(a.history)
        results.append(conc(a.dataset, countries, a.rounds, h, a.window))
        print(json.dumps(results[-1]), flush=True)
    if a.out:
        with open(a.out, "a") as f:
            for r in results:
                f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
