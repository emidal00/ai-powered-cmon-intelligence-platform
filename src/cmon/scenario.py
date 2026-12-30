"""A curated synthetic morning shift for the analyst walkthrough and web app.

It extends the five demo alerts with situations an analyst meets on a shift.
All names, hosts and sources are invented.

* JO: the demo's connection-pool incident on jo-amm-db01 (CRITICAL, 3 sources),
  the same condition on jo-amm-db02, and HTTP 5xx errors on an application
  server that uses those databases.
* IQ: the demo's look-alike alert, plus an expiring certificate (INFO).
* AE: a core switch link down (CRITICAL, one source) and slow responses
  reported by two sources (MAJOR, corroborated).
* SA: one noisy source repeating a CPU warning, and a failed backup (MINOR).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from cmon.demo import demo_alerts
from cmon.models import Alert, Category, Severity

SHIFT_START = datetime(2026, 1, 15, 8, 0, tzinfo=timezone.utc)

_EXTRA = [
    # id, minutes, country, resource, category, source, severity, title
    ("JO-1005", 2.0, "JO", "jo-amm-app01", Category.APPLICATION, "apm-agent", Severity.MAJOR,
     "HTTP 5xx error rate high"),
    ("JO-1006", 2.5, "JO", "jo-amm-app01", Category.APPLICATION, "synthetic-probe", Severity.MAJOR,
     "High HTTP 5xx errors"),
    ("IQ-2002", 10.0, "IQ", "iq-bgw-mq01", Category.MIDDLEWARE, "infra-monitor", Severity.INFO,
     "TLS certificate expiring"),
    ("AE-3001", 4.0, "AE", "ae-dxb-sw01", Category.NETWORK, "snmp-poller", Severity.CRITICAL,
     "Interface link down"),
    ("AE-3002", 6.0, "AE", "ae-dxb-app03", Category.APPLICATION, "apm-agent", Severity.MAJOR,
     "Response time high"),
    ("AE-3003", 7.0, "AE", "ae-dxb-app03", Category.APPLICATION, "synthetic-probe", Severity.MAJOR,
     "Slow response time"),
    ("SA-4001", 1.0, "SA", "sa-ruh-srv02", Category.SERVER, "infra-monitor", Severity.WARNING,
     "High CPU usage"),
    ("SA-4002", 2.0, "SA", "sa-ruh-srv02", Category.SERVER, "infra-monitor", Severity.WARNING,
     "CPU utilization above 92%"),
    ("SA-4003", 3.0, "SA", "sa-ruh-srv02", Category.SERVER, "infra-monitor", Severity.WARNING,
     "CPU utilization above 94%"),
    ("SA-4004", 4.0, "SA", "sa-ruh-srv02", Category.SERVER, "infra-monitor", Severity.WARNING,
     "High CPU usage"),
    ("SA-4005", 12.0, "SA", "sa-ruh-stor01", Category.STORAGE, "log-analytics", Severity.MINOR,
     "Backup job failed"),
]


def shift_alerts() -> list[Alert]:
    """The five demo alerts plus eleven more: 16 alerts across JO, IQ, AE and SA."""
    extra = [
        Alert(alert_id=i, timestamp=SHIFT_START + timedelta(minutes=m), country=c, resource_id=r,
              source=src, category=cat, severity=sev, title=title,
              description="Synthetic shift alert")
        for i, m, c, r, cat, src, sev, title in _EXTRA
    ]
    return demo_alerts() + extra
