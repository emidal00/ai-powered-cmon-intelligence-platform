# Monitoring Intelligence and Defined Alerts: business reassessment

Status: **ASSESSMENT ONLY.** This document asks for no code, no model and no
change to any monitoring tool.

This is Abd's business side. Adam's
[architecture-reassessment.md](architecture-reassessment.md) is abbreviated
**AR**. I map to his IDs (MC-1 to MC-11, M-1 to M-6, AC-MI-1 to AC-MI-9,
G-MI-1 to G-MI-8, MQ-1 to MQ-7) and do not restate them. The Owner's
clarification is recorded verbatim in sponsor-decisions.md, History,
2026-12-23.

Author: Abd (Business Analyst). Synthetic data only: country XA, `xa-mi-*`
hosts (not in the demonstration scenario), documentation-range IPs, synthetic
rule IDs.

**Update, 2026-12-23 (second Owner entry in sponsor-decisions.md History).**
- Decided: MQ-1, MQ-2, MQ-4 (governance), MQ-5 (rule ID optional) and MQ-7.
- MQ-3 is to be reassessed; MQ-6 is superseded by decision 6.
- §10 completes this assessment for those decisions.
- OQ-MI-5 and OQ-MI-7 stay **open** (now BQ-8 and BQ-9).
- OQ-MI-2 is answered by the latest 2026-12-23 entry (§11.1).
- §11 adds the pilot criteria, feedback auditability and the full list of
  open business questions (BQ-1 to BQ-26).

## 0. Verdict

1. **Engine:** classification is optional. I verified this independently and
   agree with AR §1.1 (§1 below). Defined Alerts are not a prerequisite for
   Alert Intelligence; they do not exist in the engine.
2. **Documents:** four places conflate CMON's condition dictionary with the
   bank's Defined Alerts, or make classification a gate (§2, CF-1 to CF-4).
3. **Defined Alerts** have no home yet. I agree with AR: an independent,
   per-country P1 source that the core never loads (MQ-1, MQ-2).
4. **The nine finding types** map onto MC-1 to MC-11. Three business additions
   are proposed: a schedule blind spot, an over-severity direction, and a
   deterministic enhancement count. There are three small disagreements (§7).
5. **Defaults:** I accept all five of Adam's proposed defaults from the
   business side, two with conditions (§6).

## 1. Classification in the engine: verified

I read the code independently and did not run it. The result matches AR §1.1:
- **Grouping:** without a `condition_id`, alerts are grouped by title tokens
  (`grouping.py` docstring, `classify.py:121–136`).
- **Correlation:** reads only catalogue mapping, severity, time and path
  (`correlation.py:254–275`).
- **Prerequisite:** correlation needs **catalogue mapping**, not
  classification.

One business addition to AR §1.1: classification also changes **review
effort**. An UNCLASSIFIED alert, or an unmatched condition, blocks tier A
(`review.py` lines 10–12 and 212). An UNCLASSIFIED alert is never
class-eligible (R13.2). Missing classification therefore means more review and
never less evidence. This is approved behaviour and stays unchanged.

## 2. (a) Conflation and prerequisite wording in current documents

Terms as in AR §1.2 (MQ-1): **condition dictionary** (CMON's) and **Defined
Alerts** (the bank's tools). The table extends G-MI-5 to specific lines.

| # | Place | Problem | Proposed correction (text only) |
|---|---|---|---|
| CF-1 | `kb-domains/phase1-dictionary-example.txt` line 12 and the §3 heading | "alert definitions" means dictionary conditions | "dictionary conditions (CMON's condition dictionary)" |
| CF-2 | Same file, line 21, column "Defined alert" | P1-004 shows "none", which reads as "no monitoring rule". The tool fired, so a rule exists; there is only no CMON condition | Rename the column to "Dictionary condition" |
| CF-3 | `ai-capabilities/revised-business-inputs.md` AC-KI-4, and `revised-architecture.md` OQ-8 ("accept as the pilot-entry bar") | "At least 90% of alert volume classified" as a **pilot gate** makes classification a prerequisite | Keep "at least 95% of alerting resources mapped" as the gate, because correlation needs it. Report "classified" as a KPI with no gate (OQ-MI-2). I will amend my own document after the Owner answers |
| CF-4 | `kb-domains/business-fields.md` §1 and Q1 | "Alert Dictionary" = `DICT-*`, with no mention of Defined Alerts. This invites the reading that it **is** the monitoring configuration | Add: "explains alert conditions; the bank's monitoring configurations are a separate source, Defined Alerts (MI)". Q1 is answered by MQ-1 |

`revised-architecture.md` (G-MI-8) and `revised-business-inputs.md` §1.1 also
lack a "Defined Alerts: MISSING" row. That is a gap, not a conflation.

**Existing fields to reuse, not duplicate:**
- `components[].monitored_by` is the **declared** coverage. It is used today
  by M2 (`intelligence.py:1501–1504`) and by MC-3.
- `sources.json` intervals give tool-level silence. They are used today by M3
  (`intelligence.py:1512–1523`) and are the precondition of MC-4.

A finding never overwrites either file.

## 3. (b) Business fields of a Defined Alert record

I adopt AR §1.3's record and names. These are the business additions, all
optional unless marked:

| Field | Req. | Why the business needs it | Example (synthetic) |
|---|---|---|---|
| `definition_id`, `source`, `tool_rule_id`, `target{resource_id, hostname, ip, group_ref}`, `check{metric, operator, threshold, unit, duration_minutes}`, `severity`, `enabled`, `schedule`, `condition_id` (optional), `last_modified`, `owner_team` | Req. as in AR (`condition_id` optional) | — | AR §1.3 |
| `check_type` | Req. | `availability`, `heartbeat`, `threshold`, `state`, `log_pattern`, `synthetic_transaction`. MC-2 needs "member-health check" and MI-2 needs "liveness"; both can be recognised without a `condition_id` | `availability` |
| `tool_severity` | Req. | The tool's own label, kept verbatim next to the CMON `severity`, so owners recognise their rule | `"P3"` |
| `levels[]` | Opt. | Warning and critical levels on one rule, as `{threshold, severity}` | `[{80, "WARNING"}, {95, "CRITICAL"}]` |
| `threshold_type` | Req. for thresholds | `static`, `dynamic_baseline` (tool-computed), `schedule_based`. The Owner: "Thresholds are dynamic and application-specific." A tool-dynamic rule is never judged against a static number | `static` |
| `schedule` (structured) | Opt. | Active or suppressed windows in UTC, for MI-2 | `{suppressed: [{days: "Mon-Sun", from: "00:00", to: "06:00"}]}` |
| `operational_context` | Opt. | The owner's stated reason for the setting. Always quoted in findings (Owner: "consider operational context") | `"Higher CPU expected 01:00–04:00 during batch"` |
| `change_ref` | Opt. | Joins to the P3 change calendar | `CHG-XA-0815 (synthetic)` |
| `notification_target` | Opt. | Team or queue; personal-data check applies | `XA Apps Support queue` |
| `last_modified_by_role` | Opt. | A role, never a name | `monitoring engineer` |
| Snapshot header | Req. | `snapshot_id`, `exported_at`, `source`, `country`, hash. Findings cite it | `XA-DA-3` |

**Synthetic snapshot used in §4.** XA-DA-3, analysis window 2026-10-01 to
2026-12-20:

| ID | source | target (resolved) | check_type / metric | threshold | severity | enabled / schedule | last_modified |
|---|---|---|---|---|---|---|---|
| DA-XA-01 | os-agent | xa-mi-app-04 (hostname) | threshold / cpu | > 70, 5 min, static | WARNING | yes | 2023-02-01 |
| DA-XA-02..04 | os-agent | xa-mi-web-01, -02, -03 (one LB group) | threshold / disk | > 85, > 85, > 95 | MAJOR, MAJOR, MINOR | yes | 2026-06-01, 2026-06-01, 2025-01-15 |
| DA-XA-05, 06 | db-mon, apm-agent | xa-mi-db-05 | availability | — | CRITICAL | yes | 2026-03-01 |
| DA-XA-07 | db-mon | xa-mi-db-06 | availability | — | CRITICAL | yes | 2025-09-01 |
| DA-XA-08 | os-agent | xa-mi-batch-01 | availability / process | — | MAJOR | suppressed 00:00–06:00 UTC | 2025-11-20 |
| DA-XA-09 | net-mon | 192.0.2.77 (unresolved) | availability / ping | — | MAJOR | yes | 2022-08-01 |
| DA-XA-10 | svc-mon | xa-mi-pay-01 (TIER1, customer-facing) | availability / http | — | MINOR | yes | 2024-11-05 |
| DA-XA-11 | os-agent | xa-mi-rpt-02 (TIER3) | threshold / disk | > 80 | CRITICAL | yes | 2026-01-10 |

Catalogue facts used in §4:
- `xa-mi-db-02` (TIER1) has no definition.
- `xa-mi-pay-01 -[authenticates_via]-> xa-mi-auth-01`, and auth-01 has no
  definition.
- The batch application states its window as 01:00–04:00 UTC.
- `xa-mi-db-05 -[stores_in]-> xa-mi-stor-02`, and stor-02 has no definition.

## 4. (c) The nine finding types mapped to AR

Rules, confidence bases, the finding record and the global criteria are AR's
MC table, AR §2.4 and AC-MI-1 to AC-MI-9. I add the operator need, the worked
example with its exact expected finding, and any business criterion beyond
AR. Each finding carries AR's five fields. Below I give the values that differ
per example.

| # | Owner's finding type | AR check | Business view |
|---|---|---|---|
| MI-1 | Missing monitoring coverage | **MC-1**, with MC-3 for `monitored_by` gaps | Agree |
| MI-2 | Potential blind spots | MC-2 (redundancy member health); M-5 (inventory, P4) | **Addition:** schedule blind spot (MC-12, proposed) |
| MI-3 | Inappropriate or outdated thresholds | **MC-6** (noisy), MC-9 (age), M-4 (values), M-6 (ML) | **Condition** on MC-6 wording (§7, D-3) |
| MI-4 | Inconsistent configurations | **MC-8**, MC-3 | Agree |
| MI-5 | Redundant monitoring | **MC-7** | Agree |
| MI-6 | Ineffective or silent definitions | **MC-4**, **MC-5**, MC-9 (orphans) | Agree |
| MI-7 | Missing dependency monitoring | **MC-2** | Agree. Business ordering: nearest provider first |
| MI-8 | Severity and criticality misalignment | **MC-11** | **Addition:** the over-severity direction (§7, D-2) |
| MI-9 | Enhancement opportunities | AR "derived" list; ML in AR §2.3 | **Addition:** deterministic count (MC-13, proposed) |
| — | (not in the Owner's list) | MC-10 undefined firing | Agree. It belongs to "inconsistent configurations": the defined set is incomplete |

### MI-1 → MC-1: missing coverage

- **Operator need:** a monitoring owner sees which catalogued components of an
  application have no enabled rule before an outage shows it.
- **Example:** `xa-mi-db-02` (TIER1 database), with `monitored_by: [db-mon]`
  and no definition in XA-DA-3.
- **Expected finding:** MC-1, MEDIUM.
  - Evidence: "no enabled definition resolves to xa-mi-db-02 (XA-DA-3);
    catalogue XA-CAT-2 lists it in APP-XA-MI"; "0 alerts in 81 days".
  - Impact: potential, TIER1, customer-facing service BS-XA-MI.
  - Missing information: "Defined Alerts for apm-agent not provided";
    "inventory not yet available (P4)".
  - Recommendation: `add_monitoring`, "Confirm whether xa-mi-db-02 is
    monitored by a tool not exported; if not, consider an availability check."
- **Business criteria:**
  - MI-1-B1: the example gives exactly one MC-1 finding, plus one MC-3 finding
    (db-mon is listed in `monitored_by` but has no rule).
  - MI-1-B2: an unmapped resource that sends alerts never becomes MC-1. It
    stays visible in Alert Intelligence and in the mapping KPI.

### MI-2 → MC-2, plus proposed MC-12: blind spots

- **Operator need:** rules exist but cannot see a failure when it matters.
- **Proposed MC-12 rule:** every enabled definition on a component is
  suppressed during a **stated** operating window of that component.
  - The window comes from `operational_context`, the application owner
    (OQ-MI-5), or P3.
  - Without a stated window, there is no finding.
- **Example:** DA-XA-08 is suppressed 00:00–06:00 UTC, and the batch window is
  01:00–04:00 UTC.
- **Expected finding:** MC-12, HIGH.
  - Evidence: "overlap 3 h = 100% of the stated window; DA-XA-08 is the only
    definition on xa-mi-batch-01".
  - Impact: potential, TIER2 batch failure unseen until morning.
  - Missing information: "no change_ref or operational_context for the
    suppression".
  - Recommendation: `review_definition`, "Review whether the suppression
    should exclude the batch window. The current schedule is unchanged."
- **Business criteria:**
  - MI-2-B1: the example gives exactly this finding.
  - MI-2-B2: no stated window means no finding (0 tolerated).
  - MI-2-B3: a window covered by another enabled definition means no finding.
  - MC-2's redundancy part follows AC-MI-4.

### MI-3 → MC-6, MC-9, M-4, M-6: thresholds

- **Operator need:** rules that fire constantly and clear by themselves teach
  analysts to ignore alerts. CMON flags them for review and never proposes a
  universal number.
- **Example:** DA-XA-01 over 30 days: 140 alerts (4.7 per day, under the
  20-per-day default) in 38 episodes; 36 of 38 recover within
  `transient_max`, which is 95%, above the 50% default. All 38 related
  records are MONITOR or NO ACTION, with 0 calls.
- **Expected finding:** MC-6, HIGH (counted).
  - Evidence: the counts, with episode and record IDs; "threshold > 70,
    5 min, static, unchanged since 2023-02-01".
  - Impact: noise. 38 review actions with no action needed. This is a cost,
    not a customer impact.
  - Missing information: "no observed values or metrics (SDN-7)".
  - Recommendation: `review_threshold`, "Review the threshold or duration
    against normal load for this application."
- **Business criteria:**
  - MI-3-B1: the example gives exactly "38 episodes, 36 of 38 within
    transient_max, 0 calls".
  - MI-3-B2: if any related record had a CALL or an administrator call, the
    recommendation kind is `review_definition`, not `review_threshold`, and
    the CALL records are cited (D-3).
  - MI-3-B3: no numeric threshold appears in any recommendation before M-4
    or M-6 pass their gates.
  - MI-3-B4: MC-9 age alone (365 days) reads "review due; no evidence of a
    problem", LOW.

### MI-4 → MC-8 and MC-3: inconsistent configurations

- **Example:** web-01 and web-02 are set to disk > 85 MAJOR; web-03 to > 95
  MINOR (one LB group).
- **Expected finding:** MC-8, MEDIUM.
  - Evidence: all three values with their IDs.
  - Impact: potential. Web-03 may fill up unnoticed, reducing pool redundancy.
  - Missing information: "no operational_context on DA-XA-04".
  - Recommendation: `review_definition`, "Align, or record the reason."
- **Business criteria:**
  - MI-4-B1: the example gives one finding naming all three.
  - MI-4-B2: the same role in **different** applications is never compared.
  - MI-4-B3: a stated `operational_context` is quoted, and confidence becomes
    LOW.

### MI-5 → MC-7: redundant monitoring

- **Example:** DA-XA-05 and DA-XA-06 on db-05 have 6 of 6 episodes co-firing
  within 1 min.
- **Expected finding:** MC-7, MEDIUM, `consolidation_candidate`.
  - Missing information: "whether the apm-agent check is an intended
    independent path check".
- **Business criteria:**
  - MI-5-B1: the example gives "6 of 6".
  - MI-5-B2: different `check_type` is never redundant.
  - MI-5-B3: multi-source evidence in Alert Intelligence (F5, Rule 2) is
    unchanged (AC-MI-1).

### MI-6 → MC-4, MC-5, MC-9: silent, ineffective and orphan definitions

- **Example (MC-5):** on 2026-11-02 from 02:10 to 02:40 UTC, apm-agent
  reported `xa-mi-db-06` unreachable (MI-201 to MI-207, CRITICAL; the record
  was approved with CALL). DA-XA-07 (db-mon availability, enabled) did not
  fire, while db-mon heartbeats continued.
- **Expected finding:** MC-5, MEDIUM.
  - Evidence: 7 alert IDs, the record ID and the heartbeat times.
  - Missing information: "confirmed root cause not available (P2)".
  - Recommendation: `review_definition`, "Test DA-XA-07 against a controlled
    failure."
- **Example (MC-9 orphan):** DA-XA-09 targets 192.0.2.77, which is not in
  XA-CAT-2. HIGH. Recommendation: "Map the address or review for retirement."
- **Business criteria:**
  - MI-6-B1: MC-4 text says "not proven to work", never "broken".
  - MI-6-B2: a definition suppressed during the episode is not MC-5; it may
    be MC-12.

### MI-7 → MC-2: missing dependency monitoring

- **Example:** `xa-mi-pay-01 -[authenticates_via]-> xa-mi-auth-01`, and
  auth-01 has no rule. M2 was raised for auth-01 in 2 incidents.
- **Expected finding:** MC-2, HIGH.
  - Evidence: the path, plus the 2 record IDs with M2.
  - Impact: potential, TIER1 customer-facing payments.
  - Recommendation: `add_monitoring`, "Consider an availability or synthetic
    login check."
- **Business criteria:**
  - MI-7-B1: findings are ordered by hop distance, then criticality.
  - MI-7-B2: incident-time M2 text and behaviour are unchanged.

### MI-8 → MC-11: severity and criticality misalignment

- **Example:** with a synthetic `severity_expectations` row "availability on
  TIER1 customer-facing: at least MAJOR", DA-XA-10 (MINOR) gives MC-11, HIGH,
  `align_severity`.
- **Proposed addition (D-2):** an optional **maximum** per row. With "capacity
  on TIER3: at most MAJOR", DA-XA-11 (CRITICAL) gives a finding whose evidence
  includes "Rule 1 (CRITICAL → CALL) applies to every such alert".
- **Business criteria:**
  - MI-8-B1: with no table row, there is no finding.
  - MI-8-B2: actual alert handling is unchanged. A CRITICAL alert from
    DA-XA-11 is still Rule 1 CALL, tier C, and reviewed individually (SD-10).

### MI-9 → proposed MC-13: enhancement opportunities from incidents

- **Operator need:** learn where detection came late. Today's ranking already
  provides the data, with no feedback needed.
- **Proposed MC-13 rule:** at least 3 situations in the window where the
  **leading candidate** had no alert of its own, so the problem was seen only
  via dependants.
- **Example:** 4 situations with leading candidate `xa-mi-stor-02`, seen only
  via db-05 slow-query alerts, and no definition on stor-02.
- **Expected finding:** MC-13, MEDIUM. It becomes HIGH with approved
  `root_cause` feedback.
  - Evidence: 4 situation keys and record IDs.
  - Missing information: "confirmed root causes (P2)".
  - Recommendation: `add_monitoring`, "Consider a latency check on
    xa-mi-stor-02."
- **Business criteria:**
  - MI-9-B1: the text says "leading candidate", never "root cause", unless
    approved feedback exists.
  - MI-9-B2: fewer than 3 situations gives no finding.
  - AR's ML version (lead-time analysis on confirmed incidents) stays in
    AR §2.3.

### 4.10 Business criteria beyond AC-MI-1 to AC-MI-9

- MI-G1 **Separation from the analyst workflow:** findings add no alert,
  situation, record, review step or ledger entry. This is AC-MI-2's "no
  workflow entry", stated as an analyst-visible check: the analyst's screens
  are identical with and without MI.
- MI-G2 **Operational context quoted:** when `operational_context` or a
  `change_ref` exists, 100% of findings on that definition quote it.
- MI-G3 **Precision as well as recall:** on Lara's planted set, at least 0.90
  of findings per check are true defects. Owners' time is the cost of a false
  finding.
- MI-G4 **Personal data:** snapshot fields with personal data are refused at
  load, as for CV8.

## 5. (d) Rules now versus AI later

I agree with AR §2.2 and §2.3. Business additions:
- **Peer baseline by counting, no model:** "most components with role X in
  this country have check type Y; this one has none". It finds gaps that no
  human predefined, which is the Owner's "genuine AI" aim, by rules first. I
  propose it as an MC-1 variant at MEDIUM. Adam to decide.
- Rules alone deliver MI-1, MI-2, MI-4, MI-5, MI-6, MI-7 and MI-9 (with
  MC-12 and MC-13), plus MI-8 once a table exists. Only **threshold values**
  (M-4 without observed values, M-6) need data CMON does not have (G-MI-3).

## 6. (e) KB phase, and Adam's proposed defaults

**Phase:** I agree with AR §4 and M-1 to M-6:
- Defined Alerts are an **independent P1 source**.
- M-2 runs on P1.
- M-3 waits for the P2 archive.
- MC-12 needs a stated operating window, which comes from P1 if the
  application owner states it (OQ-MI-5), or otherwise from P3.
- M-5 waits for P4, and every MC-1 finding states that limit (MQ-3).

**Defaults, business acceptance**

| Default (AR) | Where | Business view |
|---|---|---|
| 90 days observation window | MC-4, M-3 | **Accept** |
| More than 20 alerts per day | MC-6 | **Accept as the per-country default.** It may be overridden per application (thresholds are application-specific), and the override is approved like a review profile |
| 365 days review age | MC-9 | **Accept, with a condition:** age alone is LOW and reads "review due; no evidence of a problem" (MI-3-B4). It must not be called "outdated" without a change (P3) or other evidence |
| Recall at least 0.90 | AC-MI-4, MC-4 to MC-7 | **Accept.** I add precision at least 0.90 (MI-G3) |
| At least 30% noise cut with 0 missed planted incidents | M-6 | **Accept** as the minimum. "0 missed" must include every planted CRITICAL and mandatory-escalation case |

## 7. Disagreements and additions (for Adam)

| # | Topic | AR | Business view |
|---|---|---|---|
| D-1 | Evidence labels | The §2.4 example labels catalogue and Defined Alerts facts **OBSERVED** | R3.6 and business-fields principle 4 say reference data is **DERIVED**; OBSERVED is only for alert and heartbeat fields. Use DERIVED for catalogue and definition facts, and OBSERVED for fired alerts and heartbeats |
| D-2 | MC-11 direction | Below the expected minimum only | Add an optional maximum. Over-severity on non-critical components causes unnecessary 3 a.m. calls through Rule 1 |
| D-3 | MC-6 recommendation | `review_threshold` on rate or flapping | Use `review_threshold` only when related records show 0 CALLs. Otherwise use `review_definition` and cite the CALLs, because a noisy rule that sometimes finds real problems needs care, not loosening |
| A-1 | Schedule blind spot | Not covered | Proposed MC-12 (§4 MI-2) |
| A-2 | Deterministic enhancement | ML only (AR §2.3) | Proposed MC-13 (§4 MI-9), from the leading candidate with no feedback needed |
| A-3 | `check_type`, `tool_severity`, `threshold_type`, `operational_context` | Not in the minimal record | Add as business fields (§3) |
| — | Forbidden words | "delete" and "disable" never allowed (AC-MI-7) | Accept AR's stricter rule |
| — | Empty `missing_information` | Allowed when every input is present | Accept. The UI renders "None identified" |
| — | Approval of Defined Alerts | Three-person approval with the monitoring team | Accept. One question remains: the export is a tool fact, so the knowledge owner's approval checks completeness, not correctness (OQ-MI-7) |

## 8. Out of scope

- Implementation.
- Write-back to tools.
- Changes to the analyst workflow.
- Findings that change actual alert handling.
- The causal dictionary.
- FC-1.
- Real data.

## 9. Open questions for the Owner

Adam's MQ questions are listed first, with my position. Then my additional
questions.

| # | Question | Abd's position |
|---|---|---|
| MQ-1 | Two terms and two sources: condition dictionary and Defined Alerts | **Decided** 2026-12-23 (separation approved) |
| MQ-2 | Defined Alerts as an independent P1 source | **Decided** 2026-12-23 |
| MQ-3 | Coverage limited to catalogued components until P4 | **Reassessed** per decision 3: inventory identity fields are used earlier (§10.1) |
| MQ-4 | Who approves `severity_expectations` | **Decided**: Service Excellence coordinates, with Application and Infrastructure Owners. Business record in §10.2 (optional maximum included) |
| MQ-5 | `tool_rule_id` on alerts | **Decided**: optional. Matching ladder in §10.4 |
| MQ-6 | Feedback on findings | **Superseded** by decision 6: structured feedback from the first release (§10.3) |
| MQ-7 | Fourth track M | **Decided** 2026-12-23 |
| OQ-MI-2 | Drop "90% of alert volume classified" as a pilot gate and keep it as a KPI (CF-3)? | Yes. Keep "95% mapped" as the gate |
| OQ-MI-5 | Who states each application's operating windows or service hours (needed for MC-12)? | The application owner, on the application in the catalogue |
| OQ-MI-7 | For a tool export, does the three-person approval check completeness (all tools, all rules exported) rather than correctness? | Yes. The findings judge correctness |

OQ-MI-5 and OQ-MI-7 are **not decided** (sponsor-decisions.md, 2026-12-23).
OQ-MI-2 was **answered** by the Owner's later 2026-12-23 entry; see §11.1.

## 10. Completion for the Owner decisions of 2026-12-23

Adam is updating AR in parallel. IDs marked "(proposed)" are mine; where AR
assigns a different ID, **AR's wins**, and I will align this file.

Status vocabulary used below:
- **Method:** RULE, STAT (statistical, no learned model) or AI (learned model
  or SLM).
- **Status:** IMPLEMENTED (in the code today), PROPOSED (this assessment, not
  built) or DEFERRED (needs data, a decision or a later phase).

### 10.1 Earlier use of inventory (decision 3)

**Business view.** The EOL and Versions dataset already contains the
inventory. Its **identity** part is read in P1. Its **lifecycle** part stays
in P4. Nothing is copied into the catalogue: the catalogue keeps the
asset-to-application mapping, and the inventory is a read-only reference
joined by key.

| Field from the EOL and Versions dataset | Used from | Why the business needs it |
|---|---|---|
| Inventory record ID (`cmdb_id`, RA RQ-1) | P1 | Stable join key; the catalogue component carries it |
| `hostname`, `ip_addresses[]` | P1 | Resolve Defined Alert targets and alerts to an asset |
| Asset type (server, VM, network device, storage, DB instance) | P1 | Like-with-like comparison (MC-8); peer baseline (§5) |
| Environment (production, DR, test) | P1 | Exclude non-production assets from coverage findings by default, which avoids noise for owners |
| Country, data centre | P1 | Country separation (refused if mismatched); site-level gaps |
| Operational status (in service, decommissioned) | P1 | Orphan and retirement findings |
| Support team (if present) | P1 | Who receives a finding when the catalogue has no owner |
| Last discovered or verified date | P1 | Freshness: a stale record lowers confidence |
| Product, version, vendor, support and EOL dates, lifecycle status | **P4** | EOL intelligence stays later (EL-01 to EL-13; business-fields E3–E4) |

**Findings unlocked in P1** (previously M-5 in P4)

| ID | Finding | Method / status | Example (synthetic) |
|---|---|---|---|
| MC-1 (asset scope) | An in-service production asset with no enabled Defined Alert | RULE / PROPOSED | `xa-mi-vm-31` (192.0.2.131), production, no definition |
| MC-14 (proposed) | **Uncatalogued asset:** an in-service production asset with no catalogue component. It is a knowledge gap for the catalogue owner | RULE / PROPOSED | `xa-mi-vm-32` is not in XA-CAT-2. Recommendation: "Map it to its application in the catalogue" |
| MC-9 (refined) | A definition targets an asset marked decommissioned | RULE / PROPOSED | 192.0.2.77 (DA-XA-09) is `xa-mi-sw-07`, decommissioned 2025-06-30. HIGH. "Review for retirement" |
| MC-15 (proposed) | **Catalogue and inventory mismatch:** a catalogue component whose hostname or IP is absent from the inventory, or decommissioned there | RULE / PROPOSED | — |

**Still waits for P4:** EOL status, versions, vendor support, version-risk
analysis, and any "monitoring on an unsupported platform" finding.

**Alert Intelligence is unchanged.** The first use of inventory is by MI only.
Any use in Alert Intelligence would be a separate later proposal under
AC-MI-1.

**Business criteria**
- INV-B1: Only the P1 fields are read. Removing the lifecycle columns from the
  dataset gives identical P1 findings.
- INV-B2: An asset of another country is never used (0 tolerated). An IP held
  by two in-service assets in one country is reported as a data-quality item
  and is not resolved.
- INV-B3: Non-production assets give no MC-1 or MC-14 finding by default.
  Including them is a per-country setting.
- INV-B4: A record older than the freshness limit (proposed 90 days) caps
  confidence at MEDIUM and is named under missing information.
- INV-B5: No catalogue file changes because of inventory use.
- INV-B6: Without inventory loaded, MC-1 keeps AR's line "inventory not yet
  available: uncatalogued assets are not assessed".

### 10.2 Severity standards and justified exceptions (decision 4)

Service Excellence coordinates with Application and Infrastructure Owners.
Standards are configurable; exceptions must be justified. Records hold roles,
never names.

**Standard row** (AR's `severity_expectations`)

| Field | Req. | Example (synthetic) |
|---|---|---|
| `standard_id`, `version`, `scope_country` (`GLOBAL` or a country) | Req. | `SEV-STD-GLOBAL v1` |
| `applies_to{criticality, customer_facing?, check_type or condition_class, role?, application_id?}` | Req. | `{TIER1, true, availability}` |
| `min_severity`; `max_severity` (optional, D-2) | Req. / opt. | `MAJOR` / — |
| `rationale` | Req. | "Customer-facing availability loss needs prompt handling" |
| `effective_from`, `review_by` (at most 12 months later) | Req. | 2027-01-01 / 2027-12-31 |

Precedence is deterministic: an application row, then a country row, then a
global row. Two matching rows at the same level are refused at load.

**Exception record**

| Field | Req. | Example (synthetic) |
|---|---|---|
| `exception_id`, `country`, `standard_id` + row | Req. | `SEV-EXC-XA-004` |
| `subject` (definition_id, or application_id plus check_type) | Req. | `DA-XA-10` |
| `actual_severity`, `expected` | Req. | `MINOR` vs at least `MAJOR` |
| `reason_code` | Req. | `compensating_control`, `redundancy_covers`, `business_hours_only`, `non_production`, `vendor_constraint` or `other` |
| `justification` (at most 1000 characters, personal-data check) | Req. | "Synthetic transaction DA-XA-12 at MAJOR covers the same path" |
| `requested_by_role` (application or infrastructure owner) | Req. | `application owner` |
| `validated_by_role` | Req. | `service excellence analyst` |
| `approved_by_role` (a third person) | Req. | `service excellence lead` |
| `effective_from`, `expires_on` (required, at most 12 months) | Req. | 2027-01-01 / 2027-06-30 |

**Who does what**
- **Standards:** proposed by Service Excellence, validated by the relevant
  Application or Infrastructure Owner, approved by a different Service
  Excellence approver.
- **Exceptions:** requested by an owner, validated by Service Excellence,
  approved by a third person.
- In both cases the three people must differ (the existing `same_person`
  rule).

**Effects (RULE / PROPOSED)**
- A valid exception replaces MC-11 with an "approved exception" line in a
  separate list, showing the reason code and the expiry date.
- An expired exception brings MC-11 back, citing "exception … expired
  <date>".
- An exception expiring within 30 days is listed as "expiring soon".
- No standard or exception changes an actual alert's severity or handling.
  Rule 1, tiers and SD-10 are unchanged.

**Business criteria**
- SEV-B1: DA-XA-10 with no exception gives MC-11. With SEV-EXC-XA-004 valid
  on `as_of`, there is no MC-11 and the exception is listed. On 2027-07-01,
  MC-11 returns and cites the expiry.
- SEV-B2: An exception that is missing `expires_on`, is longer than 12
  months, or is approved by its requester or validator is refused at load.
- SEV-B3: An application row (`max_severity` MAJOR for APP-XA-RPT) overrides
  the global row for DA-XA-11. Two same-level matches are refused, naming
  both rows.
- SEV-B4: No matching row gives no MC-11 (MI-8-B1).
- SEV-B5: Actual alert outputs are byte-identical with and without the
  standards file (AC-MI-1).

### 10.3 Structured feedback on findings (decision 6)

Feedback is captured from the first MI release. Learning is deferred.

**Store.** A per-country, append-only MI feedback log, kept separate from
incident records. It never writes to Defined Alerts, standards, exceptions,
the catalogue or the incident ledger. Configuration changes stay in the bank's
change process. Whether the log reuses the `cmon.feedback/1` mechanism in its
own chain is Adam's choice.

| Field | Req. | Values / example |
|---|---|---|
| `mi_feedback_id`, `country` | Req. | Hash of (country, finding_key, by_role, at) |
| `finding_key` | Req. | **Stable across runs:** hash of (country, check, subject, definition_ids) **without** the window. AR's `finding_id` includes the window, so feedback would not carry over to the next run (point for Adam) |
| `finding_id`, `snapshot_id`, `check` | Req. | The finding instance the feedback was given on |
| `verdict` | Req. | `valid`, `partially_valid`, `not_valid`, `cannot_assess` |
| `reason_code` | Req. | For `valid`: `confirmed_gap`, `confirmed_noise`, `confirmed_misalignment`, `confirmed_inconsistency`. For `not_valid`: `data_error_definition`, `data_error_catalogue`, `data_error_inventory`, `intentional_by_design`, `compensating_control`, `non_production`, `duplicate_of_finding`, `out_of_scope`. For `cannot_assess`: `needs_more_information` |
| `intended_action` | Req. | `change_planned`, `exception_requested`, `investigate`, `no_change` |
| `external_ref` | Opt. | The bank's change ticket (synthetic). CMON never creates it |
| `text` | Opt. | At most 1000 characters; personal-data check |
| `by_role`, `team` | Req. | `monitoring owner`, `application owner`, `infrastructure owner`, `service excellence`. **Never a name** |
| `at` | Req. | UTC |

**Rules (RULE / PROPOSED)**
1. Feedback never changes a finding's evidence or confidence, never hides a
   finding, and never changes configuration, standards or exceptions.
2. Earlier feedback on the same `finding_key` is shown next to the finding,
   display only, for example "Marked not_valid (intentional_by_design) by
   application owner on 2027-01-12".
3. `exception_requested` does not create an exception. It points the owner
   to the §10.2 process.
4. A per-check KPI reports counts by verdict and reason. A check with a high
   `not_valid` share is reviewed by people, never switched off
   automatically.
5. Learning is DEFERRED (AI): ranking findings by expected value (AR §2.3),
   using only feedback confirmed by a second role, under Lara's harness gate.

**Business criteria**
- FBM-B1: All four verdicts and every reason code can be recorded. A reason
  code that does not belong to the verdict is refused.
- FBM-B2: A personal name or e-mail address in any field is refused (CV8
  rule). `by_role` accepts only the listed roles.
- FBM-B3: After feedback, the hashes of Defined Alerts, standards,
  exceptions, catalogue and incident ledger are unchanged (100%).
- FBM-B4: A re-run with a new snapshot and window keeps the same
  `finding_key` for an unchanged subject and shows the earlier feedback.
- FBM-B5: XA feedback never appears on an XB finding (0 tolerated).
- FBM-B6: Analyst workflow and incident screens are identical with and
  without MI feedback (MI-G1).

### 10.4 Matching ladder: business criteria for confidence (decision 5)

The rule ID is optional. This extends AR §1.3 steps 1 to 3 with an ambiguity
step and explicit levels; the final level names follow AR.

| Level | Match | Confidence | Label |
|---|---|---|---|
| ML-1 | Same `source`, and the alert's `tool_rule_id` equals the definition's | HIGH | OBSERVED |
| ML-2 | Same `source`, resolved `resource_id` and `condition_id`, with **exactly one** qualifying definition | MEDIUM | INFERRED |
| ML-3 | Same `source`, resolved `resource_id` and `check_type`, with metric tokens matching the alert title, and exactly one qualifying definition | LOW | INFERRED |
| ML-A | 2 or more definitions qualify at the best level reached: **ambiguous**. Not matched; the candidates are listed | — | UNKNOWN |
| ML-0 | No definition qualifies: MC-10 | — | — |

**How match levels affect findings**
- A behavioural finding (MC-4 to MC-7) is no more confident than the lowest
  match level it counts. Its evidence shows the counts per level.
- **MC-4 silent:** any ML-A or ML-0 alert from the same source on the same
  target in the window means "not silent". Instead the finding adds missing
  information: "n alerts on this target could not be matched".
- **MC-6 noisy:** counts ML-1 and ML-2 matches only. ML-3 is shown
  separately and can only lower confidence.
- Matching never crosses source or country, and never picks one of several
  candidates.

**Worked example (XA, os-agent on `xa-mi-app-04`).** DA-XA-01 (cpu > 70) and
DA-XA-13 (cpu > 90). Neither has a `condition_id`.

| Alert | Carries | Result |
|---|---|---|
| MI-301 "CPU high 74%" | `tool_rule_id: OSA-CPU-HIGH-07` | ML-1 → DA-XA-01, HIGH |
| MI-302 "CPU high 93%" | no rule ID | ML-A, candidates DA-XA-01 and DA-XA-13 |
| MI-303 "Memory high" | no rule ID | ML-0 → MC-10 |

**Business criteria**
- MAT-B1: The example gives exactly these three results. MI-302 is assigned
  to neither definition.
- MAT-B2: Per source and country, the counts at ML-1, ML-2, ML-3, ML-A and
  ML-0 add up to all alerts from that source (100%, AC-MI-9).
- MAT-B3: The confidence-cap and MC-4 rules hold on Lara's planted set
  (100%).
- MAT-B4: Shuffled input gives identical matches (AC-MI-6).
- MAT-B5: With no `tool_rule_id` anywhere, every check still runs. Only
  confidence and the MC-4 exclusions change.

### 10.5 AI-driven discovery beyond the predefined checks (strategic requirement)

Every discovery:
- is INFERRED and labelled "Discovered by CMON: not a predefined check";
- carries AR's five fields (AC-MI-3);
- is never applied automatically;
- runs on premise only (ADR-007).

| ID (proposed) | Use case | Method | Data needed | Status |
|---|---|---|---|---|
| AD-1 | **Learned monitoring profiles:** "components positioned and behaving like xa-mi-db-02 usually have checks A, B and C; it lacks C". This goes beyond the role-based counted baseline (§5) | AI (clustering over configuration, topology and alert features) | Defined Alerts at scale; P2 history | DEFERRED |
| AD-2 | **Hidden, unmonitored dependencies:** stable lagged co-occurrence between two components with no catalogue edge, where the upstream component has no definition | STAT (co-occurrence lift, the SR-1 miner), then AI (link prediction) | 12 weeks of alerts | PROPOSED (STAT), DEFERRED (AI) |
| AD-3 | **Definition behaviour anomaly:** a rule's firing pattern shifts abruptly (for example after a change), so it may be broken or altered | STAT (change-point detection) | 90 days of matched alerts; P3 changes as context | PROPOSED |
| AD-4 | **Semantic duplicates across tools** | AI (local embeddings A1 or SLM over rule text) | Defined Alerts text | DEFERRED (D7 for real data) |
| AD-5 | **Late-detection patterns:** the first alert long after the probable start points to a missing early signal | STAT (lead time), then AI (precursor mining) | Confirmed incidents, P2 | DEFERRED |
| AD-6 | **Threshold ranges** (AR M-6) | STAT, then AI | Observed values or metrics (SDN-7) | DEFERRED |
| AD-7 | **Prioritising findings by expected value** | AI (ranking from §10.3 feedback and outcomes) | At least 3 months of MI feedback | DEFERRED |

**How a discovery is proven (Lara's planted truth)**
1. Lara plants issues that **no rule check can see by design**, with answers
   written before any run. Examples: a missing check in a topology-defined
   cluster (AD-1); a co-occurring pair with no edge (AD-2); a rate shift
   after a planted change (AD-3); renamed duplicate rules (AD-4).
2. **Incremental recall** on these rule-invisible items: proposed at least
   0.70, with precision at least 0.80, on at least 20 seeds for statistical
   methods. Lara sets the final figures.
3. **Negative controls:** clean estates stay within the agreed
   false-discovery allowance (proposed 0 for AD-2 to AD-4).
4. **No regression:** rule-check findings are identical with discovery on
   and off.
5. **Pilot:** owners' MI feedback gives the real valid rate, reported as
   counts, with no claim below 30 records.
6. **Independent, previously unseen scenarios (Owner, 2026-12-23).** Planted
   cases alone can be learned. Lara therefore also keeps a sealed set of
   scenarios that:
   - she writes with a generator and patterns not described to developers or
     to Adam;
   - is never used for tuning;
   - is opened only for a gate run.

   Results on the planted set and on the unseen set are reported
   **separately**. A discovery claim needs both to pass. I review 20% of the
   unseen answers blind, as in validation-scenarios §c.

**Business criteria**
- AID-B1: Every discovery shows the label and its method (STAT or AI).
- AID-B2: Nothing is shown to owners before steps 2 to 4 pass and the Owner
  approves that use case.
- AID-B3: Alert Intelligence outputs are unchanged (AC-MI-1).

### 10.6 Capability status overview

| Capability | Method | Status |
|---|---|---|
| Incident-time unmonitored provider (M2) and silent source (M3) | RULE | IMPLEMENTED |
| Condition dictionary (optional for Alert Intelligence) | RULE | IMPLEMENTED |
| Defined Alerts source, resolution, orphans (M-1) | RULE | PROPOSED |
| MC-1, MC-2, MC-3, MC-8, MC-9, MC-11 | RULE | PROPOSED |
| MC-12, MC-13, MC-14, MC-15 (proposed checks) | RULE | PROPOSED |
| Inventory identity in P1, severity standards and exceptions, matching ladder | RULE | PROPOSED |
| MI feedback capture | RULE | PROPOSED (first MI release) |
| MC-4 to MC-7, MC-10 | RULE (counts) | PROPOSED; needs the P2 archive |
| Peer baseline by counting; AD-2 and AD-3 | STAT | PROPOSED |
| M-4 threshold vs observed values | STAT | DEFERRED (SDN-7) |
| AD-1, AD-4, AD-5, AD-7; M-6 suggestions | AI | DEFERRED |
| EOL and version risk | RULE (context) | DEFERRED (P4) |

### 10.7 Data dependencies and decisions still open

| Item | Needs | Open |
|---|---|---|
| M-1, M-2 | Defined Alerts exports per tool; K-1 hostname and IP | OQ-MI-7 |
| §10.1 inventory | Identity columns and record ID of the EOL and Versions dataset (RA OQ-7) | Which columns the bank can supply now |
| MC-11 | Approved standards from Service Excellence | Content owed by Service Excellence |
| MC-12 | Stated operating windows | OQ-MI-5 |
| MC-4 to MC-7, MC-10 | P2 archive of at least 90 days | D14 retention |
| Pilot gate | Baseline assessment (§11.1) | BQ-15, BQ-16 |
| AI discovery | §10.5 data | Owner approval per use case |

## 11. Owner direction of 2026-12-23 (latest entry): pilot criteria, auditability, open questions

### 11.1 Pilot success criteria (answers OQ-MI-2)

"At least 90% of alert volume classified" stays a **proposed** target until
the baseline assessment is done, and it is **not** the sole pilot gate. This
section is the single home for pilot criteria. RBI AC-KI-4 points here.

All figures are reported **per country, as counts** ("n of m"). Targets are
**proposed** and are set by the Owner after the baseline.

| ID | Measure | Definition | Proposed target | Role |
|---|---|---|---|---|
| PS-1 | Alert volume classified | Problem alerts matched to a Condition Dictionary condition / all problem alerts | At least 90% (proposed, pending baseline) | Tracked |
| PS-2 | Unique alert type coverage | Distinct alert types with a condition / all distinct alert types. An **alert type** is (country, source, category, condition token set, using the existing title normalisation). This shows breadth: a few noisy types can dominate PS-1 | At least 70% (proposed, pending baseline) | Tracked |
| PS-3 | Classification accuracy | On a stratified random sample of at least 200 classified alerts per country, the share whose condition is judged correct by two blind reviewers (an owner team plus Lara) | At least 0.95. **0** problem alerts classified as RECOVERY (a safety direction) | **Gate** |
| PS-4 | Critical alert coverage | Of CRITICAL and mandatory-escalation alerts: the share mapped to a component, and the share classified. Every unmapped CRITICAL alert is listed by ID | Mapped at least 98%, classified at least 95%. **Rule 1 applies to 100% regardless** | **Gate** (mapped part) |
| PS-5 | Mapping coverage and accuracy | Coverage: alerting resources mapped / all (kept from AC-KI-4). Accuracy: on a sample of at least 200 mapped alerts, the share whose component **and** application are confirmed by the owner team | Coverage at least 95%; accuracy at least 0.98; **0** cross-country mappings | **Gate** |
| PS-6 | Monitoring Intelligence effectiveness | (a) Finding precision: (valid + partially_valid) / findings with feedback (§10.3). (b) Acceptance share: findings with `change_planned` or `exception_requested` / valid findings. (c) Feedback coverage: findings with feedback within 30 days / findings issued. Reported per check | (a) at least 0.80; (b) reported, target after the pilot; (c) at least 60% | Pilot **exit**; not measurable at entry |
| PS-7 | Safety invariants | No lost alert IDs; country separation; Rule 1 on every CRITICAL; escalation never delayed; determinism; MI never modifies configuration (AC-MI-2); AC-MI-1 independence | 100% / 0 tolerated | **Gate**, pass or fail |

**Gate logic (proposed)**
- **Pilot entry:** PS-7, PS-5 and PS-4 (mapped part) pass. PS-3 passes on
  the baseline sample. PS-1 and PS-2 are reported with an improvement plan;
  they are not gates.
- **Pilot exit:** PS-7 holds throughout; PS-3 and PS-5 are re-sampled; PS-6
  meets (a) and (c). The Owner judges PS-1, PS-2 and PS-6(b) against the
  targets set after the baseline.
- No single measure decides the pilot.

**Baseline assessment (how it is run)**
1. **Data:** 4 weeks of alert exports from one country, plus the current
   catalogue, Condition Dictionary and Defined Alerts snapshot. Real data is
   used only inside the bank environment, in shadow mode (nothing reaches
   analysts), and only after the Owner approves real data for this purpose
   (BQ-15). Until then the method is rehearsed on synthetic data.
2. **Run:** compute PS-1, PS-2, PS-4, PS-5 coverage and the MI findings
   count. Lara and the owner teams draw and judge the PS-3 and PS-5 accuracy
   samples blind.
3. **Report:** counts per country with the top 20 unclassified alert types
   and the top 20 unmapped resources by volume. This is the improvement
   worklist.
4. **Decision:** the Owner sets the targets (BQ-16). Re-baseline after major
   catalogue or dictionary releases.

**Business criteria**
- PS-B1: Every PS figure is reproducible from the cited inputs. A shuffled
  input gives identical counts.
- PS-B2: Sample draws are seeded and recorded, so Lara can re-draw the same
  sample.
- PS-B3: No figure is presented as a percentage without its "n of m".

### 11.2 Feedback auditability (Owner point 2)

**Revision of my earlier rule.** §10.3 said feedback records hold "a role,
never a name". That rule now applies to the **feedback record and every
learning dataset** only. A **separate, access-controlled audit trail** may
hold identities. The same split applies to SR-2 feedback (`cmon.feedback/1`,
business-view §3) and to severity exceptions (§10.2).

**Why the business needs it**
- **Accountability:** who marked a finding `not_valid`, who approved an
  exception, who validated root-cause feedback.
- **Four-eyes and three-person checks:** roles alone cannot prove that three
  **different people** acted. The check needs authenticated identities.
- **Investigations:** internal audit or a regulator asking who decided what,
  and when.

**Business view of the design**

| Aspect | Feedback record and learning datasets | Audit trail |
|---|---|---|
| Holds | Role, team, a **pseudonymous actor reference** (stable, not reversible without the audit trail) | The pseudonymous reference mapped to the authenticated identity; action; record or finding ID; timestamp; country |
| Used for | Display, KPIs, later learning | Accountability, the distinct-person check, audit requests |
| Who may see identities | Nobody | Proposed: internal audit, compliance, and the country's security officer. Service Excellence and team leads only through an audited request. Never developers, models, analysts or reports |
| Where | Per-country MI feedback log; learning exports | Separate per-country store with its own access control. Every read is itself logged |
| Retention | As the ledger (D14) | Per the bank's records policy (BQ-2). Proposed: at least as long as the feedback it explains |
| Prerequisite | — | Authentication and RBAC (the SD-9 pre-pilot gate). The prototype uses typed synthetic names and cannot meet this; this is disclosed as a prototype limit |

**Business criteria**
- AUD-B1: A scan of every learning export and MI report finds 0 names,
  e-mail addresses or identity references other than the pseudonymous actor
  reference.
- AUD-B2: 100% of feedback, validation, approval and exception actions have
  exactly one audit-trail entry.
- AUD-B3: A user without an audit role cannot read identities. The attempt
  is refused and logged.
- AUD-B4: The three-person rule on exceptions and on feedback validation is
  checked against audit-trail identities, not against role text.
- AUD-B5: The audit trail is per country. An XA identity is never
  resolvable from XB.

### 11.3 All open business questions for the Owner

These are collected from all my documents. Items answered by Owner decisions
are left out: Q1 naming was answered by decision 1, OQ-MI-2 by §11.1, and
MQ-1 to MQ-7 are marked in §9. "For" names who answers.

| # | Question | Source | Abd's recommendation | For |
|---|---|---|---|---|
| BQ-1 | Administrators may not be CMON users. May analysts record root-cause and call-outcome feedback on their behalf? | business-view SRQ-1 | Yes, with the administrator named as source in the audit trail | Owner |
| BQ-2 | Retention for alerts, ledger, feedback and the audit trail (D14) | SRQ-2; §11.2 | At least 13 months for learning data; audit trail per the bank's records policy | Owner |
| BQ-3 | Is "call needed" feedback meaningful before D9 defines an unnecessary call? | SRQ-4 | Capture it now; interpret it after D9 | Owner |
| BQ-4 | Show the recurring-pattern line to analysts at once, or hold it behind a gate like PI-2? | SRQ-6 | Exact-count lines at once; mined patterns gated | Owner |
| BQ-5 | One source named "change calendar" instead of separate "maintenance windows" (D-7)? | RBI RQ-2 | Yes | Owner, Adam |
| BQ-6 | Which inventory columns of the EOL and Versions dataset can the bank supply now, and does it carry a stable record ID? | RBI RQ-1; RA OQ-7; §10.1 | Identify them now; P1 uses identity fields only | Owner |
| BQ-7 | Is the inventory `last_verified` date mandatory, and what is the freshness limit? | Lara Q4; INV-B4 | Mandatory; 90 days | Owner |
| BQ-8 | Who states each application's operating windows or service hours (for MC-12)? | OQ-MI-5 | The application owner, on the application in the catalogue | Owner |
| BQ-9 | For a tool export, does the three-person approval check completeness rather than correctness? | OQ-MI-7 | Yes; the findings judge correctness | Owner |
| BQ-10 | Who receives Monitoring Intelligence findings: the monitoring team, application owners, or both? | §10.3 | Both, routed by subject owner; Service Excellence sees all | Owner |
| BQ-11 | Who may read identities in the feedback audit trail? | §11.2 | Internal audit, compliance, country security officer; others by audited request | Owner |
| BQ-12 | Known false alarms: also match by time window, or show as text only? | business-fields Q2 | Text only first | Owner |
| BQ-13 | Show extended support separately from EOL (P4)? | business-fields Q3 | Yes, in P4 | Owner |
| BQ-14 | Who owns `business_functions`: the application owner or a business owner? | business-fields Q4 | Application owner, validated by the business owner | Owner |
| BQ-15 | Approve a **baseline assessment** on 4 weeks of one country's real alerts, in shadow inside the bank environment (§11.1)? | §11.1 | Approve once the pilot environment controls (PR-01 to PR-06) are in place | Owner |
| BQ-16 | Set the PS-1, PS-2 and PS-6(b) targets after the baseline; confirm the proposed gates PS-3, PS-4, PS-5 and PS-7 | §11.1 | Confirm the gates now; set targets after the baseline | Owner |
| BQ-17 | Add the read-only workflow views WF-1, WF-3, WF-5 and WF-6 to the Phase A list? | capabilities-next W6f-E1 | Yes; none changes an approved step | Owner |
| BQ-18 | Automatic handover to the bank incident system instead of the copyable summary? | W6f-E2 | Not now; security review first | Owner |
| BQ-19 | Value targets for VK-1 to VK-6. Confirm that synthetic figures are always labelled "synthetic test result", never savings | W6f-E3 | Confirm the labelling now; targets after the D10 baseline | Owner |
| BQ-20 | May approvers act on phones in production? | ba-w6-notes W6f-Q4 | Only after TD-2 and the authentication gate | Owner |
| BQ-21 | EOL boundary: does support end at the end of the stated day, UTC? | Lara Q1 (P4) | Yes | Owner (P4) |
| BQ-22 | Liveness window for a redundancy peer: the per-source interval, or a catalogue value? | Lara Q5 | Per-source interval by default, overridable per redundancy group | Owner, Adam |
| BQ-23 | Accept the proposed checks MC-12 to MC-15 and the changes D-1 to D-3 (§7)? | §7, §10.1 | Yes | Adam, then Owner |
| BQ-24 | Precursors learned from an observed outcome before confirmed situations exist | RBI RQ-3 | Yes, labelled INFERRED | Adam, Lara |
| BQ-25 | Minimum support for discovery proposals (20 co-occurrences); realistic components per country for sizing | SRQ-5; RBI RQ-5 | 20; sizing from the bank | Adam |
| BQ-26 | Adopt or replace my proposed accuracy targets (business-view AC-SR1-5, AC-SR3-6, AC-SR6-4; RBI AC-KI-9 and AC-OI-1, 3, 4, 5; §10.5 and §11.1 figures) | SRQ-3; RBI RQ-6 | Lara decides; the Owner confirms | Lara, Owner |

Abd (Business Analyst)
