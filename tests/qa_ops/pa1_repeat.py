"""QA (Nour), PA-1: the same 2 h view, timed cold N times (distinct custom windows defeat the per-query cache),
on --store servers holding different amounts of history. Synthetic data only; 127.0.0.1; stopped by PID.
Usage: PYTHONPATH=<build>/src python tests/qa_ops/pa1_repeat.py DATASET CC --history 0.0833,1,7,365 --work DIR -n 10"""
import argparse, json, socket, statistics, subprocess, sys, time, urllib.request
from datetime import timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_buffer import ts, free_port  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("dataset", type=Path); ap.add_argument("country")
ap.add_argument("--history", default="0.0833,1,7,365"); ap.add_argument("--work", type=Path, required=True)
ap.add_argument("-n", type=int, default=10); a = ap.parse_args()
meta = json.loads((a.dataset / "meta.json").read_text()); end = ts(meta["end"]); c = a.country; py = sys.executable
fmt = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
last = None
with open(a.dataset / "alerts" / f"{c}.jsonl") as fi:
    for line in fi:
        if line.strip():
            t = ts(json.loads(line)["timestamp"]); last = t if last is None or t > last else last
for h in a.history.split(","):
    wd = a.work / f"pa1_{c}_{h}"; subprocess.run(["rm", "-rf", str(wd)]); wd.mkdir(parents=True)
    cut = end - timedelta(days=float(h)); f = wd / "a.jsonl"
    with open(a.dataset / "alerts" / f"{c}.jsonl") as fi, open(f, "w") as fo:
        for line in fi:
            if line.strip() and ts(json.loads(line)["timestamp"]) >= cut:
                fo.write(line)
    subprocess.run([py, "-m", "cmon.buffer", str(wd / "store"), str(f), "--country", c], capture_output=True)
    port = free_port()
    p = subprocess.Popen([py, "-m", "cmon.web", "--store", str(wd / "store"), "--country", c, "--port", str(port)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close(); break
            except OSError:
                time.sleep(0.2)
        out = {}
        for path in ("/api/noise", "/api/alert-gaps"):
            xs = []
            for k in range(1, a.n + 1):
                url = (f"http://127.0.0.1:{port}{path}?country={c}&from={fmt(last - timedelta(seconds=7200 + k))}"
                       f"&to={fmt(last)}")
                t = time.perf_counter(); urllib.request.urlopen(url, timeout=600).read(); xs.append(time.perf_counter() - t)
            xs.sort(); out[path] = {"median_s": round(statistics.median(xs), 3), "p95_s": round(xs[max(0, int(len(xs) * .95) - 1)], 3)}
        print(json.dumps({"mode": "pa1", "country": c, "history_days": float(h), **out}), flush=True)
    finally:
        p.terminate(); p.wait(); subprocess.run(["rm", "-rf", str(wd)])
