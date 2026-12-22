# Architect response to the independent BA and QA reviews (design v2 → v2.1)

**Author:** Architect (a separate project agent). **Reviews answered:**
- [ba-review.md](ba-review.md) (Abd, Business Analyst; 33 findings, BA-01 to BA-33);
- [mobile-banking-scenario-requirements.md](mobile-banking-scenario-requirements.md) (Abd);
- [qa-design-review.md](qa-design-review.md) (QA Engineer; 34 findings, QA-D-01 to QA-D-34).

The reviewers wrote these documents independently. This file is the
Architect's response only. It does not record agreement by the BA or QA. Abd
reviews the wording in BA-owned documents in W6, and QA verifies the design
and the oracle by running the implementation.

Decision codes:
- **Accept**: the change was made where stated.
- **Modify**: accepted with a modification, with the reason given.
- **Reject**: not adopted, with the reasoning given.
- **Sponsor**: needs a sponsor decision. A default is used until then.

**Totals:**

| | Accept | Modify | Reject | Sponsor | Total |
|---|---|---|---|---|---|
| BA | 25 | 5 | 0 | 3 | 33 |
| QA | 30 | 4 | 0 | 0 | 34 |
| **All** | **55** | **9** | **0** | **3** | **67** |

There are no outright rejections. The disagreements that remain are about
*how* a finding is met: hop limit, ranking method, label rule, shared
infrastructure, and details of the BA's oracle. They are listed in section 3
so the sponsor can rule on them.

Abbreviations used in the "Where" column:

| Abbreviation | Document |
|---|---|
| SP | [sprint-plan.md](../sprint-plan.md) |
| CS | [correlation-strategy.md](../correlation-strategy.md) |
| DS | [demonstration-scenario.md](../demonstration-scenario.md) |
| OR | [qa-oracle/mobile-banking-oracle.md](../qa-oracle/mobile-banking-oracle.md) |
| REQ | [requirements.md](../requirements.md), section R11, originally marked "(v2.1, Architect, pending BA)"; now "(v2.1, agreed by Abd)" after W6 |
| OD | [open-decisions.md](../open-decisions.md), v2.1 short list |

## 1. Business Analyst findings

| ID | Finding (short) | Decision | Change made, and where / reasoning |
|---|---|---|---|
| BA-01 | Owner roles look independent but one author wrote the package | Accept (already addressed in v2) | The v2 README carried the independence disclosure. Since then, BA and QA reviewed as separate agents, and this response is separate. No document claims agreement that did not happen. |
| BA-02 | Scope not marked against the sprint; decided items shown as open | Accept | SP section 1 marks every item in this delivery, by increment and package. OD separates the resolved items, the changed defaults and the short sponsor list. |
| BA-03 | Criteria depend on sections of other documents | Modify | The new REQ rows state the behaviour in the row, and point to SP/CS only for exact parameters. Making every criterion fully self-contained is wording work that Abd owns in W6. |
| BA-04 | Real country codes and city abbreviations | Accept | The demonstration uses XA and XB only (DS). The JO examples in the older documents are marked illustrative (dictionary and dependency model, v2.1 notes). Q8 default: synthetic codes. |
| BA-05 | Recovery validated by quiet period alone | Accept | SP I-7, checks V1–V5:<br>- monitoring checked both across the quiet period and at `as_of`;<br>- silence never counts;<br>- the recovery alert is never liveness;<br>- `healthy=False` blocks;<br>- each problem source must clear, or be registered stateless.<br>REQ R1.17. Oracle variants V-SILENT and V-UNHEALTHY. |
| BA-06 | Per-alert (per-condition) policies missing | Accept | Separate `policies.json` (global, application, application + condition). Resolution per application, strictest across applications, with provenance (SP I-4, REQ R1.19, DS 2.5). |
| BA-07 | Recovery outside the window / recovery with no problem undefined | Accept (REC-8 adopted) | Every recovery is in a recovery group: linked to the problem group, or unlinked with M11. Problem group IDs therefore equal PR #1's. SP I-6, REQ R1.18. |
| BA-08 | A recovered transient CRITICAL still recommends CALL | **Sponsor** (SD-3) | Default: CALL stays, with the recovery state shown next to it. An automatic downgrade is close to suppression (sponsor decision 10). |
| BA-09 | Lifecycle depends on "now" | Accept (addressed in v2, tightened) | Explicit `as_of` was in v2. v2.1 makes it per country, rejects an `as_of` before that country's latest alert, and counts ignored heartbeats (SP I-7, REQ R10.6). |
| BA-10 | Drift into incident management | Modify | Adopted:<br>- no CLOSED status;<br>- "decision record" in operator text;<br>- optional "follow-up complete" with an external reference;<br>- D5 withdrawn if SD-4 is accepted (SP I-13, REQ R3.16).<br>Modification: the internal class name `Incident` is kept to avoid churn in 135 tests and the JS mirror. The product boundary itself goes to the sponsor as SD-4. |
| BA-11 | "Each time computed" floods the history | Accept | Recording rule: on open, on change, and a snapshot at submit and approve (SP I-12, REQ R2.7). |
| BA-12 | Missing ledger actions | Accept | `tier_assigned`, `correlation_accepted` / `rejected`, `candidates_snapshot`, `group_reviewed`, `administrator_called`, `follow_up_complete`, `access_denied`; override direction on `submitted` (SP I-12). These are interface needs for Dev-1's ledger, not a redesign. |
| BA-13 | Urgent incidents get the slowest path; does approval gate the call? | **Sponsor** (SD-1) | Default: CMON never gates a call. `record_call` is available at any status (SP I-13, REQ R3.12). |
| BA-14 | Tier A goes beyond what the sponsor approved | Modify | Tier A stays (sponsor decision 5 allows group acknowledgement "when eligibility rules are satisfied"), but its rules are tightened (REQ R3.14). Final confirmation is under D3. The BA's alternative, tier A for WARNING only, is close: INFO is also allowed (Q3 default). |
| BA-15 | Tier A can hide a correlated or unmapped problem | Accept | Tier A requires:<br>- a single-episode situation;<br>- mapped, known criticality including transitive dependants;<br>- no M1, M2 or M3;<br>- burst threshold 20 (SP I-10).<br>"No link to a B/C or CALL group" holds structurally: tiers are per situation, so a linked group shares the tier. |
| BA-16 | Stale acknowledgement | Accept | `review_group(shown_alert_ids)`, rejected if the group changed (SP I-13, REQ R3.11). |
| BA-17 | Tier C reviews every repeat one by one | **Sponsor** (SD-2) | Default: one by one in this delivery. The oracle shows 19 of 19 actions on the demonstration, with no saving. The sponsor should see that before deciding. |
| BA-18 | Escalating overrides slowed down | Accept | Only downgrades force tier C (SP I-10, REQ R3.13). |
| BA-19 | What the approver must see | Accept | The approval view elements are in REQ R3.15, fed by `SituationAssessment` (SP I-11). Abd owns the final list. |
| BA-20 | Misleading operator wording | Accept | `OPERATOR_TEXT` for labels (SP I-1), tier texts (I-10), lifecycle texts (REQ R1.21), "Mark group reviewed", "decision record". |
| BA-21 | Labels inconsistent | Accept | One table, CS section 8: an approved reference lookup is DERIVED and cites its version; going beyond the data is INFERRED. Conflicts with QA-D-18's proposal; see section 3, D-3. |
| BA-22 | "Statement" and "one alert per source" undefined | Accept | `Statement` (SP I-1). `highlighted_alert_ids` defines one alert per source: highest severity, then earliest, then lowest ID (SP I-10). |
| BA-23 | Effect table counts clicks | Accept | The JO action counts are withdrawn (analyst-flow v2.1 note). Review effort is labelled "synthetic test result". `metrics.py` refuses a value claim without a baseline (SP I-14). |
| BA-24 | Catalogue / dependency criteria missing | Accept | REQ R7.8–R7.11 (load validation, versions in the report, unmapped handling). New fields `monitored_by`, `oncall_ref`, transitive criticality (dependency model v2.1 note). |
| BA-25 | Dictionary criteria missing | Accept | REQ R7.8 (validation, lint) and R7.10 (removing a dictionary only affects its application). DS 2.3 gives the frozen dictionaries. |
| BA-26 | Correlation criteria missing | Modify | Adopted: COR-5 accept/reject per group (`open_from_situation`, REQ R4.9); COR-6 rename invariance (R4.10); link citation (R4.8). Modification: **hop limit 2, not 4** (section 3, D-1). |
| BA-27 | Symptom versus cause underspecified | Modify | Adopted:<br>- the time-order signal, as F7 (−2 when a provider starts after a dependant);<br>- the probable-symptom role, shown with its earlier provider;<br>- the "not a verified cause" heading;<br>- dependency position alone never decides.<br>Modification: additive scoring is kept rather than a lexicographic order (time, dependants, evidence, severity), and the tolerance is 60 s, not 30 s (section 3, D-2). |
| BA-28 | Explanation does not answer the operator's questions | Accept | `SituationAssessment` (SP I-11): rule and inputs, counterfactual, what would make it CALL, recovery, suggested contacts (pending D17), missing information. REQ R9.8. |
| BA-29 | Missing information not reported | Accept (partly in v2) | v2 had M1–M8 as generators. v2.1 makes them mandatory in every situation report, adds M9–M11, narrows M1/M5/M7 and publishes the complete expected list in the oracle (CS section 5, REQ R9.10). |
| BA-30 | Customer impact set by field presence | Accept | Thresholds with comparison. A value at or below the threshold gives "No impact observed in <field>; overall UNKNOWN" (REQ R9.9; DS impact threshold 5; variants V-IMPACT-HI and V-IMPACT-LO). |
| BA-31 | Briefing questions do not cover the demonstration points | Accept | The report has nine fixed headings, one per sponsor point (table below; REQ R9.11). |
| BA-32 | Segregation only for grouping, lookups and UI | Accept (partly in v2: ADR-013, E0–E5) | v2.1 adds:<br>- per-country `as_of`;<br>- mandatory `?country=` (400 without);<br>- same 404 for another country's ID, plus `access_denied`;<br>- export per country;<br>- per-country totals;<br>- caches keyed by `(country, resource_id)`;<br>- country scope on every workflow action.<br>(Enterprise doc E0/E2/E3, REQ R10.3, R10.6–R10.9.) |
| BA-33 | Baseline measurement undefined | Accept | `metrics.py` computes MEA-1 to MEA-6, tagged by environment (SP I-14, REQ R6.4). The baseline study itself stays under D10. |

**BA-31: report headings, one per sponsor demonstration point**

| # | Sponsor point | Report heading | Source |
|---|---|---|---|
| 1 | Groups repeated alerts | What happened | groups, problem and recovery counts |
| 2 | Correlates across sources | Related events | situation, links with paths |
| 3 | Maps components to the application | Affected applications | catalogue, effective criticality |
| 4 | Symptoms versus probable causes | Probable root cause candidates (INFERRED, not a verified cause) | ranking and roles |
| 5 | Supporting and conflicting evidence | Supporting and conflicting evidence | features, P/R notes, C1–C12 |
| 6 | Call / monitor / no action | Recommendation | Rules 1–4 |
| 7 | Explains the recommendation | Why this recommendation | rule, inputs, counterfactual, contacts |
| 8 | Missing information | Missing information | M1–M11 |
| 9 | Links recovery to the original problem | Recovery | linked recovery groups, episode states, blockers |

## 2. QA findings

| ID | Finding (short) | Decision | Change made, and where / reasoning |
|---|---|---|---|
| QA-D-01 | **Blocker:** negation and severity; "NOT restored" becomes RECOVERY | Accept | (a) Negation gives UNCLASSIFIED. (b) A phrase-derived recovery above INFO gives UNCLASSIFIED. Source state still wins (SP I-5). (c) Tier C for any CRITICAL alert of any type. (d) A recovery-only group ≥ MAJOR gives tier C (SP I-10). REQ R1.16. Oracle variant V-NEGATION. |
| QA-D-02 | **Blocker:** liveness not anchored at `as_of` | Accept | V2(c): latest report ≥ `as_of − k × interval`. V2(a): coverage across the quiet period without gaps above k × interval. V2(b): at least one report after the recovery (SP I-7). Not shown as validated otherwise. |
| QA-D-03 | Recovery alert counts as its own liveness | Accept | Only reports strictly after `recovery_at`, and never members of the episode (SP I-7). |
| QA-D-04 | `healthy=False` treated as liveness | Accept | V4 blocks validation, recorded in `unhealthy_checks`, adds conflict signal 4. It does not count as a recurrence. |
| QA-D-05 | Liveness is not clearing | Modify | V3: each problem source must have a linked recovery or a `healthy=True` heartbeat, or be registered stateless. Modification: the `stateless` flag lives in the per-country **source registry** (`sources.json`), not in dictionaries, because it is a property of the tool, not of the application. |
| QA-D-06 | Empty pairing tokens never pair | Accept | Both token sets empty on the same key gives `same_condition = (True, 0.0, "key_only")` (SP I-5). QA-REC-17 then gives the linked recovery. |
| QA-D-07 | Clock skew in recovery placement | Accept (QA option b) | No second placement pass. A recovery before the problem becomes an unlinked recovery group with M11, and C11 "possible clock skew" when within tolerance (CS sections 4–5). Simpler, and visible to the analyst. |
| QA-D-08 | Flapping undefined | Accept | cycles = recurrences + 1; `last_event_at` = latest problem or linked recovery; counted over episodes of the same key and condition; never "validated" without "flapping" (SP I-7, REQ R1.20). |
| QA-D-09 | Strictest-wins versus per-field order | Accept | Per application chain, then strictest across applications (SP I-4). |
| QA-D-10 | `as_of` across countries | Accept | Per country `as_of` (SP I-7, REQ R10.6). |
| QA-D-11 | Incomplete M-list oracle | Accept | Generators narrowed:<br>- M1 only with ≥ 2 mapped components;<br>- M1s for the situation's own unmapped component;<br>- M5 not for INFO;<br>- M7 only for problem episodes, and not together with M8.<br>The complete expected list is published per situation and per snapshot (OR section 8). |
| QA-D-12 | Tier A with an unknown condition | Accept (QA recommendation) | Tier A requires a matched condition. bk and XB db are tier B in the oracle. |
| QA-D-13 | Chronic noise; "strong" too easy | Accept | "Strong" needs margin ≥ 3, no conflict against the leading candidate, and leading F2 ≥ 2. New C9 for a pre-existing condition (CS sections 3.5 and 4). |
| QA-D-14 | Shared SAN merges situations | Modify | A shared-infrastructure observation, C5 and tier C are added (CS section 2.3). Modification: groups are **not split** and links are not refused, because refusing them would hide a real shared-storage fault. See section 3, D-4. |
| QA-D-15 | Clock skew flips the leading candidate | Modify | Sensitivity line without F3 and F7 (CS section 3.5). In the demonstration it fires: without timing, mb-net-sw01 would lead. Modification: ingest time is deferred to the production track (no ingest timestamp in the synthetic model). |
| QA-D-16 | Tiers save 1 of 24; signals 3 and 5 too broad | Accept | Signal 5 applies only to components whose own group is ≥ MAJOR. Signal 3 applies only when the leading candidate's groups are below another group's recommendation (SP I-10). Recomputed on the new scenario: still no saving (19 of 19). The value question goes to the sponsor (SD-2). |
| QA-D-17 | Tier A safety: criticality and missing information | Accept | `effective_criticality` includes transitive dependants' applications. M1, M2 and M3 block tier A (SP I-4, I-10). |
| QA-D-18 | Contradictory label rules | Modify | One label table (CS section 8). Modification: approved reference lookups are DERIVED (the BA-21 position), not INFERRED. Section 3, D-3. |
| QA-D-19 | API, preview and totals carry all countries; vocabulary cache key | Accept | Mandatory scope, per-country export, per-country totals, caches keyed by `(country, resource_id)` (SP I-4, I-15; REQ R10.3, R10.7, R10.8). |
| QA-D-20 | Criteria not testable as assigned | Accept | Mostly removed by the scope decision: the ledger and enforcement are in this delivery, so the "computed now, enforced later" split is not needed. The R8.6 check is defined in DS section 7. R4.2 (blind-spot report) and R4.6 wording are routed to Abd for W6. |
| QA-D-21 | Scope: ledger and enforcement deferred; items before decisions | Accept | Coordinator decision: the ledger (Increment 1, in progress), enforcement, baseline instrument and brought-forward items are all in this delivery (SP section 1). Pending items are labelled "(pending D17/D18/D3)" in the output. |
| QA-D-22 | Oracle details (C4, propagation note, "alive from 09:21") | Accept | The JO oracle is withdrawn. Each point is fixed in the rule: C4 names every overlapping candidate; the P note is defined; the recovery alert never counts as liveness. The new oracle applies them (OR section 7). |
| QA-D-23 | F4 scope | Accept | Conditions of c's episodes in this situation (CS section 3.1). |
| QA-D-24 | Conflict signal 4 ambiguous | Accept | An unhealthy check, or a problem source not cleared after `recovery_at` (SP I-10). |
| QA-D-25 | UNKNOWN criticality and confirmation | Accept | Unmapped at ≥ MAJOR requires confirmation. The TIER1 default is dropped in favour of the policy (SP I-4; OD changed defaults). |
| QA-D-26 | `as_of` rejection rule | Accept | Reject an `as_of` before the latest alert of that country; ignore later heartbeats, counted in the report. |
| QA-D-27 | Unstable situation ID | Accept | `situation_key = country + ":" + earliest anchor alert ID`; merge history in the ledger (CS section 2.3). |
| QA-D-28 | Resource-level canonical matching; `same_condition` fallthrough | Accept | No fallback when both conditions are set. Lint warning for single-token patterns (SP I-5, REQ R7.8). Resource-level pairing of "pool B normal" with "pool A exhausted" remains a known limit; dictionary authors can split conditions. |
| QA-D-29 | Confirmation ignores the condition | Accept | `Heartbeat.condition_id`. A generic check confirms only when the policy allows it (`generic_check_confirms`), and is labelled "generic health check" (SP I-3, I-7). |
| QA-D-30 | Concurrent unmapped alert not in conflicts | Accept | New C12 on the leading candidate when M1 fires (CS section 4). |
| QA-D-31 | V5 underspecified | Accept | V5 is withdrawn with the JO scenario. The XB country data and V-SWAP replace it, and QA's QA-CTY-07 definition is adopted for regression. |
| QA-D-32 | Reference data written with the answer | Accept | Freeze rule: reference files and hashes are committed before ranking work starts; changes need Architect and QA agreement; QA keeps held-out variants (DS sections 2 and 6). The DS and OR split also keeps expected answers out of the developers' input. |
| QA-D-33 | Cycles inflate F2 and C6 | Accept | Members of the same strongly connected component are excluded from F1, F2 and C6 (CS section 3.1). |
| QA-D-34 | R1.14 wording; recovery hash domain; web loader | Accept | R1.14 amended (REQ). Hash domain `"recovery-group\x1f"` (SP I-6). `load_bundle` gives alerts, heartbeats, reference data and per-country `as_of` to the web (SP I-15). |

## 3. Unresolved disagreements

The Architect has not changed these to match the reviewer. Both sides are
stated so the sponsor or the team can rule. None blocks Increment 1.

**D-1. Correlation hop limit (BA-26 COR-1).**
- *BA:* a link up to 4 hops, so that chains through silent intermediate
  components are not missed.
- *Architect:* 2 hops between alerting episodes. Linking is transitive through
  alerting components, so long alerting chains still join. A 4-hop limit
  without alerts in between merges unrelated faults in dense catalogues, and
  makes the shared-infrastructure problem (D-4) worse.
- *Evidence:* the demonstration needs only 1-hop links, so it does not decide
  this.
- *Proposed ruling:* keep 2 for this delivery. QA adds a held-out case with
  two silent intermediates to measure what is lost.

**D-2. Ranking method (BA-27).**
- *BA:* a lexicographic order: earliest first, then most dependants, then
  supporting minus conflicting, with severity only as a tie-break; symptoms
  excluded from candidacy; clock tolerance 30 s.
- *Architect:* additive scoring F1–F7, every point printed, tolerance 60 s.
  - F7 now applies the BA's time-order principle as a penalty.
  - The sensitivity line shows when timing decides the result.
  - A strict "time first" order lets one skewed clock decide alone. Scoring
    makes it one input, visible.
- *Where they differ on the demonstration:*
  - The BA's oracle expected mb-db-01 to be a symptom only. The Architect
    shows it as an alternative within 2 points (MB-009 pool exhaustion is a
    plausible independent cause).
  - In V-CAT the BA expected mb-dbhost-01 to lead. The Architect's rules give
    mb-db-01 7 against mb-dbhost-01 6, because db starts 30 s after dbhost,
    which is inside both tolerances, and db also has F4 and F6.
- *Proposed ruling:* keep scoring (D18 open). Revisit with labelled pilot
  data.

**D-3. Label for reference-data lookups (BA-21 against QA-D-18).**
- *QA:* anything using catalogue or dictionary data is INFERRED, because the
  data can be wrong.
- *BA, adopted:* an approved, versioned lookup is DERIVED and cites its
  version. INFERRED is reserved for statements that go beyond the data.
- *Architect's reason:* if every catalogue lookup is INFERRED, almost every
  line is INFERRED, and the label stops telling the operator what is
  uncertain. Data quality is handled by citing versions and by M-items.
- *Proposed ruling:* the BA rule. QA confirms it can test CS section 8 as a
  table.

**D-4. Shared infrastructure (QA-D-14).**
- *QA:* links through a high fan-out component should require a shared
  application, or the groups should not merge.
- *Architect:* keep the merge, and flag it (observation, C5, tier C).
  Refusing the link would hide genuine shared-storage incidents, which are a
  common real cause, and the flag makes the risk visible.
- *Proposed ruling:* flag only for this delivery. QA's held-out "SAN is
  noise" variant measures the cost.

**D-5. BA no-hardcoding rule H-10 (V-NOCONFLICT).**
- *BA:* removing MB-006 should make the leading candidate's conflicting
  evidence "none found".
- *Architect:* removing MB-006 removes exactly C10. C1, C2, C4, C7 and C12
  come from other data. Making them disappear would need scenario-specific
  logic, which H-1 forbids.
- *Proposed ruling:* the modified rule in DS section 7.

**D-6. Healthy signal on an unaffected component (BA scenario, V-NET).**
- *BA:* in V-NET, the array-health OK (MB-006) should appear as evidence that
  storage is healthy.
- *Architect:* mb-stor-01 has no problem episode in V-NET, so no generic rule
  attaches MB-006 to the situation. It stays a separate unlinked recovery
  (M11).
- *Proposed ruling:* accept the gap for this delivery. Backlog item: "healthy
  signals on providers of affected components are shown as context".

**Agreed by both reviewers and the Architect, no ruling needed:** no
automatic closure, suppression or downgrade; customer impact UNKNOWN without
threshold evidence; synthetic data only; country separation at every layer;
the tamper-evident (not tamper-proof) wording for the ledger.

## 4. Items for the sponsor

The short list is in [open-decisions.md](../open-decisions.md), "v2.1:
decisions that need the sponsor now":

| # | Decision needed |
|---|---|
| SD-1 | CMON never gates an administrator call (BA-13) |
| SD-2 | Tier C distinct-evidence review (BA-17) |
| SD-3 | Recovered CRITICAL keeps CALL (BA-08) |
| SD-4 | Decision record, with no closure in CMON (BA-10) |
| SD-5 | Suggested first contact (D17) |

The disagreements D-1 to D-4 can be decided by the sponsor or delegated to
the team. The Architect's proposed rulings are the defaults.

## 5. W6 status (added after Abd's W6; sections 1–4 above are kept as written)

Abd finalised requirements.md and analyst-flow.md
([ba-w6-notes.md](ba-w6-notes.md)) with no disputed criteria. His positions on
section 3:

| Disagreement | Abd's position | Outcome |
|---|---|---|
| D-1 hop limit | Concedes | 2 hops. Backlog item B-23 ("near miss"). |
| D-2 ranking | Compromise: concedes the method | Additive scoring. His display-only conflict item becomes backlog item B-21. |
| D-3 labels | Maintains the DERIVED rule, as adopted | Lara still confirms she can test it as a table |
| D-4 shared infrastructure | Compromise: flag now | His per-application owner list becomes backlog item B-22 |
| D-5 H-10 | Concedes | — |
| D-6 V-NET | Concedes | Backlog item B-24 |

The open questions Abd routed to the Architect are answered in sprint-plan
section 9.1 (W5b-1 to W5b-5). New evidence after approval is listed for the
sponsor as SD-4b, with the default "do not reopen". The QA oracle is unchanged
by W5b.
