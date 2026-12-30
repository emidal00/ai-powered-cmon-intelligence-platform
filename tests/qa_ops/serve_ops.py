"""Nour QA: serve one country of a gen_ops dataset over real HTTP (stdlib server, as python -m cmon.web does),
for the concurrency and responsiveness runs. Binds 127.0.0.1 only. Prints "READY <port> <alerts> <build_s>".

Usage: PYTHONPATH=src python tests/qa_ops/serve_ops.py DATASET COUNTRY [--days-history N] [--port 0]
--days-history keeps only alerts from the last N days before the data's end (same last 2 h for every N).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score_ops import load_country, ts  # noqa: E402

from cmon import window  # noqa: E402
from cmon.web import server as srv  # noqa: E402


def build_app(d: Path, c: str, days: float | None):
    meta = json.loads((d / "meta.json").read_text())
    alerts = load_country(d, c)
    if days is not None:
        cut = ts(meta["end"]) - timedelta(days=days)
        alerts = [a for a in alerts if a.timestamp >= cut]
    window.SCENARIO_MODES[("qa-ops", "-")] = window.OPERATIONAL
    t = time.perf_counter()
    store = srv.make_store(alerts, roles={"*": {c}})
    build = time.perf_counter() - t
    return srv.App(store, "qa-ops", country=c, other_ids={}), len(alerts), build


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", type=Path)
    ap.add_argument("country")
    ap.add_argument("--days-history", type=float)
    ap.add_argument("--port", type=int, default=0)
    a = ap.parse_args()
    app, n, build = build_app(a.dataset, a.country, a.days_history)
    httpd = srv.ThreadingHTTPServer(("127.0.0.1", a.port), srv.make_handler(app))
    print(f"READY {httpd.server_address[1]} {n} {build:.2f}", flush=True)
    httpd.serve_forever()
