"""Nour QA: seeded synthetic scale datasets for independent validation of WS1 (noise) and WS2 (alert gaps).

Synthetic data only. Invented country codes (XP..XZ, user-assigned ISO range), invented resources, invented
sources, no IP addresses at all. The same (size, seed) always gives the same dataset and manifest.

Every planted item is written to the manifest with its type, resources, alert IDs and the window bands it
falls in. Background alerts are single PROBLEM alerts on unique resources: by the specs they should produce
no noise finding at all, so any noise finding on a background resource counts as a false positive.

    python tests/qa_scale/gen_scale.py 10000 --seed 7 --out /tmp/qa10k
    -> /tmp/qa10k/dataset.json (alerts, heartbeats), manifest.json, reference/<CC>.json, defined_alerts/<CC>.json,
       telemetry/<CC>.json
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

AS_OF = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
PLAN = {1000: (3, 1, 1), 10000: (4, 2, 2), 100000: (10, 7, 3)}  # size -> (countries, span days, instances/country)
COUNTRIES = ["XP", "XQ", "XR", "XS", "XT", "XU", "XV", "XW", "XY", "XZ"]
LAYERS = {"application": ["SynthAPM", "SynthLog"], "database": ["SynthDB"], "middleware": ["SynthMQ"],
          "network": ["SynthNet"], "server": ["SynthOS"], "storage": ["SynthStor"]}
TITLES = {"application": ["Response time high", "Error rate above baseline", "Thread pool exhausted"],
          "database": ["Replication lag high", "Connection pool saturated", "Lock wait timeout"],
          "middleware": ["Queue depth high", "Consumer lag high"],
          "network": ["Interface errors high", "Packet loss detected"],
          "server": ["CPU usage high", "Memory usage high", "Disk usage high"],
          "storage": ["Read latency high", "Pool capacity low"]}
# Window bands: (name, minutes before as_of where an item starts). An item is scored in a window only if all
# its alerts are inside it; the evaluator computes that from the alert timestamps, not from these names.
BANDS = [8, 22, 45, 100, 300]


def iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class Gen:
    def __init__(self, size: int, seed: int) -> None:
        self.size, self.rnd = size, random.Random(seed)
        self.nc, self.days, self.k = PLAN[size]
        self.countries = COUNTRIES[: self.nc]
        self.alerts: list[dict] = []
        self.beats: list[dict] = []
        self.items: list[dict] = []
        self.n = 0

    def alert(self, c, t, rid, layer, sev, title, state="PROBLEM", src=None, rule=None) -> str:
        self.n += 1
        aid = f"{c}-{self.n:07d}"
        a = {"alert_id": aid, "timestamp": iso(t), "country": c, "resource_id": rid,
             "source": src or LAYERS[layer][0], "category": layer, "severity": sev, "title": title, "state": state}
        if rule:
            a["attributes"] = [["tool_rule_id", rule]]
        self.alerts.append(a)
        return aid

    def item(self, c, typ, rids, aids, **extra):
        self.items.append({"id": f"{typ}-{c}-{len(self.items):04d}", "type": typ, "country": c,
                           "resource_ids": sorted(set(rids)), "alert_ids": aids, **extra})

    # ---------------- noise plants ----------------
    def plant_noise(self, c: str, i: int) -> None:
        band = BANDS[i % 4]  # 8..100 min: always inside 2h
        t0 = AS_OF - timedelta(minutes=band)  # every plant ends at or before as_of
        t1 = t0 - timedelta(minutes=11)        # for plants with a recovery 10 min later
        # DUPLICATE: 4 alerts in 90 s, same resource and title, 2 sources
        r = f"dup-{c.lower()}-{i}"
        # placed after the storm ends (t0+3 min): under B-4 a duplicate wholly inside a storm is listed under it
        ids = [self.alert(c, t0 + timedelta(minutes=5, seconds=30 * j), r, "application", "MAJOR", "Response time high",
                          src=["SynthAPM", "SynthLog"][j % 2]) for j in range(4)]
        self.item(c, "DUPLICATE", [r], ids, value=3)
        # STORM: 25 resources in 4 min (one alert each)
        ts = t0 - timedelta(minutes=1)
        rs = [f"stm-{c.lower()}-{i}-{j:02d}" for j in range(25)]
        ids = [self.alert(c, ts + timedelta(seconds=10 * j), rs[j], "application", "MINOR", "HTTP 5xx rate high")
               for j in range(25)]
        self.item(c, "STORM", rs, ids, value=25, allowed=[])
        # FLAPPING: 4 PROBLEM/OK cycles, 5 min apart, inside the last 60 min (R1.20 counts before as_of)
        r = f"flp-{c.lower()}-{i}"
        tf = AS_OF - timedelta(minutes=50)
        ids = []
        for j in range(4):
            ids.append(self.alert(c, tf + timedelta(minutes=5 * j), r, "network", "MAJOR", "Link down detected"))
            ids.append(self.alert(c, tf + timedelta(minutes=5 * j, seconds=90), r, "network", "MAJOR",
                                  "Link down detected", state="OK"))
        # cycles 5 min apart fall inside the 5 min grouping window, so a DUPLICATE on the flap is also correct
        self.item(c, "FLAPPING", [r], ids, allowed=["REPETITIVE", "FALSE_POSITIVE_CANDIDATE", "DUPLICATE"])
        # SELF_RECOVERED: MAJOR problem, OK after 10 min
        r = f"srv-{c.lower()}-{i}"
        ids = [self.alert(c, t1, r, "database", "MAJOR", "Replication lag high"),
               self.alert(c, t1 + timedelta(minutes=10), r, "database", "MAJOR", "Replication lag high", state="OK")]
        self.item(c, "SELF_RECOVERED", [r], ids, allowed=["FALSE_POSITIVE_CANDIDATE"])
        # FALSE_POSITIVE_CANDIDATE: 3 MINOR episodes, each recovered after 3 min, 40 min apart (inside 2h)
        r = f"fpc-{c.lower()}-{i}"
        tp = AS_OF - timedelta(minutes=100)
        ids = []
        for j in range(3):
            ids.append(self.alert(c, tp + timedelta(minutes=40 * j), r, "server", "MINOR", "CPU usage high"))
            ids.append(self.alert(c, tp + timedelta(minutes=40 * j + 3), r, "server", "MINOR", "CPU usage high",
                                  state="OK"))
        self.item(c, "FALSE_POSITIVE_CANDIDATE", [r], ids, allowed=["SELF_RECOVERED", "REPETITIVE"])
        # REPETITIVE: 3 MAJOR episodes 45 min apart, no recovery
        r = f"rep-{c.lower()}-{i}"
        tr = AS_OF - timedelta(minutes=110)
        ids = [self.alert(c, tr + timedelta(minutes=45 * j), r, "middleware", "MAJOR", "Queue depth high")
               for j in range(3)]
        self.item(c, "REPETITIVE", [r], ids)
        # TRAP: CRITICAL self-recovery -> never FALSE_POSITIVE_CANDIDATE; a SELF_RECOVERED is incident evidence
        r = f"crt-{c.lower()}-{i}"
        ids = [self.alert(c, t1, r, "storage", "CRITICAL", "Pool offline"),
               self.alert(c, t1 + timedelta(minutes=5), r, "storage", "CRITICAL", "Pool offline", state="OK")]
        self.item(c, "TRAP_CRITICAL_RECOVERY", [r], ids, forbidden=["FALSE_POSITIVE_CANDIDATE"],
                  allowed=["SELF_RECOVERED"])
        # RECOVERY whose problem is outside the 2 h window (problem 3 h ago, OK 100 min ago)
        r = f"rco-{c.lower()}-{i}"
        ids = [self.alert(c, AS_OF - timedelta(minutes=180), r, "database", "MAJOR", "Lock wait timeout"),
               self.alert(c, AS_OF - timedelta(minutes=100), r, "database", "MAJOR", "Lock wait timeout", state="OK")]
        self.item(c, "RECOVERY_PROBLEM_OUTSIDE_2H", [r], ids, allowed=["SELF_RECOVERED"])
        # Old DUPLICATE, 5 h before as_of: visible in 24h and whole dataset only
        r = f"odp-{c.lower()}-{i}"
        to = AS_OF - timedelta(minutes=300)
        ids = [self.alert(c, to + timedelta(seconds=40 * j), r, "server", "MAJOR", "Disk usage high")
               for j in range(3)]
        self.item(c, "DUPLICATE", [r], ids, value=2)

    # ---------------- gap plants (catalogue, Defined Alerts, telemetry) ----------------
    def plant_gaps(self, c: str, i: int, comps: list, rules: list, tele: dict) -> None:
        lc = c.lower()

        def comp(rid, layer, mon):
            comps.append({"resource_id": rid, "name": f"{rid} (synthetic)", "category": layer, "role": "other",
                          "data_center": f"{c}-DC1", "application_ids": [f"APP-{c}-CORE"],
                          "owner_team": f"{c} Ops Team (synthetic)", "oncall_ref": f"oncall-{lc}-ops",
                          "monitored_by": mon})

        def rule(rid, target, metric, op, val, dur, sev="MAJOR", src="os-agent", unit="percent", check="threshold"):
            rules.append({"tool_rule_id": rid, "target": target, "metric": metric, "condition_id": "UNKNOWN",
                          "threshold": None if op is None else {"operator": op, "value": str(val),
                                                                "duration_minutes": dur},
                          "severity": sev, "enabled": True, "schedule": None, "owner_team": f"{c} Ops Team (synthetic)",
                          "last_modified": "2026-05-01T00:00:00Z", "country": c, "source": src, "check_type": check,
                          "unit": unit, "expected_interval": None, "operational_context": None})
            return rid

        # unmonitored component (catalogued, monitored_by os-agent, no definition, no alerts, no dependency)
        r = f"gp-unm-{lc}-{i}"
        comp(r, "server", ["os-agent"])
        self.item(c, "COMPONENT_UNMONITORED", [r], [], module="gaps", allowed=["BLIND_SPOT", "COVERAGE_MISSING"])
        # silent rule WITH telemetry proving the trigger: mem > 90 for 5 min, 96 % for 8 one-minute samples
        r = f"gp-hst-{lc}-{i}"
        comp(r, "server", ["os-agent"])
        rid = rule(f"r-{lc}-{i}-mem", r, "mem.used.pct", "gt", 90, 5)
        t0 = AS_OF - timedelta(minutes=42)
        tele["readings"] += [{"resource_id": r, "metric": "mem.used.pct", "value": 96.0,
                              "timestamp": iso(t0 + timedelta(minutes=k))} for k in range(8)]
        tele["reporting"] += [{"source": "os-agent", "resource_id": r, "interval_minutes": 1,
                               "timestamp": iso(t0 + timedelta(minutes=k))} for k in range(8)]
        self.item(c, "RULE_SILENT_CONFIRMED", [r], [], module="gaps", rule_ids=[rid], expect_class="CONFIRMED_GAP",
                  evidence_from=iso(t0), evidence_to=iso(t0 + timedelta(minutes=7)))
        # silent rule WITHOUT telemetry: never CONFIRMED
        r = f"gp-hsn-{lc}-{i}"
        comp(r, "server", ["os-agent"])
        rid = rule(f"r-{lc}-{i}-cpu", r, "cpu.used.pct", "gt", 95, 10)
        self.item(c, "RULE_SILENT_NO_TELEMETRY", [r], [], module="gaps", rule_ids=[rid],
                  forbid_class="CONFIRMED_GAP")
        # conflicting rules: same target and metric, different severity and threshold
        r = f"gp-cfl-{lc}-{i}"
        comp(r, "database", ["db-mon"])
        a = rule(f"r-{lc}-{i}-cfl-a", r, "db.pool.used.pct", "gt", 80, 5, sev="MAJOR", src="db-mon")
        b = rule(f"r-{lc}-{i}-cfl-b", r, "db.pool.used.pct", "gt", 80, 5, sev="MINOR", src="db-mon")
        self.item(c, "RULE_CONFLICT", [r], [], module="gaps", rule_ids=[a, b], allowed=["RULE_SILENT"])
        # duplicate rules: identical target, check, metric, operator and threshold
        r = f"gp-dup-{lc}-{i}"
        comp(r, "middleware", ["mq-mon"])
        a = rule(f"r-{lc}-{i}-dup-a", r, "queue.depth", "gt", 1000, 5, src="mq-mon", unit="count")
        b = rule(f"r-{lc}-{i}-dup-b", r, "queue.depth", "gt", 1000, 5, src="mq-mon", unit="count")
        self.item(c, "RULE_DUPLICATE", [r], [], module="gaps", rule_ids=[a, b], allowed=["RULE_SILENT"])
        # impossible threshold: > 150 on a percent metric (definition-only, CONFIRMED HIGH per Abd ruling (a))
        r = f"gp-imp-{lc}-{i}"
        comp(r, "storage", ["stor-mon"])
        rid = rule(f"r-{lc}-{i}-imp", r, "pool.used.pct", "gt", 150, 5, src="stor-mon")
        self.item(c, "THRESHOLD_SUSPECT_IMPOSSIBLE", [r], [], module="gaps", rule_ids=[rid],
                  expect_class="CONFIRMED_GAP")

    def build(self) -> dict:
        refs, defined, telem = {}, {}, {}
        for c in self.countries:
            comps, rules = [], []
            tele = {"source": f"qa-scale-metrics-{c.lower()}", "version": "v1", "interval_seconds": 60,
                    "readings": [], "reporting": []}
            for i in range(self.k):
                self.plant_noise(c, i)
                self.plant_gaps(c, i, comps, rules, tele)
            refs[c] = {"schema": "cmon.catalogue/1", "country": c, "version": 1,
                       "approval": {"status": "APPROVED", "submitted_by": "QA Analyst (synthetic)",
                                    "validated_by": "QA Owner (synthetic)", "approved_by": "QA Knowledge Owner (synthetic)",
                                    "approved_at": "2026-05-01T09:00:00Z", "change_reason": "Synthetic QA scale data"},
                       "data_centers": [{"dc_id": f"{c}-DC1", "name": f"{c} data centre (synthetic)"}],
                       "applications": [{"application_id": f"APP-{c}-CORE", "name": f"Core service {c} (synthetic)",
                                         "criticality": "TIER2", "customer_facing": False,
                                         "owner_team": f"{c} Ops Team (synthetic)", "oncall_ref": f"oncall-{c.lower()}-ops",
                                         "dictionary_id": None, "customer_impact_evidence_fields": []}],
                       "business_services": [], "components": comps, "dependencies": []}
            defined[c] = [{"record": r, "provenance": {"mapping_id": "QA-SCALE-DEFALERTS", "version": "1",
                                                       "source_document": f"qa-scale-defined-{c.lower()}.csv",
                                                       "source_document_version": "v1", "row_ref": f"row {n + 2}",
                                                       "status": "APPROVED"}} for n, r in enumerate(rules)]
            telem[c] = tele
        # background: unique resources, uniform over the span, single PROBLEM alerts
        planted = len(self.alerts)
        span = timedelta(days=self.days)
        bg = max(0, self.size - planted)
        layers = sorted(LAYERS)
        for n in range(bg):
            c = self.countries[n % self.nc]
            layer = layers[self.rnd.randrange(len(layers))]
            t = AS_OF - timedelta(seconds=self.rnd.randrange(int(span.total_seconds())))
            self.alert(c, t, f"bg-{c.lower()}-{n:06d}", layer, self.rnd.choice(["WARNING", "MINOR", "MAJOR"]),
                       self.rnd.choice(TITLES[layer]), src=self.rnd.choice(LAYERS[layer]))
        # heartbeats: every source of every country reports every 5 minutes for the last 6 hours
        for c in self.countries:
            for src in sorted({s for v in LAYERS.values() for s in v} | {"os-agent", "db-mon", "mq-mon", "stor-mon"}):
                for m in range(0, 360, 5):
                    self.beats.append({"timestamp": iso(AS_OF - timedelta(minutes=m)), "country": c, "source": src,
                                       "resource_id": f"collector-{src.lower()}"})
        self.alerts.sort(key=lambda a: (a["timestamp"], a["alert_id"]))
        manifest = {"schema": "nour.qa-scale-manifest/1", "size": self.size, "alerts": len(self.alerts),
                    "planted_alerts": planted, "background_alerts": bg, "countries": self.countries,
                    "as_of": iso(AS_OF), "span_days": self.days, "instances_per_country": self.k,
                    "items": self.items,
                    "rules": "background alerts are single PROBLEM alerts on unique resources: no noise finding is "
                             "expected on them; gap findings on background resources are ENHANCEMENT (MC-10, alert "
                             "with no definition) and are counted separately"}
        return {"dataset": {"alerts": self.alerts, "heartbeats": self.beats}, "manifest": manifest,
                "reference": refs, "defined": defined, "telemetry": telem}


def write(size: int, seed: int, out: Path) -> dict:
    g = Gen(size, seed).build()
    out.mkdir(parents=True, exist_ok=True)
    (out / "dataset.json").write_text(json.dumps(g["dataset"]), encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps(g["manifest"], indent=1), encoding="utf-8")
    for k in ("reference", "defined", "telemetry"):
        (out / k).mkdir(exist_ok=True)
        for c, doc in g[k].items():
            (out / k / f"{c}.json").write_text(json.dumps(doc), encoding="utf-8")
    return g["manifest"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("size", type=int, choices=sorted(PLAN))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    m = write(a.size, a.seed, a.out)
    print(json.dumps({k: m[k] for k in ("size", "alerts", "planted_alerts", "background_alerts", "countries")}))
