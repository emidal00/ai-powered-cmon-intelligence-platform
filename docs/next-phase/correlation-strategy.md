# Cross-source correlation and root-cause ranking

Package **v2.1** (after the independent BA and QA reviews; see
[reviews/architect-response.md](reviews/architect-response.md)). Owner:
Architect. Decision record: [ADR-010](adr/ADR-010-topology-correlation-transparent-scoring.md).

This is a transparent, rule-based method over the application catalogue
([application-dependency-model.md](application-dependency-model.md)) and the
dictionaries ([application-dictionary-schema.md](application-dictionary-schema.md)).
No model is involved. Expected results for the demonstration are **not** in this
document. They are in the QA-only oracle ([qa-oracle/mobile-banking-oracle.md](qa-oracle/mobile-banking-oracle.md)).

Changes from v2: correlation nodes are episodes, not groups; recovery groups
join their episode's situation; new feature F7; a sensitivity line; "strong"
wording is stricter; new conflict items C9–C11; a shared-infrastructure flag;
missing-information generators narrowed and renumbered; strongly connected
components (SCCs) excluded from F2 and C6; F4 scoped to the situation; the
label rule fixed (section 8).

## 1. Terms

| Term | Meaning |
|---|---|
| Problem group / recovery group | Output of grouping. Problem groups contain PROBLEM and UNCLASSIFIED alerts only. Recovery alerts are always in recovery groups, linked to a problem group or unlinked (sprint-plan, interface I-3). |
| Episode | One condition on one resource over time. It chains problem groups (gap ≤ 30 min). Its *activity interval* is [first problem alert, last problem alert]. |
| Component of an episode | `catalogue.component(resource_id)` in the episode's country, or `None` (unmapped). |
| Dependency edge | `from → to` means *from depends on to* (consumer → provider). Failures propagate from provider to consumer. |
| Situation | A set of groups in **one country** that may be one operational problem. Every group is in exactly one situation. |
| Candidate | A mapped component with at least one problem episode in the situation. |

## 2. Building situations

### 2.1 Eligible episodes
An episode takes part in topology correlation when its component is mapped and
its max problem severity is at least `min_severity` (default WARNING, D19).

### 2.2 Link rule
Two eligible episodes `e`, `f` are linked when all of these hold:

| # | Condition | Default |
|---|---|---|
| L1 | Same country. This is structural: correlation runs inside one country partition. | — |
| L2 | Activity intervals within `correlation_window` W: `e.first ≤ f.last + W` and `f.first ≤ e.last + W` (inclusive) | W = 10 min |
| L3 | Same component, **or** a directed catalogue path of at most `max_hops` edges between their components, in either direction. Intermediate components need not be alerting. | max_hops = 2 |

Situations are the connected components of the link graph, computed by
union-find over episodes sorted by `(first problem time, first group_id)`.
Then the remaining groups are placed:
- **Linked recovery groups** join the situation of their episode.
- **Unlinked recovery groups** join the situation that holds an eligible
  episode on the same `(country, resource_id)` whose activity interval is
  within W of the recovery, choosing the earliest such situation. Otherwise
  they form their own situation.
- **Ineligible episodes** (unmapped, or below `min_severity`) each form their
  own situation, with their recovery groups.

Each link records `(episode_a, episode_b, path)`. The link is DERIVED and cites
the catalogue version. What the link means (that it is one problem) is
INFERRED.

### 2.3 Identity, span and shared infrastructure
- `situation_id = "SIT-" + sha256(country, sorted group_ids)[:12]`. This is
  content-addressed and changes when membership changes.
- `situation_key = country + ":" + anchor alert ID of the earliest problem
  group`. This is stable across new alerts, and the ledger references it
  (QA-D-27). When two situations merge, the merged situation keeps the
  earliest key, and the ledger records the absorbed key.
- **Long-running:** span > `max_situation_span` (60 min) gives a DERIVED
  observation and review tier C. There is no automatic split.
- **Shared-infrastructure link** (QA-D-14): if two candidates in the situation
  share no application, and are connected only through paths that pass
  through one component whose `application_ids` has ≥ 2 entries, the situation
  gets the DERIVED observation "applications A and B are linked only through
  shared infrastructure X; X ranks high by construction". This adds conflict
  item C5 on X and gives tier C. Groups are **not** split. See
  "Unresolved disagreements" in the response.

## 3. Ranking probable root-cause candidates

With one candidate: "Single affected component; ranking not informative",
and no score.

### 3.1 Sets (per candidate c)
- `A` = affected components in the situation, other than c.
- `providers*(c)` and `dependants*(c)` = transitive providers and consumers in
  the whole country catalogue (BFS with a visited set).
- `scc(c)` = the strongly connected component of c (its cycle members).
- `affected_providers(c) = (providers*(c) ∩ A)`, where cycle members count as
  providers of each other, so no member of a cycle gets F1 from the cycle.
- `explained(c) = (dependants*(c) ∩ A) − scc(c)` (QA-D-33).
- `first(c)` = the earliest problem time over c's episodes **in this
  situation**. `conditions(c)` = c's episode conditions in this situation
  (QA-D-23).

### 3.2 Features and points (defaults; D18)

| ID | Feature | Points | Statement (label) |
|---|---|---|---|
| F1 | Deepest affected: `affected_providers(c)` empty | +3 | "No affected component that c depends on (catalogue XA-CAT-1)" (DERIVED) |
| F2 | Explains others: `min(|explained(c)|, 3)` | 0…+3 | "6 affected components depend on c: …" (DERIVED) |
| F3 | Earliest: `first(c) ≤ situation first + lead_tolerance` (60 s, inclusive) | +2 | "First problem 09:00:00, the earliest" (DERIVED) |
| F4 | Class hint over `conditions(c)`: +1 if any hint is `cause`; −1 if every classified condition is `symptom`; else 0 | +1/0/−1 | "read latency is usually a symptom-type signal (DICT-XA-MB v1)" (INFERRED) |
| F5 | Corroborated: ≥ 2 distinct sources reported a problem on c | +1 | "Reported by db-mon and apm-agent" (OBSERVED) |
| F6 | Highest severity: c's max problem severity equals the situation's max | +1 | "CRITICAL, the highest (MB-009)" (OBSERVED) |
| **F7** | **Starts after a dependant**: some member of `explained(c)` has its first problem more than `lead_tolerance` before `first(c)` | **−2** | "mb-dbhost-01 alerted 4 min before c, which it depends on" (DERIVED) |

F7 comes from BA-27: dependency position alone does not imply cause. A
provider whose problem begins after its dependants' problems is penalised, but
not excluded, because it can still be a cause hidden by detection delay.

Score = the sum, in the range −3 to 11. The report prints every feature with
its points.

### 3.3 Order and tie-break
`(-score, -len(explained), first(c), resource_id)`. Rank 1 is the leading
candidate. Resource ID is used only when everything else ties, so renaming can
reorder only fully tied candidates (BA H-4).

### 3.4 Roles

| Role | Rule |
|---|---|
| `leading` | Rank 1 |
| `alternative` | Not rank 1, and either F1 applies (an independent branch), or `score ≥ leading − alternative_margin` (2). An alternative that depends on the leading candidate is shown as "alternative (depends on the leading candidate; may be its symptom or an independent fault)". |
| `probable_symptom` | In `dependants*(leading)` and not an alternative. Shown with the earlier provider problem it depends on. |
| `unexplained` | Anything else. Produces C5. |

If there is no alternative, the report says "No alternative candidate under
the configured rules".

### 3.5 Confidence wording
The heading is always **"Probable root cause candidates (INFERRED, not a
verified cause)"**.

| Condition (margin = leading − second) | Wording |
|---|---|
| One candidate | "Single affected component; ranking not informative." |
| margin ≥ 3 **and** no conflicting evidence against the leading candidate **and** leading F2 ≥ 2 (QA-D-13) | "Leading candidate with strong rule support." |
| margin 1 or more otherwise | "Leading candidate with moderate rule support; check the alternatives." |
| margin 0 | "No single leading candidate: tie between X and Y." |

**Sensitivity line** (QA-D-15): the ranking is recomputed with F3 = F7 = 0.
If the leading candidate changes, the report adds the DERIVED line "Without
the timing features (F3, F7) the leading candidate would be Y; clock
differences between tools could change this ranking."

Forbidden phrases in any output: "root cause is", "caused by", "confirmed
cause", "customer impact confirmed", "tamper-proof".

## 4. Supporting and conflicting evidence

The evidence item itself is shown with its own label (OBSERVED alert, DERIVED
fact). The interpretation "supports" or "conflicts" is INFERRED.

Supporting evidence = features with positive points, plus these notes:
- **P (propagation order):** every member of `explained(c)` started after
  `first(c)`.
- **R (recovery order):** c has a recovery event, and every member of
  `explained(c)` that has a recovery event recovered later. Dependants with no
  recovery are listed as "no recovery yet".

Conflicting evidence:

| # | Generated when |
|---|---|
| C1 | F4 = −1 |
| C2 | Only one source reported a problem on c |
| C3 | F7 applies (names the dependants that started earlier) |
| C4 | Another alternative or leading candidate explains some of the same affected components (names each such candidate and the shared components) |
| C5 | An `unexplained` component exists, or c is the shared component in a shared-infrastructure link |
| C6 | A member of `explained(c)` recovered before c's first recovery, or c has no recovery while a member of `explained(c)` has one |
| C7 | A higher severity is on another candidate |
| C8 | A dependency cycle joins affected components |
| C9 | c's episode started more than W before every other episode in the situation (a pre-existing or chronic condition; QA-D-13) |
| C10 | An **unlinked** RECOVERY event, or a `healthy=True` heartbeat from a source that did not report the problem, on c, falls while c's episode is open: [first problem, first linked recovery event, or as_of if none]. Example: "array-health reported OK at 09:03 during the latency episode". |
| C11 | A recovery on c precedes c's first problem by ≤ `lead_tolerance` (possible clock skew; QA-D-07) |
| C12 | Leading candidate only: M1 fires for the situation. Text: "a concurrent unmapped alert (MB-…, resource) could also explain affected components; it cannot be placed in the dependency graph" (QA-D-30). |

## 5. Missing information (generators)

Each item is UNKNOWN and names what would resolve it. Rules are generic and
are evaluated per situation at that country's `as_of`. If none applies, the
report says "No gaps detected against the configured checks."

| ID | Applies when |
|---|---|
| M1 | The situation has ≥ 2 mapped components, and a same-country **unmapped** problem group ≥ WARNING is within W of the situation's activity. Text: "could be relevant; can be neither linked nor ruled out". |
| M1s | The situation's own component is unmapped: "not in catalogue <version>; application and criticality UNKNOWN; not correlated". |
| M2 | A direct provider of an affected component has `monitored_by = []`, or has no alert and no heartbeat from any source in [situation start − W, as_of]. |
| M3 | A source that reported a problem on resource r in the situation has no report on r in [as_of − k × interval, as_of] (k = 2). If the source has no expected interval in the registry: "monitoring availability UNKNOWN for <source>". |
| M4 | An affected application is customer-facing and no configured impact field on a problem alert of its components is above its threshold. If no field is configured: "no customer-impact field configured for <app>". |
| M5 | A problem episode ≥ WARNING has no recovery event and `as_of − last problem ≥ effective quiet period`. |
| M6 | An episode is RECOVERY_DETECTED: one item per blocker. |
| M7 | A **problem** episode on a mapped component: the component's application has a dictionary, but the episode's condition matched none of its conditions. |
| M8 | An application of a component with a problem episode in the situation has no dictionary. M7 is not also raised for it. |
| M9 | A component with a problem episode in the situation has no `owner_team` or `oncall_ref`, so who to contact is UNKNOWN. |
| M10 | A dependency cycle joins affected components. |
| M11 | The situation contains an unlinked recovery group: "recovery with no matching problem". Adds the C11 wording if within the tolerance. |

## 6. Country segregation in correlation

- `analyse` partitions alerts, heartbeats and `as_of` by country first. Every
  stage asserts a single country (QA-CTY-09).
- Catalogue, vocabulary and policy lookups use that country's
  `ReferenceData`. Caches are keyed by `(country, resource_id)` (QA-D-19c).
- M1 considers only same-country unmapped groups.
- Reports are per country. There is no cross-country total.

## 7. Configuration (defaults)

| Parameter | Default | Decision |
|---|---|---|
| `correlation_window` | 10 min | D18 |
| `max_hops` | 2 (transitive through alerting components) | D18 |
| `min_severity` | WARNING | D19 |
| `lead_tolerance` | 60 s, inclusive | D18 |
| weights | F1 3, F3 2, F4 ±1, F5 1, F6 1, F7 −2; F2 cap 3 | D18 |
| `alternative_margin` / `strong_margin` | 2 / 3 | D18 |
| `max_situation_span` | 60 min | — |

## 8. Label rule (applies to the whole report; BA-21, QA-D-18)

| Label | Used for | Cites |
|---|---|---|
| OBSERVED | Values read from alert or heartbeat fields | alert IDs; heartbeat (source, resource, time) |
| DERIVED | Deterministic results from observed facts and **lookups in approved, versioned reference data**: counts, spans, grouping, rule fired, event type from a phrase, canonical condition, component → application mapping, dependency path, policy resolution, lifecycle state, tier, features F1–F3 and F7 | rule ID, or reference ID and version |
| INFERRED | Statements that go **beyond** the data: "may be affected", customer-facing note, class hint, candidate ranking, role and confidence, supporting or conflicting interpretation, suggested contact | basis (feature codes, reference versions) |
| UNKNOWN | Missing evidence: every M-item, customer impact without evidence, application and criticality of unmapped components | what would resolve it |

## 9. Known failure modes (accepted for this delivery)

| Failure mode | Effect | Mitigation |
|---|---|---|
| Catalogue incomplete or stale | Missing links or wrong ranking | M1, M2, M9; catalogue version cited; D20 |
| Shared infrastructure | The deepest shared component leads; independent faults merge | Shared-infrastructure observation, C5, tier C |
| Clock skew > 60 s | F3 and F7 wrong | Sensitivity line; ingest time in production |
| Silent root cause | The deepest *alerting* component leads | M2; one silent hop still links |
| Coarse class hints | Bias on ties | ±1 only; frozen, approved reference data (QA-D-32) |
| Hand-set weights | Unknown precision on real data | Printed; D18; candidate precision metric after the pilot |
| Single-source evidence | "Strong" is rarely reached | Intended; C2 is honest |
