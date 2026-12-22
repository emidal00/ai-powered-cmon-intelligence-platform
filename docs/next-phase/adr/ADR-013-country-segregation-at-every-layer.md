# ADR-013: Country segregation enforced at every layer

**Status:** proposed by the Architect (v2) in response to sponsor decision 8 and correction (c). Pending independent BA and QA review, and regulatory and security validation (PR-11).  
*v3 status (W5d): amended after Owner's SD-6 ("approved with conditions") and SD-9. See "Amendment v3" below and sprint-plan §9.7.3 and §9.7.4. Regulatory and security validation (PR-11) is still pending.*  
**Date:** 2026-12-22; amended 2026-12-22 (v3, W5d)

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

## Amendment v3 (W5d): SD-6 conditions, TD-1, TD-2 and centralized management visibility

**Sponsor basis.** SD-6 accepts the legacy multi-country views "for synthetic-data demonstrations only". It also requires:
- the views are clearly labelled;
- API-level segregation is kept for every new intelligence feature;
- the limitation is recorded as technical debt;
- segregation is implemented and independently validated before any real-data pilot or production deployment;
- "authorized centralized management visibility across countries" is supported.

SD-9 requires authenticated identities, role-based access and country segregation before any real-data pilot. Owner's words are recorded verbatim in sponsor-decisions.md.

**Invariant (unchanged, restated).** No group, situation, equivalence class, decision record, follow-up or ledger chain ever holds data from more than one country. Every API response holds one country's data.

**Decisions.**
1. **E2 legacy exception, bounded (TD-1).** The unscoped legacy shift, demo and synthetic views remain, as a disclosed prototype exception, under four conditions:
   - they carry the label "Multi-country demonstration view: not country-segregated (prototype only)";
   - they serve synthetic data only: built-in datasets, or files where every alert is tagged `synthetic`, and any other dataset refuses start-up;
   - they serve no intelligence data;
   - every new route is country-scoped.
2. **TD-1 remediation (pre-pilot, Increment 3).**
   - Remove the unscoped mode. Every server start resolves a country scope set.
   - Partition legacy datasets by country at load.
   - Every route requires `?country=` within that scope set, with identical responses for foreign and unknown IDs.
   - Then delete the label and the start-up rule. TD-1 closes only after QA independently audits every route and all pass.
3. **E4 authorization gap, disclosed (TD-2).**
   - What the prototype has: typed names with normalisation and a synthetic country scope; no service scope and no proof of identity. This prevents accidental self-approval only.
   - Production at the gate: an SSO identity, and role grants `(role, country, application set)`. The application set is SD-9's "service scope".
   - The independence rule (initiated, prepared or submitted) is unchanged; it compares identity IDs instead of names.
4. **Centralized management visibility: composition, not mixing.**
   - A read-only management mode assembles its page in the browser from per-country responses, for example `/api/management/summary?country=XA` and then XB. Each response comes from that country's own pipeline.
   - No endpoint returns data from two countries.
   - Every figure carries its country, and drill-down goes to that country's scoped view.
   - There are no workflow controls; POST routes return 404.
   - Each panel load writes a `management_viewed` entry in **that** country's chain, holding no other country's data.
   - The role is `management_viewer`, granted per country. Authorization is part of TD-2.
   - It is built in Increment 3, with TD-1.
5. **No cross-country totals in this delivery** (R10.7 stands).
   - A bank-wide total row over figures the role can already see would not break the invariant, which concerns evidence containers, not arithmetic.
   - It is still a presentation and regulatory choice that depends on PR-11. It is put to the sponsor only as an optional question.
6. **E5 audit on single-country servers.**
   - When the serving process holds the target country's chain, a refused cross-country access is logged there.
   - When it does not (a prototype single-country server), the refusal is logged in the serving country's chain. The requested ID is recorded only as a truncated hash of (country, ID). It is never dropped.
   - Production adds a SIEM copy to the target country's security team.

**Consequences.**
- The sponsor's API-layer requirement is met for every new feature now and for every route before any pilot. The remaining gaps are named (TD-1, TD-2), owned (Adam designs, Omar builds, Lara validates) and gated.
- Management gets cross-country visibility without any mixed container, and with a per-country audit trail.
- Building the management mode before TD-2 would add a cross-country surface without real authorization. It therefore waits, and R10.15 stays "not built" in this delivery.
- **Known limit:** until TD-2 closes, "authorized" in SD-6 and SD-9 cannot be enforced. The PR description must say so.

**Rejected alternative.** A server-side cross-country summary endpoint. It was rejected because it would be the first endpoint whose response holds two countries' data, breaking R10.3 and R10.13. Composing per-country responses gives the same view with no such endpoint.

Details: sprint-plan §9.7.3, §9.7.4 and §9.7.5 (Q17).
