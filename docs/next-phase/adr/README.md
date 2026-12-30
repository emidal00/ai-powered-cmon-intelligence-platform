# Architecture decision records

Package v2, after sponsor decision. "Accepted" means the sponsor approved
the direction. Every record is still subject to independent BA and QA review.

| ADR | Title | Status |
|---|---|---|
| [ADR-001](ADR-001-rules-decide-models-assist.md) | Deterministic rules decide; models only assist | accepted (sponsor decisions 6, 10) |
| [ADR-002](ADR-002-append-only-decision-ledger.md) | Append-only decision ledger; tamper-evident, with independent production protection | accepted (decision 4), amended by correction (a) |
| [ADR-003](ADR-003-recovery-as-separate-event-type.md) | Recovery is a separate event type that never counts as a duplicate and never auto-closes | accepted (decisions 1–3), amended by ADR-012 |
| [ADR-004](ADR-004-risk-based-review.md) | Risk-based review tiers replace per-alert acknowledgement | accepted (decision 5); *amended v3 (W5d): D3 decided by SD-7; one class-based acknowledgement mechanism with application review profiles (SD-2, SD-7)* |
| [ADR-005](ADR-005-statement-provenance-labels.md) | Every statement is labelled OBSERVED, DERIVED, INFERRED or UNKNOWN | accepted (sprint scope, decision 9) |
| [ADR-006](ADR-006-versioned-country-partitioned-reference-data.md) | Application and knowledge data is versioned, approved and country-partitioned | accepted (brought-forward scope, decision 8) |
| [ADR-007](ADR-007-local-only-staged-ai.md) | Local-only AI, introduced in approved stages | accepted in part (decision 6: synthetic evaluation only) |
| [ADR-008](ADR-008-feedback-via-approved-versioned-changes.md) | Feedback takes effect only through validated, approved, versioned changes | accepted (decision 7), amended |
| [ADR-009](ADR-009-separate-synthetic-from-operational-metrics.md) | Metrics separate synthetic, pilot and production results | accepted (sprint scope) |
| [ADR-010](ADR-010-topology-correlation-transparent-scoring.md) | Cross-source correlation by catalogue topology and transparent scoring | proposed (v2); *amended v3 (W5g): C2 cross-tool resource aliases as approved country reference data, resolved once at the entry of the country analysis; C1 edge classes as labels only; C3 and F8 deferred (sprint-plan §9.10.1)* |
| [ADR-011](ADR-011-catalogue-and-dictionaries-as-reference-data.md) | Catalogue and per-application dictionaries as approved, versioned vocabularies | proposed (v2) |
| [ADR-012](ADR-012-recovery-validation-needs-evidence.md) | Recovery validation needs evidence, not only a quiet period | proposed (v2, correction (b)) |
| [ADR-013](ADR-013-country-segregation-at-every-layer.md) | Country segregation enforced at every layer | proposed (v2, correction (c)); *amended v3 (W5d): SD-6 conditions, TD-1 remediation, TD-2, composed read-only management view* |
| [ADR-014](ADR-014-versioned-additive-api-contracts.md) | Versioned, additive-only contracts between engine, backend and UI | proposed (W5f) |
