# Intelligence processing data flow

Package v2, after sponsor decision. Owner: Architect. This page describes
the processing steps from an alert to a measured decision. Steps 1–13 are
**pure functions** of the inputs, the reference-data versions, the
configuration and `as_of`. Steps 14–16 record human actions. Module names
refer to [sprint-plan.md](sprint-plan.md).

> **v2.1:** the module interfaces are sprint-plan section 3 (I-1 to I-15).
> - Partitioning by country now includes `as_of`.
> - Classification has negation and severity guards.
> - Recovery alerts always form recovery groups.
> - Lifecycle validation uses checks V1–V5.
> - Labels follow correlation-strategy section 8.
>
> Where a step below differs, sprint-plan applies.

```mermaid
flowchart TD
  IN[1 Ingest<br/>alerts + heartbeats] --> V[2 Validate<br/>models.py]
  V --> P[2a Partition by country<br/>enforcement point E0]
  P --> CL[3 Classify event type<br/>classify.py]
  RD[(Reference data, per country<br/>catalogue + dictionaries, versioned)] --> DN
  DN[4 Dictionary normalisation<br/>tokens, canonical condition, class] --> CL
  CL --> GR[5 Grouping + recovery placement<br/>grouping.py]
  GR --> EP[6 Episode lifecycle + recovery evidence<br/>lifecycle.py]
  RD --> CM[7 Catalogue mapping]
  GR --> CM
  CM --> CO[8 Dependency correlation: situations<br/>correlation.py]
  EP --> CO
  CO --> RK[9 Root-cause ranking]
  RK --> EV[10 Evidence assembly with labels<br/>intelligence.py]
  EP --> EV
  EV --> RE[11 Recommendation + explanation<br/>+ missing information]
  RE --> RT[12 Risk tier<br/>review.py]
  RT --> OUT[13 Report: text, JSON, web panel]
  OUT --> AR[14 Analyst review<br/>workflow.py]
  AR --> LED[(15 Decision ledger<br/>append-only, Sprint 2)]
  LED --> MET[16 Metrics<br/>Sprint 3]
```

## Steps

| # | Step | Input | Output | Labels produced | Determinism and segregation notes |
|---|---|---|---|---|---|
| 1 | Ingest | JSON alerts; JSON heartbeats (synthetic files in the prototype; approved connectors in production) | Raw dicts | — | No network in the core. In production the connector is a separate service. |
| 2 | Validate | Raw dicts | `Alert`, `Heartbeat` | — | Rejects a missing ID, naive timestamp, bad country, unknown state, or bad attribute key. Duplicate alert IDs raise an error. Timestamps are normalised to UTC. |
| 2a | Partition by country | Alerts, heartbeats | `{country: (alerts, heartbeats)}` processed in sorted country order | — | **E0.** Every later step sees one country, with that country's reference data only. |
| 3 | Classify event type | Alert, vocabulary | `Classification` (PROBLEM / RECOVERY / UNCLASSIFIED, basis, matched phrase) | OBSERVED (source state) or DERIVED (phrase) | Source state → prefix phrase → token phrase (both phrases gives UNCLASSIFIED) → default PROBLEM. |
| 4 | Dictionary normalisation | Title, resource ID, vocabulary for `(country, resource_id)` | Condition tokens, state-stripped tokens, canonical condition, class, cause hint | DERIVED (tokens), OBSERVED (`condition_code`) | Vocabulary = BASE + application dictionaries in ascending application-ID order. Conflicts fail at load time, not at run time. |
| 5 | Grouping and recovery placement | Classified alerts, `GroupingConfig` | `AlertGroup`s: problem groups with attached recoveries, plus recovery-only groups | DERIVED | Key `(country, resource_id, category)`; 5-min window anchored on the first problem alert; Jaccard ≥ 0.6. Recovery goes to the latest matching problem group within 24 h. Group ID from problem alert IDs only. **Every alert ID in exactly one group.** |
| 6 | Episode lifecycle and recovery evidence | Problem groups, heartbeats, effective recovery policy, `as_of` | `Episode`s with state, transitions, flap count, validation blockers | DERIVED; UNKNOWN for missing evidence | Validation needs **quiet period + source liveness + confirmation where required** (sponsor correction (b)). Only data up to `as_of` is used. Nothing is closed. |
| 7 | Catalogue mapping | Group resource IDs, country catalogue | Component, applications, criticality, business services, or `UNKNOWN` | INFERRED (cites catalogue version); UNKNOWN when unmapped | Lookup by resource ID inside one country's catalogue. No fallback to another country and no fuzzy name matching. |
| 8 | Dependency correlation | Problem groups ≥ WARNING, mapped components, catalogue paths ≤ 2 hops, 10-min window | `Situation`s with links and paths | DERIVED (link); INFERRED (meaning) | Union-find over groups sorted by `(problem_first_seen, group_id)`. Situation ID = hash of country + sorted group IDs. Every group is in exactly one situation. |
| 9 | Root-cause ranking | Situation, catalogue, classifications | Ranked `Candidate`s with feature points, roles and confidence wording | INFERRED | Scores F1–F6. Tie-break `(-score, -explained, first_seen, resource_id)`. Never stated as fact. |
| 10 | Evidence assembly | Groups, episodes, situation, candidates | Labelled statements: what happened, affected applications, supporting, conflicting, recovery, customer impact | All four labels | OBSERVED statements cite alert IDs. DERIVED cite a rule. INFERRED cite a catalogue or dictionary version. Customer impact is UNKNOWN unless a configured evidence field is present. |
| 11 | Recommendation, explanation and missing information | Briefing Rules 1–4 per group (problem alerts only), situation | Situation recommendation (strongest member), explanation, suggested contacts, missing information M1–M8 | DERIVED (rule), INFERRED (contacts), UNKNOWN (missing) | Rules unchanged in Sprint 1 (D16, D17 open). Suggested contacts are never sent. |
| 12 | Risk tier | Group and situation facts, conflict signals | Tier A/B/C with reasons | DERIVED | Computed and displayed in Sprint 1; enforced in the workflow in Sprint 2. |
| 13 | Report | All of the above | `IntelligenceReport`: text, JSON, web panel | — | Header lists `as_of`, configuration, reference versions, environment `synthetic`, and "synthetic test result" on totals. |
| 14 | Analyst review | Report, incident actions | Incident actions (open, review, acknowledge, submit, approve or return) | — | API rejects cross-country incidents (exists today). In production, the country scope comes from the identity token (E2, E4). |
| 15 | Decision ledger | Every system recommendation and human action | Append-only entries, per-country hash chain | — | Tamper-evident, not tamper-proof. Production protection is in [production-readiness.md](production-readiness.md). |
| 16 | Metrics | Ledger, groups, situations | Environment-tagged metrics | DERIVED | Synthetic results never mixed with pilot or production results (ADR-009). |

## What makes the output reproducible

1. Inputs are sorted by `(timestamp, alert_id)`. Heartbeats are sorted by
   `(country, resource_id, source, timestamp)`.
2. `as_of` is explicit, or derived from the input. The core never reads the
   clock.
3. Reference data is identified by version and content hash, and printed in
   the report.
4. All IDs are SHA-256 or FNV hashes of sorted member IDs.
5. Every output collection is sorted by a documented key before rendering.
6. No randomness. `random` is used only in the synthetic generator, which is
   seeded.

The test is to shuffle alerts and heartbeats 20 times and check that
`render_report_text` and `report_to_dict` are byte-identical (variant V4).
