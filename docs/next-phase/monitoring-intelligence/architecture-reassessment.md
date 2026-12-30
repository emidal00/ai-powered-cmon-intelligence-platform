# Monitoring Intelligence: architecture reassessment (Defined Alerts), v2

**Owner of this note:** Adam (Lead AI Architect), working with Abd (Business
Analyst). Abd's business side is in
[business-reassessment.md](business-reassessment.md), abbreviated **BR**.

**Status: ASSESSMENT ONLY. No code, no model, no infrastructure.**

**Drivers:**
- the Owner's clarification "Purpose of Defined Alerts";
- the Owner's decisions on MQ-1 to MQ-7 and the strategic requirement for
  AI-driven discovery.

Both are in sponsor-decisions.md History, 2026-12-23, first and second
entries.

**Related documents** (referenced, not restated):
- [../ai-capabilities/revised-architecture.md](../ai-capabilities/revised-architecture.md),
  abbreviated **RA**;
- [../ai-capabilities/revised-business-inputs.md](../ai-capabilities/revised-business-inputs.md),
  abbreviated **RBI**;
- [../kb-domains/](../kb-domains/).

All data is synthetic. IP addresses come only from the documentation ranges.

**What changed since v1:**
- The Owner's decisions are folded in (§0.1).
- Abd's points D-1 to D-3, A-1 to A-3 and CF-3 are resolved (§0.2).
- Inventory is used earlier (§4.1).
- A matching ladder replaces the single rule-ID match (§1.4).
- Feedback on findings is captured from the first release (§2.5).
- A capability table separates rule-based, statistical and AI-driven work
  (§2.6).
- Track M phases and criteria are rewritten (§3).

**v2.1 (aligned with BR §10).** Where Abd proposed an ID, his ID is used. The
mapping is in §0.3.

---

## 0. Decisions and resolutions

### 0.1 Owner decisions (2026-12-23) and their effect here

| # | Decision | Effect in this document |
|---|---|---|
| MQ-1 | Condition Dictionary and Defined Alerts are separate | §1.2, as written |
| MQ-2 | Defined Alerts are an independent Phase 1 source | Track M phase M-P1 (§3.2) |
| MQ-3 | **Changed:** use inventory information earlier; EOL stays later | §4.1: a read-only **inventory view** over the identity columns of the same EOL & Versions dataset, in phase M-P1b. No separate inventory file, no EOL columns read before P4. |
| MQ-4 | Severity governance by Service Excellence with Application and Infrastructure Owners; configurable standards plus justified exceptions | §2.2, MC-11 and `severity_standards` |
| MQ-5 | Rule ID optional; alternative matching with explicit confidence | §1.4, the matching ladder |
| MQ-6 | **Superseded:** capture structured feedback on findings from the first release; automated learning deferred; kept separate from operations and configuration changes | §2.5 |
| MQ-7 | Monitoring Intelligence is the fourth workstream (M) | §3 |
| Strategic | Architecture must support AI-driven discovery beyond the predefined checks, with the rule-based / statistical / AI-driven distinction kept, and items marked implemented, proposed or deferred | §2.6 capability table; §2.3 |

### 0.2 Abd's points: accepted, changed or rejected

| BR point | Decision | Reason / change |
|---|---|---|
| D-1 Evidence labels | **Accepted** | Catalogue, Defined Alerts and other reference-data facts are **DERIVED** (R3.6, business-fields principle 4). Fired alerts and heartbeats are **OBSERVED**. The §2.4 example is corrected. |
| D-2 Optional severity maximum in MC-11 | **Accepted** | Over-severity on low-criticality components produces unnecessary night calls through Rule 1. The finding states it, but actual alert handling is unchanged: a CRITICAL alert is still Rule 1 CALL, reviewed individually (SD-10). |
| D-3 MC-6 recommendation depends on CALLs | **Accepted, with definitions** | "Related records" means approved records whose groups contain alerts matched to the definition, in the window. "CALL" means a CALL recommendation or an `administrator_called` entry. With 0 CALLs the kind is `review_threshold`. Otherwise it is `review_definition`, citing the record IDs. In both cases there is no numeric threshold until M-4 or M-6 pass (BR MI-3-B3). |
| A-1 MC-12 schedule blind spot | **Accepted, changed** | The window must be **structured**: an optional `operating_windows` on the catalogue application (owned by the application owner, OQ-MI-5), or a P3 change-calendar entry. Free-text `operational_context` is quoted, never parsed, so a rule cannot misread prose. No structured window means no finding. |
| A-2 MC-13 leading candidate never alerts | **Accepted in intent, rule changed** | In today's engine a ranked candidate **always** has its own episode, because candidates are built from episodes (`src/cmon/correlation.py:391`). So "leading candidate with no alert" cannot occur. The revised MC-13 rule is in §2.2. It is built from facts the engine already records: providers in the dependency graph that have no problem evidence (`src/cmon/intelligence.py:661`–`676`) and M2 for unmonitored direct providers (`:1501`–`1508`). |
| A-3 Business fields | **Accepted** | Added to the record (§1.3): `check_type`, `tool_severity`, `levels[]`, `threshold_type`, structured `schedule`, `operational_context`, `change_ref`, `notification_target`, `last_modified_by_role`, snapshot header. **New rule:** a definition with `threshold_type: dynamic_baseline` is never judged against a static number by any check. |
| CF-3 Drop "90 % classified" as a pilot gate | **Agreed, then refined by the Owner** | Classification is optional for Alert Intelligence (§1.1), so it must not be the sole gate. The Owner keeps 90 % as a proposed target pending a baseline, inside a multi-measure scorecard (§4.2). RA OQ-8 is revised accordingly. |
| MI-G1 to MI-G4 (BR §4.10) | **Accepted** | MI-G3, precision of at least 0.90 per check, is added to AC-MI-4. |

### 0.3 Alignment with BR §10: IDs and decisions

| BR §10 item | Decision | ID used in both files |
|---|---|---|
| §10.1 Inventory identity fields read early; lifecycle fields at P4; nothing copied into the catalogue | **Accepted** as the field list and INV-B1 to INV-B6 (§4.1). My "M-P1b" is the **timing inside KB P1**: it follows M-P1 because it depends on the bank supplying the columns (MQ-8). | INV-B1 to INV-B6 |
| §10.1 MC-1 asset scope; MC-9 decommissioned target | **Accepted** | MC-1, MC-9 |
| §10.1 MC-14 uncatalogued asset | **Accepted, Abd's definition.** It covers in-service production assets with no catalogue component. My v2 "or with no Defined Alert" moves to MC-1 asset scope. | MC-14 |
| §10.1 MC-15 catalogue/inventory mismatch | **Accepted.** It replaces my v2 load-time refusal of duplicate values (§4.1). | MC-15 |
| §10.2 Standard row, deterministic precedence, exception record, three roles, expiry of at most 12 months, "expiring soon" at 30 days, SEV-B1 to SEV-B5 | **Accepted in full.** The file name is `severity_standards` (it replaces v1's `severity_expectations`). Global rows may live in `GLOBAL/severity_standards.json`, which contains no country data. | SEV-B1 to SEV-B5 |
| §10.3 Feedback fields: `finding_key`, four verdicts, reason codes by verdict, `intended_action`, `by_role`, text of at most 1000 characters, FBM-B1 to FBM-B6 | **Accepted.** These replace my v2 verdicts. The mapping is: accepted = `valid`; rejected or not applicable = `not_valid` with a reason code; already known = `valid` with `intended_action: change_planned`. My v2 already removed the window from the ID; the stable hash is now named **`finding_key`**, and `finding_id` is the per-run instance. | `finding_key`, FBM-B1 to FBM-B6 |
| §10.4 Matching ladder ML-1, ML-2, ML-3, ML-A, ML-0 | **Accepted. It replaces my L1 to L4.** I withdraw my L4, the "only one definition from that source" match, because it would wrongly attach Abd's MI-303 memory alert to a CPU-only definition and hide an MC-10. ML-2 is labelled INFERRED, as Abd proposes. Abd's MC-4 and MC-6 rules are adopted. | ML-1, ML-2, ML-3, ML-A, ML-0; MAT-B1 to MAT-B5 |
| §10.5 AI discovery AD-1 to AD-7, proof method, AID-B1 to AID-B3 | **Accepted.** My v2 AI rows map onto AD-1 to AD-7 (§2.6). One item of mine is not in BR: anomaly detection for failure modes no definition covers. I propose it as **AD-8**, for Abd to confirm. | AD-1 to AD-8 |

---

## 1. Where Defined Alerts sit

### 1.1 Classification is optional today

This is unchanged from v1, and Zain's trace is confirmed.
- **Grouping:** the key is `(country, resource_id, category)`. "Same
  condition" falls back to title tokens (`src/cmon/grouping.py:251`, `:312`;
  `src/cmon/classify.py:121`–`136`).
- **Correlation:** uses mapping, severity, time window and catalogue path
  only (`src/cmon/correlation.py:254`–`275`).
- **Conditions:** used only to refine F4, the recovery policy and M7.
- **Required:** catalogue **mapping** (`src/cmon/reference.py:1400`).
  Unmapped alerts stay visible as their own situations.

### 1.2 Two sources, approved as separate (MQ-1)

| Source | What it is | Used by |
|---|---|---|
| Condition dictionary (`DICT-*`, `DICT-<CC>-COMMON`) | CMON's interpretation of conditions | Alert Intelligence (optional) and Monitoring Intelligence (shared vocabulary) |
| Defined Alerts (`<CC>/defined_alerts.json`, `cmon.defined_alerts/1`) | The bank's monitoring configuration, as an exported snapshot | Monitoring Intelligence only |

### 1.3 Record

The record is v1's, plus Abd's fields (BR §3, accepted). Business definitions
are in BR §3. Technical rules:
- **Core record fields:** `definition_id`, `source`, `tool_rule_id`
  (optional), `target{resource_id, hostname, ip, group_ref}`,
  `check{metric, operator, threshold, unit, duration_minutes}`, `severity`,
  `enabled`, `schedule`, `condition_id` (optional), `last_modified`,
  `owner_team`.
- **Snapshot header (required):** `snapshot_id`, `exported_at`, `source`,
  `country`, content hash. Findings cite `snapshot_id`.
- **`levels[]`:** each level is evaluated as its own `{threshold, severity}`.
  MC-11 uses the highest level.
- **`threshold_type`:**
  - `static` may be compared with values (M-4);
  - `dynamic_baseline` (computed by the tool) and `schedule_based` are
    excluded from static threshold checks, which is stated as missing
    information.
- **`schedule`:** UTC windows, validated at load. A schedule that cannot be
  parsed is refused, naming the field.
- **`group_ref`:** expanded only through an approved group-to-members
  mapping.
- **Approval:** the monitoring team submits; the export is checked for
  **completeness** (all tools and rules exported) rather than correctness. The
  findings judge correctness. This is OQ-MI-7, still open; I agree with Abd.

**Target resolution.** The same lookup as alerts: `resource_id`, then alias,
then hostname, then IP, using the catalogue, or the inventory view through
`cmdb_id` (§4.1). Unresolved targets become MC-9 orphans and are never
dropped. Resolution never crosses countries.

**Independence.** The Alert Intelligence core never loads the file. Only the
Monitoring Intelligence module reads it, together with the core's outputs,
which are read-only (AC-MI-1).

### 1.4 Matching ladder: fired alert to definition (MQ-5)

The ladder is **BR §10.4, adopted as written**: levels ML-1 (HIGH, OBSERVED),
ML-2 (MEDIUM, INFERRED), ML-3 (LOW, INFERRED), ML-A (ambiguous, not matched,
candidates listed) and ML-0 (no match, giving MC-10). The worked example and
MAT-B1 to MAT-B5 are in BR.

**Technical rules added here**
- **Evaluation order.** Levels are tried in order. "Qualifies" is computed
  over **enabled** definitions of the same `source`, in the same country
  snapshot.
- **ML-3 tokens.** ML-3 uses the existing title normalisation
  (`state_stripped_tokens`, `src/cmon/similarity.py:121`) and Jaccard at the
  grouping threshold. There are no new text rules.
- **`group_ref` targets** take part only after approved expansion (§1.3).
- **Confidence propagation.** A finding's confidence is the lowest level it
  counts. MC-4 and MC-6 follow BR §10.4.
- **Coverage report per source.** The counts at each level add up to all
  alerts from that source (MAT-B2). They show the value of rule IDs (MQ-5)
  without making them a prerequisite.

---

## 2. Monitoring Intelligence module

### 2.1 Shape

- **Location:** a read-only module in the side-car (RA §7.1), not in the
  decision core.
- **Inputs:** Defined Alerts, catalogue, condition dictionaries, inventory
  view, alerts and episodes over the window, heartbeats and source intervals,
  `severity_standards`, change calendar and application profiles.
- **Output:** a per-country findings report, plus an export for the
  monitoring team's own change process.
- **No connector with write rights** to any monitoring tool, and no workflow
  action.
- **Deterministic:** the same inputs and window give the same findings,
  finding IDs and order.

### 2.2 Checks

**MC-1 to MC-10** are as in v1 (missing coverage, missing dependency
monitoring, `monitored_by` inconsistency, silent, ineffective, noisy,
redundant, inconsistent configuration, outdated or orphan, undefined firing).
The changes are:
- MC-6 recommendations follow D-3.
- Every check skips `dynamic_baseline` thresholds where a static comparison
  would be involved.
- **Inventory view:** MC-1 asset scope and MC-9 decommissioned targets follow
  BR §10.1.

**MC-11 Severity vs standard (MQ-4, D-2).** The standard rows, precedence,
exception record, roles, expiry and effects are **BR §10.2, adopted**. The
file is `severity_standards`. Technical rules added here:
- **Load-time refusals:**
  - two rows matching at the same precedence level, with both named;
  - an exception missing `expires_on`, or longer than 12 months;
  - an exception approved by its requester or validator, using the existing
    `same_person` check (`src/cmon/workflow.py:246`).
- **Evaluation:**
  - against the definition's highest `levels[]` entry;
  - at the country's `as_of`;
  - dates inclusive.
- **No row, no finding** (BR MI-8-B1).
- **Over-severity findings** cite Rule 1 and never change alert handling.

**MC-12 Schedule blind spot (A-1, changed)**
- A finding is raised when every enabled definition on a component is
  suppressed during a **structured** operating window of that component, for
  at least 50 % of the window.
- No structured window means no finding. A window covered by another enabled
  definition means no finding.
- Confidence is HIGH.
- The kind is `review_definition`. The current schedule is unchanged.

**MC-13 Silent common provider (A-2, revised)**
- A finding is raised when, in at least 3 situations in the window, a
  component meets all of these:
  - it is a catalogue provider, within `max_hops`, of at least 2 affected
    components in the situation;
  - it had **no problem episode** of its own, recorded as a dependency-graph
    node with no problem evidence;
  - it is not under a planned change.
- **Recommendation:**
  - no enabled definition on the component: `add_monitoring`;
  - otherwise: `review_definition`, flagged MC-5-style.
- **Label and wording:** INFERRED, MEDIUM; HIGH with approved `root_cause`
  feedback naming the component. The text says "common provider that did not
  alert", never "root cause" (BR MI-9-B1).

**MC-14 Uncatalogued asset, and MC-15 catalogue/inventory mismatch.** Both
are BR §10.1 definitions, adopted. Technical rules added here:
- **MC-14:** an inventory record (in service, production by default, INV-B3)
  that no catalogue component references by `cmdb_id`, hostname or IP.
- **MC-15:** a catalogue component whose `cmdb_id`, hostname or IP is absent
  from the inventory view or decommissioned there, **or** whose own
  hostname/IP differs from the inventory record it references.
- **Resolution during a mismatch** uses the **catalogue** value, because it
  is approved data. The mismatch is shown, never silently corrected.
- **Labels and confidence:** both are DERIVED and HIGH, capped at MEDIUM by
  inventory freshness (INV-B4).
- **CMON never edits the catalogue** (INV-B5).

### 2.3 Beyond predefined rules: AI-driven discovery (strategic requirement)

**Architecture hooks, built in from the first release, so that AI can be added
without redesign:**
1. **One finding schema for every origin.** `origin` is `rule`,
   `statistical` or `ai`. AI findings carry the same five required fields
   plus model ID and version, and are labelled INFERRED.
2. **Feature export per country.** A deterministic, hash-pinned table per
   component and definition, with:
   - firing counts, co-firing pairs, recovery times;
   - match-ladder step;
   - topology features (degree, providers, redundancy);
   - criticality;
   - change overlap;
   - finding verdicts (§2.5).

   It is the training and discovery input, and it is the same pattern as the
   RA learning export.
3. **Verdict feedback from the first release** (§2.5). This is the label
   source that the AI discovery and ranking items in the §2.6 table need.
4. **Shadow mode and gate,** exactly as RA §0 rule 5. AI findings are logged
   and scored against Lara's planted truth and the rule checks before any
   display.

**The discovery use cases** are AD-1 to AD-7 in BR §10.5, plus **AD-8**
(proposed here): anomalies in alert or metric behaviour on components that no
definition covers. AD-8 is DEFERRED and needs the P2 archive and SDN-7.

How each is proven follows **BR §10.5** and is extended by the independent
unseen scenarios in
[../ai-capabilities/ai-implementation-roadmap.md](../ai-capabilities/ai-implementation-roadmap.md)
§6. Hosting, techniques and tiers are also defined there.

AID-B1 to AID-B3 apply.

### 2.4 Finding record (corrected)

```json
{"finding_key": "MK-<12 hex of sha256(country, check, subject, definition_ids)>",
 "finding_id": "MF-<12 hex of sha256(finding_key, snapshot_id, window)>",
 "origin": "rule", "country": "XA", "check": "MC-2",
 "category": "missing_dependency_monitoring",
 "subject": {"resource_id": "xa-rv-lb-01", "application_ids": ["APP-XA-RV"], "definition_ids": []},
 "evidence": [{"label": "DERIVED", "text": "xa-rv-app-01 -[load_balanced_by]-> xa-rv-lb-01 (catalogue XA-CAT-2)", "refs": ["XA-CAT-2"]},
              {"label": "DERIVED", "text": "No enabled definition resolves to xa-rv-lb-01 (Defined Alerts XA-DA-3)", "refs": ["XA-DA-3"]}],
 "match_steps": [],
 "confidence": {"level": "MEDIUM", "basis": "Defined Alerts exported for 2 of 3 tools in monitored_by"},
 "business_impact": {"label": "DERIVED", "text": "Potential: APP-XA-RV is TIER1 and customer-facing; 2 business services depend on it. Actual customer impact is not assessed."},
 "missing_information": ["Defined Alerts for tool 'net-mon' not provided"],
 "recommendation": {"kind": "add_monitoring", "text": "Consider a member-health check on xa-rv-lb-01. Existing configurations are unchanged; apply only through the monitoring team's change process."},
 "operational_context": [],
 "prior_verdict": null,
 "occurrence": {"window": {"from": "2026-10-01T00:00:00Z", "to": "2026-12-20T00:00:00Z"},
                "versions": ["XA-CAT-2", "XA-DA-3", "DICT-XA-COMMON-1"]}}
```

**Rules**
- **The five required fields are always present.** These are evidence,
  confidence, business impact, missing information and recommendation.
  Empty `missing_information` is rendered as "None identified" (BR).
- **Labels (D-1):** reference-data facts are DERIVED. Fired alerts and
  heartbeats are OBSERVED. Matches at L3 and L4, and MC-13, are INFERRED.
- **`finding_key` is stable across runs** because it excludes the window and
  the snapshot (BR §10.3). Feedback attaches to it (FBM-B4). `finding_id`
  identifies the per-run instance.
- **`business_impact` is "potential".** It never claims customer impact. The
  R9.9 rule is unchanged, and forbidden phrases are checked.
- **The recommendation preserves existing configurations.**
  - Allowed `kind` values: `add_monitoring`, `review_threshold`,
    `align_severity`, `consolidation_candidate`, `review_definition`,
    `add_recovery_event`.
  - "Delete" and "disable" are never recommended.
- **Operational context and `change_ref` are quoted when present**
  (BR MI-G2).
- **Prior verdicts never hide a finding.** A finding with an earlier verdict
  is still listed, with that verdict shown. It is raised as **new** only if
  its evidence materially changes, for example a new snapshot version of the
  definition or a count crossing its threshold.

### 2.5 Feedback on findings from the first release (MQ-6, superseded)

**Reuses** the `cmon.feedback/1` pattern (KB addendum §2) and the existing
`Ledger` class (`src/cmon/ledger.py:136`). It adds **no new store type**.

| Element | Design |
|---|---|
| Where | A **separate per-country MI feedback log file**, using the same append-only hash-chained `Ledger` (BR's "MI feedback log"). The `incident_id` slot holds the **`finding_key`**. Incident ledger chains are untouched. |
| Actions | The existing reserved `feedback_submitted`, and later `feedback_validated` / `feedback_approved`. No new action names. |
| Payload | `{schema: "cmon.feedback/1", kind: "monitoring_finding", ...}`, carrying **BR §10.3's fields as written**: `mi_feedback_id`, `finding_key`, `finding_id`, `snapshot_id`, `check`, `verdict` (`valid \| partially_valid \| not_valid \| cannot_assess`), `reason_code` (validated against the verdict, FBM-B1), `intended_action`, `external_ref?`, `text` (≤ 1000, personal-data check), `by_role`, `team`, `at`. |
| Who | The payload holds **role and team only**, never a name (FBM-B2). The person accountable for the decision is held **only** in the access-controlled audit trail described in [../ai-capabilities/ai-implementation-roadmap.md](../ai-capabilities/ai-implementation-roadmap.md) §7. Learning exports carry pseudonymous IDs only. |
| Separation | A verdict **never** changes a finding's computation, a monitoring configuration, standards, exceptions, the catalogue, an alert, an incident record or the workflow (FBM-B3, FBM-B6). `exception_requested` creates no exception. `external_ref` only links to the bank's change ticket. |
| Learning | **Deferred.** When enabled, only validated verdicts are used: a second person, `feedback_validated`, under the ADR-008 pattern. |

### 2.6 Capability table: method and status

**Tier labels** use the five-tier taxonomy of the AI implementation roadmap
(§1 there):
- **T1** deterministic rules;
- **T2** statistical intelligence;
- **T3** traditional ML;
- **T4** SLM;
- **T5** LLM, none planned.

The status vocabulary is BR §10's: IMPLEMENTED, PROPOSED or DEFERRED. The
table agrees with BR §10.6 and adds the tier.

| Capability | Tier | Status |
|---|---|---|
| Incident-time unmonitored provider (M2), silent source (M3) | T1 | **IMPLEMENTED** (`src/cmon/intelligence.py:1501`–`1523`); foundations only |
| Condition dictionary (optional for Alert Intelligence) | T1 | **IMPLEMENTED** |
| Defined Alerts source, resolution, orphans (M-1, MC-9) | T1 | PROPOSED (M-P1) |
| Matching ladder ML-1, ML-2, ML-A, ML-0 | T1 | PROPOSED (M-P1) |
| Matching ladder ML-3 (token similarity) | T2 | PROPOSED (M-P1) |
| MC-1, MC-2, MC-3, MC-8, MC-11 (with standards and exceptions), MC-12 | T1 | PROPOSED (M-P1) |
| MC-10 on the current window | T1 | PROPOSED (M-P1). Trends need P2. |
| Feedback capture on findings, plus audit trail | T1 | PROPOSED (first MI release) |
| Inventory identity view, MC-14, MC-15 | T1 | PROPOSED (M-P1b, inside KB P1) |
| MC-4, MC-5, MC-13 (counts over history) | T1 + T2 | PROPOSED (M-P2) |
| MC-6 (rate, flapping), MC-7 (co-firing ratio), peer baseline by counting | T2 | PROPOSED (M-P2) |
| AD-2 hidden unmonitored dependencies (co-occurrence lift) | T2 | PROPOSED (M-P2); its T3 link prediction is DEFERRED |
| AD-3 definition behaviour change (change-point detection) | T2 | PROPOSED (M-P2) |
| M-4 threshold vs observed values | T2 | DEFERRED (SDN-7) |
| AD-6 threshold ranges (M-6) | T2, then T3 | DEFERRED (SDN-7) |
| AD-1 learned monitoring profiles (clustering) | T3 | DEFERRED (P2 history) |
| AD-5 late-detection patterns | T2, then T3 | DEFERRED (confirmed incidents) |
| AD-7 finding ranking from feedback | T3 | DEFERRED (verdict volume) |
| AD-8 anomalies on components no definition covers (proposed) | T3 | DEFERRED (P2 archive, SDN-7) |
| AD-4 semantic duplicates across tools | T3 embeddings, or T4 SLM | DEFERRED (SDN-5; D7 for real data) |
| Rule-expression parsing into the canonical `check` | T4 | DEFERRED (D7) |
| EOL and version risk | T1 (context) | DEFERRED (P4) |

---

## 3. Track M: phases, dependencies, criteria

### 3.1 Diagram (RA §7.2), additions only

**L2 additions:**
- **Defined Alerts**;
- **severity_standards**;
- **inventory view**, the read-only identity columns of the EOL & Versions
  dataset.

**L4 additions:** the **MI feedback log** (feedback on findings) and the
**access-controlled audit trail** (AI roadmap §7).

**L5 additions:**
- **MI checks MC-1 to MC-15** (rules and statistics);
- **MI AI discovery** (deferred, shadow).

**L7 addition:** the **findings report and export** (read-only).

**Arrows to draw**
- Defined Alerts, catalogue, dictionaries, inventory view and standards → MI
  checks.
- Core outputs → MI checks (dotted, read-only).
- MI checks → report.
- Report → feedback → MI ledger.

**Forbidden arrows**
- Defined Alerts → core.
- MI → tools or sources.
- MI → incident workflow or incident ledger.
- MI ledger → findings computation. Verdicts only annotate findings.

### 3.2 Phases

| Phase | Contents | Data dependencies | Other dependencies |
|---|---|---|---|
| **M-P1** (with KB P1) | Defined Alerts source and matching ladder. MC-1, 2, 3, 8, 9, 10, 11, 12. Findings report. **Feedback capture (§2.5).** | Catalogue P1 with K-1 hostname/IP; Defined Alerts snapshot per tool; `severity_standards` (for MC-11); `operating_windows` (for MC-12); current alerts (for MC-10) | OQ-MI-5 and OQ-MI-7; Service Excellence contact named (MQ-9) |
| **M-P1b** (early inventory, inside KB P1) | Inventory identity view (BR §10.1 fields); MC-1 asset scope; MC-14; MC-15; inventory-backed resolution through `cmdb_id` | Identity columns of the EOL & Versions dataset; whether it carries a CI ID (MQ-8) | No EOL columns read (AC-MI-13) |
| **M-P2** (with KB P2) | MC-4, 5, 6, 7, 13; firing baselines; MC-6 CALL rule (D-3) | At least 90 days of alert archive (RA L-3); situation and record history | — |
| **M-P3** (with KB P3) | Change-calendar context for all checks; M-4 where values exist | Change calendar; `observed_value` attributes | SDN-7 for metrics |
| **M-AI** (deferred, gated) | §2.6 rows at tiers T3 and T4, in shadow first; entry criteria per the AI roadmap §2 | Feature export; at least 200 verdicts per country; metrics | SDN-5, D7, Lara's gate, independent unseen scenarios (AI roadmap §6), Owner approval per item |
| **P4** | EOL context on findings (for example monitoring agents on unsupported versions) | EOL columns of the same dataset (RA K-7) | — |

### 3.3 Acceptance criteria

Abd's MI-x-By business criteria apply as written.

| ID | Criterion |
|---|---|
| AC-MI-1 | **Independence.** Alert Intelligence outputs (groups, group IDs, lead alerts, situations, recommendations, tiers, triggers) are byte-identical with `defined_alerts.json` present, absent or refused (100 %). |
| AC-MI-2 | **Read-only.** A static check shows no network or write-capable client in MI. The Defined Alerts file hash is unchanged after a run. No incident workflow or incident ledger entry is written by MI. |
| AC-MI-3 | **Completeness.** Every finding has the five fields, with at least 1 evidence reference (100 %). |
| AC-MI-4 | **Accuracy on Lara's planted truth.** Recall 100 % for MC-1, 2, 3, 8, 9, 10, 11, 12 and 14. Recall at least 0.90 for MC-4 to 7 and MC-13 (proposed). **Precision at least 0.90 per check** (BR MI-G3). Clean controls give 0 findings. |
| AC-MI-5 | **Country.** 0 cross-country resolutions or findings. |
| AC-MI-6 | **Determinism.** Shuffled inputs give identical finding IDs and order. |
| AC-MI-7 | **Preserve configuration.** No recommendation contains "delete" or "disable". No finding claims customer impact. |
| AC-MI-8 | **Operational context.** A planted change window suppresses MC-4, MC-6 and MC-13 inside it and cites the change. A window below the minimum gives missing information, not a finding. |
| AC-MI-9 | **Nothing dropped.** Every definition is resolved or is an MC-9 orphan. Every fired alert matches or is an MC-10 item (100 %). |
| AC-MI-10 | **Matching ladder.** BR MAT-B1 to MAT-B5 pass. In addition, a finding's confidence never exceeds its weakest match level (100 %). |
| AC-MI-11 | **Feedback.** BR FBM-B1 to FBM-B6 pass, from the first release. In addition: the MI feedback log verifies on load; findings are byte-identical with and without verdicts; the audit trail rules (AI roadmap AT-1 to AT-4) pass. |
| AC-MI-12 | **Severity standards.** BR SEV-B1 to SEV-B5 pass. Findings are raised in both directions (minimum and maximum). |
| AC-MI-13 | **Inventory view.** BR INV-B1 to INV-B6 pass. Changing any EOL or lifecycle column before P4 changes no output (100 %). A catalogue/inventory difference gives MC-15, and resolution uses the catalogue value. |
| AC-MI-14 | **MC-12 and MC-13** give exactly BR's expected findings, with the revised MC-13 rule. They give no finding without a structured window, below 3 situations, or during a planned change. |
| AC-MI-15 | **Discovery (AD-n).** Applies when added. It follows BR §10.5 and AID-B1 to AID-B3, **plus** a pass on the independent unseen scenarios (AI roadmap §6). Shadow logs exist for 100 % of runs. Owner approval is needed per use case. |

---

## 4. Impact on Phase 1 and on the KB phases

### 4.1 Inventory earlier, without duplication (MQ-3, revised)

**Design.** A per-country **inventory view** is a read-only ingest of the
**identity columns** of the **same** EOL & Versions dataset snapshot. The
column list is **BR §10.1's P1 rows**:
- record ID;
- hostname and IPs;
- asset type;
- environment;
- country and data centre;
- operational status;
- support team;
- last verified date.

It is versioned and hash-pinned, and it is approved for completeness as in
OQ-MI-7. Lifecycle and EOL columns are **not read** until P4 (RA K-7). This
is one dataset, read in two stages, with no second inventory file.

**Inventory data quality:** an IP held by two in-service assets in one
country is reported and not resolved (INV-B2). The inventory is supplied
data, not approved knowledge, so a fault is reported rather than refusing the
whole load.

**One place per value.** Hostname and IP values live in exactly one place:
- **Hosts present in the inventory view:** the catalogue component carries
  only `cmdb_id`, and resolution reads that host's hostname and IP from the
  inventory view through `cmdb_id`.
- **Items the inventory does not hold** (VIPs, application endpoints): the
  catalogue component's own `hostname` / `ip_addresses` (RBI §4.1).
- **The same value in both** for one component is a lint warning ("remove
  the duplicate from the catalogue").
- **A different value** in the two places is an **MC-15** finding, and
  resolution uses the catalogue value. Nothing is silently corrected, and the
  catalogue is never edited (INV-B5).
- **If the dataset has no CI ID** (MQ-8), the view is used only for MC-14
  and to **propose** catalogue hostname/IP values, which the catalogue owner
  approves. In that case the catalogue holds them, as RBI §4.1.

**Uses before P4** (all MI only; Alert Intelligence is unchanged):
- target resolution for definitions, and for alerts only within MI;
- MC-1 asset scope;
- MC-9 decommissioned targets;
- MC-14 and MC-15.

Any use of the inventory view in Alert Intelligence resolution would be a
later, separate proposal under AC-MI-1, as BR §10.1 says.

### 4.2 Other impacts

| Item | Impact |
|---|---|
| Hostname and IP on components (K-1) | Unchanged, with the §4.1 `cmdb_id` rule |
| Common condition dictionary | Unchanged. It is the shared vocabulary for L2, MC-5, MC-7, MC-8 and MC-11. |
| Pilot success criteria (Owner, latest entry) | The 90 % volume classification stays a **proposed target pending a baseline assessment**, and is **not the sole gate**. The pilot scorecard has seven measures (business definitions and targets: Abd; each measured per country as counts): mapping coverage (95 %) and mapping accuracy; unique alert-type coverage; classification accuracy on Lara's held-out set; volume classified; critical alert coverage (CRITICAL alerts mapped and classified); Monitoring Intelligence effectiveness (FBM verdict `valid` share, AC-MI-4). |
| Approved workflow | Unchanged. Findings and verdicts never enter incident records. |

**Corrections owed in other documents** (after the Owner's review):
- RA §1 CH-2 and K-7: inventory identity moves to M-P1b; EOL stays in P4.
- RA OQ-8: the classification KPI (CF-3).
- RBI AC-KI-4: Abd's own document; he will amend it.
- business-fields §1: Abd's CF-4.

**Gaps identified in v1** (G-MI-1 to G-MI-8) are all addressed by the phases
above. The exceptions are G-MI-3 (no values or metrics), which stays deferred
to SDN-7, and G-MI-2 (rule IDs), which is mitigated by the ladder.

---

## 5. Remaining sponsor decisions

| # | Question | Recommendation |
|---|---|---|
| OQ-MI-2 (Abd) | **Partly answered by the Owner:** the 90 % target is kept as proposed until a baseline, and is not the sole gate. Open: the target values for the other scorecard measures (§4.2). | Set them after the D10 baseline. Mapping at 95 % stays a precondition, because correlation needs it. |
| OQ-MI-5 (Abd) | Who states each application's operating windows (for MC-12)? | The application owner, as the optional `operating_windows` on the catalogue application |
| OQ-MI-7 (Abd) | Does approval of a tool export check completeness rather than correctness? | Yes. The findings judge correctness. |
| MQ-8 | Does the EOL & Versions dataset carry a stable CI ID (RA OQ-7)? This decides whether hosts resolve through the inventory view or the catalogue holds hostname/IP (§4.1). | Confirm with the dataset owner before M-P1b |
| MQ-9 | Who is the named Service Excellence contact who submits `severity_standards` and exceptions in each country? | Name before MC-11 is built |
| MQ-10 | Retention of findings history and verdicts (D14)? | Same as the ledger, at least 13 months |

*Adam (Lead AI Architect), with Abd (Business Analyst), 2026-12-23. Assessment
only. On approval, a new ADR is written ("Monitoring Intelligence:
independent, read-only, feedback captured, AI by gate"), and RA CH-2 is
amended. If it isn't in an ADR, it wasn't decided.*
