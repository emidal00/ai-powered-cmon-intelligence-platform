# Next-phase requirements and acceptance criteria

Status: **proposed** (Business Analyst). Each criterion is numbered, testable
with synthetic data, and traced to a sponsor section. QA scenarios that
exercise each criterion are in
[qa-validation-scenarios.md](qa-validation-scenarios.md).

## R1. Recovery events (sponsor section 1)

| ID | Acceptance criterion |
|---|---|
| R1.1 | An alert whose source state field says it has cleared (for example OK or RESOLVED) is classified `RECOVERY`. |
| R1.2 | Without a state field, a title that matches a recovery phrase in the dictionary is classified `RECOVERY`, and the briefing names the phrase that matched. |
| R1.3 | Any other alert is `PROBLEM`. An alert matching both problem and recovery phrases is `UNCLASSIFIED`, is treated as `PROBLEM`, and is flagged. |
| R1.4 | A `RECOVERY` alert is attached to the problem episode with the same country, resource, category and condition key. It never joins an episode in another country or on another resource. |
| R1.5 | `RECOVERY` alerts are excluded from the duplicate count, the max severity and source corroboration. "Response time high" ×2 followed by "Response time normal" reports 2 problem alerts and 1 recovery alert, and the recommendation is unchanged by the recovery. |
| R1.6 | Lifecycle states follow architecture section 3.2. Every transition is a ledger entry with timestamp and cause. |
| R1.7 | `RECOVERY_VALIDATED` is reached only after the quiet period with no recurrence. For CRITICAL episodes, a confirming source is also required. |
| R1.8 | A problem recurring after recovery returns the episode to `ONGOING` and increments its flap count. Reaching the flapping threshold makes the incident tier C. |
| R1.9 | No incident is closed automatically. Closing requires an analyst action, plus validated recovery for every episode or a closing reason. |
| R1.10 | Every input alert ID, problem or recovery, still appears in exactly one group. |

## R2. Decision history (sponsor section 2)

| ID | Acceptance criterion |
|---|---|
| R2.1 | Every action in architecture section 4 adds exactly one ledger entry with actor, role, UTC timestamp and payload. |
| R2.2 | No ledger entry can be changed or deleted through any API. Any attempt fails and is itself logged. |
| R2.3 | After submit (override with reason X) → return (comment Y) → resubmit (reason Z) → approve (comment W), the ledger and the briefing contain X, Y, Z and W, each with actor and time. |
| R2.4 | Each time the system recommendation is computed, it is recorded with rule ID, rule-set version and evidence alert IDs. A changed recommendation adds an entry and keeps the old one. |
| R2.5 | The hash chain verifies. Altering any stored entry makes verification fail and name the first bad sequence number. |
| R2.6 | The incident state computed from the ledger equals the state shown in the user interface and in the API. |

## R3. Analyst experience (sponsor section 3)

| ID | Acceptance criterion |
|---|---|
| R3.1 | Each group and incident shows its risk tier, with every reason and the alert IDs behind it. |
| R3.2 | Tier A allows one group acknowledgement, and the ledger lists every alert ID it covered. |
| R3.3 | Tier B requires the highlighted alerts (lead, highest severity, one per source, all recoveries) to be reviewed individually before submitting. |
| R3.4 | Tier C requires every alert to be reviewed individually. Each conflict signal in analyst-flow section 3 forces tier C, with one test per signal. |
| R3.5 | Choosing a recommendation other than the system's makes the incident tier C and requires a reason. |
| R3.6 | Every statement in the briefing carries one label: OBSERVED, DERIVED, INFERRED or UNKNOWN. OBSERVED statements cite alert IDs; DERIVED cite a rule; INFERRED cite a catalogue or knowledge version. |
| R3.7 | The summary is generated without any network call. A test fails if the summary code opens a socket. |
| R3.8 | A new alert that raises an incident's tier after acknowledgement returns it to "review needed", and the ledger records why. |

## R4. Application and knowledge intelligence (sponsor section 4)

| ID | Acceptance criterion |
|---|---|
| R4.1 | The resource-to-application lookup is keyed by country. The same resource ID in two countries resolves only within its own country. |
| R4.2 | An unmapped resource shows application UNKNOWN and criticality UNKNOWN, and appears in the blind-spot report. |
| R4.3 | Customer impact is UNKNOWN unless a configured impact field is present on an alert in the incident. With one present, the briefing cites that alert ID and field. |
| R4.4 | A customer-facing dependency appears only as an INFERRED note. It never changes the customer impact field. |
| R4.5 | Knowledge retrieval returns only APPROVED items in the incident's country scope, each with ID and version. With none, it says "No approved procedure found". |
| R4.6 | The briefing answers the seven questions in architecture section 8. Each answer is labelled per R3.6. |
| R4.7 | Probable root cause is always INFERRED, lists the evidence behind each candidate, and lists alternatives when there is more than one candidate. |

## R5. Feedback (sponsor section 5)

| ID | Acceptance criterion |
|---|---|
| R5.1 | Feedback records capture agreement, administrator feedback, root cause, customer impact, false-positive flag and outcome, all linked to an incident. |
| R5.2 | Submitted feedback has no effect on any recommendation until a reviewer different from the submitter approves it. |
| R5.3 | Approved feedback takes effect only as a new version of reference data. Recommendations produced under the old version stay reproducible. |
| R5.4 | No code path changes model weights or retrains a model. |

## R6. Measurement (sponsor section 6)

| ID | Acceptance criterion |
|---|---|
| R6.1 | Each metric in architecture section 10 is computed from ledger and grouping data, by the stated definition. |
| R6.2 | Every metric carries an environment tag. A report never combines synthetic results with pilot or production results, and synthetic figures carry the label "synthetic test result". |
| R6.3 | "Verified hours saved" cannot be computed without a recorded baseline for the same team and environment. |

## Out of scope for the next phase

- Production integration, SSO, a database, notifications and deployment. These
  follow the separate track in production-readiness.md.
- Any external AI API.
- K2 and K3 model stages until the sponsor approves them (open decision D7).
