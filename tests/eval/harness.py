"""Correlation and root-cause evaluation harness (development only; Tala, Dev-2).

Over the mobile banking base scenario and every variant, measures:

- leading-candidate correctness against the injected fault declared in
  ``ground_truth.json`` (by construction of each case, not the QA oracle);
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


def evaluate_case(case: str, snapshot: str, truth: dict) -> CaseResult:
    b = load_bundle(snapshot, case)
    country = truth["country"]
    base = _run(b, list(b.alerts), list(b.heartbeats))
    leader = _main(base[country]).situation.candidates[0].resource_id if country in base and \
        _main(base[country]).situation.candidates else None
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
    return CaseResult(case, snapshot, expected, leader, None if expected is None else leader == expected,
                      stable, consistent)


def evaluate() -> list[CaseResult]:
    truth = ground_truth()
    return [evaluate_case(c, s, truth) for c, s in cases()]


def summary(results: list[CaseResult]) -> dict:
    scored = [r for r in results if r.correct is not None]
    return {"cases": len(results), "scored": len(scored), "correct": sum(r.correct for r in scored),
            "rank_stable": sum(r.rank_stable for r in results),
            "grouping_consistent": sum(r.grouping_consistent for r in results), "shuffles": SHUFFLES}


def render(results: list[CaseResult]) -> str:
    lines = ["Correlation evaluation (synthetic test result; development harness, not the QA oracle)",
             f"{'case':<13}{'snap':<6}{'expected':<14}{'leader':<14}{'correct':<9}{'stable':<8}grouping"]
    for r in results:
        corr = "n/a" if r.correct is None else ("yes" if r.correct else "NO")
        lines.append(f"{r.case:<13}{r.snapshot:<6}{str(r.expected):<14}{str(r.leader):<14}{corr:<9}"
                     f"{'yes' if r.rank_stable else 'NO':<8}{'yes' if r.grouping_consistent else 'NO'}")
    s = summary(results)
    lines.append(f"Leading candidate correct: {s['correct']} of {s['scored']} scored cases; rank stable: "
                 f"{s['rank_stable']} of {s['cases']}; grouping consistent: {s['grouping_consistent']} of "
                 f"{s['cases']} ({s['shuffles']} shuffles each)")
    return "\n".join(lines)


if __name__ == "__main__":
    out = evaluate()
    print(render(out))
    sys.exit(0)
