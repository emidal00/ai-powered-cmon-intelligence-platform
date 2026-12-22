# Next-phase requirements and acceptance criteria

Status: **proposed** (Business Analyst). Each criterion is numbered, testable
with synthetic data, and traced to a sponsor section. QA scenarios that
exercise each criterion are in
[qa-validation-scenarios.md](qa-validation-scenarios.md).

**Package v2, after sponsor decision.** The Architect added criteria R1.11–R1.15,
R3.9–R3.10 and R7–R10 to support the approved and brought-forward scope, and
adjusted R1.7 and R3.2 to match sponsor decisions 2 and 5. These additions are
marked "(v2, Architect)". **They have not yet been reviewed by the Business
Analyst or QA**, and are not presented as such. Sprint assignment is in
[sprint-plan.md](sprint-plan.md).

## R1. Recovery events (sponsor section 1)

| ID | Acceptance criterion |
|---|---|
| R1.1 | An alert whose source state field says it has cleared (for example OK or RESOLVED) is classified `RECOVERY`. |
| R1.2 | Without a state field, a title that matches a recovery phrase in the dictionary is classified `RECOVERY`, and the briefing names the phrase that matched. |
| R1.3 | Any other alert is `PROBLEM`. An alert matching both problem and recovery phrases is `UNCLASSIFIED`, is treated as `PROBLEM`, and is flagged. |
| R1.4 | A `RECOVERY` alert is attached to the problem episode with the same country, resource, category and condition key. It never joins an episode in another country or on another resource. |
| R1.5 | `RECOVERY` alerts are excluded from the duplicate count, the max severity and source corroboration. "Response time high" ×2 followed by "Response time normal" reports 2 problem alerts and 1 recovery alert, and the recommendation is unchanged by the recovery. |
| R1.6 | Lifecycle states follow architecture section 3.2. Every transition is a ledger entry with timestamp and cause. |
| R1.7 | `RECOVERY_VALIDATED` is reached only after the quiet period (default 15 min, configurable per application and per condition) with no recurrence, **and** the checks in R1.11. Where the policy requires it (default: CRITICAL episodes or TIER1 applications, D2), a confirming source is also required. (v2, Architect: adjusted) |
| R1.8 | A problem recurring after recovery returns the episode to `ONGOING` and increments its flap count. Reaching the flapping threshold makes the incident tier C. |
| R1.9 | No incident is closed automatically. Closing requires an analyst action, plus validated recovery for every episode or a closing reason. |
| R1.10 | Every input alert ID, problem or recovery, still appears in exactly one group. |
| R1.11 | (v2, Architect) Monitoring availability: validation requires that every source that reported a problem in the episode has a heartbeat or alert on the same country and resource in `[max(recovery_at, quiet_end − 2 × expected interval), as_of]`. Otherwise the episode stays `RECOVERY_DETECTED`, and the blocker names the source and its last report time. |
| R1.12 | (v2, Architect) The recovery policy is resolved per field: condition, then dictionary default, then application, then global. With several applications, the strictest value wins. The briefing shows the effective policy and the provenance of each value. |
| R1.13 | (v2, Architect) A recovery attaches to the most recent matching problem group on the same key within 24 h. With no match, it forms a recovery-only group with recommendation NO ACTION and the observation "Recovery without a matching problem in this input". |
| R1.14 | (v2, Architect) A problem group's ID depends only on its problem alert IDs. Attaching a recovery does not change it. Without recovery alerts, group IDs equal PR #1's. |
| R1.15 | (v2, Architect) Lifecycle evaluation uses only data at or before an explicit `as_of`. The same inputs and `as_of` give identical states. An `as_of` earlier than any alert is rejected. |

## R2. Decision history (sponsor section 2)

| ID | Acceptance criterion |
|---|---|
| R2.1 | Every action in architecture section 4 adds exactly one ledger entry with actor, role, UTC timestamp and payload. |
| R2.2 | No ledger entry can be changed or deleted through any API. Any attempt fails and is itself logged. |
| R2.3 | After submit (override with reason X) → return (comment Y) → resubmit (reason Z) → approve (comment W), the ledger and the briefing contain X, Y, Z and W, each with actor and time. |
| R2.4 | Each time the system recommendation is computed, it is recorded with rule ID, rule-set version and evidence alert IDs. A changed recommendation adds an entry and keeps the old one. |
| R2.5 | The hash chain verifies. Altering any stored entry makes verification fail and name the first bad sequence number. This proves tamper-**evidence** only. Protection against whole-chain rewriting is a production control (production-readiness.md section 2). (v2, Architect: wording) |
| R2.6 | The incident state computed from the ledger equals the state shown in the user interface and in the API. |

## R3. Analyst experience (sponsor section 3)

| ID | Acceptance criterion |
|---|---|
| R3.1 | Each group and incident shows its risk tier, with every reason and the alert IDs behind it. |
| R3.2 | Tier A allows one group acknowledgement, and the ledger lists every alert ID it covered. Tier A requires max problem severity ≤ WARNING (sponsor decision 5) and every other eligibility rule in analyst-flow section 2. (v2, Architect: adjusted) |
| R3.3 | Tier B requires the highlighted alerts (lead, highest severity, one per source, all recoveries) to be reviewed individually before submitting. |
| R3.4 | Tier C requires every alert to be reviewed individually. Each conflict signal in analyst-flow section 3 forces tier C, with one test per signal. |
| R3.5 | Choosing a recommendation other than the system's makes the incident tier C and requires a reason. |
| R3.6 | Every statement in the briefing carries one label: OBSERVED, DERIVED, INFERRED or UNKNOWN. OBSERVED statements cite alert IDs; DERIVED cite a rule; INFERRED cite a catalogue or knowledge version. |
| R3.7 | The summary is generated without any network call. A test fails if the summary code opens a socket. |
| R3.8 | A new alert that raises an incident's tier after acknowledgement returns it to "review needed", and the ledger records why. |
| R3.9 | (v2, Architect) A group in a situation with more than one group is never tier A. |
| R3.10 | (v2, Architect) Customer-impact evidence present, or a long-running situation, forces tier C. |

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

## R7. Reference data: catalogue and dictionaries (v2, Architect)

| ID | Acceptance criterion |
|---|---|
| R7.1 | Catalogue and dictionary files are validated against the schemas and rules in application-dependency-model.md and application-dictionary-schema.md. An invalid file fails to load with an error naming the file and the field. |
| R7.2 | Only `APPROVED` files load (unless `allow_draft=True`, tests only). Submitter, validator and approver must be three different people. |
| R7.3 | Every entity's country equals the file's country. A dependency referring to a component not in the same file, which includes any other country's component, is rejected. |
| R7.4 | Every report lists the reference versions and content hashes it used. |
| R7.5 | Vocabulary = BASE plus application dictionaries in ascending application-ID order. Conflicting entries between dictionaries that apply to the same component fail at load time. |
| R7.6 | Canonical condition: a source code match, then the largest matching token pattern, then the lowest condition ID. With no match, the class is `unknown` and missing-information item M7 is generated. Hint overrides are shown in the briefing. |
| R7.7 | Without reference data and without recovery alerts, grouping output (groups, IDs, lead alerts) is identical to PR #1. |

## R8. Correlation and root-cause ranking (v2, Architect)

| ID | Acceptance criterion |
|---|---|
| R8.1 | Groups link only by the rules in correlation-strategy.md section 2 (same country, mapped, ≥ min severity, path ≤ max_hops or same component, within the window). Every group is in exactly one situation, and every situation has one country. |
| R8.2 | Situation IDs, rankings, roles, tiers and missing information are identical for any input order (V4). |
| R8.3 | Each candidate shows each feature (F1–F6) with points and evidence. The score equals the sum. Ordering follows the documented tie-break. |
| R8.4 | Root-cause output is always headed "Probable root cause candidates (INFERRED, not a verified cause)" and uses the confidence wording table. No output contains a forbidden phrase. |
| R8.5 | Alternatives, probable symptoms, unexplained components and conflicting evidence C1–C8 are generated by the documented rules, with one test per rule. |
| R8.6 | No source file under `src/` names an expected root cause, score or role for any scenario. Variants V1 and V2 change the leading candidate as documented. |
| R8.7 | An unmapped component is never linked by topology. A concurrent same-country unmapped group appears as M1 in the situation. |
| R8.8 | Dependency cycles are reported (M8, C8). Members of a cycle do not receive F1 from each other. Cycles made only of `hosted_on` or `uses_storage` edges are rejected at load. |

## R9. Recommendation, explanation and missing information (v2, Architect)

| ID | Acceptance criterion |
|---|---|
| R9.1 | Rules 1–4 are unchanged, but use problem alerts only. A recovery-only group is NO ACTION (rule 4). |
| R9.2 | A situation's recommendation is the strongest among its groups. The explanation names the rule, the group and the alert IDs that drove it, and why a lower recommendation does not apply. |
| R9.3 | For CALL, suggested contacts are the `owner_team` and `oncall_ref` of the leading candidate, then of the alternatives, labelled INFERRED with "CMON sends nothing". No code path sends a notification. |
| R9.4 | Missing-information items M1–M8 are each generated by their rule in correlation-strategy.md section 5, with one test each. |
| R9.5 | Customer impact is UNKNOWN unless a configured evidence field is present on a problem alert of the application's components. With one present, the statement cites the alert ID, field and value. |
| R9.6 | The report header shows `as_of`, configuration, reference versions, environment `synthetic`, and "synthetic test result" on totals. |
| R9.7 | The mobile banking demonstration shows all nine sponsor demonstration points, as listed in sprint-plan.md section 6.3, from generic logic. |

## R10. Country segregation at every layer (v2, Architect)

| ID | Acceptance criterion |
|---|---|
| R10.1 | `analyse` partitions by country before any processing. Each stage raises an error if given inputs from more than one country. |
| R10.2 | Reference lookups use only the alert's country `ReferenceData`. An IQ alert never resolves through the JO catalogue, even with an identical resource ID. |
| R10.3 | The API rejects an incident that mixes countries (existing). From Sprint 2, `/api/state?country=XX` returns only that country's data. |
| R10.4 | From Sprint 2, ledger entries carry country, and each country has its own hash chain. Verifying one country's chain needs no other country's data. |
| R10.5 | Production controls for the data, API, retrieval, authorization and audit layers are specified in production-readiness.md section 3. They are out of scope for the prototype and are listed so they are not mistaken for done. |

## Out of scope for the next phase

- Production integration, SSO, a database, notifications and deployment. These
  follow the separate track in production-readiness.md.
- Any external AI API.
- Any model use on real data. Local models only in synthetic evaluation (sponsor decision 6).
- Automatic suppression, remediation or closure (sponsor decision 10).
