"""Correlation and root-cause evaluation harness (development only; Tala, Dev-2).

Over the mobile banking base scenario and every variant, measures:

- leading-candidate correctness against the injected fault declared in
  ``ground_truth.json`` (by construction of each case, not the QA oracle):
  precision@1 (leader is the injected fault) and precision@3 (it is among the
  first three candidates of the main situation);
- pairwise link precision and recall of situation membership against the
  declared true situations (sprint-plan 9.10.3 point 4);
- the unmapped-alert rate (alerts whose resource, after C2 aliases, is not in
  the country catalogue);
- rank stability: the same candidates, ranks, scores and roles under
  ``SHUFFLES`` seeded shuffles of the alert and heartbeat order;
- grouping consistency: every alert in exactly one group, one country per
  group, and the same group IDs under the same shuffles.

Synthetic data only, no network. Run:
``PYTHONPATH=src python tests/eval/harness.py``. Lara builds her own
independent harness; this one is for development.
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path

from cmon.intelligence import analyse
from cmon.mobile_scenario import BASE, load_bundle, variant_spec, variants

HERE = Path(__file__).resolve().parent
SHUFFLES = 5


@dataclass(frozen=True)
class CaseResult:
    case: str
    snapshot: str
    expected: str | None
    leader: str | None
    correct: bool | None  # None when the case is not scored
    rank_stable: bool
    grouping_consistent: bool
    in_top3: bool | None = None
    links: tuple[int, int, int] = (0, 0, 0)  # true positive, false positive, false negative pairs
    alerts: int = 0
    unmapped: int = 0

    @property
    def link_precision(self) -> float | None:
        tp, fp, _ = self.links
        return tp / (tp + fp) if tp + fp else None

    @property
    def link_recall(self) -> float | None:
        tp, _, fn = self.links
        return tp / (tp + fn) if tp + fn else None


def ground_truth() -> dict:
    return json.loads((HERE / "ground_truth.json").read_text(encoding="utf-8"))


def cases() -> list[tuple[str, str]]:
    out = [(BASE, "T1"), (BASE, "T2")]
    for v in variants():
        out.append((v, variant_spec(v).get("evaluate_at") or "T1"))
    return out


def _run(bundle, alerts, beats):
    return analyse(alerts, beats, bundle.reference, bundle.as_of, coverage_start=bundle.coverage_start)


def _main(rep):
    return max(rep.assessments, key=lambda a: (len(a.situation.episode_ids), a.situation.situation_key))


def _ranking(rep):
    return tuple((c.resource_id, c.rank, c.score, c.role) for a in rep.assessments for c in a.situation.candidates)


def _groups_ok(alerts, reports) -> bool:
    seen: list[str] = []
    for country, rep in reports.items():
        for g in rep.groups:
            if any(a.country != country for a in g.alerts):
                return False
            seen += [a.alert_id for a in g.alerts]
    return sorted(seen) == sorted(a.alert_id for a in alerts)


def _clusters(rep) -> dict[str, str]:
    """Alert ID -> predicted cluster: its situation, or its own group when the group is in no situation."""
    sit_of = {gid: a.situation.situation_key for a in rep.assessments for gid in a.situation.group_ids}
    return {x.alert_id: sit_of.get(g.group_id, "group:" + g.group_id) for g in rep.groups for x in g.alerts}


def _truth_clusters(case: str, ids: list[str], truth: dict) -> dict[str, str]:
    m = truth["membership"]
    sets = m.get(case, m[truth["default"]])
    out = {i: "single:" + i for i in ids}
    for name, members in sets.items():
        for i in members:
            if i in out:
                out[i] = name
    return out


def pair_counts(predicted: dict[str, str], actual: dict[str, str]) -> tuple[int, int, int]:
    """Pairwise link counts over the alerts in ``actual``: (true positive, false positive, false negative)."""
    ids = sorted(actual)
    tp = fp = fn = 0
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            p, t = predicted.get(a) == predicted.get(b) is not None, actual[a] == actual[b]
            tp += p and t
            fp += p and not t
            fn += t and not p
    return tp, fp, fn


def evaluate_case(case: str, snapshot: str, truth: dict) -> CaseResult:
    b = load_bundle(snapshot, case)
    country = truth["country"]
    base = _run(b, list(b.alerts), list(b.heartbeats))
    rep = base.get(country)
    cands = [c.resource_id for c in _main(rep).situation.candidates] if rep is not None and rep.assessments else []
    leader = cands[0] if cands else None
    faults = truth["injected_fault"]
    expected = faults[case] if case in faults else faults[truth["default"]]
    stable, consistent = True, _groups_ok(b.alerts, base)
    ref_rank = {c: _ranking(r) for c, r in base.items()}
    ref_ids = {c: sorted(g.group_id for g in r.groups) for c, r in base.items()}
    for seed in range(SHUFFLES):
        rng = random.Random(seed)
        alerts, beats = list(b.alerts), list(b.heartbeats)
        rng.shuffle(alerts)
        rng.shuffle(beats)
        got = _run(b, alerts, beats)
        stable &= {c: _ranking(r) for c, r in got.items()} == ref_rank
        consistent &= _groups_ok(alerts, got) and {c: sorted(g.group_id for g in r.groups)
                                                   for c, r in got.items()} == ref_ids
    ids = sorted(a.alert_id for a in b.alerts if a.country == country)
    links = pair_counts(_clusters(rep), _truth_clusters(case, ids, truth)) if rep is not None else (0, 0, 0)
    cat = b.reference[country].catalogue
    resolved = [x.resource_id for g in rep.groups for x in g.alerts] if rep is not None else []
    unmapped = sum(cat is None or cat.component(r) is None for r in resolved)
    return CaseResult(case, snapshot, expected, leader, None if expected is None else leader == expected,
                      stable, consistent, None if expected is None else expected in cands[:3], links,
                      len(ids), unmapped)


def evaluate() -> list[CaseResult]:
    truth = ground_truth()
    return [evaluate_case(c, s, truth) for c, s in cases()]


def _ratio(n: int, d: int) -> float | None:
    return round(n / d, 3) if d else None


def summary(results: list[CaseResult]) -> dict:
    scored = [r for r in results if r.correct is not None]
    tp, fp, fn = (sum(r.links[i] for r in results) for i in range(3))
    alerts, unmapped = sum(r.alerts for r in results), sum(r.unmapped for r in results)
    return {"cases": len(results), "scored": len(scored), "correct": sum(r.correct for r in scored),
            "in_top3": sum(bool(r.in_top3) for r in scored),
            "precision_at_1": _ratio(sum(r.correct for r in scored), len(scored)),
            "precision_at_3": _ratio(sum(bool(r.in_top3) for r in scored), len(scored)),
            "link_true_positive": tp, "link_false_positive": fp, "link_false_negative": fn,
            "link_precision": _ratio(tp, tp + fp), "link_recall": _ratio(tp, tp + fn),
            "alerts": alerts, "unmapped": unmapped, "unmapped_rate": _ratio(unmapped, alerts),
            "rank_stable": sum(r.rank_stable for r in results),
            "grouping_consistent": sum(r.grouping_consistent for r in results), "shuffles": SHUFFLES}


def render(results: list[CaseResult]) -> str:
    def yn(v):
        return "n/a" if v is None else ("yes" if v else "NO")

    def pct(v):
        return "n/a" if v is None else f"{v:.2f}"

    lines = ["Correlation evaluation (synthetic test result; development harness, not the QA oracle)",
             f"{'case':<15}{'snap':<6}{'expected':<14}{'leader':<14}{'@1':<5}{'@3':<5}{'linkP':<7}{'linkR':<7}"
             f"{'unmapped':<10}{'stable':<8}grouping"]
    for r in results:
        lines.append(f"{r.case:<15}{r.snapshot:<6}{str(r.expected):<14}{str(r.leader):<14}{yn(r.correct):<5}"
                     f"{yn(r.in_top3):<5}{pct(r.link_precision):<7}{pct(r.link_recall):<7}"
                     f"{f'{r.unmapped}/{r.alerts}':<10}{yn(r.rank_stable):<8}{yn(r.grouping_consistent)}")
    s = summary(results)
    lines.append(f"Synthetic test result: precision@1 {pct(s['precision_at_1'])} ({s['correct']} of {s['scored']}); "
                 f"precision@3 {pct(s['precision_at_3'])} ({s['in_top3']} of {s['scored']}); link precision "
                 f"{pct(s['link_precision'])}, link recall {pct(s['link_recall'])} (pairs: "
                 f"{s['link_true_positive']} true, {s['link_false_positive']} false, {s['link_false_negative']} "
                 f"missed); unmapped-alert rate {pct(s['unmapped_rate'])} ({s['unmapped']} of {s['alerts']})")
    lines.append(f"Leading candidate correct: {s['correct']} of {s['scored']} scored cases; rank stable: "
                 f"{s['rank_stable']} of {s['cases']}; grouping consistent: {s['grouping_consistent']} of "
                 f"{s['cases']} ({s['shuffles']} shuffles each)")
    return "\n".join(lines)


def baseline() -> dict:
    return json.loads((HERE / "baseline.json").read_text(encoding="utf-8"))


def gate(s: dict, base: dict) -> list[str]:
    """Roadmap section 1 gate for a ranking change: precision@1 does not fall and the false-link rate
    (1 - link precision) does not rise, against the recorded baseline. Returns the failures (empty = pass)."""
    out = []
    if (s["precision_at_1"] or 0) < base["precision_at_1"]:
        out.append(f"precision@1 fell: {s['precision_at_1']} < {base['precision_at_1']}")
    if (s["link_precision"] or 0) < base["link_precision"]:
        out.append(f"false-link rate rose: link precision {s['link_precision']} < {base['link_precision']}")
    return out


if __name__ == "__main__":
    out = evaluate()
    print(render(out))
    fails = gate(summary(out), baseline())
    print("Gate against baseline.json: " + ("PASS" if not fails else "FAIL: " + "; ".join(fails)))
    sys.exit(1 if fails else 0)
