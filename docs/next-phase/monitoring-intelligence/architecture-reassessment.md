# Monitoring Intelligence: architecture reassessment (Defined Alerts)

**Owner of this note:** Adam (Lead AI Architect), working with Abd (Business
Analyst). Abd's business side is in
[business-reassessment.md](business-reassessment.md).

**Status: ASSESSMENT ONLY. No code, no model, no infrastructure.**

**Driver:** the Owner's clarification "Purpose of Defined Alerts",
sponsor-decisions.md History, 2026-12-23.

**What this reassesses** (referenced, not restated):
- [../ai-capabilities/revised-architecture.md](../ai-capabilities/revised-architecture.md),
  abbreviated **RA**;
- [../ai-capabilities/revised-business-inputs.md](../ai-capabilities/revised-business-inputs.md),
  abbreviated **RBI**;
- [../kb-domains/](../kb-domains/).

All data is synthetic. IP addresses come only from the documentation ranges.

---

## 0. Summary

1. **Two capabilities, two inputs.**
   - **Alert Intelligence** works on actual alerts. It is the existing engine.
   - **Monitoring Intelligence** works on **Defined Alerts**, meaning the
     bank's monitoring configurations: rules, thresholds, severities and
     schedules for each tool. It compares them with the application
     dictionary, the architecture, the inventory and the actual alerts.
2. **Defined Alerts are a new, separate, approved per-country source.** They
   are **not** CMON's classification dictionaries, and the Alert Intelligence
   core never loads them. That separation is structural, not a convention
   (§1.3).
3. **Classification is optional today.** I confirmed this in the code (§1.1).
   Unclassified alerts are grouped and correlated. Correlation uses catalogue
   topology and time only. What correlation **does** require is that the
   component be **mapped in the catalogue**, which is a different thing.
4. **Monitoring Intelligence is a read-only module.**
   - It applies deterministic checks MC-1 to MC-11 first (§2.2). ML comes later
     and only for dynamic baselines and threshold suggestions (§2.3).
   - Every finding carries evidence, confidence, potential business impact,
     missing information and a recommended enhancement (§2.4).
   - There is **no write path** to monitoring tools.
5. **The Phase 1 plan still holds, and becomes more valuable** (§4).
   - Hostname and IP on components let both alerts and definitions resolve to
     components.
   - The common condition dictionary becomes the shared vocabulary for
     comparing definitions across tools.
   - Inventory stays in P4. Until then, coverage checks are limited to
     catalogued components, and that limit is stated on every finding.

---

## 1. Where Defined Alerts sit

### 1.1 What the code does today (confirmed at the branch head)

| Question | Answer | Where |
|---|---|---|
| Does an alert need a dictionary condition to be grouped? | **No.** The grouping key is `(country, resource_id, category)`. "Same condition" uses the condition ID when **both** alerts have one; otherwise it uses token similarity on the normalised title. | `src/cmon/grouping.py:251`, `:312`; `src/cmon/classify.py:121`–`136` |
| What does classification return when no condition matches? | `condition_id = None`, `condition_class = "unknown"`, `cause_hint = "neutral"`. Event type (problem or recovery) comes from the source state or from vocabulary phrases, not from conditions. | `src/cmon/classify.py:82`–`118` |
| Does correlation use conditions? | **No.** Two episodes are linked when all of the following hold. Conditions are not part of it. | `src/cmon/correlation.py:254`–`275` |
| | - both components are mapped in the catalogue; | |
| | - both reach `min_severity`; | |
| | - their activity overlaps within `correlation_window`; | |
| | - a catalogue path of at most `max_hops` exists between them. | |
| Where do conditions matter? | Only to **refine**: | |
| | - the F4 `cause_hint` ranking line; | `src/cmon/correlation.py:521` |
| | - per-condition recovery policy; | `src/cmon/reference.py:1319` |
| | - the M7 missing-information item "a dictionary condition would resolve this". | `src/cmon/intelligence.py:1552` |
| What **is** required for correlation? | **Catalogue mapping.** An unmapped component is never linked: it forms its own situation and is listed as missing information. It stays visible. | `src/cmon/reference.py:1400`; `src/cmon/correlation.py:282`–`284` |

**Conclusion:** Zain's trace is correct. CMON's condition dictionaries are
optional for Alert Intelligence. The Owner's requirement that Defined Alerts
must not be a prerequisite is already met, because Defined Alerts do not exist
in the engine at all.

### 1.2 Terminology: two different "alert dictionaries"

The earlier documents used "Alert Dictionary" for CMON's own knowledge about
conditions. The Owner now uses "Defined Alerts" for the bank's monitoring
configurations. Keeping them separate avoids duplication and confusion.

| Name (proposed) | What it is | Owner of the content | Used by | File |
|---|---|---|---|---|
| **Condition dictionary** (the earlier "Alert Dictionary", KB P1) | CMON's interpretation: conditions, match tokens, class, cause hint, recovery policy; later meaning and actions | CMON knowledge owner per country | Alert Intelligence (optional refinement) **and** Monitoring Intelligence (as the shared vocabulary) | `DICT-*.json` (exists), plus `DICT-<CC>-COMMON` (planned) |
| **Defined Alerts** | The bank's monitoring configuration: what each tool checks, on which target, with which threshold, severity, schedule and state | Monitoring / tooling team per country | **Monitoring Intelligence only** | `<CC>/defined_alerts.json` (new, `cmon.defined_alerts/1`) |

A Defined Alert **may** point to a condition (`condition_id`). That pointer is
optional, and it is what lets CMON compare definitions across tools that name
the same check differently.

### 1.3 Placement and joins

**L2 knowledge layer** (RA §7): a new independent source, Defined Alerts.
- per country, versioned, hash-pinned;
- approval follows the existing three-person pattern, with the monitoring
  team as submitter or validator;
- refused at load if the country does not match.

**Minimal technical record.** Abd defines the business fields.

```json
{"definition_id": "DA-XA-0001", "source": "infra-monitor", "tool_rule_id": "cpu_high_v2",
 "target": {"resource_id": null, "hostname": "xarvhost01.xa.example", "ip": null,
            "group_ref": null},
 "check": {"metric": "cpu_utilisation", "operator": ">", "threshold": 90,
           "unit": "percent", "duration_minutes": 10},
 "severity": "MAJOR", "enabled": true, "schedule": "24x7",
 "condition_id": "COND-COMMON-CPU-HIGH", "last_modified": "2026-05-02",
 "owner_team": "xa-monitoring (synthetic)"}
```

**How a definition resolves to a component.** It uses the **same** lookup as
alerts, RBI §4.1: exact `resource_id`, then alias, then hostname, then IP
address.
- `group_ref` (a tool's host group or template) is expanded only through an
  approved mapping of the group to its members.
- An unresolved target is **never dropped**. It becomes a finding: "definition
  targets an unknown resource" (MC-9).
- Resolution never crosses countries.

**How a fired alert links to its definition**, so that silent and noisy
definitions can be measured:
1. **Exact match.** The alert carries the tool's rule ID as a normal attribute
   (`tool_rule_id`, not a `cmon_` attribute), and `(source, tool_rule_id)`
   matches the definition. This is OBSERVED.
2. **Fallback.** Same `source`, same resolved `resource_id`, same
   `condition_id`. This is INFERRED and lowers confidence.
3. **No match.** The alert is listed as "fired with no known definition". That
   is itself a finding (MC-10) and stays visible.

**Structural independence.**
- The Alert Intelligence core (`src/cmon/`: grouping, lifecycle, correlation,
  briefing, review, workflow) **does not load** `defined_alerts.json`.
- Only the Monitoring Intelligence module reads it, together with the core's
  outputs, which are read-only.
- Acceptance test AC-MI-1 checks that the core's report is byte-identical with
  the file present, absent or refused.

---

## 2. Monitoring Intelligence module

### 2.1 Shape

- **Location:** a read-only module in the side-car (RA §7.1). It is **not**
  in the decision core.
- **Inputs:**
  - Defined Alerts;
  - the catalogue (components, applications, criticality, dependencies,
    `monitored_by`);
  - condition dictionaries;
  - actual alerts and episodes over an observation window;
  - heartbeats and source intervals;
  - P3 change calendar and application review profiles, as operational
    context.
- **Output:** a per-country **findings report** (JSON, plus an export for the
  monitoring team's own change process).
- **No connector with write rights to any monitoring tool**, and no workflow
  action. Findings never enter the incident workflow, so the approved workflow
  is unchanged.
- **Determinism:** the same inputs and the same observation window give the
  same findings, finding IDs and order.

### 2.2 Deterministic checks first

Each check is a pure function with defaults that are approved per country and,
where relevant, per application. Each check maps to the Owner's categories.

| Check | Owner category | Rule (defaults are proposals) | Confidence basis |
|---|---|---|---|
| **MC-1** | Missing coverage | A catalogue component with **no enabled definition** resolving to it. Ordered by application criticality. | HIGH if Defined Alerts cover every tool in the component's `monitored_by`; MEDIUM if some tools are not exported; LOW if `monitored_by` is empty |
| **MC-2** | Missing dependency monitoring | A provider on a **critical or customer-facing** application's dependency path (`transitive_providers`) with no enabled definition. A `load_balanced_by` target or redundancy group (K-2) with no member-health check is also flagged. | As MC-1 |
| **MC-3** | Inconsistent `monitored_by` | A tool is listed in the catalogue's `monitored_by` but has no definition on that component, or the reverse | HIGH (both are approved files) |
| **MC-4** | Silent definition | Enabled, with **0 matched alerts** in an observation window of at least 90 days, while the source is reporting (no M3 gap) | LOW by default: silence may mean healthy. MEDIUM only together with MC-5. |
| **MC-5** | Ineffective definition | The target had a problem episode of the **same condition class** from another source, or a confirmed incident (L-stream), while this definition did not fire | MEDIUM (OBSERVED episode plus condition match); HIGH with confirmed-incident feedback |
| **MC-6** | Noisy / constantly firing | Matched alerts above the per-application rate (default more than 20 per day), **or** at least 50 % of episodes recover within `transient_max` (flapping) | HIGH (counted). Reason text cites counts and window. |
| **MC-7** | Redundant monitoring | At least 2 enabled definitions from different tools on the same resolved component and the same `condition_id`, whose alerts co-fire in at least 90 % of episodes | MEDIUM. Always a "consolidation candidate", never a removal. |
| **MC-8** | Inconsistent configuration | Peer components (same role in the same application, or the same redundancy group) whose definitions for the same `condition_id` differ in threshold, duration, severity or enabled state | MEDIUM. Differences may be intentional; see missing information. |
| **MC-9** | Outdated or orphan | A definition whose target does not resolve, resolves to a component no longer in the catalogue, or has `last_modified` older than the review age (default 365 days) | HIGH for orphans; LOW for age alone |
| **MC-10** | Undefined firing | Actual alerts with no matching definition (§1.3, step 3) | HIGH |
| **MC-11** | Severity vs criticality misalignment | A definition's severity is below the **expected minimum** for (application criticality × condition class) in an approved `severity_expectations` table. Example: an availability-class check on a customer-facing CRITICAL application defined as WARNING. | HIGH if the table row exists; no finding without a table row |

**Enhancement opportunities.** These are derived from the checks above. One
example: no recovery or OK event is defined, so RECOVERY_VALIDATED can never
apply. Another: there is no heartbeat for a source.

**Threshold vs observed distribution** is deterministic **only** where
observed values exist:
- either a numeric `observed_value` attribute on fired alerts, or a metrics
  feed (SDN-7);
- the rule is: threshold below the observed p50 means "fires in normal
  operation"; no breach in 12 months together with a near-miss share means
  "may be too loose";
- without values, the finding is not raised, and coverage is reported as
  missing information.

### 2.3 What needs ML later (gated as in RA §9)

| Need | Method | Data | Gate |
|---|---|---|---|
| Dynamic, application-specific baselines | Seasonal robust baselines (hour of week), then change-point detection | Metric series (SDN-7), or alert values; at least 8 weeks | Lara's planted-baseline truth; Owner |
| Threshold **suggestions** | Quantiles of the normal-period distribution, per application and season, with an interval. Shown as "suggested range", never applied. | As above, excluding change windows (P3) and incidents | Suggestions back-tested on history: fewer noisy alerts with **no** missed planted incidents |
| Duplicate definitions across tools with different names | Text similarity, then local embeddings (A1) over definition text, proposing `condition_id` mappings for owner approval | Defined Alerts text | Owner approval of each mapping |
| Parsing tool-specific rule expressions into the canonical `check` | SLM drafting (A4-style), offline proposals only | Defined Alerts exports | D7 for real data |
| Blind spots learned from incidents (late first alert, or detected by users first) | Lead-time analysis on confirmed incidents | L-stream feedback plus ITSM outcomes | Label minimums (RA §6) |
| Prioritising findings by expected value | Ranking from accepted or rejected findings | Finding feedback (§2.4) | Owner |

### 2.4 The finding record (read-only)

```json
{"finding_id": "MF-<12 hex of sha256(country, check, subject, definition_ids, window)>",
 "country": "XA", "check": "MC-2", "category": "missing_dependency_monitoring",
 "subject": {"resource_id": "xa-rv-lb-01", "application_ids": ["APP-XA-RV"],
             "definition_ids": []},
 "evidence": [{"label": "OBSERVED", "text": "xa-rv-app-01 -[load_balanced_by]-> xa-rv-lb-01 (catalogue XA-CAT-2)", "refs": ["XA-CAT-2"]},
              {"label": "OBSERVED", "text": "No enabled definition resolves to xa-rv-lb-01 (defined alerts XA-DA-3)", "refs": ["XA-DA-3"]}],
 "confidence": {"level": "MEDIUM", "basis": "Defined Alerts exported for 2 of 3 tools in monitored_by"},
 "business_impact": {"label": "DERIVED", "text": "Potential: APP-XA-RV is CRITICAL and customer-facing; 2 business services depend on it. Actual customer impact is not assessed."},
 "missing_information": ["Defined Alerts for tool 'net-monitor' not provided"],
 "recommendation": {"kind": "add_monitoring", "text": "Consider a member-health check on xa-rv-lb-01. Existing configurations are unchanged; apply only through the monitoring team's change process."},
 "operational_context": ["No planned change overlaps the window (changes XA-CHG-1)"],
 "window": {"from": "2026-09-01T00:00:00Z", "to": "2026-11-30T00:00:00Z"},
 "versions": ["XA-CAT-2", "XA-DA-3", "DICT-XA-COMMON-1"]}
```

**Rules**
- **All five required fields are always present.** These are evidence,
  confidence, business impact, missing information and recommendation.
  `missing_information` may be empty only if every input the check uses was
  present.
- **`business_impact` is "potential", derived from criticality, services and
  flows.** It never claims customer impact. The R9.9 evidence-gated customer
  impact rule is unchanged, and forbidden phrases are checked.
- **The recommendation preserves existing configurations.**
  - Allowed `kind` values: `add_monitoring`, `review_threshold`,
    `align_severity`, `consolidation_candidate`, `review_definition`,
    `add_recovery_event`.
  - "Delete" and "disable" are never recommended. The strongest wording is
    "review for retirement".
- **Operational context is cited when present:** planned changes (P3),
  application review profiles and maintenance schedules. A silent-definition
  check is suppressed into missing information when the window is shorter
  than the minimum.
- **Feedback on findings (later, optional).** Accepted or rejected findings
  would reuse `cmon.feedback/1` with a new kind `monitoring_finding`. That is
  an Owner decision. Until then the report is simply re-run.

---

## 3. Changes to the architecture, roadmap and criteria

### 3.1 Diagram (RA §7.2), additions only

| Layer | Addition | Status / type |
|---|---|---|
| L2 | **Defined Alerts** (per country, approved by the monitoring team) | New; rules (data) |
| L2 | **severity_expectations** table (approved) | New; rules (data) |
| L5 | **Monitoring Intelligence checks MC-1 to MC-11** | New; rules |
| L5 | **Baselines and threshold suggestions** | New; AI, later |
| L7 | **Monitoring findings report and export** | New; read-only |

**Arrows to draw**
- Defined Alerts → MI module.
- Core outputs (alerts, episodes, statistics) → MI module, dotted (read-only).
- Catalogue, dictionaries and change calendar → MI module, dotted.
- MI module → findings report.

**Arrows that must NOT exist**
- Defined Alerts → L3 core.
- MI module → L0 sources or tools: no write path.
- MI module → L4 workflow.

### 3.2 Roadmap: a small fourth track

**M = Monitoring Intelligence.** It follows the RA §9 table format.

| ID | Item | Depends on | Acceptance criteria |
|---|---|---|---|
| M-1 | Defined Alerts source: schema, loader, resolution through the RBI §4.1 lookup, orphan listing | K-1 (hostname/IP); Abd's business fields | AC-MI-1, AC-MI-5, AC-MI-9 |
| M-2 | Structural checks MC-1, MC-2, MC-3, MC-8, MC-9, MC-11, plus the findings report | M-1; K-2 for redundancy checks; the `severity_expectations` table | AC-MI-2, AC-MI-3, AC-MI-4, AC-MI-6, AC-MI-7 |
| M-3 | Behavioural checks MC-4, MC-5, MC-6, MC-7, MC-10, using alert history | M-1; P2 alert archive (L-3, at least 90 days); alert-to-definition link (§1.3) | AC-MI-4, AC-MI-8 |
| M-4 | Threshold vs observed distribution (deterministic) | M-3; `observed_value` attributes or SDN-7 | AC-MI-4, on planted value distributions |
| M-5 | Inventory blind spots: assets in the P4 source with no catalogue component or no definition | K-7 (P4) | AC-MI-4; P4 join rules (RA §10 RQ-1) |
| M-6 | ML: dynamic baselines and threshold suggestions, duplicate detection across tools (shadow) | M-4; SDN-7; SDN-5 | Back-test: suggested ranges cut planted noisy alerts by at least 30 % with 0 missed planted incidents (proposed) |

**Dependencies**
- M-1 and M-2 can run **in parallel** with K, O and L once K-1 exists. M-2
  needs no history and no feedback.
- M-3 needs the P2 archive.
- M-5 waits for P4.
- M-6 waits for metrics.

### 3.3 Acceptance criteria (technical; Abd adds business criteria)

| ID | Criterion |
|---|---|
| AC-MI-1 | **Independence.** Alert Intelligence outputs (groups, group IDs, lead alerts, situations, recommendations, tiers, triggers) are byte-identical with `defined_alerts.json` present, absent or refused at load (100 %). |
| AC-MI-2 | **Read-only.** A static check shows no network or write-capable client in the MI module. The Defined Alerts file hash is unchanged after a run. No workflow or ledger entry is written by MI. |
| AC-MI-3 | **Completeness.** Every finding has evidence (at least 1 reference), confidence with basis, business impact, a missing-information list and a recommendation (100 %). |
| AC-MI-4 | **Accuracy on planted truth (Lara).** For each check, planted defects are found: recall 100 % for MC-1, 2, 3, 8, 9, 10, 11, and at least 0.90 for MC-4 to MC-7 (proposed). Clean controls produce 0 findings. |
| AC-MI-5 | **Country.** 0 cross-country resolutions or findings. |
| AC-MI-6 | **Determinism.** Shuffled inputs give identical finding IDs and order. |
| AC-MI-7 | **Preserve configuration.** No recommendation contains "delete" or "disable" (forbidden-phrase check). No finding claims customer impact. |
| AC-MI-8 | **Operational context.** A planted change window suppresses MC-4 and MC-6 findings inside it, and cites the change. A window shorter than the minimum gives missing information, not a finding. |
| AC-MI-9 | **Nothing dropped.** Every definition appears either as resolved or as an MC-9 orphan. Every fired alert either matches a definition or is an MC-10 item (100 %). |

---

## 4. Impact on Phase 1 and on the KB phases

| Item | Impact |
|---|---|
| **Hostname and IP on components (K-1)** | **Unchanged, and more important.** The same lookup resolves alerts and definitions. Defined Alerts usually target hosts by hostname or IP, so without K-1 most MC checks cannot resolve their target. |
| **Common condition dictionary (`DICT-<CC>-COMMON`)** | **Unchanged, with a second use.** It stays optional for Alert Intelligence. For Monitoring Intelligence it is the shared vocabulary (`condition_id`) that makes MC-5, MC-7, MC-8 and MC-11 comparable across tools. A Defined Alert without a `condition_id` still gets MC-1, MC-2, MC-3, MC-4, MC-6, MC-9 and MC-10. |
| **Causal dictionary content** (possible causes, actions) | Still deferred. Monitoring Intelligence does not need it. |
| **KB phases** | Defined Alerts were not placed in any phase. **Recommended: an independent P1 source** for M-1 and M-2, because they need only the catalogue and the definitions. The behavioural checks (M-3) follow P2 history, context comes with P3, and inventory blind spots (M-5) come with P4. |
| **Inventory at P4** | The Owner lists the Infrastructure Inventory as a Monitoring Intelligence input. Until P4, "missing coverage" means **catalogued** components only. Assets outside the catalogue are invisible to CMON. Each MC-1 finding before P4 carries the missing-information line "inventory not yet available (P4): uncatalogued assets are not assessed". |
| **Approved workflow** | Unchanged. Findings form a separate report and never enter incident records. |

**Gaps found in the current design**
- **G-MI-1:** no Defined Alerts source.
- **G-MI-2:** no link from a fired alert to its definition; `tool_rule_id`
  is needed from the sources.
- **G-MI-3:** no observed values or metrics, which limits threshold checks
  (SDN-7).
- **G-MI-4:** no severity-expectation policy.
- **G-MI-5:** the terminology overlaps between "Alert Dictionary" and
  "Defined Alerts".
- **G-MI-6:** coverage is limited to the catalogue until P4.
- **G-MI-7:** no finding record or report.
- **G-MI-8:** the RA diagram and roadmap lack this track.

---

## 5. Questions for the Owner

| # | Question | Adam's recommendation |
|---|---|---|
| MQ-1 | Adopt the terms **"condition dictionary"** (CMON's interpretation, optional) and **"Defined Alerts"** (the bank's monitoring configuration) as two separate sources? | Yes |
| MQ-2 | Place Defined Alerts as an **independent P1 source**, so structural checks can start early, with behavioural checks after P2? | Yes |
| MQ-3 | Accept that missing-coverage findings cover **catalogued components only** until inventory arrives in P4, stated on every finding? Or bring a minimal asset list forward? | Accept. Keep P4, as you directed. |
| MQ-4 | Who approves the **severity_expectations** table (expected minimum severity by criticality and condition class)? Without it, MC-11 raises nothing. | The monitoring owner validates and the knowledge owner approves |
| MQ-5 | Can the monitoring tools include their **rule ID** on each alert (`tool_rule_id`)? Without it, silent and noisy checks rely on an INFERRED match. | Ask in connector scoping (PR-05) |
| MQ-6 | Should **accepted or rejected findings** be recorded later as feedback (a new kind `monitoring_finding`), or is a re-run report enough? | Report only first |
| MQ-7 | Treat Monitoring Intelligence as a **fourth small track (M)** next to K, O and L, or fold it into Operational Intelligence? | A fourth track: different inputs and different users (the monitoring team) |

*Adam (Lead AI Architect), 2026-12-23. Assessment only. On approval, MQ-1, MQ-2
and the no-write rule become an ADR (Monitoring Intelligence read-only;
Defined Alerts independent of the core). If it isn't in an ADR, it wasn't
decided.*
