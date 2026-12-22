# ADR-006: Application and knowledge data is versioned, approved and country-partitioned

**Status:** proposed (awaiting sponsor approval)  
**Date:** 2026-12-22

## Context
Application mapping, criticality, ownership and runbooks change over time, and must never leak across countries.

## Decision
The catalogue, dictionaries and knowledge items are versioned reference data, keyed by country. Synthetic JSON in the repository at first; an approved CMDB or knowledge source in production. Every recommendation records the reference versions it used.

## Consequences
Past recommendations stay reproducible. Reference data needs owners and an approval path (D8, D13).
