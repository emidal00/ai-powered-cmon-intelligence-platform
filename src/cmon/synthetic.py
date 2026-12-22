"""Seeded synthetic CMON alert generator. All data is invented.

Each *incident* is one condition on one resource in one country. The generator
emits 1..``max_duplicates`` alerts per incident, reworded and from different
monitoring sources, all inside the grouping window. Incidents are spaced
further apart than the window, so the true grouping is known and returned
alongside the alerts for testing.

Run as a script to print alerts as JSON::

    python -m cmon.synthetic --incidents 10 --seed 7
"""

from __future__ import annotations

import argparse
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from cmon.models import Alert, Category, Severity, alerts_to_json

COUNTRIES: dict[str, str] = {"JO": "Amman", "IQ": "Baghdad", "AE": "Dubai", "SA": "Riyadh"}

SOURCES: tuple[str, ...] = ("infra-monitor", "apm-agent", "log-analytics", "synthetic-probe", "snmp-poller")

# Per category: resource name pattern, then conditions with title variants that
# different monitoring sources might use for the same thing.
CATALOG: dict[Category, tuple[str, dict[str, tuple[str, ...]]]] = {
    Category.APPLICATION: ("app", {
        "http_5xx": ("HTTP 5xx error rate high", "High HTTP 5xx errors", "HTTP 5xx error rate exceeded threshold"),
        "response_time": ("Response time high", "Slow response time", "Response time above 2000 ms"),
    }),
    Category.DATABASE: ("db", {
        "conn_pool": ("Database connection pool exhausted", "DB connection pool exhausted", "DB conn pool full"),
        "replication_lag": ("Replication lag high", "Replica lagging behind", "DB replication lag above 300 s"),
    }),
    Category.MIDDLEWARE: ("mq", {
        "queue_backlog": ("Queue backlog high", "Queue depth exceeded threshold", "High queue depth"),
        "cert_expiry": ("TLS certificate expiring", "Certificate expires in 7 days", "SSL cert expiring"),
    }),
    Category.NETWORK: ("sw", {
        "link_down": ("Interface link down", "Port link down", "Link down detected"),
        "packet_loss": ("Packet loss high", "High packet loss", "Packet loss above 5 percent"),
    }),
    Category.SERVER: ("srv", {
        "cpu": ("High CPU usage", "CPU utilization above 95%", "Processor usage critical"),
        "memory": ("Memory usage high", "High RAM utilization", "Memory utilisation above 90%"),
    }),
    Category.STORAGE: ("stor", {
        "fs_full": ("Filesystem usage high", "Disk usage above 90%", "Volume usage critical"),
        "backup": ("Backup job down", "Backup job failed", "Backup job failure"),
    }),
}


# Realistic mix of incident severities: INFO, WARNING, MINOR, MAJOR, CRITICAL.
SEVERITY_WEIGHTS: tuple[int, ...] = (15, 30, 25, 20, 10)


def _vary(base: Severity, rng: random.Random) -> Severity:
    """Same severity 80% of the time, otherwise one level up or down."""
    roll = rng.random()
    if roll < 0.8:
        return base
    step = 1 if roll < 0.9 else -1
    return Severity(min(max(int(base) + step, int(Severity.INFO)), int(Severity.CRITICAL)))


@dataclass(frozen=True)
class SyntheticDataset:
    alerts: list[Alert]
    # Ground truth: one tuple of alert IDs per incident.
    expected_groups: list[tuple[str, ...]]


def generate_dataset(
    incidents: int = 20,
    seed: int = 42,
    max_duplicates: int = 4,
    window: timedelta = timedelta(minutes=5),
    start: datetime = datetime(2026, 1, 15, 8, 0, tzinfo=timezone.utc),
    related_ratio: float = 0.0,
) -> SyntheticDataset:
    """Generate a reproducible dataset with known duplicate groups.

    ``related_ratio`` is the share of incidents that get a *sibling*: the same
    condition on another resource in the same country and category, starting
    within a minute. Siblings are separate groups in the ground truth, but the
    briefing should flag them to each other.
    """
    if incidents < 0 or max_duplicates < 1:
        raise ValueError("incidents must be >= 0 and max_duplicates >= 1")
    if not 0.0 <= related_ratio <= 1.0:
        raise ValueError("related_ratio must be between 0 and 1")
    rng = random.Random(seed)
    countries = sorted(COUNTRIES)
    categories = list(CATALOG)
    alerts: list[Alert] = []
    expected: list[tuple[str, ...]] = []
    spacing = window * 2
    max_offset = int(window.total_seconds()) - 1
    serial = 0

    for i in range(incidents):
        # Cycle countries first so every dataset of 3+ incidents spans 3+ countries.
        country = countries[i % len(countries)]
        category = rng.choice(categories)
        prefix, conditions = CATALOG[category]
        condition = rng.choice(sorted(conditions))
        variants = conditions[condition]
        number = rng.randint(1, 3)
        incident_start = start + spacing * i
        targets = [(number, incident_start)]
        if related_ratio and rng.random() < related_ratio:
            sibling = rng.choice([n for n in (1, 2, 3) if n != number])
            targets.append((sibling, incident_start + timedelta(seconds=rng.randint(0, 60))))

        for res_number, t0 in targets:
            resource_id = f"{country.lower()}-{prefix}{res_number:02d}"
            count = rng.randint(1, max_duplicates)
            # Duplicates of one condition mostly share a severity; sources may differ by one level.
            base = rng.choices(list(Severity), weights=SEVERITY_WEIGHTS)[0]
            sources = rng.sample(SOURCES, k=min(count, len(SOURCES)))

            ids: list[str] = []
            for d in range(count):
                serial += 1
                alert_id = f"ALR-{serial:06d}"
                offset = 0 if d == 0 else rng.randint(1, max_offset)
                alerts.append(
                    Alert(
                        alert_id=alert_id,
                        timestamp=t0 + timedelta(seconds=offset),
                        country=country,
                        resource_id=resource_id,
                        source=sources[d % len(sources)],
                        category=category,
                        severity=_vary(base, rng),
                        title=rng.choice(variants),
                        description=f"Synthetic {condition} alert on {resource_id}",
                        location=COUNTRIES[country],
                    )
                )
                ids.append(alert_id)
            expected.append(tuple(ids))

    rng.shuffle(alerts)  # arrival order is not timestamp order
    return SyntheticDataset(alerts=alerts, expected_groups=expected)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic CMON alerts as JSON.")
    parser.add_argument("--incidents", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-duplicates", type=int, default=4)
    parser.add_argument("--related-ratio", type=float, default=0.0,
                        help="share of incidents that also hit a second resource at the same time")
    args = parser.parse_args(argv)
    dataset = generate_dataset(args.incidents, args.seed, args.max_duplicates,
                               related_ratio=args.related_ratio)
    print(alerts_to_json(dataset.alerts))


if __name__ == "__main__":
    main()
