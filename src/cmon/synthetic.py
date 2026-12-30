"""Seeded synthetic CMON alert generator. All data is invented.

Each *incident* is one condition on one resource in one country. The generator
emits 1..``max_duplicates`` alerts per incident, reworded and from different
monitoring sources, all inside the grouping window. Incidents are spaced
further apart than the window, so the true grouping is known and returned
alongside the alerts for testing.

Run as a script to print alerts as JSON::

    python -m cmon.synthetic --incidents 10 --seed 7

``generate_planted_history`` (W5g, sprint-plan 9.10.4) plants recurrence keys at
known rates over N days, so the recurrence outlook (PI-2) can be checked for
accuracy on synthetic data::

    python -m cmon.synthetic --planted-days 14 --seed 7

``generate_noise_dataset`` (noise baseline P2-1) plants one case per noise type
(duplicate with recovery, flapping, repetitive beyond the episode gap, cascade
along an optional topology) with its ground truth, so noise reduction can be
measured at volume and with or without reference data::

    python -m cmon.synthetic --noise-cases 4 --seed 7

The defaults of ``generate_dataset`` and ``generate_planted_history`` are unchanged.
"""

from __future__ import annotations

import argparse
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from cmon.models import Alert, Category, Severity, SourceState, alerts_to_json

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


@dataclass(frozen=True)
class PlantedKey:
    """One recurrence key: one condition on one resource, recurring at ``rate_per_day`` episodes a day."""

    country: str
    resource_id: str
    category: Category
    condition: str
    rate_per_day: float

    @property
    def title(self) -> str:
        # One fixed wording per key, so every episode has the same condition key.
        return CATALOG[self.category][1][self.condition][0]


@dataclass(frozen=True)
class PlantedHistory:
    alerts: list[Alert]
    keys: tuple[PlantedKey, ...]
    # Ground truth: episode start times per key, in time order.
    episodes: dict[PlantedKey, tuple[datetime, ...]]
    start: datetime
    end: datetime

    def recurs_within(self, key: PlantedKey, at: datetime, horizon: timedelta) -> bool:
        """True if a planted episode of ``key`` starts in (at, at + horizon]: the outcome a forecast predicts."""
        return any(at < t <= at + horizon for t in self.episodes[key])


DEFAULT_PLANTED_RATES: tuple[float, ...] = (0.1, 0.25, 0.5, 1.0, 2.0)


def default_planted_keys(country: str = "JO", rates: tuple[float, ...] = DEFAULT_PLANTED_RATES
                         ) -> tuple[PlantedKey, ...]:
    """One key per rate, on distinct invented resources and conditions of one country."""
    pairs = [(c, cond) for c in CATALOG for cond in sorted(CATALOG[c][1])]
    out = []
    for i, rate in enumerate(rates):
        cat, cond = pairs[i % len(pairs)]
        out.append(PlantedKey(country, f"{country.lower()}-{CATALOG[cat][0]}{i + 1:02d}", cat, cond, rate))
    return tuple(out)


def generate_planted_history(
    days: int = 14,
    seed: int = 42,
    keys: tuple[PlantedKey, ...] | None = None,
    start: datetime = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
    max_duplicates: int = 3,
    min_gap: timedelta = timedelta(hours=1),
    recovery_after: tuple[int, int] = (5, 15),
) -> PlantedHistory:
    """Plant each key's episodes as a seeded Poisson process over ``days`` days.

    Gaps between episode starts are exponential with mean ``1 / rate_per_day``;
    a start closer than ``min_gap`` to the previous one is dropped, so episodes
    stay distinct (a slight thinning at high rates). Each episode has
    1..``max_duplicates`` PROBLEM alerts within two minutes from different
    sources, then one OK alert ``recovery_after`` minutes later, so each
    episode recovers before the next. The true episode starts are returned.
    """
    if days < 1 or max_duplicates < 1:
        raise ValueError("days must be >= 1 and max_duplicates >= 1")
    keys = default_planted_keys() if keys is None else tuple(keys)
    if any(k.rate_per_day <= 0 for k in keys):
        raise ValueError("rate_per_day must be positive")
    rng = random.Random(seed)
    end = start + timedelta(days=days)
    alerts: list[Alert] = []
    episodes: dict[PlantedKey, tuple[datetime, ...]] = {}
    serial = 0
    for k in keys:
        starts: list[datetime] = []
        t = start
        while True:
            t += timedelta(days=rng.expovariate(k.rate_per_day))
            if t >= end:
                break
            t = t.replace(microsecond=0)
            if starts and t - starts[-1] < min_gap:
                continue
            starts.append(t)
        episodes[k] = tuple(starts)
        base = rng.choices(list(Severity)[1:], weights=SEVERITY_WEIGHTS[1:])[0]
        for t0 in starts:
            count = rng.randint(1, max_duplicates)
            sources = rng.sample(SOURCES, k=min(count, len(SOURCES)))
            last = t0
            for d in range(count):
                serial += 1
                last = t0 + timedelta(seconds=0 if d == 0 else rng.randint(1, 119))
                alerts.append(Alert(f"PLT-{serial:06d}", last, k.country, k.resource_id, sources[d % len(sources)],
                                    k.category, base, k.title, f"Synthetic planted {k.condition} on {k.resource_id}",
                                    COUNTRIES.get(k.country), SourceState.PROBLEM))
            serial += 1
            ok_at = last + timedelta(minutes=rng.randint(*recovery_after))
            alerts.append(Alert(f"PLT-{serial:06d}", ok_at, k.country, k.resource_id, sources[0], k.category,
                                Severity.INFO, k.title, f"Synthetic planted {k.condition} cleared on {k.resource_id}",
                                COUNTRIES.get(k.country), SourceState.OK))
    alerts.sort(key=lambda a: (a.timestamp, a.alert_id))
    return PlantedHistory(alerts, keys, episodes, start, end)


NOISE_KINDS: tuple[str, ...] = ("duplicate", "flapping", "repetitive", "cascade")
# Cascade chain, provider first: (category, role, condition, dependency type of the next component on it).
_CASCADE = ((Category.STORAGE, "storage_array", "fs_full", None),
            (Category.DATABASE, "database", "conn_pool", "uses_storage"),
            (Category.APPLICATION, "microservice", "response_time", "stores_in"))
_ROLE = {Category.APPLICATION: "microservice", Category.DATABASE: "database", Category.MIDDLEWARE: "message_queue",
         Category.NETWORK: "network_switch", Category.SERVER: "os_host", Category.STORAGE: "storage_array"}


@dataclass(frozen=True)
class NoiseCase:
    """One planted case and its ground truth, declared by construction."""

    case_id: str
    kind: str  # one of NOISE_KINDS
    country: str
    alert_ids: tuple[str, ...]
    problem_groups: tuple[tuple[str, ...], ...]  # true problem groups (alert IDs)
    episodes: int  # true number of episodes
    cycles: int = 0  # flapping: problem runs each followed by a recovery
    last_recovery: datetime | None = None  # flapping: R1.20 counts cycles in [as_of - 60 min, as_of]
    cascade_root: str | None = None  # cascade: the provider where the fault starts
    resources: tuple[str, ...] = ()


@dataclass(frozen=True)
class NoiseDataset:
    alerts: list[Alert]
    cases: tuple[NoiseCase, ...]
    # Every resource with its category and role, and the cascade edges (consumer, provider, type).
    resources: tuple[tuple[str, str, Category, str], ...]  # (country, resource_id, category, role)
    edges: tuple[tuple[str, str, str, str], ...]  # (country, from, to, type)
    end: datetime

    @property
    def expected_groups(self) -> list[tuple[str, ...]]:
        return [g for c in self.cases for g in c.problem_groups]

    def catalogue_document(self, country: str, *, topology: bool = True, keep: "set[str] | None" = None,
                           approval: dict | None = None) -> dict:
        """A ``cmon.catalogue/1`` document for one country: every resource (or those in ``keep``) under one
        synthetic application, with the cascade edges when ``topology`` is true. Synthetic only."""
        approval = approval or {"status": "APPROVED", "submitted_by": "Analyst (synthetic)",
                                "validated_by": "App Owner (synthetic)", "approved_by": "Knowledge Owner (synthetic)",
                                "approved_at": "2026-01-01T00:00:00Z", "change_reason": "Synthetic noise dataset"}
        rows = [r for r in self.resources if r[0] == country and (keep is None or r[1] in keep)]
        ids = {r[1] for r in rows}
        team = f"{country} Operations Team"
        return {
            "schema": "cmon.catalogue/1", "country": country, "version": 1, "approval": approval,
            "data_centers": [{"dc_id": f"{country}-DC1", "name": f"{country} data centre 1 (synthetic)"}],
            "applications": [{"application_id": f"APP-{country}-NOISE", "name": f"Noise application {country} "
                              "(synthetic)", "criticality": "TIER2", "customer_facing": False, "owner_team": team,
                              "oncall_ref": f"oncall-{country.lower()}-ops", "dictionary_id": None,
                              "customer_impact_evidence_fields": []}],
            "business_services": [],
            "components": [{"resource_id": rid, "name": f"{rid} (synthetic)", "category": cat.value, "role": role,
                            "data_center": f"{country}-DC1", "application_ids": [f"APP-{country}-NOISE"],
                            "owner_team": team, "oncall_ref": f"oncall-{country.lower()}-ops", "monitored_by": []}
                           for _, rid, cat, role in rows],
            "dependencies": [{"from": a, "to": b, "type": t} for c, a, b, t in self.edges
                             if topology and c == country and a in ids and b in ids],
        }


def generate_noise_dataset(
    cases_per_kind: int = 2,
    seed: int = 42,
    countries: tuple[str, ...] = ("JO", "IQ"),
    kinds: tuple[str, ...] = NOISE_KINDS,
    start: datetime = datetime(2026, 2, 2, 0, 0, tzinfo=timezone.utc),
    slot: timedelta = timedelta(hours=3),
    max_duplicates: int = 4,
) -> NoiseDataset:
    """Plant ``cases_per_kind`` cases of each noise kind in each country, one case per time slot.

    Every case has its own resources and its own ``slot``, so cases never interact.
    Timings follow today's defaults (grouping window 5 min, episode gap 30 min, flap
    window 60 min, correlation window 10 min):

    * duplicate: 1..``max_duplicates`` reworded PROBLEM alerts from different sources
      within 4 min, then one OK alert 5-15 min later (1 group, 1 episode);
    * flapping: 3-5 cycles of PROBLEM then OK, 5 min apart (one group per run, 1 episode);
    * repetitive: 2-4 single PROBLEM alerts 40-60 min apart (one episode each);
    * cascade: storage, then database 60-120 s later, then application 60-120 s after
      that, MAJOR, along ``uses_storage`` and ``stores_in`` edges (one group each; one
      situation only when the catalogue has the edges).
    """
    unknown = set(kinds) - set(NOISE_KINDS)
    if unknown or cases_per_kind < 0 or max_duplicates < 1 or not countries:
        raise ValueError(f"invalid noise options: kinds {sorted(unknown)}, cases_per_kind {cases_per_kind}, "
                         f"max_duplicates {max_duplicates}, countries {countries}")
    rng = random.Random(seed)
    alerts: list[Alert] = []
    cases: list[NoiseCase] = []
    resources: list[tuple[str, str, Category, str]] = []
    edges: list[tuple[str, str, str, str]] = []
    serial = 0
    n = 0

    def emit(t: datetime, country: str, rid: str, src: str, cat: Category, sev: Severity, title: str,
             state: SourceState) -> str:
        nonlocal serial
        serial += 1
        aid = f"NZ-{serial:06d}"
        alerts.append(Alert(aid, t, country, rid, src, cat, sev, title, f"Synthetic noise case on {rid}",
                            COUNTRIES.get(country), state))
        return aid

    for kind in kinds:
        for country in countries:
            for _ in range(cases_per_kind):
                n += 1
                cid = f"{kind[:3].upper()}-{n:03d}"
                t0 = start + slot * (n - 1)
                cc = country.lower()
                if kind == "cascade":
                    ids, groups, chain, t = [], [], [], t0
                    for i, (cat, role, cond, dep) in enumerate(_CASCADE):
                        rid = f"{cc}-n{n:03d}-{CATALOG[cat][0]}"
                        resources.append((country, rid, cat, role))
                        if dep is not None:
                            edges.append((country, rid, chain[-1], dep))
                        chain.append(rid)
                        if i:
                            t += timedelta(seconds=rng.randint(60, 120))
                        aid = emit(t, country, rid, rng.choice(SOURCES), cat, Severity.MAJOR,
                                   CATALOG[cat][1][cond][0], SourceState.PROBLEM)
                        ids.append(aid)
                        groups.append((aid,))
                    cases.append(NoiseCase(cid, kind, country, tuple(ids), tuple(groups), 3,
                                           cascade_root=chain[0], resources=tuple(chain)))
                    continue
                cat = rng.choice(list(CATALOG))
                prefix, conds = CATALOG[cat]
                cond = rng.choice(sorted(conds))
                rid = f"{cc}-n{n:03d}-{prefix}"
                resources.append((country, rid, cat, _ROLE[cat]))
                sev = rng.choice((Severity.WARNING, Severity.MINOR, Severity.MAJOR))
                title = conds[cond][0]
                if kind == "duplicate":
                    count = rng.randint(1, max_duplicates)
                    srcs = rng.sample(SOURCES, k=min(count, len(SOURCES)))
                    ids, last = [], t0
                    for d in range(count):
                        last = t0 + timedelta(seconds=0 if d == 0 else rng.randint(1, 239))
                        ids.append(emit(last, country, rid, srcs[d % len(srcs)], cat, sev, rng.choice(conds[cond]),
                                        SourceState.PROBLEM))
                    ok = emit(max(a.timestamp for a in alerts if a.alert_id in ids) +
                              timedelta(minutes=rng.randint(5, 15)), country, rid, srcs[0], cat, Severity.INFO,
                              title, SourceState.OK)
                    cases.append(NoiseCase(cid, kind, country, (*ids, ok), (tuple(ids),), 1, resources=(rid,)))
                elif kind == "flapping":
                    k = rng.randint(3, 5)
                    src = rng.choice(SOURCES)
                    ids, groups, last_ok = [], [], t0
                    for c in range(k):
                        p = emit(t0 + timedelta(minutes=10 * c), country, rid, src, cat, sev, title,
                                 SourceState.PROBLEM)
                        last_ok = t0 + timedelta(minutes=10 * c + 5)
                        ok = emit(last_ok, country, rid, src, cat, Severity.INFO, title, SourceState.OK)
                        ids += [p, ok]
                        groups.append((p,))
                    cases.append(NoiseCase(cid, kind, country, tuple(ids), tuple(groups), 1, cycles=k,
                                           last_recovery=last_ok, resources=(rid,)))
                else:  # repetitive
                    k = rng.randint(2, 4)
                    src = rng.choice(SOURCES)
                    ids, t = [], t0
                    for c in range(k):
                        if c:
                            t += timedelta(minutes=rng.randint(40, 60))
                        ids.append(emit(t, country, rid, src, cat, sev, title, SourceState.PROBLEM))
                    cases.append(NoiseCase(cid, kind, country, tuple(ids), tuple((i,) for i in ids), k,
                                           resources=(rid,)))
    alerts.sort(key=lambda a: (a.timestamp, a.alert_id))
    end = max((a.timestamp for a in alerts), default=start)
    return NoiseDataset(alerts, tuple(cases), tuple(resources), tuple(edges), end)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic CMON alerts as JSON.")
    parser.add_argument("--incidents", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-duplicates", type=int, default=4)
    parser.add_argument("--related-ratio", type=float, default=0.0,
                        help="share of incidents that also hit a second resource at the same time")
    parser.add_argument("--planted-days", type=int, default=0,
                        help="instead, plant recurrence keys at known rates over this many days (PI-2 accuracy)")
    parser.add_argument("--noise-cases", type=int, default=0,
                        help="instead, plant this many cases of each noise kind per country (noise baseline)")
    args = parser.parse_args(argv)
    if args.noise_cases:
        print(alerts_to_json(generate_noise_dataset(args.noise_cases, args.seed).alerts))
        return
    if args.planted_days:
        print(alerts_to_json(generate_planted_history(args.planted_days, args.seed).alerts))
        return
    dataset = generate_dataset(args.incidents, args.seed, args.max_duplicates,
                               related_ratio=args.related_ratio)
    print(alerts_to_json(dataset.alerts))


if __name__ == "__main__":
    main()
