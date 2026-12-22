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

**Package v2.1.** The BA and QA have now reviewed v2 independently. The
Architect's responses are recorded in
[reviews/architect-response.md](reviews/architect-response.md), and the
resulting criteria are in section R11, marked "(v2.1, Architect, pending BA)".
The BA owns their final wording.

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
| R9.7 | The mobile banking demonstration shows all nine sponsor demonstration points, from generic logic, on the scenario in demonstration-scenario.md (v2.1: the XA/XB scenario replaces the JO scenario that sprint-plan section 6.3 used to hold). |

## R10. Country segregation at every layer (v2, Architect)

| ID | Acceptance criterion |
|---|---|
| R10.1 | `analyse` partitions by country before any processing. Each stage raises an error if given inputs from more than one country. |
| R10.2 | Reference lookups use only the alert's country `ReferenceData`. An IQ alert never resolves through the JO catalogue, even with an identical resource ID. |
| R10.3 | The API rejects an incident that mixes countries (existing). From Sprint 2, `/api/state?country=XX` returns only that country's data. |
| R10.4 | From Sprint 2, ledger entries carry country, and each country has its own hash chain. Verifying one country's chain needs no other country's data. |
| R10.5 | Production controls for the data, API, retrieval, authorization and audit layers are specified in production-readiness.md section 3. They are out of scope for the prototype and are listed so they are not mistaken for done. |

## R11. Changes after the independent BA and QA reviews (v2.1, Architect, pending BA)

These criteria respond to [reviews/ba-review.md](reviews/ba-review.md) and
[reviews/qa-design-review.md](reviews/qa-design-review.md). Each row gives the
finding it comes from. The BA owns the final wording (W6) and may merge these
rows into the R1–R10 tables. Where a row here conflicts with a row above, this
row applies. The interfaces they test are in [sprint-plan.md](sprint-plan.md)
section 3.

### Recovery (REC)

| ID | Acceptance criterion | From |
|---|---|---|
| R1.14 (amended) | With no reference data supplied, and with no recovery alerts, group IDs, members and leads equal PR #1's. With reference data, R7.7 applies. | QA-D-34a |
| R1.16 | A phrase-derived recovery is UNCLASSIFIED (treated as PROBLEM, flagged) when (a) the title contains a negation phrase, or (b) its severity is above the recovery ceiling (default INFO). "Connection pool not back to normal" CRITICAL is a PROBLEM for Rules 1–4. A source `state` field always wins. | QA-D-01 |
| R1.17 | RECOVERY_VALIDATED needs all of V1–V5 (sprint-plan I-7) at the country's `as_of`. Each failed check is shown as a blocker naming the source and the time. In particular: (a) a source silent at `as_of` blocks validation; (b) the recovery alert itself never counts as liveness; (c) a `healthy=False` check after the recovery blocks validation; (d) a source that reported the problem and never cleared blocks validation unless it is registered stateless; (e) silence never counts as recovery. | BA-05, QA-D-02 to QA-D-05 |
| R1.18 | Every recovery alert is in a recovery group, never in a problem group. A linked recovery group names the problem group it recovers. A recovery with no matching problem forms an unlinked recovery group and raises M11. Recovery groups are excluded from recommendation counts. | BA-07 (REC-8), QA-D-07 |
| R1.19 | The quiet period is resolved per application (condition policy, then application policy, then global), and the strictest value is taken across the component's applications. The report shows the policy ID, version and level used. | BA-06, QA-D-09 |
| R1.20 | Flapping = at least 3 problem-recovery cycles (recurrences + 1) whose recoveries fall in the last 60 min before `as_of`, counted over all episodes of the same key and condition. A flapping episode is never shown as validated without the word "flapping". | QA-D-08 |
| R1.21 | Operator text for lifecycle states: RECOVERY_DETECTED is "Recovery reported, not yet confirmed"; RECOVERY_VALIDATED is "Recovery confirmed by evidence". No state is called "closed" or "resolved". | BA-20 |

### Decision history and review (REV)

| ID | Acceptance criterion | From |
|---|---|---|
| R2.7 | The ledger records `tier_assigned`, `correlation_accepted`, `correlation_rejected`, `candidates_snapshot`, `group_reviewed` (with the covered alert IDs), `administrator_called`, `follow_up_complete` and `access_denied`. `submitted` records the override direction. `system_recommended` is written on open, on change, and as a snapshot at submit and approve, never for an identical recomputation. | BA-11, BA-12 |
| R3.11 | A group review is accepted only if the alert IDs shown equal the group's current members. Otherwise it is rejected with "Group changed: N new alerts", and nothing is recorded as reviewed. | BA-16 |
| R3.12 | Recording an administrator call is possible in every status, including DRAFT. It never waits for submission or approval. **(Default pending sponsor decision SD-1.)** | BA-13 |
| R3.13 | Only a downgrade override (to a lower recommendation) forces tier C and a reason. An upgrade needs a reason only. | BA-18 |
| R3.14 | Tier A is assigned only when every tier A condition in sprint-plan I-10 holds. Among them: a matched dictionary condition, a mapped component whose criticality (including transitive dependants' applications) is known and not TIER1, no M1, M2 or M3, and ≤ 20 problem alerts. Any CRITICAL alert, of any event type, gives tier C. | BA-14, BA-15, QA-D-01, QA-D-12, QA-D-17 |
| R3.15 | The approval view shows: the recommendation and its rule; the analyst's decision and any override with its direction and reason; the tier and its reasons; the highlighted alerts; the alerts reviewed individually or by group; the leading and alternative candidates; conflicting evidence; missing information; the recovery state; customer impact. (BA owns the final list.) | BA-19 |
| R3.16 | The CMON record ends at "Decision approved". An optional "Mark CMON follow-up complete" records an external reference. There is no closing of an incident in CMON. | BA-10 |

### Catalogue, dictionaries and policies (CAT, DIC)

| ID | Acceptance criterion | From |
|---|---|---|
| R7.8 | Loading rejects, naming the file and the field: an edge to an unknown component; a component in two countries' files used across countries; a duplicate component ID; an application without criticality; a dictionary that changes a BASE synonym; an empty match pattern; a policy that refers to an unknown application or condition; a source without a valid interval. A single-token match pattern loads with a lint warning. | BA-24, BA-25, QA-D-28 |
| R7.9 | Every report lists the catalogue, dictionary and policy versions and hashes it used. | BA-24 |
| R7.10 | Removing a component's dictionary changes only that application's conditions (to "not matched"; M8), and never changes grouping in any other application. | BA-25 |
| R7.11 | An unmapped resource gets "application UNKNOWN, criticality UNKNOWN", takes part in no link, and raises M1 or M1s. | BA-24 |

### Correlation and root cause (COR, RCA)

| ID | Acceptance criterion | From |
|---|---|---|
| R4.8 | Two episodes are linked only by rules L1–L3 (correlation-strategy section 2.2). Every link shown cites its path and the catalogue version. | BA-26 |
| R4.9 | The analyst can accept or reject each correlated group when opening a record from a situation. Both lists are recorded. | BA-26 (COR-5) |
| R4.10 | Renaming every resource consistently (V-RENAME) gives the same situations, links, roles and recommendations, apart from the order of fully tied candidates. | BA-26 (COR-6), BA H-4 |
| R8.9 | Ranking applies F1–F7 and the tie-break in correlation-strategy section 3. A provider whose problem starts more than 60 s after a dependant's problem gets F7 (−2). The report prints the sensitivity line whenever removing F3 and F7 changes the leading candidate. "Strong rule support" appears only under the section 3.5 conditions. | BA-27, QA-D-13, QA-D-15 |
| R8.10 | Every component in a situation has exactly one role: leading, alternative, probable symptom or unexplained. A probable symptom is shown with the earlier provider problem it depends on. | BA-27 |
| R8.11 | Conflicting evidence C1–C12 is generated by the stated rules alone. The heading is "Probable root cause candidates (INFERRED, not a verified cause)". | BA-27, QA-D-30 |

### Explanation and missing information (EXP, MIS)

| ID | Acceptance criterion | From |
|---|---|---|
| R9.8 | The explanation of each situation recommendation states: the rule and its input alerts; a counterfactual ("Without a CRITICAL alert this situation would be MONITOR"); for MONITOR, what would make it CALL; the suggested first contacts (pending D17, "CMON sends nothing"). | BA-28 |
| R9.9 | Customer impact is OBSERVED only when a configured impact field on a problem alert of an affected application exceeds its threshold. The report then cites the alert, field, value and threshold. A value at or below the threshold gives "No impact observed in <field>; overall customer impact UNKNOWN". | BA-30 |
| R9.10 | Missing information M1–M11 (correlation-strategy section 5) appears in every situation report, or the line "No gaps detected against the configured checks". | BA-29, QA-D-11 |
| R9.11 | The report answers the nine sponsor demonstration points under nine fixed headings (architect-response.md, BA-31 row). | BA-31 |

### Segregation (SEG)

| ID | Acceptance criterion | From |
|---|---|---|
| R10.3 (amended) | `/api/state` without `?country=` returns 400. An ID from another country returns the same 404 as an unknown ID, and the attempt is logged as `access_denied`. A preview export requires `--country` and contains only that country. | BA-32, QA-D-19 |
| R10.6 | `as_of` is per country. Adding an alert in XB never changes any XA output (QA-AOF-02). `analyse` rejects an `as_of` earlier than the latest alert of that country, and ignores later heartbeats with a count in the report. | QA-D-10, QA-D-26 |
| R10.7 | Report totals are per country. There is no cross-country sum in any report, API response or preview. | QA-D-19 |
| R10.8 | Reference caches are keyed by `(country, resource_id)`. V-SWAP gives the same conclusions with the countries exchanged. | QA-D-19 |
| R10.9 | Every workflow action checks that the actor's synthetic country scope includes the record's country. | BA-32 |

### Measurement (MEA)

| ID | Acceptance criterion | From |
|---|---|---|
| R6.4 | `metrics.py` computes BA MEA-1 to MEA-6. Every figure is tagged with its environment ("synthetic test result"). No figure is called a saving without a baseline captured under D10. | BA-23, BA-33 |

## Out of scope for the next phase

- Production integration, SSO, a database, notifications and deployment. These
  follow the separate track in production-readiness.md.
- Any external AI API.
- Any model use on real data. Local models only in synthetic evaluation (sponsor decision 6).
- Automatic suppression, remediation or closure (sponsor decision 10).
