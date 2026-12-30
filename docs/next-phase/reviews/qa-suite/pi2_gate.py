"""Lara (QA) W10c: independent PI-2 accuracy gate (sprint-plan 9.10.7).
My own planted history (not synthetic.generate_planted_history): per key a true Poisson rate, episodes as a
PROBLEM alert + OK recovery 10 min later; outcome = another episode starts in (as_of, as_of + 24 h].
Gate: Brier(PI-2) <= Brier(naive_recent) and |mean p - observed rate| <= 0.10 in every 5-bin with >= 20 cases.
Also exact-match checks: base_rate.episodes = my planted count, coverage hours, gate statuses (A-17, A-18).
Usage: python pi2_gate.py [seeds=25] [keys=40]"""
import math, random, sys, json
from datetime import datetime, timedelta, timezone
from cmon.models import Alert
from cmon.intelligence import analyse
SEEDS = int(sys.argv[1]) if len(sys.argv) > 1 else 25
KEYS = int(sys.argv[2]) if len(sys.argv) > 2 else 40
UTC = timezone.utc
AS_OF = datetime(2026, 3, 20, 0, 0, tzinfo=UTC)
H = timedelta(hours=24)
CONDS = [("Filesystem usage high /data", "server"), ("Disk latency high", "storage"), ("Interface errors high", "network")]
def plant(rng, lam, start, end):
    t, out = start, []
    while True:
        t += timedelta(hours=rng.expovariate(lam))
        if t > end: return out
        if not out or t - out[-1] >= timedelta(hours=1): out.append(t)
cases, exact_bad, status_bad, stmt_bad = [], [], [], []
for seed in range(SEEDS):
    rng = random.Random(10_000 + seed)
    days = rng.choice([7, 10, 14, 21])
    start = AS_OF - timedelta(days=days)
    alerts, truth = [], {}
    for k in range(KEYS):
        lam = math.exp(rng.uniform(math.log(1 / 240), math.log(1 / 6)))   # mean gap 10 days .. 6 h
        rid = f"lq-srv-{seed:02d}-{k:02d}"
        title, cat = CONDS[k % len(CONDS)]
        ts = plant(rng, lam, start + timedelta(minutes=5), AS_OF + H)
        past = [t for t in ts if t <= AS_OF - timedelta(minutes=11)]
        future = [t for t in ts if AS_OF < t <= AS_OF + H]
        if not past: continue
        for i, t in enumerate(past):
            alerts.append(Alert(f"LQ-{seed}-{k}-{i}-P", t, "XA", rid, "lq-mon", cat, "minor", title, state="PROBLEM"))
            alerts.append(Alert(f"LQ-{seed}-{k}-{i}-R", t + timedelta(minutes=10), "XA", rid, "lq-mon", cat, "info", title, state="OK"))
        truth[rid] = {"n": len(past), "y": 1 if future else 0, "lam": lam, "recent": sum(1 for t in past if t > AS_OF - timedelta(days=7)) >= 2}
    rep = analyse(alerts, (), as_of={"XA": AS_OF}, coverage_start={"XA": start})["XA"]
    seen = {}
    for a in rep.assessments:
        for it in (a.forecast or {}).get("recurrence_outlook", []):
            seen.setdefault(it["resource_id"], it)
    for rid, t in truth.items():
        it = seen.get(rid)
        if it is None: exact_bad.append((seed, rid, "no outlook item")); continue
        if it["base_rate"]["episodes"] != t["n"] or abs(it["base_rate"]["coverage_hours"] - days * 24) > 0.01:
            exact_bad.append((seed, rid, it["base_rate"], t["n"], days * 24))
        want_status = "forecast" if t["n"] >= 3 and days >= 7 else "insufficient_history"
        if it["status"] != want_status: status_bad.append((seed, rid, it["status"], t["n"]))
        st = it["statement"]
        if not st["text"].startswith("Forecast, not observed:") or not st["text"].endswith("It changes no recommendation, tier or trigger.") \
           or st["label"] != ("INFERRED" if want_status == "forecast" else "UNKNOWN"):
            stmt_bad.append((seed, rid, st["label"], st["text"][:80]))
        if it["status"] == "forecast":
            p_mine = 1 - math.exp(-(t["n"] / (days * 24)) * 24)
            if abs(it["probability"] - round(p_mine, 2)) > 0.005: exact_bad.append((seed, rid, "p", it["probability"], p_mine))
            if it["naive_recent"] != t["recent"]: exact_bad.append((seed, rid, "naive_recent", it["naive_recent"], t["recent"]))
            cases.append((it["probability"], 1.0 if it["naive_recent"] else 0.0, t["y"], t["lam"]))
n = len(cases)
brier = sum((p - y) ** 2 for p, _, y, _ in cases) / n
brier_naive = sum((q - y) ** 2 for _, q, y, _ in cases) / n
p_true = sum((1 - math.exp(-l * 24) - y) ** 2 for _, _, y, l in cases) / n
print(f"PI-2 gate (synthetic test result; my planted history; {SEEDS} seeds x {KEYS} keys): {n} scored forecasts")
print(f"Brier PI-2 {brier:.4f} | naive_recent {brier_naive:.4f} | oracle true-rate {p_true:.4f} (lower bound reference)")
ok_brier = brier <= brier_naive
bins, ok_cal = [], True
for b in range(5):
    lo, hi = b / 5, (b + 1) / 5
    sel = [(p, y) for p, _, y, _ in cases if lo <= p < hi or (b == 4 and p == 1.0)]
    if not sel: bins.append((f"{lo:.1f}-{hi:.1f}", 0, None, None, "n/a")); continue
    mp = sum(p for p, _ in sel) / len(sel); oy = sum(y for _, y in sel) / len(sel)
    scored = len(sel) >= 20; within = abs(mp - oy) <= 0.10
    if scored and not within: ok_cal = False
    bins.append((f"{lo:.1f}-{hi:.1f}", len(sel), round(mp, 3), round(oy, 3), ("PASS" if within else "FAIL") if scored else "not scored (<20)"))
for row in bins: print("  bin %s: n=%d mean p=%s observed=%s -> %s" % row)
print(("PASS " if ok_brier else "FAIL ") + "PI-2 Brier no worse than naive_recent")
print(("PASS " if ok_cal else "FAIL ") + "PI-2 calibration within 0.10 in every bin with >= 20 cases")
print(("PASS " if not exact_bad else "FAIL ") + f"PI-2 base rate, probability and naive_recent equal my hand computation ({len(exact_bad)} mismatches) {exact_bad[:3]}")
print(("PASS " if not status_bad else "FAIL ") + f"A-17 gate status (forecast iff >= 7 d and >= 3 episodes) ({len(status_bad)} mismatches) {status_bad[:3]}")
print(("PASS " if not stmt_bad else "FAIL ") + f"A-18 statement prefix/suffix and label ({len(stmt_bad)} mismatches) {stmt_bad[:3]}")
