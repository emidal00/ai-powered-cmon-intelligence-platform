# Demonstration scenario: synthetic mobile banking (XA / XB)

Package v2.1. This is the **single** demonstration scenario the Developers
build. It reconciles the BA's operator scenario
([reviews/mobile-banking-scenario-requirements.md](reviews/mobile-banking-scenario-requirements.md),
29 alerts, XA/XB, snapshots T1/T2, variants and rules H-1 to H-10) with the
Architect's computable rules. The Architect's earlier JO 24-alert scenario is
**withdrawn**.

This page is **input only**. The expected results are in the QA-only oracle
([qa-oracle/mobile-banking-oracle.md](qa-oracle/mobile-banking-oracle.md)),
which Developers must not read or encode.

`XA` and `XB` are ISO user-assigned codes, not real countries. All hosts,
applications, teams and sources are invented. The date is 2026-03-10, times UTC.

## 1. Differences from the BA scenario, and why

| Item | BA scenario | This scenario | Reason |
|---|---|---|---|
| Alerts | 29 | **identical 29** (IDs, times, titles, states, severities) | — |
| Catalogue | applications, components, edges, support teams | same, plus `monitored_by`, `oncall_ref`, dictionary links and the impact threshold | Needed by the generic rules (M2, M3, contacts) |
| `mb-svc-auth` monitoring | not stated | `monitored_by: []` (unmonitored on purpose) | Exercises M2 (unmonitored dependency) |
| Reporting application | no dictionary stated | `DICT-XA-RPT` with one condition | Gives one genuinely eligible tier-A group, so group review can be demonstrated |
| Heartbeats | "last report" per source | explicit generation rule (section 4) per (source, resource) | Liveness is per source and resource |
| Edge type names | `routes-via`, `calls`, `stores-in`, `runs-on` | the same, in `snake_case` | Schema enum |
| Policies | POL-GLOBAL, POL-XA-MB, POL-XA-MB-5XX | the same, as a policy file | Policies are separate versioned reference data (BA-06) |

## 2. Reference data (files under `src/cmon/reference_data/`)

Freeze rule (QA-D-32): the reference files and their SHA-256 hashes are
committed and recorded in this document's PR **before** implementation of the
ranking starts. Changing them afterwards needs Architect and QA agreement,
recorded in the response file.

### 2.1 `XA/catalogue.json`, version 1 (`XA-CAT-1`)

| Application | ID | Criticality | Customer-facing | Dictionary | Impact fields |
|---|---|---|---|---|---|
| Mobile Banking (synthetic) | APP-XA-MB | TIER1 | yes | DICT-XA-MB | `business_txn_failure_rate`, threshold 5 (percent), comparison `gt` |
| Reporting (synthetic) | APP-XA-RPT | TIER3 | no | DICT-XA-RPT | none |
| Backup (synthetic) | APP-XA-BKP | TIER3 | no | none | none |

| Component | Category | Role | Application | Owner team (synthetic) | oncall_ref | monitored_by |
|---|---|---|---|---|---|---|
| mb-app-mobile | application | other (end-user entry point) | APP-XA-MB | XA Mobile App Support | oncall-xa-mobile-app | apm-agent |
| mb-gw-01 | middleware | api_gateway | APP-XA-MB | XA Integration Team | oncall-xa-integration | gw-mon |
| mb-svc-auth | application | microservice | APP-XA-MB | XA Mobile Services Team | oncall-xa-mobile-svc | *(none)* |
| mb-svc-accounts | application | microservice | APP-XA-MB | *(null, missing on purpose)* | *(null)* | svc-mon |
| mb-svc-payments | application | microservice | APP-XA-MB | XA Mobile Services Team | oncall-xa-mobile-svc | svc-mon |
| mb-db-01 | database | database | APP-XA-MB | XA Database Team | oncall-xa-database | db-mon |
| mb-dbhost-01 | server | os_host | APP-XA-MB | XA Unix Team | oncall-xa-unix | os-agent |
| mb-stor-01 | storage | storage_array | APP-XA-MB | XA Storage Team | oncall-xa-storage | stor-mon, array-health |
| mb-net-sw01 | network | network_switch | APP-XA-MB | XA Network Team | oncall-xa-network | net-mon |
| rp-batch-07 | server | batch_host | APP-XA-RPT | XA Reporting Team | oncall-xa-reporting | os-agent |
| bk-stor-02 | storage | storage_array | APP-XA-BKP | XA Storage Team | oncall-xa-storage | stor-mon |

`xa-lab-srv99` is deliberately **not** in the catalogue.

Edges (A → B means A depends on B):
```
mb-app-mobile   → mb-gw-01        routes_via
mb-gw-01        → mb-svc-auth     calls
mb-gw-01        → mb-svc-accounts calls
mb-gw-01        → mb-svc-payments calls
mb-svc-accounts → mb-db-01        stores_in
mb-svc-payments → mb-db-01        stores_in
mb-db-01        → mb-dbhost-01    runs_on
mb-dbhost-01    → mb-stor-01      stores_in
mb-dbhost-01    → mb-net-sw01     routes_via
```

### 2.2 `XB/catalogue.json`, version 1 (`XB-CAT-1`)
One application, APP-XB-CS "Card Services (synthetic)": TIER2, not
customer-facing, no dictionary, no impact fields. One component: `mb-db-01`,
database role, owner "XB Database Team", `oncall-xb-database`, monitored_by
`db-mon`. There are no edges. `mb-stor-01` is deliberately **not** in the XB
catalogue.

### 2.3 Dictionaries
Neither dictionary overrides any BASE synonym or noise word.

**`XA/dictionaries/DICT-XA-MB.json` v1.** Recovery phrases: `normal`,
`back to normal`, `recovered` (the same as BASE). Problem phrases: BASE. The
condition patterns use canonical tokens after BASE synonyms:

| condition_id | Class | match_tokens | categories |
|---|---|---|---|
| storage_read_latency | latency | `[["read","latency"]]` | storage |
| disk_io_wait | resource_saturation | `[["filesystem","wait"]]` (BASE maps disk → filesystem) | server |
| slow_query | latency | `[["latency","query"]]` (BASE maps slow → latency) | database |
| db_conn_pool_exhausted | resource_exhaustion | `[["connection","pool"]]` | database |
| downstream_timeout | error_rate | `[["downstream","timeout"]]` | application |
| http_5xx | error_rate | `[["http","xx"]]` | — |
| interface_errors | connectivity | `[["link","error"]]` (BASE maps interface, port → link) | network |
| response_time | latency | `[["response","time"]]` | — |

**`XA/dictionaries/DICT-XA-RPT.json` v1.** One condition:
`filesystem_usage`, class capacity, `[["filesystem","usage"]]`, category
server.

### 2.4 `XA/sources.json` and `XB/sources.json` (source registry, new)

| Country | Source | expected_reporting_interval | stateless |
|---|---|---|---|
| XA | stor-mon, os-agent, db-mon, gw-mon | 1 min | false |
| XA | array-health, apm-agent, net-mon | 5 min | false |
| XA | svc-mon | 10 min | false |
| XB | db-mon, stor-mon | 1 min | false |

### 2.5 Policies (`GLOBAL/policies.json`, `XA/policies.json`)

| Policy | Version | Scope | Quiet period | Confirmation |
|---|---|---|---|---|
| POL-GLOBAL | 1 | global (contains no country data) | 15 min | required when episode max severity ≥ CRITICAL; generic health checks do not count |
| POL-XA-MB | 1 | application APP-XA-MB | 15 min | inherit |
| POL-XA-MB-5XX | 1 | application APP-XA-MB, condition http_5xx | 10 min | inherit |

## 3. Alerts (29), `scenarios/mobile_banking/alerts.json`

These are identical to the BA scenario, section 3. A blank `state` means the
alert has no state field.

| ID | Time | Country | Source | Resource | Category | Severity | State | Title |
|---|---|---|---|---|---|---|---|---|
| MB-001 | 09:00:00 | XA | stor-mon | mb-stor-01 | storage | MAJOR | PROBLEM | Volume read latency high vol-mb-07 |
| MB-002 | 09:01:00 | XA | stor-mon | mb-stor-01 | storage | MAJOR | PROBLEM | Volume read latency high vol-mb-07 |
| MB-003 | 09:01:30 | XA | os-agent | mb-dbhost-01 | server | MAJOR | PROBLEM | Disk I/O wait high |
| MB-004 | 09:02:00 | XA | db-mon | mb-db-01 | database | MAJOR | PROBLEM | Slow query count high |
| MB-017 | 09:02:10 | XA | os-agent | rp-batch-07 | server | WARNING | PROBLEM | Filesystem /data usage 85% |
| MB-005 | 09:02:30 | XA | os-agent | mb-dbhost-01 | server | MAJOR | PROBLEM | Disk I/O wait high |
| MB-006 | 09:03:00 | XA | array-health | mb-stor-01 | storage | INFO | OK | Array health |
| MB-007 | 09:03:30 | XA | db-mon | mb-db-01 | database | MAJOR | PROBLEM | Slow query count high |
| MB-008 | 09:04:00 | XA | svc-mon | mb-svc-accounts | application | MAJOR | | Downstream call timeout rate high |
| MB-009 | 09:04:00 | XA | db-mon | mb-db-01 | database | CRITICAL | PROBLEM | Connection pool exhausted |
| MB-010 | 09:04:30 | XA | svc-mon | mb-svc-payments | application | MAJOR | | Downstream call timeout rate high |
| MB-011 | 09:05:00 | XA | gw-mon | mb-gw-01 | middleware | MAJOR | PROBLEM | HTTP 5xx rate high |
| MB-018 | 09:05:10 | XA | os-agent | xa-lab-srv99 | server | MINOR | PROBLEM | NTP offset high |
| MB-012 | 09:05:30 | XA | net-mon | mb-net-sw01 | network | WARNING | | Interface error count high port 12 |
| MB-013 | 09:06:00 | XA | gw-mon | mb-gw-01 | middleware | MAJOR | PROBLEM | HTTP 5xx rate high |
| MB-014 | 09:06:00 | XA | apm-agent | mb-app-mobile | application | MAJOR | | Login transaction response time high |
| MB-019 | 09:06:40 | XA | stor-mon | bk-stor-02 | storage | INFO | PROBLEM | Backup job duration exceeded |
| MB-015 | 09:07:00 | XA | gw-mon | mb-gw-01 | middleware | MAJOR | PROBLEM | HTTP 5xx rate high |
| MB-016 | 09:08:00 | XA | net-mon | mb-net-sw01 | network | WARNING | | Interface error count high port 12 |
| MB-020 | 09:20:00 | XA | stor-mon | mb-stor-01 | storage | INFO | OK | Volume read latency high vol-mb-07 |
| MB-021 | 09:21:00 | XA | os-agent | mb-dbhost-01 | server | INFO | OK | Disk I/O wait high |
| MB-022 | 09:22:00 | XA | db-mon | mb-db-01 | database | INFO | OK | Slow query count high |
| MB-023 | 09:22:30 | XA | db-mon | mb-db-01 | database | INFO | OK | Connection pool exhausted |
| MB-026 | 09:23:00 | XA | net-mon | mb-net-sw01 | network | WARNING | | Interface error count high port 12 |
| MB-024 | 09:24:00 | XA | gw-mon | mb-gw-01 | middleware | INFO | OK | HTTP 5xx rate high |
| MB-025 | 09:25:00 | XA | apm-agent | mb-app-mobile | application | INFO | | Login transaction response time back to normal |
| MB-101 | 09:02:00 | XB | db-mon | mb-db-01 | database | MAJOR | PROBLEM | Slow query count high |
| MB-102 | 09:03:00 | XB | stor-mon | mb-stor-01 | storage | MAJOR | PROBLEM | Volume read latency high vol-mb-07 |
| MB-103 | 09:21:30 | XB | db-mon | mb-db-01 | database | INFO | OK | Slow query count high |

## 4. Heartbeats, `scenarios/mobile_banking/heartbeats.json`

The file is generated by a small, deterministic script that is committed next
to it. The generic code does not compute heartbeats.

For each (country, source, resource) pair below, there is one heartbeat at
`last_report`, `last_report − interval`, `last_report − 2 × interval`, and so
on, down to and including the first time ≥ 08:50:00. `healthy` is null.

| Country | Source | Resources | Interval | last_report |
|---|---|---|---|---|
| XA | stor-mon | mb-stor-01, bk-stor-02 | 1 min | 09:45:00 |
| XA | array-health | mb-stor-01 | 5 min | 09:45:00 |
| XA | os-agent | mb-dbhost-01, rp-batch-07, xa-lab-srv99 | 1 min | 09:45:00 |
| XA | db-mon | mb-db-01 | 1 min | 09:45:00 |
| XA | gw-mon | mb-gw-01 | 1 min | 09:45:00 |
| XA | apm-agent | mb-app-mobile | 5 min | 09:45:00 |
| XA | net-mon | mb-net-sw01 | 5 min | 09:45:00 |
| XA | svc-mon | mb-svc-accounts, mb-svc-payments | 10 min | **09:05:00** (then silent) |
| XB | db-mon | mb-db-01 | 1 min | 09:45:00 |
| XB | stor-mon | mb-stor-01 | 1 min | 09:45:00 |

## 5. Snapshots

| Snapshot | Input | `as_of` (per country) |
|---|---|---|
| T1 | Alerts with time ≤ 09:08:30 (MB-001 to MB-019, MB-101, MB-102); all heartbeats (later ones are ignored) | XA 09:08:30, XB 09:08:30 |
| T2 | All 29 alerts; all heartbeats | XA 09:45:00, XB 09:45:00 |

Command: `python -m cmon.mobile_demo --snapshot T1|T2 --country XA|XB [--variant NAME] [--json]`.
The web app: `python -m cmon.web --dataset mobile --snapshot T2 --country XA`.
Export: `--export FILE --country XA`. A country is mandatory (SEG-2).

## 6. Variants (inputs only)

| Variant | Change from the base |
|---|---|
| V-NET | Add MBN-1, MBN-2 and MBN-3 (net-mon, mb-net-sw01, network, MAJOR, no state, "Interface error count high port 12") at 08:59:00, 09:00:00 and 09:01:00. Remove MB-001, MB-002, MB-003, MB-005, MB-020 and MB-021. Add MBN-4 (os-agent, mb-dbhost-01, server, MAJOR, PROBLEM, "Packet retransmission rate high") at 09:01:30. Evaluate at T1. |
| V-DB | Keep only MB-004, MB-007, MB-008, MB-009, MB-010, MB-011, MB-013, MB-014, MB-015 and XB. Retime them: MB-009 09:00:00; MB-004 09:00:30; MB-007 09:01:00; MB-008 and MB-010 09:02:00; MB-011 09:03:00; MB-014 09:04:00; MB-013 09:04:00; MB-015 09:05:00. Evaluate at T1. |
| V-CAT | Base alerts with catalogue `XA-CAT-2`, which equals XA-CAT-1 without the edge `mb-dbhost-01 → mb-stor-01`. Evaluate at T1. |
| V-NOCONFLICT | Remove MB-006 |
| V-SILENT | stor-mon `last_report` is 09:21:00 on both XA resources. Evaluate at T2. |
| V-RECUR | Add MBR-1 (stor-mon, mb-stor-01, storage, MAJOR, PROBLEM, "Volume read latency high vol-mb-07") at 09:30:00. Evaluate at T2. |
| V-IMPACT-HI / V-IMPACT-LO | MB-014 carries the attribute `business_txn_failure_rate` = `12`, or `0.5` |
| V-UNHEALTHY (new) | Add an XA heartbeat stor-mon on mb-stor-01 at 09:30:00 with `healthy: false`. Evaluate at T2. |
| V-NEGATION (new) | Add MBX-1 (db-mon, mb-db-01, database, CRITICAL, no state, "Connection pool not back to normal") at 09:30:00. Evaluate at T2. |
| V-RENAME, V-SHUFFLE (5 seeds), V-IDS, V-SHIFT (+14 h 30 min), V-SWAP (XA ↔ XB) | As BA rules H-4 to H-8 |

QA may hold back further variants without disclosing them in advance
(QA-D-32).

## 7. No-hardcoding rules

BA rules H-1 to H-9 apply unchanged. **H-10 is modified**: removing MB-006
must remove exactly the C10 item (the "array-health reported OK during the
latency episode" conflict) from mb-stor-01's conflicting evidence, and change
nothing else in the ranking. It does not make the list "none found", because
the generic rules C1, C2, C4, C7 and C12 still produce conflicts from other data.
This is recorded in the response file as a modification of the BA's rule.

The R8.6 check (QA-D-20) is: no scenario resource ID, alert ID, team,
application ID or title appears in any `src/cmon/**/*.py` file. Score literals
and role literals next to a resource ID are also forbidden. Only
`src/cmon/scenarios/` and `src/cmon/reference_data/` data files may contain
them.
