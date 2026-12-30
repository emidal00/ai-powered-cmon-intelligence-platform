# Independent validation scenarios (QA Engineer)

Status: **proposed**. Each scenario uses synthetic data only, names its input,
and gives an exact expected result. Times are on 2026-01-15, UTC. "Severity
spread" means the difference in levels between the highest and lowest
severity.

## A. Recovery events

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-REC-01 | JO jo-app01 application: "Response time high" MAJOR at 08:00 and 08:01 (apm-agent); "Response time normal" INFO at 08:02 | 1 group with 2 problem alerts and 1 recovery alert. Duplicate count 1. Max severity MAJOR. Recommendation is the same as without the recovery. All 3 IDs present once. | R1.2, R1.5, R1.10 |
| QA-REC-02 | Same as 01, but the recovery says "Response time back to normal" | Classified RECOVERY and attached to the same episode (today it forms a separate group). | R1.2, R1.4 |
| QA-REC-03 | Same as 01, with the recovery carrying the source state field `OK` and the title "Response time" | RECOVERY from the state field, labelled OBSERVED. | R1.1 |
| QA-REC-04 | Recovery "Response time normal" on **IQ** iq-app01 at 08:02 | Not attached to the JO episode. The IQ recovery has no matching problem and is shown as "recovery without problem". | R1.4 |
| QA-REC-05 | 01, then no further alerts for the quiet period | Episode goes DETECTED → ONGOING → RECOVERY_DETECTED → RECOVERY_VALIDATED. Incident **not** closed. | R1.6, R1.7, R1.9 |
| QA-REC-06 | 01, then "Response time high" again at 08:05 | Episode returns to ONGOING with flap count 1. Not validated. | R1.8 |
| QA-REC-07 | Three problem-recovery cycles within 60 minutes | Flapping observation present. Incident tier C. | R1.8, R3.4 |
| QA-REC-08 | A CRITICAL episode with a recovery from one source only, and no confirmation | Stays RECOVERY_DETECTED after the quiet period. | R1.7 |
| QA-REC-09 | Title "Disk error cleared, error rate high" | UNCLASSIFIED, treated as PROBLEM, flagged. | R1.3 |
| QA-REC-10 | An analyst tries to close an incident whose episode is not validated, without a reason | Rejected. With a reason: closed, and the reason is in the ledger. | R1.9, R2.1 |

## B. Conflicting evidence

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-CON-01 | One condition: apm-agent CRITICAL, infra-monitor WARNING | Conflict signal 1. Tier C. The reason names both alert IDs. | R3.4 |
| QA-CON-02 | Source A reports recovery while source B still reports the problem after it | Conflict signal 4. Tier C. Not validated. | R3.4, R1.7 |
| QA-CON-03 | Incident of two related groups, one CALL and one MONITOR | Conflict signal 3. Tier C. System recommendation CALL. | R3.4 |
| QA-CON-04 | A tier A group, and the analyst picks CALL ADMINISTRATOR | Incident becomes tier C before submit, and a reason is required. | R3.5 |
| QA-CON-05 | A tier A group acknowledged, then a new CRITICAL alert joins it | Status returns to "review needed", with a ledger entry naming the new alert ID. | R3.8 |
| QA-CON-06 | A component mapped to TIER1 and TIER3 applications | Conflict signal 5. Tier C. Both applications shown as INFERRED. | R3.4, R4.6 |

## C. Override and decision history

| ID | Steps | Expected | Criteria |
|---|---|---|---|
| QA-HIS-01 | Ana submits MONITOR, overriding CALL, with reason "X1"; Bob returns with "Y1"; Ana resubmits CALL with note "Z1"; Bob approves with "W1" | Ledger in order: system_recommended (CALL), opened, reviewed…, submitted (MONITOR, X1), returned (Y1), submitted (CALL, Z1), approved (W1). Each has actor and time. The briefing shows X1, Y1, Z1 and W1. | R2.1, R2.3 |
| QA-HIS-02 | Try to edit or delete entry 3 through every API route | Rejected. The ledger is unchanged, and the attempt is logged. | R2.2 |
| QA-HIS-03 | Change one stored byte in entry 4, then run verification | Verification fails at seq 4. | R2.5 |
| QA-HIS-04 | A new alert changes the system recommendation from MONITOR to CALL while the incident is pending | Both system_recommended entries kept. The approver sees the change. | R2.4 |
| QA-HIS-05 | Rebuild the state from the ledger and compare with the UI and API | Identical. | R2.6 |
| QA-HIS-06 | Approval by the opener, the submitter, or a name variant of either ("ANA ", "ana  ") | Rejected and logged. Once SSO exists, this is checked against identity, not typed names. | R2.1 |

## D. Country segregation

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-CTY-01 | The same resource ID "db01" in JO and IQ, identical titles and times | 2 groups. 2 episodes. Catalogue lookups resolve within their own country. No cross-country related-group links. | R1.4, R4.1 |
| QA-CTY-02 | A runbook approved for JO only, and an IQ incident with the same condition | Not returned for IQ: "No approved procedure found". | R4.5 |
| QA-CTY-03 | A JO recovery alert after an IQ problem on the same resource name | Not attached. | R1.4 |
| QA-CTY-04 | Feedback approved on a JO incident | Changes only JO reference data, unless the approver explicitly scopes it to another country (a separate approval). | R5.3 |
| QA-CTY-05 | Metrics report for JO | Contains no IQ, AE or SA counts. | R6.1 |
| QA-CTY-06 | Try to open an incident across JO and IQ groups through the API and the UI | Rejected (existing behaviour, kept as a regression test). | existing |

## E. Facts, inference and customer impact

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-FAC-01 | Any incident | Every briefing statement has exactly one label. OBSERVED statements cite at least 1 alert ID. | R3.6 |
| QA-FAC-02 | An incident on a customer-facing TIER1 service, with no impact field | Customer impact UNKNOWN, plus an INFERRED note about the dependency. | R4.3, R4.4 |
| QA-FAC-03 | Add a synthetic alert with the configured field `business_txn_failure_rate=12%` | Customer impact cites that alert ID and field. | R4.3 |
| QA-FAC-04 | An unmapped resource | Application UNKNOWN, criticality UNKNOWN, listed in the blind-spot report. | R4.2 |
| QA-FAC-05 | Run the summary and briefing with networking disabled (sockets patched to fail) | Same output. No socket opened. | R3.7 |

## F. Feedback and measurement

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-FB-01 | Submit a "false positive" feedback record, and do not approve it | Recommendations and FP annotations unchanged. | R5.2 |
| QA-FB-02 | The same person submits and approves | Rejected. | R5.2 |
| QA-FB-03 | Approve, then re-run an old incident under the old reference version | Old recommendation reproduced exactly. | R5.3 |
| QA-MET-01 | A synthetic run | Every metric is tagged synthetic and labelled "synthetic test result". "Verified hours saved" is unavailable without a baseline. | R6.2, R6.3 |

## Regression set kept from PR #1

- The 135 pytest tests, the 3/1/1 demo, the iPhone walkthrough, and identical
  briefings from the server and the preview.
