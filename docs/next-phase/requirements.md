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
  (marker "decided SD-n"); and amended R12 to the section 9.6.6 answers.
  During W6d Emi also decided SD-6, SD-7, SD-8 and SD-9 ("approved with
  modifications" or "with conditions"). These were folded in: R10.12–R10.15,
  TD-1 and TD-2 (SD-6, SD-9), R16 (SD-7), R12.10, R12.17 and R12.23 (SD-8,
  SD-9). Where they need the Architect's new sprint-plan section 9.7, rows are
  marked "pending §9.7". The W10 QA ambiguities A-1, A-3 and A-5 are answered
  in R3.15, R8.4 and R1.21. Mismatches with Emi's wording and open questions
  are in [reviews/ba-w6-notes.md](reviews/ba-w6-notes.md) section 8.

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
| depends on SD-n | Written against the default of a sponsor item that is still pending. **No row carries this marker after W6d**: Emi decided SD-1 to SD-9 during W6d. |
| pending §9.7 | Emi has decided, but the criterion needs the Architect's design in sprint-plan 9.7 (thresholds, configuration fields, eligibility rules, the centralized view). The decided, testable part is stated. The rest is not tested until the BA rewrites the row after 9.7 is published. |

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
| R3.2 | Tier A allows one "Mark group reviewed" action per group. Its `group_reviewed` ledger entry lists every alert ID it covered. Eligibility is R3.14, extended by R16 (decided SD-7: application-specific eligibility, pending §9.7). The output no longer carries "(pending D3 confirmation)". (W6, Abd: reworded; W6d: SD-7 decided) |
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
| R3.14 | Tier A is assigned only when **all** of these hold: maximum problem severity WARNING or lower (MINOR is never tier A; INFO is allowed, Q3 default); recommendation MONITOR or NO ACTION; a single problem episode; **one condition**, meaning every problem alert matched the same dictionary condition ID (an alert with no matched condition, class `unknown`, makes the situation tier B); severity spread of at most one level; a mapped component whose effective criticality, including transitive dependants' applications, is known and not TIER1; no UNCLASSIFIED alert and no unlinked recovery; no conflict signal (R3.4); no M1, M2 or M3; at most 20 problem alerts. Any CRITICAL alert, of any event type, gives tier C. Example: 3 WARNING "Filesystem usage high" alerts on a mapped TIER3 host, all matching `filesystem_usage`, with nothing else in the situation: tier A. The same alerts on a host whose application has no dictionary: tier B, reason "condition not recognised (M8)". This list is the global default. Under decided SD-7, an application may have its own eligibility criteria (R16), whose design is **pending §9.7**. Until §9.7, this list applies to every application, and the output no longer carries "(pending D3 confirmation)". Known tension with SD-7 (W6d-Q12): this list allows a severity spread of one level inside one group review, but SD-7 says a material difference in severity needs additional review. (v2.1, agreed by Abd; "one condition" defined; W6d: SD-7) | BA-14, BA-15, QA-D-01, QA-D-12, QA-D-17 |
| R3.15 | The approval view shows, on one screen without further navigation: (1) the system recommendation, its rule ID and version, and its input alert IDs, and, whenever R14.1 shows it, the full K0–K6 checklist; (2) the analyst's decision, the override direction and the reason; (3) any change to the system recommendation since submission (old, new, triggering alert IDs) and any alert added since submission (R3.17); (4) the tier and its reasons; (5) the highlighted alerts (R3.3 definition) for tier B **and tier C** records (in tier C they are the alerts shown in full as class representatives or classes of one, R13.6); for a tier A record this element reads "none (Quick review)"; (6) which alert IDs were reviewed individually and which were covered by each group review or equivalence-class review (for a class review also the class key and representative, R13.7), with reviewer and time; (7) the leading and alternative candidates under the heading "Probable root cause candidates (INFERRED, not a verified cause)"; (8) the conflicting evidence; (9) the missing information; (10) the recovery state of each episode, with the policy ID, version and level, and any blockers; (11) customer impact with its basis; (12) whether the administrator was called, when and by whom ("Call already placed at HH:MM by <name>"), decided SD-1; (13) the correlated groups accepted and rejected when the record was opened, and groups removed or added later with their reasons (R12.13); (14) the earlier submissions and return comments. Test: each element is present in the approval view of a record opened from the demonstration scenario. (v2.1, agreed by Abd; final list; W6d: checklist in (1), highlighted alerts in tier C in (5) answering Lara's A-1, class reviews in (6), later group changes in (13)) | BA-19, QA W10 A-1 |
| R3.16 | The CMON record ends at "Decision approved". On an APPROVED record an optional control with the exact text "Record external follow-up reference" records a reference to the bank's incident management system and is logged as `follow_up_complete` (the internal ledger action keeps its name). Once recorded, the record shows "External follow-up reference: <reference>". There is no closing of a record in CMON, and recording the reference never closes, removes or blocks a follow-up review (R12). Test: a text search of the rendered UI finds "Record external follow-up reference" on an APPROVED record and does not find "Mark CMON follow-up complete" or "follow-up complete" anywhere. Decided SD-4. (v2.1, agreed by Abd; W6d: operator text renamed, sprint-plan 9.6.6 Q10) | BA-10, sprint-plan 9.6.6 Q10 |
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
| R10.3 (amended) | **Scope (prototype):** this criterion applies to **country-scoped servers**, meaning a server started with `--country`, or one serving the mobile dataset (which requires `--country`). On a country-scoped server: (a) `/api/state` without `?country=` returns 400 and adds no ledger entry; (b) `/api/state?country=` naming another country returns 404, the same status code and body as a country code that holds no data, and is logged per R2.8 b (pseudo-record `"state"`), while a country code that holds no data is not logged; (c) an ID from another country gets exactly the same status code and body as an unknown ID **on the same route** (GET routes: 404; POST action routes: 400 "unknown incident"), and the attempt is logged as `access_denied` (R2.8 b), while an ID that exists in no country is not logged; (d) a preview export requires `--country` and contains only that country. **Known gap** (disclosed prototype exception, sprint-plan 9.4 O-1): a server started without `--country` on the legacy multi-country shift, demo or synthetic dataset does not enforce `?country=` and behaves as in PR #1. This does not meet the sponsor's correction that segregation is enforced at the API layer. It is allowed only with R10.10 and R10.11, must be listed as a known gap in the PR description, and is removed in production, where every endpoint is country-scoped (production-readiness.md section 3, R10.5). **Decided SD-6:** Emi accepts this limit for synthetic-data demonstrations only, on condition of R10.10 (label), R10.12 (synthetic only), R10.13 (new features segregated) and R10.14 (technical debt TD-1, fixed and independently validated before any real-data pilot). (v2.1, agreed by Abd; W6b: scope, per-route identity and known gap, sprint-plan 9.4 O-1, O-6, O-7; W6d: decided SD-6) | BA-32, QA-D-19, sprint-plan 9.4 O-1, SD-6 |
| R10.6 | `as_of` is per country. Adding an alert in XB never changes any XA output (QA-AOF-02). `analyse` rejects an `as_of` earlier than the latest alert of that country, and ignores later heartbeats with a count in the report. (v2.1, agreed by Abd) | QA-D-10, QA-D-26 |
| R10.7 | Report totals are per country. There is no cross-country sum in any intelligence report, in any API response or page of a country-scoped server, or in any preview export. The unscoped legacy views are covered by the R10.3 known gap and R10.10, not by this row. (v2.1, agreed by Abd; W6b: scoped to match R10.3, sprint-plan 9.4 O-1) | QA-D-19 |
| R10.8 | Reference caches are keyed by `(country, resource_id)`. V-SWAP gives the same conclusions with the countries exchanged. (v2.1, agreed by Abd) | QA-D-19 |
| R10.9 | On a country-scoped server, every workflow action, including recording a call and follow-up complete, checks that the actor's synthetic country scope includes the record's country. A refused action is logged (R2.8 b). Intelligence records exist only on country-scoped servers (R10.11); the PR #1 incident workflow on an unscoped legacy view is covered by the R10.3 known gap. (v2.1, agreed by Abd; W6b: scoped to match R10.3, sprint-plan 9.4 O-1) | BA-32 |
| R10.10 | **Banner on unscoped views.** On a server started without `--country` (legacy shift, demo or synthetic dataset), every page load of every view shows, above the alert and incident content, the exact text "Multi-country demonstration view: not country-segregated (prototype only)". On a country-scoped server, and in a preview export (which is always country-scoped, R10.3 d), the text does not appear. Test: load each view of an unscoped server and of an `--country XA` server and search the rendered page for the exact text: present on every unscoped view, absent on every scoped view. (W6b: new, sprint-plan 9.4 O-1 b) | sprint-plan 9.4 O-1 |
| R10.11 | **Intelligence data is never served unscoped.** A server that is not country-scoped serves no situation, intelligence report, ledger read, and no workflow action on an intelligence record. Test: on an unscoped server, every such route (GET and POST) returns a 4xx response whose body contains no situation ID, situation key, record ID, ledger entry, candidate or recommendation, and writes no ledger entry; the rendered page shows no Situations view, intelligence report, ledger view or intelligence-record control. On an `--country XA` server the same routes with `?country=XA` succeed. (W6b: new, sprint-plan 9.4 O-1 a) | sprint-plan 9.4 O-1 |
| R10.12 | **Legacy unscoped views: synthetic data only (decided SD-6).** A server started without `--country` serves only synthetic datasets: the built-in shift, demo and synthetic generator datasets, or a file whose alerts carry the environment tag `synthetic` (R6.2). Any other dataset makes the server refuse to start, with a message naming the dataset and saying that unscoped views are allowed for synthetic demonstrations only. Every unscoped view keeps the R10.10 label. Tests: start unscoped with each built-in dataset → starts and shows the label; start unscoped with a file tagged `pilot` (or with no environment tag) → refuses, exit code non-zero, message as stated; the same file with `--country XA` is not refused on this ground. The way a dataset is tagged is **pending §9.7**. (W6d: new) | SD-6 |
| R10.13 | **Every new intelligence feature is segregated at the API layer (decided SD-6).** Every route added in this delivery or later (situations, intelligence reports, ledger reads, decision records, follow-ups, equivalence-class reviews, the K0–K6 checklist, contact and ownership data, and the centralized view of R10.15) is served only by a country-scoped server and meets R10.3 (amended) (a)–(c) and R10.11. None of them is covered by the legacy-view known gap. Test: a route list taken from the server code is compared with the routes that R10.11 tests. Any route that is not a PR #1 legacy route and is not tested for R10.3 (a)–(c) and R10.11 fails this criterion. (W6d: new) | SD-6 |
| R10.14 | **Technical debt TD-1 and its pre-pilot gate (decided SD-6).** The legacy-view exception of R10.3 (amended) is recorded as technical debt **TD-1** in the "Known gaps" section of this file, in the PR description and on the project board, with owner (Adam, remediation design), validator (Lara) and gate ("before any real-data pilot or production deployment"). Exit criterion for TD-1, all required before a real-data pilot: (a) every endpoint, including the legacy shift, demo and synthetic views, enforces country scope at the API layer and meets R10.3 (amended) (a)–(c) with no exception; (b) the R10.10 label and the R10.12 start-up rule are then no longer needed, because no unscoped server exists; (c) QA validates (a) independently, from its own run, and reports every route PASS. Until then, the pilot readiness checklist in production-readiness.md shows TD-1 as open. (W6d: new) | SD-6 |
| R10.15 | **Authorized centralized management visibility across countries (decided SD-6, pending §9.7).** An authorized management user can see more than one country, while these rules stay true: (a) no group, situation, decision record, follow-up or ledger chain ever contains data from more than one country (CLAUDE.md hard rule; R10.1, R10.4); (b) every figure or item in the centralized view carries its country; (c) only an authorized management role sees it, and every other user and every country-scoped analyst view stays limited to its own country; (d) it is read-only: no workflow action can be taken from it; (e) every access to it is logged. To be designed by the Architect in sprint-plan 9.7: the role and how it is authorized (it needs authenticated identities and roles, so it is part of the TD-2 pre-pilot gate); whether it is served by a separate endpoint or server; where access is logged; and whether it may show cross-country **totals**, which R10.7 forbids today (see W6d-Q14). Until §9.7, no centralized view is built and R10.7 stands unchanged. (W6d: new) | SD-6 |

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
section-7 questions could change were marked "(see W6c-Qn)". After W6d,
every one of those questions is answered.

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
| R12.10 | **Not material.** With E holding, each of these, on its own, fires no trigger, writes no `follow_up_required` or `follow_up_trigger` entry and creates no record, with one test each: (a) more repeats of an existing condition with T1–T7 unchanged (case A8); (b) recovery alerts, and progress from RECOVERY_DETECTED to RECOVERY_VALIDATED; (c) new heartbeats, or a quiet period ending; (d) score or wording changes with the same leading candidate; (e) a new or removed missing-information item, unless T5 fires; (f) reference-data changes alone (R12.11); (g) **superseded by SD-8, pending §9.7**: a lower recommendation, tier or severity is no longer automatically "not material", because Emi's SD-8 counts material changes in either direction (R12.23). Until §9.7 defines the decrease triggers, (g) is not tested either way. Parts (a) and (b) also change under SD-8, pending §9.7: (a) holds only while the repeats stay below the application's recurrence threshold, and (b) holds only for recovery progress that §9.7 does not class as a material "recovery status" change. Parts (c), (d), (e) and (f) are unchanged. In every case the approved record still shows "N alerts after approval, not covered by this decision" with their IDs whenever such alerts exist (W7). A mixed change fires whatever its other parts fire: a lower recommendation together with a higher tier gives at least T3. (SD-4b, W6c; W6d: (a), (b), (g) follow decided SD-8, pending §9.7) | sprint-plan 9.5.1, SD-8 |
| R12.11 | **Reference data changed.** (a) **No new evidence:** when the current reference versions differ from the baseline's, `new_alert_ids` is empty and T5 does not fire, no trigger fires, even if values that T1–T7 compare have changed. The record view shows only the informational line "Reference data changed since approval (<old> → <new>)", naming each changed file with its old and new version. Test: case A9. (b) **New evidence and a reference change:** when any reference version differs from the baseline's and E holds, only T1 computed from Rules 1–4 and T7 can write `follow_up_required` or `follow_up_trigger` or create a record. T2, T3, T4, T5, T6, and a T1 caused by Rule 1R (R14), create nothing. Each is shown as "changed since approval; possibly due to the reference-data change <old> → <new>". Tests: case A11 creates no record and shows the T6 line; case A12 creates a follow-up whose `follow_up_required` lists T1 and T7, and shows the T3 line. In both (a) and (b), alerts after approval are still listed as "not covered by this decision". (SD-4b, W6c; W6d: (b) added, sprint-plan 9.6.6 Q3; see W6d-Q4 and W6d-Q5) | sprint-plan 9.5.1, 9.6.6 Q3 |
| R12.12 | **Automatic DRAFT follow-up.** When at least one trigger fires for an APPROVED record that has no open follow-up (R12.15), the store, in the same update: (1) writes one `follow_up_required` entry on the approved record with the trigger codes and one-line reasons, the baseline seq and hash, the current snapshot reference and the follow-up record ID; (2) creates one record with status DRAFT, whose `opened` entry has actor `cmon-system` and `follow_up_of: <approved record ID>`, followed by its `system_recommended` and `tier_assigned` entries (R2.4 a, R2.7). The approved record's view shows "Follow-up review required: <trigger codes>" with a link to the follow-up record; the follow-up shows "Follow-up of <approved record ID>" with a link back. Each trigger reason is a statement labelled "Calculated by rule" (DERIVED, R3.6) citing its code and alert IDs. This happens whether or not an external follow-up reference (R3.16, "Record external follow-up reference") was recorded on the approved record. Test: worked example B step 2. (SD-4b, W6c; W6d: R3.16 text renamed) | sprint-plan 9.5.2 (1, 2) |
| R12.13 | **What the follow-up holds.** (a) **Pulled in:** the current groups of the approved record's own groups that hold new alerts, plus groups that joined the record's situations after approval. (b) **Not pulled in:** a group the analyst rejected when the approved record was opened (R4.9), and a group already in another open record. Each is shown on the follow-up as "related, not in this record" with its group ID. (c) The `opened` payload lists every alert ID of the pulled-in groups. (d) **Removal:** in DRAFT or RETURNED, an analyst may remove groups with `remove_groups(incident_id, group_ids, analyst, reason)`. The reason is mandatory: a missing reason is refused, shown to the user and not logged (R2.8). Each accepted removal writes one `correlation_rejected` entry naming the groups and the reason, and is listed in the approval view (R3.15 element 13). Removal in PENDING_APPROVAL or APPROVED is refused. `add_groups` (W5b-2) also applies. (e) No evidence is dropped: every post-approval alert ID of the record's situations is in the follow-up or is still listed on the approved record as "not covered by this decision", including the alerts of a removed group. R1.10 is unchanged. Tests: worked example B step 2 (F1 holds the group with XT-201 to XT-204); a group rejected at A's opening that gains a new alert is listed as "related, not in this record" and not in F1; removing a group with reason "different service" writes one `correlation_rejected`, and its alerts appear on A as not covered; removal with an empty reason adds no entry. (SD-4b, W6c; W6d: sprint-plan 9.6.6 Q5) | sprint-plan 9.5.2 (2), 9.6.6 Q5 |
| R12.14 | **Carried-over reviewed alerts (R3.8 applies).** Alerts reviewed in the approved record are listed in the follow-up's `opened` payload as `carried_reviewed_ids`. Each is shown as "reviewed in <approved record ID>", with how it was reviewed there (individually, by a group review, or by an equivalence-class review), by whom and when (as R3.15 element 6). A carried alert counts as reviewed in the follow-up only when its review in the approved record meets the follow-up's tier: for tier A or B, any review; for tier C, an individual review or an equivalence-class review (R13). Otherwise it must be reviewed again under the follow-up's rules, and the follow-up shows it as "review again: group review only in <approved record ID>". Submit is refused naming every alert that is neither counted nor reviewed. Tests: in worked example B step 2, F1 submit is refused naming XT-202, XT-203 and XT-204, and never names XT-201; after step 4 it is accepted. With F1 recomputed as tier B, only XT-204 is named. An alert that joined after approval is never in `carried_reviewed_ids`. (SD-4b, W6c; W6d: re-review rule, sprint-plan 9.6.6 Q6, superseding 9.5.2 (2); see W6d-Q6) | sprint-plan 9.5.2 (2), 9.6.6 Q6 |
| R12.15 | **One open follow-up per approved record.** While a follow-up is DRAFT, PENDING_APPROVAL or RETURNED, a further firing for the same approved record writes one `follow_up_trigger` entry on the follow-up (codes, one-line reasons, current snapshot reference) and creates no second record and adds no entry to the approved record. Because every update is compared with the same baseline, triggers already recorded keep firing. An entry is written only for a trigger reason not already recorded for that follow-up (in the `follow_up_required` entry or an earlier `follow_up_trigger`). The reason key is (trigger code, `situation_key`, new value). An update that fires only already-recorded reasons writes nothing. **Blocking:** a `follow_up_trigger` written while the follow-up is PENDING_APPROVAL blocks approval, as R3.17 does, even with no new alert (for example T5 from a source going silent). The status stays PENDING_APPROVAL. Approval is refused naming the new reason, saying "return the record to the analyst", and is logged (R2.8 d). After a return and a resubmission, approval is possible again unless a newer reason was written. New alerts in the follow-up's groups follow R3.8 and, while it is PENDING_APPROVAL, R3.17. The approval view shows every `follow_up_trigger` written since the last `submitted` entry. Tests: worked example B step 3: exactly one `follow_up_trigger` (T4) on F1, record count unchanged, A's entries unchanged; 10 further updates that refire T1, T3, T7 and T4 with the same values write nothing; with F1 PENDING_APPROVAL, a T5 with no new alert writes one `follow_up_trigger`, approval is refused and logged, return and resubmit are accepted, then approval is accepted. (SD-4b, W6c; W6d: dedup key and blocking, sprint-plan 9.6.6 Q7) | sprint-plan 9.5.2 (3), 9.6.6 Q7 |
| R12.16 | **Chain of follow-ups.** Once a follow-up is APPROVED, its own referenced `system_recommended` entry is the baseline for later comparisons. A later firing writes `follow_up_required` on that follow-up and creates a new DRAFT record with `follow_up_of: <that follow-up's ID>`. The earlier approved record gains no entry. Test: worked example B step 5: F2 has `follow_up_of: F1`; A's entry count is unchanged from step 2. (SD-4b, W6c) | sprint-plan 9.5.2 (3) |
| R12.17 | **Independence on a follow-up (decided SD-9).** `cmon-system` is not a person. The approver of a follow-up must not be any human who **initiated, prepared or submitted** that follow-up, compared after R2.9 normalisation. In the prototype: *initiated* is the human actor of its `opened` entry (none when `cmon-system` opened it); *prepared* is the actor of any `reviewed`, `group_reviewed`, `correlation_accepted` or `correlation_rejected` entry on it, including `remove_groups` and `add_groups` (BA reading of "prepared"; confirm in §9.7, see W6d-Q11); *submitted* is the actor of any `submitted` entry on it. The approver and the submitters of the **approved** record are not excluded on that ground: the original approver may approve the follow-up when not excluded above, and the original submitter may submit it. Returning stays open to anyone not excluded. Every `submitted`, `returned` and `approved` entry of every record in the chain is kept, so the complete approval history can be read from the ledger. Tests: X submits F, X approves → refused and logged (R2.8 a); X submits, Y returns, Z resubmits, X approves → refused; Z does a class review, X submits, Z approves → refused; X submits, the original approver Y approves → accepted; "Analyst X" submits, "analyst  x" approves → refused. **Pre-pilot gate:** Emi's "authorized approver within the relevant country and service scope" needs authenticated identities and roles, which the prototype does not have. Typed names prevent accidental self-approval only. This is a disclosed known gap (TD-2), removed before any real-data pilot (production-readiness.md). (SD-4b, W6c; W6d: decided SD-9, which replaces the "submitters only" default) | sprint-plan 9.5.2 (4), R2.9, SD-9 |
| R12.18 | **Nothing is approved or closed automatically.** `cmon-system` is the actor of the follow-up's `opened` entry and may otherwise appear as actor only on entries the system writes (`system_recommended`, `tier_assigned`, `lifecycle_changed`, `review_needed`, `follow_up_required`, `follow_up_trigger`). It is never the actor of `reviewed`, `group_reviewed`, `correlation_accepted`, `correlation_rejected`, `submitted`, `returned`, `approved`, `administrator_called` or `follow_up_complete`. A human action whose typed actor name equals `cmon-system` after R2.9 normalisation (for example "CMON-System") is refused and logged as `access_denied` in the record's country chain, rate-limited as R2.8 (e). A follow-up with no human action stays DRAFT through any number of updates. Test: apply 20 further updates to worked example B step 2 with no human action; F1 is still DRAFT and has no `submitted` or `approved` entry; a submit typed as "CMON-System" is refused and adds exactly one `access_denied` entry; 5 more such attempts within one logging interval add none, and the next entry carries the count 5. (SD-4b, W6c; W6d: logging, sprint-plan 9.6.6 Q8) | sprint-plan 9.5, 9.6.6 Q8 |
| R12.19 | **Same country, country-scoped servers only.** The follow-up has the approved record's country, and all its entries and the `follow_up_required` entry are in that country's chain. Alerts of another country never fire a trigger for it. Follow-ups exist only on country-scoped servers (R10.11). Tests: on an `--country XA` server, adding XB alerts with the same resource IDs, titles and times as worked example B step 2 creates no follow-up and leaves every XA chain unchanged; the XB chain gains no follow-up entry; on an unscoped server no follow-up record exists and the follow-up routes answer as R10.11. (SD-4b, W6c) | sprint-plan 9.5.2 (5), R10.11 |
| R12.20 | **Export shows, never simulates.** A preview export (R10.3 d) shows "Follow-up review required: <trigger codes>" and the follow-up link only if the `follow_up_required` entry existed when the export was made, and shows existing follow-up records as exported. The browser copy of the workflow rules never creates a follow-up record, never writes `follow_up_required` or `follow_up_trigger`, and never acts as `cmon-system`. Tests: export after worked example B step 2 shows the flag for A and F1 as DRAFT; export before step 2 shows neither; in the exported preview, approving, returning or adding notes never adds a record whose opener is `cmon-system` or any `follow_up_*` entry. (SD-4b, W6c) | sprint-plan 9.5.2 (6) |
| R12.21 | **Older snapshots: not comparable.** If the baseline snapshot lacks a key a trigger needs (`customer_impact` for T2, `conflict_signals` for T4, `episode_states` for T5), that trigger is "not comparable": it does not fire, and the other triggers are still evaluated. The record view shows one line naming the triggers and the missing keys, in trigger order, in the form "Not comparable with this approval: T2, T4, T5 (snapshot has no customer_impact, conflict_signals, episode_states)". A baseline that has all three keys never shows that line. (A missing `alert_ids` key is reported by R12.2, not by this line.) Tests: a baseline without `episode_states` plus case A5's change gives no trigger and shows "Not comparable with this approval: T5 (snapshot has no episode_states)"; the same baseline plus case A1's change gives T1 and shows the same line; a baseline without all three keys shows the full example line; baseline B shows no such line. (SD-4b, W6c; W6d: triggers named, sprint-plan 9.6.6 Q9) | sprint-plan 9.5.1, 9.6.6 Q9 |
| R12.22 | **Determinism.** The same alerts and the same update sequence give the same triggers, the same reasons, the same `follow_up_required` and `follow_up_trigger` payloads and the same follow-up record IDs. Test: run worked example B twice from empty stores, and once with the alerts inside each update shuffled; the ledger payloads and record IDs are identical. (SD-4b, W6c) | sprint-plan 9.5.2 (7) |
| R12.23 | **Material change as decided in SD-8 (pending §9.7).** Emi's list of material changes is: severity, customer impact, affected services, probable root cause, recovery status, recurrence risk and recommended action. Each needs a trigger that fires for a material change **in either direction**. What is decided now and testable: (a) every one of the seven factors maps to at least one named trigger code, and the mapping table is published in sprint-plan 9.7 and shown in the report's trigger reasons. Today's coverage, increases only: severity T7; customer impact T2; affected services T6 (affected application); probable root cause T6 (leading candidate); recovery status T5 (regression only); recommended action T1; recurrence risk none. (b) Identical duplicates alone (case A8) create no follow-up while their count stays at or below the application's recurrence threshold, and do create one when it is exceeded. (c) Every materiality threshold is a per-application configuration value, versioned like the other reference data (R7.2, R7.4), and the report names the threshold value and its source in each trigger reason. (d) The approved decision is preserved (R12.1). (e) Required administrator escalation never waits for approval: `record_call` is accepted while any follow-up is open, in any status (R3.12). Parts (a)–(c) are **pending §9.7**: the decrease triggers, the recovery-status and recurrence-risk triggers, the recurrence threshold and its default, and the configuration fields. When §9.7 is published the BA adds one worked case per new trigger to worked example A. (W6d: decided SD-8, replacing the "increases only" default) | SD-8 |

## R13. One review per class of equivalent evidence (decided SD-2, W6d)

**Operator need.** In a Full review (tier C), an analyst at 3 a.m. may face 30
alerts that are copies of each other. Today each one is ticked separately, so
the time goes to repetition instead of to the alerts that differ. Emi decided
(SD-2): "Repeated alerts with equivalent evidence may be reviewed once as a
group, while preserving all original alerts and audit records. Material
differences require additional review." Binding rules: sprint-plan 9.6.1.

### Worked example C: equivalence classes in one tier C group

Synthetic data, not in the demonstration. Country XA. One group on
`xa-test-db09` (database, mapped to TEST-APP-CARDS, TIER1, so the situation is
tier C). Condition `db_pool_usage_high` matched for every alert. The
configured impact field for TEST-APP-CARDS is `txn_failure_rate` (threshold 5).

| Alert | Time (UTC) | Source | Severity | Title | `state` | `txn_failure_rate` | Event type |
|---|---|---|---|---|---|---|---|
| XT-301 | 08:00 | db-mon | CRITICAL | Connection pool usage 95% | PROBLEM | absent | PROBLEM |
| XT-302 | 08:02 | db-mon | CRITICAL | Connection pool usage 95% | PROBLEM | absent | PROBLEM |
| XT-303 | 08:04 | db-mon | CRITICAL | Connection   POOL usage 95% | PROBLEM | absent | PROBLEM |
| XT-304 | 08:03 | apm-agent | CRITICAL | Connection pool usage 95% | PROBLEM | absent | PROBLEM |
| XT-305 | 08:05 | db-mon | MAJOR | Connection pool usage 95% | PROBLEM | absent | PROBLEM |
| XT-306 | 08:06 | db-mon | CRITICAL | Connection pool usage 97% | PROBLEM | absent | PROBLEM |
| XT-307 | 08:07 | db-mon | CRITICAL | Connection pool usage 95% not back to normal | (none) | absent | UNCLASSIFIED (R1.16) |
| XT-308 | 08:08 | db-mon | CRITICAL | Connection pool usage 95% | PROBLEM | 9 (above) | PROBLEM |

Expected classes, in the order of their representative's (timestamp, alert ID):

| Class | Members | Representative | Why separate |
|---|---|---|---|
| 1 | XT-301, XT-302, XT-303 | XT-301 | XT-303's title normalises to the same text (lower case, whitespace collapsed) |
| 2 | XT-304 | XT-304 | different source |
| 3 | XT-305 | XT-305 | different severity |
| 4 | XT-306 | XT-306 | different title: digits are kept, so 97% is not 95% |
| 5 | XT-307 | XT-307 | UNCLASSIFIED is never equivalent |
| 6 | XT-308 | XT-308 | different impact status (above threshold) |

Review effort: 6 actions for 8 alerts (8 before SD-2). The ledger gains 6
`group_reviewed` entries with `basis: "equivalent_evidence"`. The union of
their `covered_alert_ids` is exactly the 8 IDs, each once.

After all 6 classes are reviewed:
- XT-309 (08:20, the same signature as class 1) joins. Class 1 shows "1 not
  yet reviewed" and submit is refused naming XT-309. A class action showing
  {XT-301, XT-302, XT-303} is rejected as stale. A class action showing
  {XT-301, XT-302, XT-303, XT-309} is accepted and writes one new entry. The
  first class 1 entry is unchanged.
- XT-310 (08:21, apm-agent, MAJOR) forms a new class of one and needs one
  more action.

### Criteria

| ID | Acceptance criterion | From |
|---|---|---|
| R13.1 | **Evidence signature.** Two alerts in the same group are in the same equivalence class if and only if all seven signature parts are equal: (1) `event_type`; (2) `source`; (3) `severity`; (4) `condition_id`, or the state-stripped token set when there is none; (5) the normalised title: lower-cased, whitespace runs collapsed, digits kept; (6) the customer-impact status for each configured field: absent, at or below threshold, or above threshold; (7) the source `state`. Tests: one test per part, each changing only that part of XT-301 and getting a separate class; XT-303 is in XT-301's class; "port 12" and "port 13" are separate; "85%" and "87%" are separate. (W6d) | sprint-plan 9.6.1 |
| R13.2 | **UNCLASSIFIED is never equivalent.** Every UNCLASSIFIED alert is a class of one, even when another UNCLASSIFIED alert has all seven parts equal. Test: two copies of XT-307 with different IDs give two classes. (W6d) | sprint-plan 9.6.1 |
| R13.3 | **Classes stay inside one group.** Alerts in different groups are never in the same class, even when their signatures are equal. So a class never spans countries, resources or categories. Tests: a copy of XT-301 on `xa-test-db10` is in a different class; a copy in country XB with the same resource ID is in a different group and a different class (CLAUDE.md country rule). (W6d) | sprint-plan 9.6.1 |
| R13.4 | **Tier C: one action per class.** In a tier C record, one equivalence-class action (`review_class` with the class key and the shown alert IDs) covers every member of that class. Submit is accepted once every alert is covered by a class action or an individual review, and no alert is "not yet reviewed" (R3.8). The ordinary "Mark group reviewed" stays refused in tier C (R3.4), and individual review stays available. Tests: worked example C, 6 class actions, then submit is accepted; with the XT-307 action left out, submit is refused naming XT-307. (W6d) | sprint-plan 9.6.1 |
| R13.5 | **What the analyst sees.** Classes are listed in order of their representative's (timestamp, alert ID). The representative is the earliest member, then the lowest alert ID. For each class the screen shows the representative in full (every alert field), the class key with all seven values verbatim, and the full list of member IDs. Tests: worked example C gives the order and representatives in the table; two members with the same timestamp give the lower ID as representative. (W6d) | sprint-plan 9.6.1 |
| R13.6 | **Highlighted alerts stay visible in full.** In a tier C record, every highlighted alert (the R3.3 definition, I-10) is a class representative or a class of one. Test: for worked example C and for each V-SHUFFLE seed, every highlighted alert ID is in the set of representatives. (W6d) | sprint-plan 9.6.1 |
| R13.7 | **Ledger and evidence preservation.** Each class action writes exactly one `group_reviewed` entry, whose payload has `basis: "equivalent_evidence"`, `class_key`, `representative_alert_id`, `covered_alert_ids` listing every covered alert ID individually (no ranges or counts), `tier`, and `shown_alert_ids`. No alert is removed, merged or rewritten. Grouping output, alert counts and R1.10 are the same with and without class reviews. Tests: worked example C gives 6 entries whose `covered_alert_ids` together list the 8 IDs exactly once each; grouping output is byte-identical before and after the reviews. (W6d) | sprint-plan 9.6.1 |
| R13.8 | **Material differences require additional review.** (a) A new alert with the same signature as an already reviewed class makes that class "N not yet reviewed". Submit is refused naming it until one more class action covers the class's current members. (b) A class action whose shown IDs differ from the class's current members is rejected with the R3.11 message ("Group changed: N new alerts") and records nothing. (c) A new alert with a different signature forms a new class. (d) Earlier class entries are never changed, and never list the new alert. Tests: the XT-309 and XT-310 steps of worked example C. (W6d) | sprint-plan 9.6.1, R3.11 |
| R13.9 | **Tiers A and B unchanged.** For tier A and tier B records, the accepted review actions, the ledger entries and the review-action counts are identical with and without the SD-2 change. Tests: the R3.14 tier A example needs one group review; a tier B record follows R3.3 exactly. Whether `review_class` on a tier A or B record is refused or not offered: see W6d-Q2. Application-specific group acknowledgement in lower tiers is decided under SD-7 (R16). (W6d) | sprint-plan 9.6.1 |
| R13.10 | **Tier raised to C.** When a record's tier rises to C (R3.8, or a downgrade override, R3.13), alerts covered only by a tier A or B group review must be covered again, by an individual review or a class action. Test: a tier B record with one group review; a CRITICAL alert joins; submit is refused naming the group-reviewed alerts until they are covered. (W6d) | R3.8, sprint-plan 9.6.1 |
| R13.11 | **Determinism and the browser copy.** Classes, class keys, representatives and their order are the same for any input order. The browser copy of the workflow rules in a preview export computes the same classes, and accepts and refuses the same actions, as the Python service. Tests: worked example C in 20 shuffles; worked example C run through the Python service and through the preview gives the same results. (W6d) | sprint-plan 9.6.1, CLAUDE.md |
| R13.12 | **Effect on the demonstration.** The review actions needed for the XA demonstration at T1 and T2 equal the values in the QA oracle. The Architect's design-time estimate is 13 of 19 at T1 and 20 of 26 at T2; the oracle is authoritative. They are reported as "synthetic test result; review actions, not time, not value" (R6.2). (W6d) | sprint-plan 9.6.1 |

## R14. Recovered CRITICAL: conditional recommendation (decided SD-3, W6d)

**Operator need.** A CRITICAL alert recovers within minutes. The analyst needs
to know whether the call is still needed, on what evidence, and what is still
unknown, without having to work through the checks themselves. Emi decided
(SD-3): "Confirmed recovery of a CRITICAL alert requires evaluation of
application criticality, duration, recurrence, customer impact, residual risk
and mandatory escalation policies. If evidence is insufficient, retain the
administrator-call recommendation." Binding rules: sprint-plan 9.6.2.

### Worked example D: one situation, five paths

Synthetic data, not in the demonstration. Country XA, `as_of` 10:30 UTC.
Situation S-XA-9: one group on `xa-test-app09` (mapped, TEST-APP-LOYALTY,
TIER2), with a configured impact field `login_failure_rate` (threshold 5) and
policy POL-XA-LOYALTY v2 stating `mandatory_call: false`. `transient_max` is
10 min (default).

**Base D1 (all PASS):**
- XT-401: 10:00, `apm-agent`, CRITICAL, "Service unavailable", `state`
  PROBLEM, `login_failure_rate` 1.
- XT-402: 10:04, `apm-agent`, INFO, "Service unavailable", `state` OK
  (recovery after 4 min).
- A `healthy=True` check from `synth-probe` at 10:06 with a matching
  condition, and the heartbeats R1.17 needs, so the episode is
  RECOVERY_VALIDATED at 10:30 and not flapping.
- No other episode in the situation, and no problem on this key and condition
  in the previous 24 h.

| Path | Change from D1 | K0 | K1 | K2 | K3 | K4 | K5 | K6 | Situation recommendation |
|---|---|---|---|---|---|---|---|---|---|
| D1 | none | PASS | PASS | PASS | PASS | PASS | PASS | PASS | MONITOR, Rule 1R |
| D2 | TEST-APP-LOYALTY is TIER1 | PASS | FAIL | PASS | PASS | PASS | PASS | PASS | CALL, Rule 1; line "CALL retained: K1 FAIL: …" |
| D3 | POL-XA-LOYALTY has no `mandatory_call` | PASS | PASS | PASS | PASS | PASS | PASS | UNKNOWN | CALL, Rule 1; line "CALL retained: K6 UNKNOWN: …" |
| D4 | recovery XT-402 at 10:12 (12 min), the `synth-probe` check at 10:14, and no impact field configured | PASS | PASS | FAIL | PASS | UNKNOWN | PASS | PASS | CALL, Rule 1; two lines, K2 first, then K4 |
| D5 | XT-403: 10:01, `synth-probe`, MAJOR, "Service unavailable", so Rule 2 also holds | (shown) | (shown) | (shown) | (shown) | (shown) | (shown) | (shown) | CALL; Rule 1R not applied (R14.2) |

In D4 the quiet period (R1.19 default 15 min) ends at 10:27, before `as_of`,
so K0 is PASS. In every path the group itself stays CALL under Rule 1, and
the tier stays C.

### Criteria

| ID | Acceptance criterion | From |
|---|---|---|
| R14.1 | **When the checklist applies.** The K0–K6 checklist is computed and shown for a situation whenever any CRITICAL problem episode in it has a linked recovery event. Otherwise there is no checklist and "Rule 1R" never appears. The rule changes only the **situation** recommendation. Per-group Rules 1–4 are unchanged (PR #1): in D1 the group shows CALL under Rule 1 while the situation shows MONITOR under Rule 1R. Tests: D1; the same situation without XT-402 shows no checklist. (W6d) | sprint-plan 9.6.2 |
| R14.2 | **Rule 1 alone.** Rule 1R is considered only when the situation's CALL comes from Rule 1 alone. If any group in the situation also meets Rule 2, the situation stays CALL whatever the checklist says, and the checklist is still shown. Test: D5. The wording of the retained reason in this case: see W6d-Q3. (W6d) | sprint-plan 9.6.2 |
| R14.3 | **Checks with several items.** Where a check looks at several components, episodes, applications or policies, it is FAIL if any item fails, otherwise UNKNOWN if any item is unknown, otherwise PASS (BA reading; see W6d-Q8). Test: two CRITICAL components, one TIER1 and one with UNKNOWN criticality, give K1 FAIL. (W6d) | sprint-plan 9.6.2 |
| R14.4 | **K0, confirmed recovery.** PASS when every CRITICAL episode in the situation is RECOVERY_VALIDATED at `as_of` (R1.17) and not flapping (R1.20). FAIL when any CRITICAL episode is DETECTED, ONGOING or RECOVERY_DETECTED, or is flapping. Tests: D1 PASS; D1 at `as_of` 10:10 (quiet period not over) FAIL; D1 plus a problem-recovery pattern that makes it flapping FAIL. When K0 can be UNKNOWN: see W6d-Q9. (W6d) | sprint-plan 9.6.2 |
| R14.5 | **K1, application criticality.** PASS when the `effective_criticality` of every CRITICAL component is TIER2 or TIER3. FAIL for TIER1. UNKNOWN when criticality is UNKNOWN, including an unmapped component. Tests: D1 PASS; D2 FAIL; D1 with `xa-test-app09` unmapped gives UNKNOWN. (W6d) | sprint-plan 9.6.2 |
| R14.6 | **K2, duration.** PASS when `recovery_at − first_problem_at` ≤ `transient_max` for every CRITICAL episode. FAIL when it is longer. `transient_max` is configurable (default 10 min), and the report shows the value used. Tests: D1 (4 min) PASS; a recovery at exactly 10:10 (10 min) PASS; D4 (12 min) FAIL. (W6d) | sprint-plan 9.6.2 |
| R14.7 | **K3, recurrence.** PASS when `flap_count` is 0 and no other episode with the same key and condition had a problem in `[as_of − 24 h, as_of]` (inclusive) within the supplied data. FAIL otherwise. Tests: D1 PASS; an earlier episode on `xa-test-app09` with the same condition and a problem at exactly 10:30 the day before gives FAIL; one at 10:29 the day before gives PASS. When the supplied data starts after `as_of − 24 h`: see W6d-Q7. (W6d) | sprint-plan 9.6.2 |
| R14.8 | **K4, customer impact.** PASS when a configured impact field is present on the situation's problem alerts and no value is above its threshold ("No impact observed", R9.9). FAIL when any value is above threshold (OBSERVED). UNKNOWN when no impact field is configured or none is present. Tests: D1 PASS (1 ≤ 5); D1 with `login_failure_rate` 7 gives FAIL; D4 UNKNOWN. (W6d) | sprint-plan 9.6.2, R9.9 |
| R14.9 | **K5, residual risk.** PASS when none of these holds: another problem episode of MAJOR or higher in the situation is DETECTED, ONGOING or RECOVERY_DETECTED; conflict signal 4 is present; M2 or M3 is raised on a CRITICAL component. FAIL when any holds. Tests: D1 PASS; D1 plus an ONGOING MAJOR episode on a linked component gives FAIL; D1 plus a `healthy=False` check on `xa-test-app09` after 10:04 (signal 4) gives FAIL; D1 with `apm-agent` silent since 10:10 (M3) gives FAIL. Coverage of Emi's "residual risk": see W6d-Q10. (W6d) | sprint-plan 9.6.2 |
| R14.10 | **K6, mandatory escalation policy.** PASS only when the resolved policy states `mandatory_call: false` explicitly for every application of the CRITICAL components. FAIL when any states `true` (strictest wins). UNKNOWN otherwise, including when the field is absent. `mandatory_call` is an optional boolean in `policies.json`. A non-boolean value fails to load, naming the file and the field (R7.1). The report cites the policy ID, version and level used (R1.19). Tests: D1 PASS; D3 UNKNOWN; `mandatory_call: true` gives FAIL; `mandatory_call: "no"` fails to load. Coverage of Emi's "mandatory escalation policies": see W6d-Q10. (W6d) | sprint-plan 9.6.2 |
| R14.11 | **All PASS gives MONITOR, never NO ACTION.** When K0–K6 all PASS, the situation recommendation is MONITOR, rule ID `Rule 1R`, with the wording "MONITOR: recovered CRITICAL, all recovery checks passed (K0–K6). Without these checks this would be CALL ADMINISTRATOR under Rule 1 (<alert IDs>)." The alert IDs are those that drove Rule 1. Rule 1R never gives NO ACTION. Tests: D1 shows the wording with "(XT-401)"; no input in which all checks PASS gives NO ACTION. (W6d) | sprint-plan 9.6.2 |
| R14.12 | **Any FAIL or UNKNOWN keeps CALL.** When any check is FAIL or UNKNOWN, the situation stays CALL under Rule 1. There is exactly one line per check that did not PASS, in K order, each in the form "CALL retained: K<n> <FAIL or UNKNOWN>: <reason>", and no line for a check that passed. Tests: D2 has one line (K1 FAIL); D3 has one line (K6 UNKNOWN); D4 has two lines (K2 FAIL, then K4 UNKNOWN). (W6d) | sprint-plan 9.6.2 |
| R14.13 | **The checklist is always shown.** When R14.1 applies, all seven checks are shown with their outcome and evidence, whatever the result: under "Why this recommendation" in the report, and in the approval view (R3.15 element 1). Each check line is labelled "Calculated by rule" (DERIVED, R3.6). Tests: D1 and D2 each show 7 check lines. (W6d) | sprint-plan 9.6.2 |
| R14.14 | **What does not change.** A situation under R14 stays tier C, and every alert stays visible and must be reviewed (R3.4, R13). `record_call` is available in every status (R3.12, decided SD-1). Override direction is measured against the situation recommendation, including Rule 1R. Tests on D1: the analyst chooses CALL → an upgrade, reason only, no tier change; NO ACTION → a downgrade, reason required (R3.13); MONITOR → no override and no reason needed. (W6d) | sprint-plan 9.6.2, R3.13 |
| R14.15 | **Follow-up interplay.** A baseline with Rule 1R MONITOR whose current recommendation is CALL fires T1 when E holds (R12.3). Under a reference-data change, a T1 caused by Rule 1R creates nothing (R12.11 b). Test: approve a record on D1; a new alert XT-404 (10:40, same key and condition, problem) makes K3 FAIL and the situation CALL; T1 fires and a follow-up is created. How to tell a Rule 1R-caused T1 from a Rules 1–4 T1 under a reference change: see W6d-Q5. (W6d) | sprint-plan 9.6.2, 9.6.6 Q3 |
| R14.16 | **Determinism and demonstration.** The same inputs in any order give the same check outcomes, lines and recommendation. Variant V-SD3 gives MONITOR under Rule 1R with all checks PASS. At demonstration T2 the checklist and the retained CALL equal the QA oracle; at T1 there is no checklist. (W6d) | sprint-plan 9.6.2, 9.6.5 |

## R15. Technical contact: verified ownership and inferred recommendation (decided SD-5, W6d)

**Operator need.** When CMON suggests whom to call, the analyst must see at
once whether that team is a checked owner or a guess from the ranking, so
that they do not call the wrong team with confidence. Emi decided (SD-5): "CMON
may recommend the appropriate technical contact, distinguishing verified
ownership from inferred recommendations. No automatic calls or notifications
to administrators." Binding rules: sprint-plan 9.6.3.

### Worked example E: ownership status

Synthetic data, not in the demonstration. Country XA, catalogue XA-TEST-CAT v5,
`as_of` 2026-03-10, `ownership_max_age` 180 days (default).

| Component | `owner_team` | `ownership_verification` | Expected status |
|---|---|---|---|
| `xa-test-db11` | XA Test DB Team | source XA-OWN-REG-7, verified_on 2025-09-11, role service owner | VERIFIED (exactly 180 days) |
| `xa-test-lb11` | XA Test Network Team | source XA-OWN-REG-7, verified_on 2025-09-10 | NOT VERIFIED: too old (181 days) |
| `xa-test-app11` | XA Test App Team | source XA-OWN-REG-7, no verified_on | NOT VERIFIED: incomplete |
| `xa-test-mq11` | XA Test MQ Team | none | NOT VERIFIED: missing |
| `xa-test-fs11` | none | source XA-OWN-REG-7, verified_on 2026-03-01 | UNKNOWN; M9; no contact |

### Criteria

| ID | Acceptance criterion | From |
|---|---|---|
| R15.1 | **Catalogue field.** Components may carry an optional `ownership_verification: {source, verified_on, verified_by_role}`. A catalogue without it loads unchanged. A `verified_on` that is not a valid date fails to load, naming the file and the field (R7.1). Test: the base catalogue loads with no change; a `verified_on` of "2025-13-01" fails. (W6d) | sprint-plan 9.6.3 |
| R15.2 | **VERIFIED.** A component's ownership is VERIFIED when it has an `owner_team`, `source` and `verified_on` are present, and `verified_on` is no more than `ownership_max_age` (configurable, default 180 days) before the UTC date of the country's `as_of`. `verified_by_role` is shown when present and is not required. Tests: worked example E, `xa-test-db11` (exactly 180 days) is VERIFIED. A `verified_on` later than `as_of`: see W6d-Q13. (W6d) | sprint-plan 9.6.3 |
| R15.3 | **NOT VERIFIED, with its reason.** Otherwise, a component with an `owner_team` is NOT VERIFIED, and the report states one reason: missing (no `ownership_verification`), incomplete (`source` or `verified_on` missing), or too old (older than `ownership_max_age`, stating the `verified_on` date). For "missing" the text follows the Architect's form "ownership NOT VERIFIED (no verification record in <catalogue ID and version>)". Tests: worked example E, `xa-test-lb11`, `xa-test-app11` and `xa-test-mq11`, one reason each. Exact texts for the other two reasons: see W6d-Q13. (W6d) | sprint-plan 9.6.3 |
| R15.4 | **No owner.** A component without `owner_team` raises M9, shows "contact UNKNOWN", has ownership status UNKNOWN, and gives no contact, even if it has an `ownership_verification`. Test: worked example E, `xa-test-fs11`. (W6d) | sprint-plan 9.6.3, R9.3 |
| R15.5 | **Fact and recommendation labelled apart.** The ownership fact is DERIVED, cites the catalogue ID and version, and shows the verification status next to it. The contact **recommendation** is always INFERRED, even when ownership is VERIFIED, because it comes from the ranking. Each contact line has the form "Suggested first contact (INFERRED from ranking): <team> (<oncall_ref>); ownership <status> (<basis>). CMON sends nothing." Contacts are listed for the leading candidate, then each alternative in rank order (R9.3). Tests: for worked example E with `xa-test-db11` leading, the line reads "ownership VERIFIED" and is labelled INFERRED; no contact line in any report is labelled DERIVED or OBSERVED; "VERIFIED" never appears for a component that fails R15.2. (W6d) | sprint-plan 9.6.3 |
| R15.6 | **Nothing is ever sent.** (a) No code under `src/cmon/` opens a network connection or sends mail, pages or notifications; the no-network test (R3.7) covers every module. (b) `record_call` only records a human's call: it writes one `administrator_called` entry and opens no connection. (c) The rendered user interface has no control to call, notify, page or send. The only call-related control is "Record administrator call". (d) Every contact line ends with "CMON sends nothing". Tests: the no-network test over all modules; a text search of every rendered view for buttons containing "call", "notify", "page" or "send" finds only "Record administrator call". (W6d) | sprint-plan 9.6.3, SD-5 |
| R15.7 | **Country and variant.** Ownership status uses only the record's country catalogue and that country's `as_of` (R10.2). Variant V-OWNER gives the statuses in the QA oracle (one VERIFIED, one NOT VERIFIED: too old). The frozen base catalogue is unchanged, so every base contact is NOT VERIFIED (missing). (W6d) | sprint-plan 9.6.3 |

## R16. Group acknowledgement with application-specific eligibility (decided SD-7, W6d; pending §9.7)

**Operator need.** Repeated, low-risk WARNING alerts should be acknowledged
once, but what counts as "low risk" differs between a card-payment
application and an internal reporting tool. Emi decided (SD-7), approved with
modifications: "Allow group acknowledgement for repeated alerts with
equivalent evidence, including eligible WARNING alerts. Any material
difference in severity, affected component, customer impact or evidence
requires additional review. Preserve all original alerts and audit records.
Abd and Adam must define application-specific eligibility criteria. Tala must
implement the logic, and Lara must independently validate false-grouping risks
and measurable workload reduction." The design is the Architect's sprint-plan
9.7, not yet written. These rows state what is decided and testable now; the
rest is marked "pending §9.7".

| ID | Acceptance criterion | From |
|---|---|---|
| R16.1 | **Evidence preserved.** A group acknowledgement under any eligibility rule removes, merges or rewrites no alert, and writes one `group_reviewed` entry listing every covered alert ID individually (as R13.7). Test: as R13.7, on a tier A record. (W6d) | SD-7 |
| R16.2 | **Material differences require additional review.** One acknowledgement never covers alerts that differ in severity, affected component, customer impact or evidence. Alerts with different severities, on different components, with different impact status, or with different evidence signatures (R13.1) need separate actions. Test: a tier A group with an INFO alert and a WARNING alert needs two actions, and so does a group whose alerts differ only in impact status. This conflicts with R3.14's allowed severity spread of one level, **pending §9.7** (W6d-Q12). (W6d) | SD-7 |
| R16.3 | **Application-specific eligibility (pending §9.7).** Eligibility for group acknowledgement can be set per application in versioned, approved reference data (R7.2, R7.4). An application without its own criteria uses the R3.14 global list. The report names the eligibility rule set, its version, and the application whose criteria applied. When a component maps to several applications, the strictest criteria apply (as R1.19). The fields, defaults and "strictest" order are **pending §9.7**. The BA's proposed field list is in ba-w6-notes section 8. (W6d) | SD-7 |
| R16.4 | **Independent validation by QA (pending §9.7).** Lara's report gives, from her own run on synthetic data: (a) the false-grouping count, meaning acknowledgements that covered alerts a held-out oracle marks as materially different, with a target of 0; (b) review actions before and after SD-7 per country, labelled "synthetic test result; review actions, not time, not value" (R6.2). The held-out set and any non-zero tolerance are **pending §9.7**. (W6d) | SD-7 |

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
  escalation chains and ticket closure. Decided SD-4: incident closure remains
  in the bank's approved incident management system (W6d).
- Any automatic call, page or notification to administrators (decided SD-5;
  R15.6) (W6d).
- A recovered CRITICAL downgraded to NO ACTION; Rule 1R changing a group
  recommendation (decided SD-3; R14) (W6d).
- Equivalence classes across groups, resources or countries (decided SD-2;
  R13.3) (W6d).
- A centralized cross-country management view, until sprint-plan 9.7 designs
  it (decided SD-6; R10.15) (W6d).
- Authenticated identities and role-based access. These are a pre-pilot gate
  (TD-2, decided SD-9 and SD-6) (W6d).

## Known gaps in this delivery

- **TD-1: API-layer segregation on legacy views** (R10.3 known gap, W6b;
  accepted by Emi under SD-6 for synthetic-data demonstrations only, W6d). The
  unscoped legacy multi-country shift, demo and synthetic views do not enforce
  `?country=`. Mitigations in this delivery: the R10.10 banner, synthetic data
  only (R10.12), no intelligence data on unscoped servers (R10.11), and every
  new feature segregated (R10.13). Owner: Adam (remediation design).
  Validator: Lara. Gate: implemented and independently validated before any
  real-data pilot or production deployment (R10.14). The PR description must
  list it.
- **TD-2: no authenticated identities or roles** (W6d, SD-9, SD-6). The
  prototype compares typed names (R2.9). It cannot enforce "an authorized
  approver within the relevant country and service scope" (SD-9, R12.17), or
  the authorized management role of R10.15. Gate: authenticated identities,
  role-based access and country segregation are enforced before any real-data
  pilot or production deployment (production-readiness.md). The PR description
  must list it.
