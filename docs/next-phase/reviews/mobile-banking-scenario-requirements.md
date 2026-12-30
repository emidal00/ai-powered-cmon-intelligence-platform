# Requirements: synthetic mobile banking intelligence demonstration

| | |
|---|---|
| Author | Abd, Business Analyst (independent role; not coordinated with Architect or QA) |
| Date | 2026-12-22 |
| For | ai-architect (design), Developers (fixtures and implementation), qa-tester (verification) |
| Sponsor basis | "Required Intelligence Demonstration", points 1-9; "Do not hardcode the expected root cause into the demonstration." |
| Data | **Synthetic only.** Countries `XA` and `XB` are ISO user-assigned codes, not real countries. All hosts, applications, teams and sources are invented. |

Related review findings are in [ba-review.md](ba-review.md). Criterion prefixes such as REC, COR,
RCA, EXP, MIS and SEG refer to the criteria proposed there.

---

## 1. Operator need

At 09:00 on a synthetic shift, ABNET operators in country XA receive about 20 alerts in 8 minutes
from seven monitoring sources. The sources cover a mobile banking application's storage, database
host, database, microservices, API gateway, network and end-user monitoring. Unrelated noise
arrives at the same time, and a second country, XB, raises alerts with the same host names.

Today the operator sees one CALL line (the database) and ten MONITOR lines. The operator cannot tell:
- which alerts are one problem;
- which component is most likely at fault and which only suffer from it;
- what evidence argues against that view;
- whether to call, and whom;
- what is still unknown;
- later, whether things have really recovered.

The demonstration must show CMON answering these questions **from generic data**: the alerts, the
country-scoped application catalogue and dependency graph, dictionaries, recovery policies and
source reporting status. The expected answer must not be written into the code.

---

## 2. Reference data (fixtures, part of the demonstration input)

These are inputs the software reads. They contain **no statement of the cause**.

### 2.1 Catalogue XA, version `XA-CAT-1`

| Application | ID | Criticality | Customer-facing |
|---|---|---|---|
| Mobile Banking (synthetic) | APP-XA-MB | TIER1 | yes |
| Reporting (synthetic) | APP-XA-RPT | TIER3 | no |
| Backup (synthetic) | APP-XA-BKP | TIER3 | no |

| Component (XA) | Category | Role | Application | Support team (synthetic) |
|---|---|---|---|---|
| mb-app-mobile | application | end-user entry point | APP-XA-MB | XA Mobile App Support |
| mb-gw-01 | middleware | API gateway | APP-XA-MB | XA Integration Team |
| mb-svc-auth | application | microservice | APP-XA-MB | XA Mobile Services Team |
| mb-svc-accounts | application | microservice | APP-XA-MB | *(missing on purpose)* |
| mb-svc-payments | application | microservice | APP-XA-MB | XA Mobile Services Team |
| mb-db-01 | database | database | APP-XA-MB | XA Database Team |
| mb-dbhost-01 | server | OS host of mb-db-01 | APP-XA-MB | XA Unix Team |
| mb-stor-01 | storage | storage array volume | APP-XA-MB | XA Storage Team |
| mb-net-sw01 | network | switch | APP-XA-MB | XA Network Team |
| rp-batch-07 | server | batch host | APP-XA-RPT | XA Reporting Team |
| bk-stor-02 | storage | backup storage | APP-XA-BKP | XA Storage Team |

`xa-lab-srv99` is deliberately **not** in the catalogue.

Dependency edges in XA, written "A → B (type)", meaning A depends on B:

```
mb-app-mobile   → mb-gw-01        (routes-via)
mb-gw-01        → mb-svc-auth     (calls)
mb-gw-01        → mb-svc-accounts (calls)
mb-gw-01        → mb-svc-payments (calls)
mb-svc-accounts → mb-db-01        (stores-in)
mb-svc-payments → mb-db-01        (stores-in)
mb-db-01        → mb-dbhost-01    (runs-on)
mb-dbhost-01    → mb-stor-01      (stores-in)
mb-dbhost-01    → mb-net-sw01     (routes-via)
```

`rp-batch-07` and `bk-stor-02` have no edges to or from Mobile Banking components. Note that
`mb-stor-01` and `mb-net-sw01` hold the **same position** in the graph: both are direct dependencies
of `mb-dbhost-01`. The graph alone cannot separate them.

### 2.2 Catalogue XB, version `XB-CAT-1`

| Component (XB) | Category | Application | Criticality |
|---|---|---|---|
| mb-db-01 | database | Card Services (synthetic), APP-XB-CS | TIER2 |

`mb-stor-01` is deliberately **not** in the XB catalogue. XB has no dependency edges.

### 2.3 Recovery policies

| Policy | Scope | Quiet period | Other rules |
|---|---|---|---|
| POL-GLOBAL v1 | default, all countries | 15 min | Explicit recovery event required. Each source that reported the problem must report (alert or heartbeat) within 2× its expected interval during the quiet period. CRITICAL episodes need recovery from a second source. |
| POL-XA-MB v1 | application APP-XA-MB | 15 min | inherits POL-GLOBAL |
| POL-XA-MB-5XX v1 | APP-XA-MB, condition "HTTP 5xx rate high" | 10 min | inherits POL-XA-MB |

### 2.4 Source reporting status (heartbeats)

| Country | Source | Expected interval | Last report |
|---|---|---|---|
| XA | stor-mon, os-agent, db-mon, gw-mon | 1 min | 09:45:00 |
| XA | array-health, apm-agent, net-mon | 5 min | 09:45:00 |
| XA | svc-mon | 10 min | **09:05:00 (silent afterwards)** |
| XB | db-mon, stor-mon | 1 min | 09:45:00 |

### 2.5 Dictionaries and impact fields

- Dictionary `DICT-XA-MB v1` has recovery phrases "back to normal", "normal" and "recovered". The global dictionary has the same phrases.
- The configured customer-impact field for APP-XA-MB is `business_txn_failure_rate`, with a threshold of 5 %. No alert in the base scenario carries it.

Dependencies on the design: alerts need an optional `state` field and optional extra evidence
fields. The catalogue needs component support teams, a `runs-on` edge type, source heartbeats and
recovery policies. None of these exists in `models.py` today.

---

## 3. Alert timeline (input)

Date 2026-03-10, times in UTC. `state` blank means the source sends no state field. Alert IDs
deliberately do not encode country or cause.

### 3.1 Country XA

| ID | Time | Source | Resource | Category | Severity | State | Title |
|---|---|---|---|---|---|---|---|
| MB-001 | 09:00:00 | stor-mon | mb-stor-01 | storage | MAJOR | PROBLEM | Volume read latency high vol-mb-07 |
| MB-002 | 09:01:00 | stor-mon | mb-stor-01 | storage | MAJOR | PROBLEM | Volume read latency high vol-mb-07 |
| MB-003 | 09:01:30 | os-agent | mb-dbhost-01 | server | MAJOR | PROBLEM | Disk I/O wait high |
| MB-004 | 09:02:00 | db-mon | mb-db-01 | database | MAJOR | PROBLEM | Slow query count high |
| MB-017 | 09:02:10 | os-agent | rp-batch-07 | server | WARNING | PROBLEM | Filesystem /data usage 85% |
| MB-005 | 09:02:30 | os-agent | mb-dbhost-01 | server | MAJOR | PROBLEM | Disk I/O wait high |
| MB-006 | 09:03:00 | array-health | mb-stor-01 | storage | INFO | OK | Array health |
| MB-007 | 09:03:30 | db-mon | mb-db-01 | database | MAJOR | PROBLEM | Slow query count high |
| MB-008 | 09:04:00 | svc-mon | mb-svc-accounts | application | MAJOR | | Downstream call timeout rate high |
| MB-009 | 09:04:00 | db-mon | mb-db-01 | database | CRITICAL | PROBLEM | Connection pool exhausted |
| MB-010 | 09:04:30 | svc-mon | mb-svc-payments | application | MAJOR | | Downstream call timeout rate high |
| MB-011 | 09:05:00 | gw-mon | mb-gw-01 | middleware | MAJOR | PROBLEM | HTTP 5xx rate high |
| MB-018 | 09:05:10 | os-agent | xa-lab-srv99 | server | MINOR | PROBLEM | NTP offset high |
| MB-012 | 09:05:30 | net-mon | mb-net-sw01 | network | WARNING | | Interface error count high port 12 |
| MB-013 | 09:06:00 | gw-mon | mb-gw-01 | middleware | MAJOR | PROBLEM | HTTP 5xx rate high |
| MB-014 | 09:06:00 | apm-agent | mb-app-mobile | application | MAJOR | | Login transaction response time high |
| MB-019 | 09:06:40 | stor-mon | bk-stor-02 | storage | INFO | PROBLEM | Backup job duration exceeded |
| MB-015 | 09:07:00 | gw-mon | mb-gw-01 | middleware | MAJOR | PROBLEM | HTTP 5xx rate high |
| MB-016 | 09:08:00 | net-mon | mb-net-sw01 | network | WARNING | | Interface error count high port 12 |
| MB-020 | 09:20:00 | stor-mon | mb-stor-01 | storage | INFO | OK | Volume read latency high vol-mb-07 |
| MB-021 | 09:21:00 | os-agent | mb-dbhost-01 | server | INFO | OK | Disk I/O wait high |
| MB-022 | 09:22:00 | db-mon | mb-db-01 | database | INFO | OK | Slow query count high |
| MB-023 | 09:22:30 | db-mon | mb-db-01 | database | INFO | OK | Connection pool exhausted |
| MB-026 | 09:23:00 | net-mon | mb-net-sw01 | network | WARNING | | Interface error count high port 12 |
| MB-024 | 09:24:00 | gw-mon | mb-gw-01 | middleware | INFO | OK | HTTP 5xx rate high |
| MB-025 | 09:25:00 | apm-agent | mb-app-mobile | application | INFO | | Login transaction response time back to normal |

### 3.2 Country XB (same host names and titles; proves segregation)

| ID | Time | Source | Resource | Category | Severity | State | Title |
|---|---|---|---|---|---|---|---|
| MB-101 | 09:02:00 | db-mon | mb-db-01 | database | MAJOR | PROBLEM | Slow query count high |
| MB-102 | 09:03:00 | stor-mon | mb-stor-01 | storage | MAJOR | PROBLEM | Volume read latency high vol-mb-07 |
| MB-103 | 09:21:30 | db-mon | mb-db-01 | database | INFO | OK | Slow query count high |

Totals: XA has 26 alerts (19 problem, 7 recovery-classified: MB-006 and MB-020 to MB-025). XB has 3
(2 problem, 1 recovery). That makes 29 in all.

### 3.3 Evaluation snapshots

- **T1 = 09:08:30.** The input is all alerts with a timestamp at or before T1 (MB-001 to MB-019, MB-101 and MB-102). This is "during the incident": points 1 to 8.
- **T2 = 09:45:00.** The input is all 29 alerts. This is "after recovery": point 9, plus re-checks of points 5, 6 and 8.

---

## 4. Rules the software must follow to reach its answer (no hardcoding)

| ID | Requirement |
|---|---|
| H-1 | The demonstration's conclusions (groups, correlation, mapping, candidates, symptoms, evidence, recommendation, explanation, missing information, recovery links) are computed **only** from: the alerts, the catalogue and dependency graph, dictionaries, recovery policies, source reporting status and configured rule thresholds. |
| H-2 | No resource ID, alert ID, title, team name or application name from this scenario appears as a literal anywhere in `src/` except in fixture data files. QA checks this with a text search of `src/` excluding the fixture directory. |
| H-3 | The software never reads the test oracle (section 6). Deleting the oracle file leaves the demonstration output byte-for-byte identical. |
| H-4 | **Renaming:** consistently renaming every resource ID, application ID, team and source (in alerts and in every reference file) gives the same conclusions, with the names replaced. Example: `mb-` → `qz-`, `XA Storage Team` → `Team 4`. |
| H-5 | **Order:** shuffling the input order, with 5 different seeds, gives identical output (group IDs, lead alerts, candidates, recommendation, wording). |
| H-6 | **Alert IDs:** replacing every alert ID with a random distinct ID changes only the IDs in the output. |
| H-7 | **Time shift:** shifting every timestamp, heartbeat and snapshot time by +14 h 30 min (so that the episode crosses midnight) gives the same conclusions. |
| H-8 | **Country swap:** swapping XA and XB in every record mirrors the results. Nothing crosses between the countries. |
| H-9 | **Different true cause gives a different conclusion:** variants V-NET, V-DB and V-CAT (section 7) each produce the top candidate given in the oracle, which differs from the base scenario. |
| H-10 | **Evidence-driven conflict:** removing MB-006 makes the conflicting-evidence list for `mb-stor-01` read "none found" (variant V-NOCONFLICT). Conflicts are found in the data, not stated. |

---

## 5. Acceptance criteria by demonstration point

The demonstration runs with one documented command (text briefing) and in the local web portal,
with identical facts in both. Exact wording is not prescribed. **The facts, IDs, counts and labels
are.**

### Point 1: groups repeated alerts

| ID | Criterion |
|---|---|
| MB-1.1 | At T1, the 18 XA problem alerts form exactly 12 problem groups, with members as in oracle table O-1. The duplicate count is 6 (18 − 12). |
| MB-1.2 | Lead alerts: `mb-stor-01` MB-001, `mb-dbhost-01` MB-003, `mb-db-01` slow query MB-004, `mb-gw-01` MB-011 (all MAJOR, so the earliest leads), `mb-net-sw01` MB-012. |
| MB-1.3 | MB-101 and MB-102 (XB) form 2 XB groups. They are never grouped with MB-004 or MB-001, despite having the same resource ID, title and minute. |
| MB-1.4 | Recovery-classified alerts never add to a duplicate count or to a problem group's severity or source count. At T2, the XA problem groups number 13 (MB-026 starts a new group) and the duplicate count stays 6. |
| MB-1.5 | At T2, each of the 29 alert IDs appears in exactly one group. QA checks this by listing the IDs across all groups: 29 entries, 29 distinct, matching the input set. |

### Point 2: correlates related events across sources

| ID | Criterion |
|---|---|
| MB-2.1 | At T1, the correlated set in XA contains exactly the groups on: `mb-stor-01`, `mb-dbhost-01`, `mb-db-01` (both groups), `mb-svc-accounts`, `mb-svc-payments`, `mb-gw-01`, `mb-app-mobile` and `mb-net-sw01`. That is 9 problem groups across 6 categories and 7 sources. At T2, the `mb-net-sw01` group with MB-026 joins it through the same episode. |
| MB-2.2 | The groups on `rp-batch-07`, `xa-lab-srv99` and `bk-stor-02` are **not** in the correlated set. This holds for `bk-stor-02` even though it is storage and active in the same minutes as `mb-stor-01`. |
| MB-2.3 | No XB group is linked to any XA group or set. |
| MB-2.4 | Each link shows the dependency path between the two components (edge types included), the time offset between their first problems and the catalogue version `XA-CAT-1`. |
| MB-2.5 | Correlation does not change any group's membership; MB-1.1 and MB-1.5 still hold. |
| MB-2.6 | The analyst can open one incident from the correlated set in a single action. Accepting or rejecting each suggested group is recorded in the ledger (COR-5). |

### Point 3: maps affected components to the application

| ID | Criterion |
|---|---|
| MB-3.1 | Each of the 8 alerting Mobile Banking components resolves to APP-XA-MB, citing `XA-CAT-1`. |
| MB-3.2 | The incident states, labelled INFERRED: "Mobile Banking (synthetic), TIER1, customer-facing, may be affected". |
| MB-3.3 | `rp-batch-07` resolves to Reporting (synthetic), and `bk-stor-02` to Backup (synthetic). `xa-lab-srv99` shows application UNKNOWN and criticality UNKNOWN, and is listed under missing information for its group. |
| MB-3.4 | XB `mb-db-01` resolves to Card Services (synthetic), citing `XB-CAT-1`. XB `mb-stor-01` resolves to UNKNOWN. **It must not fall back to the XA mapping.** |

### Point 4: distinguishes symptoms from probable causes

| ID | Criterion |
|---|---|
| MB-4.1 | At T1, the top-ranked probable-cause candidate matches oracle O-4. At least one alternative candidate is shown, and it matches oracle O-4. |
| MB-4.2 | The components oracle O-4 lists as symptoms are shown as probable symptoms, each with the upstream problem it depends on (for example: "mb-db-01 depends on mb-dbhost-01, whose problem started earlier (MB-003, 09:01:30)"). |
| MB-4.3 | The CRITICAL alert (MB-009 on `mb-db-01`) does **not** make `mb-db-01` the top candidate. Severity only breaks ties (RCA-2). |
| MB-4.4 | Every candidate statement is labelled INFERRED and uses the word "probable". No output says the cause is confirmed or known. |
| MB-4.5 | For each candidate, the ranking factors and their values are shown: dependency position, first problem time, supporting count and conflicting count. |

### Point 5: presents supporting and conflicting evidence

| ID | Criterion |
|---|---|
| MB-5.1 | At T1, the supporting and conflicting evidence for each candidate includes at least the items in oracle O-5, with alert IDs and labels. |
| MB-5.2 | MB-006 ("Array health", state OK) is classified as a recovery event (OBSERVED, from the state field). It is **not** attached to the `mb-stor-01` latency episode, because the condition differs. It is listed as "recovery with no matching problem" and as conflicting evidence for the `mb-stor-01` candidate. |
| MB-5.3 | At T2, the evidence lists gain the extra items in oracle O-5 (T2 rows). |
| MB-5.4 | The incident shows the conflict signal "related groups have different recommendations" (one CALL and the rest MONITOR). Its review requirement is the full-review tier, and the reason names the CALL group. |

### Point 6: recommends call administrator / monitor / no action

| ID | Criterion |
|---|---|
| MB-6.1 | At T1, per-group recommendations match oracle O-6. All three outcomes appear: 1 CALL ADMINISTRATOR, 12 MONITOR (10 XA and 2 XB) and 1 NO ACTION. |
| MB-6.2 | The correlated incident has **one** incident-level recommendation, CALL ADMINISTRATOR, from Rule 1 with evidence MB-009. |
| MB-6.3 | *(Applies only if sponsor question Q5 in ba-review.md is answered yes.)* The explanation names the first contact (INFERRED) as the support team of the top candidate, and lists the teams of the alternatives (oracle O-6). For `mb-svc-accounts`, the contact shows UNKNOWN. |
| MB-6.4 | At T2, the incident-level recommendation is unchanged (still CALL). The recovery status of each episode is shown next to it (EXP-6). |
| MB-6.5 | At T2, all 29 alerts are still visible. No alert is suppressed, no incident is closed and no remediation is triggered. |

### Point 7: explains the recommendation

| ID | Criterion |
|---|---|
| MB-7.1 | The explanation names the rule ID and rule-set version, the inputs (max severity CRITICAL, alert MB-009, source db-mon) and the nearest unmet alternative: "Without a CRITICAL alert this incident would be MONITOR: no group has MAJOR or higher from 2 sources". |
| MB-7.2 | It explains why the top candidate's own group is only MONITOR. For example: "mb-stor-01: MAJOR from 1 source (stor-mon). Rule 2 needs 2 sources". |
| MB-7.3 | Customer impact reads UNKNOWN, with the basis "no business_txn_failure_rate field on any alert in this incident". An INFERRED note says that a customer-facing application depends on affected components. Customer impact is never derived from MB-014 (response time). |
| MB-7.4 | Every explanation line carries exactly one label. OBSERVED lines cite alert IDs, DERIVED lines a rule or reference version, and INFERRED lines their basis. |
| MB-7.5 | For the MONITOR group on `rp-batch-07`, the explanation says what would escalate it (for example "MAJOR from a second source, or any CRITICAL"). |
| MB-7.6 | The briefing is produced with networking disabled (sockets patched to fail), with identical output. |

### Point 8: identifies missing information

| ID | Criterion |
|---|---|
| MB-8.1 | At T1, the incident's "Missing information" section contains at least the T1 items in oracle O-8. Each item names the evidence that would resolve it. |
| MB-8.2 | At T2, it contains at least the T2 items in oracle O-8. |
| MB-8.3 | Silence is never presented as recovery: at T2, the `mb-svc-accounts` and `mb-svc-payments` episodes show "No recovery reported", with the source svc-mon named as not reporting since 09:05. |
| MB-8.4 | In the XB briefing, the missing information lists `mb-stor-01` as not in the XB catalogue. |

### Point 9: links recovery events to the original problem

| ID | Criterion |
|---|---|
| MB-9.1 | At T2, each recovery event links to exactly the episode in oracle O-9. The link is visible on the problem group (for example "Recovery: MB-020 at 09:20 (stor-mon)"). |
| MB-9.2 | MB-103 (XB) links only to the XB `mb-db-01` episode, never to XA. MB-006 links to no episode. |
| MB-9.3 | At evaluation time T2, episode states match oracle O-9. Each state shows the policy ID, the level it came from and the quiet-period value used (REC-6). |
| MB-9.4 | The CRITICAL `mb-db-01` connection-pool episode shows "Recovery reported, not yet confirmed: second source required (POL-GLOBAL v1)", even though its quiet period has elapsed. |
| MB-9.5 | The incident is not closed, and no episode is closed. Each lifecycle transition is a ledger entry with time and cause. |
| MB-9.6 | Variant V-SILENT: stor-mon's last heartbeat is 09:21:00. The `mb-stor-01` episode is then **not** confirmed, and shows "stor-mon not reporting since 09:21 (expected every 1 min)". |
| MB-9.7 | Variant V-RECUR: add "Volume read latency high vol-mb-07" (MAJOR, stor-mon, PROBLEM) on XA `mb-stor-01` at 09:30. The episode returns to ongoing with flap count 1 and is not confirmed. |

### General

| ID | Criterion |
|---|---|
| MB-G.1 | All fixture and oracle files are synthetic. A text search for the existing real-world country codes used elsewhere in the repository finds none of them in the scenario fixtures. |
| MB-G.2 | Running the demonstration twice gives byte-identical output (including group IDs). |
| MB-G.3 | The output for each country is produced and stored separately. The XA output contains no XB alert ID, and the XB output contains no XA alert ID. |

---

## 6. TEST ORACLE: for qa-tester only

> **This section is not a specification for the software.** Developers must not encode any of it
> in `src/`, and the software must not read it (H-2, H-3). QA keeps it in a separate oracle file,
> outside `src/`, and compares it with the output. It was derived by hand from the generic rules in
> section 4 and the reference data. If the Architect's final ranking rules legitimately differ,
> the Architect must explain the difference in writing before QA changes the oracle.

### O-1 Problem groups at T1 (XA)

| Group | Members | Max severity | Sources |
|---|---|---|---|
| mb-stor-01 / volume read latency | MB-001, MB-002 | MAJOR | stor-mon |
| mb-dbhost-01 / disk I/O wait | MB-003, MB-005 | MAJOR | os-agent |
| mb-db-01 / slow query | MB-004, MB-007 | MAJOR | db-mon |
| mb-db-01 / connection pool | MB-009 | CRITICAL | db-mon |
| mb-svc-accounts / downstream timeout | MB-008 | MAJOR | svc-mon |
| mb-svc-payments / downstream timeout | MB-010 | MAJOR | svc-mon |
| mb-gw-01 / HTTP 5xx | MB-011, MB-013, MB-015 | MAJOR | gw-mon |
| mb-net-sw01 / interface errors | MB-012, MB-016 | WARNING | net-mon |
| mb-app-mobile / login response time | MB-014 | MAJOR | apm-agent |
| rp-batch-07 / filesystem usage | MB-017 | WARNING | os-agent |
| xa-lab-srv99 / NTP offset | MB-018 | MINOR | os-agent |
| bk-stor-02 / backup duration | MB-019 | INFO | stor-mon |

MB-006 is in its own recovery-only group. At T2, MB-026 forms a 13th XA problem group, and each of
MB-020 to MB-025 is in exactly one group, linked to its episode. If REC-8 is adopted, each is in
its own recovery-only group.

### O-4 Candidates and symptoms at T1

- **Probable causes, in rank order:**
  1. `mb-stor-01`
  2. `mb-net-sw01` (alternative)
- **Probable symptoms:** `mb-dbhost-01`, `mb-db-01`, `mb-svc-accounts`, `mb-svc-payments`, `mb-gw-01`, `mb-app-mobile`.
- **Why this follows from the generic rules (for the QA reviewer):**
  - `mb-stor-01` and `mb-net-sw01` both have no problem-reporting dependency, so they are the cause candidates.
  - They hold the same graph position, so first problem time decides: 09:00:00 against 09:05:30.
  - Each symptom depends, directly or through others, on a component whose problem started earlier.

### O-5 Evidence

| Candidate | Supporting | Conflicting |
|---|---|---|
| mb-stor-01 (T1) | MB-001 is the earliest problem in the set (09:00:00). Dependency path mb-stor-01 ← mb-dbhost-01 ← mb-db-01 ← mb-svc-accounts/payments ← mb-gw-01 ← mb-app-mobile. Every dependent's first problem is later (MB-003 09:01:30, MB-004 09:02:00, MB-008 09:04:00, MB-011 09:05:00, MB-014 09:06:00). | MB-006: array-health reports state OK at 09:03, during the latency episode. |
| mb-net-sw01 (T1) | Direct dependency of mb-dbhost-01 (routes-via). MB-012 and MB-016 fall within the episode. | First problem MB-012 (09:05:30) is **after** the dependent mb-dbhost-01's first problem MB-003 (09:01:30). |
| mb-stor-01 (T2 adds) | Its recovery MB-020 (09:20) comes before every dependent's recovery (MB-021 09:21, MB-022 09:22, MB-024 09:24, MB-025 09:25). | — |
| mb-net-sw01 (T2 adds) | — | MB-026 (09:23) shows the problem continuing after its dependent mb-dbhost-01 recovered (MB-021, 09:21). |

### O-6 Recommendations at T1

| Group | Recommendation | Rule |
|---|---|---|
| mb-db-01 / connection pool | CALL ADMINISTRATOR | 1 (MB-009 CRITICAL) |
| mb-stor-01, mb-dbhost-01, mb-db-01 slow query, mb-svc-accounts, mb-svc-payments, mb-gw-01, mb-app-mobile | MONITOR | 3 (MAJOR, 1 source) |
| mb-net-sw01, rp-batch-07 | MONITOR | 3 (WARNING) |
| xa-lab-srv99 | MONITOR | 3 (MINOR) |
| bk-stor-02 | NO ACTION | 4 (INFO) |
| XB mb-db-01, XB mb-stor-01 | MONITOR | 3 (MAJOR, 1 source) |

- **Incident level:** CALL ADMINISTRATOR (Rule 1, MB-009).
- **First contact, if Q5 is yes:** XA Storage Team (INFERRED). Alternatives: XA Network Team, and XA Database Team for the CALL group.

### O-8 Missing information

| Snapshot | Items (at least) |
|---|---|
| T1 | Customer impact UNKNOWN: no `business_txn_failure_rate` on any incident alert. Support team UNKNOWN for `mb-svc-accounts`. *(In the separate xa-lab-srv99 group: component not in catalogue XA-CAT-1.)* |
| T2 | All T1 items, plus: svc-mon not reporting since 09:05 (expected every 10 min), so the `mb-svc-accounts` and `mb-svc-payments` episodes have no recovery status. `mb-db-01` connection-pool recovery lacks second-source confirmation. `mb-net-sw01` episode has no recovery event. MB-006 is a recovery with no matching problem. |

### O-9 Recovery links and states at T2 (XA policy as in section 2.3)

| Episode | Recovery event | Quiet period ends | State at T2 |
|---|---|---|---|
| mb-stor-01 latency | MB-020 | 09:35 (15 min, POL-XA-MB) | Recovery confirmed |
| mb-dbhost-01 I/O wait | MB-021 | 09:36 | Recovery confirmed |
| mb-db-01 slow query | MB-022 | 09:37 | Recovery confirmed |
| mb-db-01 connection pool (CRITICAL) | MB-023 | 09:37:30 | Recovery reported, not confirmed (second source required) |
| mb-gw-01 HTTP 5xx | MB-024 | 09:34 (10 min, POL-XA-MB-5XX) | Recovery confirmed |
| mb-app-mobile login | MB-025 (dictionary "back to normal") | 09:40 | Recovery confirmed |
| mb-svc-accounts, mb-svc-payments | none | — | No recovery reported; source not reporting |
| mb-net-sw01 | none (MB-026 is a problem) | — | Ongoing |
| rp-batch-07, xa-lab-srv99, bk-stor-02 | none | — | No recovery reported |
| XB mb-db-01 slow query | MB-103 | 09:36:30 (POL-GLOBAL) | Recovery confirmed (XB) |
| XB mb-stor-01 | none | — | No recovery reported |

---

## 7. Variant scenarios (QA input; the oracle gives each expected top candidate)

| Variant | Change from base | Oracle: expected outcome |
|---|---|---|
| V-NET | Network starts first. MB-012-style alerts on `mb-net-sw01` at 08:59:00, 09:00:00 and 09:01:00, all MAJOR. `mb-dbhost-01` reports "Packet retransmission rate high" at 09:01:30 (no I/O wait alerts). MB-001 and MB-002 are removed (no storage latency). MB-006 is kept. Network recovers first at 09:19, the others as in the base. | Top candidate `mb-net-sw01`. `mb-stor-01` is not a candidate (no problem alerts); MB-006 is shown as evidence that storage reported healthy. First contact (if Q5 is yes): XA Network Team. |
| V-DB | Only the database and its dependents. MB-009 at 09:00:00, slow queries from 09:00:30, services from 09:02, gateway from 09:03, APM at 09:04. No storage, OS or network alerts. All heartbeats normal. | Top candidate `mb-db-01`, with no alternative candidate shown (one candidate only). |
| V-CAT | Base alerts, but the catalogue (`XA-CAT-2`) removes the edge `mb-dbhost-01 → mb-stor-01`. | The `mb-stor-01` group is not in the correlated set. Top candidate `mb-dbhost-01`, alternative `mb-net-sw01`. The briefing cites `XA-CAT-2`. Re-running with `XA-CAT-1` reproduces the base result. |
| V-NOCONFLICT | MB-006 removed. | Conflicting evidence for `mb-stor-01` reads "none found". The top candidate is unchanged. |
| V-SILENT | stor-mon's last heartbeat is 09:21:00. | `mb-stor-01` episode not confirmed (MB-9.6). |
| V-RECUR | Extra latency problem at 09:30 on XA `mb-stor-01`. | Episode ongoing, flap count 1 (MB-9.7). |
| V-IMPACT-HI | MB-014 carries `business_txn_failure_rate=12%`. | Customer impact OBSERVED, citing MB-014, the field, 12 % and the 5 % threshold. |
| V-IMPACT-LO | MB-014 carries `business_txn_failure_rate=0.5%`. | "No impact observed in business_txn_failure_rate (0.5 %, threshold 5 %). Overall customer impact UNKNOWN." |
| V-RENAME, V-SHUFFLE, V-IDS, V-SHIFT, V-SWAP | As H-4 to H-8. | Same conclusions as the base, transformed accordingly. |

---

## 8. Out of scope

- Any connection to production or real monitoring sources. Real host, application or team names.
- Models of any kind (no SLM or embeddings) in producing this demonstration. The whole demonstration runs under the no-network rule.
- Calling, paging or notifying anyone. Automatic suppression, remediation or closure.
- Knowledge-base runbook retrieval (not in the approved sprint scope). The briefing may say "No approved procedure found".
- Feedback capture and its effect on recommendations.
- Performance and volume targets beyond this scenario's 29 alerts.

## 9. Open questions (not decided here)

1. Q5 in ba-review.md: should CMON name a first-contact team? MB-6.3 depends on it.
2. Do recovery-only groups (for example MB-006) carry a recommendation of their own, or are they excluded from recommendation counts? MB-6.1 assumes they are excluded.
3. The correlation hop limit and window (COR-1 proposes 4 hops and 10 minutes) are architect parameters. The oracle in O-4 assumes that linking is transitive through intermediate groups and uses episode activity, not the 5-minute grouping window.
4. Whether a "Recovery confirmed" status may ever make the incident-level recommendation change (ba-review Q4). MB-6.4 assumes it never does.
5. Whether a downstream healthy signal (for example MB-025 from APM) may count as second-source confirmation for an upstream CRITICAL episode (ba-review Q9). O-9 assumes it does not.
