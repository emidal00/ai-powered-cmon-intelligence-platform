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
| MQ-1 | Two terms and two sources: condition dictionary and Defined Alerts | Agree |
| MQ-2 | Defined Alerts as an independent P1 source | Agree |
| MQ-3 | Coverage limited to catalogued components until P4 | Agree |
| MQ-4 | Who approves `severity_expectations` | Agree with Adam. Also allow an optional maximum (D-2) |
| MQ-5 | `tool_rule_id` on alerts | Agree |
| MQ-6 | Feedback on findings | Report only first |
| MQ-7 | Fourth track M | Agree. The users differ: monitoring owners, not NOC analysts |
| OQ-MI-2 | Drop "90% of alert volume classified" as a pilot gate and keep it as a KPI (CF-3)? | Yes. Keep "95% mapped" as the gate |
| OQ-MI-5 | Who states each application's operating windows or service hours (needed for MC-12)? | The application owner, on the application in the catalogue |
| OQ-MI-7 | For a tool export, does the three-person approval check completeness (all tools, all rules exported) rather than correctness? | Yes. The findings judge correctness |

Abd (Business Analyst)
