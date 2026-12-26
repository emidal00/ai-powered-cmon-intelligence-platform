"""Build the synthetic noise-baseline datasets (Tala, Dev-2). Synthetic data only.

Writes ``datasets/<name>/`` next to this file:

* ``alerts.json``, ``heartbeats.json``, ``meta.json`` (as_of, coverage);
* ``truth.json``: the true duplicate groups (and, for the hand cases, the noise type
  of each case and the true situations), declared from how the data is built,
  never from the engine's output;
* ``reference/partial/`` and ``reference/full/``: the reference data for those
  knowledge levels. Knowledge level "none" uses no reference data at all.

Datasets:

* ``gen-s1``, ``gen-s2``, ``gen-s3``: shifts from ``cmon.synthetic.generate_dataset``
  (60 incidents, seeds 1-3, related_ratio 0.3, 4 countries). Partial = a catalogue
  with every other resource; full = every resource plus one dictionary per country.
  The generator has no topology, so neither catalogue has edges.
* ``hand``: hand-made cases, one or more per noise type (business-alignment.md
  section 4), in countries XC and XD. Partial = the catalogue without xc-pay-db01,
  xc-hr-app01 and xc-pay-app02, no dictionaries, no sources; full = the whole
  catalogue, a dictionary, a source registry and heartbeats.

Rebuild (deterministic): ``PYTHONPATH=src python docs/next-phase/noise-baseline/build_datasets.py``
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cmon.models import Category
from cmon.similarity import condition_tokens
from cmon.synthetic import CATALOG, generate_dataset

HERE = Path(__file__).resolve().parent
OUT = HERE / "datasets"
APPROVAL = {"status": "APPROVED", "submitted_by": "Analyst Rana (synthetic)", "validated_by": "App Owner Sami (synthetic)",
            "approved_by": "Knowledge Owner Lina (synthetic)", "approved_at": "2026-01-01T09:00:00Z",
            "change_reason": "Synthetic reference data for the noise-reduction baseline"}


def write(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, sort_keys=False) + "\n", encoding="utf-8")


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def catalogue(country: str, apps: list[dict], comps: list[dict], edges: list[tuple[str, str, str]]) -> dict:
    return {"schema": "cmon.catalogue/1", "country": country, "version": 1, "approval": APPROVAL,
            "data_centers": [{"dc_id": f"{country}-DC1", "name": f"{country} data centre 1 (synthetic)"}],
            "applications": apps,
            "business_services": [],
            "components": [{**c, "data_center": f"{country}-DC1"} for c in comps],
            "dependencies": [{"from": a, "to": b, "type": t} for a, b, t in edges]}


def app(country: str, aid: str, name: str, crit: str, facing: bool, team: str, dictionary: str | None) -> dict:
    return {"application_id": f"APP-{country}-{aid}", "name": name, "criticality": crit, "customer_facing": facing,
            "owner_team": team, "oncall_ref": "oncall-" + team.lower().replace(" ", "-"), "dictionary_id": dictionary,
            "customer_impact_evidence_fields": []}


def comp(rid: str, category: str, role: str, apps: list[str], team: str, monitored_by: list[str]) -> dict:
    return {"resource_id": rid, "name": f"{rid} (synthetic)", "category": category, "role": role,
            "application_ids": apps, "owner_team": team, "oncall_ref": "oncall-" + team.lower().replace(" ", "-"),
            "monitored_by": monitored_by}


def dictionary(country: str, did: str, team: str, conditions: list[dict]) -> dict:
    return {"schema": "cmon.dictionary/1", "dictionary_id": did, "country": country, "version": 1,
            "owner": {"team": team, "contact_ref": "team-" + country.lower() + "-ops"}, "approval": APPROVAL,
            "synonyms": {}, "noise_words": [], "problem_phrases": [], "recovery_phrases": [], "conditions": conditions}


# --------------------------------------------------------------------------------------
# Generator shifts
# --------------------------------------------------------------------------------------

ROLE = {Category.APPLICATION: "microservice", Category.DATABASE: "database", Category.MIDDLEWARE: "message_queue",
        Category.NETWORK: "network_switch", Category.SERVER: "os_host", Category.STORAGE: "storage_array"}


def generator_conditions() -> list[dict]:
    """One dictionary condition per generator condition: the tokens shared by all its title variants."""
    out = []
    for cat, (_, conds) in CATALOG.items():
        for cid, titles in sorted(conds.items()):
            common = frozenset.intersection(*(condition_tokens(t) for t in titles))
            if common:
                out.append({"condition_id": f"gen_{cid}", "name": f"Generator condition {cid}",
                            "condition_class": "other", "match_tokens": [sorted(common)],
                            "categories": [cat.value]})
    return out


def build_generator(seed: int) -> None:
    name = f"gen-s{seed}"
    ds = generate_dataset(60, seed=seed, related_ratio=0.3)
    alerts = sorted(ds.alerts, key=lambda a: (a.timestamp, a.alert_id))
    d = OUT / name
    write(d / "alerts.json", [{"alert_id": a.alert_id, "timestamp": iso(a.timestamp), "country": a.country,
                               "resource_id": a.resource_id, "source": a.source, "category": a.category.value,
                               "severity": a.severity.name.lower(), "title": a.title, "description": a.description,
                               "location": a.location, "state": None} for a in alerts])
    write(d / "heartbeats.json", [])
    write(d / "meta.json", {"name": name, "description": f"generate_dataset(60, seed={seed}, related_ratio=0.3)",
                            "as_of": None, "coverage_start": None})
    write(d / "truth.json", {"source": "generator ground truth (expected_groups); siblings are separate groups",
                             "groups": [sorted(g) for g in ds.expected_groups]})
    conds = generator_conditions()
    for country in sorted({a.country for a in alerts}):
        res = sorted({(a.resource_id, a.category) for a in alerts if a.country == country})
        apps = [app(country, "GEN", f"Generator application {country} (synthetic)", "TIER2", False,
                    f"{country} Operations Team", None)]
        full = [comp(r, c.value, ROLE[c], [f"APP-{country}-GEN"], f"{country} Operations Team", []) for r, c in res]
        write(d / "reference" / "partial" / country / "catalogue.json", catalogue(country, apps, full[::2], []))
        apps_full = [dict(apps[0], dictionary_id=f"DICT-{country}-GEN")]
        write(d / "reference" / "full" / country / "catalogue.json", catalogue(country, apps_full, full, []))
        write(d / "reference" / "full" / country / "dictionaries" / f"DICT-{country}-GEN.json",
              dictionary(country, f"DICT-{country}-GEN", f"{country} Operations Team", conds))


# --------------------------------------------------------------------------------------
# Hand-made noise cases
# --------------------------------------------------------------------------------------

DAY = datetime(2026, 6, 1, tzinfo=timezone.utc)


def at(hms: str) -> datetime:
    h, m, s = (int(x) for x in hms.split(":"))
    return DAY + timedelta(hours=h, minutes=m, seconds=s)


def build_hand() -> None:
    d = OUT / "hand"
    A: list[dict] = []
    cases: dict[str, dict] = {}

    def add(case, aid, hms, country, rid, src, cat, sev, title, state="PROBLEM"):
        A.append({"alert_id": aid, "timestamp": iso(at(hms)), "country": country, "resource_id": rid, "source": src,
                  "category": cat, "severity": sev, "title": title, "description": "", "location": None,
                  "state": state})
        cases[case]["alert_ids"].append(aid)

    def case(cid, noise, note, groups):
        cases[cid] = {"noise_type": noise, "note": note, "alert_ids": [], "true_groups": groups}

    case("NOTDUP-RES", "not noise", "same title on two resources: two groups", [["H-01"], ["H-02"]])
    add("NOTDUP-RES", "H-01", "07:00:00", "XC", "xc-pay-app01", "apm", "application", "warning", "CPU usage high")
    add("NOTDUP-RES", "H-02", "07:01:00", "XC", "xc-pay-app02", "apm", "application", "warning", "CPU usage high")
    case("NOTDUP-COND", "not noise", "same resource, different condition: its own group", [["H-03"]])
    add("NOTDUP-COND", "H-03", "07:01:30", "XC", "xc-pay-app02", "apm", "application", "warning", "Memory usage high")

    case("DUP-SAME", "duplicate", "4 repeats from one source within the window: one group",
         [["H-04", "H-05", "H-06", "H-07"]])
    for i, s in enumerate(("08:00:00", "08:01:00", "08:02:00", "08:03:00")):
        add("DUP-SAME", f"H-{4 + i:02d}", s, "XC", "xc-pay-mq01", "mq-mon", "middleware", "warning", "Queue depth high")

    case("DUP-XSRC", "duplicate (cross-source)", "3 sources, reworded titles, within 90 s: one group",
         [["H-08", "H-09", "H-10"]])
    add("DUP-XSRC", "H-08", "08:30:00", "XC", "xc-hr-app01", "apm", "application", "major", "HTTP 5xx error rate high")
    add("DUP-XSRC", "H-09", "08:30:40", "XC", "xc-hr-app01", "log-mon", "application", "major", "High HTTP 5xx errors")
    add("DUP-XSRC", "H-10", "08:31:30", "XC", "xc-hr-app01", "probe", "application", "major",
        "HTTP 5xx error rate exceeded threshold")
    case("TWIN-XD", "duplicate (cross-source), other country", "the same three alerts in XD: never merged with XC",
         [["H-11", "H-12", "H-13"]])
    add("TWIN-XD", "H-11", "08:30:00", "XD", "xc-hr-app01", "apm", "application", "major", "HTTP 5xx error rate high")
    add("TWIN-XD", "H-12", "08:30:40", "XD", "xc-hr-app01", "log-mon", "application", "major", "High HTTP 5xx errors")
    add("TWIN-XD", "H-13", "08:31:30", "XD", "xc-hr-app01", "probe", "application", "major",
        "HTTP 5xx error rate exceeded threshold")

    case("REP-GROUPS", "repetitive (within one episode)", "every 8 min x4: 4 groups, one episode",
         [["H-14"], ["H-15"], ["H-16"], ["H-17"]])
    for i, s in enumerate(("09:00:00", "09:08:00", "09:16:00", "09:24:00")):
        add("REP-GROUPS", f"H-{14 + i}", s, "XC", "xc-pay-cache01", "infra-mon", "server", "warning", "Memory usage high")
    case("REP-EPISODES", "repetitive (separate episodes)", "every 40 min x4, beyond the 30 min episode gap: 4 episodes",
         [["H-18"], ["H-19"], ["H-20"], ["H-21"]])
    for i, s in enumerate(("09:00:00", "09:40:00", "10:20:00", "11:00:00")):
        add("REP-EPISODES", f"H-{18 + i}", s, "XC", "xc-pay-batch01", "backup-mon", "server", "warning",
            "Backup job failed")

    case("FLAP", "flapping", "problem and recovery alternate 4 times in 35 min: one flapping episode",
         [["H-22"], ["H-24"], ["H-26"], ["H-28"]])
    for i, (p, ok) in enumerate((("10:00:00", "10:05:00"), ("10:10:00", "10:15:00"), ("10:20:00", "10:25:00"),
                                 ("10:30:00", "10:35:00"))):
        add("FLAP", f"H-{22 + 2 * i}", p, "XC", "xc-pay-lb01", "net-mon", "network", "major", "Interface link down")
        add("FLAP", f"H-{23 + 2 * i}", ok, "XC", "xc-pay-lb01", "net-mon", "network", "info", "Interface link down",
            "OK")

    case("CASCADE", "cascading", "storage -> database -> application along catalogue edges within 3 min",
         [["H-30"], ["H-31"], ["H-32", "H-33"]])
    add("CASCADE", "H-30", "11:00:00", "XC", "xc-pay-stor01", "stor-mon", "storage", "major", "Volume write latency high")
    add("CASCADE", "H-31", "11:01:30", "XC", "xc-pay-db01", "db-mon", "database", "major", "Slow queries on payments")
    add("CASCADE", "H-32", "11:02:30", "XC", "xc-pay-app01", "apm", "application", "major",
        "Transaction response time high")
    add("CASCADE", "H-33", "11:03:00", "XC", "xc-pay-app01", "apm", "application", "major",
        "Transaction response time high")
    case("UNRELATED", "not noise (concurrent, unrelated)", "another application at the same time: separate",
         [["H-34"]])
    add("UNRELATED", "H-34", "11:02:00", "XC", "xc-hr-app01", "apm", "application", "warning", "Login page slow")
    case("UNMAPPED", "repetitive on an unmapped resource", "never in any catalogue; two episodes 44 min apart",
         [["H-35"], ["H-36"]])
    add("UNMAPPED", "H-35", "11:01:00", "XC", "192.0.2.50", "infra-mon", "server", "major", "Host memory high")
    add("UNMAPPED", "H-36", "11:45:00", "XC", "192.0.2.50", "infra-mon", "server", "major", "Host memory high")

    case("NONACT", "potentially non-actionable", "INFO only (Rule 4) and a WARNING that recovers in 3 min",
         [["H-37"], ["H-38"]])
    add("NONACT", "H-37", "11:30:00", "XC", "xc-hr-app01", "infra-mon", "application", "info", "Disk usage 70 percent")
    add("NONACT", "H-38", "11:31:00", "XC", "xc-pay-cache01", "infra-mon", "server", "warning",
        "Certificate expires in 30 days")
    add("NONACT", "H-39", "11:34:00", "XC", "xc-pay-cache01", "infra-mon", "server", "info",
        "Certificate expires in 30 days", "OK")
    case("CRITICAL", "safety", "one CRITICAL alert: must lead to CALL and never be hidden", [["H-40"]])
    add("CRITICAL", "H-40", "11:55:00", "XC", "xc-pay-app01", "apm", "application", "critical", "Payment API unavailable")

    A.sort(key=lambda a: (a["timestamp"], a["alert_id"]))
    write(d / "alerts.json", A)
    write(d / "meta.json", {"name": "hand", "description": "hand-made noise cases, countries XC and XD",
                            "as_of": {"XC": "2026-06-01T12:00:00Z", "XD": "2026-06-01T12:00:00Z"},
                            "coverage_start": {"XC": "2026-06-01T06:00:00Z", "XD": "2026-06-01T06:00:00Z"}})
    true_sits = [["H-30", "H-31", "H-32", "H-33"]]  # the cascade; every other problem episode is its own situation
    write(d / "truth.json", {"source": "declared by construction (business-alignment.md section 4 definitions)",
                             "cases": cases, "groups": [g for c in cases.values() for g in c["true_groups"]],
                             "cascade_situation_full": true_sits[0],
                             "expected_noise": {"duplicate_groups": 3, "cross_source_groups": 2,
                                                "repetitive_episodes_within": 1, "repetitive_keys_across_episodes": 2,
                                                "flapping_episodes": 1, "cascades_full": 1}})

    # Reference: XC (partial and full) and XD (full only: XD stays reference-free at partial)
    pay = app("XC", "PAY", "Payments (synthetic)", "TIER1", True, "XC Payments Team", "DICT-XC-PAY")
    hr = app("XC", "HR", "HR portal (synthetic)", "TIER3", False, "XC HR Team", None)
    comps = [comp("xc-pay-app01", "application", "microservice", ["APP-XC-PAY"], "XC Payments Team", ["apm"]),
             comp("xc-pay-app02", "application", "microservice", ["APP-XC-PAY"], "XC Payments Team", ["apm"]),
             comp("xc-pay-db01", "database", "database", ["APP-XC-PAY"], "XC Database Team", ["db-mon"]),
             comp("xc-pay-stor01", "storage", "storage_array", ["APP-XC-PAY"], "XC Storage Team", ["stor-mon"]),
             comp("xc-pay-mq01", "middleware", "message_queue", ["APP-XC-PAY"], "XC Integration Team", ["mq-mon"]),
             comp("xc-pay-cache01", "server", "cache", ["APP-XC-PAY"], "XC Unix Team", ["infra-mon"]),
             comp("xc-pay-batch01", "server", "batch_host", ["APP-XC-PAY"], "XC Unix Team", ["backup-mon"]),
             comp("xc-pay-lb01", "network", "load_balancer", ["APP-XC-PAY"], "XC Network Team", ["net-mon"]),
             comp("xc-hr-app01", "application", "microservice", ["APP-XC-HR"], "XC HR Team",
                  ["apm", "log-mon", "probe", "infra-mon"])]
    edges = [("xc-pay-app01", "xc-pay-db01", "stores_in"), ("xc-pay-app02", "xc-pay-db01", "stores_in"),
             ("xc-pay-db01", "xc-pay-stor01", "uses_storage"), ("xc-pay-app01", "xc-pay-mq01", "publishes_to"),
             ("xc-pay-app01", "xc-pay-cache01", "calls"), ("xc-pay-lb01", "xc-pay-app01", "routes_via")]
    edges = [(a, b, t) if t != "routes_via" else (b, a, t) for a, b, t in edges]  # app01 routes_via lb01
    drop = {"xc-pay-db01", "xc-hr-app01", "xc-pay-app02"}
    part_comps = [c for c in comps if c["resource_id"] not in drop]
    part_edges = [e for e in edges if e[0] not in drop and e[1] not in drop]
    write(d / "reference" / "partial" / "XC" / "catalogue.json",
          catalogue("XC", [dict(pay, dictionary_id=None), hr], part_comps, part_edges))
    write(d / "reference" / "full" / "XC" / "catalogue.json", catalogue("XC", [pay, hr], comps, edges))
    write(d / "reference" / "full" / "XC" / "dictionaries" / "DICT-XC-PAY.json", dictionary("XC", "DICT-XC-PAY",
          "XC Payments Team", [
              {"condition_id": "stor_write_latency", "name": "Storage write latency", "condition_class": "latency",
               "cause_hint": "cause", "match_tokens": [["filesystem", "write", "latency"]], "categories": ["storage"]},
              {"condition_id": "db_slow_queries", "name": "Slow queries", "condition_class": "latency",
               "match_tokens": [["latency", "queries"]], "categories": ["database"]},
              {"condition_id": "txn_response_time", "name": "Transaction response time",
               "condition_class": "latency", "match_tokens": [["response", "time"]]},
              {"condition_id": "link_down", "name": "Interface link down", "condition_class": "connectivity",
               "match_tokens": [["link"]], "categories": ["network"]}]))
    sources = ["apm", "backup-mon", "db-mon", "infra-mon", "log-mon", "mq-mon", "net-mon", "probe", "stor-mon"]
    write(d / "reference" / "full" / "XC" / "sources.json", {
        "schema": "cmon.sources/1", "country": "XC", "version": 1, "approval": APPROVAL,
        "sources": [{"source_id": s, "expected_reporting_interval_minutes": 5, "stateless": False} for s in sources]})
    write(d / "reference" / "full" / "XD" / "catalogue.json", catalogue("XD", [
        app("XD", "HR", "HR portal (synthetic)", "TIER3", False, "XD HR Team", None)], [
        comp("xc-hr-app01", "application", "microservice", ["APP-XD-HR"], "XD HR Team", ["apm", "log-mon", "probe"])],
        []))
    # Heartbeats (used at the full level only): every 5 min from 06:00 to 12:00 for each monitored pair in XC.
    beats = []
    for c in comps:
        for s in c["monitored_by"]:
            t = at("06:00:00")
            while t <= at("12:00:00"):
                beats.append({"country": "XC", "resource_id": c["resource_id"], "source": s, "timestamp": iso(t),
                              "healthy": None, "condition_id": None})
                t += timedelta(minutes=5)
    write(d / "heartbeats.json", beats)

    # hand-t1040: the same cases cut at as_of 10:40, while the FLAP case is inside the R1.20 window.
    t = OUT / "hand-t1040"
    cut = "2026-06-01T10:40:00Z"
    keep = [a for a in A if a["timestamp"] <= cut]
    ids = {a["alert_id"] for a in keep}
    write(t / "alerts.json", keep)
    write(t / "heartbeats.json", [b for b in beats if b["timestamp"] <= cut])
    write(t / "meta.json", {"name": "hand-t1040", "description": "hand cut at as_of 10:40",
                            "as_of": {"XC": cut, "XD": cut},
                            "coverage_start": {"XC": "2026-06-01T06:00:00Z", "XD": "2026-06-01T06:00:00Z"}})
    tcases = {k: {**c, "alert_ids": [i for i in c["alert_ids"] if i in ids],
                  "true_groups": [g for g in ([[i for i in g if i in ids] for g in c["true_groups"]]) if g]}
              for k, c in cases.items()}
    tcases = {k: c for k, c in tcases.items() if c["alert_ids"]}
    write(t / "truth.json", {"source": "hand truth restricted to alerts at or before 10:40", "cases": tcases,
                             "groups": [g for c in tcases.values() for g in c["true_groups"]],
                             "cascade_situation_full": []})
    for lvl in ("partial", "full"):
        for f in sorted((d / "reference" / lvl).rglob("*.json")):
            write(t / f.relative_to(d), json.loads(f.read_text(encoding="utf-8")))


if __name__ == "__main__":
    for seed in (1, 2, 3):
        build_generator(seed)
    build_hand()
    print("datasets written to", OUT)
