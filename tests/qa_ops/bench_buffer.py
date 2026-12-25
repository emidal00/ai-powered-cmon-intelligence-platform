"""QA (Nour): O5 operational buffer measured through the real path: python -m cmon.buffer (ingest) and
python -m cmon.web --store DIR --country CC (operational mode). Synthetic data only; servers bind 127.0.0.1
and are stopped by PID.

For each history size N (days) the last N days of DATASET/alerts/CC.jsonl are written to a file and ingested
into a fresh store; the server is started and timed until it answers, then each route is timed once (cold:
the App caches per query) and its peak RSS (VmHWM) read from /proc.
Usage: PYTHONPATH=<build>/src python tests/qa_ops/bench_buffer.py DATASET --countries XA,XK --history 1,2,7,30,365
       --work DIR --out results.jsonl
"""
import argparse, json, os, socket, subprocess, sys, time, urllib.request
from datetime import datetime, timedelta
from pathlib import Path


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def get(url, timeout=900):
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            body = r.read(); st = r.status
    except urllib.error.HTTPError as e:
        body = e.read(); st = e.code
    return st, round(time.perf_counter() - t, 3), len(body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", type=Path); ap.add_argument("--countries", required=True)
    ap.add_argument("--history", default="1,2,7,30,365"); ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--out", type=Path); a = ap.parse_args()
    meta = json.loads((a.dataset / "meta.json").read_text()); end = ts(meta["end"])
    py = sys.executable
    for c in a.countries.split(","):
        src = a.dataset / "alerts" / f"{c}.jsonl"
        for h in a.history.split(","):
            days = float(h); cut = end - timedelta(days=days)
            wd = a.work / f"{c}_{h}"; subprocess.run(["rm", "-rf", str(wd)]); wd.mkdir(parents=True)
            f = wd / f"{c}.jsonl"; n = 0
            with open(src) as fi, open(f, "w") as fo:
                for line in fi:
                    if line.strip() and ts(json.loads(line)["timestamp"]) >= cut:
                        fo.write(line); n += 1
            store = wd / "store"
            t = time.perf_counter()
            ing = subprocess.run([py, "-m", "cmon.buffer", str(store), str(f), "--country", c],
                                 capture_output=True, text=True)
            ingest_s = time.perf_counter() - t
            port = free_port()
            t = time.perf_counter()
            p = subprocess.Popen([py, "-m", "cmon.web", "--store", str(store), "--country", c, "--port", str(port)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            ready = None
            try:
                while time.perf_counter() - t < 3600 and p.poll() is None:
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=1):
                            ready = round(time.perf_counter() - t, 2); break
                    except OSError:
                        time.sleep(0.2)
                row = {"mode": "buffer", "country": c, "history_days": days, "stored_alerts": n,
                       "ingest_s": round(ingest_s, 2), "ingest_per_s": round(n / ingest_s, 1) if ingest_s else None,
                       "ingest_rc": ing.returncode, "startup_s": ready, "routes": {}}
                if ready is not None:
                    base = f"http://127.0.0.1:{port}"
                    for w in ("15m", "1h", "2h", "24h"):
                        for path in ("/api/noise", "/api/alert-gaps", "/api/noise.csv"):
                            st, s, size = get(f"{base}{path}?country={c}&window={w}")
                            row["routes"][f"{path} {w}"] = {"status": st, "cold_s": s, "bytes": size}
                    with open(f"/proc/{p.pid}/status") as fs:
                        row["peak_rss_mb"] = round(next(int(x.split()[1]) for x in fs if x.startswith("VmHWM")) / 1024, 1)
                else:
                    row["error"] = (p.stderr.read() if p.poll() is not None else "no answer")[-400:]
            finally:
                p.terminate(); p.wait(timeout=30)
            print(json.dumps(row), flush=True)
            if a.out:
                with open(a.out, "a") as fo:
                    fo.write(json.dumps(row) + "\n")
            subprocess.run(["rm", "-rf", str(wd)])


if __name__ == "__main__":
    main()
