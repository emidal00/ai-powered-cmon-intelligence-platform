# CMON Knowledge Base: code reuse assessment (engine side)

Assessment only. No code has been changed for this. Written by Tala (Dev-2) for Zain's consolidated
assessment. All line references are at commit `4abb426`. Paths are under `src/cmon/` unless they
start with `tests/`. Sizes: XS under half a day, S 1–2 days, M 3–5 days, L more than a week.

## 1. Summary

**What already exists.** The engine has a knowledge base already: per-country reference data
that is versioned and approved.

- `reference.py` loads it. Each file is checked against a schema, must be APPROVED, and its
  content hash appears in the report's versions line.
- It covers the catalogue (applications, business services, components and dependencies),
  dictionaries (conditions), sources, policies, review profiles and aliases.
- The catalogue and dictionaries already drive correlation, probable root cause, impact and
  recommendations.

**How the four domains map today:**

| Domain | Today | Main gap | Size |
|---|---|---|---|
| 1 Alert Dictionary | Dictionary conditions: match, class, cause hint, codes, categories. Recovery behaviour sits in the policies. | Text fields for meaning, possible causes, recovery scenario, false positives and recommended actions | S |
| 2 Application Dictionary | Catalogue applications and business services: criticality, customer-facing, owner, on-call, impact fields | Purpose and business functions; ownership verification for applications | S |
| 3 Application Architecture | Catalogue dependencies (10 types, edge classes), paths, cycles, shared infrastructure, dependency graph, impact paths | Redundancy, named business flows, external integrations | M (redundancy), S (flows), XS–S (integrations) |
| 4 Asset Inventory & EOL | Nothing beyond the component's category, role and data centre | All of it: asset records, versions, OS, middleware and database products, support and EOL dates | M |

**Recommendation: extend, don't duplicate.** Use the one loader, the one catalogue graph and
the one dictionary format. Each addition should be either:

- an optional field in an existing file, or
- an optional new file loaded exactly the way `aliases.json` is (C2): validated against this
  country's catalogue, adding a versions line only when the file is present.

Done this way, every existing report stays byte-identical until a country supplies the new data.

## 2. Shared foundations (reuse as is)

| Capability | Where | Reuse for the KB |
|---|---|---|
| Schema checker: types, enums, field paths in errors | `reference.py:110` `_Checker` | Validating every new field and file |
| Approval gate: only APPROVED files load (DRAFT only with `allow_draft`) | `reference.py:206` `_check_status`; approval block `reference.py:181` | Same gate for all four domains |
| No personal data in reference text | `reference.py:175` `no_personal_data` | Free-text KB fields (causes, actions, purpose) |
| Content hash and version | `reference.py:95` `canonical_hash`, `reference.py:101` `short_hash` | Versions line and ledger provenance |
| Versions line | `reference.py:1404` `ReferenceData.versions` | One line per new file, only when present |
| Country loader | `reference.py:1600` `load_country_reference` (path overrides used by variants) | The **only** place a new KB file is loaded |
| Optional-file pattern | `reference.py:1507` `AliasTable`, `reference.py:1522` `parse_aliases` | Template for a new `assets.json` |
| Context object | `reference.py:1237` `ReferenceData` | Holds the new tables; lookups such as `condition()` at `reference.py:1304` |
| Statement labels and refs | `labels.py` (`Label`, `Statement`) | Every KB-derived line must carry a label and refs |
| Test builders | `tests/refkit.py:17` `app`, `:24` `comp`, `:32` `catalogue`, `:39` `dictionary`, `:47` `cond` | Extend with optional KB keys |
| Synthetic generator | `synthetic.py:83` `generate_dataset`, `synthetic.py:202` `generate_planted_history` | Seeded synthetic KB fixtures |

## 3. Domain 1: Alert Dictionary

**Reuse as is**

| What | Where |
|---|---|
| Dictionary schema `cmon.dictionary/1`: synonyms, noise words, problem and recovery phrases, conditions | `reference.py:752` `parse_dictionary`; `reference.py:706` `Dictionary` |
| `ConditionDef` (condition_id, name, condition_class, cause_hint, match_tokens, codes, categories, source_ref) | `vocabulary.py:139` |
| Condition matching: phrases, tokens, `condition_code` attribute | `vocabulary.py:197` `match_condition`; `classify.py:82` `classify` *(Omar's module)*; `similarity.py:57` `condition_tokens`, `similarity.py:100` `match_phrases` |
| Cause hint feeds candidate ranking as F4 (INFERRED) | `correlation.py:518`–`532`; classes and default hints at `reference.py:60`–`68` |
| Recovery behaviour per condition: quiet period, confirmation, `mandatory_call` | `reference.py:977` `Policy` (`level` = condition); `reference.py:1319` `resolve_policy`; used by `lifecycle.py:296` |
| Recovery checks K0–K6 | `recovery_checks.py:294` `evaluate` |

**Needs extension (S)**
- Add optional text fields to each dictionary condition: `meaning`, `possible_causes[]`,
  `recovery_scenario`, `false_positive_notes`, `recommended_actions[]`. Each must pass the
  no-personal-data check.
- Show them on the situation as DERIVED reference text with the dictionary ref, for example
  "DICT-XA-MB v2: possible causes …".
- They never change a score, tier or recommendation. Recommended actions are advice for the
  operator; the recommendation itself stays with the existing rules in `briefing.py`, which is
  Omar's module.

**Missing**
- Confirmed false-positive statistics. These need approved feedback (R5.1, deferred), and
  `metrics.py:31` already reports them as not available.
- Under sponsor decision 10, false-positive context **never suppresses** an alert
  (architecture.md:248).

**Duplication risks**
- **A separate "alert dictionary" file.** This would duplicate the conditions and their
  matching. Keep one dictionary per application and add the fields to its conditions.
- **Per-condition `recovery_policy` blocks in dictionaries.** These are accepted for schema
  compatibility and then ignored (`reference.py:742`, `reference.py:828`). Do not revive them as
  a second policy source. Recovery *behaviour* stays in `policies.json`; the dictionary carries
  only the recovery *description*.

## 4. Domain 2: Application Dictionary

**Reuse as is**

| What | Where |
|---|---|
| `Application` (criticality, customer_facing, owner_team, oncall_ref, dictionary_id, customer-impact evidence fields) | `reference.py:252`; parsing at `reference.py:576` |
| `BusinessService` (application_ids, customer_facing) | `reference.py:264` |
| Component-to-application mapping and criticality | `reference.py:405` `applications_of`, `reference.py:411` `criticality_of`, `reference.py:1389` `effective_criticality` (max over dependants) |
| Customer impact only from named evidence fields with a threshold | `reference.py:219` `ImpactField`; `intelligence.py:1205` `_customer_impact` |
| Ownership status (SD-5: VERIFIED / NOT VERIFIED / UNKNOWN) and contacts | `reference.py:308` `ownership_status`; `intelligence.py:872` `_ownership_dict`, `intelligence.py:892` `_contact_records` |
| Affected applications with detail | `intelligence.py:1151` `_affected_applications`, `intelligence.py:908` `_application_details` |
| Applications and services on the dependency graph | `intelligence.py:604` `_dependency_graph` (G8 service nodes) |

**Needs extension (S)**
- Add optional `purpose` and `business_functions[]` to each application, and `description` to
  each business service.
- Add `ownership_verification` to applications, reusing the component record at
  `reference.py:286` and `ownership_status`.
- Show these in the application details and the graph nodes as DERIVED lines with the
  catalogue ref.

**Missing:** nothing structural.

**Duplication risk: a second application list** (an "application dictionary" file separate from
the catalogue). It would split criticality and ownership into two sources of truth. The
catalogue *is* the application dictionary; extend it.

## 5. Domain 3: Application Architecture

**Reuse as is**

| What | Where |
|---|---|
| Dependencies: 10 types, physical types, edge classes (C1, labels only) | `reference.py:50`–`58`; `reference.py:337` `Dependency` |
| Graph queries: providers, dependants, transitive closure, shortest path within N hops, cycles (SCC) | `reference.py:414`–`480` (`path` at `:444`, `scc` at `:480`) |
| Topology correlation within `max_hops` (default 2) | `correlation.py:50`; `correlation.py:233` `build_situations` (path checks at `:268`–`269`) |
| Candidate ranking F1–F7 (deepest component, explains others, earliest, hint, two sources, severity, dependant earlier) | `correlation.py:386` `_rank`, `correlation.py:489` `_features`; names at `correlation.py:109` |
| Shared components | `correlation.py:730` `_shared_infrastructure` |
| Propagation notes | `correlation.py:592` `_propagation_notes` |
| Dependency graph (G1–G10: layers, status reasons, impact paths, node cap) | `intelligence.py:604`, `:729` `_status_reason`, `:813` `_impact_paths` |
| Cross-tool resource names (C2 aliases) | `reference.py:1557` `resolve_resource`, `reference.py:1569` `resolve_aliases` |

**Needs extension**

| Item | What | Size |
|---|---|---|
| Redundancy | Optional `redundancy_groups` in the catalogue, e.g. `{id, members[], min_healthy}`. Impact paths and propagation notes would then say "one of N redundant members". | **M** |
| Named business flows | Optional `flows[]`: an ordered list of components per business service, validated so that each step is an existing dependency path. Used only to label impact paths ("Login flow"). | S |
| External integrations | `role: "external"` (or `other`) components that carry the existing `calls` edges. No new model. | XS–S |

- **Redundancy needs an ADR and the harness gate.** Changing propagation or scoring changes
  ranking (roadmap §1).
- **Flows** are not a second graph: no new edges are created.

**Duplication risks**
- **A second dependency model** (for example "architecture" files with their own nodes and
  edges, or a graph library). Everything must stay as catalogue `dependencies`.
  `application-dependency-model.md` already designs exactly this model, so architecture should
  extend that document.
- **Flows stored as their own edges.** They would drift from `dependencies`; they must
  reference existing edges.

## 6. Domain 4: Asset Inventory & EOL

**Reuse as is**
- `Component` (`reference.py:272`): category, role and data centre only. It has no product,
  version, OS or lifecycle fields. No other code in `src/cmon` holds asset or EOL data.
- Patterns to copy:
  - the optional-file loader (aliases, `reference.py:1522`);
  - date-against-`as_of` evaluation, like SD-5 ownership age (`reference.py:304`–`308`);
  - DERIVED context lines on graph nodes (`intelligence.py:729`).

**Missing (M)**
- **File:** an optional `<COUNTRY>/assets.json` (schema `cmon.assets/1`, APPROVED), with one
  record per catalogue `resource_id`: `asset_type`, `product`, `version`, `os`, `os_version`,
  `vendor_support_end`, `eol_date`, `source`, `as_of`.
  - Validation: the resource is in this country's catalogue (country separation); dates are
    ISO; no personal data.
- **EOL status is computed, not stored.** It is worked out from `eol_date` and
  `vendor_support_end` against `as_of`: SUPPORTED, SUPPORT ENDING (within N days), END OF LIFE,
  or UNKNOWN when the record or date is missing. This mirrors ownership age and avoids stale
  stored values.
- **Engine use:**
  - first step: a DERIVED context line on candidates and graph nodes, for example "mb-db-01:
    product version past EOL since 2025-06-30 (XA-ASSET-1)";
  - it may appear in "what would change it", but changes no score or recommendation.
- **Later, only by decision:**
  - EOL as an SD-3 K5 residual-risk input;
  - EOL as a correlation feature (ADR plus the harness gate).

**Why a separate file and not catalogue fields.** Asset data has a different owner and refresh
cycle (it usually comes from a CMDB export). A separate approved file keeps catalogue approvals
stable. It is keyed only by `resource_id`, so it creates no second component list.

**Duplication risks**
- **A second component list.** Asset records must reference catalogue IDs, and the loader
  rejects anything else, as `parse_aliases` does.
- **A second ownership source.** If an asset record has an owner, the catalogue stays the SD-5
  source and any difference is shown as a conflict line.

## 7. How the domains connect in the engine

All four domains join on keys that already exist, scoped to one country:
- `condition_id` links a condition to its policies (domain 1);
- `application_id` and `service_id` link applications and services (domain 2);
- `resource_id` links components, dependencies, aliases and assets (domains 3 and 4).

No new join service is needed. `ReferenceData` holds all the tables, and `_assess`
(`intelligence.py:431`) already receives the reference context for each situation.

New output must be additive keys only (ADR-014), in `report_to_dict` (`intelligence.py:1845`)
and `situations_view` (`intelligence.py:1887`).

## 8. Tests that protect existing behaviour

| Protection | Test |
|---|---|
| Demo groups (3, 1, 1) and summary "1 call administrator, 2 monitor, 0 no action" | `tests/test_demo.py:8` `test_demo_produces_three_groups_with_counts_3_1_1` |
| Reference files frozen by hash | `tests/test_reference.py:51` (FROZEN, `tests/reference_hashes.json`) |
| No scenario literal in src (R8.6) | `tests/test_mobile_demo.py:154` |
| Determinism (20 shuffles, byte-identical text and dict) | `tests/test_intelligence.py:437` |
| Additive keys leave the rest byte-identical | `tests/test_intelligence.py:1275` (A-19 pattern) |
| No new versions line without the optional file | `tests/test_mobile_demo.py:591` (C2 A-1 pattern) |
| A catalogue variant keeps the ranking | `tests/test_mobile_demo.py:523` (V-OWNER pattern) |
| Rename, shift and swap invariance | `tests/test_mobile_demo.py:283`, `:328`, `:346` |
| Ranking gate: precision@1 does not fall, link precision does not drop | `tests/eval/harness.py` with `tests/eval/baseline.json`; `tests/test_eval_harness.py:92` |
| Forecast hidden from the analyst view | `tests/test_intelligence.py:1360` |

**For each domain, add:**
- a load test with and without the new file or field (byte-identical without);
- a failing-validation test naming the file and field (other country, unknown ID, not
  APPROVED, personal data);
- a variant in `scenarios/mobile_banking/variants/` that changes only the KB data and changes
  only the expected line ("change the facts").

## 9. Size summary (engine only)

| Item | Size |
|---|---|
| D1 condition text fields and display | S |
| D2 application purpose, functions, verification | S |
| D3 integrations (role only) | XS–S |
| D3 named flows | S |
| D3 redundancy groups (ADR plus harness gate) | M |
| D4 `assets.json` loader, EOL status, context lines | M |
| Synthetic KB fixtures, variants, refkit builders | S |

All items fit the existing loader and add nothing new to the engine. None needs an LLM, a
network call or a new dependency.

## 10. Workflow, portal and ledger (Omar)

Assessment only; no code changed. Written by Omar (Dev-1). Line references are at `4abb426`, the
same commit as sections 1–9. Between ada3c74 and 4abb426 only `intelligence.py` changed, so the workflow, ledger, follow-up, server and `index.html` lines are the same at both.
Paths are under `src/cmon/`. Sizes follow section 1. This section adds only what the workflow,
ledger and portal side needs; the engine and loader points are in sections 2–7 and are not
repeated here.

**Principle: the workflow does not read reference files.** It stores and shows what the engine
already put into `SituationAssessment` and `situations_view`. When Tala adds a KB field as a
DERIVED statement or a snapshot key (sections 3–6), most of it reaches the record and the portal
with no workflow change. The workflow needs code only where a KB fact must be **kept as
approval-time evidence** (ledger), **compared after approval** (follow-up), or **shown on the
decision record** (portal and its JavaScript mirror).

### What already carries KB-derived facts

| Fact | Where it is recorded or shown |
|---|---|
| Reference versions (file IDs with content hashes) | Added to every situation snapshot in the ledger: `workflow.py:1225`–`1235` `_snap`, and `:1353` for rebuilt baselines. Shown as a Situations view header: `web/index.html:186`. |
| Reference change since approval (follow-up) | `followup.py:416` `reference_changes`, `:426` `reference_note`; used at `workflow.py:1382`; B′ re-assessment at `workflow.py:1338` `_reassessed` |
| Criticality (catalogue) | `effective_criticality` in the snapshot (`workflow.py:1933`–`1945` `_snapshot`); follow-up T6 and D rows at `followup.py:236` and `:318` |
| Customer impact (named evidence fields from the catalogue) | `workflow.py:744` `customer_impact`; briefing line at `workflow.py:1897`; mirror `web/index.html:585` `customerImpact`; record view at `web/index.html:1058` |
| Mandatory call (policy per condition) | `workflow.py:1441` `escalation_banner` (reads `mandatory_call` from the snapshot at `:1450`) |
| Situation statements (ownership, contacts, impact paths, causes, recovery checks K0–K6) | Shown read-only as Dev-2's headings and statements with refs: `web/server.py:117` `situations_boot`, rendered at `web/index.html:187`–`195`. The workflow stores the whole assessment snapshot (`intelligence.py:1762` `assessment_snapshot`) in `system_recommended` and `candidates_snapshot`. |
| Snapshot for the browser preview | `workflow.py:1740`–`1747` `to_state` puts each situation's `snapshot` in the state; the mirror copies it as is (`web/index.html:498` `situationSnapshot`). The mirror never recomputes KB facts. |

Contacts, ownership status and impact paths are therefore already visible on the Situations
view, and frozen in the ledger at approval, but **not on the decision record** (incident view and
operator briefing). The record shows only customer impact, criticality-derived tier and the
escalation banner.

### What would need extending

| Item | Workflow / ledger / portal change | Mirror cost | Size |
|---|---|---|---|
| D1 condition text (meaning, causes, actions) on the Situations view | None if Tala emits DERIVED statements; they render through the existing heading loop | None | XS (check only) |
| D1–D4 text on the **decision record** | One "Reference context" panel in `viewIncident` (`web/index.html:1020`) and one block in `render_incident_briefing` (`workflow.py:1819`), reading the stored snapshot statements, not the reference files | Low: the mirror reads the same snapshot; one render function shared by both modes | S |
| D4 asset/EOL panel | Same panel as above; EOL status arrives already computed in the snapshot (section 6). No date arithmetic in the workflow or mirror. | Low (render only) | S |
| Versions of new files in the ledger | None: `_snap` copies `report.reference_versions`, so an `assets.json` versions line is frozen automatically | None | XS |
| Follow-up on KB change (for example EOL newly reached, owner changed) | The reference-change note already fires on any new file version (`workflow.py:1382`). A **material** EOL or redundancy trigger would be a new comparator row in `followup.py` plus a `direction`, which is an SD-8 materiality decision (configurable per application) | Medium: every comparator row is mirrored and checked by `tests/e2e/mirror_parity.js` | M, only by decision |
| Redundancy in impact or tier (D3) | No workflow change; tier and recommendation arrive from the engine. Ledger and mirror pick it up through the snapshot | None | — (engine M) |
| `/api/situations` (§9.10 R16) carrying the KB statements | Already planned; return Dev-2's statements unchanged | Not mirrored (server route) | inside R16 |

### Duplication risks

- **The workflow or mirror reading reference files or recomputing EOL, ownership age or impact.**
  This would give two answers for one fact and break mirror parity. The workflow and portal show
  what the snapshot says; computation stays in `reference.py` and `intelligence.py`.
- **A second copy of KB facts in ledger payloads** (for example an `asset_snapshot` action). The
  assessment snapshot already freezes them with their versions. No new ledger action is needed
  (`ledger.py:42` `ACTIONS` stays closed).
- **A separate KB screen in the portal.** It would duplicate the Situations view. Add a panel to
  the existing record and situation cards. Nour's redesign should place it; no new route is
  needed before that.
- **Contacts on the record copied from the catalogue** instead of from the snapshot. That would
  show today's contact on a record approved last week. Show the approval-time value, and the
  current value only through the follow-up reference note.

### Summary for this side

Showing the four domains on the decision record is **S** (one panel in the server briefing and
one shared render in `index.html`). Freezing their versions in the ledger is already done. Only
new follow-up triggers on KB changes are **M**, and they need an SD-8 materiality decision
first. None needs a new dependency, a network call or a new ledger action.
