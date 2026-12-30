"""Offline ML feasibility experiments on seeded synthetic history (Omar, Sprint 2). Not product code.

Standard library only, no network. History = cmon.synthetic.generate_noise_dataset (20 cases per kind,
about 20 days, JO and IQ) plus seeded background alerts, plus what each experiment plants (bursts,
daily recurrences). Every figure is a synthetic test result.

Run: PYTHONPATH=src python docs/next-phase/sprint-2/ml-feasibility/run_experiments.py [--json]
"""
from __future__ import annotations

import json
import random
import re
import statistics
import sys
from collections import defaultdict
from datetime import timedelta

from cmon.grouping import group_alerts
from cmon.models import Alert, Category, Severity, SourceState
from cmon.synthetic import CATALOG, SOURCES, generate_noise_dataset

SEEDS = (1, 2, 3, 4, 5)
TEST_SEEDS = (6, 7, 8, 9, 10)
TITLE_COND = {t: f"{cat.value}:{c}" for cat, (_, conds) in CATALOG.items() for c, ts in conds.items() for t in ts}
_n = [0]


def _alert(t, country, rid, cat, sev, title, state=SourceState.PROBLEM, src=None, rng=None):
    _n[0] += 1
    return Alert(f"BG-{_n[0]:07d}", t, country, rid, src or rng.choice(SOURCES), cat, sev, title, "synthetic",
                 state=state)


def history(seed, bg_per_hour=0.6):
    """Noise dataset plus background: in each hour, each country gets a Poisson-like number of random
    alerts on 30 background resources, random conditions and random title variants."""
    rng = random.Random(1000 + seed)
    d = generate_noise_dataset(cases_per_kind=20, seed=seed)
    alerts = list(d.alerts)
    start, end = alerts[0].timestamp, d.end
    hours = int((end - start).total_seconds() // 3600) + 1
    pool = {c: [(f"{c.lower()}-bg{i:02d}-{CATALOG[cat][0]}", cat) for i, cat in
                enumerate(rng.choice(list(CATALOG)) for _ in range(30))] for c in ("JO", "IQ")}
    for h in range(hours):
        for c in ("JO", "IQ"):
            k = sum(1 for _ in range(4) if rng.random() < bg_per_hour / 4)
            for _ in range(k):
                rid, cat = rng.choice(pool[c])
                cond = rng.choice(sorted(CATALOG[cat][1]))
                t = start + timedelta(hours=h, seconds=rng.randint(0, 3599))
                alerts.append(_alert(t, c, rid, cat, rng.choice((Severity.WARNING, Severity.MINOR)),
                                     rng.choice(CATALOG[cat][1][cond]), rng=rng))
    return d, sorted(alerts, key=lambda a: (a.timestamp, a.alert_id)), start, hours


def pr(tp, fp, fn):
    return {"precision": round(tp / (tp + fp), 3) if tp + fp else None,
            "recall": round(tp / (tp + fn), 3) if tp + fn else None, "tp": tp, "fp": fp, "fn": fn}


# 1. Anomaly detection: robust z-score of hourly problem-alert counts (median/MAD, trailing 7 days).
def anomaly(seed, z_min=4.0):
    rng = random.Random(2000 + seed)
    d, alerts, start, hours = history(seed)
    planted = set()
    for c in ("JO", "IQ"):
        for h in rng.sample(range(24 * 7, hours), 6):  # after one week of history
            planted.add((c, h))
            cat = rng.choice(list(CATALOG))
            for i in range(rng.randint(12, 20)):
                cond = rng.choice(sorted(CATALOG[cat][1]))
                alerts.append(_alert(start + timedelta(hours=h, seconds=rng.randint(0, 3599)), c,
                                     f"{c.lower()}-burst{h}-{i}", cat, Severity.MAJOR,
                                     rng.choice(CATALOG[cat][1][cond]), rng=rng))
    counts = defaultdict(int)
    for a in alerts:
        if a.state is not SourceState.OK:
            counts[(a.country, int((a.timestamp - start).total_seconds() // 3600))] += 1
    flagged = set()
    for c in ("JO", "IQ"):
        for h in range(24 * 7, hours):
            past = [counts[(c, x)] for x in range(h - 168, h)]
            med = statistics.median(past)
            mad = statistics.median(abs(x - med) for x in past) or 1.0
            if (counts[(c, h)] - med) / (1.4826 * mad) >= z_min:
                flagged.add((c, h))
    return pr(len(flagged & planted), len(flagged - planted), len(planted - flagged))


# 2. Clustering of differently worded titles into conditions: co-membership in rule groups, learned
#    over the history (union-find), against a plain token-Jaccard baseline. Truth = synthetic CATALOG.
def _tokens(t):
    return set(re.findall(r"[a-z0-9]+", t.lower()))


def _pairs(clusters):
    return {(a, b) for c in clusters for a in c for b in c if a < b}


def _uf_clusters(titles, links):
    parent = {t: t for t in titles}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in links:
        parent[find(a)] = find(b)
    out = defaultdict(set)
    for t in titles:
        out[find(t)].add(t)
    return [sorted(c) for c in out.values()]


def clustering(seed, min_support=2):
    _, alerts, _, _ = history(seed)
    titles = sorted({a.title for a in alerts if a.title in TITLE_COND})
    co = defaultdict(int)
    for g in group_alerts(alerts):
        ts = sorted({a.title for a in g.alerts if a.title in TITLE_COND})
        for i, a in enumerate(ts):
            for b in ts[i + 1:]:
                co[(a, b)] += 1
    learned = _uf_clusters(titles, [p for p, n in co.items() if n >= min_support])
    jac = _uf_clusters(titles, [(a, b) for i, a in enumerate(titles) for b in titles[i + 1:]
                                if len(_tokens(a) & _tokens(b)) / len(_tokens(a) | _tokens(b)) >= 0.5])
    truth = _pairs([[t for t in titles if TITLE_COND[t] == c] for c in set(TITLE_COND.values())])
    res = {}
    for name, cl in (("learned_co_membership", learned), ("token_jaccard_0.5", jac)):
        p = _pairs(cl)
        res[name] = pr(len(p & truth), len(p - truth), len(truth - p))
    return res, _pairs(learned)


# 3. Recurring pattern discovery across days: (resource, condition) with episodes on >= 3 days at a
#    similar hour (std <= 60 min). Planted: 8 resources per country recurring daily with reworded titles.
def recurring(seed):
    rng = random.Random(3000 + seed)
    d, alerts, start, hours = history(seed)
    days = hours // 24
    planted = set()
    for c in ("JO", "IQ"):
        for i in range(8):
            cat = rng.choice(list(CATALOG))
            cond = rng.choice(sorted(CATALOG[cat][1]))
            rid = f"{c.lower()}-rec{i:02d}-{CATALOG[cat][0]}"
            planted.add((c, rid))
            hour = rng.randint(1, 22)
            for day in rng.sample(range(days), rng.randint(3, 6)):
                t = start + timedelta(days=day, hours=hour, minutes=rng.randint(-25, 25))
                alerts.append(_alert(t, c, rid, cat, Severity.MINOR, rng.choice(CATALOG[cat][1][cond]), rng=rng))
    _, learned_pairs = clustering(seed)
    cluster_of = {}
    for a, b in sorted(learned_pairs):
        cluster_of.setdefault(a, a)
        cluster_of[b] = cluster_of[a]

    def run(key):
        seen = defaultdict(lambda: defaultdict(list))
        for a in alerts:
            if a.state is SourceState.OK or a.title not in TITLE_COND:
                continue
            k = (a.country, a.resource_id, key(a.title))
            seen[k][(a.timestamp - start).days].append(a.timestamp.hour * 60 + a.timestamp.minute)
        found = set()
        for (c, rid, _), byday in seen.items():
            firsts = [min(v) for v in byday.values()]
            if len(byday) >= 3 and statistics.pstdev(firsts) <= 60:
                found.add((c, rid))
        return pr(len(found & planted), len(found - planted), len(planted - found))
    return {"exact_title_key": run(lambda t: t), "learned_cluster_key": run(lambda t: cluster_of.get(t, t))}


# 4. Predictive: precursor rules "condition A, then condition B on another resource within 5 min in the
#    same country", mined on training seeds by lift (support >= 10, lift >= 3), scored on unseen test
#    seeds. Truth: the planted cascade steps (storage -> database -> application).
def _events(d, alerts, window=timedelta(minutes=5)):
    probs = [a for a in alerts if a.state is not SourceState.OK and a.title in TITLE_COND]
    case_of = {i: c.case_id for c in d.cases if c.kind == "cascade" for i in c.alert_ids}
    out = []
    for i, a in enumerate(probs):
        after, true_next = set(), set()
        for b in probs[i + 1:]:
            if b.timestamp - a.timestamp > window:
                break
            if b.country == a.country and b.resource_id != a.resource_id:
                after.add(TITLE_COND[b.title])
                if a.alert_id in case_of and case_of.get(b.alert_id) == case_of[a.alert_id]:
                    true_next.add(TITLE_COND[b.title])
        out.append((TITLE_COND[a.title], after, true_next))
    return out


def predictive(min_support=10, min_lift=3.0):
    occ, hit, n = defaultdict(int), defaultdict(int), 0
    base = defaultdict(int)
    for s in SEEDS:
        d, alerts, _, _ = history(s)
        for a, after, _ in _events(d, alerts):
            n += 1
            occ[a] += 1
            for b in after:
                hit[(a, b)] += 1
                base[b] += 1
    rules = {}
    for (a, b), k in hit.items():
        conf, prior = k / occ[a], base[b] / n
        if k >= min_support and conf / prior >= min_lift:
            rules[(a, b)] = (round(conf, 2), round(conf / prior, 1), k)
    tp = fp = fn = 0
    for s in TEST_SEEDS:
        d, alerts, _, _ = history(s)
        for a, after, true_next in _events(d, alerts):
            pred = {b for (x, b) in rules if x == a}
            tp += len(pred & true_next)
            fp += len(pred - true_next)
            fn += len(true_next - pred)
    return {"rules (confidence, lift, support)": {f"{a} -> {b}": v for (a, b), v in sorted(rules.items())},
            "test": pr(tp, fp, fn)}


def main():
    out = {"anomaly_robust_z": {s: anomaly(s) for s in SEEDS},
           "clustering": {s: clustering(s)[0] for s in SEEDS},
           "recurring": {s: recurring(s) for s in SEEDS},
           "predictive_precursors": predictive()}
    # stability of the learned clusters across seeds: identical pair sets?
    sets = [clustering(s)[1] for s in SEEDS]
    out["clustering_stability_identical_pairs"] = sum(1 for x in sets if x == sets[0]) / len(sets)
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1, default=str))
        return
    agg = lambda rows: pr(sum(r["tp"] for r in rows), sum(r["fp"] for r in rows), sum(r["fn"] for r in rows))  # noqa
    print("1 anomaly robust z (5 seeds):", agg(list(out["anomaly_robust_z"].values())))
    for k in ("learned_co_membership", "token_jaccard_0.5"):
        print("2 clustering", k, agg([v[k] for v in out["clustering"].values()]))
    print("2 clustering stability (share of seeds with identical learned pairs):",
          out["clustering_stability_identical_pairs"])
    for k in ("exact_title_key", "learned_cluster_key"):
        print("3 recurring", k, agg([v[k] for v in out["recurring"].values()]))
    print("4 predictive rules:", out["predictive_precursors"]["rules (confidence, lift, support)"])
    print("4 predictive test seeds:", out["predictive_precursors"]["test"])


if __name__ == "__main__":
    main()
