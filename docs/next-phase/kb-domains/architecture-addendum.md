# CMON Knowledge Base: architecture addendum (Owner guidance)

Owner of this note: Adam (Lead AI Architect).
**Status: ASSESSMENT AND DESIGN ONLY.** No code, no AI model, no new
infrastructure, and no change to approved documents until the Owner reviews.

This adds to [architecture-gaps.md](architecture-gaps.md) (option A: extend
and reuse the existing reference data, which the Owner agreed). It covers the
Owner's five points and is aligned with
[business-fields.md](business-fields.md) (Abd),
[code-reuse.md](code-reuse.md) (Tala) and
[validation-scenarios.md](validation-scenarios.md) (Lara).

Unchanged by anything below:
- Rules 1–4 and 1R, tiers, classes, triggers and F1–F7 decide.
- Knowledge-base content explains, labelled INFERRED or DERIVED and citing
  its version.
- Customer impact stays UNKNOWN unless an evidence field supports it.
- Determinism and country separation hold, and every file passes the
  three-person approval gate.
- SD-10 review limits apply, and escalation is never delayed.

---

## 1. False positives: context now, learning later, never suppression

**Now (context only).** The dictionary field
`false_positives[{text, attribute?, value?}]` is shown as an INFERRED
conflicting-evidence note when its exact pattern matches: "Known false alarm
pattern for this condition: … (DICT-XA-COMMON v2)". It changes nothing else.

**Later: a "potential false positive" marker, for identification only.**

| Source | Rule | Label |
|---|---|---|
| Dictionary pattern | Exact condition plus attribute match, as above | INFERRED |
| Validated feedback (§2) | For a `(resource_id, condition_key)`, the share of approved `false_positive` feedback is at least `fp_min_share` (proposed 0.8) over at least `fp_min_count` (proposed 10) approved records. It is computed **offline** and published as an approved reference-data proposal (ADR-008, C4), never learned online. | INFERRED, citing the proposal version and its record count |

**What the marker never does**, enforced in code with tests:
- It never removes, hides, suppresses or delays an alert. Every alert ID stays
  in exactly one group.
- It never changes a recommendation, tier, class eligibility or trigger.
- It is never shown as a reason to skip review.
- Any SD-10 rule wins: on a CRITICAL alert, or where `mandatory_call` is true,
  the marker is shown as "not applied (CRITICAL / mandatory escalation)".
  Escalation is never delayed (SD-1).
- **Any later use in a decision needs a separate Owner decision.** One example
  would be letting a potential false positive join a review class. Even then it
  stays inside the SD-10 limits.

**For Lara.** Rename "false-positive suppression rate" to **potential
false-positive marking precision and recall**. Keep her guard as it is: zero
CRITICAL or mandatory-escalation alerts marked. On her open question 2, the
marker may be shown at any severity as context, but it has effect at none.

## 2. Operator feedback: data structure

**Reuse first.** The ledger already records most of what learning needs,
per country and hash-chained:

| Needed for learning | Already recorded as |
|---|---|
| Administrator decisions | `administrator_called`, `submitted` (recommendation, `override_direction`, justification), `approved`, `returned` |
| What the system said | `system_recommended` and `candidates_snapshot` (full snapshot, with reference versions) |
| Correlation accepted or rejected | `correlation_accepted`, `correlation_rejected` (R14 remove-groups, with reason) |
| Later evidence | `follow_up_required`, `follow_up_trigger`, linked follow-up reviews |
| External incident link | `follow_up_complete` (external reference, SD-4: closure stays in the bank's system) |

**Missing: the outcome after the fact.** That is a confirmed incident, the
actual root cause, a false positive, and the resolution action. The ledger
already **reserves** `feedback_submitted`, `feedback_validated` and
`feedback_approved` (`ledger.py`, ACTIONS). The proposal is to use those three
actions with one payload schema, so there is **no new store**.

```json
{"schema": "cmon.feedback/1",
 "feedback_id": "FB-<8 hex of sha256(country, incident_id, kind, subject)>",
 "country": "XA", "incident_id": "INC-…", "situation_key": "XA:MB-001",
 "baseline_seq": 7,
 "kind": "confirmed_incident | root_cause | false_positive | resolution_action | call_outcome",
 "alert_ids": ["MB-009"], "group_ids": ["…"],
 "subject": {"resource_id": "mb-stor-01", "condition_key": "volume_latency",
             "application_id": "APP-XA-MB", "asset_id": null, "lifecycle_id": null},
 "value": {},
 "external_ref": "ITSM-… (synthetic)",
 "evidence_refs": ["MB-020"],
 "text": "≤ 4000 characters, personal-data check",
 "reference_versions": ["catalogue XA-CAT-1 (sha256:…)", "…"]}
```

`baseline_seq` is the sequence number of the `system_recommended` entry the
feedback judges.

| `kind` | `value` |
|---|---|
| `confirmed_incident` | `{is_incident: true\|false}` |
| `root_cause` | `{resource_id, condition_class?, candidate_rank: int\|null}` (null means the cause was not among the candidates) |
| `false_positive` | `{scope: "alert"\|"condition_on_resource", reason}` |
| `resolution_action` | `{action_ref?: dictionary recommended-action id, text, effective: "yes"\|"no"\|"unknown"}` |
| `call_outcome` | `{needed: true\|false}`. The call itself is already in `administrator_called`; this records only whether it proved necessary. |

**Rules**
- **Who.**
  - Any analyst may submit feedback.
  - A **different** person validates it: the owner team of the component or
    application.
  - A **third** person approves it.
  - This is the existing `same_person` and SD-9 independence rule, matching
    ADR-008's "owner validation, then independent approval".
  - **Only approved feedback is used for learning.** Feedback never changes
    the approved record or its decision (SD-4b).
- **When.** Only on records that are approved, or that have an external
  reference.
- **Country.** Feedback is written to the record's own country chain, and
  every key resolves in that country. A foreign ID gets the unknown-ID
  response and is logged as `access_denied`.
- **Links.**
  - To alert, group, situation and record IDs.
  - To knowledge-base keys: `resource_id`, `condition_key` (the
    `alert_index` form), `application_id`, `asset_id`, `lifecycle_id`.
  - To the reference versions the decision used, so a later learner can
    rebuild exactly what the analyst saw.
- **Harness compatibility.** A pure export maps approved feedback to the
  harness truth format: `root_cause.resource_id` becomes `injected_fault`, and
  accepted or rejected correlations become `membership`. Real labels can then
  be scored like synthetic ones. **Lara's independent truth still gates**, and
  feedback never replaces it.
- **Synthetic only** until a pilot is approved. Retention follows the ledger
  (D14 open). If decision history is ever retrieved, names are pseudonymised
  (SDN-4).
- **Owner approval needed before build.** This adds an optional form on
  approved records, which is a workflow addition (B-11). No existing step
  changes.

## 3. Asset Inventory & EOL: contextual risk, built for later evidence

**Fields.** Abd's fields are the base. These are added for future evidence:

| Where | Field | Why |
|---|---|---|
| asset | `asset_id`, `resource_ids[]`, `asset_type`, `stack[]` | Abd §4 |
| asset | `last_verified` (ISO date, **required**), `source` (for example "CMDB export v12 (synthetic)") | Freshness. When the inventory is older than `inventory_max_age` (180 d), the line says "inventory last verified <date>". This answers Lara's Q4. |
| stack item | `layer`, `product`, `version`, `lifecycle_id`, plus `patch_level?` and `edition?` | Version-level analysis later |
| stack item | `support_override?: {end_of_support?, end_of_life?, contract_ref, reason}` | A country-specific support contract, such as locally bought extended support, without copying the global dates |
| lifecycle | `lifecycle_id, product, version, vendor, general_availability, end_of_support, end_of_life` | Abd §4 |

**EOL status**, DERIVED at the country's `as_of` and never stored:
- `SUPPORTED`;
- `NEARING_EOL` (within `eol_warning_days`, 180);
- **`EXTENDED_SUPPORT`**: accepted from Abd's F-3; after `end_of_support`,
  and not after `end_of_life`;
- `EOL`;
- `UNKNOWN`.

Dates are inclusive: a date equal to `as_of` is **not** past. This answers
Lara's Q1, and is Abd's §5.4 rule.

**Use now:** context lines only, with no score, tier or recommendation effect.

**Later, with evidence:** an offline per-`(product, version)` incident and
root-cause share, computed from approved feedback (§2) joined through
`asset_id` and `lifecycle_id`. It is published as an approved reference-data
proposal. Any use as a review signal is an Owner decision (KB Q3).

**Where EOL dates live: my recommendation is the GLOBAL lifecycle file,
referenced from assets**, with an optional per-asset `support_override`.
- **Why:** vendor dates are product facts, the same in every country. Tala's
  assets-only placement (`eol_date` on each asset record) copies the same date
  onto every asset. One change then means N edits, and the copies drift.
- **Tala's flat fields still fit.** Her `product`, `version`, `os` and
  `os_version` map onto stack layers. Her `vendor_support_end` and `eol_date`
  become the lifecycle record, or a `support_override` where a country's
  contract differs.
- **Cost:**
  - one shared global file, which holds no country data: the validator
    rejects country codes and asset IDs in it, as `GLOBAL/policies.json`
    already does;
  - one more approver set, a technology lifecycle owner.
- A missing `lifecycle_id` gives `UNKNOWN` and a lint warning, never a load
  failure.

## 4. Redundancy (essential)

### 4.1 Minimal catalogue extension

```json
"redundancy_groups": [
  {"group_id": "RG-XA-MBDB", "name": "Mobile banking DB pair (synthetic)",
   "mode": "active_active | active_passive | cluster | load_balanced",
   "members": ["mb-db-01", "mb-db-02"], "min_healthy": 1,
   "failover": "automatic | manual | none",
   "via": "mb-lb-01"}
]
```

`via` is optional: the load balancer or cluster manager component, if
catalogued.

| Owner requirement | How it is covered |
|---|---|
| Active-active, active-passive, clustering, load balancing | `mode`. A cluster uses `min_healthy` as its quorum. Load balancing uses `via` and the existing `load_balanced_by` edges. |
| Failover | `failover` |
| Multiple data centres | **Derived** from the members' `data_center`: "spans 2 data centres (XA-DC1, XA-DC2)". No new field. |
| Shared dependencies | **Derived:** a provider common to every member, found by `transitive_providers`, is flagged "shared dependency, not covered by redundancy: mb-stor-01" (DERIVED). This is the single-point-of-failure check. |

**Validation at load**, each failure naming the file and the field:
- at least 2 distinct members, all in this country's catalogue;
- `1 ≤ min_healthy < len(members)`;
- a component is in at most one group in step 1;
- `via` must exist.

Lint warnings, not failures: a consumer that depends on only some members, and
members with different roles. Dependencies keep their existing per-member
edges, so the existing graph functions are unchanged.

### 4.2 Evidence rule per member, at `as_of`

| Member state | Evidence | Label |
|---|---|---|
| FAILED | An open (DETECTED or ONGOING) episode at MAJOR or above, or an availability-class condition | OBSERVED |
| DEGRADED | An open episode below MAJOR | OBSERVED |
| HEALTHY_EVIDENCE | **Positive liveness:** a `healthy: true` heartbeat, or a fresh report from a source in `monitored_by` within 2× its expected interval (the M3 rule), **and** no open episode | DERIVED ("no problem evidence") |
| UNKNOWN | Anything else: unmonitored, not reporting (M3), or no heartbeat | UNKNOWN |

The graph's `heard` flag counts alerts, so it is **not** liveness. Nour found
this in UX-3.

### 4.3 The five impact states, per affected service or application

They are evaluated in this order. Each state needs **positive** evidence.
Missing evidence falls to UNKNOWN_IMPACT, never to a milder state.

| # | State | Evidence required | Label |
|---|---|---|---|
| 1 | **SERVICE_OUTAGE** | **Either** (a) a configured impact field at or above a new optional `outage_threshold`, which gives OBSERVED; **or** (b) every member of a group on the service's path is FAILED, or a non-redundant component on the path has an open CRITICAL availability episode, which gives INFERRED "probable outage" | OBSERVED / INFERRED |
| 2 | **SERVICE_DEGRADATION** | (a) An impact field above its threshold but below `outage_threshold`, which gives OBSERVED; or (b) a group below `min_healthy` with at least 1 HEALTHY_EVIDENCE member, or a latency or error-rate class episode on the service's entry component, which gives INFERRED | OBSERVED / INFERRED |
| 3 | **REDUCED_REDUNDANCY** | At least 1 member FAILED or DEGRADED, **and** at least `min_healthy` members with HEALTHY_EVIDENCE | DERIVED |
| 4 | **COMPONENT_FAILURE** | A FAILED component whose path to the service has a redundancy group with HEALTHY_EVIDENCE peers, or whose monitored dependants on the path have HEALTHY_EVIDENCE: "no evidence of service effect" | DERIVED |
| 5 | **UNKNOWN_IMPACT** | The default. **Peer liveness absent means UNKNOWN_IMPACT, never REDUCED_REDUNDANCY.** It also applies to unmapped components, M2/M3 gaps, and no impact field. | UNKNOWN |

**Coexistence with the customer-impact rule.**
- The impact state is a **separate** field (`service_impact[]`). The R9.9
  customer-impact statement is unchanged.
- An OBSERVED outage or degradation can come only from the **same** configured
  impact-evidence fields. The two can therefore never contradict each other.
- INFERRED states never set customer impact, and no state ever says "no
  customer impact".

**Display only first:**
- member states;
- redundancy facts (mode, data centres, shared dependency);
- the five-state panel.

**Later decision changes, each needing Owner approval** plus the harness and
Lara's independent truth:
- a healthy peer lowering a recommendation. Never for CRITICAL or
  `mandatory_call` (SD-1, SD-10);
- redundancy in F-scoring or propagation (an ADR-010 amendment);
- an impact-state change as a follow-up trigger or a tier input.

This answers Lara's Q3: a healthy peer changes only the impact text in the
first step.

## 5. Future AI readiness (no models or infrastructure now)

**How the structure prepares for AI.**
- **Stable keys** across all domains and the feedback (`resource_id`,
  `condition_key`, `application_id`, `asset_id`, `lifecycle_id`) are the joins
  and features.
- **Versioned, hashed files** give reproducible training snapshots.
- **Approved feedback** gives supervised labels keyed the same way.
- **Country partitions** give per-country datasets and indexes.
- **The free-text fields** (descriptions, causes, actions, runbook references)
  are the RAG corpus R-KB, cited as `{corpus, item_id, version, country}`.
- **Statement labels** fix the model-output rule: always INFERRED, never
  deciding (ADR-001, ADR-007).

| Capability | Deterministic rules (now or soon) | Would benefit from AI later | Data the AI step needs | Gate before AI |
|---|---|---|---|---|
| Alert meaning, causes, actions | Dictionary lookup and display | Drafting dictionary entries from alert text (A4), as offline proposals only | Alert history; owner corrections | Approval gate on every proposal |
| Unclassified alerts | M7 shows the gap | Suggested condition (A3), "not used by rules" | Approved dictionaries plus labelled alerts | Harness, Lara's truth, Owner |
| False positives | Pattern match; feedback-share threshold (§1) | Learned false-positive likelihood from many features | 10 or more approved false positives per class; negative controls | Harness; 0 CRITICAL marked; Owner |
| Correlation | Topology L1–L3, aliases, edge classes | Learned weights (C4), probabilistic linking (C5) | 200 or more confirmed situations per country (§2 feedback) | Replay diff; Lara's truth; Owner (SDN-6) |
| Probable root cause | F1–F7, why-not, C13 | Calibrated ranking next to the rules | Confirmed root causes (`root_cause` feedback) | Precision@1 not lower; Owner |
| Redundancy and impact state | §4 rules | Impact estimation from partial telemetry | Metrics and impact outcomes (not collected) | SDN-7; Owner |
| EOL and version risk | EOL status; offline incident share | Version-risk model | Months of feedback joined to assets | Harness; Owner |
| Recurrence and prediction | PI-1 watch; PI-2 Poisson | Seasonal and multivariate forecasting; precursor mining (P3) | 8–12 weeks of alerts; ordered confirmed situations | Brier score below baseline (Lara); Owner |
| Capacity (P2) | — | Trend-to-threshold forecasting | Metric series (not collected) | SDN-7 |
| Historical incident learning | Similar cases by key and condition (K1) | Embedding retrieval (A1) | Approved decision history (pseudonymised) | A1 beats K1; SDN-4 |
| Assistance | AS-0: selects existing statements | On-premise SLM Q&A and narratives over RAG (A2) | R-KB corpus plus report statements | D7; citation checks 100 %; Owner (SDN-3, SDN-9) |

**The line between the two columns.**
- Anything that decides, or must be explainable by recomputation, stays a
  rule. That covers grouping, recommendations, tiers, eligibility, triggers,
  customer impact, and the impact states.
- AI is proposed only where rules stop improving and labelled data exists.
  Even then it runs **next to** the rules, as INFERRED output.

## 6. Small items

- **`runs_on` and `hosted_on` (Abd's note).** The code is right: the
  `DEPENDENCY_TYPES` constant includes `runs_on`, added in W8-1. Both are
  physical edges. The document to correct is
  **application-dependency-model.md**. Its W8-1 note at the top (lines 22–23)
  already adds `runs_on`, but the `Dependency.type` table (line 55) and the
  JSON schema enum (line 149) were never updated. I will fix both lines when
  approved documents may be edited again. It is a text fix only.
- **Approvers for the asset files (Lara's Q4).** The infrastructure or CMDB
  owner submits, an application owner validates, and a third person approves.
  `last_verified` is mandatory (§3).

## 7. Questions for the Owner (in addition to architecture-gaps §8)

1. Approve the feedback structure (§2) as the future B-11 design, using the
   reserved ledger actions, with three people and only approved feedback used
   for learning? (Recommended: yes.)
2. Approve the five impact states (§4.3) as **display only** first, with any
   decision use deferred to a later decision? (Recommended: yes.)
3. Approve the GLOBAL lifecycle file with per-asset `support_override`
   (§3)? (Recommended: yes.)
4. Approve `EXTENDED_SUPPORT` as a fifth EOL status (Abd F-3)?
   (Recommended: yes.)

*Adam (Lead AI Architect), 2026-12-22. Assessment and design only. On approval
it becomes an ADR: an amendment to ADR-006, ADR-008 and ADR-011, plus one new
ADR for assets, lifecycles and redundancy. If it isn't in an ADR, it wasn't
decided.*
