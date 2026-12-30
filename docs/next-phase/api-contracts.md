# CMON API contracts (W5f; updated W5g to match the merged code)

Owner: Adam (Lead AI Architect). Status: **binding for the current delivery
(Increment 2)** for items marked *built*. Items marked *planned* are designed
in the sprint plan, and this document fixes their names and shapes. Items marked
*proposed* need Zain's agreement (process items) or Owner's approval (scope items)
before anyone builds them. Decision record: [ADR-014](adr/ADR-014-versioned-additive-api-contracts.md).

Read from the checked-out branch `claude/gracious-ride-srn1fm` on 2026-12-22.
I could not pull, so a later commit may have moved line numbers. Each `file:line`
citation points at the definition. If a line has moved, search for the name.

**Late note (Zain, while this was written): W7b-1 and W8c are now merged.**
My checkout does not have them. The W7b-1 items (R14, R17, the
`follow_up_review` keys, `approval_history`, new ledger actions) and the W8c
items (`recovery_checks`, `situation_rule`, `mandatory_call`, `contacts`) are
marked **P** here, but they may already be built. **Where the merged code uses
a different key or route name, the merged name wins.** Omar and Tala each reply
with any differences, and I update this file and record them as G-10 onwards.
Check G-1 first: it may already be fixed in W7b-1.

Purpose: Tala (intelligence), Omar (backend and workflow) and Nour (UI design)
can work in parallel against fixed interfaces. Nothing here changes an approved
rule. It writes down the interfaces that already exist and names the planned
ones.

Legend: **B** built · **P** planned (designed, in this delivery) · **X** proposed (not approved).

---

## 0. Summary for each consumer

| Who | Reads | Writes | Must not touch |
|---|---|---|---|
| Tala | reference data, alerts, heartbeats | `report_to_dict`, `assessment_snapshot`, `situations_view`, `classes_for_group`, `FollowUpThresholds` (section 2) | `workflow.py`, `review.py`, `ledger.py`, `server.py`, the workflow part of `index.html` |
| Omar | section 2 outputs only, through the listed functions | HTTP API (section 3), ledger payloads | `intelligence.py`, `correlation.py`, `reference.py`, `acknowledgement.py`, the Situations block of `index.html` |
| Nour | section 3 responses (design against these field names) | prototype only, with no production code | everything under `src/` |

Fixture for design and tests (synthetic): `python -m cmon.mobile_demo --snapshot T2 --country XA --json`
prints one `report_to_dict` payload (`src/cmon/mobile_demo.py:34-37`).

---

## 1. Module ownership and the change rule

### 1.1 Ownership (from sprint-plan sections 4, 5 and 9.7.1, confirmed here)

| Area | Owner | Files | Notes |
|---|---|---|---|
| Intelligence assembly, report, snapshot | **Tala** | `intelligence.py` | `report_to_dict`, `assessment_snapshot`, `situations_view` |
| Correlation and ranking | **Tala** | `correlation.py` | |
| Reference data | **Tala** | `reference.py`, `reference_data/**`, `vocabulary.py`, `similarity.py` | |
| Acknowledgement classes, profiles | **Tala** | `acknowledgement.py` | re-exported by `review.py:36`; Omar never edits it (sprint-plan 9.7.1) |
| Scenario data and demo | Tala | `mobile_scenario.py`, `mobile_demo.py`, `scenarios/mobile_banking/**` | |
| Situations block of the page | Tala | `index.html:133-210` (`SITUATIONS:BEGIN` … `END`, `<script id="situations-js">`) | renders `situations_view` and contains no logic |
| Workflow and store | **Omar** | `workflow.py` | |
| Ledger | **Omar** | `ledger.py` | |
| Review tiers and the comparator | **Omar** | `review.py`, planned `followup.py` | Tala never edits `review.py` |
| HTTP server | **Omar** | `web/server.py` | |
| Page (everything except the Situations block) and the JS mirror | **Omar** | `web/index.html` | |
| Core alert pipeline | Omar | `models.py`, `labels.py`, `classify.py`, `grouping.py`, `lifecycle.py`, `briefing.py`, `metrics.py` | Tala consumes these and asks Omar for changes |
| UI and UX design system, prototype | **Nour** | design artefacts outside `src/` | implementation goes to Omar (workflow UI) or Tala (Situations block) after Owner approves the prototype |
| Contracts (this file) | **Adam** | `docs/next-phase/api-contracts.md` | |

### 1.2 Change rule (ADR-014)

1. **Only additive changes.** A producer may **add** a key, or a new optional
   field with a default. It may never rename, remove, retype, or change the
   meaning or units of an existing key.
2. **Enum values are part of the contract.** Adding a value to a closed set
   (recommendation, tier, label, episode state, ledger action, statement code
   group) counts as a **contract change**, not an additive one. Consumers must
   be told before the merge, because a UI `switch` may otherwise drop the value.
3. **Ledger-stored shapes are permanent.** `assessment_snapshot` and every
   ledger payload are kept for ever in hash-chained entries. Readers must
   accept every older shape ("not comparable" handling, sprint-plan 9.5.1).
   A key that has been written to a ledger is never removed from the producer.
4. **Version field (X, see G-2).** Add `contract_version` (string, `"MAJOR.MINOR"`)
   to `report_to_dict`, `situations_view`, `/api/state` and every
   `incident_to_dict`, and `snapshot_version` to `assessment_snapshot`.
   Start at `"1.0"`. An additive change raises MINOR, and an enum addition also
   raises MINOR but must be announced. MAJOR is never raised in this delivery:
   a breaking change needs an ADR and Owner's approval of the plan.
5. **Who must be told** (before the merge, through Zain):

   | Change in | Tell |
   |---|---|
   | `report_to_dict`, `situations_view` | Omar, Nour, Lara, Adam |
   | `assessment_snapshot`, `FollowUpThresholds`, `classes_to_dict` | Omar (comparator, ledger), Lara (oracle), Adam |
   | HTTP route, request or response | Nour, Tala (if the Situations block reads it), Lara, Adam |
   | Ledger action or payload | Lara, Abd (R2.7), Adam |
   | Any enum value | everyone above |

6. **Tests.** Each producer keeps a key-set test for its payloads. A missing
   key fails the test, and an added key updates the expected set in the same
   PR. Lara's regression suite (W10c) checks the key sets from her own run.

---

## 2. Intelligence engine → backend (Python)

Entry point: `analyse(alerts, heartbeats=(), reference=None, as_of=None, **configs) -> dict[str, CountryReport]`
(**B**, `intelligence.py:187-218`). The country partition comes first. The function
returns one report per country in sorted order, never reads the clock, raises on
duplicate `alert_id`, and raises when `as_of` is given for a country with no
alerts. Other configuration names give a `TypeError` (`intelligence.py:196-198`).

Python objects (**B**): `CountryReport` (`intelligence.py:99-120`, with
`situation(key)` lookup at `:115-120`) and `SituationAssessment` (`:74-96`).
Omar reads them **only** through `report_to_dict`, `assessment_snapshot`,
`situations_view`, `CountryReport.situation()`, `.assessments`, `.groups`,
`.episodes`, `.classes`, `.briefing`, and the fields of `SituationAssessment`
that `workflow.py` already uses (`situation`, `review_tier`, `tier_reasons`,
`customer_impact`, `tier_input`). Any new field read needs Tala's agreement.

### 2.1 Shared value types

| Type | Shape | Source |
|---|---|---|
| Statement | `{label, text, refs: [str], code}` | **B** `labels.py:95-96` |
| label | `"OBSERVED" \| "DERIVED" \| "INFERRED" \| "UNKNOWN"`; operator text "Seen in alerts", "Calculated by rule", "Inferred, not confirmed", "Unknown" | **B** `labels.py:32-49` |
| recommendation | `"call_administrator" \| "monitor" \| "no_action"` | **B** `briefing.py:48-51` |
| tier | `"A" \| "B" \| "C"`; operator text "Quick review", "Key-evidence review", "Full review" | **B** `intelligence.py:164`, `review.py:60` |
| candidate role | `"leading" \| "alternative" \| "probable_symptom" \| "unexplained"` | **B** `correlation.py:37-42` |
| episode state | `"DETECTED" \| "ONGOING" \| "RECOVERY_DETECTED" \| "RECOVERY_VALIDATED"` | **B** `intelligence.py:55-60` |
| missing-information code order | `M1, M1s, M2 … M11` | **B** `intelligence.py:63` |
| report headings (nine, fixed order) | `HEADINGS` | **B** `intelligence.py:43-53` |
| timestamps | ISO 8601 with offset, UTC | **B** throughout |
| severity | **inconsistent case**, see G-3 | |

### 2.2 `report_to_dict(report) -> dict` (**B**, `intelligence.py:1090-1122`)

| Key | Type | Notes |
|---|---|---|
| `country` | str | ISO 3166 alpha-2; one country per payload |
| `as_of` | ISO str | |
| `environment` | `"synthetic"` | `intelligence.py:39` |
| `reference_versions` | [str] | one line per reference file and version |
| `configs` | {name: str} | grouping, briefing, lifecycle, correlation, review (`:285-293`) |
| `ignored_heartbeats` | int | heartbeats after `as_of` |
| `totals` | {str: int} + `tag` | keys `alerts, problem_alerts, recovery_alerts, groups, problem_groups, recovery_groups, duplicates, situations, correlated_situations, review_actions`, plus `groups_<rec>` and `situations_<rec>` for each recommendation (`:270-284`); `tag = "synthetic test result"` |
| `groups[]` | dict | `AlertGroup.to_dict()` (`grouping.py:153-169`), plus `classes` (`classes_to_dict`), `kind` (`problem`/`recovery`), `linked_group_id`, `recommendation`, `rule`, `reason` (`intelligence.py:1013-1021`) |
| `episodes[]` | dict | `episode_id, resource_id, category, condition_id, state, state_text, problem_group_ids, recovery_group_ids, first_problem_at, last_problem_at, max_severity, recovery_at, flap_count, flapping, policy_refs, quiet_period_minutes, blockers[Statement]` (`:998-1010`), sorted by `episode_id` |
| `situations[]` | dict | see below |

`situations[]` (`:1104-1121`): `situation_id`, `situation_key`, `group_ids`,
`episode_ids`, `links[{episode_a, episode_b, path, catalogue_ref}]`, `mapped`,
`long_running`, `candidates[{resource_id, rank, score, role, features[{code, points, statement}], explained, affected_providers, supporting[], conflicting[]}]`,
`recommendation`, `review_tier`, `highlighted_alert_ids`, `customer_impact`
(Statement), `headings[{title, statements[]}]` (the nine headings,
`:935-964`), and `snapshot` (2.3, with `as_of`, `rule_set_version` and
`reference_versions` filled in).

Also built since W5f: `explainability`
`{recommendation, rule, why[], why_not[{alternative, …Statement}], what_would_change[]}`
(W8e), `recovery_checks` and `contacts` (2.6, W8c), and `dependency_graph`
(W8f, extended by 2.8).

Identity: `situation_id = "SIT-" + sha256(country, sorted group_ids)[:12]`
changes when membership changes. `situation_key = country + ":" + anchor alert ID`
is stable, and **the ledger and the UI key on `situation_key`**
(correlation-strategy 2.3).

### 2.3 `assessment_snapshot(a, as_of=None, rule_set_version="", reference_versions=()) -> dict` (**B**, `intelligence.py:1024-1060`)

The payload of `system_recommended` and `candidates_snapshot` ledger entries
(I-12), and the input to the follow-up comparator. **Shape stored in the ledger: permanent.**

| Key | Type | Added by | Status |
|---|---|---|---|
| `situation_key`, `situation_id` | str | I-12 | B |
| `as_of` | ISO str or null | I-12 | B; filled by the workflow since W7b-1 (G-1 closed). Older ledger entries may still hold null. |
| `recommendation` | recommendation | I-12 | B |
| `group_ids` | [str] | I-12 | B |
| `groups[]` | `{group_id, recommendation, evidence_alert_ids}` | I-12 | B |
| `explanation` | [Statement] | I-12 | B |
| `rule_set_version` | str | I-12 | B; filled since W7b-1 (G-1 closed). Older entries may hold "". |
| `reference_versions` | [str] | I-12 | B; filled since W7b-1 (G-1 closed). Older entries may hold []. |
| `tier`, `tier_reasons` | tier, [Statement] | I-12 | B |
| `candidates[]` | `{resource_id, rank, score, role}` | I-12 | B |
| `missing_codes` | [str], sorted | I-12 | B |
| `customer_impact` | `{label, field, alert_id, status, observed[{application_id, field, alert_id}]}`; `status` is one of `observed`, `not_observed`, `not_numeric`, `no_field`, `not_configured`, `unmapped`, or `unknown` (legacy fallback) | 9.5.1 (T2, D2) | B `:1080-1087`, `:524-531` |
| `episode_states[]` | `{resource_id, condition_id, state, blockers[]}`, sorted | 9.5.1 (T5, D5) | B |
| `conflict_signals` | [code], sorted, `SIG*` | 9.5.1 (T4) | B |
| `alert_ids` | [str], sorted, problem and recovery | 9.6.6 Q1 (precondition E, B′) | B |
| `alert_index[]` | `{alert_id, timestamp, resource_id, condition_key, event_type}`; `condition_key` is the condition ID or `"tokens:<sorted tokens>"` | 9.7.2 (T8) | B `:1063-1077` |
| `follow_up_thresholds` | `FollowUpThresholds.to_dict()` or null (2.5) | 9.7.2 | B |
| `snapshot_version` | `"1.0"` | ADR-014 | **X** (G-2) |
| `recovery_checks` | list of `{code, factor, outcome, reason, refs}` (K0–K6 in order), or null (2.6) | W8c (SD-3) | **B**; ledger-stored, shape frozen |
| `situation_rule` | `"Rule 1R"` or null. The full rule that set the situation recommendation is `explainability.rule` in `report_to_dict` (W5g correction: merged name wins) | W8c (D1 via Rule 1R, Q15) | **B** |
| `mandatory_call` | `true \| false \| null` (K6 resolved: true if any application states true, false only if all state false) | W8c (escalation banner, 9.7.2) | **B** |
| `max_severity`, `effective_criticality`, `affected_applications`, `affected_application_details` | see `intelligence.assessment_snapshot` | W8e | **B** |

### 2.4 `classes_for_group(group, reference) -> tuple[EvidenceClass, ...]` (**B**, `acknowledgement.py:325-329`)

- The function raises `ValueError` when `group.country != reference.country`,
  which enforces country separation by structure.
- Calls `equivalence_classes(group, profile_for_group(...), impact_fields_for_group(...))`
  (`:252-292`, `:311-322`). The function is pure and order-independent. Classes
  are sorted by the representative's `(timestamp, alert_id)`. Every alert is
  in exactly one class.
- `EvidenceClass` (`:151-161`): `group_id, class_key, chunk_index, representative_alert_id, member_alert_ids, eligible, ineligible_reasons, member_differences, signature`.
- Serialised by `classes_to_dict` (`:300-308`): the same keys. `member_differences`
  becomes a list of operator strings, and `signature` becomes `[[part, value], …]`
  in `SIGNATURE_PARTS` order (`:35-36`).
- `review_action_count(classes)` = the number of classes (`:295-297`).
- **Already precomputed per group** in `CountryReport.classes` (`intelligence.py:266`)
  and in `report_to_dict.groups[].classes`. Omar's W7c should read
  `report.classes[group_id]` and not recompute it. The JS mirror **never**
  recomputes signatures (sprint-plan 9.7.1). It enforces coverage from the
  exported classes.

### 2.5 Follow-up thresholds (**B**, `acknowledgement.py:46-63`, resolved at `intelligence.py:351-353`)

`FollowUpThresholds.to_dict()`:
```json
{"severity_step": 1, "recurrence": {"count": 5, "window_minutes": 60},
 "impact_step": {"business_txn_failure_rate": "5"}, "profiles": [["RP-XA-MB", 1]]}
```
- Defaults: `severity_step 1`, `recurrence 5 / 60 min`, `impact_step {}` (RP-GLOBAL).
- Resolved over every application of every component of the situation
  (component plus transitive dependants), strictest per field:
  `severity_step`, `recurrence.count` and each `impact_step` take the lowest
  value, and `window_minutes` takes the highest (`acknowledgement.py:116-126`).
  `impact_step` values are decimal **strings**.
- Semantics fixed by sprint-plan 9.8. These belong to Omar's comparator and are
  restated here so that it and the UI agree:
  - **T8 fires when the count is greater than `recurrence.count`**. Exactly
    `count` does not fire. Operator text: "more than <count> in <window> min".
  - The window is **inclusive** (`t − anchor ≤ window`), is anchored on the
    first post-baseline alert of the key, and the next alert outside it starts
    a new window.
  - The recurrence key is `(resource_id, condition_key)` from `alert_index`.
    There is one reason per key per baseline.
  - T7 and D7 use `severity_step`. A change to or from CRITICAL always fires.
- Comparator (**P**, Omar, W7b-1/W7b-2):
  `material_changes(baseline_snapshot, current_snapshot, new_alert_ids, thresholds, reassessed_baseline=None) -> tuple[Statement, ...]`,
  with codes `T1–T8` and `D1, D2, D5, D6, D7`. It is table-driven. Until the
  resolver result is passed in, `thresholds` defaults to an RP-GLOBAL constant.

### 2.6 SD-3 and SD-5 outputs (**B**, Tala, W8c; merged names recorded in W5g)

**SD-3 recovered-CRITICAL checklist.** `recovery_checks`, in
`report_to_dict.situations[]`, `situations_view` and the snapshot, is a **list**
or `null`. It is already stored in ledger snapshots, so the shape is frozen.
`null` means rule R14.1 does not apply: no CRITICAL problem episode in the
situation has a recovery event.
```json
[{"code": "K0", "factor": "confirmed recovery", "outcome": "FAIL",
  "reason": "...", "refs": ["MB-..."]},
 ... K1 … K6, always all seven, in order]
```
- `outcome` is one of `PASS`, `FAIL` or `UNKNOWN`.
- Whether Rule 1R applied is read from `situation_rule == "Rule 1R"`.
  Otherwise the situation recommendation stands, and the `RETAIN` lines say why.
- A summary object (`applies`, `rule2_also_applies`, outcome), if one is ever
  wanted, goes under a **new** key. It never replaces this list.
- **Statement codes (as merged):**
  - `RCHECK`: one per K line.
  - `RETAIN`: "CALL retained: K<n> …".
  - The Rule 1R MONITOR wording uses code `RULE` with ref `"Rule 1R"`. There is
    no `RULE1R` code.
  - W8c and W8e also added `GROUPRULE`, `OWNER`, `WHYNOT` and `WHYCHANGE`.
  - `RLIMIT` (two DERIVED lines shown with the checklist) states the R14.10
    limits: escalation policies outside CMON aren't checked, and the
    `transient_max` and K3 windows are configurable defaults.
  - All are enum additions (rule 1.2.2) and are now announced.
- **Inputs.**
  - `policies.json` may set `mandatory_call` (bool); absent means UNKNOWN.
  - `transient_max` (default 10 min) and `recurrence_window` (24 h) are
    `IntelligenceConfig` parameters, **not** in `policies.json`.
  - The dataset may give `coverage_start`.

**SD-5 ownership.** This replaces the free text of today's `CONTACT` statements
(`intelligence.py:715-733`), which stay as Statements for the headings. The
structured form is a new key, `contacts`, on `report_to_dict.situations[]`:
```json
[{"resource_id": "mb-stor-01", "role": "leading candidate", "order": 0,
  "label": "INFERRED", "owner_team": "...", "oncall_ref": "...",
  "ownership": {"status": "NOT_VERIFIED", "reason": "missing",
                "source": null, "verified_on": null, "verified_by_role": null,
                "age_days": null, "max_age_days": 180, "catalogue_ref": "XA-CAT-1 ..."}}]
```
- `role` is the candidate role text: `"leading candidate"` or `"alternative"`.
  When there is no ranked candidate it is `"the CALL group"`. `order` starts
  at 0. `contacts` is empty unless the situation recommendation is CALL.
- An entry whose owner is unknown (no catalogue entry, or `owner_team` or
  `oncall_ref` missing, M9) has `label: "UNKNOWN"`, `owner_team: null` and
  `oncall_ref: null`. Its `ownership.status` is `UNKNOWN`, or `NOT_VERIFIED`
  when only `oncall_ref` is missing.
- `status` is one of `VERIFIED`, `NOT_VERIFIED` or `UNKNOWN`.
- `reason` is one of `missing`, `incomplete`, `too_old`, `future` or `null`.
  These are the **four** NOT VERIFIED reasons; sprint-plan §9.6.3 now says four
  (G-9 closed).
- The recommendation label is always `INFERRED`. The ownership fact is DERIVED
  and cites the catalogue. The texts are in sprint-plan 9.7.5 Q13. Every
  rendering ends with "CMON sends nothing".
- Catalogue (Tala): a component may carry
  `ownership_verification: {source, verified_on, verified_by_role}`.
  `ownership_max_age` defaults to 180 days.

### 2.7 `situations_view(report) -> dict` (**B**, `intelligence.py:1125-1142`)

A read-only, precomputed payload for the Situations block. It contains no logic.
`{country, as_of, environment, reference_versions, totals, situations[{situation_key, situation_id, recommendation, review_tier, review_tier_text, groups, group_ids, leading, headings[{title, statements[ + operator_label]}]}]}`.
`leading` is null unless there are at least two candidates. W8c added
`recovery_checks` and `contacts`, and W8f added `dependency_graph` (all
**B**). W5g adds `candidates` (the full `report_to_dict` shape),
`affected_application_details` and `forecast` (**P**, 2.8). R16 serves this
payload.

### 2.8 W5g additions (Tala, plus one Omar key; design in sprint-plan §9.10)

All of these are additive, and built keys keep their names and meanings.
Status is taken from the merged code (Tala's W5g steps 1–2, 955 passed). For
any difference between this table and the code, the merged names win.

| Where | Key | Shape | §9.10 | Status |
|---|---|---|---|---|
| `situations[].dependency_graph`, top level | `graph_version` (`"1"`), `catalogue_ref`, `edge_classes`, `impact_paths[{from, to, nodes[], statement}]` | G1, G9 | 9.10.2 | **B** |
| same, top level | `omitted: {nodes: [resource_id], reason: str \| null}` | **As merged, `nodes` is the sorted list of omitted IDs, not a count.** The UI shows its length. | G10 | **B** |
| same, `edges[]` | `edge_class` | `runtime \| data \| hosting \| storage \| network \| auth \| null` | G2 | **B** |
| same, component nodes | `monitored`, `heard`, `status_reason` (Statement, `GSTATUS`), `context` (`in_situation \| neighbour \| impact_path \| concurrent_unmapped`), `observed_names[{source, name, alias_ref}]`, `layer` | G3–G7 | 9.10.2 | **B** (`observed_names` stays empty until C2) |
| same | service nodes `{id, kind:"service", name, country, customer_facing, layer: 0}` and edges `{kind:"serves", type:"serves"}` | `kind` gains the values `service` and `serves` (enum addition, announced). Node order as merged: components by ID, then applications, then services. Edges by `(kind, from, to, type)`. | G8 | **B** |
| `situations[].candidates[]` | `why_not` | [Statement], code `RCWHY`; empty for the leader. Unequal scores: the gap line, then **every** feature whose points differ from the leader's, in either direction, in F order, as `F<k> <cand> vs <leader>: <text>`. These differences add up to the gap. Equal scores: one line naming the tie-break. | 9.10.3 | **B** |
| `situations[].candidates[].features[]` | `name` | operator name from `correlation.feature_names(cfg)`; the F7 text is built from `lead_tolerance` | 9.10.3 | **B** |
| `situations[].candidates[].conflicting` | new code `C13` | Statement | 9.10.3 | **B** |
| `situations[].forecast.recurrence_watch[]` | `{resource_id, condition_key, count, anchor_at, window_end, threshold_count, window_minutes, profiles, status, statement}` | `status`: `exceeded`, `window_closed`, `next_exceeds`, `below`, decided in that order of precedence. Code `RWATCH`. | 9.10.4 | **B** (W5g step 4) |
| `situations[].forecast.recurrence_outlook[]` | see §9.10.4 | Code `FCAST`. Hidden in the UI until it passes Lara's gate (SDN-11, approved). | 9.10.4 | P |
| `reference_versions` | `aliases <CC>-ALIAS-<v> (sha256:…)` | present only when an alias file exists | 9.10.1 | **B** (W5g step 3) |
| alert attributes (aliased alerts only) | `cmon_observed_resource_id`, `cmon_alias_ref` | Reserved names. They use underscores because `models.py` allows only `[a-z0-9_]`. An input alert carrying any `cmon_` attribute is refused. | 9.10.1 | **B** (W5g step 3) |
| `dependency_graph` RECOVERY_VALIDATED `status_reason` | text "Recovery confirmed by evidence: <ids>"; refs = recovery alert IDs, then `evidence_refs`, then policy refs | Nour's UX3-1, R1.21. The first merge cited policy refs only. | 9.10.2 G4 | P (Tala, XS) |
| `IntelligenceConfig` | `graph_max_nodes` 60 (**B**); `forecast_min_history` 7 d, `forecast_min_events` 3, `forecast_horizon` 24 h (P) | | 9.10.2, 9.10.4 | mixed |
| `situations_view` | `candidates`, `affected_application_details`, `forecast` | for R16 | 9.10.6 | P |
| `follow_up_review.triggers[]` (Omar) | `direction` | `"increase" \| "decrease"`, from `TriggerRule.direction` | 9.10.6 | P |

New statement codes, all enum additions to announce: `GSTATUS`, `GPATH`,
`RCWHY`, `C13`, `RWATCH`, `FCAST`. Nothing in 2.8 is written to the ledger
snapshot.

---

## 3. Backend HTTP API → UI

Server: `python -m cmon.web` (`server.py`), standard library only, no external
calls. JSON in and out. The page is `GET /` or `/index.html`, with boot data
embedded as `<script id="cmon-boot">` (`server.py:124-129`).

### 3.1 Cross-cutting rules (**B**)

| Rule | Behaviour | Source |
|---|---|---|
| Country scope | A server holds **one** country when started with `--country`. The intelligence (mobile) dataset requires it. An unscoped server is a legacy multi-country demo (banner, TD-1). | `server.py:146-155`, `:352-380` |
| Unscoped server | Ledger and situation routes return **404** `{"error":"not found"}` and nothing is logged (R10.11). The page boot carries `banner` = "Multi-country demonstration view: not country-segregated (prototype only)". | `server.py:179-181`, `:104-113` |
| Foreign ID | An ID owned by another country returns **the same response as an unknown ID**, and the attempt is logged as `access_denied` in the owner's chain. An ID that exists nowhere is not logged. | `server.py:157-172` |
| Write requests | Need `Content-Type: application/json`, otherwise **415**, not logged. Body ≤ 64 KiB, otherwise **413**. Bad JSON or a non-object body gives **400**. | `server.py:318-342`, `:56` |
| Immutable ledger | `PUT`/`PATCH`/`DELETE` on any `/api/incidents/<id>…` route, and `POST` to a ledger route, give **405** and are logged as `access_denied` by "unauthenticated request", at most one per incident per minute. Other `PUT`/`PATCH`/`DELETE` give 405. Other unknown routes give 404. | `server.py:201-207`, `:261-271`; `workflow.py:1054-1083` |
| Workflow refusal | `WorkflowError` gives **400** `{"error": "<operator text>"}` | `server.py:341-342` |
| Identity | Names are typed, not authenticated. Four-eyes compares normalised names. This is a workflow aid, not access control (TD-2, PR-01). | `server.py:15-16` |
| Response headers | `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, CSP `default-src 'self'` | `server.py:283-293` |
| Error body | always `{"error": str}` | — |
| Incident ID | `INC-` + 8 upper-case hex (FNV-1a of the sorted group IDs), deterministic | `workflow.py:115-123` |
| Text limits | 4000 characters per free-text field, 100 per name | `workflow.py:126-127` |

### 3.2 Routes

| # | Method and path | Params / body | 2xx response | Errors | Status |
|---|---|---|---|---|---|
| R1 | `GET /` , `/index.html` | — | HTML with boot `{mode, dataset, country, situations?, banner?}` | — | **B** `server.py:107-113`, `:298-301` |
| R2 | `GET /api/state` | `?country=XX`, **required on a scoped server** | 200 State (3.3) | 400 missing country (not logged); 404 other country (logged when that country is known) | **B** `server.py:182-194` |
| R3 | `GET /api/incidents/{id}/ledger` | — | 200 Ledger (3.5) | 404 unknown or foreign | **B** `server.py:195-200` |
| R4 | `POST /api/incidents` | `{group_ids:[str], analyst}` | 201 Incident (3.4) | 400 (unknown group, mixed countries, empty, bad name) | **B** `server.py:209-216` |
| R5 | `POST /api/situations/{situation_key}/open` | key may be percent-encoded (`:` as `%3A`); `{accepted_group_ids:[str], analyst}` | 201 Incident | 404 malformed key; 400 unknown situation, group outside the situation | **B** `server.py:217-225`; `workflow.py:737-751` |
| R6 | `POST /api/incidents/{id}/review` | `{alert_ids:[str], analyst, reviewed?:bool=true}` | 200 Incident | 400 | **B** `server.py:235-237` |
| R7 | `POST /api/incidents/{id}/review-group` | `{group_id, shown_alert_ids:[str], analyst}` | 200 Incident | 400 | **B** `server.py:238-240` |
| R8 | `POST /api/incidents/{id}/submit` | `{analyst, recommendation, justification, note}` | 200 Incident | 400 | **B** `server.py:241-243` |
| R9 | `POST /api/incidents/{id}/decision` | `{approver, approve:bool, comment}` | 200 Incident | 400 (includes the four-eyes refusal) | **B** `server.py:256-258` |
| R10 | `POST /api/incidents/{id}/call` | `{analyst, at?: ISO-with-offset, note}`; accepted in **any** status (SD-1) | 200 Incident | 400 bad time | **B** `server.py:244-253` |
| R11 | `POST /api/incidents/{id}/follow-up` | `{analyst, external_ref}`. This records the **external** follow-up reference (ledger `follow_up_complete`). The UI text is "Record external follow-up reference" (9.6.6 Q10). | 200 Incident | 400 | **B** `server.py:254-255` |
| R12 | any `PUT/PATCH/DELETE /api/incidents/{id}…`, `POST …/ledger[/seq]` | — | — | 405 (logged) | **B** |
| R13 | `POST /api/incidents/{id}/review-class` | `{analyst, group_id, class_key, chunk_index, shown_alert_ids:[str]}` | 200 Incident | 400 for an ineligible class, a stale class key, or "Mark group reviewed" on a multi-class group (shown to the user, **not logged**, 9.7.5 Q2) | **P** W7c |
| R14 | `POST /api/incidents/{id}/remove-groups` | `{analyst, group_ids:[str], reason}`; DRAFT or RETURNED only; reason is mandatory; logged as `correlation_rejected` | 200 Incident | 400 | **B** W7b-1 (9.6.6 Q5; `server.py` action `remove-groups`) |
| R15 | `POST /api/incidents/{id}/add-groups` | `{analyst, group_ids:[str]}`; logged as `correlation_accepted` | 200 Incident | 400 | **P** (W5b-2, applies to follow-ups). Not found in `src/`. |
| R16 | `GET /api/situations?country=XX` | — | 200 `situations_view` payload (2.7, with the 2.8 keys) | 400, 404 as R2 | **P** (G-7), Omar, scheduled by sprint-plan §9.10.6. Nour's redesigned views read situations from here. |
| R17 | `GET /api/ledger/out-of-scope?country=XX` | serving country only | 200 Ledger for pseudo-record `out-of-scope` (hashed foreign IDs only) | 400, 404 as R2 | **P** W7b-1 (A-4, 9.7.5 Q17). The path name is fixed here (G-8). |
| R18 | `GET /api/management/summary?country=XX` | management mode only; GET only, POST gives 404; writes `management_viewed` in that country's chain | 200 `{country, records_by_status, situations_by_recommendation_and_tier, open_follow_ups[{incident_id, codes}], review_actions:{actions, alerts, tag}, gates}` | 400, 404 as R2 | **P** Increment 3 (9.7.4), with TD-1. **Not in this delivery.** |

**Rule for every new route (R10.13, binding):** it must be country-scoped,
it takes `?country=` for GET and checks it against the server country exactly
as R2 does, and it returns one country's data only. Foreign IDs get the
unknown-ID response and are logged.

### 3.3 State (`GET /api/state`, **B** `workflow.py:1145-1189`, `server.py:194`)

`{total_alerts, rule_set_version, groups[], incidents[Incident], dataset, country, situations[]?, episodes[]?}`
- `groups[]`: `AlertGroup.to_dict()` plus `recommendation, rule, reason, observations, related_group_ids, customer_impact, impact_basis, alerts[Alert.to_dict()], incident_id, tier, tier_reasons[], highlighted_alert_ids, situation_key`.
  **No `classes` yet.** W7c adds `classes` from `report.classes` (**P**, G-5).
- `situations[]` (report-backed servers only): `situation_key, situation_id, group_ids, tier, tier_reasons[], customer_impact, snapshot` (2.3, see G-1).
- `episodes[]`: `episode_id, problem_group_ids, transitions[{at, to_state, cause, alert_id}]`.
- **P (W7b-1 / W7c), additive:** `contract_version` (X).

### 3.4 Incident (**B**, `workflow.py:1099-1143`)

`incident_id, country, group_ids, alert_ids, status ("draft"|"pending_approval"|"approved"|"returned"), status_label, created_by, created_at, reviewed_alert_ids, system_recommendation, system_at_submission, recommendation, justification, analyst_note, submitted_by, decided_by, decision_comment, customer_impact, customer_impact_basis, events[ledger entry + detail], chain{ok, entries, first_bad_seq}, integrity_error, read_only_reason, tier, tier_reasons[], highlighted_alert_ids, group_covered_alert_ids, review_needed, override_direction ("none"|"up"|"down"), calls[], follow_up, situation_key, rejected_group_ids, submitters, not_yet_reviewed, new_since_submission, after_approval_alert_ids, new_related_groups, briefing_text`.

Follow-up review keys. They use the namespace `follow_up_review` because
`follow_up` already means the external reference (G-6). Status updated in W5g
from the merged code (65d8bfe, `workflow.py` `incident_to_dict`); **merged
names win**.

| Key | Shape | Item | Status |
|---|---|---|---|
| `follow_up_of` | incident ID or null | W7b-1 | **B** |
| `follow_up_review` | `{required: bool, record_id, triggers[{code, situation_key, reason, threshold_source}], not_comparable[code], reference_explained[{code, reason, file, old, new}], reassessment: "done"\|"not_possible_older_snapshot"\|null}` | W7b-1, W7b-2 | **B**. As merged, `threshold_source` is always `null`, and `file`, `old` and `new` in `reference_explained` are always `null`. Consumers show them only when they are not null. W5g adds `direction` to each trigger (**P**, Omar, 2.8). |
| `carried_reviewed_ids` / `carried_counts` | [str] / `{alert_id: counts}`, where `counts` is the value from `carried_status` (derived at read, never stored) | W7b-1 (9.7.5 Q6) | **B** |
| `approval_history` | `[{incident_id, submitters[], returners[{name, comment, at}], approver, approved_at}]`, oldest first (element 15) | W7b-1 | **B** |
| `escalation_banner` | str or null (R12.30). It is set when a T1 in the chain raised the recommendation to CALL, or the current snapshot has `mandatory_call` | W7b-2 | **B** |
| `classes_reviewed` | `[{group_id, class_key, chunk_index, by, at, stale: bool}]` | W7c | P |
| `override_direction` | measured against the situation recommendation, including Rule 1R (R14.14) | W7c (same key, refined meaning) | **B** (announced) |
| `recovery_checks`, `contacts` | copied from the situation (2.6) | after W8c | P |

### 3.5 Ledger (**B**, `workflow.py:1087-1097`, `ledger.py:112-131`)

`{incident_id, country, assurance: "tamper-evident, not tamper-proof", entries[{seq, at, country, incident_id, actor, actor_role, action, payload, prev_hash, hash, detail}], verify{country, ok, entries, first_bad_seq, reason, head_hash, assurance}, refusals_not_yet_logged}`.

- `actor_role` ∈ `system | analyst | approver | unknown` (`ledger.py:41`).
- `action` ∈ the closed set `ledger.py:42-52`.
- `follow_up_required` and `follow_up_trigger` are in `ACTIONS` (**B**,
  W7b-1, announced).
- `management_viewed` (Increment 3) and the side log (9.8 Q7) are still
  **P**. Each is an enum addition, so announce it (Lara, Abd R2.7).
- `group_reviewed` payload (**P** W7c): `{basis: "equivalent_evidence"|"whole_group"(legacy, read only), class_key, chunk_index, representative_alert_id, covered_alert_ids, tier, shown_alert_ids}`.

---

## 4. Contract gaps found while writing this (action needed)

| # | Gap | Effect | Owner | Status |
|---|---|---|---|---|
| **G-1** | The workflow writes snapshots with `assessment_snapshot(a)` and no context (`workflow.py:1322-1325`, used by `_situation_snapshot` at `:690-694` and `to_state` at `:1182`). So the **ledger baseline has `as_of = null`, `rule_set_version = ""` and `reference_versions = []`**. `report_to_dict` passes all three (`intelligence.py:1120`). | **Blocks W7b-2:** B′ re-assessment needs the baseline `as_of`, and the reference-change test needs `reference_versions`. Without a fix every baseline looks "older snapshot" and falls back to the Q3 gate. | Omar: pass `report.as_of`, `briefing.rule_set_version` and `report.reference_versions` (the signature already accepts them). An A-2 hash change writes one new `system_recommended` entry per open record, which is expected. | **Closed (W7b-1):** `workflow.py` now fills all three when it writes the baseline (see the comment that cites G-1) |
| G-2 | No version field in any payload | Consumers cannot detect shape changes | Tala (engine payloads), Omar (HTTP payloads) | **X**, ADR-014 (XS each) |
| G-3 | Severity case differs: `groups[].max_severity` is lower case (`grouping.py:162`), while `episodes[].max_severity` (`intelligence.py:1005`) and the class `signature` severity part (`acknowledgement.py:190`) use upper case | UI and comparator bugs | Consumers compare case-insensitively. Producers keep the current values (additive rule). Proposed: add `max_severity_name` (upper case) to groups. | X |
| G-4 | An unknown or foreign incident gives **400** on POST actions (`workflow.py:637-640` raises `WorkflowError`) but **404** on the ledger GET | Segregation still holds, because foreign and unknown give the same response, but the UI must handle both | Nour and Omar: treat 400 "unknown incident" and 404 alike. No change. | frozen as is |
| G-5 | `/api/state` groups have no `classes` (the report has them) | W7c UI cannot render classes | Omar, W7c | P |
| G-6 | Name clash: `follow_up` (external reference, R11) against the follow-up review | Confusion in the UI and API | Use `follow_up_review` for new keys and leave R11 unchanged | fixed here |
| G-7 | No GET for situations. The data is only in the boot payload. | The redesigned UI cannot refresh situations without a page reload | Omar (route) with Tala (payload) | **P**: scheduled by sprint-plan §9.10.6 (R16) |
| G-8 | A-4 requires `out-of-scope` refusals to be readable, but the ledger route accepts only `INC-` IDs | Lara cannot read them | Omar, W7b-1 (R17) | P |
| G-9 | SD-5 NOT VERIFIED has four reasons (Q13 added `future`), but 9.6.3 said three | Criteria and oracle mismatch | Abd (R15.x wording), Lara (oracle) | **closed in W5g:** sprint-plan §9.6.3 and §9.6.5 now say four; Abd and Lara align |
| G-10 | W8c merged names differ from this file's W5f draft: `recovery_checks` is a list, `situation_rule` is "Rule 1R" or null, and the codes are `RCHECK` and `RULE` with ref "Rule 1R" | Consumers built on the draft would break | Adam | **closed in W5g:** 2.3 and 2.6 now record the merged names |

---

## 5. Integration checkpoints (proposed to Zain)

1. **CP-1 (now):** G-1 fixed inside W7b-1. Key-set tests are added for
   `report_to_dict`, `assessment_snapshot` and `incident_to_dict`.
2. **CP-2 (W8c merge):** `recovery_checks`, `situation_rule`, `mandatory_call`
   and `contacts` are present. Omar's W7b-2 D1 and escalation banner read them.
3. **CP-3 (W7c merge):** R13 and `classes` in state. The JS mirror enforces
   coverage only.
4. **CP-4 (after Owner approves Nour's prototype):** UI field mapping checked
   against section 3. Any field the prototype needs that is not in section 3
   comes back to Adam as a contract change. The UI never derives intelligence.

*Adam (Lead AI Architect), W5f, 2026-12-22. If it isn't in an ADR, it wasn't decided.*
