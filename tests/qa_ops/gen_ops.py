"""Nour QA: independent synthetic generator for the operational volume profile (v2).

Built from Abd's workload profile (docs/next-phase/sprint-2/validation/workload-profile.md) and deliberately
unlike tests/qa_scale/gen_scale.py: other naming, sources, seeds and timing (Poisson arrivals on a local-time
hourly shape instead of fixed bands). Synthetic data only: XA (dominant) and XB..XL, invented hosts and
teams, no IP addresses.

Volumes: about --daily alerts a day (default 7,000), weekday x1.1, weekend x0.75, day-to-day noise
(+-15 % for a 1-day set, +-3 % otherwise). XA carries --dominant of the volume; XB..XL share the rest on
Abd's fixed weights. Event alerts are counted inside the day's total; the baseline fills the rest.

Baseline per incident: one problem alert; 8 % also reported by a second tool within 2 min; 30 % re-notify
every 5-15 min; a recovery with the tool's probability (net-mon/os-agent 95 %, db-mon 70 %, apm-agent 50 %,
others 60 %) after <10 min (50 %), 10-60 min (30 %) or >60 min (20 %); 2 % of recoveries are orphans.
Resources: XA 1,200, XB-XD 250-400, XE-XL 60-200; the top 5 % of resources produce about 40 % of alerts.

Events (ground truth in events.json, never in the alert data): XA storms 1-3 a day (20-60 alerts, 10-40
resources, < 5 min); small-country storm about 1 a week; weekly XA large storm (150-300 in 15 min); weekly
XA sudden failure (40-120 over 15-40 resources in 10 min, 10-20 % CRITICAL, root first, recovery waves
after 20-90 min); monthly major failure (XA 800-1,500 over 150-300 resources in 45 min, plus one of XB-XD
100-300); weekly maintenance Sat 22-24Z (XA 100-400, 2-3 small countries 20-80 each, 80 % recover in 15 min);
monthly patch weekend (XA 1,000-2,000 over 4 h); XA flapping 8-12 resources a day, 0-2 in small countries.
--storm-at-end N adds an N-alert XA storm inside the last 2 h (Adam PA-3/PA-4). --only CC puts all volume in
one country (the 100,000 single-country stress set). --plant adds hidden labelled items (manifest-hidden.json).

Streams hour by hour into alerts/<CC>.jsonl, so a year (about 2.55 M alerts) never sits in memory.
Usage: python tests/qa_ops/gen_ops.py --days 7 --dominant 0.8 --out DIR [--seed 26] [--daily 7000]
       [--only XA] [--storm-at-end 10000] [--plant XF,XH,XK --plant-k 3]
"""
from __future__ import annotations

import argparse
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

END = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)  # Wednesday 13:00 in XA (+03:00): a business-peak "now"
SMALL_W = {"XB": 22, "XC": 16, "XD": 12, "XE": 10, "XF": 9, "XG": 8, "XH": 7, "XI": 6, "XJ": 4, "XK": 3, "XL": 3}
UTC_OFFSET = {"XA": 3, "XB": 1, "XC": 2, "XD": 4, "XE": 2, "XF": 3, "XG": 1, "XH": 4, "XI": 2, "XJ": 1, "XK": 3, "XL": 4}
POP = {"XA": 1200, "XB": 400, "XC": 320, "XD": 250, "XE": 200, "XF": 170, "XG": 150, "XH": 120, "XI": 100, "XJ": 80,
       "XK": 60, "XL": 60}
HOUR_PCT = [2.5, 2.5, 4.0, 4.0, 2.0, 1.5, 2.0, 3.5, 6.0, 7.0, 7.0, 6.5, 5.0, 6.0, 6.5, 6.0, 5.0, 4.0, 3.5, 3.0, 3.0,
            4.0, 3.0, 2.5]  # local hour, % of the day (Abd section 3)
MIX = [("application", 0.25), ("server", 0.25), ("database", 0.15), ("network", 0.15), ("middleware", 0.10),
       ("storage", 0.10)]
SOURCES = {"application": ["apm-agent", "svc-mon"], "server": ["os-agent"], "database": ["db-mon", "apm-agent"],
           "network": ["net-mon"], "middleware": ["mw-mon"], "storage": ["stor-mon"]}
SECOND_TOOL = {"application": "svc-mon", "server": "apm-agent", "database": "apm-agent", "network": "os-agent",
               "middleware": "apm-agent", "storage": "os-agent"}
RECOVERY_P = {"net-mon": 0.95, "os-agent": 0.95, "db-mon": 0.70, "apm-agent": 0.50}
SEV = [("INFO", 0.10), ("WARNING", 0.35), ("MINOR", 0.25), ("MAJOR", 0.22), ("CRITICAL", 0.08)]
CONDITIONS = {
    "server": [("cpu", "CPU load above threshold", "CPU load normal"),
               ("fsvar", "Filesystem /var nearly full", "Filesystem /var usage normal"),
               ("reach", "Host unreachable", "Host reachable"), ("mem", "Memory usage high", "Memory usage normal")],
    "database": [("lag", "Replication lag high", "Replication lag normal"),
                 ("pool", "Connection pool exhausted", "Connection pool available"),
                 ("down", "Database instance down", "Database instance up")],
    "application": [("err", "Error rate above threshold", "Error rate normal"),
                    ("rt", "Response time degraded", "Response time normal"),
                    ("hc", "Health check failed", "Health check passed")],
    "middleware": [("qd", "Queue depth above threshold", "Queue depth normal"),
                   ("chan", "Broker channel closed", "Broker channel open")],
    "network": [("if", "Interface down", "Interface up"), ("loss", "Packet loss high", "Packet loss normal"),
                ("bgp", "BGP session down", "BGP session established")],
    "storage": [("lat", "Pool latency high", "Pool latency normal"), ("vol", "Volume usage high", "Volume usage normal"),
                ("path", "Storage path failed", "Storage path restored")],
}
ROLE = {"application": "microservice", "database": "database", "middleware": "message_queue",
        "network": "network_switch", "server": "os_host", "storage": "storage_array"}
TAIL_K = math.log(0.05) / math.log(0.40)  # P(index in top 5 %) = 40 %


def iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class Gen:
    def __init__(self, a):
        self.a, self.rng = a, random.Random(a.seed)
        self.out: Path = a.out
        self.start = END - timedelta(days=a.days)
        if a.only:
            self.share = {a.only: 1.0}
        else:
            s = sum(SMALL_W.values())
            self.share = {"XA": a.dominant, **{c: (1 - a.dominant) * w / s for c, w in SMALL_W.items()}}
        self.pool = {c: self._pool(c) for c in self.share}
        self.files, self.n, self.events, self.api = {}, 0, [], [0, 0]
        self.counts = {c: {"problem": 0, "recovery": 0} for c in self.share}
        (self.out / "alerts").mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------- basics
    def _pool(self, c):
        n = POP.get(c, 200) if not self.a.only else max(POP["XA"], int(self.a.daily / 6))
        return [(f"{c.lower()}-{cat[:3]}-{i:05d}", cat) for i, cat in ((i, self._pick(MIX)) for i in range(n))]

    def _pick(self, table):
        x, acc = self.rng.random(), 0.0
        for v, w in table:
            acc += w
            if x <= acc:
                return v
        return table[-1][0]

    def _res(self, c):
        p = self.pool[c]
        return p[min(len(p) - 1, int(len(p) * self.rng.random() ** TAIL_K))]

    def emit(self, c, t, rid, cat, cond, sev, state, title, src=None):
        if not (self.start <= t <= END):
            return 0
        self.n += 1
        src = src or SOURCES[cat][0]
        rec = {"alert_id": f"{c}-{self.n:09d}", "timestamp": iso(t), "country": c, "resource_id": rid, "source": src,
               "category": cat, "severity": sev, "title": title, "state": state,
               "attributes": [["tool_rule_id", f"{rid}-{cond}"]]}
        f = self.files.get(c) or self.files.setdefault(c, open(self.out / "alerts" / f"{c}.jsonl", "w", encoding="utf-8"))
        f.write(json.dumps(rec, separators=(",", ":")) + "\n")
        self.counts[c]["problem" if state == "PROBLEM" else "recovery"] += 1
        return 1

    def _delay(self):
        x = self.rng.random()
        if x < 0.5:
            return timedelta(minutes=self.rng.uniform(0.5, 10))
        if x < 0.8:
            return timedelta(minutes=self.rng.uniform(10, 60))
        return timedelta(minutes=self.rng.uniform(60, 300))

    def incident(self, c, t, rid=None, cat=None, cond=None, sev=None, renotify=None, recover=None, second=None):
        """One problem: maybe a second tool, re-notifications, a recovery. Returns alerts written."""
        if rid is None:
            rid, cat = self._res(c)
        k, prob, ok = cond or self.rng.choice(CONDITIONS[cat])
        sev = sev or self._pick(SEV)
        src = self.rng.choice(SOURCES[cat])
        n = self.emit(c, t, rid, cat, k, sev, "PROBLEM", prob, src)
        if second if second is not None else self.rng.random() < 0.08:
            n += self.emit(c, t + timedelta(seconds=self.rng.uniform(5, 120)), rid, cat, k, sev, "PROBLEM", prob,
                           SECOND_TOOL[cat])
        last = t
        if renotify if renotify is not None else self.rng.random() < 0.30:
            for _ in range(self.rng.randint(1, 2)):
                last += timedelta(minutes=self.rng.uniform(5, 15))
                n += self.emit(c, last, rid, cat, k, sev, "PROBLEM", prob, src)
        if recover is None:
            recover = self._delay() if self.rng.random() < RECOVERY_P.get(src, 0.60) else False
        if recover:
            n += self.emit(c, last + recover, rid, cat, k, sev, "OK", ok, src)
            if self.rng.random() < 0.02:  # orphan recovery: an OK with no problem in the data
                r2, c2 = self._res(c)
                n += self.emit(c, last + recover, r2, c2, CONDITIONS[c2][0][0], "MINOR", "OK", CONDITIONS[c2][0][2])
        return n

    def flap(self, c, t, rid, cat, cycles):
        k, prob, ok = CONDITIONS[cat][0]
        n = 0
        for _ in range(cycles):
            n += self.emit(c, t, rid, cat, k, "MINOR", "PROBLEM", prob)
            t += timedelta(minutes=self.rng.uniform(1, 5))
            n += self.emit(c, t, rid, cat, k, "MINOR", "OK", ok)
            t += timedelta(minutes=self.rng.uniform(3, 10))
        return n

    # ---------------------------------------------------------------- events
    def _burst(self, c, kind, t, alerts, resources, minutes, crit=(0.0, 0.0), rec=(4, 20), cats=None, cond_last=False):
        pool = [r for r in self.pool[c] if cats is None or r[1] in cats] or self.pool[c]
        rs = self.rng.sample(pool, min(len(pool), resources))
        cf = self.rng.uniform(*crit)
        n, i = 0, 0
        while n < alerts and i < alerts * 3:  # cap: alerts outside [start, END] are not written
            rid, cat = rs[i % len(rs)]
            i += 1
            tt = t + timedelta(minutes=self.rng.uniform(0, minutes))
            cond = CONDITIONS[cat][-1] if cond_last else None
            n += self.incident(c, tt, rid, cat, cond=cond, sev="CRITICAL" if self.rng.random() < cf else "MAJOR",
                               renotify=False, second=False, recover=timedelta(minutes=self.rng.uniform(*rec)))
        if n:
            self.events.append({"kind": kind, "country": c, "at": iso(t), "alerts": n, "resources": len(rs),
                                "minutes": minutes})
        return n

    def day_events(self, day0: datetime) -> dict[str, int]:
        """The events of one UTC day, written now; returns the event alerts per country (taken off the baseline)."""
        r, used, days_in = self.rng, {c: 0 for c in self.share}, int((day0 - self.start.replace(hour=0)).days)
        dom = "XA" if "XA" in self.share else next(iter(self.share))
        small = [c for c in self.share if c != dom]

        def at(h0, h1):
            return day0 + timedelta(hours=r.uniform(h0, h1))
        for _ in range(r.randint(1, 3)):  # XA storms
            used[dom] += self._burst(dom, "storm", at(5, 14), r.randint(20, 60), r.randint(10, 40), 4.5, cond_last=True)
        if small and r.random() < 1 / 7:
            c = r.choice(small)
            used[c] += self._burst(c, "storm_small", at(6, 16), r.randint(20, 40), r.randint(10, 30), 4.5, cond_last=True)
        if day0.weekday() == 1:  # weekly large storm, Tuesdays
            used[dom] += self._burst(dom, "large_storm", at(7, 12), r.randint(150, 300), 120, 15, cond_last=True)
        if day0.weekday() == 3:  # weekly sudden infrastructure failure, Thursdays
            used[dom] += self._burst(dom, "sudden_failure", at(6, 15), r.randint(40, 120), r.randint(15, 40), 10,
                                     crit=(0.10, 0.20), rec=(20, 90))
        if days_in == 14:  # monthly major failure (only in sets of 15 days or more)
            used[dom] += self._burst(dom, "major_failure", at(6, 12), r.randint(800, 1500), r.randint(150, 300), 45,
                                     crit=(0.10, 0.20), rec=(20, 90), cats=("storage", "server", "database", "application"))
            for c in [x for x in ("XB", "XC", "XD") if x in self.share][:1]:
                used[c] += self._burst(c, "major_failure", at(8, 14), r.randint(100, 300), 60, 45,
                                       crit=(0.10, 0.20), rec=(20, 90))
        if day0.weekday() == 5:  # weekly maintenance Sat 22-24Z; second Saturday is the monthly patch weekend
            patch = 7 <= days_in < 14 and self.a.days >= 28
            if patch:
                used[dom] += self._burst(dom, "patch_weekend", day0 + timedelta(hours=20), r.randint(1000, 2000), 600, 240,
                                         rec=(2, 15), cats=("server", "application"))
            else:
                used[dom] += self._burst(dom, "maintenance", day0 + timedelta(hours=22), r.randint(100, 400), 150, 120,
                                         rec=(2, 15), cats=("server", "application"))
            for c in r.sample(small, min(len(small), r.randint(2, 3))):
                used[c] += self._burst(c, "maintenance", day0 + timedelta(hours=22), r.randint(20, 80), 30, 120,
                                       rec=(2, 15), cats=("server", "application"))
        for _ in range(r.randint(8, 12)):  # XA flapping resources
            rid, cat = self._res(dom)
            used[dom] += self.flap(dom, at(0, 23), rid, cat, r.randint(3, 10))
        for c in small:
            for _ in range(r.randint(0, 2)):
                rid, cat = self._res(c)
                used[c] += self.flap(c, at(0, 23), rid, cat, r.randint(3, 6))
        return used

    # ---------------------------------------------------------------- run
    def run(self):
        day = self.start.replace(hour=0, minute=0, second=0)
        while day < END:
            wk = 0.75 if day.weekday() >= 5 else 1.1
            noise = self.rng.uniform(0.85, 1.15) if self.a.days <= 1 else self.rng.uniform(0.97, 1.03)
            total = self.a.daily * wk * noise * (7 / (5 * 1.1 + 2 * 0.75))
            used = self.day_events(day)
            for h in range(24):
                h0 = day + timedelta(hours=h)
                if h0 >= END or h0 + timedelta(hours=1) <= self.start:
                    continue
                for c, s in self.share.items():
                    local = (h + UTC_OFFSET.get(c, 3)) % 24
                    budget = max(0.0, total * s - used[c]) * HOUR_PCT[local] / 100
                    spikes = 8 <= local <= 16 and self.rng.random() < 0.25  # 10-min spike at 1.5x
                    api = self.api[0] / max(1, self.api[1]) if self.api[1] > 50 else 2.4
                    for _ in range(self._poisson(budget / api)):  # running alerts-per-incident keeps totals on target
                        off = self.rng.uniform(0, 3600)
                        if spikes and self.rng.random() < 0.08:
                            off = 1800 + self.rng.uniform(0, 600)
                        self.api[0] += self.incident(c, h0 + timedelta(seconds=off))
                        self.api[1] += 1
            day += timedelta(days=1)
        if self.a.storm_at_end:
            dom = "XA" if "XA" in self.share else next(iter(self.share))
            self._burst(dom, "storm_at_end", END - timedelta(minutes=100), self.a.storm_at_end,
                        min(len(self.pool[dom]), 1200), 90, cond_last=True)
        planted = []
        for c in [x for x in self.a.plant.split(",") if x]:
            planted += self.plant(c, self.a.plant_k)
        for f in self.files.values():
            f.close()
        if planted:
            (self.out / "manifest-hidden.json").write_text(json.dumps({"as_of": iso(END), "items": planted}, indent=1))
        self.knowledge()
        (self.out / "events.json").write_text(json.dumps(self.events, indent=1))
        tot = {c: v["problem"] + v["recovery"] for c, v in self.counts.items()}
        meta = {"generator": "qa_ops/gen_ops.py", "profile": "workload-profile.md (Abd)", "seed": self.a.seed,
                "days": self.a.days, "daily": self.a.daily, "dominant": self.share.get("XA"), "start": iso(self.start),
                "end": iso(END), "as_of": iso(END), "total": sum(tot.values()), "per_country": tot,
                "recovery_share": round(sum(v["recovery"] for v in self.counts.values()) / max(1, sum(tot.values())), 3),
                "events": len(self.events), "resources": {c: len(p) for c, p in self.pool.items()}}
        (self.out / "meta.json").write_text(json.dumps(meta, indent=1))
        return meta

    def _poisson(self, lam):
        if lam > 50:
            return max(0, int(round(self.rng.gauss(lam, math.sqrt(lam)))))
        L, k, p = math.exp(-lam), 0, 1.0
        while True:
            p *= self.rng.random()
            if p <= L:
                return k
            k += 1

    # ---------------------------------------------------------------- hidden plants (unseen accuracy)
    def plant(self, c: str, k: int):
        """k labelled items of each kind on dedicated pl-* resources, with random parameters inside the spec's
        rule ranges (ws1-noise-spec section 2). The expected outcome of each is in the item."""
        r, items = self.rng, []
        span_min = (END - self.start).total_seconds() / 60

        def at(lo, hi):
            return END - timedelta(minutes=r.uniform(lo, min(hi, span_min - 1)))

        def put(kind, rids, ids, **kw):
            items.append({"id": f"{c}-{kind}-{len(items):03d}", "country": c, "type": kind, "resource_ids": rids,
                          "alert_ids": [i for i in ids if i], **kw})

        def em(t, rid, cat, cond, sev, state, title):
            before = self.n
            self.emit(c, t, rid, cat, cond, sev, state, title)
            return f"{c}-{self.n:09d}" if self.n > before else None
        for i in range(k):
            tag = f"{c.lower()}-{i}"
            rid, n, t = f"pl-dup-{tag}", r.randint(2, 7), at(10, 110)
            ids, tt = [], t
            for _ in range(n):
                ids.append(em(tt, rid, "application", "rt", "MINOR", "PROBLEM", "Response time degraded"))
                tt += timedelta(seconds=r.randint(5, 40))
            put("DUPLICATE", [rid], ids, value=n - 1, allowed=["STORM_FOLDED"])
            n, t, w = r.randint(20, 45), at(30, 100), r.uniform(60, 270)
            rids = [f"pl-stm-{tag}-{j:02d}" for j in range(n)]
            put("STORM", rids, [em(t + timedelta(seconds=r.uniform(0, w)), x, "server", "reach", "MAJOR", "PROBLEM",
                                   "Host unreachable") for x in rids], value=n)
            rid, cyc = f"pl-flp-{tag}", r.randint(3, 6)
            t, ids = END - timedelta(minutes=r.uniform(cyc * 9 + 1, 58)), []
            for _ in range(cyc):
                ids.append(em(t, rid, "network", "if", "MINOR", "PROBLEM", "Interface down"))
                t += timedelta(minutes=r.uniform(1, 4))
                ids.append(em(t, rid, "network", "if", "MINOR", "OK", "Interface up"))
                t += timedelta(minutes=r.uniform(2, 4))
            put("FLAPPING", [rid], ids, value=cyc, allowed=["DUPLICATE"], forbidden=["FALSE_POSITIVE_CANDIDATE", "REPETITIVE"])
            rid, t, sev, rec = f"pl-fpc-{tag}", at(30, 110), r.choice(["WARNING", "MINOR"]), r.uniform(1, 14)
            put("FALSE_POSITIVE_CANDIDATE", [rid],
                [em(t, rid, "storage", "lat", sev, "PROBLEM", "Pool latency high"),
                 em(t + timedelta(minutes=rec), rid, "storage", "lat", sev, "OK", "Pool latency normal")],
                allowed=["SELF_RECOVERED"], note="withheld without a KB near a CRITICAL/CALL episode (BR-V5)")
            rid, t = f"pl-srv-{tag}", at(60, 115)
            put("SELF_RECOVERED", [rid],
                [em(t, rid, "database", "lag", "MAJOR", "PROBLEM", "Replication lag high"),
                 em(t + timedelta(minutes=r.uniform(16, 50)), rid, "database", "lag", "MAJOR", "OK", "Replication lag normal")],
                forbidden=["FALSE_POSITIVE_CANDIDATE"])
            rid, t = f"pl-crt-{tag}", at(30, 110)
            put("TRAP_CRITICAL_RECOVERY", [rid],
                [em(t, rid, "database", "down", "CRITICAL", "PROBLEM", "Database instance down"),
                 em(t + timedelta(minutes=r.uniform(2, 6)), rid, "database", "down", "CRITICAL", "OK", "Database instance up")],
                allowed=["SELF_RECOVERED"], forbidden=["FALSE_POSITIVE_CANDIDATE"])
        return items

    # ---------------------------------------------------------------- knowledge for Alert Gaps
    def knowledge(self):
        (self.out / "catalogue").mkdir(exist_ok=True)
        (self.out / "defined").mkdir(exist_ok=True)
        for c, pool in self.pool.items():
            comps = [{"resource_id": rid, "name": rid, "category": cat, "role": ROLE[cat], "data_center": f"{c}-DC1",
                      "application_ids": [f"APP-{c}-1"], "owner_team": f"{c} operations (synthetic)",
                      "oncall_ref": f"oncall-{c.lower()}", "monitored_by": SOURCES[cat][:1]} for rid, cat in pool]
            doc = {"schema": "cmon.catalogue/1", "country": c, "version": 1,
                   "approval": {"status": "APPROVED", "submitted_by": "QA analyst (synthetic)",
                                "validated_by": "QA owner (synthetic)", "approved_by": "QA knowledge owner (synthetic)",
                                "approved_at": "2026-11-01T09:00:00Z", "change_reason": "Synthetic QA ops profile"},
                   "data_centers": [{"dc_id": f"{c}-DC1", "name": f"{c} primary site (synthetic)"}],
                   "applications": [{"application_id": f"APP-{c}-1", "name": f"Service platform {c} (synthetic)",
                                     "criticality": "TIER2", "customer_facing": False,
                                     "owner_team": f"{c} operations (synthetic)", "oncall_ref": f"oncall-{c.lower()}",
                                     "dictionary_id": None, "customer_impact_evidence_fields": []}],
                   "business_services": [], "components": comps, "dependencies": []}
            (self.out / "catalogue" / f"{c}.json").write_text(json.dumps(doc))
            rules = [{"record": {"tool_rule_id": f"{rid}-{k}", "target": rid, "metric": f"{cat}.{k}",
                                 "condition_id": "UNKNOWN", "threshold": None, "severity": "MAJOR", "enabled": True,
                                 "schedule": None, "owner_team": f"{c} operations (synthetic)",
                                 "last_modified": "2026-11-01T00:00:00Z", "country": c, "source": SOURCES[cat][0],
                                 "check_type": "event", "unit": None, "expected_interval": None,
                                 "operational_context": None},
                      "provenance": {"mapping_id": "QA-OPS-DEFALERTS", "version": "1",
                                     "source_document": f"qa-ops-defined-{c.lower()}.csv", "source_document_version": "v1",
                                     "row_ref": f"row {n + 2}", "status": "APPROVED"}}
                     for n, (rid, cat, k) in enumerate((rid, cat, k) for rid, cat in pool for k, _, _ in CONDITIONS[cat])]
            (self.out / "defined" / f"{c}.json").write_text(json.dumps(rules))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, required=True)
    ap.add_argument("--dominant", type=float, default=0.8)
    ap.add_argument("--daily", type=int, default=7000)
    ap.add_argument("--only", help="single-country stress set")
    ap.add_argument("--storm-at-end", type=int, default=0)
    ap.add_argument("--seed", type=int, default=26)
    ap.add_argument("--plant", default="")
    ap.add_argument("--plant-k", type=int, default=3)
    ap.add_argument("--out", type=Path, required=True)
    m = Gen(ap.parse_args()).run()
    pc = m["per_country"]
    print(json.dumps({"days": m["days"], "total": m["total"], "XA": pc.get("XA"), "smallest": min(pc.values()),
                      "recovery_share": m["recovery_share"], "events": m["events"]}))
