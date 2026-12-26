# CMON next capabilities: core intelligence, workflows, KPI framework (W6f)

| | |
|---|---|
| Author | Abd (Business Analyst), `requirements-analyst` agent |
| Date | 2026-12-22 |
| Status | **PROPOSED. Not approved scope.** Owner decides (section 7). Nothing here changes the current delivery (Increment 2) or a row of [requirements.md](requirements.md). |
| Priority | Owner's direction: core intelligence first: **cross-source correlation, application dependency mapping, probable root cause analysis, predictive intelligence** (section 1, in depth). Explanations and the assistant follow (section 2). |
| Companion | [intelligence-roadmap.md](intelligence-roadmap.md) (Adam, W5f) gives architecture and phases. This document gives operator needs, worked examples with exact expected output, testable criteria and KPIs, and names the roadmap IDs it serves (C1–C5, AH-1, AH-2, P1–P3, AS-0, SDN-n). **Adam's sprint-plan §9.10 (W5g) had not landed when this was written.** Section 1 must be re-aligned with it when it does (AQ-1). |
| Input | requirements.md (W6e, plus the W6f corrections from sprint-plan §9.9), [analyst-flow.md](analyst-flow.md), [correlation-strategy.md](correlation-strategy.md), [backlog.md](backlog.md), [open-decisions.md](open-decisions.md), [sponsor-decisions.md](sponsor-decisions.md) (SD-1 to SD-10), ADR-007, intelligence-roadmap.md, `src/cmon/briefing.py`, `metrics.py`, `workflow.py` (read only) |
| Not read | `qa-oracle/` (QA only) |
| Data | Synthetic only. Country codes XA and XB (ISO user-assigned). Every host, team, application and alert ID is invented and is **not** in the demonstration scenario, so nothing here is an answer key. |

**Owner's instructions that bind this document.**
- SD-10 (44a3cd7): no added complexity and no redesign of the approved
  workflow. Every step of the approved flow stays as it is: open, review by
  tier and class, submit, four-eyes approve or return, follow-up records,
  record call. Section 3 proposes only read-only views next to it.
- The approved review limits stand: CRITICAL alerts are always reviewed
  individually; WARNING is the global acknowledgement limit; application
  profiles may allow equivalent MINOR and MAJOR alerts to be reviewed
  together; mandatory escalation is never delayed by review or approval.
- The CRITICAL grouping study is a future candidate only (FC-1). Nothing here
  proposes or prepares it.

**Conventions.**
- New IDs: XC-n (correlation), DM-n (dependency mapping), RC-n (root cause),
  PI-n (predictive), EX-n (explanations), AS-n (assistant), WF-n (workflow
  views), VK-n and G-n (KPIs), AQ-n (questions for Adam), W6f-En (decisions
  for Owner). The prefixes K, PR, SDN, AH, P and FC are already taken.
- **"Needs sponsor approval"** marks anything that needs an LLM or SLM, a
  network call, or data CMON does not have today.
- **"Changes situations"** marks a proposal that alters correlation output.
  It goes through Adam's design and versioned reference data, never as a
  display change.
- Expected outputs are hand-derived by the BA from the stated rules, not
  computed by code. Lara's own run is the only result that counts.

**Rules every proposal keeps.**
1. Evidence is never lost: every input alert ID stays in exactly one group
   (R1.10). Grouping is unchanged by every proposal here (R7.7).
2. Country separation: no group, situation, record, view, reference file,
   answer or KPI mixes countries (R10.1, R10.7, R10.13, ADR-013).
3. No LLM and no network call in the core or briefing.
4. Customer impact stays UNKNOWN unless a configured impact field above its
   threshold supports it (R9.9). Dependency impact is INFERRED and never
   changes customer impact (R4.4).
5. Four-eyes and SD-9 independence unchanged; no automatic approval,
   submission, suppression, closure, call or notification.
6. Determinism: the same alerts in any order give the same output.
7. **Displays never change decisions.** A proposal marked "display" leaves
   groups, situations, recommendations, tiers, M-items, candidates, follow-up
   triggers and the assessment snapshot hash byte-identical with it on or
   off. Otherwise a display would write R2.4 (d) entries and fire SD-8
   follow-ups by itself.

---

## 1. Core intelligence capabilities (priority)

### 1.0 Shared synthetic reference data

Catalogue `XA-NEXT-CAT v1` (country XA, APPROVED, synthetic). Dependencies
are `depends_on` unless stated.

| Application | Name | Criticality | Customer-impact field | Components | Dependencies |
|---|---|---|---|---|---|
| APP-COREDB-T | Test Core Data | TIER1 | none configured | `xa-core-db01` (database) | — |
| APP-MQ-T | Test Messaging | TIER2 | none configured | `xa-mq-07` (middleware) | — |
| APP-PAY-T | Test Payments | TIER1 | `txn_failure_rate`, threshold 5 | `xa-pay-app01` (application) | `xa-pay-app01` → `xa-core-db01`; `xa-pay-app01` → `xa-mq-07` |
| APP-LOAN-T | Test Loans | TIER2 | none configured | `xa-loan-app01` (application) | `xa-loan-app01` → `xa-core-db01` |
| APP-HR-T | Test HR | TIER3 | none configured | `xa-hr-app01` (application) | none |
| APP-FX-T | Test FX | TIER2 | none configured | `xa-fx-app01` (application) | none |

Owners: `xa-core-db01` "XA Test Core Data Team", `xa-mq-07` "XA Test
Messaging Team", `xa-pay-app01` "XA Test Payments Team". None has an
ownership verification record (NOT VERIFIED, R15). No dictionary gives a
cause or symptom hint for the conditions used below, so F4 is 0 everywhere.
Source registry: every mapped component has `os-agent` with a 5 min interval
and on-time heartbeats up to `as_of`, unless a variant says otherwise.
Rules 1–4 (briefing.py defaults): Rule 1 CRITICAL → CALL; Rule 2 MAJOR or
higher from at least 2 sources in a group → CALL; Rule 3 WARNING or higher →
MONITOR; Rule 4 otherwise NO ACTION.

### 1.1 Cross-source correlation (roadmap C1, C2; backlog B-23, B-24)

**Operator need.** One fault shows up in several tools: a server agent, an
APM agent, a database monitor, a network monitor. Each tool may name the same
machine differently, and some devices are not in the catalogue. At 3 a.m. the
analyst needs alerts from different tools about the same thing to land in
one situation, with the reason shown. They also need to see what CMON chose
**not** to link, and why, so a real chain is not missed. A wrong merge hides
a second fault, so CMON must never guess.

Two parts, each testable on its own:
- **1.1-A Cross-source entity resolution (changes situations).** A per-country,
  approved, versioned **resource alias table** maps each tool's name for a
  resource to one catalogue component (roadmap C2). An exact match only;
  nothing is guessed.
- **1.1-B "Not linked" lines (display).** Near misses past the hop limit,
  INFO precursors on the same component, and unmapped devices in the same
  window are shown as lines on the situation, never merged.

**Scenario A.** Payments slows down. The server agent reports CPU on
`xa-pay-app01`; the APM agent reports response time on
`XA-PAY-APP01.test.local`, its own name for the same server. A third tool
reports on `pay01-xa`, a name nobody has registered.

**Worked example A.** Alias file `XA-ALIAS v1` (country XA, APPROVED):
`XA-PAY-APP01.test.local` → `xa-pay-app01`. Matching: exact after
lower-casing and trimming; no fuzzy or partial match. `as_of` 2026-03-12
03:10 UTC.

| Alert | Time (UTC) | Country | Source | Resource (as sent) | Title | Severity |
|---|---|---|---|---|---|---|
| Y-101 | 03:00 | XA | os-agent | xa-pay-app01 | CPU usage high | MAJOR |
| Y-102 | 03:01 | XA | apm-agent | XA-PAY-APP01.test.local | Response time high | MAJOR |
| Y-103 | 03:02 | XA | net-agent | pay01-xa | Packet loss high | WARNING |
| Y-201 | 03:01 | XB | apm-agent | XA-PAY-APP01.test.local | Response time high | MAJOR |

| | Without aliases (today) | With `XA-ALIAS v1` |
|---|---|---|
| XA groups | 3 (Y-101; Y-102; Y-103), each keyed on the resource as sent | **3, identical** (grouping unchanged, R7.7) |
| XA situations | 3: Y-101 (mapped); Y-102 (unmapped, M1s); Y-103 (unmapped, M1s) | **2**: {Y-101, Y-102} linked by L3 "same component" `xa-pay-app01`, within 10 min, both MAJOR; Y-103 alone (unmapped, M1s) |
| Line on the merged situation | — | "Calculated by rule: XA-PAY-APP01.test.local resolved to xa-pay-app01 by alias (XA-ALIAS v1)" |
| Root-cause feature F5 on `xa-pay-app01` | 0 (one source) | +1 ("Reported by os-agent and apm-agent", OBSERVED) |
| Recommendation | Each group MONITOR (Rule 3) | Unchanged: each group MONITOR (Rule 3). Rule 2 counts sources within one group and the two groups have different conditions |
| Y-103 | Unmapped | Still unmapped: no alias, never guessed |
| Y-201 (XB) | Unmapped in XB | Still unmapped in XB: the XA alias file never applies to XB |

**Scenario B.** A message queue goes CRITICAL; four minutes later a payments
application 3 catalogue edges downstream slows down; an unmapped switch
reports errors meanwhile; a certificate warning on the queue arrived 40 min
earlier.

**Worked example B.** `XA-NEXT-CAT v1` plus `xa-pay-app02` → `xa-pay-svc02`
→ `xa-esb-02` → `xa-mq-01` (3 edges; all mapped to APP-PAY-T). `xa-net-sw09`
is unmapped.

| Alert | Time (UTC) | Country | Source | Resource | Title | Severity |
|---|---|---|---|---|---|---|
| X-301 | 03:00 | XA | mq-mon | xa-mq-01 | Queue depth high | CRITICAL |
| X-302 | 03:04 | XA | apm-agent | xa-pay-app02 | Response time high | MAJOR |
| X-303 | 03:02 | XA | net-mon | xa-net-sw09 | Interface errors high | WARNING |
| X-304 | 02:20 | XA | cert-mon | xa-mq-01 | Certificate expires in 2 days | INFO |
| X-401 | 03:01 | XB | mq-mon | xb-mq-01 | Queue depth high | CRITICAL |

Expected XA output:
- **Unchanged:** 4 groups and 4 situations (X-301 CALL; X-302 MONITOR; X-303
  unmapped, MONITOR; X-304 INFO, NO ACTION), same IDs, recommendations,
  tiers and M-items.
- **On the X-301 and X-302 situations (2 lines):** "Inferred, not confirmed:
  possibly related, not linked: <other situation ID>: xa-pay-app02 →
  xa-pay-svc02 → xa-esb-02 → xa-mq-01, 3 edges (link limit 2), first problems
  4 min apart [XA-NEXT-CAT v1]".
- **On the X-301 situation (1 line):** "Seen in alerts: earlier on the same
  component, below the correlation minimum (INFO): X-304 'Certificate expires
  in 2 days' at 02:20, 40 min before the first problem. Not linked."
- **On the X-301 and X-302 situations (2 lines):** "Unknown: unmapped
  xa-net-sw09 reported a problem in the same window (X-303 at 03:02); CMON
  cannot tell whether it is related, because it is not in the catalogue."
- X-401 is in no XA line. Total: 5 added lines, none an M-item.

**KPIs.**

| ID | KPI | Measurement (synthetic, Lara) | Baseline |
|---|---|---|---|
| XK-1 | False-link rate (situation level, VK-4 FG_s) | Held-out set with planted independent faults, including tool-name variants and decoy aliases | Same set today. A release ships only if it does not rise (roadmap section 1) |
| XK-2 | Missed-link rate | Held-out planted related groups (alias variants, 3-edge chains, unmapped devices): share of related pairs neither linked nor named on each other's situation | Same set today (R4.8 alone) |
| XK-3 | Unmapped-alert rate | Problem alerts on unmapped resources ÷ problem alerts, per country, with and without the alias file | Same data without aliases |
| XK-4 | Context noise | Added 1.1-B lines per situation on a held-out "busy night" set, mean and maximum | Within the XC-9 cap |

**Acceptance criteria.**

| ID | Criterion |
|---|---|
| XC-1 | Alias files are per country, APPROVED under R7.2 (three different people), versioned and hashed in the report header (R7.9). An alias whose target is not a component of the same country's catalogue, or a name mapped to two components, fails to load, naming the file and the alias. |
| XC-2 | An alert's resource resolves through an alias only on an exact match after lower-casing and trimming. No partial, fuzzy or pattern match. Test: `XA-PAY-APP01.test.local ` (trailing space) resolves; `xa-pay-app01.test` and `pay01-xa` do not. |
| XC-3 | Grouping (group IDs, members, leads) is byte-identical with and without the alias file (R7.7). Test: worked example A gives the same 3 groups either way. |
| XC-4 | A resolved alert is treated as on its component for catalogue lookups, correlation (L3), ranking (F1–F7) and missing information, and the situation shows the resolution line with the alias file version. Test: worked example A gives 2 situations and F5 +1 on `xa-pay-app01`. |
| XC-5 | Removing the alias file returns exactly today's output. Removing one alias changes only the situations of alerts that used it. |
| XC-6 | An XB alert never resolves through an XA alias, even with an identical name. Test: Y-201 stays unmapped in XB, and XA output is unchanged with or without Y-201. |
| XC-7 | A "possibly related, not linked" line appears on both situations exactly when: same country; both components mapped; both episodes at least WARNING; first problems within 10 min (inclusive); and the shortest directed path in either direction is exactly 3 edges. It cites the path, edge count, limit and version. Test: worked example B gives 2 lines; with X-302 at 03:11, none. |
| XC-8 | An "earlier on the same component" line appears for an INFO problem alert on the same resource within 60 min before the situation's first problem (inclusive). Test: X-304 at 02:20 yes, at 01:59 no. An "unmapped … same window" line appears on each same-country situation whose activity is within 10 min of a problem on an unmapped component; it never links that component and is never an M-item. Test: 2 lines in worked example B. |
| XC-9 | At most 5 added 1.1-B lines per situation, in the order: possibly related (fewest edges, then earliest), earlier on the same component (latest first), unmapped (earliest first). Beyond 5, "and <n> more not shown", with the full list in the JSON report. |
| XC-10 | 1.1-B is display only (rule 7): with it on or off, every output in rule 7 is byte-identical on the demonstration, every variant and worked example B. |
| XC-11 | Both parts are identical for 20 shuffles and V-SWAP mirrors them; every line carries one label (R3.6). |

Raising the hop limit, linking unmapped components or linking INFO groups is
**not** proposed. Each changes situations and needs Adam and D18 or D19.
**Needs sponsor approval:** learned correlation (roadmap C4, C5); a live CMDB
or alias feed (D20).

### 1.2 Application dependency mapping (roadmap AH-1, AH-2)

**Operator need.** A country manager asks the shift lead at 3 a.m. "is
Payments affected? Loans?". Today the shift lead opens each situation, reads
"Affected applications", and works out dependencies from memory. They need
one view per country: every application, its state with the evidence, which
applications depend on a failing component, and which providers of a chosen
application are not healthy. CMON must not claim more than its data supports.

**Scenario.** The shared core database runs out of connections. Payments is
slow, with one failed-transaction value above threshold. Loans depends on the
same database but has sent no alert. HR has an unrelated INFO alert. An
unmapped host has a CPU warning.

**Worked example.** `as_of` 2026-03-12 03:10 UTC.

| Alert | Time (UTC) | Country | Source | Resource | Title | Severity | Attributes |
|---|---|---|---|---|---|---|---|
| N-101 | 02:58 | XA | db-mon | xa-core-db01 | DB connection pool exhausted | CRITICAL | |
| N-102 | 03:00 | XA | db-mon | xa-core-db01 | DB connection pool exhausted | CRITICAL | |
| N-103 | 03:02 | XA | db-mon | xa-core-db01 | DB connection pool exhausted | CRITICAL | |
| N-104 | 03:01 | XA | apm-agent | xa-pay-app01 | Response time high | MAJOR | `txn_failure_rate` 8 |
| N-105 | 03:03 | XA | apm-agent | xa-pay-app01 | Response time high | MAJOR | `txn_failure_rate` 3 |
| N-106 | 03:05 | XA | os-agent | xa-unk-07 | CPU usage high | WARNING | |
| N-107 | 02:10 | XA | os-agent | xa-hr-app01 | Disk usage high | INFO | |
| N-201 | 03:00 | XB | db-mon | xb-core-db01 | DB connection pool exhausted | CRITICAL | |

Current rules give: **S-N1** links the `xa-core-db01` group (N-101 to N-103,
Rule 1, CALL) and the `xa-pay-app01` group (N-104, N-105, Rule 3, MONITOR)
through the 1-edge path within 10 min; the situation is CALL. **S-N2**:
unmapped `xa-unk-07` (N-106, MONITOR, M1s). **S-N3**: INFO on `xa-hr-app01`
(N-107, NO ACTION).

Expected XA application view (states as roadmap AH-1: IMPAIRED, DEGRADED,
HEALTHY, UNKNOWN). Order: IMPAIRED, DEGRADED, UNKNOWN, HEALTHY; then TIER1,
TIER2, TIER3; then application ID.

| Row | Application | State | Why (each line cites its evidence) | Dependency impact (AH-2) | Customer impact (separate, R9.9) |
|---|---|---|---|---|---|
| 1 | APP-COREDB-T, TIER1 | IMPAIRED | ONGOING CRITICAL episode on `xa-core-db01` (N-101 to N-103), situation S-N1 (CALL) | affected (own episode) | Unknown: no customer-impact field configured for APP-COREDB-T |
| 2 | APP-PAY-T, TIER1 | IMPAIRED | ONGOING MAJOR episode on `xa-pay-app01` (N-104, N-105), situation S-N1 (CALL); impact field above threshold | affected (own episode) | Seen in alerts: OBSERVED, N-104 `txn_failure_rate` 8 (threshold 5) |
| 3 | APP-LOAN-T, TIER2 | DEGRADED | Direct provider `xa-core-db01` is IMPAIRED (1 edge, XA-NEXT-CAT v1); no episode on its own component | may be affected (INFERRED) | Unknown: no customer-impact field configured for APP-LOAN-T |
| 4 | APP-MQ-T, TIER2 | HEALTHY | `os-agent` reporting on `xa-mq-07` (last 03:10); no open episode at WARNING or above | no problem evidence | Unknown: no customer-impact field configured for APP-MQ-T |
| 5 | APP-FX-T, TIER2 | HEALTHY | `os-agent` reporting on `xa-fx-app01` (last 03:10); no open episode at WARNING or above | no problem evidence | Unknown: no customer-impact field configured for APP-FX-T |
| 6 | APP-HR-T, TIER3 | HEALTHY | `os-agent` reporting on `xa-hr-app01` (last 03:10); only an INFO episode (N-107, S-N3, NO ACTION) | no problem evidence | Unknown: no customer-impact field configured for APP-HR-T |

Every "why" line is labelled "Calculated by rule", except the dependency
impact "may be affected", which is "Inferred, not confirmed". Below the rows:
"Unmapped resources (application UNKNOWN): xa-unk-07, S-N2 (MONITOR, Rule 3:
N-106), M1s". Header: "XA, as_of 2026-03-12 03:10 UTC, XA-NEXT-CAT v1,
synthetic test result". N-201 appears nowhere.

**Upstream view for APP-PAY-T (AH-2):** "Providers of xa-pay-app01:
xa-core-db01 (APP-COREDB-T): IMPAIRED, S-N1; xa-mq-07 (APP-MQ-T): HEALTHY."

**Variant (missing liveness).** `os-agent` on `xa-fx-app01` last reported
02:55, more than 2 × 5 min before `as_of` (M3). Row 5 becomes UNKNOWN:
"Unknown: no report from os-agent on xa-fx-app01 since 02:55 (expected every
5 min) (M3)". It is neither HEALTHY nor hidden.

**BA position on wording (for Adam and Owner, SDN-10).** I agree with Adam
that UNKNOWN must be shown to executives as it is. Hiding it would imply a
state CMON cannot support. My concern is the word "HEALTHY": CMON sees only
what its sources monitor. I propose the operator text "No problem evidence;
all sources reporting" for HEALTHY, keeping `HEALTHY` as the API value (AQ-4).

**KPIs.**

| ID | KPI | Measurement (synthetic, Lara) | Baseline |
|---|---|---|---|
| DK-1 | Navigations to answer "which applications in <country> are affected, and on what evidence?" | Scripted walkthrough counts page loads until every affected application and its evidence have been on screen | Today: situation list plus one per situation (worked example: 4); proposed: 1 |
| DK-2 | Dependency-impact recall and precision | Held-out catalogue with planted propagation; Lara writes the expected affected set before the run | No view today; first measurement is the baseline |
| DK-3 | State correctness | Share of application states equal to Lara's blind expected state, with a 4×4 confusion table | — |
| DK-4 | Attribution coverage | Problem alerts on mapped components ÷ problem alerts, per country (with aliases, 1.1-A) | Same data today |

**Acceptance criteria.**

| ID | Criterion |
|---|---|
| DM-1 | The XA view has one row per XA catalogue application and an "Unmapped resources" section, with no XB application, alert or situation. Test: 6 rows, one unmapped resource; adding N-201 changes nothing. |
| DM-2 | Each row has exactly one AH-1 state, and its "why" lines cite the episode and alert IDs, heartbeat (source, resource, time), provider path or M-code that decided it. Test: rows 1–6 and the variant. |
| DM-3 | A row is never HEALTHY when any component of the application is unmapped or has an M2 or M3 item; it is UNKNOWN, with that item named. Test: the variant. |
| DM-4 | Dependency impact uses only same-country catalogue paths, cites the path and version, is INFERRED for "may be affected", and never changes customer impact (R4.4). Test: row 3; with the Loans edge removed, row 3 becomes HEALTHY with "no problem evidence". |
| DM-5 | The upstream view lists every direct provider of the chosen application's components with its state and situation. Test: the APP-PAY-T line. |
| DM-6 | Customer impact is in its own column, with the exact R9.9 texts, and is never derived from the state. |
| DM-7 | Rows are ordered as stated. The union of alert IDs reachable from the view equals the country's alert IDs (an alert on a component of two applications appears under both; it is still in one group). |
| DM-8 | Display only (rule 7); identical for 20 shuffles; no socket; routes country-scoped and absent on unscoped servers (R10.11, R10.13). |

**Needs sponsor approval.** Per-application baselines (AH-3) need 8 weeks of
history that CMON does not hold. Health from metrics or synthetic transactions
needs data CMON does not have. SDN-10 (health on the executive dashboard) is
already with Owner.

### 1.3 Probable root cause analysis (correlation-strategy section 3; roadmap C3, B-21, B-22)

**Operator need.** At 3 a.m. the analyst must decide which team to call
first. CMON ranks candidates with printed points (F1–F7) and lists
alternatives, conflicts and missing information (R4.7, R8.3, R8.9–R8.11).
Three operator problems remain:
1. When two candidates are tied or close, the screen shows a "leading"
   candidate as if it were clearly ahead. The analyst needs to see that the
   order came from a tie-break, and should consider calling both teams.
2. The analyst needs to know which evidence would **separate** the
   candidates, so they know what to check or ask the first team.
3. When a downstream component leads although its quieter provider started
   earlier (the V-CAT pattern, B-21), or a shared component makes two
   applications look like symptoms (B-22), the risk of calling the wrong team
   is not stated.

All proposals here are **display** (rule 7): ranking, points, roles and
recommendations do not change. Changing the ranking (lag profiles F8,
learned weights) is roadmap C3 and C4, which need confirmed labels and D18.

**Scenario.** Payments fails hard. Both its database and its message queue
show MAJOR problems within a minute of each other, before Payments goes
CRITICAL. Either could be the cause.

**Worked example.** XA, `as_of` 2026-03-12 03:10 UTC. `lead_tolerance` 60 s
(D18 default).

| Alert | Time (UTC) | Source | Resource | Title | Severity |
|---|---|---|---|---|---|
| R-101 | 03:00:00 | db-mon | xa-core-db01 | DB connection pool exhausted | MAJOR |
| R-102 | 03:00:40 | mq-mon | xa-mq-07 | Queue depth high | MAJOR |
| R-103 | 03:01:30 | apm-agent | xa-pay-app01 | Response time high | CRITICAL |

All three link into one situation, S-R1 (paths of 1 edge, within 10 min).
Recommendation: CALL (Rule 1, R-103). Points under today's rules
(correlation-strategy section 3):

| Candidate | F1 deepest | F2 explains | F3 earliest (≤ 03:01:00) | F4 hint | F5 two sources | F6 highest severity | F7 after dependant | Total | Role |
|---|---|---|---|---|---|---|---|---|---|
| xa-core-db01 | +3 | +1 (xa-pay-app01) | +2 (03:00:00) | 0 | 0 | 0 | 0 | **6** | leading (tie-break: earlier first problem) |
| xa-mq-07 | +3 | +1 (xa-pay-app01) | +2 (03:00:40) | 0 | 0 | 0 | 0 | **6** | alternative |
| xa-pay-app01 | 0 | 0 | 0 (03:01:30) | 0 | 0 | +1 (CRITICAL) | 0 | **1** | probable symptom |

Expected additional lines under "Probable root cause candidates (INFERRED,
not a verified cause)":

```
Inferred, not confirmed  Tied: xa-core-db01 and xa-mq-07 both score 6. The order comes from the tie-break (first problem 40 s earlier), which is inside the 60 s timing tolerance, so timing does not separate them. Consider both owners: XA Test Core Data Team and XA Test Messaging Team (both ownership NOT VERIFIED). CMON sends nothing.
Calculated by rule       Evidence that would separate them: a problem from a second source on one of them (F5, +1); an affected component that depends on only one of them (F2, +1).
```

Variants:
- **Close, not tied.** R-102 from both `mq-mon` and `os-agent` (F5 +1 for
  `xa-mq-07`): `xa-mq-07` leads with 7, `xa-core-db01` 6. Line: "Close:
  xa-mq-07 leads xa-core-db01 by 1 point (F5: reported by mq-mon and
  os-agent). Consider both owners: …". The separating-evidence line lists F5
  for `xa-core-db01` and F2.
- **Clear lead.** Margin of 3 or more: no "Tied" or "Close" line.
- **Started earlier, outranked (B-21).** A candidate that is a provider of
  the leading candidate and whose first problem is earlier than the leader's
  gets the line "Depends on alternative <X>, whose problem started <n> s
  earlier" on the leader. Points do not change.
- **Shared component (B-22).** When the shared-infrastructure observation
  fires (R4.8), the highest-ranked component of each affected application is
  listed with its owner.

**KPIs.**

| ID | KPI | Measurement (synthetic, Lara) | Baseline |
|---|---|---|---|
| RK-1 | Precision@1 and @3 | Held-out planted faults with known cause: planted cause ranked first, and within the first 3 | Today's ranking on the same set (roadmap section 1) |
| RK-2 | Owner coverage | Share of CALL situations where the planted cause's owner team is among the owners named on screen (leading, plus tied or close candidates) | Today: leading candidate's owner only, plus alternatives in rank order (R9.3) |
| RK-3 | Separation-line correctness | For every "would separate them" item, Lara adds that evidence and re-runs: share where the ranking separates as stated. Must be 100% | — |
| RK-4 | Wrong-team risk shown | Share of held-out V-CAT and shared-storage cases where the B-21 or B-22 line appears | Today: 0 (lines do not exist) |

**Acceptance criteria.**

| ID | Criterion |
|---|---|
| RC-1 | When the first two candidates have equal points, the "Tied" line names both, both scores, the tie-break key that decided the order, and whether the first-problem difference is within `lead_tolerance`. Both owners are named with their ownership status, and the line ends "CMON sends nothing". Test: the worked example. |
| RC-2 | When the margin is 1 or 2 points, the "Close" line names both candidates, the margin and the features that make up the difference, and names both owners. With a margin of 3 or more, neither line appears. Test: the two variants. |
| RC-3 | "Evidence that would separate them" lists only features (F1–F7) that are not yet earned and that would change the margin if earned. Each item is verified: adding that evidence and re-ranking separates the candidates as stated (RK-3). At most 3 items. |
| RC-4 | The B-21 line appears on a leading candidate exactly when an alternative is its catalogue provider and the alternative's first problem is earlier than the leader's. It states the difference in seconds. |
| RC-5 | The B-22 line appears exactly when the R4.8 shared-infrastructure observation fires. It lists one component per affected application (the highest ranked), with its owner and ownership status. |
| RC-6 | Display only (rule 7): points, ranking, roles, recommendations and the snapshot are byte-identical with the lines on or off. Every line carries one label, uses the R8.4 heading and forbidden-word rules, and is identical for 20 shuffles. Owners come only from the same country's catalogue (R10.2). |

**Needs sponsor approval or labels.** Lag profiles (F8, roadmap C3) and
learned weights (C4) need confirmed root causes from feedback (B-11, D9) and
Owner's D18. A probabilistic ranking (C5) needs Owner's decision.

### 1.4 Predictive intelligence (roadmap P1, P2, P3)

**Operator need.** Some problems come back at the same hour; some warnings
climb towards CRITICAL. The analyst wants to be warned early enough to
prepare. CMON must say so only from evidence it holds, never present a
pattern as a forecast, and say UNKNOWN when its data does not cover the
period.

**Staging.**

| Stage | What | Data | Status |
|---|---|---|---|
| 1.4-1 | **Escalating pattern** in the supplied alerts | Alerts CMON already loads | Proposed here (no new data) |
| 1.4-2 | **Recurrence** inside the supplied window (declared `coverage_start`, as in requirements.md worked example D) | Alerts CMON already loads | Proposed here (no new data) |
| P1 | Recurrence probability over weeks | 8–12 weeks of alert history and a retention rule (D14) | **Needs sponsor approval** (data CMON does not have) |
| P2 | Capacity and time-to-threshold | Metric series | **Needs sponsor approval** (SDN-7; data CMON does not have) |
| P3 | Precursor rules mined offline | Confirmed situations (feedback) | Needs labels (B-11) and approval as reference data |

Predictions never change a recommendation, tier or trigger (roadmap
section 4).

**Scenario.** A batch database's tablespace warning climbs from WARNING to
MAJOR in half an hour. The same warning has appeared around 01:00 on several
nights this week.

**Worked example.** XA; `xa-batch-db04` mapped to APP-BATCH-T, TIER3;
`coverage_start` 2026-03-05 00:00 UTC; `as_of` 2026-03-12 01:45 UTC.

| Alert | Time (UTC) | Source | Title (condition) | Severity |
|---|---|---|---|---|
| P-501 | 03-12 01:10 | db-mon | Tablespace usage high (`tablespace_usage_high`) | WARNING |
| P-502 | 03-12 01:25 | db-mon | Tablespace usage high | MINOR |
| P-503 | 03-12 01:40 | db-mon | Tablespace usage high | MAJOR |
| P-511 | 03-05 01:05 | db-mon | Tablespace usage high | WARNING |
| P-512 | 03-06 01:20 | db-mon | Tablespace usage high | WARNING |
| P-513 | 03-08 01:40 | db-mon | Tablespace usage high | MINOR |

(Each earlier alert has a linked recovery within 30 min, so each is its own
episode.) Expected lines on the P-501 to P-503 situation; the recommendation
stays MONITOR (Rule 3, MAJOR from one source):

```
Inferred, not confirmed  Escalating: severity rose WARNING -> MINOR -> MAJOR over 30 min (P-501, P-502, P-503). This is a pattern in past alerts, not a forecast.
Inferred, not confirmed  Recurring: episodes of tablespace_usage_high on xa-batch-db04 on 4 of the last 7 days (2026-03-05, 2026-03-06, 2026-03-08, 2026-03-12), first problem between 01:05 and 01:40 UTC. This is a pattern in past alerts, not a forecast.
```

Variants:
- `coverage_start` 2026-03-10 00:00 gives exactly: "Unknown: recurrence
  cannot be assessed: the supplied data covers 2 of the 7 days needed
  (coverage starts 2026-03-10 00:00 UTC)."
- P-502 MAJOR and P-503 MINOR (not monotone): no escalating line.
- The same alerts in XB on `xb-batch-db04`: XA unchanged; XB gets its own
  lines.

**KPIs.**

| ID | KPI | Measurement (synthetic, Lara) | Baseline |
|---|---|---|---|
| PK-1 | Early-warning lead time | Held-out planted escalations ending in CRITICAL: minutes from the first escalating line to the first CRITICAL of the same key; median and minimum | 0 min (no warning today) |
| PK-2 | False early-warning rate | Held-out sequences that plateau or recover: flags not followed by MAJOR or higher within 60 min ÷ sequences | First measurement |
| PK-3 | Recurrence precision and recall | Against recurrences (key, days) planted by Lara in a 7-day window | — |
| PK-4 | Honest UNKNOWN | Share of held-out short-coverage cases that give the UNKNOWN line, never "not recurring" | Must be 100% |

**Acceptance criteria.**

| ID | Criterion |
|---|---|
| PI-1 | An escalating line appears when, for one recurrence key (R12.28's key) in one country, the last 3 or more problem alerts within 60 min have non-decreasing severity and the last is at least 2 levels above the first. It lists the severities and alert IDs. Test: P-501 to P-503 yes; the non-monotone variant no. |
| PI-2 | A recurrence line appears when episodes of one key start on at least 3 distinct UTC days in the 7 days up to `as_of`, and the data covers all 7 days. It lists the days and the range of first-problem times. |
| PI-3 | With coverage under 7 days the line is the exact UNKNOWN text. |
| PI-4 | Lines are labelled INFERRED and end with "This is a pattern in past alerts, not a forecast."; none contains "will", "predict", "probability", "expected to fail" or a time to failure. |
| PI-5 | Display only (rule 7), including T8 and every other follow-up trigger. |
| PI-6 | Same-country data only; identical for 20 shuffles; no socket; no model. The parameters (3 alerts, 60 min, 2 levels; 3 of 7 days) are configuration shown in the report header. |

---

## 2. Further capabilities (after the core)

### 2.1 Explainable recommendations: why, why not, what would change it

**Operator need.** R9.2 and R9.8 give the rule and the nearest
counterfactual. Approvers also need the full "why not" in both directions, a
short list of single changes that would alter the result (each verified by
re-running the rules), what would **not** change it, and earlier decisions on
the same problem (roadmap SDN-4).

**Worked example.** XA, `as_of` 2026-03-12 03:20 UTC; `xa-card-app03` mapped
to APP-CARD-T, TIER2. E-301 03:10 apm-agent "Response time high" MAJOR;
E-302 03:14 apm-agent same, MAJOR; E-303 03:12 synth-probe "Login journey
slow" WARNING. The XA ledger holds record `R-E0` (2026-03-10) on
`xa-card-app03` / `response_time_high`: system MONITOR, decision MONITOR,
approved by `approver-q`. Expected:

```
Why this recommendation
  Calculated by rule  MONITOR, Rule 3: maximum severity MAJOR (E-301, E-302); MAJOR or higher reported by 1 source only (apm-agent).
Why not CALL
  Calculated by rule  Rule 1 not met: no CRITICAL problem alert.
  Calculated by rule  Rule 2 not met: MAJOR or higher from 1 source (apm-agent); 2 needed. E-303 (synth-probe) is WARNING, below MAJOR, so it does not count.
Why not NO ACTION
  Calculated by rule  Rule 4 not applied: maximum severity MAJOR is at or above WARNING.
What would change it
  Calculated by rule  1. A MAJOR or higher problem alert from a second source in the same group -> CALL (Rule 2).
  Calculated by rule  2. A CRITICAL problem alert -> CALL (Rule 1).
  Calculated by rule  3. Every problem alert at INFO or below -> NO ACTION (Rule 4).
What would not change it
  Calculated by rule  More MAJOR alerts from apm-agent alone: still 1 source at MAJOR or higher.
Earlier decisions on xa-card-app03 / response_time_high in XA (context only; does not change this recommendation)
  Calculated by rule  R-E0, 2026-03-10: system MONITOR, decision MONITOR, no override, approved by approver-q.
```

| ID | Criterion |
|---|---|
| EX-1 | Blocks in order: why; "Why not <level>" for every level above and below; what would change it; what would not change it; earlier decisions. Test: the worked example verbatim. |
| EX-2 | Each "what would change it" item is one change (one alert added, or severities capped), states the result and rule, and is verified by re-running the rules (KPI EK-1: 100%). At most 5, nearest first. For a Rule 1 CALL with the R14 checklist, it lists each FAIL or UNKNOWN check and what would make it PASS, and says only all seven PASS gives MONITOR under Rule 1R, never NO ACTION. |
| EX-3 | Earlier decisions: same country, resource and condition, APPROVED, newest first, at most 5, from the ledger, marked "context only"; they change neither the recommendation nor the snapshot. |
| EX-4 | Display only (rule 7); one label per line; R8.4 and R3.18 word rules; no socket; identical for 20 shuffles. |

**Needs sponsor approval:** prose drafted by a language model (A2, D7).

### 2.2 CMON assistant answering from CMON's own results (roadmap AS-0, SDN-3)

**Operator need.** Ask "which situations need a call?" and get the answer
with its evidence, from CMON's own report and ledger for that country only,
with no action taken. The deterministic version (AS-0: fixed question
catalogue, exact keyword matching, answers built only from existing
statements) fits today's constraints. **Free text with a local model needs
sponsor approval** (D7, ADR-007, SDN-3, SDN-9).

**Worked examples (AS-0, XA server, section 1.2 data).** "Which situations
need a call in XA now?" → "Calculated by rule: 1 situation recommends CALL
ADMINISTRATOR in XA at 2026-03-12 03:10 UTC: S-N1 (Rule 1: CRITICAL N-101,
N-102, N-103 on xa-core-db01). Synthetic test result." "Will xa-core-db01
fail again tonight?" → "CMON cannot answer this from its own results. It
makes no forecasts." The XB situation's ID → "No situation with that ID in
XA." (identical to an ID that exists nowhere). "Approve R-E0" → "The
assistant cannot take actions. Use the controls on the record."

| ID | Criterion |
|---|---|
| AS-1 | Every answer line equals, character for character, a statement in that country's report or ledger rendering, or a fixed catalogue text (grounding rate 100%). |
| AS-2 | Another country's ID gets the same answer as an ID that exists nowhere and is logged per R2.8 (b). An action request gets the fixed text, and the ledger length is unchanged. |
| AS-3 | No socket beyond the local server's response; no model loaded; identical answers for identical data; routes country-scoped (R10.13); R8.4 and R3.18 word rules. |

---

## 3. Operational workflows, end to end

### 3.1 Who is involved

| Person | Role in CMON | What they need at 3 a.m. |
|---|---|---|
| NOC analyst | Works situations, calls the administrator, prepares and submits decision records | "Is there a CALL, who do I call, how much must I read?" |
| Shift lead | Approves or returns records (four-eyes), hands over to the next shift | "What is waiting for me, what is blocked and why?" |
| Country technical team (on call) | Receives the analyst's call, outside CMON | The right first contact and the evidence the analyst read |
| Bank incident management | Owns the incident and its closure (SD-4) | The approved CMON decision without re-keying errors |

### 3.2 The approved flow and where work repeats

| # | Stage | Who | Current delivery | Requirements | Manual or repeated step found |
|---|---|---|---|---|---|
| 1 | Alert intake | System | Alerts loaded per country, classified, grouped; lifecycle at `as_of` | R1, R10.1, R10.6 | New or changed situations are found by looking; no requirement says whether the view marks changes. **To confirm with Nour (UX-1)** → WF-2 |
| 2 | Situation | System | Correlation, tier, missing information, nine headings | R8, R9.10–R9.12, R3.1 | Affected applications are found by opening every situation → WF-1 (section 1.2). Tools naming the same server differently produce separate situations → section 1.1-A |
| 3 | Recommendation | System | Rules 1–4 and 1R; explanation with nearest counterfactual | R9.1–R9.3, R9.8, R14 | Tied or close candidates look like a clear lead → section 1.3 |
| 4 | Call | Analyst | Reads the INFERRED contact and ownership status, calls outside CMON, records the call (time, free-text note) | R3.12, R9.3, R15, SD-1, SD-5 | Who was called is only in the note; the approver reads it from prose. **Not changed** (3.4); VK-3 uses a proxy |
| 5 | Open record | Analyst | Accepts or rejects each correlated group | R4.9 | None; each group decision is evidence (kept on purpose) |
| 6 | Review | Analyst | Tier A, B, C; one action per eligible class; CRITICAL and ineligible alerts individually | R3.2–R3.4, R13, R16, SD-10 | Re-review after a tier raise (R3.8, R13.10) and of carried group-reviewed alerts in a follow-up (R12.14). **Kept**: they stop approval of evidence nobody looked at under the current risk |
| 7 | Decide | Analyst | System recommendation pre-selected; reason for an override; downgrade forces tier C | R3.5, R3.13 | Reasons are typed each time. **Not changed** (3.4) |
| 8 | Submit and approve | Analyst, shift lead | Approval view, 15 elements on one screen; approval blocked by new alerts, a tier raise or a new trigger | R2.9, R3.15, R3.17, R12.15 | The shift lead opens each pending record to see whether it is blocked and whether they may approve it; analysts find returned records by looking → WF-3, WF-4 |
| 9 | Follow-up | System, analyst, shift lead | Approved record never changes; material new evidence opens a DRAFT follow-up | R12, SD-4b, SD-8 | Every follow-up, including "Lower than at approval" only (D5 adds about one per approved situation that fully recovers, R12.31), takes the full cycle. **Kept**; Lara measures the volume (VK-6) |
| 10 | Handover to the bank incident system | Analyst | Re-enters the decision in the bank system by hand, then records the bank reference | R3.16, R1.9, SD-4 | Double keying of record ID, decision, alert IDs, approver and call time → WF-5 |
| 11 | Shift handover | Shift lead | **No requirement covers it** | — | No list of open work for the incoming shift → WF-6 |

### 3.3 Proposed views next to the workflow (later phase; Owner decides, W6f-E1)

Each is read-only and per country, computed from the existing report or
ledger, writes no ledger entry, and changes no workflow step.

| ID | Repeated step it removes | Requirements touched | Proposal | Safeguard |
|---|---|---|---|---|
| WF-1 | Opening every situation to see affected applications | R4.1, R4.4, R9.9 | Application view (section 1.2) | R9.9 impact rule; no cross-country row (R10.7) |
| WF-2 | Finding what changed by looking | R3.8 | "New or changed since <time>" marker, where the time is the analyst's last view of that country, kept in the browser | Only adds a marker; hides or reorders nothing |
| WF-3 | Opening each pending record to see blocks and eligibility | R3.15, R3.17, R12.15, R2.9 | Approval queue: each PENDING_APPROVAL record with tier, system recommendation, decision and override direction, "Call already placed at HH:MM", age, "blocked: <reason>", and "You may not approve: you prepared this record" when R2.9 excludes the typed name | Not an approval: approve only in the approval view (R3.15); no bulk approve; R2.9 still checked on approve |
| WF-4 | Finding returned records by looking | R2.3, R3.17 | "Returned to analysts" list with the return comment and the alert IDs to review | Comments never cut silently |
| WF-5 | Double keying into the bank incident system | R3.16, R1.9, SD-4 | Fixed-format handover summary with a "Copy" control on APPROVED records; no network | CMON closes nothing and sends nothing |
| WF-6 | No list of open work at shift change | R2.6 | Shift handover view: DRAFT and RETURNED records, PENDING_APPROVAL with block reasons, open follow-ups with codes, calls on records not yet approved, APPROVED records without an external reference | Read-only; one country |

**Worked example for WF-5 (synthetic).** Record `R-W1`, XA, approved
2026-03-12 03:40 UTC by `shift-lead-b`, submitted 03:31 by `analyst-a`,
situation S-N1 with N-101 to N-105 (section 1.2), call recorded at 03:06 by
`analyst-a` with the note "called XA Test Core Data Team". The summary is
exactly these lines, where `<n>` and `<12 hex>` are the stored values the
test compares with the ledger:

```
CMON decision record R-W1 (XA) - synthetic test result
Decision: CALL ADMINISTRATOR (system: CALL ADMINISTRATOR, Rule 1; no override)
Approved: 2026-03-12 03:40 UTC by shift-lead-b; submitted: 2026-03-12 03:31 UTC by analyst-a
Situation: S-N1; 5 alerts: N-101, N-102, N-103, N-104, N-105
Customer impact: OBSERVED: N-104 txn_failure_rate 8 (threshold 5)
Administrator call: 2026-03-12 03:06 UTC by analyst-a; note: called XA Test Core Data Team
Probable root cause candidates (INFERRED, not a verified cause): leading xa-core-db01
Ledger: XA chain, approved entry seq <n>, hash <12 hex>
CMON sends nothing. Incident closure stays in the bank incident management system.
```

| ID | Criterion |
|---|---|
| WF-3.1 | Three XA records PENDING_APPROVAL: one blocked by new alert XT-3 (R3.17), one by a tier raise A→C, one not blocked. The queue shows three rows with "blocked: new alert XT-3 since submission", "blocked: tier raised from A to C since submission", and no block text. An XB record never appears on an XA server. There is no approve control. |
| WF-3.2 | For a record that `analyst-z` class-reviewed, the queue shows "You may not approve: you prepared this record" to the typed name "Analyst Z" (R2.9 normalisation); approving in the record view is still refused and logged (R2.8 a). |
| WF-5.1 | The summary has exactly the worked example's lines in order. The seq and the first 12 hex characters of the hash equal the stored `approved` entry. A non-APPROVED record has no summary. A text search finds none of "root cause is", "confirmed cause", "closed". Generating it twice gives byte-identical text, adds no ledger entry and opens no socket. |
| WF-6.1 | The XA shift handover view lists the six kinds of item in WF-6, each with record ID, status, age and actor of the last action, all from the XA ledger; no XB record; viewing adds no ledger entry. |
| WF-all | For WF-1 to WF-6, the ledger length and every status are unchanged by any number of views, and the routes are country-scoped and absent on unscoped servers (R10.11, R10.13). |

### 3.4 Considered and not proposed (they would change an approved step)

| Idea | Why not | Instead |
|---|---|---|
| Structured "who was called" field in `record_call` | Changes the call step and its ledger payload (SD-10: no redesign) | VK-3 measures the rank of the correct owner in CMON's suggestions; the note stays |
| Override-reason picklist | Changes the decide step and the `submitted` payload | Free text, as approved |
| Lighter path for follow-ups with only D codes | Changes four-eyes on follow-ups | Full cycle kept; Lara measures VK-6 so Owner can see the cost |

---

## 4. KPI framework for the CMON value case

### 4.1 Reporting rules

1. Every figure is per country and tagged with its environment (R6.2). On
   synthetic data the tag is "synthetic test result", and the report carries
   the heading "Synthetic test result: shows that the measurement works, not
   the value of CMON".
2. No figure is summed across countries (R10.7).
3. **Synthetic results are never presented as real value.** No synthetic
   figure is expressed as hours, FTE, money, "saved" or "reduced by" in a
   sponsor or stakeholder document. A saving is claimed only against a D10
   baseline from a pilot with the same team, country and environment (R6.3;
   `verified_hours_saved` refuses otherwise).
4. Generators decide most synthetic numbers (for example the duplication
   rate). A synthetic KPI shows that the mechanism behaves as specified, not
   what a bank shift would see.
5. No value targets here. Only the guard metrics (4.3) have targets, which
   follow from hard rules. Value targets are for Owner (W6f-E3).
6. Held-out data is written by Lara and not shown to developers before the
   run.

### 4.2 Value KPIs

| ID | KPI | Precise definition | Data source | Measurement on synthetic data (Lara) | Baseline | Measurable today? |
|---|---|---|---|---|---|---|
| VK-1 | Alert reduction | AR_g = 1 − (problem groups ÷ problem alerts); AR_s = 1 − (situations holding a problem group ÷ problem alerts). Recovery alerts excluded (R1.5). Not reported if G-1 or G-2 fails | `metrics.py` `problem_alerts`, `problem_groups`; report situations | Demonstration and held-out sets, per country, with dataset name. Example: 12 problem alerts, 3 groups, 2 situations: AR_g 0.75, AR_s 0.83 | (a) no grouping: 0; (b) PR #1 grouping on the same data (R1.14 amended) | AR_g yes; AR_s needs the situation count in the metrics output |
| VK-2 | Review actions saved | Per record, up to its last `approved` entry: B = alert IDs in the record at that submission (one action per alert, PR #1); A = `reviewed` entries marking alerts reviewed + `group_reviewed` entries (group and class actions), **including re-reviews** after returns and tier raises. Report A, B, B − A and A ÷ B per record, plus per-country totals; follow-ups separately | Ledger | Scripted walkthroughs doing the minimum actions the rules allow (demonstration; V-FU; worked example C at 8 actions under SD-10). Example: 8 alerts, one class action covering 5, 3 individual reviews: A 4, B 8, B − A 4. Actions, not time | B | Partly: A from `metrics.py`; B needs the record's alert count at submission (AQ-8) |
| VK-3 | Time to correct contact | Full form: minutes from a CALL situation's first problem alert to the call of the correct owner team. **Not measurable from the ledger**: who was called is only in a free-text note, and a structured field would change the call step (3.4). **Measured instead, CR:** rank of the correct owner in CMON's suggested contacts (R9.3), "not listed" counted separately. Correct owner on synthetic data: owner team of the planted fault component in Lara's oracle | Report contacts; oracle | CR on every CALL situation of the demonstration and held-out sets, as a rank distribution; RK-2 for tied and close candidates | Pilot: D10 ticket timestamps for the full form | CR yes |
| VK-4 | False-grouping rate | FG_g = groups with alerts of 2 or more planted incidents ÷ groups. FG_s = situations with groups of 2 or more independent planted incidents ÷ situations with 2 or more groups. FG_c = class actions covering an alert the oracle marks materially different ÷ class actions (SD-7, SD-10, R16.4). Over-splitting OS = planted incidents spread over more than one situation ÷ planted incidents. A two-country group or situation is a hard-rule FAIL (G-2), not a rate | Report; oracle labels | Held-out sets (V-ACK and her own), labels written before the run | FG_g = 0 and FG_c = 0 (safety). FG_s and OS: first measurement | Needs oracle labels (QA) |
| VK-5 | Recommendation accuracy against analyst decisions | RA = approved records whose decision equals the system recommendation referenced by the `approved` entry (`system_recommended_seq`, R2.4 c) ÷ approved records; upward and downward overrides and per rule. **On synthetic data** decisions are scripted, so RA is circular and not reported as accuracy; Lara reports RO = situations whose system recommendation equals her blind expected recommendation ÷ situations, with a 3×3 confusion table | Ledger; oracle | RO on demonstration and held-out sets | Pilot RA. Agreement is not correctness (automation bias); correctness needs approved feedback (R5 deferred, D9) | RO yes; RA from existing fields |
| VK-6 | Follow-up volume | FV = follow-up records ÷ approved records, per country, by trigger code (T1–T8, D1, D2, D5, D6, D7); share with only D codes; VK-2 A per follow-up | Ledger (`follow_up_required`, `follow_up_trigger`) | V-FU sequences and the five R12.31 figures (corrected by §9.9: V-RECUR 1 through T4; V-IMPACT-HI 0; Lara's new T2 sequence 1), next to VK-2 (R16.4) | R12.31 estimates (QA overrides) | Yes, after W7b-1 |

Capability KPIs (XK, DK, RK, PK, EK) sit with their capabilities in sections
1 and 2 and follow the same rules.

### 4.3 Guard metrics (any value claim is void if one fails)

| ID | Guard | Definition | Target |
|---|---|---|---|
| G-1 | Evidence preserved | Input alert IDs in exactly one group ÷ input alert IDs (R1.10) | 100% |
| G-2 | Country separation | Groups, situations, records, views, reference lookups, answers or figures with more than one country | 0 |
| G-3 | Escalation never delayed | `record_call` attempts refused because of status, review, approval or follow-up (R3.12, R12.30, SD-1, SD-10) | 0 |
| G-4 | Four-eyes held | Approvals accepted where the approver initiated, prepared or submitted the record (R2.9) | 0 |

---

## 5. Out of scope

- Anything in the current delivery (Increment 2). Any change to an existing
  criterion, decided SD, review limit, tier rule, recommendation rule or
  follow-up trigger.
- Any change to an approved workflow step (3.4).
- The CRITICAL grouping study (FC-1, future candidate only).
- Automatic actions of any kind; cross-country totals (R10.7).
- LLM or SLM use, network integration, history stores and metric feeds,
  except as listed for Owner.
- Visual design (Nour, UX-1).

## 6. Questions for Adam (feasibility)

| # | Question |
|---|---|
| AQ-1 | §9.10 (W5g): when it lands I will re-align sections 1.1–1.4. Please say there which of XC, DM, RC and PI you accept, change or reject, so Lara's criteria come from one source. |
| AQ-2 | 1.1-A: does L3 "same component" already link two groups on one component that arrive under different resource names once both resolve, or does the link code compare raw resource IDs? Is exact-after-lower-case-and-trim the right alias match? |
| AQ-3 | AH-1: "a direct provider is IMPAIRED or DEGRADED". Providers are components, states are per application. Is the provider's state that of its own application(s), or a component-level state? Row 3 of 1.2 assumes the provider component counts as IMPAIRED when it has an ONGOING MAJOR or higher episode. |
| AQ-4 | AH-1 operator text: may HEALTHY be shown as "No problem evidence; all sources reporting", with `HEALTHY` kept as the API value (SDN-10)? |
| AQ-5 | 1.3: are my F1–F7 points for worked example 1.3 right (in particular F2 = 1 for both providers, and F3 for `xa-mq-07` at 40 s)? Can "evidence that would separate them" be generated by re-ranking with one added alert, so each item is verified by construction? |
| AQ-6 | 1.3: what margin should count as "close"? I propose 1–2 points, matching the R8.9 threshold of 3 for "strong rule support". |
| AQ-7 | 1.4: is `coverage_start` available for every dataset, or only for inputs like worked example D? Should the escalating pattern become the first built-in P3 precursor rule, or stay separate? |
| AQ-8 | VK-2: is the record's alert count at each submission readable from the `submitted` payload, or derivable from the ledger without a payload change? |
| AQ-9 | Rule 7: can every display here be kept out of the assessment snapshot, so none writes R2.4 (d) entries or fires SD-8 triggers? |
| AQ-10 | `metrics.py` keys `calls_per_situation` on the `correlation_accepted` entry. A follow-up opened by `cmon-system` may have none, so its calls count under "record <id>". Intended? (Flag for Omar and Lara.) |

## 7. Decisions for Owner

Adam's SDN-1 to SDN-10 (intelligence-roadmap.md section 7) already cover the
roadmap direction, Phase A, the assistant, decision history, model work,
learning, metrics data, the pilot and application health. I do not repeat
them. My positions: I support SDN-2 with sections 1.1–1.4 inside Phase A,
because none of them needs a model or new data; I support SDN-3 (AS-0 first)
and SDN-4; on SDN-10 I agree that UNKNOWN must be shown, and ask only for the
operator wording in AQ-4. New items from this document:

| # | Decision | My recommendation |
|---|---|---|
| W6f-E1 | **SPONSOR DECISION NEEDED.** Add the read-only workflow views WF-1 to WF-6 to the Phase A list (SDN-2)? None changes an approved step | Yes for WF-1, WF-3 (approval queue), WF-5 (handover summary) and WF-6 (shift handover). They remove the most repeated work at 3 a.m. |
| W6f-E2 | **SPONSOR DECISION NEEDED.** Automatic handover to the bank incident system (a network integration) instead of the copyable summary (WF-5)? | Not now. Copyable summary first; integration only on the production track after a security review |
| W6f-E3 | **SPONSOR DECISION NEEDED.** Value targets for VK-1 to VK-6, and confirmation that synthetic figures go to stakeholders only under "synthetic test result", never as savings | Confirm the labelling rule now; set targets only after the D10 baseline exists |

Abd (Business Analyst), W6f
