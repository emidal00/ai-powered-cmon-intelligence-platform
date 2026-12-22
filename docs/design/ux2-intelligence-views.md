# UX-2: intelligence views (correlation, dependency mapping, probable root cause, predictive)

Author: Nour (Design). Date: 2026-12-22. Status: design only, for Owner's verdict. No frontend
build before her approval. The approved workflow steps are unchanged: these are read-only views.

Prototype: [`prototype/index.html`](prototype/index.html), screens **Situation investigation**
and **Recommendation**, with the new **T1 · 09:08:30 / T2 · 09:45:00** snapshot switch.

Data sources I designed against (all synthetic):
- `python -m cmon.mobile_demo --snapshot T1|T2 --country XA --json`, one `report_to_dict`
  payload (api-contracts §2.2, the fixture Adam names for design);
- api-contracts §3 field names (W5f);
- intelligence-roadmap §1, §2 and §4 (W5f proposals);
- Tala's W8e `explainability` block (why, why not, what would change).

**Alignment pending.** Adam's sprint-plan §9.10 (W5g detailed design) and Tala's graph output
(W8f) had not landed when I wrote this. §6 lists exactly what I assumed, so it can be checked
against them in one pass. Where they differ, theirs wins and I update the design.

## 1. Principles for these views

1. **The graph explains; it never decides.** Roles, scores and states come from the engine. The
   UI derives no intelligence (api-contracts CP-4).
2. **INFERRED looks inferred.** Leading candidate, alternatives and probable symptoms always sit
   under "Probable root cause candidates (INFERRED, not a verified cause)". Scores show their
   features, and the confidence wording is the engine's.
3. **Time is a first-class axis.** Correlation is about order and silence as much as topology,
   so every graph has a timeline beside it, and every view can compare two snapshots.
4. **Uncertainty is drawn.** Unmonitored (M2), silent source (M3), unconfirmed recovery (M6) and
   unmapped (M1) each have their own mark, never just an absence.
5. **Predictions are visually separate.** Anything predictive lives in its own panel with its
   base rate and version, and never colours the graph or the recommendation (roadmap §4).

## 2. Dependency graph (situation scope)

### 2.1 Encoding

| Channel | Meaning | Source field |
|---|---|---|
| Node position | Columns from users (left) to infrastructure (right), by dependency depth | catalogue edges (W8f) |
| Node label | `resource_id`; below it the role and score | `candidates[].resource_id, role, score` |
| Category code in the node | APP, MID, DAT, SER, STO, NET | `groups[].category` / catalogue |
| Ring colour | Max problem severity of the component's open episodes; **ok green** when every episode is RECOVERY_VALIDATED | `episodes[].max_severity, state` |
| Ring style | Solid = problem open; **dashed** = "Recovery reported, not yet confirmed" (RECOVERY_DETECTED) or not monitored (M2) | `episodes[].state`, M2 |
| Fill | Tinted while a problem is open, plain surface otherwise | `episodes[].state` |
| Badge (top-right) | ✓ green = RECOVERY_VALIDATED; **?** amber = RECOVERY_DETECTED; **M3** amber = the reporting source is silent. The badge is only a short mark: the exact R1.21 text is in the legend, the node's hover title, its accessible name and the side panel (Abd F-2) | `episodes[].state`, `blockers[]`, M3 statements |
| Leading halo | Dashed teal ring around the leading candidate | `candidates[role=leading]` |
| Explains overlay | Selecting a candidate draws a solid teal ring on every component it explains and dims the rest to 35 % | `candidates[].explained` |
| Edge | Curved arrow, "A depends on B", labelled with its type (routes via, calls, stores in, runs on) | catalogue edges; `links[].path` uses the same names |
| Hot edge | Animated dashed red when **both** ends have an open problem (static with reduced motion) | `episodes[].state` on both ends |
| Not linked | Text list under the graph: unmapped resources that could be relevant (M1) | M1 statements |

Rules:
- Only the situation's components and their direct unmonitored providers (M2) are drawn, so
  the graph stays readable on a phone.
- The graph is per country and per situation. The XB scope draws no graph when XB-CAT-1 has no
  edges, and says so.
- Nodes are focusable and open the side panel with Enter or Space. The graph has an accessible
  name stating its country and snapshot.
- Mobile: the graph pans sideways inside its card at a minimum width of 700 px, with a "Swipe
  sideways to pan" hint. The page itself never scrolls sideways.

### 2.2 Node side panel

Order: role and score (INFERRED) → episode state (DERIVED), in the exact R1.21 text: "Recovery reported, not yet confirmed", or "Recovery confirmed by evidence" followed by the evidence alert IDs and heartbeat references → "Explains n affected components"
(DERIVED, names them) → owner team and ownership VERIFIED or NOT VERIFIED (SD-5), or contact
UNKNOWN (M9) → source silence (M3) if any → alert IDs (each opens its evidence) → "See score
breakdown".

### 2.3 What the T1 → T2 comparison shows (scenario facts from the engine)

| Component | T1 | T2 |
|---|---|---|
| mb-stor-01 (leading, 7) | problem open | Recovery confirmed by evidence: MB-020 |
| mb-dbhost-01 | problem open | Recovery confirmed by evidence: MB-021 |
| mb-db-01 (alternative, 5) | CRITICAL open | slow query: Recovery confirmed by evidence: MB-022; connection pool: **Recovery reported, not yet confirmed** (MB-023, needs a second source) |
| mb-svc-accounts, mb-svc-payments | problem open | still open; **svc-mon silent since 09:05** (M3, M5) |
| mb-gw-01, mb-app-mobile | problem open | Recovery confirmed by evidence: MB-024, MB-025 |
| mb-net-sw01 (alternative, 4) | WARNING open | ongoing, repeated at 09:23 (MB-026) |
| Recommendation | CALL (Rule 1) | **CALL retained**: K0, K1, K2, K5 FAIL; K3, K4, K6 UNKNOWN |

The "What changed since T1" card lists these as labelled statements. In the product this card
compares the record's baseline with the current report (Adam Q-U1).

## 3. Cross-source correlation

Two complementary views, both per country.

**Swimlane timeline.** One lane per source. Markers: CRITICAL ◆, other problems ●, recovery
hollow ■ in green. The axis fits the snapshot (9 min at T1, 30 min at T2). A **silence band**
(hatched amber, "not reporting since 09:05 (M3)") runs from a source's last report to `as_of`
when M3 fires. A DERIVED propagation sentence follows the catalogue path, and at T2 notes that
the recoveries follow the same order.

**Source × component matrix ("Which source saw what").** Rows are the situation's components,
columns the sources. Each cell shows the problem count, tinted by severity, plus "n✓" for
recoveries. An empty cell is a dot. Selecting a cell opens its alerts. A DERIVED line under it
states what the matrix proves for this scenario: every component was seen by **one source only**
(C2), and array-health's OK on mb-stor-01 conflicts with stor-mon (C10), so corroboration (F5)
would raise confidence. This makes the "moderate rule support" understandable at a glance.

Source fields: `groups[].resource_id, sources, alert_ids, kind`; `alerts[]` (`src`, state);
heartbeat liveness from M3 statements (Adam Q-U3 for structured gaps).

## 4. Probable root cause view (Recommendation screen)

| Block | Content | Source |
|---|---|---|
| Recommendation header | Chip, rule ID and version, tier, snapshot | `recommendation`, `explainability.rule`, `review_tier` |
| **Why / Why not lower / What would change it** | Three columns, each with labelled statements | `explainability.why[]`, `why_not[]`, `what_would_change[]` (W8e) |
| Who to contact | INFERRED suggestion; DERIVED ownership; "CMON never calls, pages or notifies anyone" | `contacts` (W8c, api-contracts 2.6) |
| **Recovered CRITICAL checklist** | K0–K6 rows: code, name, evidence, PASS / FAIL / UNKNOWN chip; "Any FAIL or UNKNOWN keeps CALL". At T1: "Not shown: no CRITICAL episode has a linked recovery yet (R14.1)" | `recovery_checks` (W8c) |
| Confidence banner | Engine wording ("moderate rule support"), margin, conflicting codes, sensitivity line | correlation-strategy §3 statements |
| Candidate cards | Feature names per Abd answer 9: F4 "Condition type hint (inferred)", F7 "A dependant started earlier (more than 60 s)"; points always beside the name (R8.3). Rank tag, score, bar, "Explains n", current episode state, F1–F7 rows (code, operator name, label, evidence, points), "Show what it explains" (jumps to the graph overlay) | `candidates[].features[{code, points, statement}]`, `explained`, `affected_providers` |

PASS, FAIL and UNKNOWN chips: PASS green outline; FAIL red outline on a red tint; UNKNOWN amber
dotted. They follow the evidence-label shape rules, so they are never colour alone.

## 5. Predictive and application intelligence (from Adam's roadmap)

Status badges are mandatory: **Approved** (built or decided), **Proposal SDN-n** (awaiting
Owner), **Concept**.

| Panel | Design | Status |
|---|---|---|
| Recurrence watch | "2 alerts; follow-up when more than 3 in 30 min (profile RP-XA-MB v1)". T8 fires only when the count **exceeds** the threshold, so reaching 3 never reads as fired (Abd F-4, §9.8); DERIVED | Approved data (R12.28); display optional (N4) |
| Application health (AH-1) | Per application: HEALTHY, DEGRADED, IMPAIRED, UNKNOWN with reasons. Shown **next to** customer impact, never merged with it; UNKNOWN shown as it is | Proposal (SDN-10), Phase A |
| Blast radius (AH-2) | The graph's explains overlay extended to transitive dependants and services, each marked "affected (own episode)", "may be affected (INFERRED)" or "no problem evidence" | Proposal, Phase A |
| Baseline line (AH-3) | "Alert volume 6× its usual Tuesday 09:00 level (baseline BL-… v3)", or "baseline expired" (UNKNOWN) | Proposal, Phase B |
| Recurrence forecast (P1) | Probability band with base rate and model version, in its own panel, INFERRED | Proposal, Phase B or D |
| Early warning (P3) | "Storage latency WARNING usually precedes pool exhaustion within 15 min (PR-XA-7 v1)": the rule, its precision and lead time, INFERRED | Proposal, Phase D |
| Capacity (P2) | Not designed: needs a metrics feed (SDN-7) | Deferred |

None of these panels changes a recommendation, tier, trigger, graph colour or customer impact
(roadmap principles 1, 5 and 8).

## 6. Assumptions to check against §9.10 and W8f (alignment checklist)

| # | I assumed | Check with |
|---|---|---|
| A-1 | A per-situation graph payload: `nodes[{resource_id, category, application_id, role, score, monitored:boolean, mapped:boolean}]`, `edges[{from, to, type, catalogue_ref}]` (situation components plus direct unmonitored providers) | Tala W8f |
| A-2 | Node state comes from `episodes[]` (worst open episode per component) and is not duplicated in the graph payload | Tala W8f, Adam §9.10 |
| A-3 | Edge type names are the catalogue's (`routes_via`, `calls`, `stores_in`, `runs_on`), shown in operator wording | Adam §9.10 (C1 typed edges may add `kind`) |
| A-4 | Layout is by dependency depth, computed in the browser and deterministic (stable sort by depth, then `resource_id`) | Adam §9.10 |
| A-5 | `explained` and `affected_providers` stay on each candidate | api-contracts §2.2 (present today) |
| A-6 | M3 silence can be returned as `{source, resource_id, last_report, expected_interval}` | Adam (Q-U3) |
| A-7 | "What changed since T1" uses the follow-up comparator's trigger evaluation where a record exists, otherwise two reports | Adam (Q-U1) |
| A-8 | If C3 lands, F8 "lag consistent with profile" is one more feature row with its profile version | Adam §9.10 |

## 7. Questions for Adam (UX-2)

- **Q-U1** Snapshot comparison: for an open situation with no record yet, can the backend return
  the previous report's key outputs (states, ranking, recommendation) so "What changed" needs no
  client-side diffing?
- **Q-U2** Graph size: what is the largest situation subgraph we should design for (nodes and
  edges)? Above it the design switches to a list grouped by role.
- **Q-U3** Structured silence (A-6) for the M3 band.
- **Q-U4** Is a source × component matrix computable from `groups[]` alone (sources per group),
  or does it need a dedicated field?

— Nour (Design)
