# Next-phase architecture: the CMON intelligence layer

Package **v2, after sponsor decision**. The sponsor accepted the design
direction, subject to independent architecture, business analysis and QA
review. Decisions are recorded in [adr/](adr/); the status of every sponsor
decision is in [open-decisions.md](open-decisions.md).

The strategic objective is **CMON Intelligence**: operational decision
support. CMON is not a standalone incident-management system.

> **v2.1 amendments (after the independent BA and QA reviews).**
> [sprint-plan.md](sprint-plan.md) section 3 (interfaces I-1 to I-15) is
> binding, and supersedes sections 3 and 5 to 8 below wherever they differ.
> The main changes:
> - **Classification:** negation and severity guards; source state wins.
> - **Recovery placement:** every recovery alert is in a recovery group,
>   linked to the problem group it recovers, never inside it (BA-07). Problem
>   group IDs are therefore exactly PR #1's.
> - **Recovery validation:** checks V1 (quiet period) to V5 (confirmation)
>   evaluated at a per-country `as_of`:
>   - monitoring is checked both across the quiet period and at `as_of`;
>   - the recovery alert never counts as liveness;
>   - a `healthy=False` check blocks validation;
>   - every source that reported the problem must clear, or be registered
>     stateless.
>
>   Policies are separate reference data, resolved per application and
>   strictest across applications.
> - **Labels:** the single table in correlation-strategy section 8. An
>   approved reference lookup is DERIVED.
> - **Workflow:** no CLOSED status; "decision record" in operator text;
>   `record_call` never blocks; group review with staleness check; override
>   direction.
> - **Segregation:** mandatory country scope on the API and export, per-country
>   totals, and caches keyed by `(country, resource_id)`.
>
> Responses to each finding are in [reviews/architect-response.md](reviews/architect-response.md).

Related design documents:

| Topic | Document |
|---|---|
| Enterprise context, logical architecture, segregation enforcement points | [enterprise-and-logical-architecture.md](enterprise-and-logical-architecture.md) |
| Processing steps from alert to metric | [intelligence-data-flow.md](intelligence-data-flow.md) |
| Dictionaries | [application-dictionary-schema.md](application-dictionary-schema.md) |
| Catalogue and dependencies | [application-dependency-model.md](application-dependency-model.md) |
| Correlation and root-cause ranking | [correlation-strategy.md](correlation-strategy.md) |
| Local model options | [local-slm-integration-alternatives.md](local-slm-integration-alternatives.md) |
| Sprints and the Sprint 1 builder handoff | [sprint-plan.md](sprint-plan.md) |

## 1. Principles

1. **The rules decide; models assist** (ADR-001). Recommendations come from
   deterministic, versioned rules whose reasoning can be shown. A model may
   draft wording or propose dictionary entries, but it never chooses a
   recommendation, a severity, a tier, a root-cause rank or customer impact.
2. **Everything stays local** (ADR-007). There are no external AI APIs and no
   network calls from the core. Local models are approved for evaluation and
   synthetic-data proof of concept only (sponsor decision 6).
3. **Facts are kept apart from conclusions** (ADR-005). Every statement
   carries one label:
   - `OBSERVED`: read directly from alert fields; cites alert IDs.
   - `DERIVED`: computed deterministically from observed facts, such as a
     count, a time span or which rule fired; cites the rule and its inputs.
   - `INFERRED`: depends on catalogue or dictionary data, or on a heuristic
     such as the root-cause ranking; cites the version, and lists
     alternatives.
   - `UNKNOWN`: the evidence needed is missing. This is stated, never guessed.
     Customer impact is UNKNOWN unless explicit evidence supports it (sponsor
     decision 9).
4. **Decisions are append-only** (ADR-002, sponsor decision 4). The ledger is
   **tamper-evident**, not tamper-proof. Production adds independent
   protection (section 4).
5. **Country segregation is enforced at every layer**: processing, data, API,
   retrieval, authorization and audit (ADR-013, sponsor correction (c)). The
   UI is never the control.
6. **No autonomous action** (sponsor decision 10). CMON does not suppress
   alerts, remediate or close incidents. It recommends, and people decide.
7. **Synthetic data first.** Every new data source starts as a synthetic
   fixture in the repository.

## 2. Layers

```mermaid
flowchart TD
  A[Alert sources + heartbeats<br/>synthetic now] --> N[Ingestion, validation,<br/>partition by country]
  N --> L[Event classification<br/>PROBLEM / RECOVERY / UNCLASSIFIED]
  DIC[(Application dictionaries<br/>per country, versioned)] --> L
  L --> G[Grouping + recovery placement<br/>existing grouping.py, extended]
  G --> EP[Episode lifecycle +<br/>recovery evidence]
  CAT[(Application catalogue +<br/>dependencies, per country)] --> C
  G --> C[Cross-source correlation +<br/>root-cause ranking]
  EP --> D
  C --> D[Decision support: labelled evidence,<br/>Rules 1-4, explanation, missing info, risk tier]
  KB[(Approved knowledge, K1 later)] -.-> D
  D --> W[Analyst workflow<br/>risk-based review, four-eyes]
  W --> LED[(Decision ledger<br/>append-only, tamper-evident)]
  LED --> F[Feedback: owner validation +<br/>independent approval]
  F -->|approved, versioned changes only| DIC
  F -->|approved, versioned changes only| CAT
  LED --> M[Measurement<br/>baseline and value metrics]
```

Each layer is a pure function of its inputs, versioned reference data,
configuration and an explicit `as_of` time. The same inputs always give the
same output, which extends the current determinism rule.

## 3. Event classification and lifecycle (sponsor decisions 1–3, correction (b))

### 3.1 Event type
| Type | Meaning |
|---|---|
| `PROBLEM` | A failure or degradation condition. |
| `RECOVERY` | States that a previous problem condition has cleared. |
| `UNCLASSIFIED` | Contains both recovery and problem wording. Treated as `PROBLEM` for safety and flagged. |

Classification order (ADR-003, details in the
[dictionary schema, section 6](application-dictionary-schema.md#6-how-the-core-applies-a-dictionary)):
1. **A source state field** (`OK`, `RESOLVED`, `CLEARED`, `RECOVERED`, or
   `PROBLEM`). This is OBSERVED.
2. **A recovery prefix** such as "Recovered:" or "OK:". This is DERIVED.
3. **A recovery phrase** from the vocabulary (BASE plus application
   dictionaries). This is DERIVED. If a problem phrase is also present, the
   result is UNCLASSIFIED.
4. Otherwise, `PROBLEM`.

### 3.2 Recovery placement (fixes gap G1)
A recovery alert is attached to the **most recent matching problem group** on
the same `(country, resource_id, category)` within 24 hours. The match is by
the dictionary's canonical condition, or else by title similarity after
removing state words. A recovery never counts towards the duplicate count,
the max severity, source corroboration or the group ID. A recovery with no
matching problem forms a recovery-only group (NO ACTION, "recovery without
problem"). Every alert ID stays in exactly one group. The binding algorithm is
in [sprint-plan.md, section 5.1](sprint-plan.md#51-modules-and-signatures).

### 3.3 Problem episode lifecycle
A *problem episode* is one condition on one resource over time. It can span
several 5-minute grouping windows. Consecutive groups of the same condition
join one episode while the gap is at most 30 minutes.

```mermaid
stateDiagram-v2
  [*] --> DETECTED: first PROBLEM alert
  DETECTED --> ONGOING: further PROBLEM alert
  ONGOING --> ONGOING: PROBLEM (severity change recorded)
  DETECTED --> RECOVERY_DETECTED: RECOVERY alert
  ONGOING --> RECOVERY_DETECTED: RECOVERY alert
  RECOVERY_DETECTED --> ONGOING: PROBLEM recurs (flap count +1)
  RECOVERY_DETECTED --> RECOVERY_VALIDATED: quiet period AND source liveness<br/>AND confirmation where required
  RECOVERY_VALIDATED --> ONGOING: PROBLEM recurs
  RECOVERY_VALIDATED --> CLOSED: analyst closes (human action, ledger entry; Sprint 2)
```

**Recovery needs evidence, not just silence** (ADR-012, sponsor correction (b)).
`RECOVERY_VALIDATED` requires **all** of these:

| # | Check | Default | Why |
|---|---|---|---|
| 1 | **Explicit recovery evidence**: a RECOVERY event (from a source state or a dictionary phrase) | required | Silence alone is not recovery |
| 2 | **Quiet period** without a recurrence | 15 min (sponsor decision 2); per application and per condition | Avoids validating a flap |
| 3 | **Monitoring availability**: every source that reported the problem has reported again (a heartbeat or any alert on the resource) within `2 × expected reporting interval` of the end of the quiet period | expected interval 5 min; per condition | A silent tool looks exactly like a recovered component |
| 4 | **Confirmation** where the policy requires it: a recovery from a second source, or an explicit healthy check from another source | CRITICAL episodes or TIER1 applications (D2 default) | One tool's "OK" can be wrong |

Any check that fails is shown as a blocker and as missing information. For
example: "apm-agent last reported on jo-mb-pay-svc at 09:10". The policy is
resolved per field in this order: condition, then dictionary default, then
application, then global. When several applications apply, the strictest
value wins ([dictionary schema, section 7](application-dictionary-schema.md#7-recovery-policy-resolution)).

Rules:
- **Recovery never closes anything** (sponsor decisions 3 and 10).
  `CLOSED` is always an analyst action recorded in the ledger. An incident
  closes only when every episode is `RECOVERY_VALIDATED`, or when the analyst
  gives a reason for closing without validated recovery (D5).
- **Flapping:** 3 or more problem-recovery cycles within 60 minutes (D6)
  raises the tier to C and adds a "flapping" observation.
- In Sprint 1 the lifecycle is computed and shown. From Sprint 2, each
  transition is recorded in the ledger as a system action.
- Validated recovery does not change the recommendation in Sprint 1 (D16).

## 4. Decision ledger (sponsor decision 4, correction (a))

An append-only list of entries per incident (ADR-002). There is **one hash
chain per country** (enforcement point E5).

| Field | Notes |
|---|---|
| `seq` | Incrementing per country chain, starting at 1 |
| `at` | UTC timestamp from the server clock |
| `country`, `incident_id` | Every entry belongs to exactly one country |
| `actor`, `actor_role` | `system`, analyst, approver, owner, knowledge owner and so on. Identity comes from SSO in production. |
| `action` | `opened`, `system_recommended`, `tier_computed`, `reviewed`, `group_acknowledged`, `submitted`, `returned`, `approved`, `lifecycle_changed`, `closed`, `feedback_submitted`, `feedback_validated`, `feedback_approved`, `access_denied` |
| `payload` | Action-specific, never edited. For example: the recommendation and justification or override reason on `submitted`; the return comment on `returned`; the approval comment on `approved`. On `system_recommended`: rule ID, rule-set version, reference versions, inputs and evidence alert IDs. |
| `prev_hash`, `hash` | SHA-256 chain |

- The incident state is **computed from the ledger**. A resubmission adds
  entries, so the first justification, the return comment and the second
  justification all remain (this fixes gap G2). Every recommendation,
  override reason, return comment and approval is kept (sponsor decision 4).
- **A hash chain is tamper-evident, not tamper-proof.** Anyone who can rewrite
  the whole store can recompute the chain. Production therefore adds:
  - restricted write access: an insert-only service identity, and no update
    or delete rights for anyone, including CMON administrators;
  - independent copies to the SIEM and to write-once storage owned by another
    team;
  - **externally anchored** chain-head hashes, verified by an independent job
    ([production-readiness.md, section 2](production-readiness.md#2-tamper-evident-audit-design-sponsor-correction-a)).
- The briefing's "Decision history" section lists every entry with actor,
  timestamp, recommendation and reason.

## 5. Application intelligence (brought forward)

- **Application catalogue and dependency mapping**: see
  [application-dependency-model.md](application-dependency-model.md). It is
  versioned, approved and one file per country. A cross-country edge cannot
  be expressed. Lookups are by `(country, resource_id)`. An unmapped resource
  gives application and criticality `UNKNOWN`. That is never guessed, and it
  appears as missing information.
- **Application-specific dictionaries**: see
  [application-dictionary-schema.md](application-dictionary-schema.md).
  These are deterministic vocabularies with condition classes and recovery
  policies, maintained by owners and independently approved.
- **Customer impact** stays `UNKNOWN` unless a configured evidence field
  (per application, D12) is present on a problem alert. A customer-facing
  dependency is only an INFERRED note.

## 6. Knowledge intelligence

Unchanged from v1 in design, and scheduled for Sprint 3 (K1, no model). Only
`APPROVED` items in the incident's country scope are retrieved.

| Stage | How | Model | Status |
|---|---|---|---|
| K1 | Deterministic match on (application, canonical condition), then keyword ranking | none | Sprint 3 |
| K2 | Local embeddings and a per-country vector index | local embeddings | Synthetic evaluation only (sponsor decision 6) |
| K3 | Local SLM drafts **only** from cited, retrieved items and report statements | local SLM | Synthetic evaluation only; alternative A2 |

## 7. Alert intelligence

| Capability | Method | Label | When |
|---|---|---|---|
| Duplicate grouping | Existing, plus dictionary vocabularies | DERIVED | exists, extended in Sprint 1 |
| Recovery linking and lifecycle | Section 3 | DERIVED / UNKNOWN | Sprint 1 |
| Cross-source correlation | Situations from catalogue paths ≤ 2 hops within 10 min, one country ([correlation-strategy.md](correlation-strategy.md)) | DERIVED (link), INFERRED (meaning) | Sprint 1 |
| Probable root cause | Transparent scoring: deepest affected, explains others, earliest, class hint, corroboration, severity. Alternatives and conflicting evidence are always shown. **Never stated as fact.** | INFERRED | Sprint 1 |
| Missing information | Generators M1–M8 (unmapped, unmonitored dependency, silent source, no impact evidence, no recovery evidence, unconfirmed recovery, no dictionary condition, cycles) | UNKNOWN | Sprint 1 |
| False-positive context | From **approved** feedback only; **never suppresses** an alert (sponsor decision 10) | INFERRED | after Sprint 3 |
| Repeated patterns, blind spots, alert maturity | As in v1 | DERIVED | backlog B-14 |

## 8. Operational decision support

Each situation's briefing answers these questions with labelled statements:

| Question | Source | Label |
|---|---|---|
| What happened? | alerts, groups, episodes | OBSERVED / DERIVED |
| Which application and service may be affected? | catalogue and dependencies | INFERRED, or UNKNOWN |
| What is the probable root cause, and what are the alternatives? | ranking | INFERRED |
| What evidence supports or conflicts with it? | features, conflict generators | OBSERVED / DERIVED / INFERRED |
| Is there evidence of customer impact? | configured evidence fields only | OBSERVED, or **UNKNOWN** |
| Call the administrator, monitor, or take no action, and why? | Rules 1–4 per group; situation takes the strongest | DERIVED |
| Who would be contacted first? | owner of the leading candidate, then the alternatives | INFERRED; nothing is sent |
| Has it recovered? | episode lifecycle and recovery evidence | DERIVED / UNKNOWN |
| What information is missing? | M1–M8 | UNKNOWN |
| What investigation steps? | approved runbooks (K1, Sprint 3) | INFERRED |

## 9. Learning and feedback (sponsor decision 7)

```mermaid
flowchart LR
  S[Feedback submitted<br/>analyst / administrator] --> V{Validated by technical<br/>or application owner}
  V -->|rejected, with reason| X[Kept in ledger, no effect]
  V -->|validated| A{Independent approval<br/>approver ≠ submitter, ≠ validator}
  A -->|rejected| X
  A -->|approved| P[Versioned change proposal]
  P --> T[Regression run on synthetic suite]
  T -->|passes| PUB[Published: dictionary / catalogue /<br/>known error / FP annotation / threshold proposal]
```

- Feedback has **no effect** until it is both validated and independently
  approved. It then takes effect only as a new version of reference data, and
  older recommendations stay reproducible with the old version.
- No automatic retraining and no model weight changes.
- Recommendation accuracy is computed from approved feedback only.

## 10. Business value measurement

Success is measured by operational intelligence, less unnecessary
administrator intervention, better investigation quality and verified business
value. It is **not** measured by the number of screens, workflows or tests.
Every metric carries `environment ∈ {synthetic, pilot, production}`
(ADR-009), and environments are never added together.

| Metric | Definition | Source |
|---|---|---|
| Total alerts received | Count of validated input alerts | ingestion |
| Duplicate problem alerts | Problem alerts minus problem groups. Recovery alerts are excluded. | grouping |
| Situations and calls | Situations per shift; CALL recommendations per group compared with per situation | correlation |
| Confirmed false positives | Incidents whose approved feedback says false positive | feedback |
| Unnecessary administrator calls | A call was made, and approved feedback says no action was needed (D9) | feedback |
| Root-cause candidate precision | Share of situations where the approved confirmed root cause was the leading candidate, or in the top 3 | feedback |
| Alert review time | First alert in a group → its acknowledgement or review in the ledger | ledger |
| Incident investigation time | `opened` → `approved`, and `approved` → `closed` | ledger |
| Verified operational hours saved | Pilot or production only, against a baseline measured before CMON (D10) | ledger and baseline study |

The mobile banking scenario's "2 calls per group view, 1 per situation view"
is a **synthetic test result** and says nothing yet about real value.
