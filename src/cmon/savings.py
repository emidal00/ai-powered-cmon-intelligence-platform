"""Effort and cost savings estimate (contracts 7.4, WS1 spec section 2). An arithmetic estimate,
labelled DERIVED with method RULE-BASED; never shown as measured. Every assumption is echoed.

alerts_avoided_review = P - review_actions when review actions are supplied, otherwise P - G.
minutes_saved = alerts_avoided_review x minutes_per_alert_review.
cost_saved = minutes_saved / 60 x cost_per_hour, only when a rate is supplied."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

PLACEHOLDER = "assumption — replace with the D10 baseline"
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


def estimate(counts: Mapping[str, int], assumptions: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """``counts``: problem_alerts, problem_groups, optional review_actions. ``assumptions``: optional
    minutes_per_alert_review, cost_per_hour, currency. ValueError on a negative or non-numeric value."""
    given = dict(assumptions or {})
    mins = _num(given.get("minutes_per_alert_review", DEFAULTS["minutes_per_alert_review"]), "minutes_per_alert_review")
    rate = _num(given.get("cost_per_hour"), "cost_per_hour", allow_none=True)
    currency = (str(given.get("currency")).strip()[:8] or None) if given.get("currency") else None
    p, g = int(counts.get("problem_alerts", 0)), int(counts.get("problem_groups", 0))
    ra = counts.get("review_actions")
    avoided = max(0, p - int(ra)) if ra is not None else max(0, p - g)
    minutes = round(avoided * mins, 2)
    a = {"minutes_per_alert_review": mins, "cost_per_hour": rate, "currency": currency,
         "source": "supplied" if "minutes_per_alert_review" in given else PLACEHOLDER,
         "cost_source": ("supplied" if rate is not None else "not supplied")}
    out = {"label": "DERIVED", "method": "RULE-BASED", "kind": "Estimate",
           "formula": ("(P - review actions)" if ra is not None else "(P - G)") + " x minutes per alert review"
                      + (" ; cost = minutes / 60 x cost per hour" if rate is not None else ""),
           "inputs": {"problem_alerts": p, "problem_groups": g, "review_actions": ra},
           "alerts_avoided_review": avoided, "minutes_saved": minutes, "hours_saved": round(minutes / 60, 2),
           "assumptions": a, "tag": "synthetic test result"}
    if rate is not None:
        out["cost_saved"] = round(minutes / 60 * rate, 2)
    return out
