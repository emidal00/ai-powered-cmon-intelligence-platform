"""Vision-alignment demonstration VD (architecture-alignment.md section 4): run TODAY's engine.

Synthetic data only. No network, no model. This script calls ``cmon.intelligence.analyse()``
on the files under ``reference/``, ``alerts.json`` and ``heartbeats.json`` and prints, for
each demonstration criterion DM-1..DM-9 and DM-G, what the engine actually outputs.

It is NOT an answer key and asserts nothing. It does not read ``not_read_by_engine/``:
those files hold the knowledge today's engine cannot read yet (flows, relationship status,
location mapping, Defined Alerts, inventory, history, CMON dictionary).

Run from the repository root:  PYTHONPATH=src python docs/next-phase/vision-alignment/demo/run_demo.py
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timezone
from pathlib import Path

from cmon.intelligence import analyse, report_to_dict
from cmon.models import alert_from_dict, heartbeat_from_dict
from cmon.reference import load_country_reference

HERE = Path(__file__).resolve().parent
COUNTRY = "XA"
AS_OF = datetime(2026, 11, 17, 9, 20, tzinfo=timezone.utc)
NOT_TODAY = "not produced by today's engine"


def load(remove: tuple[str, ...] = ()):
    ref = {COUNTRY: load_country_reference(HERE / "reference", COUNTRY)}
    alerts = [alert_from_dict(a) for a in json.loads((HERE / "alerts.json").read_text(encoding="utf-8"))
              if a["alert_id"] not in remove]
    beats = [heartbeat_from_dict(h) for h in json.loads((HERE / "heartbeats.json").read_text(encoding="utf-8"))]
    return ref, alerts, beats


def run(ref, alerts, beats):
    return analyse(alerts, beats, ref, {COUNTRY: AS_OF})[COUNTRY]


def stmt(s: dict) -> str:
    refs = f" ({', '.join(s['refs'])})" if s.get("refs") else ""
    return f"[{s['label']}] {s['text']}{refs}"


def heading(sit: dict, title: str) -> list[dict]:
    return next((h["statements"] for h in sit["headings"] if h["title"].startswith(title)), [])


def members(sit: dict, d: dict) -> list[str]:
    eps = {e["episode_id"]: e for e in d["episodes"]}
    return sorted({eps[e]["resource_id"] for e in sit["episode_ids"] if e in eps})


def alert_ids(sit: dict) -> list[str]:
    return sit["snapshot"]["alert_ids"]


def section(title: str) -> None:
    print("\n" + "=" * 78 + f"\n{title}\n" + "=" * 78)


def situations_overview(d: dict) -> None:
    for n, s in enumerate(d["situations"], 1):
        print(f"  S{n} {s['situation_key']}: {s['recommendation']} | tier {s['review_tier']} | members "
              f"{', '.join(members(s, d))} | alerts {', '.join(alert_ids(s))}")


def main() -> None:
    ref, alerts, beats = load()
    rep = run(ref, alerts, beats)
    d = report_to_dict(rep)
    cat = ref[COUNTRY].catalogue
    t = d["totals"]
    print("VD demonstration: today's engine output (synthetic test result; NOT an answer key)")
    print(f"as_of {AS_OF.isoformat()} | reference: {'; '.join(d['reference_versions'])}")
    print(f"Totals: {t['alerts']} alerts ({t['problem_alerts']} problem, {t['recovery_alerts']} recovery) -> "
          f"{t['problem_groups']} problem groups, {t['recovery_groups']} recovery groups, {t['duplicates']} "
          f"duplicates; {len(d['episodes'])} episodes; {t['situations']} situations")
    situations_overview(d)
    main_sit = max(d["situations"], key=lambda s: len(s["episode_ids"]))
    others = [s for s in d["situations"] if s is not main_sit]

    section("DM-1 Understand the application")
    for s in heading(main_sit, "Affected applications"):
        print("  " + stmt(s))
    print("  Dependency-graph nodes (main situation), by layer:")
    for n in sorted(main_sit["dependency_graph"]["nodes"], key=lambda n: (n.get("layer") is None, n.get("layer") or 0,
                                                                            n["id"])):
        print(f"    layer {n.get('layer')} {n['kind']:<11} {n['id']:<16} category {n.get('category')} "
              f"context {n.get('context')} status {n.get('status')}")
    print(f"  Purpose / business functions text: {NOT_TODAY} (no catalogue field)")

    section("DM-2 Relevant transaction and dependency path")
    for ln in main_sit["links"]:
        print(f"  link: {ln['path']} [{ln['catalogue_ref']}]")
    for p in main_sit["dependency_graph"]["impact_paths"]:
        print("  impact path: " + stmt(p["statement"]))
    print(f"  Affected function / flow scope (operation attribute, flows.json): {NOT_TODAY}")

    section("DM-3 Correlate related alerts across layers")
    eps = {e["episode_id"]: e for e in d["episodes"]}
    cats = sorted({eps[e]["category"] for e in main_sit["episode_ids"] if e in eps})
    srcs = sorted({a.source for a in alerts if a.alert_id in alert_ids(main_sit)})
    print(f"  Main situation {main_sit['situation_key']} members: {', '.join(members(main_sit, d))}")
    print(f"  Layers (categories): {', '.join(cats)} ({len(cats)}); sources: {', '.join(srcs)} ({len(srcs)})")
    for s in heading(main_sit, "Related events"):
        print("  " + stmt(s))

    section("DM-4 Exclude unrelated alerts")
    for s in others:
        print(f"  {s['situation_key']}: members {', '.join(members(s, d))}; alerts {', '.join(alert_ids(s))}")
        for x in heading(s, "Related events"):
            print("    " + stmt(x))
    print(f"  Exclusion reasons (shared-HCI note, off-flow): {NOT_TODAY}")

    section("DM-5 Potential root cause")
    for s in heading(main_sit, "Probable root cause"):
        print("  " + stmt(s))
    for c in main_sit["candidates"]:
        for w in c.get("why_not", []):
            print(f"  why not {c['resource_id']}: " + stmt(w))
    for w in main_sit["explainability"]["what_would_change"]:
        print("  what would change the recommendation: " + stmt(w))

    section("DM-6 Monitoring blind spot")
    for n, s in enumerate(d["situations"], 1):
        for x in heading(s, "Missing information"):
            if "not monitored" in x["text"] or "no alert or heartbeat" in x["text"]:
                print(f"  S{n}: " + stmt(x))
    print(f"  Monitoring findings (CONFIRMED GAP / MISSING KNOWLEDGE / INSUFFICIENT EVIDENCE, Defined Alerts, "
          f"inventory): {NOT_TODAY}")

    section("DM-7 Unnecessary alert noise")
    print(f"  {t['problem_alerts']} problem alerts -> {t['problem_groups']} problem groups -> {t['situations']} "
          f"situations; duplicates {t['duplicates']}")
    for g in d["groups"]:
        if g.get("kind", "problem") != "recovery" and len(g.get("alert_ids", [])) > 1:
            print(f"  group {g['group_id']} on {g['resource_id']}: {len(g['alert_ids'])} alerts "
                  f"({', '.join(g['alert_ids'])})")
    per_ep = {}
    for e in d["episodes"]:
        per_ep.setdefault(e["resource_id"], []).append(e)
        if len(e["problem_group_ids"]) > 1 or e["flapping"]:
            print(f"  episode {e['episode_id']} on {e['resource_id']}: {len(e['problem_group_ids'])} problem "
                  f"groups, flap count {e['flap_count']}, flapping {e['flapping']}, state {e['state']}")
    lead = main_sit["candidates"][0] if main_sit["candidates"] else None
    if lead:
        sym = [c["resource_id"] for c in main_sit["candidates"] if c["role"] == "probable_symptom"]
        print(f"  Probable symptoms of the leading candidate {lead['resource_id']}: {', '.join(sym)}")
    print(f"  Main situation recommendation: {main_sit['recommendation']}")
    print(f"  Non-actionable history counts (history.json): {NOT_TODAY}")

    section("DM-8 Explain conclusions and recommended actions")
    for n, s in enumerate(d["situations"], 1):
        print(f"  S{n} {s['recommendation']}: " + "; ".join(x["text"] for x in s["explainability"]["why"][:1]))
    for c in main_sit["contacts"]:
        o = c["ownership"]
        print(f"  contact ({c['role']}): {c['owner_team']} ({c['oncall_ref']}), ownership {o['status']} "
              f"{o['reason']}")
    labels = {x["label"] for s in d["situations"] for h in s["headings"] for x in h["statements"]}
    print(f"  Heading titles: {', '.join(h['title'] for h in main_sit['headings'])}")
    print(f"  Statement labels used: {', '.join(sorted(labels))}")
    print(f"  Ordered next checks (IS-1) and monitoring recommendations: {NOT_TODAY}")

    section("DM-9 Incomplete knowledge, no invented relationships")
    for n, s in enumerate(d["situations"], 1):
        for x in heading(s, "Missing information"):
            if "192.0.2.17" in x["text"] or "fraud01" in x["text"]:
                print(f"  S{n}: " + stmt(x))
    edges = {dep.render() for dep in cat.dependencies()}
    used, invented = 0, []
    for s in d["situations"]:
        for ln in s["links"]:
            for hop in ln["path"].split(", "):
                used += 1
                if hop not in edges:
                    invented.append(hop)
    print(f"  Link hops checked against catalogue dependencies: {used}; not in the catalogue: {len(invented)} "
          f"{invented if invented else ''}")
    print(f"  Inventory match for 192.0.2.17 (MC-14), M12 for edgeless components, suggested relationships "
          f"(P-0001): {NOT_TODAY}")

    section("DM-G Determinism (5 seeded shuffles)")
    base = json.dumps(d, sort_keys=True)
    same = 0
    for seed in range(5):
        a2, b2 = list(alerts), list(beats)
        random.Random(seed).shuffle(a2)
        random.Random(seed).shuffle(b2)
        same += json.dumps(report_to_dict(run(ref, a2, b2)), sort_keys=True) == base
    print(f"  Byte-identical report_to_dict under shuffles: {same} of 5. No network or model calls are made.")

    section("VD-V1 (remove VD-02, VD-03, VD-04)")
    r1 = run(*load(remove=("VD-02", "VD-03", "VD-04")))
    d1 = report_to_dict(r1)
    situations_overview(d1)
    for n, s in enumerate(d1["situations"], 1):
        for x in heading(s, "Missing information"):
            if "has no alert or heartbeat" in x["text"] or "not monitored" in x["text"]:
                print(f"  S{n}: " + stmt(x))


if __name__ == "__main__":
    main()
