# Next-phase architecture: the CMON intelligence layer

Status: **proposed**. Decisions are recorded in [adr/](adr/), and open
questions are in [open-decisions.md](open-decisions.md).

## 1. Principles

1. **The rules decide; models assist** (ADR-001). Recommendations come from
   deterministic, versioned rules whose reasoning can be shown. A model may
   draft wording or find documents, but it never chooses a recommendation, a
   severity or customer impact.
2. **Everything stays local** (ADR-007). There are no external AI APIs and no
   network calls from the core. Any model runs on bank-hosted infrastructure,
   and each stage needs sponsor approval.
3. **Facts are kept apart from conclusions** (ADR-005). Every statement CMON
   shows carries one of these labels:
   - `OBSERVED`: read directly from alert fields; cites alert IDs.
   - `DERIVED`: computed deterministically from observed facts, for example a
     count, a time span or which rule fired; cites the rule and its inputs.
   - `INFERRED`: depends on catalogue or knowledge data, or on a heuristic such
     as "probable root cause"; cites its source, and lists alternatives where
     there are any.
   - `UNKNOWN`: the evidence needed is missing. This is stated, never guessed.
4. **Decisions are append-only** (ADR-002). Nothing is overwritten.
5. **Country segregation everywhere.** It applies to alerts, groups, incidents,
   catalogue lookups, knowledge retrieval, feedback and metrics.
6. **Synthetic data first.** Every new data source starts as a synthetic
   fixture in the repository.

## 2. Layers

```mermaid
flowchart TD
  A[Alert sources<br/>synthetic now] --> N[Ingestion and validation<br/>existing: models.py]
  N --> L[Event classification and lifecycle<br/>NEW: problem / recovery / state]
  L --> G[Grouping and correlation<br/>existing: grouping.py + NEW cross-source/dependency]
  CAT[(Application catalogue<br/>NEW, country-partitioned)] --> E
  G --> E[Context enrichment<br/>NEW: application, service, criticality, owner]
  KB[(Approved knowledge<br/>NEW: runbooks, known errors, past incidents)] --> K
  E --> K[Knowledge retrieval<br/>NEW: keyword first, local RAG later]
  K --> D[Decision engine<br/>existing rules + NEW risk tier, explanation]
  D --> W[Analyst workflow<br/>existing + NEW risk-based review]
  W --> LED[(Decision ledger<br/>NEW, append-only)]
  LED --> F[Feedback review<br/>NEW, four-eyes]
  F -->|approved, versioned changes only| CAT
  F -->|approved| KB
  LED --> M[Measurement<br/>NEW: baseline and value metrics]
```

Each layer is a pure function of its inputs plus versioned reference data. The
same alerts and the same reference-data versions always give the same output,
which extends the current determinism rule.

## 3. Event classification and lifecycle (sponsor section 1)

### 3.1 Event type
Each alert gets an `event_type` from this list:

| Type | Meaning |
|---|---|
| `PROBLEM` | A failure or degradation condition. |
| `RECOVERY` | States that a previous problem condition has cleared. |
| `UNCLASSIFIED` | Cannot be classified with confidence. Treated as `PROBLEM` for safety and flagged for review. |

Classification order (ADR-003):
1. **An explicit source field**, if the source provides one. Most monitoring
   tools send a state such as OK, RESOLVED or PROBLEM. This is `OBSERVED`.
2. **The application dictionary**: recovery phrases per application and per
   source, such as "back to normal", "recovered", "cleared" or "OK:". This is
   `DERIVED`, and the briefing names the dictionary entry used.
3. Otherwise, `PROBLEM`.

The condition key that pairs a recovery with its problem is the normalised
title **with recovery and severity words removed**, plus `(country,
resource_id, category)`. So "Response time normal" pairs with "Response time
high" on the same resource, but it is never counted as a duplicate of it (this
fixes gap G1).

### 3.2 Problem episode lifecycle
A *problem episode* is one condition on one resource over time. It can span
several 5-minute grouping windows.

```mermaid
stateDiagram-v2
  [*] --> DETECTED: first PROBLEM alert
  DETECTED --> ONGOING: further PROBLEM alerts
  ONGOING --> SEVERITY_CHANGED: severity differs from the previous max
  SEVERITY_CHANGED --> ONGOING
  DETECTED --> RECOVERY_DETECTED: RECOVERY alert
  ONGOING --> RECOVERY_DETECTED: RECOVERY alert
  RECOVERY_DETECTED --> ONGOING: PROBLEM recurs (flap counter +1)
  RECOVERY_DETECTED --> RECOVERY_VALIDATED: quiet period passed with no PROBLEM,<br/>plus confirmation where the policy requires it
  RECOVERY_VALIDATED --> CLOSED: analyst closes (a human action, logged)
  RECOVERY_VALIDATED --> ONGOING: PROBLEM recurs
```

Rules:
- `RECOVERY` alerts never add to the duplicate count, the severity or the
  source corroboration in the briefing rules. The briefing shows them
  separately: "2 problem alerts, 1 recovery alert".
- **Recovery never closes anything by itself.** `RECOVERY_VALIDATED` requires:
  - a quiet period with no recurrence (default proposed: 15 minutes; open
    decision D1);
  - for CRITICAL episodes or critical applications, a confirming source: a
    second source's recovery, or a later healthy probe (open decision D2).
- `CLOSED` is always an analyst action recorded in the ledger. An incident
  closes only when every episode in it is `RECOVERY_VALIDATED`, or when the
  analyst gives a reason for closing without validated recovery.
- **Flapping:** 3 or more problem-recovery cycles within 60 minutes (proposed)
  raises the risk tier and adds a "flapping" observation.
- Lifecycle transitions are recorded in the ledger as system actions.

The incident workflow gains two statuses after approval:
`MONITORING`, approved and waiting for recovery, and `CLOSED`.

## 4. Decision ledger (sponsor section 2)

An append-only list of entries per incident (ADR-002). Its fields:

| Field | Notes |
|---|---|
| `seq` | Incrementing per incident, starting at 1. |
| `at` | UTC timestamp from the server clock. |
| `actor`, `actor_role` | `system`, analyst, approver, knowledge owner and so on. Identity comes from SSO in production. |
| `action` | `opened`, `system_recommended`, `reviewed`, `group_acknowledged`, `submitted`, `returned`, `approved`, `lifecycle_changed`, `closed`, `feedback_submitted`, `feedback_approved`. |
| `payload` | Action-specific, never edited. Examples: the recommendation and justification on `submitted`; the comment on `returned` or `approved`. On `system_recommended`: the rule ID, rule-set version, inputs and evidence alert IDs. |
| `prev_hash`, `hash` | SHA-256 chain for tamper evidence. Production adds write-once storage (see [production-readiness.md](production-readiness.md)). |

- The incident's current state is **computed from the ledger**. A resubmission
  adds new entries, so the first justification, the return comment and the
  second justification all remain (this fixes gap G2).
- The **system recommendation is recorded as its own entry** each time it is
  computed. When new alerts change it, both values remain.
- The briefing's "Decision history" section lists every entry with actor,
  timestamp, recommendation and reason.

## 5. Application intelligence (sponsor section 4)

A versioned, country-partitioned **application catalogue** (ADR-006),
synthetic JSON in the repository at first:

| Entity | Key fields |
|---|---|
| `Application` | id, name, country, criticality (`TIER1`–`TIER3`), customer_facing (bool), owner_team, administrator on-call reference (synthetic), dictionary_id |
| `Component` | resource_id, country, data_center, application_ids[], role (db, app, mq, network, storage) |
| `BusinessService` | id, country, name, depends_on application_ids[] |
| `Dependency` | from_component → to_component, type (calls, stores-in, routes-via) |
| `Dictionary` | per application: synonyms, noise words, recovery phrases, known condition codes → canonical condition |
| `MaintenanceWindow` | component or application, start, end, approved_by |

Rules:
- Every lookup is keyed by `(country, resource_id)`. A component in JO can
  never resolve to an application in another country, even if the host names
  are the same.
- An unknown resource gives application `UNKNOWN` and criticality `UNKNOWN`.
  It is not guessed, and it feeds the blind-spot report.
- Mapping a component to an application is `INFERRED`, citing the catalogue
  version. "Which application may be affected" is answered from the
  dependency graph and labelled `INFERRED`.
- **Customer impact** stays `UNKNOWN` unless a named evidence field supports
  it, for example a business-transaction failure-rate alert, a failed customer
  journey probe or a linked service-desk ticket count. Those fields are
  configured per application and change only with approval. When a customer-
  facing service depends on the failing component, the briefing says
  "customer-facing service depends on this component" as an `INFERRED` note.
  The customer impact field still reads `UNKNOWN`.

## 6. Knowledge intelligence (sponsor section 4)

- **Knowledge items:** architecture documents, runbooks, past incidents, known
  errors and resolutions, and approved investigation procedures. Each item has
  an id, type, country scope, applications, conditions, owner, approval status,
  version and validity date. Only `APPROVED` items in the incident's country
  scope are ever retrieved.
- **Retrieval in stages** (ADR-007). Each stage needs sponsor approval before
  the next.

| Stage | How | Model | Output |
|---|---|---|---|
| K1 | Deterministic match on (application, canonical condition), then keyword/BM25 ranking. Standard library only. | none | "Approved procedure RB-JO-DB-004 v3 matches database / connection pool exhausted" |
| K2 | Local embedding model plus vector index on bank infrastructure | local embeddings only | Better recall for reworded conditions; still returns documents, not generated text |
| K3 | Local small language model (SLM) drafts the summary and investigation steps **only from retrieved, cited items and the incident's facts** | local SLM, no internet access | Draft text marked `INFERRED`, each sentence citing evidence; the analyst edits and accepts it |

- **Guardrails for K3:**
  - The output must cite evidence or knowledge IDs, or it is discarded.
  - Numbers, severities, recommendations and customer impact are copied from
    the rule engine, never generated.
  - With no approved procedure, it says "No approved procedure found".
  - Prompt and output are logged to the ledger.
  - It is evaluated on a fixed synthetic set before any pilot.
- **"AI-generated incident summary"** (sponsor section 3) is delivered in two
  steps. First, a deterministic template summary built from the labelled
  statements in section 8; this works under the current DLP restrictions.
  Second, the K3 draft, only if the sponsor approves local model serving
  (open decision D7).

## 7. Alert intelligence (sponsor section 4)

| Capability | Method | Label |
|---|---|---|
| Cross-source correlation | Already grouped per resource across sources. New: link groups on *dependent* components (dependency graph) in one country within the concurrency window. | DERIVED (link), INFERRED (meaning) |
| Alert lifecycle | Section 3 | DERIVED |
| False-positive identification | From **approved** feedback only: "this condition on this component was confirmed false positive 7 of the last 10 times". Shown as context; **never suppresses** an alert. | INFERRED |
| Repeated patterns | Same canonical condition on the same component recurring across episodes, for example daily at 02:00, or flapping | DERIVED |
| Monitoring blind spots | Catalogue components with no alerts or heartbeat from any source for N days; Tier 1 applications whose dependencies are unmonitored; sources gone silent | DERIVED |
| Alert maturity | Score per alert rule: has a severity mapping, has a dictionary entry, has an approved runbook, false-positive rate, actionable rate, recovery alert present | DERIVED |
| Probable root cause | Rank candidate components: the earliest problem in the dependency chain, the upstream component, the highest severity, a matching known error. Show the ranking and evidence for each and list alternatives. **Never stated as fact.** | INFERRED |

## 8. Operational decision intelligence (sponsor section 4)

The incident briefing answers seven questions. Each answer is a list of
labelled statements:

| Question | Typical source | Example label |
|---|---|---|
| What happened? | alerts, lifecycle | OBSERVED / DERIVED |
| Which application may be affected? | catalogue and dependencies | INFERRED, or UNKNOWN when the component is unmapped |
| What evidence supports this conclusion? | alert IDs, rule inputs, knowledge IDs | OBSERVED |
| Is there confirmed customer impact? | named impact fields only | OBSERVED, or **UNKNOWN** |
| Why is administrator intervention recommended? | the rule that fired, with its inputs | DERIVED |
| Can it be monitored instead? | rule thresholds not met; recovery state | DERIVED |
| What investigation steps should be taken? | approved runbook steps (K1); K3 draft only if approved | INFERRED, citing knowledge ID |

## 9. Learning and feedback (sponsor section 5)

```mermaid
flowchart LR
  S[Feedback submitted<br/>analyst / administrator] --> R{Reviewed by<br/>knowledge owner<br/>≠ submitter}
  R -->|rejected, with reason| X[Kept in ledger, no effect]
  R -->|approved| V[Versioned change proposal]
  V --> T[Regression run on synthetic suite]
  T -->|passes| P[Published: dictionary / known error /<br/>FP annotation / threshold proposal]
```

- **Captured:** analyst agreement or disagreement (with reason), administrator
  feedback, confirmed root cause, actual customer impact, false-positive
  classification, resolution outcome. Every record is linked to the incident
  and to the system recommendation it refers to.
- **Effect only through approved, versioned reference data** (ADR-008):
  - dictionary entries;
  - known-error records;
  - false-positive annotations;
  - proposals to change rule thresholds, which go through the normal code
    review and regression tests.
- **No automatic retraining, and no model weight changes.**
- **Recommendation accuracy** is computed from approved feedback only: the
  share of incidents where the system recommendation matched the approved
  outcome, split by rule and by country.

## 10. Business value measurement (sponsor section 6)

Every metric record carries `environment ∈ {synthetic, pilot, production}`
(ADR-009). Reports never add the environments together, and synthetic figures
are always labelled "synthetic test result".

| Metric | Definition | Source |
|---|---|---|
| Total alerts received | Count of validated input alerts | ingestion |
| Duplicate alerts | Problem alerts minus problem groups. Recovery alerts are excluded. | grouping |
| Confirmed false positives | Incidents whose approved feedback says false positive | feedback |
| Unnecessary administrator calls | A call was made, and approved feedback says no administrator action was needed (definition: open decision D9) | feedback |
| Alert review time | From the first alert in a group to that group's acknowledgement or review in the ledger | ledger |
| Incident investigation time | From `opened` to `approved`, and from `approved` to `closed` | ledger |
| Recommendation accuracy | Section 9 | feedback |
| Verified operational hours saved | (Baseline time per alert or incident) − (measured time with CMON), × volume. **Pilot or production only**, with a baseline measured before CMON in the same teams (D10). | ledger and baseline study |

The current synthetic shift turns 16 alerts into 9 groups. That is a
synthetic test result. It says nothing yet about hours saved.
