# CMON Knowledge Base: business fields and relationships (assessment)

| | |
|---|---|
| Author | Abd (Business Analyst), `requirements-analyst` agent |
| Date | 2026-12-22, branch head ada3c74 |
| Status | **ASSESSMENT ONLY.** No code and no implementation until the Owner has reviewed the proposed solution. Nothing here changes an approved requirement. |
| Started from | `src/cmon/reference_data/XA/catalogue.json`, `XA/dictionaries/DICT-XA-MB.json`, `XA/sources.json`, `XA/policies.json`; [../application-dictionary-schema.md](../application-dictionary-schema.md); [../application-dependency-model.md](../application-dependency-model.md); requirements R4, R7, R8, R9, R15 |
| Aligned with | [architecture-gaps.md](architecture-gaps.md) (Adam): his key names (§5) and file split (§4, option A). Where a business need does not fit his model, section 5 says so explicitly. |
| Data | Synthetic only. Every host, product, team and ID is invented and is not part of the demonstration scenario. |

**Status per field:** EXISTS = in the reference data and used today; EXTEND
= an existing object gains an optional field; NEW = a new file or object.
**Use:** DECISION = already feeds a rule (grouping, correlation, ranking,
tier, recommendation, recovery); DISPLAY = shown to the operator as labelled
reference information, with no effect on any decision.

**Principles.**
1. **Preserve what is approved.** Every new field is optional. Today's files
   load unchanged, and with no new fields every output is byte-identical
   (R7.7).
2. **One home per fact, using Adam's split.** Alert Dictionary = the existing
   `DICT-*.json` files plus one country-shared `DICT-<CC>-COMMON`.
   Application Dictionary and Application Architecture = the existing
   `catalogue.json`. Asset Inventory = new `<CC>/assets.json`. Product
   lifecycle = new `GLOBAL/lifecycles.json`. No second knowledge store.
3. **Rules decide; knowledge explains** (ADR-001). Every NEW field is DISPLAY.
   Using one in a decision (for example EOL raising a tier) is a separate
   Owner decision (Adam's Q3).
4. **Labels** use the existing set (R3.6, D-3). A lookup or computation on
   approved reference data, such as an EOL status at `as_of`, is **DERIVED**
   ("Calculated by rule") and cites the file version. A possible cause, a
   may-be-affected function or a redundancy note is **INFERRED** ("Inferred,
   not confirmed"). Reference data is **never** OBSERVED; that label is
   reserved for alert and heartbeat fields. Customer impact stays UNKNOWN
   unless a configured impact field crosses its threshold (R9.9).
5. **Governance.** Every file is per country (except lifecycles), APPROVED by
   three different people (R7.2), versioned and hashed in every report
   (R7.9). Free text is length-limited and checked for personal data.

---

## 1. Alert Dictionary (`DICT-*.json` conditions, plus `DICT-<CC>-COMMON`)

Question it answers at 3 a.m.: "What does this alert mean, what usually
causes it, will it clear by itself, is it a known false alarm, and what do I
check first?" Maintained by the alert or application owner team; validated by
the technical owner; approved by the knowledge owner (D8, D13). Reviewed at
least quarterly.

| Field (on a condition) | Status | Meaning | Req. | Example (synthetic) | Operator question | Use |
|---|---|---|---|---|---|---|
| `dictionary_id` + `condition_id`, `name`, `condition_class` | EXISTS | Canonical condition | Req. | `DICT-XA-COMMON` / `db_conn_pool_exhausted`, `resource_exhaustion` | Which problem is this? | DECISION (grouping, tier "one condition") |
| `match_tokens`, `codes`, `categories` | EXISTS | How alert titles and codes map to it | Req. / opt. | `[["connection","pool"]]`, `["database"]` | — | DECISION |
| `cause_hint` | EXISTS | Cause, symptom or neutral | Opt. | `cause` | Is this usually a cause? | DECISION (F4) |
| Recovery behaviour | EXISTS, in `policies.json` (not the dictionary) | Quiet period, confirmation | Opt. | `POL-XA-KBPAY`, 15 min | When does recovery count? | DECISION (R1.17, R1.19) |
| `description` | EXTEND | Plain one-sentence meaning | Opt. | "The database refused new connections because all pooled connections are in use." | What does this mean? | DISPLAY |
| `possible_causes[]` = `{text, provider_role?, condition_class?}` | EXTEND | Known causes, and where evidence for each would appear | Opt. | `{"Storage latency on the provider", storage_array, latency}` | What usually causes it, and where do I look? | DISPLAY (INFERRED supporting line when a matching provider has an open problem) |
| `recovery_scenarios[]` (text) | EXTEND | Whether and how it usually clears | Opt. | "Usually does not clear by itself; restart of the pool or the application needed." | Will it clear by itself? | DISPLAY |
| `false_positives[]` = `{text, attribute?, value?}` | EXTEND | Approved known false-alarm patterns | Opt. | `{"Raised by the synthetic load-test agent", attribute: "origin", value: "loadtest"}` | Is this a known false alarm? | DISPLAY as a conflicting-evidence note only; never suppresses, merges or lowers anything (sponsor decision 10) |
| `recommended_actions[]` = `{text, runbook_ref?}` | EXTEND | First checks | Opt. | `{"Check active sessions and blocking queries", "RB-XA-DB-07"}` | What do I check first? | DISPLAY (INFERRED guidance under "Why this recommendation"); runbooks get one home via `runbook_ref` (Adam's Q2, B-10) |

`DICT-<CC>-COMMON` holds infrastructure conditions that belong to no single
application (storage latency, OS disk, network interface). It is applied
before the application dictionaries, with the same conflict rules. That
removes today's need to repeat them in each application dictionary.

## 2. Application Dictionary (`catalogue.json` `applications[]`, `business_services[]`)

Question it answers: "Which application is this, what is it for, which
business functions and services depend on it, how critical is it, and who
owns it?" Maintained by the application owner; reviewed yearly, and the
ownership verification every 180 days (R15).

| Field | Status | Meaning | Req. | Example (synthetic) | Operator question | Use |
|---|---|---|---|---|---|---|
| `application_id`, `name`, `criticality`, `customer_facing` | EXISTS | Identity and criticality | Req. | `APP-XA-KBPAY`, "Test Payments Hub", `TIER1`, `true` | How critical is it? | DECISION (tiers, effective criticality, SD-3 K1) |
| `owner_team`, `oncall_ref` | EXISTS | Support team, synthetic on-call reference | Req. | "XA Test Payments Team", `oncall-xa-kbpay` | Whom do I call? | DECISION (suggested contact, R9.3) |
| `dictionary_id` | EXISTS | Its Alert Dictionary | Opt. | `DICT-XA-KBPAY` | — | DECISION |
| `customer_impact_evidence_fields[]` | EXISTS | The only basis for OBSERVED customer impact | Opt. | `txn_failure_rate`, `gt` 5 | Are customers affected? | DECISION (R9.9) |
| `purpose` | EXTEND | What the application does | Opt. | "Initiates and settles customer payments (synthetic)." | What is it for? | DISPLAY |
| `business_functions[]` | EXTEND | Business functions it supports | Opt. | `["Card payment authorisation", "Bill payment"]` | Which business functions may be hit? | DISPLAY (INFERRED "may be affected") |
| `ownership_verification` | EXTEND (exists on components) | Who verified the owner, and when | Opt. | `{source: "service catalogue review", verified_on: 2026-02-15, verified_by_role: "app owner"}` | Is the owner confirmed? | DISPLAY (VERIFIED / NOT VERIFIED, SD-5) |
| `business_services[]`: `service_id`, `name`, `application_ids`, `customer_facing` | EXISTS | Supported services | Opt. | `BS-XA-KBPAY`, "Payments for customers (synthetic)" | Which services does it support? | DISPLAY (reverse lookup; no new field) |

The application's components are not a new field: they come from
`components[].application_ids` (EXISTS).

## 3. Application Architecture (`catalogue.json` `components[]`, `dependencies[]`, `data_centers[]`)

Question it answers: "What does this component sit on and serve, which
business flow is it part of, is there a redundant peer, and how far can the
impact spread?" Maintained by the architecture team (CMDB export later,
D20) and validated by the owners. Updated on every change.

| Field | Status | Meaning | Req. | Example (synthetic) | Operator question | Use |
|---|---|---|---|---|---|---|
| `components[]`: `resource_id`, `category`, `role`, `data_center`, `application_ids`, `owner_team`, `oncall_ref`, `monitored_by` | EXISTS | Logical component and who monitors it | Req. | `xa-kb-db01`, database, `database`, `XA-DC1` | What is this resource? | DECISION (mapping, M1, M2, R8) |
| `dependencies[]`: `from`, `to`, `type` | EXISTS | Directed consumer → provider edge (10 types) | Req. | `xa-kb-app01` `stores_in` `xa-kb-db01` | What does it depend on? | DECISION (correlation L3, F1, F2, F7) |
| `flows[]` = `{flow_id, name, application_id, service_id?, path[resource_id…]}` | EXTEND | Named business flow; each step must be an existing edge | Opt. | `{FL-XA-PAYINIT, "Payment initiation", APP-XA-KBPAY, BS-XA-KBPAY, [xa-kb-gw01, xa-kb-app01, xa-kb-db01, xa-kb-stor01]}` | Which business transaction runs through here? | DISPLAY (chooses and names the impact path shown) |
| `redundancy_groups[]` = `{group_id, members[resource_id], mode, min_healthy}` | EXTEND | Peers that can take over | Opt. | `{RG-XA-KBAPP, [xa-kb-app01, xa-kb-app02], active_active, 1}` | Is there a working peer? | DISPLAY (INFERRED note; UNKNOWN without peer liveness) |
| `role: "external"` | EXTEND (new role value) | A party outside the bank's catalogue (integration) | Opt. | `xa-kb-cardnet`, "Test Card Network (synthetic)" | Is the fault outside the bank? | DISPLAY |
| Shared component, impact propagation | EXISTS (derived) | A component with 2 or more applications; the dependency graph | — | — | Who else is hit? | DECISION and DISPLAY today; no new field |

## 4. Asset Inventory & EOL (new `<CC>/assets.json`, new `GLOBAL/lifecycles.json`)

Question it answers: "What asset is behind this component, what software
versions run on it, and is any of it out of vendor support?" Inventory
maintained by the infrastructure (CMDB) team, refreshed daily from an offline
approved export (D20). Lifecycle records maintained by the platform
architecture team from vendor notices, monthly.

| Field | Status | Meaning | Req. | Example (synthetic) | Operator question | Use |
|---|---|---|---|---|---|---|
| `asset_id` | NEW | Stable asset key, per country | Req. | `XA-AS-0042` | — | Key |
| `resource_ids[]` | NEW | Catalogue components this asset serves (reverse lookup from `resource_id`) | Req. (≥ 1) | `[xa-kb-dbhost01, xa-kb-db01]` | Which asset is behind this alert? | DISPLAY |
| `asset_type` | NEW | server, virtual_machine, storage_array, network_device, database_instance, middleware_instance | Req. | `server` | What kind of asset? | DISPLAY |
| `stack[]` = `{layer, product, version, lifecycle_id}` | NEW | OS, middleware, database, runtime, firmware | Opt. | `{os, "SynthOS", "7.2", LC-SYNTHOS-7.2}`; `{database, "SynthDB", "12.1", LC-SYNTHDB-12.1}` | Which versions run here? | DISPLAY |
| Lifecycle `{lifecycle_id, product, version, vendor, general_availability, end_of_support, end_of_life}` | NEW (global) | Vendor support dates (ISO dates) | Req. per record | `LC-SYNTHOS-7.2`: end_of_support 2026-01-31, end_of_life 2026-01-31; `LC-SYNTHDB-12.1`: end_of_support 2025-12-31, end_of_life 2027-06-30 | When does support end? | DISPLAY |
| EOL status (computed at `as_of`, never stored) | NEW (derived) | SUPPORTED, NEARING_EOL, EOL, UNKNOWN (Adam); see 5.4 | — | `EOL` | Is it supported? | DISPLAY (DERIVED, cites lifecycle version) |

Hosting stays in the catalogue (`runs_on`, `hosted_on`). The asset file
holds no dependencies, so the two cannot contradict each other.

---

## 5. Relationships, and where the model does not fit

### 5.1 Cardinalities (every link resolves within one country)

| From | To | Cardinality | Key |
|---|---|---|---|
| Alert | Component | n : 0..1 (directly, or through C2 aliases) | `resource_id` |
| Alert | Condition | n : 0..1 (UNCLASSIFIED or `unknown` otherwise) | `dictionary_id` + `condition_id` |
| Condition | Possible cause | 1 : 0..n; each cause → 0..1 `provider_role` and 0..1 `condition_class` | — |
| Application | Alert Dictionary | n : 0..1, plus `DICT-<CC>-COMMON` for every component | `dictionary_id` |
| Application ↔ Business service | | n : n | `application_id`, `service_id` |
| Application ↔ Component | | n : n | `components[].application_ids` |
| Component → Component | | n : n, directed, typed | `dependencies` |
| Flow → Component | | 1 : 1..n, ordered; each step is an existing edge | `flow_id`, `path[]` |
| Component → Redundancy group | | n : 0..1 | `group_id` |
| Asset → Component | | 1 : 1..n; a component has at most one asset (step 1) | `asset_id`, `resource_ids[]` |
| Asset stack item → Lifecycle record | | n : 0..1 (missing gives EOL UNKNOWN and a lint warning, never a load failure) | `lifecycle_id` |

The chain the Owner named, end to end: **condition → possible causes →
provider role → component (via dependencies) → application → service**, and
**application → components → asset → stack → lifecycle → EOL status**.

### 5.2 Which fields feed which decision

| Decision | Fields used (all EXISTS today) | New fields: first release |
|---|---|---|
| Grouping and condition | `match_tokens`, `codes`, `categories`, synonyms | none |
| Correlation | `dependencies`, `application_ids`, `monitored_by`, C2 aliases | none (flows and redundancy create or remove no links) |
| Probable root cause | `dependencies` (F1, F2, F7), `cause_hint` (F4) | `possible_causes`, redundancy, EOL: INFERRED supporting or conflicting lines, **no points** (D18) |
| Impact assessment | `criticality`, `customer_impact_evidence_fields`, dependencies | `business_functions`, `flows`, redundancy: INFERRED wording only; customer impact unchanged (R4.4, R9.9) |
| Recommendation and tier | Rules 1–4, Rule 1R, R3.14, review profiles | none (EOL as a review signal is Adam's Q3) |
| Contact | `owner_team`, `oncall_ref`, ownership verification | application-level `ownership_verification`: DISPLAY |

### 5.3 Business needs that do not fit Adam's model (stated, not bent)

| # | Business need | Why it does not fit | Proposal |
|---|---|---|---|
| F-1 | A possible cause **on the same component** (for example "slow queries hold connections" on the database itself) | `possible_causes[].provider_role` points to a provider only | When `provider_role` is absent, `condition_class` refers to the same component. Adam to confirm |
| F-2 | Known false alarms tied to a **time window** (for example a nightly batch, 01:00–02:00 UTC) | `false_positives` match on condition plus an exact attribute value only | First release: show the text without matching. Window matching (deterministic, on alert time) only if the Owner wants it (Q2) |
| F-3 | An "extended support" period (standard support has ended, paid support continues to `end_of_life`) | Adam's status list has no value between SUPPORTED and EOL | Add `EXTENDED_SUPPORT` (see 5.4). If Adam keeps four values, EOL means "after `end_of_support`" (the cautious reading) and the line names the `end_of_life` date |
| F-4 | Hard or soft dependency strength, and staffed support hours | Not in the model | **Dropped** for the first release (redundancy covers the main impact need; hours can sit in the owner's on-call reference). No field added |

### 5.4 EOL rule (deterministic, at the country's `as_of`; dates inclusive)

EOL when `as_of` is after `end_of_life`. EXTENDED_SUPPORT (F-3) when after
`end_of_support` and not after `end_of_life`. NEARING_EOL when not after
`end_of_support` and at most `eol_warning_days` (default 180) before it.
SUPPORTED otherwise. UNKNOWN when there is no asset, no stack item for the
layer, or no lifecycle record. The clock is never read.

---

## 6. Worked operator examples (synthetic, XA, `as_of` 2026-03-12 03:10 UTC)

Catalogue `XA-KB-CAT v1`: `xa-kb-gw01` → `xa-kb-app01` and `xa-kb-app02`
(RG-XA-KBAPP, active-active, `min_healthy` 1) → `xa-kb-db01` (runs on
`xa-kb-dbhost01`) → `xa-kb-stor01`. All belong to APP-XA-KBPAY (TIER1,
`txn_failure_rate` threshold 5; application ownership VERIFIED as in
section 2). `xa-kb-stor01` is owned by "XA Test Storage Team", with no
component verification record. `assets.json` XA v3: XA-AS-0042, server,
`resource_ids [xa-kb-dbhost01, xa-kb-db01]`, stack SynthOS 7.2 and SynthDB
12.1. `lifecycles.json` v1 as in section 4. `DICT-XA-COMMON v2` holds
`db_conn_pool_exhausted`.

**E1, Alert Dictionary: "what does this alert mean?"** KB-101, 03:00,
`db-mon`, `xa-kb-db01`, "DB connection pool exhausted", CRITICAL;
KB-103, 02:58, `stor-mon`, `xa-kb-stor01`, "Read latency high", MAJOR (same
situation). Expected:

```
Recommendation   CALL, Rule 1 (unchanged)
Calculated by rule        Meaning (DICT-XA-COMMON v2): The database refused new connections because all pooled connections are in use.
Inferred, not confirmed   Possible cause (DICT-XA-COMMON v2): storage latency on the provider. xa-kb-stor01 (storage_array) has an open latency problem (KB-103).
Inferred, not confirmed   Possible cause (DICT-XA-COMMON v2): slow queries on this database. No latency alert on xa-kb-db01 in this situation.
Calculated by rule        Recovery (DICT-XA-COMMON v2): usually does not clear by itself; restart of the pool or the application needed.
Inferred, not confirmed   First checks (DICT-XA-COMMON v2): Check active sessions and blocking queries (RB-XA-DB-07).
```

Variant: KB-101 carries `origin: loadtest`, matching a `false_positives`
entry. A conflicting-evidence note "Known false-alarm pattern
(DICT-XA-COMMON v2): raised by the synthetic load-test agent" is added. The
recommendation is **still CALL**, the tier is still Full review, and KB-101
stays listed and must be reviewed.

**E2, Application Dictionary: "what business is at risk, and whom do I
call?"** Same situation. "Calculated by rule: APP-XA-KBPAY, Test Payments
Hub, TIER1 (XA-KB-CAT v1): initiates and settles customer payments."
"Inferred, not confirmed: business functions that may be affected: Card
payment authorisation, Bill payment." "Unknown: no customer-impact field
above threshold in this situation; customer impact UNKNOWN." "Suggested
first contact (INFERRED from ranking): XA Test Storage Team; ownership NOT
VERIFIED (no verification record in XA-KB-CAT v1). CMON sends nothing."

**E3, Application Architecture: "is there a working peer?"** KB-102, 03:02,
`apm-agent`, `xa-kb-app01`, "Response time high", MAJOR. No problem on
`xa-kb-app02`, whose heartbeat is on time (03:09). Lines: "Calculated by
rule: xa-kb-app01 is step 2 of 4 in flow FL-XA-PAYINIT (Payment initiation,
XA-KB-CAT v1)." "Inferred, not confirmed: redundant peer xa-kb-app02
(RG-XA-KBAPP, active-active, 1 of 2 needed) reported no problem and is
reporting (03:09); impact through xa-kb-app01 less likely." Customer impact
stays UNKNOWN; the recommendation is unchanged (MONITOR, Rule 3). Variant:
the heartbeat for `xa-kb-app02` is missing → "Unknown: redundant peer
xa-kb-app02 has no report since 02:50; cover not known". It never reads
"covered".

**E4, Asset Inventory & EOL: "a database on an EOL OS raises a CRITICAL;
what does the analyst see?"** Situation of E1. Supporting context on the
`xa-kb-db01` candidate:

```
Calculated by rule        xa-kb-db01 runs on asset XA-AS-0042 (assets XA v3).
Calculated by rule        SynthOS 7.2: EOL since 2026-01-31 (lifecycles v1); vendor fixes not available.
Calculated by rule        SynthDB 12.1: EXTENDED_SUPPORT until 2027-06-30 (lifecycles v1).
Inferred, not confirmed   An out-of-support platform may limit recovery options. This does not show that EOL caused the alert.
```

CALL (Rule 1), the tier and the F1–F7 points are unchanged. No line is
labelled OBSERVED. Variants: no asset for the component → "Unknown: no asset
record for xa-kb-db01 (assets XA v3)"; a stack item whose `lifecycle_id`
has no record → "Unknown: EOL status for SynthDB 12.1 (no lifecycle
record)", plus a load lint warning.

---

## 7. Acceptance criteria (for the solution the Owner approves)

| ID | Criterion |
|---|---|
| KB-1 | Today's catalogue, dictionaries, sources and policies load unchanged. With no new fields or files, every report, group, situation, recommendation and tier is byte-identical to today (R7.7). |
| KB-2 | Removing every new field and file from the E1–E4 data changes no recommendation, tier, situation, F1–F7 point, candidate order, follow-up trigger or snapshot hash. Only DISPLAY lines disappear. |
| KB-3 | Every knowledge-base line is labelled DERIVED ("Calculated by rule") or INFERRED ("Inferred, not confirmed") and cites its file and version. A text search finds no knowledge-base line labelled OBSERVED ("Seen in alerts"). |
| KB-4 | A possible cause is INFERRED, and says whether a matching open problem exists in the situation (E1 lines verbatim). F-1: with no `provider_role`, it refers to the same component. |
| KB-5 | A `false_positives` match never removes, merges, hides, downgrades or re-tiers an alert. Test: the E1 load-test variant gives the same recommendation, tier and review list, plus the note. |
| KB-6 | Customer impact is unchanged by business functions, flows, redundancy and EOL. Test: E2 and E3 show UNKNOWN with the R9.9 text. |
| KB-7 | A redundancy note claims lower impact only when every other member has no open problem and is reporting within its expected interval; otherwise it is UNKNOWN (E3 variant). |
| KB-8 | EOL status follows 5.4 at the country's `as_of`. Tests at `as_of` 2026-03-12: `end_of_support` 2026-03-12 → NEARING_EOL; both dates 2026-03-11 → EOL; `end_of_support` 2026-09-08 (180 days) → NEARING_EOL; 2026-09-09 → SUPPORTED; `end_of_support` 2025-12-31 and `end_of_life` 2027-06-30 → EXTENDED_SUPPORT (or EOL under the cautious reading of F-3); no record → UNKNOWN. The status is never stored. |
| KB-9 | Load fails, naming the file and the field, for: an asset `resource_id`, flow step, redundancy member or `application_id` that does not exist in the same country's catalogue; a flow step pair that is not an existing edge; a component claimed by two assets; a lifecycle date that is not an ISO date. A missing `lifecycle_id` gives a lint warning only. |
| KB-10 | An XB alert never resolves to an XA asset, flow, redundancy group or dictionary entry, even with an identical name (R10.2). The lifecycle file contains no country code or country data. |
| KB-11 | All new and extended files pass R7.2 (three different people), and their version and hash appear in every report header (R7.9). |
| KB-12 | Output is identical for 20 input orders, opens no socket and uses no model. |

## 8. Out of scope

Implementation; a live CMDB, vendor feed or discovery (D20; an offline
approved export only); vulnerability or CVE data; licence and cost data;
runbook content beyond `runbook_ref` (B-10); LLM drafting of dictionary text
(A4, D7); any decision use of a new field before the Owner decides (Adam's
Q3); real data of any kind.

## 9. Open questions for the Owner

Adam's questions 1–6 (architecture-gaps.md §8) already cover approval per
domain, recommended actions and runbooks, EOL in the review, the shared
dictionary, the asset data source and redundancy wording. I support his
recommendations on all six. Mine add:

| # | Question | My recommendation |
|---|---|---|
| Q1 | The files called "application dictionaries" today hold alert conditions. Should we call them the **Alert Dictionary** domain in documents and screens, and keep "Application Dictionary" for the catalogue's applications? No file or code rename | Yes, to avoid confusion |
| Q2 | Should known false alarms also be matched by **time window** (F-2), or only shown as text unless an exact attribute matches? | Text only first; add windows if analysts ask |
| Q3 | Do you want an **extended support** status shown separately from EOL (F-3)? | Yes |
| Q4 | Who owns `business_functions`: the application owner or a business owner? | The application owner, validated by the business owner |

Observation for Adam (no Owner decision): application-dependency-model.md's
schema enum lists `hosted_on` but not `runs_on`, while the catalogue and your
note use both. One document should be corrected.

Abd (Business Analyst)
