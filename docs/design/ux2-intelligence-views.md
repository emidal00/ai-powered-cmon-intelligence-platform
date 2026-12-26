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

**Aligned (UX-3, 2026-12-22).** This version is checked against Adam's sprint-plan §9.10 (W5g)
and Tala's built `dependency_graph` (W8f plus G1–G10), `impact_paths` and `candidates[].why_not`,
read from the T1 and T2 fixture output. §6 records each of my assumptions A-1 to A-8 as confirmed,
corrected or open. The built names win, and the prototype graph now draws from a verbatim copy of
the payload.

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

The graph view reads **only** `situations[].dependency_graph` (Adam, answer 1). The browser
computes no topology: it places nodes by the engine's `layer` and, within a layer, keeps the
payload order (Adam, answer 3).

| Channel | Meaning | Source field |
|---|---|---|
| Column | One column per `layer`: 0 business service, 1 application, 2 and above components (users on the left, infrastructure on the right). Cycle members share a layer. Column headings name the layer | `nodes[].layer` (G7) |
| Row within a column | Payload order, evenly spaced | `nodes[]` order |
| Not-linked column | `layer: null` nodes (`context: "concurrent_unmapped"`, `mapped: false`) sit in a dashed box headed "not linked (M1)", with no edges | `nodes[].context`, `mapped` (G5) |
| Node shape | Circle = component; rounded rectangle = application or business service | `nodes[].kind` (G8 adds `service`) |
| Component label | `id`; below it the role word and score ("leading · 7", "alternative · 5", "symptom · 1"), or "not monitored (M2)", or "not in catalogue (M1)" | `id`, `candidate_role`, `candidate_rank`; score from `candidates[].score` |
| Application or service label | `id` in mono; below it the kind, then criticality and member count ("TIER1 · 9 components") or "customer-facing" | `kind`, `criticality`, `customer_facing`, membership edges |
| Category code in the node | APP, MID, DAT, SER, STO, NET | `nodes[].category` |
| Ring colour | Max severity of the component's groups; **ok green** when `status` is RECOVERY_VALIDATED; muted when NO_ALERT | `status` (built), severity from `groups[]` |
| Ring style | **Dashed** when `status` is RECOVERY_DETECTED, `monitored` is false, or `mapped` is false | `status`, `monitored` (G3), `mapped` |
| Fill | Tinted while the problem is open (DETECTED, ONGOING) | `status` |
| Badge | ✓ green = RECOVERY_VALIDATED; **?** amber = RECOVERY_DETECTED; **M3** amber = the reporting source is silent | `status`; M3 from the missing-information lines (see A-6) |
| Exact state text | `status_reason.text` verbatim: hover title, accessible name, side panel. It already carries the R1.21 texts and never says "healthy" | `status_reason` (G4) |
| Leading halo | Dashed teal ring | `candidate_role: "leading"` (and `leading`) |
| Explains overlay | Selecting a candidate rings every component it explains and dims the other **components** to 35 % (application and service nodes stay readable) | `candidates[].explained` |
| Dependency edge | Curved arrow, "A depends on B" (`from` = dependant, `to` = provider). The operator words of `type` sit next to the arrowhead; the hover title adds `edge_class` ("network edge") | `edges[kind=dependency].type`, `edge_class` (G2) |
| Leading-path edge | Teal, dashed, animated (static under reduced motion): "on the leading candidate's path" | `edges[].on_leading_path` (built). Replaces my earlier "both ends open" rule, which made the browser derive meaning |
| Membership edge | Dotted "part of" line, drawn only from the lowest component layer; the application node states the full count, and its side panel lists every member | `edges[kind=membership]` |
| Serves edge | Arrow from the application to its business service | `edges[kind=serves]` (G8) |
| Impact path | An INFERRED statement row under the graph, verbatim: "Possible impact path (INFERRED, not observed): … This never changes customer impact." | `impact_paths[].statement` (G9) |
| Omitted | "n more components not shown: <reason>" under the graph, only when `omitted.nodes` is not empty | `omitted` (G10) |
| Card meta | `catalogue_ref` · "graph v<graph_version>" · `edge_classes` | G1 |

Rules:
- The graph is per country and per situation. An XB situation has only unmapped nodes and no
  edges (§9.10.2), so it shows the not-linked column alone with the M1 line.
- Nodes are focusable and open the side panel with Enter or Space. The graph's accessible name
  states the country, the snapshot, the graph version and the catalogue reference.
- Mobile: the graph pans sideways inside its card at a minimum width of 880 px (the 1000-unit
  viewBox), with a "Swipe sideways to pan" hint. The page itself never scrolls sideways.
- At the 60-node cap (`graph_max_nodes`) the layout is unchanged; above it the engine has already
  dropped neighbours, and the omitted line says so.

### 2.2 Node side panel

**Component**, in order:
1. role, rank and score (INFERRED);
2. `status_reason` with its own label and refs (OBSERVED, DERIVED or UNKNOWN), verbatim;
3. context: "Neighbour: one hop from the situation, not part of it" (`neighbour`), "On a possible
   impact path only" (`impact_path`), or the M1 sentence (`concurrent_unmapped`);
4. source silence (M3), if any;
5. "Explains n affected components" (DERIVED, names them);
6. "Depends on" and "Depended on by", each with the edge words and `edge_class`;
7. owner team with ownership VERIFIED or NOT VERIFIED (SD-5), or contact UNKNOWN (M9);
8. alert IDs (each opens its evidence) and "See score breakdown".

**Application or service:** name, criticality, customer-facing (DERIVED); `relation` (DERIVED
for `direct`, INFERRED for `dependant`); its member components; the impact path through it
(INFERRED); "Customer impact: UNKNOWN. Nothing in the graph changes customer impact (R9.9)."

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

In the prototype this comparison is a card titled **"Demonstration: two snapshots compared"**,
with a Demonstration tag. It exists only to show the scenario. In the product, "What changed"
appears **only on decision records**, built from `follow_up_review.triggers[]` (code, reason,
`direction`) with "Follow-up review required: <codes>". CMON keeps no earlier reports for an open
situation without a record, and the browser diffs nothing (Adam, Q-U1).

## 3. Cross-source correlation

Two complementary views, both per country.

**Swimlane timeline.** One lane per source. Markers: CRITICAL ◆, other problems ●, recovery
hollow ■ in green. The axis fits the snapshot (9 min at T1, 30 min at T2). A **silence band**
(hatched amber, "not reporting since 09:05 (M3)") runs from a source's last report to `as_of`
when M3 fires. A DERIVED propagation sentence follows the catalogue path, and at T2 notes that
the recoveries follow the same order.

**Source × component matrix ("Which source saw what").** Rows are the situation's components,
columns the sources.
- **Counting is per alert**, from `/api/state` `groups[].alerts[]` (`source`, `severity`,
  `state`), split into problems and recoveries by the engine's classification (in the fixture,
  `snapshot.alert_index[].event_type`; MB-025 is a recovery with no `OK` state, so the browser
  must not guess from state or title). `groups[].sources` alone is not enough, because one group
  can hold alerts from several sources (Adam, Q-U4).
- Each cell shows the problem count tinted by the worst severity, plus "n✓" for recoveries. An
  empty cell is a dot. Hover or focus lists the alert IDs; an aliased alert also shows
  `cmon_observed_resource_id`, the name the tool used (C2 aliases).
- **Beneath it, the engine's own statements verbatim**, never a sentence composed by the
  browser: for the leading component, F5 ("Reported by one source only (stor-mon)", OBSERVED),
  C2 ("Only one source reported a problem on mb-stor-01 (stor-mon)", INFERRED) and C10
  ("array-health reported a recovery ('Array health') at 09:03:00 while the problem on mb-stor-01
  was open", INFERRED); F5 and C2 for the other components in a collapsed section.
- If R16 is used without `/api/state`, Omar adds `alerts[]` to its groups (additive).

## 4. Probable root cause view (Recommendation screen)

| Block | Content | Source |
|---|---|---|
| Recommendation header | Chip, rule ID and version, tier, snapshot | `recommendation`, `explainability.rule`, `review_tier` |
| **Why / Why not lower / What would change it** | Three columns, each with labelled statements | `explainability.why[]`, `why_not[]`, `what_would_change[]` (W8e) |
| Who to contact | INFERRED suggestion; DERIVED ownership; "CMON never calls, pages or notifies anyone" | `contacts` (W8c, api-contracts 2.6) |
| **Recovered CRITICAL checklist** | K0–K6 rows: code, name, evidence, PASS / FAIL / UNKNOWN chip; "Any FAIL or UNKNOWN keeps CALL". At T1: "Not shown: no CRITICAL episode has a linked recovery yet (R14.1)" | `recovery_checks` (W8c) |
| Confidence banner | Engine wording ("moderate rule support"), margin, conflicting codes, sensitivity line | correlation-strategy §3 statements |
| Candidate cards | Names from `features[].name` (built, matching Abd answer 9): F4 "Condition type hint (inferred)", F7 "A dependant started earlier (more than 60 s)"; points always beside the name (R8.3). Rank tag, score, bar, "Explains n", current episode state, F1–F7 rows (code, operator name, label, evidence, points), "Show what it explains" (jumps to the graph overlay) | `candidates[].features[{code, name, points, statement}]`, `explained`, `affected_providers` |
| Why not leading | Collapsed section on each alternative card: the first `why_not` line ("Not leading: 2 point(s) below mb-stor-01") in the summary, the feature-by-feature lines inside, each with its label | `candidates[].why_not` (RCWHY, §9.10.3) |

PASS, FAIL and UNKNOWN chips: PASS green outline; FAIL red outline on a red tint; UNKNOWN amber
dotted. They follow the evidence-label shape rules, so they are never colour alone.

## 5. Predictive and application intelligence (from Adam's roadmap)

Status badges are mandatory: **Approved** (built or decided), **Proposal SDN-n** (awaiting
Owner), **Concept**.

| Panel | Design | Status |
|---|---|---|
| Recurrence watch (PI-1) | Shows `forecast.recurrence_watch[].statement` (DERIVED, code RWATCH) verbatim, with a bar against `threshold_count` + 1 and a chip for `status` (`below`, `next_exceeds`, `exceeded`, `window_closed`). Until PI-1 is in the payload (not in the fixture yet), the prototype shows "2 alerts; follow-up when more than 3 in 30 min (profile RP-XA-MB v1)". T8 fires only when the count **exceeds** the threshold, so reaching 3 never reads as fired (Abd F-4, §9.8); DERIVED | Approved data (R12.28); display optional (N4) |
| Application health (AH-1) | Per application: HEALTHY, DEGRADED, IMPAIRED, UNKNOWN with reasons. Shown **next to** customer impact, never merged with it; UNKNOWN shown as it is | Proposal (SDN-10), Phase A |
| Blast radius (AH-2) | The graph's explains overlay extended to transitive dependants and services, each marked "affected (own episode)", "may be affected (INFERRED)" or "no problem evidence" | Proposal, Phase A |
| Baseline line (AH-3) | "Alert volume 6× its usual Tuesday 09:00 level (baseline BL-… v3)", or "baseline expired" (UNKNOWN) | Proposal, Phase B |
| Recurrence outlook (PI-2, P1) | Its own panel: `statement` (FCAST, "Forecast, not observed: …") verbatim, probability, horizon, base rate (`episodes` over `coverage_hours`), `naive_recent` and `method`. `insufficient_history` shows its UNKNOWN statement ("needs 7 days of history; have 0 h 35 min"), which is what the demonstration reads. **Hidden** until PI-2 passes Lara's synthetic accuracy gate; **never** on the executive view | **Approved (SDN-11)**; built hidden |
| Early warning (P3) | "Storage latency WARNING usually precedes pool exhaustion within 15 min (PR-XA-7 v1)": the rule, its precision and lead time, INFERRED | Proposal, Phase D |
| Capacity (P2) | Not designed: needs a metrics feed (SDN-7) | Deferred |

None of these panels changes a recommendation, tier, trigger, graph colour or customer impact
(roadmap principles 1, 5 and 8).

## 6. Alignment with §9.10 and the built graph (A-1 to A-8)

| # | I assumed (UX-2) | Built or decided | Result and design change |
|---|---|---|---|
| A-1 | A per-situation graph payload `nodes[{resource_id, …}]`, `edges[{from, to, type, catalogue_ref}]`; scope = situation components plus direct unmonitored providers | `dependency_graph {graph_version, catalogue_ref, edge_classes, leading, nodes[], edges[], affected_applications[], impact_paths[], omitted}`. Nodes use `id` and `kind` (component, application, service). Scope = situation components, one-hop providers **and** dependants, applications, services, and concurrent unmapped resources | **Corrected.** The prototype now reads `id`, `kind` and `context`, and draws application and service nodes and the not-linked column. `catalogue_ref` is top-level, not per edge |
| A-2 | Node state comes from `episodes[]`, not duplicated in the graph | The graph carries `status` (episode state, RECOVERY_ONLY or NO_ALERT) and a labelled `status_reason` | **Corrected.** The graph view uses `status` and `status_reason` directly. See finding UX3-1 on the evidence IDs |
| A-3 | Edge `type` names from the catalogue, in operator words | Confirmed, plus `edge_class` (edge classes v1) and `kind` (dependency, membership, serves) | **Confirmed and extended.** Type words on the arrow; `edge_class` in the hover title and side panel |
| A-4 | The browser computes layout by dependency depth | The engine sets `layer` (SCC-condensed); the browser only spaces nodes within a layer, in payload order | **Corrected.** No depth computation in the browser. My UX-2 graph had placed nodes by hand |
| A-5 | `explained` and `affected_providers` stay on each candidate | Present | **Confirmed.** The explains overlay is unchanged |
| A-6 | Structured silence `{source, resource_id, last_report, expected_interval}` | No raw heartbeats. `heard` per node, plus the M3 lines; `source_activity[…]` only if N2 is picked (Adam, answer 7) | **Open, design adjusted.** At T2 `heard` is still `true` for mb-svc-accounts and mb-svc-payments (they alerted inside the window), so `heard` cannot drive the M3 badge. The badge and the silence band keep using the M3 lines. If N2 is picked, `source_activity` replaces this |
| A-7 | "What changed since T1" from the comparator, or two reports | No stored baseline without a record (Adam, Q-U1) | **Corrected.** "What changed" appears only on records, from `follow_up_review.triggers[]`. The T1→T2 card is labelled "Demonstration: two snapshots compared" |
| A-8 | F8 "lag consistent with profile" if C3 lands | C3 and F8 deferred; instead `candidates[].why_not` (RCWHY), C13 and `features[].name` | **Corrected.** No F8 row. Each alternative card has a "Why not leading" section with the engine's `why_not` lines verbatim. C13 appears with the conflicts when it fires (not in the base demonstration). Feature names match `features[].name` exactly |

**Finding UX3-1 (resolved by Adam, Q-U5; Tala is building it).** For RECOVERY_VALIDATED,
`status_reason.text` becomes "Recovery confirmed by evidence: <ids>", where `<ids>` is the
episode's `recovery_alert_ids` followed by its `evidence_refs`, deduplicated. `refs` holds the
same IDs, then the policy refs. The panel reads `status_reason` only and never fetches evidence
from `episodes[]`. The prototype still shows the merged text until Tala's change lands.

**Finding UX3-2 (presentation note).** The only built impact path in the base demonstration is
`mb-stor-01 → APP-XA-MB → BS-XA-MOBILE`, because mb-stor-01 is itself a member of the
application. It is correct, but short; longer paths appear when the leader sits outside the
application (G9).

## 7. Questions for Adam (all answered)

- **Q-U1** No snapshot comparison without a record. "What changed" is record-only, from
  `follow_up_review.triggers[]` (see A-7).
- **Q-U2** The graph is capped at `graph_max_nodes = 60`, with `omitted`.
- **Q-U3** M3 lines; `source_activity` only with N2 (see A-6).
- **Q-U4** The matrix counts per alert from `groups[].alerts[]`, with the engine's F5, C2 and
  C10 statements verbatim (see §3).
- **Q-U5** The engine adds the evidence IDs to `status_reason` (see UX3-1).
- **Q-U6** Every trigger has a `direction`; T6 is `increase`, meaning "a change that needs
  review". Banner: `decrease` gives "Lower than at approval"; anything else, including a missing
  `direction` until Omar's field lands, gives "Changed since approval". It never says "higher".

— Nour (Design)
