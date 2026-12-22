# ADR-013: Country segregation enforced at every layer

**Status:** proposed by the Architect (v2) in response to sponsor decision 8 and correction (c). Pending independent BA and QA review, and regulatory and security validation (PR-11).  
**Date:** 2026-12-22

## Context
Centralised deployment with strict country segregation is the preferred architecture. The sponsor requires segregation at the data, API, retrieval, authorization and audit layers, not only in the user interface.

## Decision
The enforcement points are E0–E5 (enterprise-and-logical-architecture.md section 2):
- **E0 processing**: partition by country first; stages assert a single country.
- **E1 data**: country on every record; row-level security and per-country keys in production.
- **E2 API**: country scope from identity applied to every query; cross-country incidents rejected.
- **E3 retrieval**: per-country reference files and indices; lookups take no country-free key.
- **E4 authorization**: country-scoped roles; four-eyes on identity.
- **E5 audit**: per-country ledger chains and anchors; access denials logged.

The UI is never an enforcement point.

## Consequences
A per-country deployment remains possible without code changes if residency rules require it. The prototype enforces E0, E3 and part of E2 now. E1, E4 and E5 are partial until the ledger (Sprint 2) and the production track. This is stated so it is not mistaken for done.
