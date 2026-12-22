"""Measurement instrument for one country (interface I-14; R6.1-R6.4, BA-33 MEA-1 to MEA-6).

This sprint delivers the instrument, not a benefit figure (MEA-5): the metrics
are computed from one country's report and its ledger entries, every figure is
tagged with its environment ("synthetic test result" for synthetic data), and
a baseline-capture template is provided for decision D10.

Refusals (MEA-6, R6.2, R6.3, R10.7):
- a report whose environment differs from the one requested;
- ledger entries from another country (no cross-country figures);
- "verified hours saved" without a recorded baseline for the same team,
  country and environment, and always for synthetic results.

Pure, deterministic, standard library only. No network.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Iterable, Mapping

from cmon.briefing import Recommendation
from cmon.ledger import LedgerEntry

if TYPE_CHECKING:
    from cmon.intelligence import CountryReport

SYNTHETIC_TAG = "synthetic test result"
NOT_AVAILABLE = "not available: needs approved feedback (deferred)"
ENVIRONMENTS = ("synthetic", "pilot", "production")


class MetricsError(ValueError):
    """A metrics request the measurement rules refuse."""


def environment_tag(environment: str) -> str:
    if environment not in ENVIRONMENTS:
        raise MetricsError(f"unknown environment {environment!r}; use one of {', '.join(ENVIRONMENTS)}")
    return SYNTHETIC_TAG if environment == "synthetic" else f"{environment} result"


@dataclass(frozen=True)
class Metric:
    name: str
    value: Any          # int, float, dict, or the NOT_AVAILABLE text
    unit: str
    definition: str
    mea: str            # which BA-33 item it serves
    tag: str

    @property
    def available(self) -> bool:
        return self.value != NOT_AVAILABLE

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "value": self.value, "unit": self.unit, "definition": self.definition,
                "mea": self.mea, "tag": self.tag}


@dataclass(frozen=True)
class MetricsReport:
    country: str
    environment: str
    tag: str
    metrics: tuple[Metric, ...]

    def get(self, name: str) -> Metric:
        for m in self.metrics:
            if m.name == name:
                return m
        raise KeyError(name)

    def to_dict(self) -> dict[str, Any]:
        return {"country": self.country, "environment": self.environment, "tag": self.tag,
                "metrics": [m.to_dict() for m in self.metrics]}

    def render_text(self) -> str:
        lines = [f"CMON METRICS {self.country} ({self.tag}; per country, no cross-country totals)"]
        for m in self.metrics:
            v = m.value
            if isinstance(v, dict):
                v = ", ".join(f"{k}={x}" for k, x in v.items()) or "none"
            lines.append(f"  {m.name}: {v}{' ' + m.unit if m.unit and m.available else ''} [{m.mea}] ({m.tag})")
        lines.append("No figure above is a saving: savings need a baseline captured under D10.")
        return "\n".join(lines)


def _minutes(a: datetime, b: datetime) -> float:
    return round((b - a).total_seconds() / 60, 2)


def _summary(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "mean": None, "median": None}
    return {"n": len(values), "mean": round(statistics.fmean(values), 2),
            "median": round(statistics.median(values), 2)}


def compute_metrics(report: "CountryReport", ledger_entries: Iterable[LedgerEntry],
                    environment: str = "synthetic") -> MetricsReport:
    tag = environment_tag(environment)
    report_env = getattr(report, "environment", None)
    if report_env != environment:
        raise MetricsError(f"refused: the report is from the {report_env!r} environment, not {environment!r}; "
                           "environments are never combined")
    country = report.country
    entries = list(ledger_entries)
    foreign = sorted({e.country for e in entries if e.country != country})
    if foreign:
        raise MetricsError(f"refused: ledger entries from {', '.join(foreign)} given for {country}; "
                           "metrics are per country")

    groups = list(report.groups)
    problem_groups = [g for g in groups if not g.is_recovery]
    problem_alerts = sum(len(g.problem_alerts) for g in problem_groups)
    recovery_alerts = sum(len(g.recovery_alerts) for g in groups)
    recs = {i.group.group_id: i.recommendation for i in report.briefing.items}
    call_groups = sum(1 for g in problem_groups if recs.get(g.group_id) is Recommendation.CALL_ADMINISTRATOR)
    assessments = list(getattr(report, "assessments", ()))
    call_situations = sum(1 for a in assessments
                          if Recommendation(getattr(a, "recommendation", "no_action")) is Recommendation.CALL_ADMINISTRATOR)

    alert_time = {a.alert_id: a.timestamp for g in groups for a in g.alerts}
    by_record: dict[str, list[LedgerEntry]] = {}
    for e in sorted(entries, key=lambda e: e.seq):
        by_record.setdefault(e.incident_id, []).append(e)

    first_look, handling, decision = [], [], []
    individual = alerts_individual = group_reviews = calls = returned = approved = 0
    calls_per_situation: dict[str, int] = {}
    for rid, es in sorted(by_record.items()):
        opened = next((e for e in es if e.action == "opened"), None)
        if opened is None:
            continue
        t_open = datetime.fromisoformat(opened.at)
        firsts = [alert_time[a] for a in opened.payload.get("alert_ids", ()) if a in alert_time]
        if firsts:
            first_look.append(_minutes(min(firsts), t_open))
        subs = [e for e in es if e.action == "submitted"]
        if subs:
            handling.append(_minutes(t_open, datetime.fromisoformat(subs[0].at)))
        situation = next((e.payload["situation_key"] for e in es if e.action == "correlation_accepted"), None)
        last_sub = None
        for e in es:
            if e.action == "submitted":
                last_sub = e
            elif e.action == "approved" and last_sub is not None:
                decision.append(_minutes(datetime.fromisoformat(last_sub.at), datetime.fromisoformat(e.at)))
                approved += 1
            elif e.action == "returned":
                returned += 1
            elif e.action == "reviewed" and e.payload.get("reviewed"):
                individual += 1
                alerts_individual += len(e.payload["alert_ids"])
            elif e.action == "group_reviewed":
                group_reviews += 1
            elif e.action == "administrator_called":
                calls += 1
                key = situation or f"record {rid}"
                calls_per_situation[key] = calls_per_situation.get(key, 0) + 1

    def m(name, value, unit, definition, mea):
        return Metric(name, value, unit, definition, mea, tag)

    decisions = returned + approved
    metrics = (
        m("total_alerts", sum(len(g.alerts) for g in groups), "alerts",
          "every input alert of this country", "R6.1"),
        m("problem_alerts", problem_alerts, "alerts", "PROBLEM and UNCLASSIFIED alerts", "R6.1"),
        m("recovery_alerts", recovery_alerts, "alerts", "RECOVERY alerts", "R6.1"),
        m("problem_groups", len(problem_groups), "groups", "groups of problem alerts", "R6.1"),
        m("duplicate_problem_alerts", problem_alerts - len(problem_groups), "alerts",
          "problem alerts minus problem groups", "R6.1"),
        m("call_recommendations_per_group", call_groups, "groups", "problem groups recommended CALL", "MEA-4"),
        m("call_recommendations_per_situation", call_situations, "situations", "situations recommended CALL",
          "MEA-4"),
        m("individual_review_actions", individual, "actions", "reviewed entries marking alerts reviewed", "R6.1"),
        m("alerts_reviewed_individually", alerts_individual, "alerts", "alert IDs in those entries", "R6.1"),
        m("group_review_actions", group_reviews, "actions", "group_reviewed entries", "R6.1"),
        m("time_to_first_look", _summary(first_look), "min", "first alert of the record -> opened", "MEA-2"),
        m("handling_time", _summary(handling), "min", "opened -> first submitted", "MEA-2"),
        m("decision_time", _summary(decision), "min", "submitted -> approved", "MEA-2"),
        m("administrator_called", calls, "calls", "administrator_called entries", "MEA-1"),
        m("calls_per_situation", dict(sorted(calls_per_situation.items())), "calls",
          "administrator_called entries per situation of the record", "MEA-4"),
        m("return_rate_at_approval", round(returned / decisions, 4) if decisions else None, "share",
          "returned / (returned + approved)", "MEA-3"),
        m("unnecessary_interventions", NOT_AVAILABLE, "", "calls later judged unnecessary (D9)", "MEA-1"),
        m("confirmed_false_positives", NOT_AVAILABLE, "", "alerts confirmed false positive", "R6.1"),
        m("candidate_precision", NOT_AVAILABLE, "", "confirmed cause among the candidates / ranked first", "MEA-3"),
        m("unknown_later_knowable", NOT_AVAILABLE, "", "briefings whose UNKNOWN was later found knowable",
          "MEA-3"),
    )
    return MetricsReport(country, environment, tag, metrics)


BASELINE_FIELDS = ("team", "country", "environment", "period_start", "period_end", "method",
                   "records_sampled", "mean_handling_minutes", "mean_decision_minutes",
                   "administrator_calls", "captured_by", "approved_by")


def baseline_template() -> dict[str, Any]:
    """Baseline-capture template for decision D10 (to be filled in a pilot, never with synthetic data)."""
    return {
        "decision": "D10 baseline study",
        "fields": {
            "team": "operations team measured (synthetic placeholder until the pilot)",
            "country": "one pilot country code",
            "environment": "pilot",
            "period_start": "UTC date, before CMON is used by the team",
            "period_end": "UTC date (4 weeks after period_start by default)",
            "method": "existing ticket timestamps plus a sampled time study",
            "records_sampled": "number of incidents measured",
            "mean_handling_minutes": "opened -> submitted equivalent, from tickets",
            "mean_decision_minutes": "submitted -> approved equivalent, from tickets",
            "administrator_calls": "calls placed in the period",
            "captured_by": "name of the person who captured the baseline",
            "approved_by": "a different person who approved it",
        },
        "rules": [
            "Same team, country and environment as the measurement it is compared with.",
            "Captured before CMON is used by that team.",
            "Synthetic results are never compared with a baseline.",
        ],
    }


def verified_hours_saved(metrics: MetricsReport, baseline: Mapping[str, Any] | None, team: str) -> float:
    """Hours saved against a recorded baseline. Refused (MEA-6, R6.3) without a baseline for the
    same team, country and environment, and always for synthetic results."""
    if metrics.environment == "synthetic":
        raise MetricsError("refused: synthetic test results are never reported as hours saved")
    if not baseline:
        raise MetricsError("refused: verified hours saved needs a recorded baseline (D10) for this team, "
                           "country and environment")
    missing = [f for f in BASELINE_FIELDS if f not in baseline]
    if missing:
        raise MetricsError(f"refused: the baseline is incomplete ({', '.join(missing)})")
    for field, want in (("team", team), ("country", metrics.country), ("environment", metrics.environment)):
        if baseline[field] != want:
            raise MetricsError(f"refused: the baseline {field} is {baseline[field]!r}, not {want!r}")
    handling = metrics.get("handling_time").value
    if not handling["n"]:
        raise MetricsError("refused: no handled records to compare")
    per_record = float(baseline["mean_handling_minutes"]) - handling["mean"]
    return round(per_record * handling["n"] / 60, 2)
