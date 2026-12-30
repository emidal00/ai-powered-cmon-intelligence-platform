"""Noise-reduction baseline of today's engine, per knowledge level (Tala, Dev-2).

For every dataset under ``datasets/`` and each knowledge level (none / partial / full),
runs ``cmon.intelligence.analyse()`` and reports:

* volume: alerts in -> problem groups -> episodes -> situations, and the reduction ratios;
* noise: duplicates collapsed, cross-source groups, repetitive episodes (more than one
  problem group) and repeated keys (one resource and condition in more than one episode),
  flapping episodes, multi-component situations (cascades) and probable symptoms,
  NO ACTION groups (Rule 4);
* grouping accuracy against the dataset's declared truth (pairwise precision and recall);
* safety invariants: 0 lost or doubled alert IDs, 0 cross-country groups or situations,
  every CRITICAL alert in a CALL group and a CALL situation, the same output under 5
  seeded shuffles, and (level none) problem groups equal to ``group_alerts`` alone, the
  path ``cmon.demo`` uses.

Synthetic test result; no network, no model. Asserts nothing: it prints, and exits 1 only
if a safety invariant fails.

Run: ``PYTHONPATH=src python docs/next-phase/noise-baseline/run_baseline.py [--json]``
"""

from __future__ import annotations

import json
import random
import sys
from datetime import datetime
from pathlib import Path

from cmon.grouping import group_alerts
from cmon.intelligence import analyse, report_to_dict
from cmon.models import alert_from_dict, heartbeat_from_dict
from cmon.reference import load_country_reference

HERE = Path(__file__).resolve().parent
DATASETS = HERE / "datasets"
LEVELS = ("none", "partial", "full")
SHUFFLES = 5


def _ts(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def load(name: str):
    d = DATASETS / name
    alerts = [alert_from_dict(a) for a in json.loads((d / "alerts.json").read_text(encoding="utf-8"))]
    beats = [heartbeat_from_dict(h) for h in json.loads((d / "heartbeats.json").read_text(encoding="utf-8"))]
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    truth = json.loads((d / "truth.json").read_text(encoding="utf-8"))
    return alerts, beats, meta, truth


def reference_for(name: str, level: str):
    if level == "none":
        return None
    root = DATASETS / name / "reference" / level
    return {c.name: load_country_reference(root, c.name) for c in sorted(root.iterdir()) if c.is_dir()}


def run(alerts, beats, ref, meta, level):
    countries = {a.country for a in alerts}
    as_of = {c: _ts(t) for c, t in (meta.get("as_of") or {}).items() if c in countries} or None
    cov = {c: _ts(t) for c, t in (meta.get("coverage_start") or {}).items() if c in countries} or None
    # Heartbeats are knowledge too: only the full level gets them.
    return analyse(alerts, beats if level == "full" else [], ref, as_of, coverage_start=cov)


def pair_counts(predicted: list[list[str]], actual: list[list[str]]) -> tuple[int, int, int]:
    def pairs(groups):
        return {(a, b) for g in groups for i, a in enumerate(sorted(g)) for b in sorted(g)[i + 1:]}
    p, t = pairs(predicted), pairs(actual)
    return len(p & t), len(p - t), len(t - p)


def measure(name: str, level: str) -> dict:
    alerts, beats, meta, truth = load(name)
    ref = reference_for(name, level)
    reports = run(alerts, beats, ref, meta, level)
    dicts = {c: report_to_dict(r) for c, r in reports.items()}
    by_id = {a.alert_id: a for a in alerts}
    groups = [g for d in dicts.values() for g in d["groups"]]
    problem = [g for g in groups if g["kind"] != "recovery"]
    episodes = [e for d in dicts.values() for e in d["episodes"]]
    sits = [(c, s) for c, d in dicts.items() for s in d["situations"]]
    # The engine's own recurrence key (T8 / PI-1 alert_index): condition_id, else the condition tokens.
    ckey = {row["alert_id"]: row["condition_key"] for _, s in sits for row in s["snapshot"]["alert_index"]}
    lead = {g["group_id"]: g["lead_alert_id"] for g in problem}
    keys: dict[tuple, int] = {}
    for e in episodes:
        k = (by_id[lead[e["problem_group_ids"][0]]].country, e["resource_id"], ckey.get(lead.get(e["problem_group_ids"][0], ""), ""))
        keys[k] = keys.get(k, 0) + 1
    n_problem = sum(g["problem_count"] for g in groups)

    # Safety invariants
    seen = [i for g in groups for i in g["alert_ids"]]
    lost = sorted(set(by_id) - set(seen))
    doubled = sorted({i for i in seen if seen.count(i) > 1})
    cross_groups = sum(1 for g in groups if {by_id[i].country for i in g["alert_ids"]} != {g["country"]})
    cross_sits = sum(1 for c, s in sits if any(by_id[i].country != c for i in s["snapshot"]["alert_ids"]))
    crit = [a.alert_id for a in alerts if a.severity.name == "CRITICAL"]
    gof = {i: g for g in groups for i in g["alert_ids"]}
    sof = {i: s for _, s in sits for i in s["snapshot"]["alert_ids"]}
    crit_hidden = [i for i in crit if gof.get(i, {}).get("recommendation") != "call_administrator"
                   or sof.get(i, {}).get("recommendation") != "call_administrator"]
    base = json.dumps(dicts, sort_keys=True)
    stable = 0
    for seed in range(SHUFFLES):
        a2, b2 = list(alerts), list(beats)
        random.Random(seed).shuffle(a2)
        random.Random(seed).shuffle(b2)
        stable += json.dumps({c: report_to_dict(r) for c, r in run(a2, b2, ref, meta, level).items()},
                             sort_keys=True) == base
    demo_parity = None
    if level == "none":
        plain = sorted(sorted(g.alert_ids) for g in group_alerts(alerts) if not g.is_recovery)
        demo_parity = plain == sorted(sorted(g["alert_ids"]) for g in problem)

    tp, fp, fn = pair_counts([g["alert_ids"] for g in problem],
                             [g for g in truth["groups"] if all(by_id[i].state is None or by_id[i].state.value
                                                                != "OK" for i in g)])
    exact = len({tuple(sorted(g["alert_ids"])) for g in problem} & {tuple(sorted(g)) for g in truth["groups"]})
    cascades = [s for _, s in sits if len({e for e in s["episode_ids"]}) > 1
                and len({ep["resource_id"] for ep in episodes if ep["episode_id"] in s["episode_ids"]}) > 1]
    out = {
        "dataset": name, "level": level, "countries": sorted(dicts),
        "alerts": len(alerts), "problem_alerts": n_problem, "recovery_alerts": len(alerts) - n_problem,
        "problem_groups": len(problem), "recovery_groups": len(groups) - len(problem),
        "episodes": len(episodes), "situations": len(sits),
        "alerts_per_group": round(n_problem / len(problem), 2) if problem else None,
        "alerts_per_situation": round(n_problem / len(sits), 2) if sits else None,
        "duplicates_collapsed": n_problem - len(problem),
        "cross_source_groups": sum(1 for g in problem if len(g["sources"]) > 1),
        "repetitive_episodes": sum(1 for e in episodes if len(e["problem_group_ids"]) > 1),
        "repeated_keys": sum(1 for v in keys.values() if v > 1),
        "flapping_episodes": sum(1 for e in episodes if e["flapping"]),
        # Not an engine label: episodes that ever reached 3 cycles (flap count >= 2), whatever as_of is.
        "flap_count_2_plus": sum(1 for e in episodes if e["flap_count"] >= 2),
        "multi_component_situations": len(cascades),
        # Catalogue-free hint (briefing.py): same condition on another resource, concurrent; "not established".
        "related_hint_groups": sum(1 for r in reports.values() for i in r.briefing.items if i.related_group_ids),
        "probable_symptoms": sum(1 for _, s in sits for c in s["candidates"] if c["role"] == "probable_symptom"),
        "unmapped_problem_groups": sum(1 for g in problem if ref is None or g["country"] not in ref
                                       or not ref[g["country"]].is_mapped(g["resource_id"])),
        "situations_by_recommendation": {k: sum(1 for _, s in sits if s["recommendation"] == k)
                                         for k in ("call_administrator", "monitor", "no_action")},
        "no_action_groups": sum(1 for g in problem if g["recommendation"] == "no_action"),
        "validated_recoveries": sum(1 for e in episodes if e["state"] == "RECOVERY_VALIDATED"),
        "grouping_pairs": {"true": tp, "false": fp, "missed": fn,
                           "precision": round(tp / (tp + fp), 3) if tp + fp else None,
                           "recall": round(tp / (tp + fn), 3) if tp + fn else None},
        "exact_true_groups": exact,
        "safety": {"lost_ids": lost, "doubled_ids": doubled, "cross_country_groups": cross_groups,
                   "cross_country_situations": cross_sits, "critical_alerts": len(crit),
                   "critical_not_call": crit_hidden, "shuffle_identical": f"{stable}/{SHUFFLES}",
                   "demo_path_groups_equal": demo_parity},
    }
    if name.startswith("hand"):
        out["hand_cases"] = hand_cases(truth, dicts, by_id)
        out["repeated_key_list"] = sorted(f"{c} {r} {k}" for (c, r, k), v in keys.items() if v > 1)
    return out


def hand_cases(truth: dict, dicts: dict, by_id: dict) -> dict:
    """Per hand case: the problem groups and situations its alerts fall in."""
    groups = [g for d in dicts.values() for g in d["groups"] if g["kind"] != "recovery"]
    sits = [s for d in dicts.values() for s in d["situations"]]
    out = {}
    for cid, c in truth["cases"].items():
        ids = [i for i in c["alert_ids"] if by_id[i].state is None or by_id[i].state.value != "OK"]
        g = sorted({gr["group_id"] for gr in groups for i in ids if i in gr["alert_ids"]})
        s = sorted({si["situation_key"] for si in sits for i in ids if i in si["snapshot"]["alert_ids"]})
        out[cid] = {"problem_groups": len(g), "situations": len(s), "true_groups": len(c["true_groups"])}
    return out


def render(rows: list[dict]) -> str:
    lines = ["Noise-reduction baseline of today's engine (synthetic test result; no network, no model)", "",
             f"{'dataset':<11}{'level':<9}{'alerts':>7}{'prob':>6}{'grp':>5}{'eps':>5}{'sit':>5}{'a/grp':>7}"
             f"{'a/sit':>7}{'dup':>5}{'xsrc':>5}{'rep':>5}{'rkey':>5}{'flap':>5}{'fc2+':>5}{'casc':>5}{'symp':>5}{'rel':>5}"
             f"{'unmap':>6}{'pairP':>7}{'pairR':>7}  CALL/MON/NO  safety"]
    for r in rows:
        s, gp, rec = r["safety"], r["grouping_pairs"], r["situations_by_recommendation"]
        ok = not (s["lost_ids"] or s["doubled_ids"] or s["cross_country_groups"] or s["cross_country_situations"]
                  or s["critical_not_call"] or s["shuffle_identical"] != f"{SHUFFLES}/{SHUFFLES}"
                  or s["demo_path_groups_equal"] is False)
        lines.append(
            f"{r['dataset']:<11}{r['level']:<9}{r['alerts']:>7}{r['problem_alerts']:>6}{r['problem_groups']:>5}"
            f"{r['episodes']:>5}{r['situations']:>5}{r['alerts_per_group']:>7}{r['alerts_per_situation']:>7}"
            f"{r['duplicates_collapsed']:>5}{r['cross_source_groups']:>5}{r['repetitive_episodes']:>5}"
            f"{r['repeated_keys']:>5}{r['flapping_episodes']:>5}{r['flap_count_2_plus']:>5}{r['multi_component_situations']:>5}"
            f"{r['probable_symptoms']:>5}{r['related_hint_groups']:>5}{r['unmapped_problem_groups']:>6}{gp['precision']!s:>7}{gp['recall']!s:>7}"
            f"  {rec['call_administrator']}/{rec['monitor']}/{rec['no_action']}"
            f"{'':>6}{'PASS' if ok else 'FAIL'} (crit {s['critical_alerts']}, shuffle {s['shuffle_identical']}"
            f"{', demo-path equal' if s['demo_path_groups_equal'] else ''})")
    for r in rows:
        if "hand_cases" in r:
            lines.append("")
            lines.append(f"{r['dataset']} cases at level {r['level']}: case -> problem groups (true) / situations")
            for cid, c in r["hand_cases"].items():
                lines.append(f"  {cid:<13} {c['problem_groups']} ({c['true_groups']}) / {c['situations']}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    names = sorted(p.name for p in DATASETS.iterdir() if p.is_dir())
    rows = [measure(n, lvl) for n in names for lvl in LEVELS]
    print(json.dumps(rows, indent=1) if "--json" in argv else render(rows))
    bad = [r for r in rows if r["safety"]["lost_ids"] or r["safety"]["doubled_ids"]
           or r["safety"]["cross_country_groups"] or r["safety"]["cross_country_situations"]
           or r["safety"]["critical_not_call"] or r["safety"]["shuffle_identical"] != f"{SHUFFLES}/{SHUFFLES}"
           or r["safety"]["demo_path_groups_equal"] is False]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
