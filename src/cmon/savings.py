"""Effort and cost savings estimate (contracts 7.4, WS1 spec section 2). An arithmetic estimate,
labelled DERIVED with method RULE-BASED; never shown as measured. Every assumption is echoed.

alerts_avoided_review = P - review_actions when review actions are supplied, otherwise P - G.
minutes_saved = alerts_avoided_review x minutes_per_alert_review.
cost_saved = minutes_saved / 60 x cost_per_hour, only when a rate is supplied AND the minutes per alert review
are supplied (measured, D10). With the placeholder minutes no cost is computed (S-1: no cost before the D10
baseline); ``cost_note`` says what is needed instead.

B-1 (Adam, adopted): duplicates that are not noise candidates (DUPLICATE findings with noise_candidate false,
i.e. inside an active CALL or protected situation) are incident evidence, so they are subtracted from
alerts_avoided_review and reported as "N duplicates inside active incidents not counted"."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

PLACEHOLDER = "assumption — replace with the D10 baseline"
COST_NEEDS_MINUTES = "Cost: enter the measured triage minutes (D10) first"
# S-2 (Abd): only duplicate collapsing (P - G) is counted; storm and flapping consolidation are not, so the
# figure is a floor. Wording only: the arithmetic is unchanged.
FLOOR = "Estimated floor: duplicates only; storm and flapping consolidation not yet counted"
DEFAULTS = {"minutes_per_alert_review": 3.0, "cost_per_hour": None, "currency": None}


def _num(v: Any, name: str, allow_none: bool = False) -> float | None:
    if v is None or v == "":
        if allow_none:
            return None
        raise ValueError(f"{name} is required")
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number") from None
    if x < 0 or x != x or x in (float("inf"),):
        raise ValueError(f"{name} must be a finite number of 0 or more")
    return x


def excluded_duplicates(findings: Any, problem_sizes: Mapping[str, int]) -> dict[str, int]:
    """Duplicates inside active incidents: for each DUPLICATE finding with ``noise_candidate`` false, the
    collapsed problem alerts of its groups (problem alerts in the group - 1). ``problem_sizes`` maps
    group_id -> problem alert count; a finding without group ids falls back to its ``value``."""
    n_f = n_d = 0
    for f in findings or ():
        if f.get("type") != "DUPLICATE" or f.get("noise_candidate") is not False:
            continue
        n_f += 1
        gids = (f.get("scope") or {}).get("group_ids") or []
        n_d += sum(max(0, int(problem_sizes.get(g, 1)) - 1) for g in gids) if gids else max(0, int(f.get("value") or 0))
    return {"excluded_duplicates": n_d, "excluded_findings": n_f}


def excluded_text(n: int) -> str:
    return f"{n} duplicate{'' if n == 1 else 's'} inside active incidents not counted"


def estimate(counts: Mapping[str, int], assumptions: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """``counts``: problem_alerts, problem_groups, optional review_actions, optional excluded_duplicates and
    excluded_findings (B-1, see ``excluded_duplicates``). ``assumptions``: optional
    minutes_per_alert_review, cost_per_hour, currency. ValueError on a negative or non-numeric value."""
    given = dict(assumptions or {})
    mins = _num(given.get("minutes_per_alert_review", DEFAULTS["minutes_per_alert_review"]), "minutes_per_alert_review")
    rate = _num(given.get("cost_per_hour"), "cost_per_hour", allow_none=True)
    currency = (str(given.get("currency")).strip()[:8] or None) if given.get("currency") else None
    p, g = int(counts.get("problem_alerts", 0)), int(counts.get("problem_groups", 0))
    ra = counts.get("review_actions")
    ex = int(_num(counts.get("excluded_duplicates", 0), "excluded_duplicates"))
    exf = int(_num(counts.get("excluded_findings", 0), "excluded_findings"))
    avoided = max(0, (p - int(ra) if ra is not None else p - g) - ex)
    minutes = round(avoided * mins, 2)
    measured = "minutes_per_alert_review" in given  # S-1: cost only on supplied minutes, never on the placeholder
    costed = rate is not None and measured
    a = {"minutes_per_alert_review": mins, "cost_per_hour": rate, "currency": currency,
         "source": "supplied" if measured else PLACEHOLDER,
         "cost_source": ("supplied" if costed else "withheld: minutes per alert review are the placeholder"
                         if rate is not None else "not supplied")}
    out = {"label": "DERIVED", "method": "RULE-BASED", "kind": "Estimate",
           "formula": ("(P - review actions" if ra is not None else "(P - G") + (" - duplicates inside active incidents)" if ex else ")")
                      + " x minutes per alert review"
                      + (" ; cost = minutes / 60 x cost per hour" if costed else ""),
           "inputs": {"problem_alerts": p, "problem_groups": g, "review_actions": ra},
           "excluded": {"duplicates": ex, "findings": exf, "text": excluded_text(ex),
                        "reason": "B-1: duplicates inside an active CALL or protected situation are incident evidence, not noise"},
           "scope": FLOOR,
           "alerts_avoided_review": avoided, "minutes_saved": minutes, "hours_saved": round(minutes / 60, 2),
           "assumptions": a, "tag": "synthetic test result"}
    if costed:
        out["cost_saved"] = round(minutes / 60 * rate, 2)
    elif rate is not None:
        out["cost_note"] = COST_NEEDS_MINUTES
    return out
