# CMON Knowledge Base: architecture assessment and gaps (four domains)

Owner of this note: Adam (Lead AI Architect).
**Status: ASSESSMENT ONLY.** Nothing here is approved, scheduled or built. No
code or approved design document changes until the Owner has reviewed the
proposed solution. Branch head assessed: `ada3c74`. Line numbers are from
that head; if a line has moved, search for the name.

Abd defines the business fields in parallel (`business-fields.md`). The key
names proposed in §5 are the ones I recommend we both use.

---

## 1. Summary

| Domain | Exists today | Main gap | Size of gap |
|---|---|---|---|
| 1. Alert Dictionary | Per-application dictionaries hold **matching** data: conditions, condition class, cause hint, phrases | No **meaning** content: description, possible causes, recovery scenarios, false positives, recommended actions. No shared dictionary for infrastructure alerts that are not tied to one application. | Medium |
| 2. Application Dictionary | Catalogue applications and business services: criticality, customer-facing, owner, on-call, impact-evidence fields | Purpose, business functions, and a verified owner at application level | Small |
| 3. Application Architecture | Catalogue components and typed dependencies, traversal, cycles, shared infrastructure, impact paths, edge classes | Named flows, redundancy, explicit integrations | Medium |
| 4. Asset Inventory & EOL | **Nothing** | The whole domain: assets, technology versions, OS, middleware, databases, support lifecycle, EOL status | Large (new data) |

Domains 2 and 3 are **already one file**: the country catalogue. Domain 1 is
the dictionaries. Only domain 4 is new.

**Recommendation:** extend the existing reference-data family. Add optional
fields to the catalogue and dictionaries, plus one new per-country asset file
and one global lifecycle file. Everything goes through the same loader,
validation and three-person approval gate. Do **not** build a second
knowledge store.

---

## 2. Constraints every domain keeps (non-negotiable)

1. **Rules decide; knowledge explains** (ADR-001). No KB field changes
   grouping, Rules 1–4 or 1R, review tiers, classes, follow-up triggers, or
   F1–F7 points. A scoring use needs D18 and labelled evidence, decided
   separately.
2. **Customer impact stays UNKNOWN** unless a configured evidence field on an
   alert crosses its threshold (R9.9). None of these changes that: criticality,
   flows, redundancy, EOL or "supported services".
3. **Labels.** KB-derived text is INFERRED, or DERIVED when it is a pure
   lookup or computation such as an EOL status at `as_of`. Every line cites
   the file version.
4. **Determinism.** Every use is a lookup or a pure graph function of
   (alerts, reference versions, `as_of`). The clock is never read: EOL status
   is computed at `as_of`.
5. **Country separation** (ADR-013). One file per country. Every reference
   resolves inside that country, and a cross-country ID is a load error. The
   only global file (lifecycles) holds product facts with no country data,
   like `GLOBAL/policies.json`.
6. **Approval gate** (ADR-006, ADR-011). Only APPROVED files load, three
   distinct people approve each one, and each file is versioned and hashed,
   and listed in `reference_versions`. A version change is explained by the
   existing follow-up mechanism (sprint-plan §9.6.6, B′).
7. **Free text is untrusted.** Every free-text field gets a length limit and
   the personal-data check (`_Checker.no_personal_data`, `reference.py:175`).
   It is rendered as text, never as HTML.

---

## 3. Per domain: what exists, the gap, how the engine would use it

### 3.1 Alert Dictionary

**Exists**
- Files: `reference_data/<CC>/dictionaries/DICT-*.json` (`cmon.dictionary/1`),
  parsed by `parse_dictionary` (`reference.py:752`).
- A condition (`ConditionDef`, `vocabulary.py:139`) has `condition_id`,
  `name`, `condition_class`, `cause_hint` (cause, symptom or neutral, with a
  default by class), `match_tokens`, `codes` and `categories`. A dictionary
  also has synonyms, noise words and problem/recovery phrases.
- Scope: a component's vocabulary is BASE plus the dictionaries of **its
  applications**, merged at load, and a conflict fails at load
  (`merge_vocabulary`, `reference.py:854`; `ReferenceData.vocabulary_for` and
  `condition`, `:1301`, `:1304`).
- Consumers:
  - `classify` (`classify.py:82`) uses it for the condition and event type;
  - grouping uses `same_condition`;
  - F4 uses the cause hint (`correlation.py:519`);
  - condition-level policies come through `resolve_policy`
    (`reference.py:1319`, used at `lifecycle.py:296`);
  - M7 and M8 report unmatched conditions and missing dictionaries
    (`intelligence.py:1552`, `:1549`).
- Recovery behaviour lives in `policies.json`. It was deliberately moved out
  of dictionaries in v2.1, and the old dictionary blocks are linted and
  ignored (`_policy_block`, `reference.py:741`).

**Gap**
- **No meaning content.** There is no `description`, `possible_causes`,
  `recovery_scenarios`, `false_positives` or `recommended_actions`.
- **No shared infrastructure dictionary.** A storage-latency or OS-disk
  condition on a component used by several applications must be repeated in
  each application dictionary. The merge then fails if the copies differ. That
  duplication is exactly what the Owner asks us to avoid.
- **Overlap to resolve.** Backlog B-10, the "K1 knowledge base" of runbooks
  and known errors, plans recommended actions elsewhere. There should be one
  home.

**Engine use**

| Use | How | Never |
|---|---|---|
| Correlation | Unchanged (matching only) | — |
| Root cause | `possible_causes[].provider_role` (for example `storage_array`) adds an INFERRED **supporting** line when an affected provider of that role is in the situation: "Slow queries: a listed cause is storage latency; mb-stor-01 (storage_array) has an open problem (DICT-XA-MB v4)" | No points. F4 stays the only dictionary feature. |
| Impact | None | — |
| Recommendation | `recommended_actions` shown as INFERRED guidance under "Why this recommendation". `false_positives` shown as a conflicting-evidence note when its stated pattern matches by condition and attribute. | Never changes the CMON recommendation, a tier or a trigger |

### 3.2 Application Dictionary

**Exists**
- File: `catalogue.json` `applications[]` and `business_services[]`
  (`parse_catalogue`, `reference.py:545`).
- `Application` (`:252`) has `application_id`, `name`, `criticality`
  (TIER1–3), `customer_facing`, `owner_team`, `oncall_ref`, `dictionary_id` and
  `customer_impact_evidence_fields`.
- `BusinessService` (`:264`) has `service_id`, `name`, `application_ids` and
  `customer_facing`.
- Consumers:
  - affected applications and services (`_affected_applications`,
    `intelligence.py:1151`; `_application_details`, `:908`);
  - customer impact (`_customer_impact`, `:1205`;
    `impact_fields_for_group`, `acknowledgement.py:316`);
  - effective criticality and review-profile scope
    (`reference.py:1389`, `:1428`);
  - contacts (`_contacts`, `intelligence.py:1432`).
- Ownership verification exists, but only on **components**
  (`ownership_status`, `reference.py:308`).

**Gap**
- `purpose` and `business_functions[]` are missing.
- There is no application-level ownership verification (only component-level).
- `supported services` already exists as the service → application link.
  **No new field is needed**, only a reverse lookup.

**Engine use**
- Impact: the "may be affected" lines and the executive view can name the
  business functions. These are INFERRED and never change customer impact.
- Recommendation: unchanged. The contact stays the SD-5 rule (VERIFIED or NOT
  VERIFIED).

### 3.3 Application Architecture

**Exists**
- File: `catalogue.json` `components[]`, `dependencies[]` and `data_centers[]`.
- `Component` (`reference.py:272`) has role, category, data centre,
  applications, owner, `monitored_by` and optional ownership verification.
- `Dependency` (`:337`) is consumer → provider, with 10 types. A cycle made
  only of physical edges is rejected at load (`:545` onwards).
- Graph functions: `transitive_providers` and `transitive_dependants`, and
  `path` with a hop limit (`:420`, `:425`, `:444`), plus cycles and SCC.
- Consumers:
  - situation linking (`build_situations`, `correlation.py:233`, path at
    `:268`);
  - ranking F1, F2 and F7 (`_rank`, `:386`);
  - the shared-infrastructure flag (`_shared_infrastructure`, `:730`);
  - M2 and M10;
  - the dependency graph with layers, edge classes and impact paths
    (`_dependency_graph`, `intelligence.py:604`; `_impact_paths`, `:813`);
  - C2 aliases mapping tool names to components (`resolve_aliases`,
    `reference.py:1569`).
- "Shared components" are already modelled: a component with two or more
  applications.

**Gap**
- **Flows.** There is no named, ordered business flow (for example "login:
  app → gateway → auth → db"). Today impact paths are the shortest consumer
  chain, not the flow the business recognises.
- **Redundancy.** There is no way to say "db-01 and db-02 are an
  active/passive pair". The engine therefore treats every provider as a single
  point of failure.
- **Integrations.** These can be modelled today as an edge to a component of
  another application (`calls`, `publishes_to`, `consumes_from`). The gap is
  only a marker for *external* parties, meaning a component outside the bank's
  catalogue. Proposal: `role: "external"`. It is optional and needs no new
  structure.

**Engine use**

| Use | How | Never |
|---|---|---|
| Correlation | Unchanged. Flows and redundancy do not create or remove links. | — |
| Root cause | A redundancy member failing **while its peers have no problem evidence** gets an INFERRED conflicting note: "redundant peer db-02 reported no problem; impact through db-01 less likely" | No points until D18 |
| Impact | `flows[]` choose which impact path is shown, and name the flow. Redundancy adds an INFERRED note to the impact path. | Customer impact stays evidence-gated |
| Recommendation | None | — |

### 3.4 Asset Inventory & EOL

**Exists:** nothing. No file, field or consumer. The catalogue has `role` and
`category` but no technology, version, OS or lifecycle.

**Gap:** the whole domain.
- assets and their technology stack: OS, middleware, database, product
  version;
- vendor support dates;
- EOL status.

**Engine use** (context only in the first step)

| Use | How | Never |
|---|---|---|
| Correlation | None. Hosting stays in the catalogue (`hosted_on`, `runs_on`). The asset file holds no dependencies, so the two can't contradict each other. | — |
| Root cause | An INFERRED **supporting** note on a candidate: "mb-dbhost-01 runs an OS past end of support on 2026-06-30 (LC-… v2)". It is shown, not scored. | No F-points |
| Impact | None | — |
| Recommendation | An EOL line in "Missing information" or a context line ("vendor support unavailable"). Optional and only if the Owner chooses it: an EOL component as a **review signal** that could raise the tier. That would be a workflow rule change, so the Owner decides (Q3). | Never delays escalation |

**EOL status** is DERIVED at `as_of`:
- `SUPPORTED`;
- `NEARING_EOL`, within `eol_warning_days`, default 180;
- `EOL`;
- `UNKNOWN` when there is no lifecycle record. It is never guessed.

---

## 4. Recommended option (A): extend the existing reference-data family

| Domain | Home | Change |
|---|---|---|
| Alert Dictionary | `DICT-*.json` conditions | Optional `description`, `possible_causes[{text, provider_role?, condition_class?}]`, `recovery_scenarios[text]`, `false_positives[{text, attribute?, value?}]`, `recommended_actions[{text, runbook_ref?}]`. Plus an optional **country-shared dictionary** `DICT-<CC>-COMMON`, applied to every catalogued component before the application dictionaries, using the same merge and conflict rules. |
| Application Dictionary | `catalogue.json` `applications[]` | Optional `purpose`, `business_functions[]`, `ownership_verification` (same shape as on components) |
| Application Architecture | `catalogue.json` | Optional `flows[{flow_id, name, application_id, service_id?, path:[resource_id…]}]` (each step must be a catalogue edge), `redundancy_groups[{group_id, members:[resource_id], mode: active_active\|active_passive, min_healthy}]`, and the role value `external` |
| Asset Inventory & EOL | **New** `<CC>/assets.json` (`cmon.assets/1`) and **new** `GLOBAL/lifecycles.json` (`cmon.lifecycles/1`) | An asset is `{asset_id, resource_ids[], asset_type, stack[{layer: os\|middleware\|database\|runtime\|firmware, product, version, lifecycle_id}]}`. A lifecycle record is `{lifecycle_id, product, version, vendor, general_availability, end_of_support, end_of_life}`. Dates are ISO dates. |

**What is reused, not duplicated**
- One loader: `reference_from_documents` and `load_country_reference`
  (`reference.py:1438`, `:1600`).
- One validator: `_Checker`, including `approval` at `:181`.
- One approval gate: `_check_status`.
- One hash and version line: `canonical_hash` and `versions()`.
- The follow-up comparator's reference-change explanation.
- Cross-file checks go in the `ReferenceData` constructor, the same place
  that already checks that policies name real applications and conditions.

New code is limited to:
- two parsers (assets, lifecycles);
- the optional-field checks in the two existing parsers;
- small pure lookups: EOL status at `as_of`, redundancy peers, flow
  selection.

**Trade-offs**
- **For:**
  - each domain keeps its natural owner (application owners, alert owners,
    infrastructure);
  - small reviewable diffs, no new store, and no change to the approved
    pipeline;
  - additive, so existing files load unchanged.
- **Against:**
  - cross-file consistency is checked at load, not by one transaction, so a
    new asset file can fail because a component was renamed in the catalogue;
  - the catalogue grows (flows and redundancy) and keeps one approver set for
    both the application and the architecture content.

**Schema version.** The parsers reject unknown keys today (`_Checker.obj`).
Optional fields therefore need parser updates. I recommend keeping
`cmon.catalogue/1` and `cmon.dictionary/1` with optional fields, which is
ADR-014's additive rule, rather than bumping to `/2`.

## 5. Minimum cross-domain link model

All references point **towards the catalogue** and are validated at load,
within one country.

| Key | Defined in | Referenced by | Rule |
|---|---|---|---|
| `country` | each file | every ID (`APP-XA-…`, `BS-XA-…`, `DICT-XA-…`, `<CC>-…`) | Must match the directory. A cross-country ID fails at load. |
| `resource_id` | catalogue `components[]` | alerts (through C2 aliases), assets `resource_ids[]`, flows `path[]`, `redundancy_groups.members[]`, policies (through the application) | Must exist in the same country's catalogue |
| `application_id` | catalogue `applications[]` | components, services, review profiles, policies, flows | Exists today |
| `service_id` | catalogue `business_services[]` | flows (optional) | Exists today |
| `dictionary_id` + `condition_id` | dictionaries | application `dictionary_id`, condition policies, episodes and `alert_index` | Exists today. `DICT-<CC>-COMMON` needs no application link. |
| `asset_id` | `assets.json` | (reverse lookup from `resource_id`) | One asset may serve several components (a host), and a component may have at most one asset in step 1 |
| `lifecycle_id` | `GLOBAL/lifecycles.json` | asset `stack[].lifecycle_id` | Product facts only, no country data. A missing ID gives EOL `UNKNOWN` plus a lint warning, not a load failure, so stale lifecycle data never blocks the engine. |

## 6. Alternative (B): one unified knowledge-base file or store per country

- **Shape:** a single `kb.json`, or a small embedded graph store, that holds
  all four domains, with one version and one approval.
- **For:**
  - atomic consistency;
  - one place to look;
  - simpler cross-references.
- **Against:**
  - one approver set for very different content (alert meaning, business
    functions, CMDB assets), which becomes a bottleneck;
  - large diffs and re-approval of everything for one EOL date;
  - it duplicates the existing loader and gate, or forces a migration of the
    approved catalogue and dictionaries, against "preserve approved
    functionality".
- **Not recommended** at this stage. It could become a read-only *view* over
  option A later, if the UI needs one, built from the same files.

(A live CMDB connection is not an alternative here. It would break "no
network" in the core, and it is not approved. Real asset data, if allowed, is
an **offline, approved export** in the same file format, D20.)

## 7. Known limits

- The quality of the knowledge base is the owners' upkeep. CMON can validate
  structure and references, not whether a "possible cause" is true. Stale
  entries are why every line cites its version.
- EOL is weak evidence for a *specific* incident. That is why it is context,
  not score.
- Redundancy needs `min_healthy` to be meaningful. Without peer liveness
  (heartbeats or alerts) it reads UNKNOWN, never "covered".
- Flows partly overlap dependencies. That is why each flow step must be an
  existing edge.
- `false_positives` matching is limited to condition plus an exact attribute
  value. Anything fuzzier would be an opaque rule.
- Synthetic data only. Planted ground truth is needed for Lara's accuracy
  tests, including EOL dates relative to the scenario's `as_of`.

## 8. Open questions for the Owner

1. **Ownership and approval per domain.** Do alert owners, application owners,
   architects and the infrastructure (CMDB) team each approve their own
   files? Recommended: yes, with the three-person rule per file.
2. **Recommended actions.** May the Alert Dictionary's recommended actions be
   shown to analysts as INFERRED guidance next to the CMON recommendation?
   Should B-10 (runbooks) merge into the Alert Dictionary as `runbook_ref` so
   there is one home? Recommended: yes to both.
3. **EOL in the review.** Is EOL context only, or may an EOL component raise
   the review tier? Recommended: context only first. A tier change alters the
   approved workflow.
4. **Shared infrastructure dictionary.** Approve a country-level
   `DICT-<CC>-COMMON` for alerts that belong to no single application?
   Recommended: yes. It removes duplication.
5. **Asset data source.** Synthetic now. For a pilot: an offline approved CMDB
   export (D20), never a live link. Confirm.
6. **Redundancy wording.** May redundancy add an INFERRED "impact less likely"
   note to impact paths, while customer impact stays evidence-gated?
   Recommended: yes.

*Adam (Lead AI Architect), 2026-12-22. Assessment only. On approval, the
decision becomes an ADR (an amendment to ADR-006 and ADR-011, plus one new ADR
for assets and lifecycles). If it isn't in an ADR, it wasn't decided.*
