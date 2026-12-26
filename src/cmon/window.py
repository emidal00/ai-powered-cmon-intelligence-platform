"""Configurable analysis window (Owner direction 2026-12-24: analysis from day one, no history prerequisite).

Standard library only. A window is a closed UTC interval ``[start, end]`` that always ends at an explicit
``as_of``. Presets (15m, 30m, 1h, 2h, 24h) count back from ``as_of``; a custom window gives ``from`` and
``to`` (ISO 8601 with an offset, compared in UTC), and its ``to`` becomes the analysis ``as_of``.

Alerts are filtered by timestamp **before** ``analyse()``; out-of-window alerts are excluded and counted.
Nothing else changes: with no window, every output stays byte-identical.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping

PRESETS: dict[str, timedelta] = {"15m": timedelta(minutes=15), "30m": timedelta(minutes=30),
                                 "1h": timedelta(hours=1), "2h": timedelta(hours=2), "24h": timedelta(hours=24)}


# Scenario registry (contracts 3.6, "Default by mode"): each bundled dataset declares its mode; it is never
# guessed. operational: new routes default to the last 2 h before as_of; uploaded: the full dataset.
OPERATIONAL, UPLOADED = "operational", "uploaded"
OPERATIONAL_DEFAULT = "2h"
SCENARIO_MODES: dict[tuple[str, str], str] = {
    ("shift", "-"): UPLOADED, ("demo", "-"): UPLOADED, ("synthetic", "-"): UPLOADED,
    ("upload", "-"): UPLOADED, ("feed", "-"): OPERATIONAL,  # --alerts files: --mode uploaded / operational (O5)
    ("mobile", "base"): OPERATIONAL,
    ("mobile", "V-IMPACT-HI"): UPLOADED, ("mobile", "V-IMPACT-LO"): UPLOADED,  # the customer-impact scenario
    **{("mobile", v): OPERATIONAL for v in ("V-ALIAS", "V-ALIAS-NOFILE", "V-CAT", "V-DB", "V-NEGATION", "V-NET",
                                           "V-NOCONFLICT", "V-OWNER", "V-RECUR", "V-SD3", "V-SILENT",
                                           "V-UNHEALTHY")},
}


def scenario_mode(dataset: str, variant: str | None = None) -> str:
    """The declared mode; KeyError for a dataset that has not declared one (never guessed)."""
    return SCENARIO_MODES[(dataset, variant or "base") if dataset == "mobile" else (dataset, "-")]


def default_query(mode: str) -> dict[str, str]:
    """The window a new route applies when none is given: {} means the full dataset."""
    return {"window": OPERATIONAL_DEFAULT} if mode == OPERATIONAL else {}


class WindowError(ValueError):
    """A window parameter is invalid; the message says which and why (the API answers 400)."""


@dataclass(frozen=True)
class AnalysisWindow:
    start: datetime
    end: datetime  # the analysis as_of
    preset: str | None = None  # None for a custom window

    def contains(self, t: datetime) -> bool:
        return self.start <= t <= self.end

    def to_dict(self, total: int | None = None, kept: int | None = None) -> dict[str, Any]:
        d: dict[str, Any] = {"preset": self.preset, "from": _iso(self.start), "to": _iso(self.end),
                             "as_of": _iso(self.end), "kind": "preset" if self.preset else "custom"}
        if total is not None and kept is not None:
            d.update(alerts_total=total, alerts_in_window=kept, alerts_excluded=total - kept,
                     excluded_outside_window=total - kept)
        d["note"] = f"analysis window starts at {_iso(self.start)}; earlier events are not included"
        return d


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_time(name: str, text: str) -> datetime:
    try:
        t = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        raise WindowError(f"{name}: not an ISO 8601 date and time: {text!r}") from None
    if t.tzinfo is None:
        raise WindowError(f"{name}: needs a UTC offset (for example 2026-03-10T09:00:00Z)")
    return t.astimezone(timezone.utc)


def parse_time(name: str, text: str) -> datetime:
    """Public form of the ISO 8601 (with offset) parser used for window parameters; WindowError if bad."""
    return _parse_time(name, text)


def wants_window(query: Mapping[str, str]) -> bool:
    return any(k in query for k in ("window", "from", "to"))


def parse_window(query: Mapping[str, str], as_of: datetime) -> AnalysisWindow:
    """``window=<preset>`` (optionally with ``as_of=``), or ``from=`` and ``to=``. ``as_of`` is the
    data's own as_of unless the query names one."""
    if "as_of" in query:
        as_of = _parse_time("as_of", query["as_of"])
    as_of = as_of.astimezone(timezone.utc)
    if "window" in query:
        if "from" in query or "to" in query:
            raise WindowError("give either window=<preset> or from= and to=, not both")
        preset = query["window"].strip().lower()
        if preset not in PRESETS:
            raise WindowError(f"window: unknown preset {query['window']!r}; use one of {', '.join(PRESETS)}")
        return AnalysisWindow(as_of - PRESETS[preset], as_of, preset)
    if "from" not in query or "to" not in query:
        raise WindowError("a custom window needs both from= and to=")
    start, end = _parse_time("from", query["from"]), _parse_time("to", query["to"])
    if start >= end:
        raise WindowError("from must be earlier than to")
    return AnalysisWindow(start, end, None)


def apply_window(alerts: Iterable[Any], window: AnalysisWindow) -> tuple[list[Any], int]:
    """The alerts inside the window, and how many were excluded."""
    alerts = list(alerts)
    kept = [a for a in alerts if window.contains(a.timestamp)]
    return kept, len(alerts) - len(kept)


def outside_window_recoveries(groups: Iterable[Any], excluded: Iterable[Any], window: AnalysisWindow) -> list[dict]:
    """S2-10: recovery groups in the window with no problem group in the window, where a problem alert on
    the same resource was excluded because it is before ``from``. They read "problem outside window" and
    are never a confirmed recovery (the lifecycle only validates a recovery linked to an in-window episode)."""
    from cmon.grouping import group_alerts  # the engine's own problem/recovery classification
    groups = list(groups)
    # O3: only resources with an unlinked in-window recovery can produce a row, and grouping is per
    # (country, resource, category), so group just their early alerts (same rows, cost not tied to history).
    wanted = {(g.country, g.resource_id) for g in groups if g.is_recovery and g.linked_group_id is None}
    if not wanted:
        return []
    early = [a for a in excluded if a.timestamp < window.start and (a.country, a.resource_id) in wanted]
    before = {(g.country, g.resource_id) for g in group_alerts(early) if not g.is_recovery} if early else set()
    out = []
    for g in groups:
        if g.is_recovery and g.linked_group_id is None and (g.country, g.resource_id) in before:
            out.append({"group_id": g.group_id, "resource_id": g.resource_id,
                        "alert_ids": sorted(a.alert_id for a in g.alerts), "confirmed": False,
                        "text": f"Recovery on {g.resource_id}: problem outside window; not a confirmed recovery",
                        "label": "OBSERVED", "method": "RULE-BASED"})
    return sorted(out, key=lambda r: r["group_id"])



def apply(alerts: Iterable[Any], heartbeats: Iterable[Any], window: AnalysisWindow | Mapping[str, str] | None,
          as_of: datetime) -> tuple[list[Any], list[Any], dict[str, Any] | None]:
    """Contracts 7.3 window filter: ``(alerts, heartbeats, echo)``. ``window`` is an AnalysisWindow or a
    query mapping (``window`` or ``from``/``to``, optional ``as_of``) resolved against ``as_of``. With no
    window the inputs are returned unchanged and the echo is None (today's behaviour)."""
    alerts, heartbeats = list(alerts), list(heartbeats)
    if window is None or (not isinstance(window, AnalysisWindow) and not wants_window(window)):
        return alerts, heartbeats, None
    win = window if isinstance(window, AnalysisWindow) else parse_window(window, as_of)
    kept, _ = apply_window(alerts, win)
    beats = [h for h in heartbeats if win.contains(h.timestamp)]
    return kept, beats, win.to_dict(len(alerts), len(kept))
