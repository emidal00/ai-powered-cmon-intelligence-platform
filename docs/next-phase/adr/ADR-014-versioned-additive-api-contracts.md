# ADR-014: Versioned, additive-only contracts between engine, backend and UI

**Status:** proposed by the Architect (W5f). The additive rule and the ownership table only write down existing practice (sprint-plan 9.7.1), so Zain may adopt them as process. The `contract_version` and `snapshot_version` fields are a small build change (XS each), and Zain schedules them.  
**Date:** 2026-12-22

## Context
Owner asked for parallel workstreams. Tala (intelligence), Omar (backend, workflow, page) and Nour (UI redesign) now change code and designs at the same time. Their interfaces today are Python dicts (`report_to_dict`, `assessment_snapshot`, `classes_to_dict`) and JSON HTTP responses. None of them carries a version, and some shapes are stored for ever in the hash-chained ledger. A silent rename would break the follow-up comparator on old records, or drop a value in the UI.

## Decision
- The contracts are listed in `api-contracts.md`, and each item is marked built, planned or proposed.
- Changes are additive only: a producer adds keys and never renames, removes, retypes or redefines one. Adding an enum value counts as a contract change and is announced before the merge.
- Shapes written to the ledger are permanent, and readers accept every older shape.
- Payloads carry `contract_version` ("MAJOR.MINOR"), and snapshots carry `snapshot_version`. MINOR is raised on additions. A MAJOR change needs a new ADR and the sponsor's approval of the migration plan.
- One owner per module. Producers keep key-set tests, and QA checks them from its own run.

## Alternatives considered
- **A formal schema (JSON Schema or OpenAPI) generated from code:** stronger, but it adds tooling and a build step that the standard-library-only constraint discourages. Deferred: key-set tests give most of the protection.
- **No versioning, coordination by message:** this is the current practice. It does not scale to four parallel streams. Rejected.
- **Separate DTO classes in a shared module:** this creates a third module that everyone edits, which conflicts with single ownership. Rejected for now.

## Consequences
Payloads only grow, so consumers must ignore unknown keys. A mistake can be fixed only by adding a corrected key next to the old one (G-3 is an example). The ledger never needs rewriting.
