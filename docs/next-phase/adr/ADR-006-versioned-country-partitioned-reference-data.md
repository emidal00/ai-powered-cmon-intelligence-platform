# ADR-006: Application and knowledge data is versioned, approved and country-partitioned

**Status:** accepted by the sponsor (application catalogue brought forward; decision 8 on strict country segregation). This is subject to independent BA and QA review.  
**Date:** 2026-12-22 (v1); updated 2026-12-22 (v2)

## Context
Application mapping, dependencies, criticality, ownership, dictionaries and runbooks change over time, and must never leak across countries.

## Decision
- The catalogue, dictionaries and knowledge items are versioned reference data. There is one file (prototype) or partition (production) per country.
- Entities and edges whose country differs from the file are rejected, so a cross-country dependency cannot be expressed.
- Synthetic JSON in the repository at first; an approved CMDB export in production (D20).
- Every report records the reference versions and content hashes it used.
- Changes follow sponsor decision 7: owner validation and independent approval.

## Consequences
Past recommendations stay reproducible. Reference data needs owners and an approval path (D8, D13). Details are in ADR-011.
