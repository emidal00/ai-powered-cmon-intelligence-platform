# Next-phase requirements and acceptance criteria

Status: **v2.1, final Business Analyst wording (W6, Abd)**. Not yet verified by
QA: a criterion is done only when Lara (QA) reports it PASS from her own run.
Each criterion is numbered, testable with synthetic data, and traced to a
sponsor section or review finding. QA scenarios are in
[qa-validation-scenarios.md](qa-validation-scenarios.md) and
[reviews/qa-design-review.md](reviews/qa-design-review.md) section 4.

History of this file:
- **v1**: drafted by the main session before the roles were split.
- **v2, after the sponsor decision**: the Architect added R1.11–R1.15,
  R3.9–R3.10 and R7–R10, and adjusted R1.7 and R3.2.
- **v2.1**: the BA ([reviews/ba-review.md](reviews/ba-review.md)) and QA
  ([reviews/qa-design-review.md](reviews/qa-design-review.md)) reviewed v2
  independently. The Architect answered in
  [reviews/architect-response.md](reviews/architect-response.md) and added the
  R11 rows. In W6 the BA reviewed every v2.1 row and finalised the wording of
  the whole file. The changes and the BA's reasons are in
  [reviews/ba-w6-notes.md](reviews/ba-w6-notes.md).
- **W6c, after sponsor decision SD-4b**: the BA added section R12 (follow-up
  review after material new evidence) from the Architect's binding rules in
  [sprint-plan.md](sprint-plan.md) section 9.5, and added the two new ledger
  actions to R2.1 and R2.7. Conflicts and open questions are in
  [reviews/ba-w6-notes.md](reviews/ba-w6-notes.md) section 7.
- **W6d, after sponsor decisions SD-1 to SD-5 (SD-4b re-confirmed)**: the BA
  added sections R13 (SD-2, one review per equivalence class), R14 (SD-3,
  recovered CRITICAL checklist) and R15 (SD-5, verified ownership against
  inferred contact) from the Architect's binding rules in
  [sprint-plan.md](sprint-plan.md) section 9.6; rewrote every row marked
  "depends on SD-1" to "depends on SD-5" so that it follows Emi's decision
  (marker "decided SD-n"); and amended R12 to the
  section 9.6.6 answers. Rows that still depend on a pending sponsor item are
  marked "depends on SD-8" or "depends on SD-9". Mismatches with Emi's wording
  and open questions are in [reviews/ba-w6-notes.md](reviews/ba-w6-notes.md)
  section 8.

How to read the markers:

| Marker | Meaning |
|---|---|
| (v2.1, agreed by Abd) | Architect's v2.1 row, accepted by the BA, possibly with clarified wording |
| (W6, Abd: reworded) | An earlier row reworded by the BA in W6 so that it is self-contained, agrees with v2.1, or can PASS as written. The intent is unchanged unless the notes say otherwise. |
| (W6, Abd: new) | A criterion the BA added in W6 |
| (W6b) | Reworded or added by the BA in W6b after the Architect's binding rulings on Omar's phase-2 design choices (sprint-plan section 9.4, O-1 to O-10). The reason is in [reviews/ba-w6-notes.md](reviews/ba-w6-notes.md) section 6. |
| (SD-4b, W6c) | Added or reworded by the BA in W6c after the sponsor decided SD-4b ([sponsor-decisions.md](sponsor-decisions.md)) and the Architect ruled sprint-plan section 9.5. The reason is in [reviews/ba-w6-notes.md](reviews/ba-w6-notes.md) section 7. |
| (W6d) | Added or reworded by the BA in W6d after Emi decided SD-1 to SD-5 and re-confirmed SD-4b ([sponsor-decisions.md](sponsor-decisions.md)), and the Architect ruled sprint-plan section 9.6. The reason is in [reviews/ba-w6-notes.md](reviews/ba-w6-notes.md) section 8. |
| decided SD-n | The row follows Emi's recorded decision SD-n (verbatim in [sponsor-decisions.md](sponsor-decisions.md)). It replaces an earlier "depends on SD-n" marker. |
| **Known gap** | A disclosed prototype exception that does not meet a sponsor requirement. It must be listed in the PR description and is removed in production. |
| **Withdrawn** | Kept only so the ID stays stable. It is not tested. The reason is given. |
| **Deferred** | Valid, but not in this delivery (sprint-plan section 1.2). It is not tested in this delivery. |
| depends on SD-n | Written against the built default of a sponsor item that is still **pending** (since W6d only SD-8 and SD-9; defaults in [sponsor-decisions.md](sponsor-decisions.md) and sprint-plan 9.6.6). If the sponsor decides otherwise, the BA rewrites the criterion. |

**Rule for conflicts.** IDs are never renumbered. Where an R11 row and an
earlier row cover the same behaviour, the earlier row has been reworded to
agree or withdrawn. No two active rows should conflict. If QA finds a
conflict, it goes back to the BA (CLAUDE.md handoff table).

**Synthetic data.** Examples use the codes XA and XB (ISO user-assigned, not
real countries) and invented hosts that are **not** part of the demonstration
scenario, so that no example here is an answer key for the demonstration.

## R1. Recovery events (sponsor section 1)

| ID | Acceptance criterion |
|---|---|
| R1.1 | An alert whose source `state` field is OK, RESOLVED, CLEARED or RECOVERED (any letter case) is classified `RECOVERY`, labelled OBSERVED. A `state` of PROBLEM gives `PROBLEM`. Any other `state` value is rejected at load. (W6, Abd: reworded) |
| R1.2 | Without a `state` field, a title that matches a recovery phrase in the applicable vocabulary is classified `RECOVERY`, unless R1.16 makes it `UNCLASSIFIED`. The report names the phrase that matched and the vocabulary version. (W6, Abd: reworded) |
| R1.3 | Any other alert is `PROBLEM`. An alert matching both a token recovery phrase and a problem phrase is `UNCLASSIFIED`. Every `UNCLASSIFIED` alert is grouped and decided as `PROBLEM`, and flagged "event type unclear" in the report. (W6, Abd: reworded) |
| R1.4 | A `RECOVERY` alert can be linked only to a problem group with the same country, resource, category and condition (R1.13). It is never linked to a problem group in another country or on another resource. (W6, Abd: reworded) |
| R1.5 | `RECOVERY` alerts are excluded from the duplicate count, the maximum severity and source corroboration. Example: "Response time high" MAJOR ×2 from `apm-agent` on `xa-test-app01`, then "Response time back to normal" INFO: the report shows 2 problem alerts in one problem group and 1 recovery alert in one linked recovery group, and the recommendation is the same as without the recovery. A recovery never changes a **group** recommendation. It changes a **situation** recommendation only through R14: a recovered CRITICAL whose checks K0–K6 all PASS gives MONITOR under "Rule 1R", never NO ACTION; any FAIL or UNKNOWN keeps CALL. In this example there is no CRITICAL alert, so R14 does not apply and the recommendation is unchanged. Decided SD-3. (W6, Abd: reworded; W6d: SD-3 exception added) |
| R1.6 | Episode states are DETECTED, ONGOING, RECOVERY_DETECTED and RECOVERY_VALIDATED. There is no CLOSED state. Transitions: first problem → DETECTED; another problem → ONGOING; a linked recovery → RECOVERY_DETECTED; all checks of R1.17 pass → RECOVERY_VALIDATED; a problem after a recovery → ONGOING, with the flap count +1. For an episode whose groups belong to an open record, every transition adds one `lifecycle_changed` ledger entry with the event time, the previous and new state, the cause and the triggering alert ID (or "checks passed" for validation). A recomputation that finds no new transition adds nothing. (W6, Abd: reworded, QA-D-20) |
| R1.7 | `RECOVERY_VALIDATED` is reached only when every check in R1.17 passes. The quiet period comes from R1.19 (default 15 min). Confirmation by a second source is required when the episode's maximum severity is CRITICAL, when the component is unmapped and the severity is MAJOR or higher, or when the resolved policy requires it (D2 default as changed in v2.1). (W6, Abd: reworded) |
| R1.8 | A problem after a recovery returns the episode to ONGOING and adds 1 to its flap count. A flapping episode (R1.20) makes its situation review tier C, with the reason "flapping". (W6, Abd: reworded) |
| R1.9 | No record is closed automatically, and CMON has no "close" action. The CMON record ends at "Decision approved" (R3.16). Incident closure remains in the bank's approved incident management system; CMON is decision support only. Test: no API route, UI control or ledger action closes a record, and a text search of the rendered UI finds no status "Closed". Decided SD-4. (W6, Abd: reworded; W6d: decided, the conditional v1 wording removed) |
| R1.10 | Every input alert ID, problem or recovery, appears in exactly one group. |
| R1.11 | **Withdrawn** (W6, Abd): superseded by R1.17. The v2 liveness window was anchored at the end of the quiet period, so a source silent at `as_of` could still pass (QA-D-02). |
| R1.12 | **Withdrawn** (W6, Abd): superseded by R1.19. The v2 field order (condition, dictionary default, application, global) is replaced by a per-application chain, then the strictest across applications (QA-D-09). |
| R1.13 | A recovery R links to the problem group P with the same key and condition (R1.4) when P's first problem is at or before R and R is at most 24 h after P's last problem (inclusive). If several match: latest last problem first, then the higher match score, then the lower anchor alert ID. With no match, R is in an unlinked recovery group (R1.18). Example: problem 2026-03-10 08:00:00 and recovery 2026-03-11 08:00:00 link; a recovery at 08:00:01 does not. (W6, Abd: reworded) |
| R1.14 | **Withdrawn wording** (W6, Abd): replaced by "R1.14 (amended)" in R11. The v2 wording was false once reference data is supplied (QA-D-34a). |
| R1.15 | Lifecycle evaluation uses only data at or before an explicit `as_of`, given per country (R10.6). The same inputs and the same `as_of` give identical states. An `as_of` earlier than the latest alert of that country is rejected with an error naming the country and that alert's time. Heartbeats after `as_of` are ignored, and the report states how many. (W6, Abd: reworded, QA-D-26) |

## R2. Decision history (sponsor section 2)

| ID | Acceptance criterion |
|---|---|
| R2.1 | Each of these actions adds exactly one ledger entry with country, record ID, actor, role, UTC timestamp and payload: `opened`, `system_recommended` (recording rule in R2.4), `tier_assigned`, `reviewed`, `group_reviewed`, `correlation_accepted`, `correlation_rejected`, `candidates_snapshot`, `submitted`, `returned`, `approved`, `administrator_called`, `follow_up_complete`, `lifecycle_changed`, `access_denied`, `review_needed` (R3.17), `follow_up_required` (R12.12) and `follow_up_trigger` (R12.15). Refused actions follow R2.8. Feedback actions are deferred with R5. (W6, Abd: reworded, BA-03; W6b: `review_needed` added, sprint-plan 9.4 O-5; SD-4b, W6c: `follow_up_required` and `follow_up_trigger` added, sprint-plan 9.5.2) |
| R2.2 | No ledger entry can be changed or deleted through any API. Any attempt fails and is itself logged (R2.8). (W6, Abd: reworded) |
| R2.3 | After submit (override with reason X) → return (comment Y) → resubmit (reason Z) → approve (comment W), the ledger and the briefing contain X, Y, Z and W, each with actor and time. |
| R2.4 | A `system_recommended` entry, with rule ID, rule-set version, reference versions and evidence alert IDs, is added: (a) when the record is opened; (b) whenever the computed recommendation, rule or evidence set differs from the last recorded entry; (c) at every submit and approve, the recommendation is recomputed immediately before the `submitted` or `approved` entry is written; if it differs from the last `system_recommended` entry, a new `system_recommended` entry is written first. The `submitted` and `approved` payloads then carry `system_recommended_seq` and `system_recommended_hash`, which point to the last `system_recommended` entry, so they always identify the recommendation the human saw. An identical recomputation adds no entry, at submit and approve too. A changed recommendation adds an entry and keeps the old one. Test: submit with no change in between adds exactly one entry (`submitted`), whose `system_recommended_seq` equals the sequence number of the last `system_recommended` entry; submit after a change adds two (`system_recommended`, then `submitted` pointing to it). (W6, Abd: reworded, BA-11; W6b: (c) is a reference, not a new snapshot entry, sprint-plan 9.4 O-2) |
| R2.5 | The hash chain verifies. Altering any stored entry makes verification fail and name the first bad sequence number. This proves tamper-**evidence** only. Protection against whole-chain rewriting is a production control (production-readiness.md section 2). No document or screen calls the ledger "tamper-proof". (W6, Abd: reworded; last sentence from BA-12) |
| R2.6 | The record state computed from the ledger equals the state shown in the user interface and in the API. |

## R3. Analyst experience (sponsor section 3)

| ID | Acceptance criterion |
|---|---|
| R3.1 | Each situation in the report, and each record in the user interface and API, shows its review tier with the operator text ("Quick review", "Key-evidence review", "Full review"). Every tier reason is one statement that names the rule and the alert IDs or M-codes behind it. Example: "Full review: CRITICAL alert XT-9 on xa-test-db01". (W6, Abd: reworded, QA-D-20) |
| R3.2 | Tier A allows one "Mark group reviewed" action per group. Its `group_reviewed` ledger entry lists every alert ID it covered. Eligibility is R3.14. The output labels the tier A rules "(pending D3 confirmation)" until the sponsor confirms the list. (W6, Abd: reworded) |
| R3.3 | Tier B: the highlighted alerts must each be reviewed individually before a group review of the remaining alerts is accepted, and before submit. Highlighted = the lead alert; the highest-severity alert; for each distinct source, its highest-severity alert, then the earliest, then the lowest alert ID; and every recovery alert. (W6, Abd: reworded, BA-22) |
| R3.4 | Tier C: "Mark group reviewed" is refused, and submit is refused until every alert in the record is covered either by an individual review or by an equivalence-class review (R13.4); the refusal names the uncovered alert IDs. Each conflict signal below forces tier C, with at least one test per signal: (1) two sources differ by 2 or more severity levels on the same condition; (2) a recovery and a problem are interleaved on one episode, or the episode is flapping (R1.20); (3) the leading candidate's groups have a lower recommendation than another group in the situation; (4) after `recovery_at`, a source sent a `healthy=False` check on the resource, **or** a source that reported the problem has not cleared, meaning it has no linked recovery after the last problem, no `healthy=True` check on the resource after `recovery_at`, and is not registered stateless; (5) a component whose own group is MAJOR or higher maps to applications of different criticality. The v1 signal 6 (approved feedback marks a frequent false positive) is deferred with R5. Decided SD-2: repeats with equivalent evidence are reviewed once per class (R13); every UNCLASSIFIED alert is still reviewed on its own. (W6, Abd: reworded, QA-D-20, QA-D-24; W6d: class review added) |
| R3.5 | Choosing a recommendation other than the system's requires a reason. Only a downgrade also makes the record tier C (R3.13). (W6, Abd: reworded, BA-18) |
| R3.6 | Every statement carries exactly one label, cited as follows. OBSERVED: values read from alert or heartbeat fields; cites alert IDs or heartbeat (source, resource, time). DERIVED: deterministic results from observed facts and lookups in approved, versioned reference data; cites the rule ID, or the reference ID and version. INFERRED: statements that go beyond the data (may be affected, class hint, ranking, role, confidence, supporting or conflicting interpretation, suggested contact); cites its basis. UNKNOWN: missing evidence; says what would resolve it. A statement is each line under the report's nine headings (R9.11) and in the record summary, and each such line starts with exactly one label. The full table is correlation-strategy section 8. (W6, Abd: reworded, BA-21, BA-22, D-3) |
| R3.7 | The summary is generated without any network call. A test fails if the summary code opens a socket. |
| R3.8 | An alert that joins a group of a record after review is shown as "N not yet reviewed" and is not covered by any earlier review or group review. Submit is refused until those alerts are reviewed under the record's current tier. If the new alert raises the tier, a `tier_assigned` entry records the old tier, the new tier and the reason, and alerts covered only by a group review must be reviewed again as the new tier requires. For a record pending approval, R3.17 also applies. (W6, Abd: reworded, BA-16 REV-7) |
| R3.9 | A situation with more than one problem episode is never tier A. (W6, Abd: reworded; v2 said "more than one group", which a linked recovery group or a chained repeat group would trigger) |
| R3.10 | Each of these forces tier C, with its own reason: customer impact OBSERVED (R9.9); a long-running situation (span over 60 min, the DERIVED observation "long-running situation"); a shared-infrastructure link (R4.8 observation). (W6, Abd: reworded) |

## R4. Application and knowledge intelligence (sponsor section 4)

| ID | Acceptance criterion |
|---|---|
| R4.1 | The resource-to-application lookup is keyed by country. The same resource ID in two countries resolves only within its own country. |
| R4.2 | An unmapped resource shows "application UNKNOWN, criticality UNKNOWN" and raises M1s in its own situation, and M1 in other qualifying situations (R9.12). The v1 "blind-spot report" is deferred with backlog B-14; it is not part of this criterion. (W6, Abd: reworded, QA-D-20) |
| R4.3 | **Withdrawn** (W6, Abd): superseded by R9.9. Presence of an impact field is not enough; the value must exceed its threshold (BA-30). |
| R4.4 | A customer-facing dependency appears only as an INFERRED note. It never changes the customer impact statement. |
| R4.5 | **Deferred** (knowledge retrieval K1 is out of this delivery, sprint-plan 1.2). Wording kept for the next delivery: knowledge retrieval returns only APPROVED items in the record's country scope, each with ID and version. With none, it says "No approved procedure found". |
| R4.6 | Every situation report contains the nine headings of R9.11, in that order, each present even when empty, and every line under them is labelled per R3.6. Investigation steps from runbooks (K1) are deferred with R4.5. (W6, Abd: reworded, QA-D-20; the v1 "seven questions" are replaced by the nine headings) |
| R4.7 | Probable root cause is always INFERRED, lists the evidence behind each candidate, and lists alternatives when there is more than one candidate. |

## R5. Feedback (sponsor section 5)

**R5.1–R5.3 are deferred**: feedback capture is out of this delivery
(sprint-plan 1.2). R5.4 applies now.

| ID | Acceptance criterion |
|---|---|
| R5.1 | **Deferred.** Feedback records capture agreement, administrator feedback, root cause, customer impact, false-positive flag and outcome, all linked to a record. |
| R5.2 | **Deferred.** Submitted feedback has no effect on any recommendation until it is validated by the owner and approved by a reviewer who is neither the submitter nor the validator (R2.9 comparison). (W6, Abd: reworded to sponsor decision 7) |
| R5.3 | **Deferred.** Approved feedback takes effect only as a new version of reference data. Recommendations produced under the old version stay reproducible. |
| R5.4 | No code path changes model weights or retrains a model. |

## R6. Measurement (sponsor section 6)

| ID | Acceptance criterion |
|---|---|
| R6.1 | `metrics.py` computes, per country, from ledger and grouping data: total alerts; problem and recovery alerts; duplicate problem alerts (problem alerts minus problem groups); CALL recommendations per group and per situation; individual review actions and group review actions; time to first look (first alert → `opened`), handling time (`opened` → first `submitted`) and decision time (`submitted` → `approved`); `administrator_called` count and calls per situation. Metrics that need approved feedback (confirmed false positives, unnecessary calls, candidate precision) are shown as "not available: needs approved feedback (deferred)". (W6, Abd: reworded, BA-03, BA-33) |
| R6.2 | Every metric carries an environment tag. A report never combines synthetic results with pilot or production results, and synthetic figures carry the label "synthetic test result". |
| R6.3 | "Verified hours saved" cannot be computed without a recorded baseline for the same team, country and environment. The attempt is refused with a message. (W6, Abd: reworded) |

## R7. Reference data: catalogue and dictionaries (v2, Architect; reviewed by Abd in W6)

| ID | Acceptance criterion |
|---|---|
| R7.1 | Catalogue, dictionary, source-registry and policy files are validated against the schemas and rules in application-dependency-model.md, application-dictionary-schema.md and R7.8. An invalid file fails to load with an error naming the file and the field. (W6, Abd: reworded) |
| R7.2 | Only `APPROVED` files load (unless `allow_draft=True`, tests only). Submitter, validator and approver must be three different people under the R2.9 comparison. (W6, Abd: reworded) |
| R7.3 | Every entity's country equals the file's country. A dependency referring to a component not in the same file, which includes any other country's component, is rejected. |
| R7.4 | Every report lists the version and SHA-256 content hash of every catalogue, dictionary, source registry and policy file it used (same as R7.9). (W6, Abd: reworded) |
| R7.5 | Vocabulary = BASE plus application dictionaries in ascending application-ID order. Conflicting entries between dictionaries that apply to the same component fail at load time, naming both dictionaries. (W6, Abd: reworded) |
| R7.6 | Canonical condition: a source code match, then the largest matching token pattern, then the lowest condition ID. With no match, the class is `unknown`, and the report raises M7 (the application has a dictionary) or M8 (it has none). Hint overrides are shown in the report. (W6, Abd: reworded) |
| R7.7 | Without reference data and without recovery alerts, grouping output (groups, IDs, lead alerts) is identical to PR #1. |

## R8. Correlation and root-cause ranking (v2, Architect; reviewed by Abd in W6)

| ID | Acceptance criterion |
|---|---|
| R8.1 | Groups link only by R4.8 (same country; both components mapped; both episodes at least WARNING, D19; activity within 10 min; same component or a catalogue path of at most 2 edges, D18). Every group is in exactly one situation, and every situation has one country. (W6, Abd: reworded) |
| R8.2 | Situation IDs, situation keys, rankings, roles, tiers and missing information are byte-identical for any input order (V-SHUFFLE, 5 seeds, plus 20 shuffles). (W6, Abd: reworded) |
| R8.3 | Each candidate shows each feature F1–F7 with its points and evidence. The score equals the sum. Ordering follows the tie-break `(-score, -explained count, first problem time, resource ID)`. (W6, Abd: reworded) |
| R8.4 | Root-cause output is always headed "Probable root cause candidates (INFERRED, not a verified cause)" and uses the confidence wording table (correlation-strategy 3.5). No output contains "root cause is", "caused by", "confirmed cause", "customer impact confirmed" or "tamper-proof". The wording never points to candidates that do not exist: when a situation has no alternative candidate, its confidence wording does not contain "check the alternatives" (or any instruction to check alternatives) and the report states that no alternative candidate was found. Test: a single-candidate situation with moderate confidence; a text search of its report finds no "alternatives" instruction. The exact replacement sentence is set in the correlation-strategy 3.5 table by the Architect. (W6, Abd: reworded; W6d: no-alternative case, answering Lara's A-3) |
| R8.5 | Alternatives, probable symptoms, unexplained components and conflicting evidence C1–C12 are generated by the documented rules (R8.10, R8.11), with one test per rule. (W6, Abd: reworded) |
| R8.6 | No file under `src/cmon/**/*.py` contains a demonstration resource ID, alert ID, team name, application ID or title, and no score or role literal next to a resource ID. Only data files under `src/cmon/scenarios/` and `src/cmon/reference_data/` may contain them. QA checks this with a text search over every literal listed in demonstration-scenario.md sections 2–3. Each of V-NET, V-DB and V-CAT gives a leading candidate different from the base scenario, as the QA oracle states. (W6, Abd: reworded, QA-D-20; the withdrawn JO variants V1 and V2 are replaced) |
| R8.7 | An unmapped component is never linked by topology. It raises M1s in its own situation, and M1 in a same-country situation with at least 2 mapped components whose activity is within 10 min of it. (W6, Abd: reworded) |
| R8.8 | Dependency cycles are reported (M10, C8). Members of one strongly connected component get no F1 from each other, are excluded from each other's F2, and do not trigger C6 on each other. Cycles made only of `runs_on` or `stores_in` edges are rejected at load. (W6, Abd: reworded; v2 cited M8, which now means "no dictionary") |

## R9. Recommendation, explanation and missing information (v2, Architect; reviewed by Abd in W6)

| ID | Acceptance criterion |
|---|---|
| R9.1 | Rules 1–4 are unchanged, but use problem and UNCLASSIFIED alerts only. A recovery group is NO ACTION (rule 4) and is excluded from recommendation counts. A recovery-only group of MAJOR or higher is flagged and gives tier C (R3.14). (W6, Abd: reworded) |
| R9.2 | A situation's recommendation is the strongest among its groups. The explanation names the rule, the group and the alert IDs that drove it, and why a lower recommendation does not apply. |
| R9.3 | For CALL, suggested contacts are the component-level `owner_team` and `oncall_ref` of the leading candidate, then of each alternative in rank order. Each contact line is labelled INFERRED ("Suggested first contact (INFERRED from ranking)"), shows the component's ownership status (VERIFIED or NOT VERIFIED with its reason, R15.2–R15.3) next to it, and ends with "CMON sends nothing". The label "(pending D17)" no longer appears. A component with no owner shows "contact UNKNOWN" and raises M9 (R15.4). No code path sends a call, page or notification (R15.6). Decided SD-5. (W6, Abd: reworded; W6d: decided, ownership status added, D17 label removed) |
| R9.4 | Missing-information items M1, M1s and M2–M11 are each generated by their rule in correlation-strategy section 5, with at least one test each. Applicability by situation type is R9.12. (W6, Abd: reworded) |
| R9.5 | **Withdrawn** (W6, Abd): superseded by R9.9 (thresholds, BA-30). |
| R9.6 | The report header shows, per country: `as_of`, configuration, reference versions and hashes, environment `synthetic`, the number of ignored heartbeats, and "synthetic test result" on totals. (W6, Abd: reworded) |
| R9.7 | The mobile banking demonstration shows all nine sponsor demonstration points, from generic logic, on the scenario in demonstration-scenario.md (the XA/XB scenario replaces the withdrawn JO scenario). |

## R10. Country segregation at every layer (v2, Architect; reviewed by Abd in W6)

| ID | Acceptance criterion |
|---|---|
| R10.1 | `analyse` partitions by country before any processing. Each stage raises an error if given inputs from more than one country. |
| R10.2 | Reference lookups use only the alert's country `ReferenceData`. An XB alert never resolves through the XA catalogue, dictionaries, source registry or policies, even with an identical resource ID. (W6, Abd: reworded; synthetic codes) |
| R10.3 | **Withdrawn wording** (W6, Abd): replaced by "R10.3 (amended)" in R11, which in W6b is limited to country-scoped servers and records the legacy-view **known gap** (with R10.10 and R10.11). |
| R10.4 | Ledger entries carry country, and each country has its own hash chain. Verifying one country's chain needs no other country's data. (W6, Abd: reworded; "from Sprint 2" removed because the ledger is in this delivery) |
| R10.5 | Production controls for the data, API, retrieval, authorization and audit layers are specified in production-readiness.md section 3. They are out of scope for the prototype and are listed so they are not mistaken for done. |

## R11. Changes after the independent BA and QA reviews (v2.1)

These rows respond to [reviews/ba-review.md](reviews/ba-review.md) and
[reviews/qa-design-review.md](reviews/qa-design-review.md). The Architect
drafted them; the BA finalised the wording in W6. Each row gives its source
finding. The binding interfaces are in [sprint-plan.md](sprint-plan.md)
section 3; exact parameters are in correlation-strategy.md where cited.

### Recovery (REC)

| ID | Acceptance criterion | From |
|---|---|---|
| R1.14 (amended) | With no reference data supplied, and with no recovery alerts, group IDs, members and leads equal PR #1's. With reference data, R7.7 applies. (v2.1, agreed by Abd) | QA-D-34a |
| R1.16 | A phrase-derived recovery (no `state` field) is `UNCLASSIFIED` (treated as PROBLEM, flagged) when (a) the title contains a negation phrase anywhere (BASE: not, no, never, unable, cannot, failed to, still not), or (b) its severity is above the recovery ceiling (default INFO). Examples on `xa-test-db01`: "Connection pool not back to normal" CRITICAL is UNCLASSIFIED, and counts as a CRITICAL problem for Rules 1–4; "Response time back to normal" WARNING is UNCLASSIFIED (severity guard); "Response time back to normal" INFO is RECOVERY. A source `state` field always wins: `state` OK at CRITICAL is RECOVERY. (v2.1, agreed by Abd) | QA-D-01 |
| R1.17 | RECOVERY_VALIDATED requires all of these at the country's `as_of`. V1: the quiet period (R1.19) has passed since `recovery_at`. V2: every source that reported the problem has an expected interval in the source registry (else "monitoring availability UNKNOWN for <source>"), reported with no gap above 2 × interval across the quiet period, reported at least once after `recovery_at`, and reported within 2 × interval before `as_of`. V3: every such source has cleared: a linked recovery from it after the last problem, a `healthy=True` check from it on the resource after `recovery_at`, or it is registered stateless. V4: no `healthy=False` check on the resource after `recovery_at`. V5: confirmation, where required (R1.7), by a linked recovery from a second source or a `healthy=True` check from another source whose condition matches the episode (a generic check counts only if the policy allows it). Each failed check is a blocker naming the source and its last report time. In particular: silence never counts as recovery; the recovery alert itself never counts as a report for V2. (v2.1, agreed by Abd; checks stated inline) | BA-05, QA-D-02 to QA-D-05 |
| R1.18 | Every recovery alert is in a recovery group, never in a problem group. A linked recovery group names the problem group it recovers. A recovery with no matching problem (R1.13) forms an unlinked recovery group and raises M11. Recovery groups are excluded from recommendation counts. (v2.1, agreed by Abd) | BA-07 (REC-8), QA-D-07 |
| R1.19 | The quiet period and confirmation flag are resolved for each application of the component (condition policy, then application policy, then global), then the strictest value is taken across those applications (longest quiet period; confirmation required if any requires it). An unmapped component uses the global policy. The report shows, per field, the policy ID, version and level used. (v2.1, agreed by Abd) | BA-06, QA-D-09 |
| R1.20 | A **cycle** is a run of problem alerts followed by a linked recovery; it is counted once, at the time of the first recovery after that run, however many sources sent a recovery. An episode is **flapping** when at least 3 cycles have their recovery time in `[as_of − 60 min, as_of]`, counted over all episodes with the same country, resource, category and condition. A run that has not yet recovered is not a cycle (it is covered by conflict signal 2). Example on `xa-test-db01`, `db-mon`: P 10:00, R 10:05, P 10:15, R 10:20, P 10:30, R 10:35. At `as_of` 10:55: 3 cycles, flapping, flap count 2. At `as_of` 11:06: 2 cycles (10:20, 10:35), not flapping. A flapping episode is never shown as validated without the word "flapping". (v2.1, agreed by Abd; cycle definition clarified) | QA-D-08 |
| R1.21 | Operator text for lifecycle states: RECOVERY_DETECTED is "Recovery reported, not yet confirmed"; RECOVERY_VALIDATED is "Recovery confirmed by evidence", followed by the evidence alert IDs and heartbeat references. **Heartbeat references** are, for each source checked under R1.17 V2: the first and the last heartbeat it sent between `recovery_at` and `as_of`, each as (source, resource, time), plus the number of heartbeats in between; and every `healthy=True` check used for V3 or V5, as (source, resource, time, condition). Not every heartbeat is listed. Test: a validated episode whose one source sent heartbeats at `recovery_at` + 5, 10, 15 and 20 min shows exactly two heartbeat references for that source (+5 and +20) and the count 2 for those in between. No state is called "closed" or "resolved". (v2.1, agreed by Abd; W6d: heartbeat references defined, answering Lara's A-5) | BA-20, QA W10 A-5 |

### Decision history and review (REV)

| ID | Acceptance criterion | From |
|---|---|---|
| R2.7 | The ledger records `tier_assigned` (on open and whenever the tier or its reasons change), `correlation_accepted`, `correlation_rejected`, `candidates_snapshot`, `group_reviewed` (with the covered alert IDs), `administrator_called`, `follow_up_complete`, `lifecycle_changed`, `access_denied`, `review_needed` (R3.17), `follow_up_required` (R12.12) and `follow_up_trigger` (R12.15). The `opened` entry of a follow-up record carries `follow_up_of` and `carried_reviewed_ids` (R12.12, R12.13). `submitted` records the override direction (none, up or down) and, with `approved`, the reference to the recommendation seen (R2.4 c). `system_recommended` follows R2.4. Every record, including one opened from a briefing-only dataset, has a `tier_assigned` entry at open; for a briefing-only dataset it is tier C with the reason "briefing-only dataset; no tier computed". (v2.1, agreed by Abd; W6b: `review_needed`, the R2.4 c reference and the briefing-only `tier_assigned` entry added, sprint-plan 9.4 O-2, O-4, O-5; SD-4b, W6c: follow-up actions and `opened` keys added, sprint-plan 9.5.2) | BA-11, BA-12 |
| R2.8 | **Refused actions.** These refusals add one `access_denied` entry (attempted action, reason, actor as typed, or "unauthenticated request" when there is no actor): (a) approve or return by a person who may not approve (R2.9); (b) any action, or any API read of a record ID, outside the actor's country scope (R10.3, R10.9); (c) any attempt to change or delete a ledger entry (R2.2); (d) approval refused because evidence changed since submission (R3.17), or because a `follow_up_trigger` was written since the last submission (R12.15); (e) a human action whose typed actor equals `cmon-system` after R2.9 normalisation (R12.18), written in the record's country chain. For (b), the entry is written in the target country's chain, under these record IDs: the existing record ID for an action on or read of a record; the pseudo-record `"open-attempt"` for an attempt to open a record, with `situation_key` and the requested group IDs in the payload (never the record ID the record would have had); and the pseudo-record `"state"`, actor "unauthenticated request", for `/api/state` asked for another country. For (b), (c) and (e), at most one entry per record (or pseudo-record) per logging interval is written, and the next entry carries the count of refusals not logged. These refusals add **no** entry and are shown to the user only: missing override reason, missing return comment, submit before the required reviews, stale group review (R3.11), group review on tier C, unknown IDs, text too long, and an action not allowed in the current status. Test: each listed refusal changes the ledger length by exactly 1 or by 0 as stated. Test for `"open-attempt"`: after a refused open attempt on XB, a later real XB record's history does not begin with an `access_denied` entry. (W6, Abd: new; answers Lara's R2.1 question; W6b: chain and record IDs for (b), sprint-plan 9.4 O-6; W6d: (d) extended and (e) added, sprint-plan 9.6.6 Q7, Q8) | QA ledger testing |
| R2.9 | **Same person (four-eyes).** The approver must not be the same person as the opener, or as any analyst who submitted any version of the record. In the prototype, typed names are compared after: Unicode NFKC normalisation, removal of control and format characters (Unicode Cc and Cf, for example a zero-width space), collapsing whitespace runs to one space and trimming, and lower-casing. The same rule applies to the three roles of R7.2. Same person: "Ana Lee", "ana lee", "  ANA   LEE ", "Ana Lee" followed by a zero-width space, "Ana" + no-break space + "Lee", full-width "Ａｎａ Ｌｅｅ". Different people (known limit of typed names): "Ana Lée", "A. Lee", and a name with a Cyrillic look-alike letter. The Python service and the browser preview give the same result for every example. Typed-name comparison prevents accidental self-approval only; it is not authentication. Production compares SSO identities (production-readiness.md). (W6, Abd: new; answers QA-HIS-06) | QA-HIS-06 |
| R3.11 | A group review is accepted only if the alert IDs shown equal the group's current members. Otherwise it is rejected with "Group changed: N new alerts", and nothing is recorded as reviewed. (v2.1, agreed by Abd) | BA-16 |
| R3.12 | Recording an administrator call is possible in every status (DRAFT, PENDING_APPROVAL, RETURNED, APPROVED). It never waits for review, submission or approval, and never changes the status. Nothing added in W6d gates it: an unreviewed equivalence class (R13), a "Rule 1R" MONITOR situation (R14) and an open follow-up (R12) each still accept `record_call`. Test: record a call on a DRAFT record with no review, on a record whose situation is Rule 1R MONITOR (worked example D1), and on an APPROVED record with an open follow-up; each is accepted, adds one `administrator_called` entry and leaves the status unchanged. Decided SD-1. (v2.1, agreed by Abd; W6d: decided, test extended) | BA-13 |
| R3.13 | Only a downgrade override (CALL → MONITOR or NO ACTION, MONITOR → NO ACTION) forces tier C and a reason. An upgrade needs a reason only. (v2.1, agreed by Abd) | BA-18 |
| R3.14 | Tier A is assigned only when **all** of these hold: maximum problem severity WARNING or lower (MINOR is never tier A; INFO is allowed, Q3 default); recommendation MONITOR or NO ACTION; a single problem episode; **one condition**, meaning every problem alert matched the same dictionary condition ID (an alert with no matched condition, class `unknown`, makes the situation tier B); severity spread of at most one level; a mapped component whose effective criticality, including transitive dependants' applications, is known and not TIER1; no UNCLASSIFIED alert and no unlinked recovery; no conflict signal (R3.4); no M1, M2 or M3; at most 20 problem alerts. Any CRITICAL alert, of any event type, gives tier C. Example: 3 WARNING "Filesystem usage high" alerts on a mapped TIER3 host, all matching `filesystem_usage`, with nothing else in the situation: tier A. The same alerts on a host whose application has no dictionary: tier B, reason "condition not recognised (M8)". The output labels the rule "(pending D3 confirmation)". (v2.1, agreed by Abd; "one condition" defined) | BA-14, BA-15, QA-D-01, QA-D-12, QA-D-17 |
| R3.15 | The approval view shows, on one screen without further navigation: (1) the system recommendation, its rule ID and version, and its input alert IDs, and, whenever R14.1 shows it, the full K0–K6 checklist; (2) the analyst's decision, the override direction and the reason; (3) any change to the system recommendation since submission (old, new, triggering alert IDs) and any alert added since submission (R3.17); (4) the tier and its reasons; (5) the highlighted alerts (R3.3 definition) for tier B **and tier C** records (in tier C they are the alerts shown in full as class representatives or classes of one, R13.6); for a tier A record this element reads "none (Quick review)"; (6) which alert IDs were reviewed individually and which were covered by each group review or equivalence-class review (for a class review also the class key and representative, R13.7), with reviewer and time; (7) the leading and alternative candidates under the heading "Probable root cause candidates (INFERRED, not a verified cause)"; (8) the conflicting evidence; (9) the missing information; (10) the recovery state of each episode, with the policy ID, version and level, and any blockers; (11) customer impact with its basis; (12) whether the administrator was called, when and by whom ("Call already placed at HH:MM by <name>"), decided SD-1; (13) the correlated groups accepted and rejected when the record was opened, and groups removed or added later with their reasons (R12.13); (14) the earlier submissions and return comments. Test: each element is present in the approval view of a record opened from the demonstration scenario. (v2.1, agreed by Abd; final list; W6d: checklist in (1), highlighted alerts in tier C in (5) answering Lara's A-1, class reviews in (6), later group changes in (13)) | BA-19, QA W10 A-1 |
| R3.16 | The CMON record ends at "Decision approved". An optional "Mark CMON follow-up complete" records an external reference and is logged as `follow_up_complete`. There is no closing of a record in CMON. Depends on SD-4. (v2.1, agreed by Abd) | BA-10 |
| R3.17 | **New evidence while pending approval.** If an alert joins a record while it is PENDING_APPROVAL, the record stays PENDING_APPROVAL (it never moves back to DRAFT), and one `review_needed` entry is written per update, listing all the new alert IDs of that update (not one entry per alert). Approval is refused until that alert has been reviewed. The refusal names the alert IDs, says "return the record to the analyst", and is logged (R2.8 d). Return stays possible. After the return, the analyst reviews the new alerts under the current tier (R3.8) and resubmits. Example: record with XT-1 and XT-2, both reviewed, submitted; XT-3 joins the same group, which writes one `review_needed` entry listing XT-3 while the status stays PENDING_APPROVAL; approve is refused naming XT-3; return is accepted; the analyst reviews XT-3 and resubmits; approve is accepted. Recording an administrator call is never blocked by this rule (R3.12). (W6, Abd: new; answers Lara's C3; W6b: status and `review_needed` entry stated, sprint-plan 9.4 O-5) | QA ledger testing (C3), BA-16 |
| R3.18 | **Operator wording.** On screen: group acknowledgement is "Mark group reviewed (alerts stay visible and recorded)"; tiers are "Quick review", "Key-evidence review", "Full review"; labels are "Seen in alerts", "Calculated by rule", "Inferred, not confirmed", "Unknown: <what is missing>"; NO ACTION is "No administrator action needed now (alerts kept)"; the record is a "decision record". Test: a text search of the rendered user interface and report finds none of "acknowledge", "suppress", "validated", "closed" or "root cause confirmed" without its qualifier. (W6, Abd: new; BA-20 was accepted, and this makes it testable) | BA-20 |

### Catalogue, dictionaries and policies (CAT, DIC)

| ID | Acceptance criterion | From |
|---|---|---|
| R7.8 | Loading rejects, naming the file and the field: an edge to an unknown component; an edge or entry that refers to a component defined in another country's file; a duplicate component ID; an application without criticality; a dictionary that changes a BASE synonym; an empty match pattern; a policy that refers to an unknown application or condition; a source without a valid interval. A single-token match pattern loads with a lint warning. (v2.1, agreed by Abd; the cross-country item reworded for clarity) | BA-24, BA-25, QA-D-28 |
| R7.9 | Every report lists the catalogue, dictionary, source registry and policy versions and hashes it used. (v2.1, agreed by Abd) | BA-24 |
| R7.10 | Removing a component's dictionary changes only that application's conditions (to "not matched"; M8), and never changes grouping in any other application or country. (v2.1, agreed by Abd) | BA-25 |
| R7.11 | An unmapped resource gets "application UNKNOWN, criticality UNKNOWN", takes part in no link, and raises M1 or M1s (R8.7). (v2.1, agreed by Abd) | BA-24 |

### Correlation and root cause (COR, RCA)

| ID | Acceptance criterion | From |
|---|---|---|
| R4.8 | Two episodes are linked only when L1 same country; L2 their activity intervals are within 10 min of each other (inclusive); L3 same component, or a directed catalogue path of at most 2 edges in either direction, where the intermediate component need not be alerting. Both components must be mapped and both episodes at least WARNING. Every link shown cites its path and the catalogue version. Parameters: correlation-strategy section 7 (D18, D19). (v2.1, agreed by Abd; rule stated inline; hop limit per D-1) | BA-26 |
| R4.9 | The analyst can accept or reject each correlated group when opening a record from a situation. Both lists are recorded. A rejected group stays in its situation, keeps all its alerts, and can be opened as a separate record. (v2.1, agreed by Abd) | BA-26 (COR-5) |
| R4.10 | Renaming every resource consistently (V-RENAME) gives the same situations, links, roles and recommendations, apart from the order of fully tied candidates. (v2.1, agreed by Abd) | BA-26 (COR-6), BA H-4 |
| R8.9 | Ranking applies F1–F7 and the tie-break in correlation-strategy section 3. A provider whose problem starts more than 60 s after a dependant's problem gets F7 (−2). The report prints the sensitivity line whenever removing F3 and F7 changes the leading candidate. "Strong rule support" appears only when the margin is at least 3, there is no conflicting evidence against the leading candidate, and its F2 is at least 2. (v2.1, agreed by Abd) | BA-27, QA-D-13, QA-D-15 |
| R8.10 | Every component in a situation has exactly one role: leading, alternative, probable symptom or unexplained. A probable symptom is shown with the earlier provider problem it depends on. (v2.1, agreed by Abd) | BA-27 |
| R8.11 | Conflicting evidence C1–C12 is generated by the stated rules alone. The heading is "Probable root cause candidates (INFERRED, not a verified cause)". An empty conflicting-evidence list reads "none found". (v2.1, agreed by Abd) | BA-27, QA-D-30 |

### Explanation and missing information (EXP, MIS)

| ID | Acceptance criterion | From |
|---|---|---|
| R9.8 | The explanation of each situation recommendation states: the rule and its input alert IDs; a counterfactual naming the nearest unmet or decisive threshold ("Without a CRITICAL alert this situation would be MONITOR"); for MONITOR and NO ACTION, what is being watched and which evidence would make it CALL; for CALL, the suggested first contacts with their ownership status (R9.3, R15; "CMON sends nothing"; decided SD-5); and when an episode that drove a Rule 1 CALL is RECOVERY_DETECTED or RECOVERY_VALIDATED, the recovery state, time and evidence IDs next to the recommendation, plus the K0–K6 checklist (R14.1). The recommendation stays CALL unless every check PASSes, in which case it is MONITOR under "Rule 1R" with the R14.11 wording (decided SD-3). (v2.1, agreed by Abd; MONITOR/NO ACTION and recovery display added from BA-28 EXP-4 and BA-08 EXP-6; W6d: SD-3 and SD-5 decided) | BA-28, BA-08 |
| R9.9 | Customer impact is OBSERVED only when a configured impact field on a problem alert of an affected application's component exceeds its threshold. The report then cites the alert, field, value and threshold. A value at or below the threshold gives "No impact observed in <field> (value, threshold); overall customer impact UNKNOWN". No configured field gives "UNKNOWN: no customer-impact field configured for <application>". Recovery alerts and unmapped components never set customer impact. (v2.1, agreed by Abd) | BA-30 |
| R9.10 | Every situation report has a "Missing information" section listing each applicable item of M1, M1s and M2–M11, or the line "No gaps detected against the configured checks". It is never blank. Each item names what would resolve it. (v2.1, agreed by Abd) | BA-29, QA-D-11 |
| R9.11 | The report answers the nine sponsor demonstration points under these fixed headings, in order: What happened; Related events; Affected applications; Probable root cause candidates (INFERRED, not a verified cause); Supporting and conflicting evidence; Recommendation; Why this recommendation; Missing information; Recovery. (v2.1, agreed by Abd; headings stated inline) | BA-31 |
| R9.12 | **Missing information by situation type.** Every generator is evaluated for every situation, and the generator's own condition decides. As a result: (a) an **unmapped** single-group situation can raise M1s, M3, M5, M6 and M11, and never M1, M2, M4, M7, M8, M9 or M10; (b) a mapped situation whose only problems are **INFO** (below the correlation minimum, so it is a single-episode situation) can raise M2, M3, M4, M6, M7, M8 and M9, and never M1, M1s, M5, M10 or M11 (an unlinked recovery joins only a situation with an eligible episode); (c) a mapped **single-group** situation of WARNING or higher can raise every item except M1 (needs at least 2 mapped components), M1s (mapped) and M10 (needs at least 2 affected components); (d) a situation holding **only an unlinked recovery group** raises M11, plus M1s if unmapped, and nothing else. (W6, Abd: new; answers Lara's question 5) | QA-D-11 |

### Segregation (SEG)

| ID | Acceptance criterion | From |
|---|---|---|
| R10.3 (amended) | **Scope (prototype):** this criterion applies to **country-scoped servers**, meaning a server started with `--country`, or one serving the mobile dataset (which requires `--country`). On a country-scoped server: (a) `/api/state` without `?country=` returns 400 and adds no ledger entry; (b) `/api/state?country=` naming another country returns 404, the same status code and body as a country code that holds no data, and is logged per R2.8 b (pseudo-record `"state"`), while a country code that holds no data is not logged; (c) an ID from another country gets exactly the same status code and body as an unknown ID **on the same route** (GET routes: 404; POST action routes: 400 "unknown incident"), and the attempt is logged as `access_denied` (R2.8 b), while an ID that exists in no country is not logged; (d) a preview export requires `--country` and contains only that country. **Known gap** (disclosed prototype exception, sprint-plan 9.4 O-1): a server started without `--country` on the legacy multi-country shift, demo or synthetic dataset does not enforce `?country=` and behaves as in PR #1. This does not meet the sponsor's correction that segregation is enforced at the API layer. It is allowed only with R10.10 and R10.11, must be listed as a known gap in the PR description, and is removed in production, where every endpoint is country-scoped (production-readiness.md section 3, R10.5). (v2.1, agreed by Abd; W6b: scope, per-route identity and known gap, sprint-plan 9.4 O-1, O-6, O-7) | BA-32, QA-D-19, sprint-plan 9.4 O-1 |
| R10.6 | `as_of` is per country. Adding an alert in XB never changes any XA output (QA-AOF-02). `analyse` rejects an `as_of` earlier than the latest alert of that country, and ignores later heartbeats with a count in the report. (v2.1, agreed by Abd) | QA-D-10, QA-D-26 |
| R10.7 | Report totals are per country. There is no cross-country sum in any intelligence report, in any API response or page of a country-scoped server, or in any preview export. The unscoped legacy views are covered by the R10.3 known gap and R10.10, not by this row. (v2.1, agreed by Abd; W6b: scoped to match R10.3, sprint-plan 9.4 O-1) | QA-D-19 |
| R10.8 | Reference caches are keyed by `(country, resource_id)`. V-SWAP gives the same conclusions with the countries exchanged. (v2.1, agreed by Abd) | QA-D-19 |
| R10.9 | On a country-scoped server, every workflow action, including recording a call and follow-up complete, checks that the actor's synthetic country scope includes the record's country. A refused action is logged (R2.8 b). Intelligence records exist only on country-scoped servers (R10.11); the PR #1 incident workflow on an unscoped legacy view is covered by the R10.3 known gap. (v2.1, agreed by Abd; W6b: scoped to match R10.3, sprint-plan 9.4 O-1) | BA-32 |
| R10.10 | **Banner on unscoped views.** On a server started without `--country` (legacy shift, demo or synthetic dataset), every page load of every view shows, above the alert and incident content, the exact text "Multi-country demonstration view: not country-segregated (prototype only)". On a country-scoped server, and in a preview export (which is always country-scoped, R10.3 d), the text does not appear. Test: load each view of an unscoped server and of an `--country XA` server and search the rendered page for the exact text: present on every unscoped view, absent on every scoped view. (W6b: new, sprint-plan 9.4 O-1 b) | sprint-plan 9.4 O-1 |
| R10.11 | **Intelligence data is never served unscoped.** A server that is not country-scoped serves no situation, intelligence report, ledger read, and no workflow action on an intelligence record. Test: on an unscoped server, every such route (GET and POST) returns a 4xx response whose body contains no situation ID, situation key, record ID, ledger entry, candidate or recommendation, and writes no ledger entry; the rendered page shows no Situations view, intelligence report, ledger view or intelligence-record control. On an `--country XA` server the same routes with `?country=XA` succeed. (W6b: new, sprint-plan 9.4 O-1 a) | sprint-plan 9.4 O-1 |

### Measurement (MEA)

| ID | Acceptance criterion | From |
|---|---|---|
| R6.4 | `metrics.py` computes BA MEA-1 to MEA-6. Every figure is tagged with its environment ("synthetic test result"). No figure is called a saving without a baseline captured under D10. (v2.1, agreed by Abd) | BA-23, BA-33 |

## R12. Follow-up review after material new evidence (SD-4b, W6c)

**Operator need.** A shift lead approved a decision on the evidence of the
time. New alerts arrive afterwards. The analyst on shift needs to know, without
re-reading the whole record, whether the new evidence changes the risk, the
customer impact or the recommendation. If it does, a linked review must be
waiting in the queue. The approved decision must stay exactly as it was
approved, as evidence of what was known and decided at that time.

Sponsor decision (SD-4b, Emi): "preserve the original approved decision and
create a linked follow-up review whenever new material evidence changes the
risk, impact or recommendation." Binding rules: [sprint-plan.md](sprint-plan.md)
section 9.5. These rows supersede sprint-plan 9.1 W5b-4's "the analyst may open
a follow-up record (Increment 2)": the follow-up is now created by the system
and is in this delivery (W7b). Conflicts the BA found are listed in
[reviews/ba-w6-notes.md](reviews/ba-w6-notes.md) section 7. Rows that the
section-7 questions could change are marked "(see W6c-Qn)".

**W6d update.** The Architect answered W6c-Q1, Q3 and Q5–Q10 in sprint-plan
9.6.6, and R12.2, R12.11, R12.13, R12.14, R12.15, R12.18 and R12.21 now follow
those answers. Emi then decided the two sponsor questions herself:
- **SD-8** (was W6c-Q2): a follow-up is required "whenever new evidence
  materially changes severity, customer impact, affected services, probable
  root cause, recovery status, recurrence risk or recommended action".
  Thresholds are set per application, and duplicates alone count only past a
  recurrence threshold. This **replaces** the "increases only" default.
  T1–T7 stay as the increase triggers. The decrease, recovery-status and
  recurrence triggers and the per-application thresholds wait for the
  Architect's sprint-plan 9.7 and are marked "pending §9.7" (R12.10, R12.23).
- **SD-9** (was W6c-Q4): anyone who initiated, prepared or submitted the
  follow-up is excluded from approving it, and the original approver may
  approve it (R12.17).

### Worked example A: the comparator on snapshots (one change at a time)

These are unit-level cases for `material_changes(baseline_snapshot,
current_snapshot, new_alert_ids)`. All data is synthetic and not part of the
demonstration scenario. Each case starts from baseline **B** and changes only
what the row says.

Baseline **B**: country XA, `as_of` 2026-03-10 09:00:00 UTC, one situation
(key `S-XA-1`), one group on `xa-test-app07` (mapped, application
`TEST-APP-LEDGER`, TIER2) with alerts XT-201, XT-202, XT-203, "Response time
high", MAJOR, source `apm-agent`. Snapshot values: recommendation MONITOR;
tier B; conflict signals none; customer impact "No impact observed in
`txn_failure_rate` (2, threshold 5)"; episode states
`[{xa-test-app07, response_time_high, RECOVERY_DETECTED, blockers []}]`;
leading candidate `xa-test-app07`; affected applications {TEST-APP-LEDGER};
effective criticality TIER2; maximum severity MAJOR; catalogue XA-TEST-CAT v3;
`alert_ids` [XT-201, XT-202, XT-203] (W6d, sprint-plan 9.6.6 Q1).

| Case | New alert IDs (time UTC) | Current snapshot differs from B only in | Expected codes | Expected informational line |
|---|---|---|---|---|
| A1 | XT-204 (09:06) | recommendation CALL | T1 | none |
| A2 | XT-205 (09:06) | customer impact OBSERVED, XT-205 `txn_failure_rate` 9, threshold 5 | T2 | none |
| A3 | XT-206 (09:06) | tier C | T3 | none |
| A4 | XT-207 (09:06) | conflict signals {1} | T4 | none |
| A5 | none | episode `(xa-test-app07, response_time_high)` is ONGOING | T5 | none |
| A6 | XT-208 (09:06) | leading candidate `xa-test-db07` | T6 | none |
| A7 | XT-209 (09:06) | maximum severity CRITICAL | T7 | none |
| A8 | XT-210 (09:06) | nothing (a repeat of "Response time high", MAJOR) | none | none |
| A9 | none | catalogue XA-TEST-CAT v4, effective criticality TIER1 | none | "Reference data changed since approval (XA-TEST-CAT v3 → XA-TEST-CAT v4)" |
| A10 | XT-211 (08:59, delivered late) | maximum severity CRITICAL | T7 (W6d: E holds because XT-211 is not in the baseline's `alert_ids`, R12.2) | none |
| A11 | XT-213 (09:06) | nothing from the alert (a repeat of "Response time high", MAJOR); catalogue XA-TEST-CAT v4, effective criticality TIER1 | none (W6d: reference versions differ, so T6 cannot create a follow-up, R12.11 b) | "T6 changed since approval; possibly due to the reference-data change XA-TEST-CAT v3 → XA-TEST-CAT v4" |
| A12 | XT-214 (09:06), "Response time high", CRITICAL | recommendation CALL (Rule 1), tier C, maximum severity CRITICAL; catalogue XA-TEST-CAT v4 | T1, T7 create the follow-up (W6d, R12.11 b) | "T3 changed since approval; possibly due to the reference-data change XA-TEST-CAT v3 → XA-TEST-CAT v4" (see W6d-Q5) |

In real updates one alert often fires several triggers at once (a CRITICAL
alert typically fires T1, T3 and T7 together). The unit cases isolate them.

### Worked example B: the store, end to end

1. Record **A** (XA), tier B, one group holding XT-201 to XT-203. XT-201
   (the highlighted lead) is reviewed individually, and XT-202 and XT-203 are
   covered by one group review. Analyst `analyst-x` submits, and approver
   `approver-y` approves. The `approved` entry references baseline B (episode
   ONGOING in this example). (W6d: review detail added for R12.14)
2. XT-204 "Response time high", CRITICAL, 09:06, joins the same group. The
   recommendation becomes CALL, the tier C, the maximum severity CRITICAL.
   - A's chain gains exactly one `follow_up_required` entry: triggers T1, T3,
     T7 with one-line reasons, baseline seq and hash, current snapshot
     reference, follow-up record ID **F1**. All earlier entries of A are
     byte-identical; A's status is still APPROVED.
   - **F1** is DRAFT, opened by `cmon-system`, `follow_up_of: A`,
     `carried_reviewed_ids: [XT-201, XT-202, XT-203]`, tier C. XT-201 counts
     as reviewed, because it was reviewed individually in A. XT-202 and
     XT-203 had only a tier B group review, so they must be reviewed again
     under tier C. XT-204 is new and needs review. (W6d, sprint-plan 9.6.6 Q6)
   - A's record view shows "Follow-up review required: T1, T3, T7" with a link
     to F1.
3. XT-212, 09:09, from a second source two severity levels apart (conflict
   signal 1), joins while F1 is still DRAFT. F1 gains one `follow_up_trigger`
   entry (T4). No second follow-up record is created. A gains no entry.
4. `analyst-z` does one equivalence-class review of {XT-201, XT-202, XT-203}
   (R13). `analyst-x` reviews XT-204 and XT-212 (each a class of one) and
   submits F1. Approval of F1 by
   `analyst-x` (submitted it) or `analyst-z` (prepared it) is refused and
   logged (R2.8 a). Approval by `approver-y`, who approved A, is accepted
   (R12.17, decided SD-9). (W6d)
5. XT-215, 09:20, on `xa-test-db07`, makes `xa-test-db07` the leading
   candidate. F1 is now the baseline. F1 gains `follow_up_required` (T6), and
   a new DRAFT record **F2** is created with `follow_up_of: F1`. A gains no
   entry.

### Criteria

| ID | Acceptance criterion | From |
|---|---|---|
| R12.1 | **The approved record is never changed.** When any follow-up rule in R12 runs on an APPROVED record: every ledger entry that existed for it before the update is byte-identical afterwards (same sequence numbers, payloads and hashes, and its country's chain still verifies, R2.5); its status stays APPROVED; its `approved` entry and the `system_recommended` entry it references are unchanged; no entry `returned`, `submitted`, `approved`, `reviewed` or `group_reviewed` is added to it. The only entry any R12 rule adds to it is `follow_up_required` (R12.12). Test: hash the record's entries before and after worked example B steps 2, 3 and 5; the hashes of the earlier entries are equal and the only added entry is the one `follow_up_required` of step 2. (SD-4b, W6c) | sprint-plan 9.5 |
| R12.2 | **Precondition E (by alert IDs).** Material evidence needs E: `new_alert_ids` is non-empty, **or** T5 fires. `new_alert_ids` is the set of alert IDs in the record's situations (matched by `situation_key`, including groups that joined after approval) that are not in the baseline snapshot's `alert_ids`. A late-delivered alert, whose timestamp is before the baseline's `as_of`, counts. The baseline is the `system_recommended` entry referenced by the latest `approved` entry (`system_recommended_seq` and `_hash`, R2.4 c). If the baseline snapshot has no `alert_ids` key (an older snapshot), E falls back to "an alert later than the baseline's `as_of`", and the record view states that the timestamp rule was used because the snapshot has no `alert_ids`. Tests: (a) case A5 (no new alert, T5) gives T5; (b) case A10 (XT-211 at 08:59, before `as_of` 09:00, not in `alert_ids`, maximum severity now CRITICAL) gives T7; (c) a current snapshot differing from B in recommendation, tier and severity, with `new_alert_ids` empty and no T5, gives no trigger; (d) case A10 against a copy of B without `alert_ids` gives no trigger and shows the fallback statement. (SD-4b, W6c; W6d: E by IDs, sprint-plan 9.6.6 Q1) | sprint-plan 9.5.1, 9.6.6 Q1 |
| R12.3 | **T1, recommendation.** With E, T1 fires when the recommendation of any situation of the record is higher than in the baseline, in the order NO ACTION < MONITOR < CALL. Tests: case A1 gives exactly T1; MONITOR → CALL and NO ACTION → MONITOR each fire; an equal recommendation does not. (SD-4b, W6c) | sprint-plan 9.5.1 |
| R12.4 | **T2, impact.** With E, T2 fires when customer impact moves from UNKNOWN or "not observed" to OBSERVED, or when OBSERVED is newly present for a field or application that was not OBSERVED in the baseline. The reason cites the alert ID, field, value and threshold (R9.9). Tests: case A2 gives exactly T2; UNKNOWN → OBSERVED fires; baseline OBSERVED on `txn_failure_rate` of TEST-APP-LEDGER, current additionally OBSERVED on `login_failure_rate`, fires; OBSERVED on the same field and application with a higher value does not fire. (SD-4b, W6c) | sprint-plan 9.5.1 |
| R12.5 | **T3, risk (tier).** With E, T3 fires when the review tier is higher than in the baseline, in the order A < B < C. Tests: case A3 gives exactly T3; A → B fires; C → C does not. (SD-4b, W6c) | sprint-plan 9.5.1 |
| R12.6 | **T4, risk (conflict).** With E, T4 fires when a conflict signal (1–5, R3.4) is present that was not in the baseline. The reason names the signal number. Tests: case A4 gives exactly T4; baseline {1}, current {1, 4} fires naming 4; baseline {1}, current {1} does not. (SD-4b, W6c) | sprint-plan 9.5.1 |
| R12.7 | **T5, risk (lifecycle regression).** T5 fires when an episode, matched by `(resource_id, condition_id)`, was RECOVERY_DETECTED or RECOVERY_VALIDATED in the baseline and is now ONGOING or DETECTED, or was RECOVERY_VALIDATED and now has a blocker (R1.17). T5 needs no new alert (R12.2). Tests: case A5 gives exactly T5; RECOVERY_VALIDATED → RECOVERY_VALIDATED with a new "not reporting since" blocker fires; matching uses `(resource_id, condition_id)`, so the same episode under a changed episode ID still fires; DETECTED → ONGOING does not fire. (SD-4b, W6c) | sprint-plan 9.5.1 |
| R12.8 | **T6, risk (candidate, applications, criticality).** With E, T6 fires when the rank-1 candidate's `resource_id` differs from the baseline's, or an affected application appears that was not in the baseline, or the `effective_criticality` is higher than in the baseline. Tests: case A6 gives exactly T6; a new affected application fires; TIER2 → TIER1 fires; the same leading candidate with a different score does not fire (R12.10 d). (SD-4b, W6c) | sprint-plan 9.5.1 |
| R12.9 | **T7, risk (severity).** With E, T7 fires when the maximum severity in the record's situations is higher than in the baseline. Tests: case A7 gives exactly T7; MAJOR → MAJOR does not fire. (SD-4b, W6c) | sprint-plan 9.5.1 |
| R12.10 | **Not material.** With E holding, each of these, on its own, fires no trigger, writes no `follow_up_required` or `follow_up_trigger` entry and creates no record, with one test each: (a) more repeats of an existing condition with T1–T7 unchanged (case A8); (b) recovery alerts, and progress from RECOVERY_DETECTED to RECOVERY_VALIDATED; (c) new heartbeats, or a quiet period ending; (d) score or wording changes with the same leading candidate; (e) a new or removed missing-information item, unless T5 fires; (f) reference-data changes alone (R12.11); (g) **superseded by SD-8, pending §9.7**: a lower recommendation, tier or severity is no longer automatically "not material", because Emi's SD-8 counts material changes in either direction (R12.23). Until §9.7 defines the decrease triggers, (g) is not tested either way. Parts (a) and (b) also change under SD-8, pending §9.7: (a) holds only while the repeats stay below the application's recurrence threshold, and (b) holds only for recovery progress that §9.7 does not class as a material "recovery status" change. Parts (c), (d), (e) and (f) are unchanged. In every case the approved record still shows "N alerts after approval, not covered by this decision" with their IDs whenever such alerts exist (W7). A mixed change fires whatever its other parts fire: a lower recommendation together with a higher tier gives at least T3. (SD-4b, W6c; W6d: (a), (b), (g) depend on SD-8 as decided, pending §9.7) | sprint-plan 9.5.1, SD-8 |
| R12.11 | **Reference data changed.** (a) **No new evidence:** when the current reference versions differ from the baseline's, `new_alert_ids` is empty and T5 does not fire, no trigger fires, even if values that T1–T7 compare have changed. The record view shows only the informational line "Reference data changed since approval (<old> → <new>)", naming each changed file with its old and new version. Test: case A9. (b) **New evidence and a reference change:** when any reference version differs from the baseline's and E holds, only T1 computed from Rules 1–4 and T7 can write `follow_up_required` or `follow_up_trigger` or create a record. T2, T3, T4, T5, T6, and a T1 caused by Rule 1R (R14), create nothing. Each is shown as "changed since approval; possibly due to the reference-data change <old> → <new>". Tests: case A11 creates no record and shows the T6 line; case A12 creates a follow-up whose `follow_up_required` lists T1 and T7, and shows the T3 line. In both (a) and (b), alerts after approval are still listed as "not covered by this decision". (SD-4b, W6c; W6d: (b) added, sprint-plan 9.6.6 Q3; see W6d-Q4 and W6d-Q5) | sprint-plan 9.5.1, 9.6.6 Q3 |
| R12.12 | **Automatic DRAFT follow-up.** When at least one trigger fires for an APPROVED record that has no open follow-up (R12.15), the store, in the same update: (1) writes one `follow_up_required` entry on the approved record with the trigger codes and one-line reasons, the baseline seq and hash, the current snapshot reference and the follow-up record ID; (2) creates one record with status DRAFT, whose `opened` entry has actor `cmon-system` and `follow_up_of: <approved record ID>`, followed by its `system_recommended` and `tier_assigned` entries (R2.4 a, R2.7). The approved record's view shows "Follow-up review required: <trigger codes>" with a link to the follow-up record; the follow-up shows "Follow-up of <approved record ID>" with a link back. Each trigger reason is a statement labelled "Calculated by rule" (DERIVED, R3.6) citing its code and alert IDs. This happens whether or not an external follow-up reference (R3.16, "Record external follow-up reference") was recorded on the approved record. Test: worked example B step 2. (SD-4b, W6c; W6d: R3.16 text renamed) | sprint-plan 9.5.2 (1, 2) |
| R12.13 | **What the follow-up holds.** The follow-up contains the current groups of the approved record's situations that hold post-approval alerts, plus the groups that joined those situations after approval. Its `opened` payload lists every alert ID of those groups. Every post-approval alert ID of the record's situations is in the follow-up or still listed on the approved record as "not covered by this decision"; none is dropped. The follow-up is a different record in the same country; R1.10 (each alert in exactly one group) is unchanged. Test: worked example B step 2 (F1 holds the group with XT-201 to XT-204). (SD-4b, W6c; see W6c-Q5) | sprint-plan 9.5.2 (2) |
| R12.14 | **Carried-over reviewed alerts.** Alerts reviewed in the approved record are listed in the follow-up's `opened` payload as `carried_reviewed_ids`, count as reviewed in the follow-up, and are shown as "reviewed in <approved record ID>", together with how each was reviewed there (individually, or by a group review) and by whom and when (as R3.15 element 6). Only alerts not in `carried_reviewed_ids` need review, under the follow-up's own recomputed tier, and submit is refused naming them until they are reviewed (R3.4, R3.8). Tests: in worked example B, F1 submit is refused naming XT-204 until it is reviewed, and is never refused for XT-201 to XT-203; an alert that joined after approval is never in `carried_reviewed_ids`. (SD-4b, W6c; see W6c-Q6) | sprint-plan 9.5.2 (2) |
| R12.15 | **One open follow-up per approved record.** While a follow-up is DRAFT, PENDING_APPROVAL or RETURNED, a further firing for the same approved record writes one `follow_up_trigger` entry on the follow-up (codes, one-line reasons, current snapshot reference) and creates no second record and adds no entry to the approved record. Because every update is compared with the same baseline, triggers already recorded keep firing; an entry is written only for trigger reasons not already recorded for that follow-up (in the `follow_up_required` entry or an earlier `follow_up_trigger`), and an update that fires only already-recorded reasons writes nothing. New alerts in the follow-up's groups follow R3.8 and, while it is PENDING_APPROVAL, R3.17. The approval view of the follow-up shows every `follow_up_trigger` written since its last `submitted` entry. Test: worked example B step 3: exactly one `follow_up_trigger` (T4) on F1, record count unchanged, A's entries unchanged. (SD-4b, W6c; see W6c-Q7) | sprint-plan 9.5.2 (3) |
| R12.16 | **Chain of follow-ups.** Once a follow-up is APPROVED, its own referenced `system_recommended` entry is the baseline for later comparisons. A later firing writes `follow_up_required` on that follow-up and creates a new DRAFT record with `follow_up_of: <that follow-up's ID>`. The earlier approved record gains no entry. Test: worked example B step 5: F2 has `follow_up_of: F1`; A's entry count is unchanged from step 2. (SD-4b, W6c) | sprint-plan 9.5.2 (3) |
| R12.17 | **Four-eyes on a follow-up.** `cmon-system` is not a person. For a follow-up, R2.9 applies to the human analysts: the approver must differ from every analyst who submitted any version of the follow-up, compared after R2.9 normalisation. The opener check of R2.9 is satisfied by `cmon-system` and adds no human exclusion. The approver and the submitters of the **approved** record are not excluded: the original approver may approve the follow-up, and the original submitter may submit it. Tests: X submits F, X approves → refused and logged (R2.8 a); X submits, Y returns, Z resubmits, X approves → refused; X submits, the original approver Y approves → accepted; "Analyst X" submits, "analyst  x" approves → refused. (SD-4b, W6c; see W6c-Q4) | sprint-plan 9.5.2 (4), R2.9 |
| R12.18 | **Nothing is approved or closed automatically.** `cmon-system` is the actor of the follow-up's `opened` entry and may otherwise appear as actor only on entries the system writes (`system_recommended`, `tier_assigned`, `lifecycle_changed`, `review_needed`, `follow_up_required`, `follow_up_trigger`). It is never the actor of `reviewed`, `group_reviewed`, `correlation_accepted`, `correlation_rejected`, `submitted`, `returned`, `approved`, `administrator_called` or `follow_up_complete`. A human action whose typed actor name equals `cmon-system` after R2.9 normalisation (for example "CMON-System") is refused. A follow-up with no human action stays DRAFT through any number of updates. Test: apply 20 further updates to worked example B step 2 with no human action; F1 is still DRAFT and has no `submitted` or `approved` entry; a submit typed as "CMON-System" is refused. (SD-4b, W6c; logging of the refused impersonation: see W6c-Q8) | sprint-plan 9.5 |
| R12.19 | **Same country, country-scoped servers only.** The follow-up has the approved record's country, and all its entries and the `follow_up_required` entry are in that country's chain. Alerts of another country never fire a trigger for it. Follow-ups exist only on country-scoped servers (R10.11). Tests: on an `--country XA` server, adding XB alerts with the same resource IDs, titles and times as worked example B step 2 creates no follow-up and leaves every XA chain unchanged; the XB chain gains no follow-up entry; on an unscoped server no follow-up record exists and the follow-up routes answer as R10.11. (SD-4b, W6c) | sprint-plan 9.5.2 (5), R10.11 |
| R12.20 | **Export shows, never simulates.** A preview export (R10.3 d) shows "Follow-up review required: <trigger codes>" and the follow-up link only if the `follow_up_required` entry existed when the export was made, and shows existing follow-up records as exported. The browser copy of the workflow rules never creates a follow-up record, never writes `follow_up_required` or `follow_up_trigger`, and never acts as `cmon-system`. Tests: export after worked example B step 2 shows the flag for A and F1 as DRAFT; export before step 2 shows neither; in the exported preview, approving, returning or adding notes never adds a record whose opener is `cmon-system` or any `follow_up_*` entry. (SD-4b, W6c) | sprint-plan 9.5.2 (6) |
| R12.21 | **Older snapshots: not comparable.** If the baseline snapshot lacks a key a trigger needs (`customer_impact` for T2, `conflict_signals` for T4, `episode_states` for T5), that trigger is "not comparable": it does not fire, the other triggers are still evaluated, and the record view shows "some checks not comparable with this approval". A baseline that has all three keys never shows that line. Tests: a baseline without `episode_states` plus case A5's change gives no trigger and shows the line; the same baseline plus case A1's change gives T1 and shows the line; baseline B shows no such line. (SD-4b, W6c; see W6c-Q9) | sprint-plan 9.5.1 |
| R12.22 | **Determinism.** The same alerts and the same update sequence give the same triggers, the same reasons, the same `follow_up_required` and `follow_up_trigger` payloads and the same follow-up record IDs. Test: run worked example B twice from empty stores, and once with the alerts inside each update shuffled; the ledger payloads and record IDs are identical. (SD-4b, W6c) | sprint-plan 9.5.2 (7) |

## Out of scope for this delivery

- Reopening, changing, re-approving or closing an approved record; automatic
  approval, submission or closure of a follow-up record; follow-up creation in
  the exported preview or on unscoped servers (SD-4b, W6c; R12).
- Production integration, SSO, a database, notifications and deployment. These
  follow the separate track in production-readiness.md.
- Any external AI API.
- Any model use on real data. Local models only in synthetic evaluation (sponsor decision 6).
- Automatic suppression, remediation, downgrade or closure (sponsor decision 10).
- Knowledge retrieval (R4.5), feedback (R5.1–R5.3), the blind-spot report
  (B-14) and the v1 conflict signal 6 (sprint-plan 1.2).
- Incident-management features: assignment, prioritisation, SLA timers,
  escalation chains and ticket closure (depends on SD-4).

## Known gaps in this delivery

- **API-layer segregation on legacy views** (R10.3 known gap, W6b). The
  unscoped legacy multi-country shift, demo and synthetic views do not enforce
  `?country=`. This does not meet the sponsor's API-layer segregation
  correction. Mitigations in this delivery: the R10.10 banner, and no
  intelligence data on unscoped servers (R10.11). Removed in production
  (production-readiness.md section 3). The PR description must list it.
