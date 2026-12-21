# ai-powered-cmon-intelligence-platform

AI-powered CMON intelligence platform prototype. CMON is a centralized
technology monitoring platform that brings together operational alerts from
applications, databases, middleware, networks, servers, and storage across
multiple countries.

**First goal:** reduce repeated alerts while preserving the evidence an operator
needs to investigate.

This first delivery is the **ingestion and grouping core**: a typed alert model,
a duplicate-grouping engine with strict country separation, a seeded synthetic
data generator, a runnable demo, and tests. The FastAPI backend, Streamlit
dashboard, and operator briefing come later and will build on this core.

All data in this repository is **synthetic**.

## Install

Requires Python 3.11+. The core uses only the standard library.

```bash
pip install -e ".[test]"
```

## Run the demo

```bash
python -m cmon.demo
```

The demo feeds five alerts into the grouping engine:

| Alert | Country | Resource | Source | Title |
|---|---|---|---|---|
| JO-1001 | JO | jo-amm-db01 | infra-monitor | Database connection pool exhausted |
| JO-1002 | JO | jo-amm-db01 | apm-agent | DB connection pool exhausted on jo-amm-db01 |
| JO-1003 | JO | jo-amm-db01 | log-analytics | High: database connection pool full |
| IQ-2001 | IQ | jo-amm-db01 | infra-monitor | Database connection pool exhausted |
| JO-1004 | JO | jo-amm-db02 | infra-monitor | Database connection pool exhausted |

IQ-2001 deliberately repeats the text *and* the resource ID of the Jordan
alerts, to show that country alone keeps it apart.

Expected and actual output: three groups with counts 3, 1 and 1, accounting for
all five IDs.

```
CMON demo: 5 alerts -> 3 groups

grp-9f42c5782c3cc2d0  country=JO  resource=jo-amm-db01  category=database  count=3
  lead:     JO-1002 [CRITICAL] DB connection pool exhausted on jo-amm-db01
  window:   2026-01-15 08:00:00 -> 08:03:00 UTC
  sources:  apm-agent, infra-monitor, log-analytics
  alerts:   JO-1001, JO-1002, JO-1003

grp-0cc4895e9eca0880  country=IQ  resource=jo-amm-db01  category=database  count=1
  lead:     IQ-2001 [MAJOR] Database connection pool exhausted
  window:   2026-01-15 08:00:30 -> 08:00:30 UTC
  sources:  infra-monitor
  alerts:   IQ-2001

grp-4bbe7337f2841973  country=JO  resource=jo-amm-db02  category=database  count=1
  lead:     JO-1004 [MAJOR] Database connection pool exhausted
  window:   2026-01-15 08:01:00 -> 08:01:00 UTC
  sources:  infra-monitor
  alerts:   JO-1004

Counts: [3, 1, 1]
All alert IDs accounted for (5/5): IQ-2001, JO-1001, JO-1002, JO-1003, JO-1004
```

## Generate synthetic alerts

```bash
python -m cmon.synthetic --incidents 10 --seed 7 > alerts.json
```

Each incident is one condition on one resource in one country. The generator
emits one to four reworded alerts per incident, from different monitoring
sources and within five minutes. It covers JO, IQ, AE and SA and all six
categories, and shuffles the arrival order. The same seed always gives the same
output. From Python, `generate_dataset()` also returns the ground-truth
grouping, which the tests use.

## Use the library

```python
from datetime import timedelta
from cmon import GroupingConfig, group_alerts, load_alerts_json

alerts = load_alerts_json("alerts.json")
groups = group_alerts(alerts, GroupingConfig(window=timedelta(minutes=5)))
for g in groups:
    print(g.country, g.resource_id, g.count, g.lead_alert.title, g.alert_ids)
```

## Alert model

| Field | Type | Notes |
|---|---|---|
| `alert_id` | str | Required, unique within one grouping run |
| `timestamp` | datetime | Must be timezone-aware; stored in UTC |
| `country` | str | ISO-3166 alpha-2, normalised to upper case |
| `resource_id` | str | Affected host, database instance, or service |
| `source` | str | Monitoring source that raised the alert |
| `category` | enum | application, database, middleware, network, server, storage |
| `severity` | enum | info < warning < minor < major < critical |
| `title` | str | Required |
| `description` | str | Optional |
| `location` | str | Optional |

## Grouping rules

1. **Grouping key.** Alerts can share a group only when `country`,
   `resource_id` and `category` are all identical. Alerts from different
   countries are never even compared, so a group can never span countries.
2. **Same condition.** Within a key, an alert joins a group when its title
   describes the same condition as the group's first alert, whichever source
   reported it. Titles are lower-cased, numbers and the resource ID are
   removed, synonyms are unified (`db` → `database`, `utilization` → `usage`,
   `full` → `exhausted`), and severity or threshold words (`high`, `critical`,
   `exceeded`) are dropped. The remaining word sets are compared with Jaccard
   similarity. The default threshold is **0.6**, set by
   `GroupingConfig(similarity_threshold=...)`. Two safeguards keep unrelated
   alerts apart:
   - The resource ID is removed only where it appears as a whole word, so a
     short ID such as `web` does not turn `Webhook` into `hook`.
   - A vague title with no meaningful words left (for example
     `CRITICAL ALERT 95%`) matches only a title that is identical apart from
     letter case, punctuation, spacing and the resource ID. Two different vague
     titles on the same resource stay in separate groups.
3. **Window anchored on the first alert.** An alert joins a group only if it
   arrives within the window measured from the group's first alert
   (inclusive). The default window is **5 minutes**, set by
   `GroupingConfig(window=...)`. Later repeats open a new group, so a steady
   stream of alerts cannot extend one group indefinitely.
4. **No lost evidence.** Every input alert ends up in exactly one group. The
   group keeps the full original alerts and their IDs. Input with a repeated
   `alert_id` is rejected.
5. **Deterministic.** Alerts are processed in `(timestamp, alert_id)` order,
   so arrival order does not matter:
   - The **group ID** is a SHA-256 hash of the grouping key and the sorted
     member IDs.
   - The **lead alert** is the most severe member, then the earliest, then the
     lowest ID.

   Each group also reports `count`, `first_seen`, `last_seen`, `max_severity`
   and `sources`.

**Known limits.** Title matching relies on a small vocabulary of synonyms and
noise words. Wording outside that vocabulary may stay ungrouped (safe: no
evidence is merged away), and an unusual phrasing could rarely merge two
conditions that share most of their words. Grouping runs on a batch of alerts,
not as a live stream.

## Tests

```bash
pytest -v
```

The 60 tests cover:
- model validation
- regression tests for vague titles and short resource IDs
- exact and near-duplicate merging, including different monitoring sources
- separation by category, resource and condition
- country separation, including a randomised check
- the window boundary (5:00 joins, 5:01 does not) and a repeating stream
- configurable window and threshold
- preservation of every alert ID and rejection of duplicate IDs
- identical output under 25 shuffled input orders
- lead-alert and group-ID rules
- generator reproducibility, and recovery of the generator's ground truth
  across 10 seeds
- the demo's 3/1/1 result

## Project agents

`.claude/agents/` defines four project agents: `requirements-analyst`,
`ai-architect`, `cmon-builder` and `qa-tester`. `CLAUDE.md` documents how work
passes between them.

## License

MIT
