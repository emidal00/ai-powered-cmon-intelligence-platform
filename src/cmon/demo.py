"""Runnable demo: ``python -m cmon.demo``.

Five synthetic alerts:

* three alerts for the same condition on Jordan resource ``jo-amm-db01``,
  from three different monitoring sources, within five minutes;
* one alert with identical text and resource ID, but from Iraq;
* one alert with matching text on a second Jordan resource, ``jo-amm-db02``.

Expected: three groups with counts 3, 1 and 1, accounting for all five IDs,
followed by the operator briefing (1 call administrator, 2 monitor).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from cmon.briefing import build_briefing, render_text
from cmon.grouping import AlertGroup, group_alerts
from cmon.models import Alert, Category, Severity

T0 = datetime(2026, 1, 15, 8, 0, tzinfo=timezone.utc)


def demo_alerts() -> list[Alert]:
    def alert(alert_id: str, minutes: float, country: str, resource: str, source: str,
              severity: Severity, title: str) -> Alert:
        return Alert(
            alert_id=alert_id,
            timestamp=T0 + timedelta(minutes=minutes),
            country=country,
            resource_id=resource,
            source=source,
            category=Category.DATABASE,
            severity=severity,
            title=title,
            description="Synthetic demo alert",
        )

    return [
        alert("JO-1001", 0.0, "JO", "jo-amm-db01", "infra-monitor", Severity.MAJOR,
              "Database connection pool exhausted"),
        alert("JO-1002", 1.5, "JO", "jo-amm-db01", "apm-agent", Severity.CRITICAL,
              "DB connection pool exhausted on jo-amm-db01"),
        alert("JO-1003", 3.0, "JO", "jo-amm-db01", "log-analytics", Severity.MAJOR,
              "High: database connection pool full"),
        alert("IQ-2001", 0.5, "IQ", "jo-amm-db01", "infra-monitor", Severity.MAJOR,
              "Database connection pool exhausted"),
        alert("JO-1004", 1.0, "JO", "jo-amm-db02", "infra-monitor", Severity.MAJOR,
              "Database connection pool exhausted"),
    ]


def format_groups(groups: list[AlertGroup], total_alerts: int) -> str:
    lines = [f"CMON demo: {total_alerts} alerts -> {len(groups)} groups", ""]
    for g in groups:
        lines.append(
            f"{g.group_id}  country={g.country}  resource={g.resource_id}  "
            f"category={g.category.value}  count={g.count}"
        )
        lines.append(f"  lead:     {g.lead_alert.alert_id} [{g.max_severity.name}] {g.lead_alert.title}")
        lines.append(f"  window:   {g.first_seen:%Y-%m-%d %H:%M:%S} -> {g.last_seen:%H:%M:%S} UTC")
        lines.append(f"  sources:  {', '.join(g.sources)}")
        lines.append(f"  alerts:   {', '.join(g.alert_ids)}")
        lines.append("")
    accounted = sorted(i for g in groups for i in g.alert_ids)
    lines.append(f"Counts: {[g.count for g in sorted(groups, key=lambda g: -g.count)]}")
    lines.append(f"All alert IDs accounted for ({len(accounted)}/{total_alerts}): {', '.join(accounted)}")
    return "\n".join(lines)


def main() -> None:
    alerts = demo_alerts()
    groups = group_alerts(alerts)
    print(format_groups(groups, len(alerts)))
    print()
    print("=" * 78)
    print()
    print(render_text(build_briefing(groups)))


if __name__ == "__main__":
    main()
