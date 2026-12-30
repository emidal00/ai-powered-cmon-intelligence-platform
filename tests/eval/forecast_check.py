"""PI-2 recurrence outlook check on planted history (development only; Tala, Dev-2).

Plants recurrence keys at known rates (``cmon.synthetic.generate_planted_history``),
then at every ``step`` after the first ``min_history`` asks the outlook for each key
and compares it with whether a planted episode really started within the horizon.
Prints the Brier score of the outlook and of the ``naive_recent`` baseline, and the
calibration in 5 probability bins. Synthetic test result only; Lara's independent
gate (sprint-plan 9.10.7) decides whether analysts may see the outlook (SDN-11).

Run: ``PYTHONPATH=src python tests/eval/forecast_check.py``.
"""

from __future__ import annotations

import sys
from datetime import timedelta

from cmon.intelligence import analyse
from cmon.synthetic import generate_planted_history

BINS = (0.0, 0.2, 0.4, 0.6, 0.8)


def cases(seeds=range(20), days=28, step=timedelta(hours=12), min_history=timedelta(days=8),
          horizon=timedelta(hours=24)) -> list[tuple[float, float, bool]]:
    """(outlook probability, naive_recent as 0/1, observed recurrence) per key and forecast time."""
    rows = []
    for seed in seeds:
        h = generate_planted_history(days, seed)
        country = h.keys[0].country
        by_rid = {k.resource_id: k for k in h.keys}
        t = h.start + min_history
        while t + horizon <= h.end:
            alerts = [a for a in h.alerts if a.timestamp <= t]
            rep = analyse(alerts, [], None, {country: t}, coverage_start={country: h.start})[country]
            done = set()
            for a in rep.assessments:
                for o in a.forecast["recurrence_outlook"]:
                    k = by_rid[o["resource_id"]]
                    if k in done or o["status"] != "forecast":
                        continue
                    done.add(k)
                    rows.append((o["probability"], 1.0 if o["naive_recent"] else 0.0,
                                 h.recurs_within(k, t, horizon)))
            t += step
    return rows


def brier(pairs) -> float | None:
    pairs = list(pairs)
    return round(sum((p - y) ** 2 for p, y in pairs) / len(pairs), 3) if pairs else None


def calibration(rows) -> list[tuple[float, int, float, float]]:
    """(bin start, cases, mean probability, observed rate) for each non-empty 0.2-wide bin."""
    out = []
    for lo in BINS:
        sel = [(p, y) for p, _, y in rows if lo <= p < lo + 0.2 or (lo == BINS[-1] and p == 1.0)]
        if sel:
            out.append((lo, len(sel), round(sum(p for p, _ in sel) / len(sel), 2),
                        round(sum(y for _, y in sel) / len(sel), 2)))
    return out


def render(rows) -> str:
    lines = ["PI-2 outlook on planted history (synthetic test result; development check, not Lara's gate)",
             f"Cases: {len(rows)}; Brier outlook {brier((p, y) for p, _, y in rows)}, "
             f"naive_recent {brier((q, y) for _, q, y in rows)}"]
    for lo, n, mp, obs in calibration(rows):
        lines.append(f"  bin {lo:.1f}-{lo + 0.2:.1f}: {n} cases, mean probability {mp:.2f}, observed {obs:.2f}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(render(cases()))
    sys.exit(0)
