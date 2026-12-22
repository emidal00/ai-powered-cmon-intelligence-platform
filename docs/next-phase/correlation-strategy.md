# Cross-source correlation and root-cause ranking

Package v2, after sponsor decision. Owner: Architect. Status: **design for
Sprint 1 minimum viable implementation** (see [sprint-plan.md](sprint-plan.md)).
Decision record: [ADR-010](adr/ADR-010-topology-correlation-transparent-scoring.md).

This is a transparent, rule-based method. It uses the application catalogue
([application-dependency-model.md](application-dependency-model.md)) and the
dictionaries ([application-dictionary-schema.md](application-dictionary-schema.md)).
No model is involved. There is no labelled operational data yet that would
justify a learned model, and the sponsor asked for explainable recommendations.

## 1. Terms

| Term | Meaning |
|---|---|
| Problem group | An `AlertGroup` with at least one `PROBLEM` or `UNCLASSIFIED` alert. Its *activity interval* is [first problem alert, last problem alert]. Recovery alerts do not extend it. |
| Component of a group | `catalogue.component(country, resource_id)`. `None` if the resource is not in that country's catalogue (*unmapped*). |
| Dependency edge | `from → to` means *from depends on to* (consumer → provider). Failures propagate from provider to consumer. |
| Deeper / "upstream in the failure chain" | A provider is deeper than its consumers. The deepest affected component is the one with no affected providers. This document avoids the words upstream and downstream elsewhere because teams use them in opposite senses. |
| Situation | A set of problem groups in **one country** that CMON believes may be one operational problem. Every group (including recovery-only and unmapped groups) is in exactly one situation. Many situations have one group. |
| Candidate | A mapped component with at least one problem group in a situation. |

## 2. Building situations

### 2.1 Eligibility
A problem group takes part in topology correlation only when all hold:
1. Its component is mapped (unmapped groups cannot be placed in the topology).
2. Its max problem severity ≥ `min_severity` (default `WARNING`). INFO groups,
   such as a certificate-expiry notice, would otherwise be pulled into every
   situation on the same component.

Groups that are not eligible (recovery-only groups, unmapped groups and INFO
groups) each form a single-group situation.

### 2.2 Link rule
Two eligible groups `g`, `h` are **linked** when all of these hold:

| # | Condition | Default |
|---|---|---|
| L1 | Same country. This is structural: correlation runs inside one country partition, and the catalogue is per country (section 6). | — |
| L2 | Activity intervals come within `correlation_window` of each other: `g.first ≤ h.last + W` and `h.first ≤ g.last + W`. | W = 10 min |
| L3 | Same component, **or** a directed dependency path from one component to the other of at most `max_hops` edges in the catalogue. Intermediate components do not need to be alerting. | max_hops = 2 |

A situation is a connected component of the link graph. It is computed with
union-find over groups sorted by `(problem_first_seen, group_id)`, and the
result does not depend on input order.

Each link is recorded as `(group_a, group_b, path)` with the catalogue path, so
the briefing can say "jo-mb-pay-svc → jo-mb-db01 (stores_in), catalogue JO v3".
A link is `DERIVED` (computed from catalogue edges and timestamps). What the
link *means* (that they are the same problem) is `INFERRED`.

### 2.3 Situation identity and span
- `situation_id = "SIT-" + sha256(country + "\x1f" + "\x1f".join(sorted(group_ids)))[:12]`.
- Situations are listed by `(recommendation priority, first problem time, situation_id)`.
- Transitive linking can chain across a long period. Sprint 1 does **not** split
  situations automatically. If a situation spans more than
  `max_situation_span` (default 60 min), the report adds a `DERIVED`
  observation "long-running situation, consider whether it is more than one
  problem" and puts the situation in review tier C.

## 3. Ranking probable root-cause candidates

Run for every situation. With one candidate, the report says "single affected
component; ranking not informative" and skips the scoring.

### 3.1 Sets used (per candidate `c`)
- `A` = affected components in the situation, excluding `c`.
- `providers*(c)`, `dependants*(c)` = transitive providers and consumers of `c`
  in the **whole country catalogue** (BFS with a visited set, so cycles are safe).
- `affected_providers(c) = providers*(c) ∩ A`
- `explained(c) = dependants*(c) ∩ A`

### 3.2 Features and default points

| ID | Feature | Points | Statement shown (label) |
|---|---|---|---|
| F1 | **Deepest affected**: `affected_providers(c)` is empty | +3 | "No affected component that c depends on (catalogue JO v3)" (INFERRED) |
| F2 | **Explains others**: `min(|explained(c)|, 3)` | +0…+3 | "4 affected components depend on c: …" (INFERRED) |
| F3 | **Earliest**: c's first problem alert ≤ situation's first problem alert + `lead_tolerance` (60 s) | +2 | "First problem at 09:00:00, the earliest in the situation" (DERIVED) |
| F4 | **Condition-class hint** (from the dictionary): +1 if any of c's conditions has hint `cause`; −1 if all of c's classified conditions have hint `symptom`; otherwise 0 | +1 / 0 / −1 | "Volume latency is a latency condition, usually a symptom-type signal (DICT-JO-MB v3)" (INFERRED) |
| F5 | **Corroborated**: ≥ 2 distinct sources reported a problem on c | +1 | "Reported by db-monitor and apm-agent" (OBSERVED) |
| F6 | **Highest severity**: c's max problem severity equals the situation's max | +1 | "CRITICAL, the highest in the situation (MB-005)" (OBSERVED) |

The score is the sum, within the range −1 to 11. The weights live in
`CorrelationConfig.weights`, and the report prints every feature with its
points so an operator can recompute the score by hand.

Why these features, and why in this order of weight:
- Topology (F1, F2) is the strongest available signal. A failure in a
  provider explains failures in its consumers, but not the reverse.
- Time (F3) helps, but clocks differ between tools and polling intervals delay
  detection, so it gets less weight than topology and a 60-second tolerance.
- Class hints (F4) are a weak prior ("pool exhausted" is more often a cause
  than "5xx errors"). They are ±1 so they can break ties but never outvote the
  topology.
- Corroboration (F5) and severity (F6) mostly say "this is real", not "this
  is the cause", so they get 1 point each.

### 3.3 Order and tie-break (deterministic)
Sort candidates by `(-score, -len(explained), first_problem_at, resource_id)`.
Rank 1 is the **leading candidate**.

### 3.4 Roles

| Role | Rule |
|---|---|
| `leading` | Rank 1. |
| `alternative` | Not rank 1, and either F1 applies (an independent deepest branch) or `score ≥ leading score − alternative_margin` (default 2). |
| `probable_symptom` | In `dependants*(leading)` and not an alternative. Shown as "probable symptom of <leading>". |
| `unexplained` | None of the above: affected, but does not depend on the leading candidate. Always produces a conflicting-evidence statement. |

### 3.5 Confidence wording
This is never a probability, and never phrased as fact. The heading is always
**"Probable root cause candidates (INFERRED, not a verified cause)"**.

| Condition (margin = leading score − second score) | Wording |
|---|---|
| One candidate | "Single affected component; ranking not informative." |
| margin ≥ `strong_margin` (3) and no conflicting evidence against the leading candidate | "Leading candidate with strong rule support." |
| margin 1–2, or any conflicting evidence against the leading candidate | "Leading candidate with moderate rule support; check the alternatives." |
| margin 0 | "No single leading candidate: tie between X and Y (listed in tie-break order)." |

Forbidden phrases in any output: "root cause is", "caused by" (as a
statement), "confirmed cause", "customer impact confirmed". A test scans
rendered output for them.

## 4. Supporting and conflicting evidence

Supporting evidence for a candidate = its features with positive points, plus
these unscored `DERIVED` notes when they hold:
- **Recovery order**: c recovered before the components that depend on it.
- **Propagation order**: c's dependants started after c, in dependency order.

Conflicting evidence, generated per candidate (all labelled with their basis):

| # | Generated when | Example |
|---|---|---|
| C1 | F4 = −1 (symptom-type class) | "Volume latency is usually a symptom-type signal." |
| C2 | Single source on the leading candidate | "Only storage-mon reports jo-dc1-san02." |
| C3 | Timing contradicts topology: a dependant of c started more than `lead_tolerance` **before** c | "jo-mb-db01 alerted 5 min before its provider jo-dc1-san02." |
| C4 | An alternative explains some of the same affected components | "jo-mb-gw01 also depends on jo-dc1-sw03 (packet loss); its errors are consistent with either candidate." |
| C5 | An `unexplained` component exists | "jo-x is affected but does not depend on the leading candidate." |
| C6 | A dependant of c has a recovery event **earlier** than c's first recovery event, or c has no recovery while a dependant has one | "jo-mb-pay-svc recovered at 09:22; jo-x, which it depends on, has no recovery event." |
| C7 | Higher severity is on another candidate | "Highest severity is on jo-mb-db01 (CRITICAL), not on the leading candidate (MAJOR)." |
| C8 | A dependency cycle joins affected components | "jo-a and jo-b depend on each other; topology cannot order them." |

## 5. Missing information

Generated from data, never hand-written per scenario. Each item is labelled
`UNKNOWN` and says what would resolve it.

| ID | Generated when | Text pattern |
|---|---|---|
| M1 | A same-country **unmapped** group overlaps the situation in time (window W) | "jo-mb-lb09 is not in the JO catalogue; it alerted at 09:04 and can be neither linked nor ruled out." |
| M2 | A direct provider of an affected component has `monitored_by = []`, or no alert and no heartbeat from any source in [situation start − W, as_of] | "jo-mb-auth-svc depends on jo-mb-cache01, which has no monitoring data." |
| M3 | A source that reported a problem in the situation has no heartbeat or alert on that resource within `2 × expected_reporting_interval` before as_of | "apm-agent last reported on jo-mb-pay-svc at 09:10." |
| M4 | An affected application is customer-facing and none of its configured customer-impact evidence fields is present | "Customer impact UNKNOWN: no business_txn_failure_rate or journey_probe_failed field on any alert." |
| M5 | An episode has no recovery event | "No recovery event for jo-mb-gw01 upstream 5xx errors; quiet since 09:06:30. Quiet alone does not prove recovery." |
| M6 | An episode is blocked in `RECOVERY_DETECTED` | "Recovery of jo-dc1-san02 needs confirmation from a second source (policy: application TIER1)." |
| M7 | A problem condition matched no dictionary condition | "No dictionary condition for 'High CPU usage' on jo-batch-srv07 (APP-JO-BATCH has no dictionary); condition class unknown." |
| M8 | A component maps to an application with no dictionary, or the situation contains a dependency cycle | as text |

## 6. Country segregation in correlation

- The pipeline partitions alerts and heartbeats by country **before**
  grouping. `build_situations` receives one country's groups and one country's
  `ReferenceData`, and raises `ValueError` if any group's country differs.
- Catalogue lookups are keyed `(country, resource_id)`. The catalogue loader
  rejects any entity or edge whose country differs from the file's country.
  A cross-country edge therefore cannot exist.
- M1 looks only at unmapped groups in the same country.

## 7. Configuration (defaults)

| Parameter | Default | Notes |
|---|---|---|
| `correlation_window` | 10 min | Longer than the 5-min grouping window, because propagation through 3–4 layers takes minutes. |
| `max_hops` | 2 | Allows one silent intermediate component. |
| `min_severity` | WARNING | Open decision D19. |
| `lead_tolerance` | 60 s | Clock skew and polling allowance. |
| `weights` | F1 3, F3 2, F4 +1/−1, F5 1, F6 1 | F2 cap 3. Open decision D18. |
| `alternative_margin` | 2 | |
| `strong_margin` | 3 | |
| `max_situation_span` | 60 min | Flag only, no split. |

Every report prints the configuration and the reference-data versions it used.

## 8. Worked example: the synthetic mobile banking scenario

The input is in [sprint-plan.md, section 6](sprint-plan.md#6-demonstration-scenario-synthetic-mobile-banking).
The expected results below come from applying the defaults. The scenario
code contains no root-cause label.

Situation S1 (JO) links 7 components: jo-dc1-san02, jo-mb-dbhost01,
jo-mb-db01, jo-mb-pay-svc, jo-mb-auth-svc, jo-mb-gw01 and jo-dc1-sw03.

| Rank | Candidate | F1 | F2 | F3 | F4 | F5 | F6 | Score | Role |
|---|---|---|---|---|---|---|---|---|---|
| 1 | jo-dc1-san02 (storage) | 3 | 3 (5 explained) | 2 | −1 (latency) | 0 | 0 | **7** | leading |
| 2 | jo-mb-db01 (database) | 0 | 3 (3) | 0 | 1 (resource_exhaustion) | 1 | 1 | **6** | alternative (within margin) |
| 3 | jo-mb-dbhost01 (OS) | 0 | 3 (4) | 0 | 1 (resource_saturation) | 0 | 0 | 4 | probable symptom of san02 |
| 4 | jo-dc1-sw03 (network) | 3 | 1 (1) | 0 | 0 (connectivity) | 0 | 0 | 4 | alternative (independent branch) |
| 5 | jo-mb-pay-svc | 0 | 1 | 0 | −1 | 1 | 0 | 1 | probable symptom |
| 6 | jo-mb-auth-svc | 0 | 1 | 0 | −1 | 0 | 0 | 0 | probable symptom |
| 7 | jo-mb-gw01 | 0 | 0 | 0 | −1 | 0 | 0 | −1 | probable symptom |

dbhost01 and sw03 tie at 4. dbhost01 ranks higher because it explains more
components (4 against 1). The margin is 1, so the wording is "Leading
candidate with moderate rule support; check the alternatives".

- Supporting evidence for san02: F1, F2, F3, plus the recovery-order note
  (san02 recovered at 09:18, before db01 at 09:21 and pay-svc at 09:22).
- Conflicting evidence against san02: C1 (latency is symptom-type), C2 (single
  source), C4 (sw03 also explains gw01) and C7 (CRITICAL is on db01).
- For dbhost01, C6 fires: db01 and pay-svc, which depend on it, recovered at
  09:21 and 09:22, but dbhost01 has no recovery event. This is correct
  behaviour, because it is an open question the analyst should see.

### Variants QA must run to show the result is not hardcoded

| Variant | Change | Expected leading candidate |
|---|---|---|
| V1 | Remove the san02 alerts (MB-001, MB-003, MB-022) | jo-mb-dbhost01, score 9 (F1 3, F2 3, F3 2, F4 1) |
| V2 | Move the san02 problem alerts to 09:08 and 09:10 | Tie at 6 between jo-mb-dbhost01 and jo-mb-db01. dbhost01 is listed first by tie-break, and the wording is "No single leading candidate". san02 gets C3 (its dependants alerted first). |
| V3 | Remove the jo-mb-gw01 → jo-dc1-sw03 edge from the catalogue | sw03 becomes a separate situation. S1 no longer lists it. |
| V4 | Shuffle input order, 20 seeds | Byte-identical report. |
| V5 | Same resource IDs and times under country IQ, with no IQ catalogue | All IQ groups unmapped, no IQ situation links, and no IQ data in any JO situation. |

## 9. Known failure modes (accepted for this delivery)

| Failure mode | Effect | Why acceptable now / mitigation |
|---|---|---|
| Catalogue incomplete or stale | Missing links (an under-sized situation) or wrong ranking | Unmapped components are reported (M1, M2), not guessed. Catalogue freshness is a production decision (D20). |
| Shared infrastructure (SAN, core switch) | The deepest shared component scores high in many situations. Unrelated consumers can be linked if they alert at the same time. | Shown as INFERRED with alternatives. The analyst decides. A blast-radius view is future work. |
| Clock skew > 60 s between tools | F3 can be wrong, and C3 can fire spuriously | Low weight. Tolerance is configurable. Ingest time is recorded in production. |
| Silent root cause (the failing component sends no alerts) | The deepest *alerting* component leads instead | M2 lists silent providers of affected components. max_hops = 2 still links across one silent component. |
| Class hints are coarse | The wrong hint biases ties | ±1 only. Overrides need approval and are printed. |
| Transitive chaining in alert storms | Large situations | Span flag, tier C. Splitting is future work, after pilot data. |
| Weights are hand-set | Ranking quality unknown on real data | The weights are printed and configurable. A precision study needs approved feedback with confirmed root causes (R5, pilot). |
| A cause outside the catalogue scope (change, external provider) | Not ranked at all | Out of scope. Change-calendar input is future work. |
