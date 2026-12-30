# ADR-011: Application catalogue and per-application dictionaries as approved, versioned vocabularies

**Status:** proposed by the Architect (v2). Pending independent BA and QA review.  
**Date:** 2026-12-22

## Context
The sponsor brought forward an application catalogue, "application-specific AI dictionaries" and dependency mapping. Today's synonyms and noise words are global constants in `similarity.py`. Different applications and tools word the same condition differently, and recovery wording is application-specific.

## Decision
- One catalogue file per country (applications, business services, components, dependencies, customer-impact evidence fields).
- At most one dictionary per application (synonyms, noise words, problem and recovery phrases, conditions with class, cause hint and recovery policy).
- The vocabulary for an alert is BASE plus the dictionaries of its component's applications, in ascending application-ID order. Conflicts are **load errors**, so there is no run-time precedence to explain.
- Without reference data, behaviour equals PR #1.
- "AI dictionaries" means a model may *propose* entries offline (alternative A4). Only approved entries load.

## Consequences
Grouping, classification and ranking can be tuned per application without code changes, through an auditable approval path. Shared infrastructure inherits several dictionaries, so conflicts must be resolved by owners before loading. Hint overrides can bias ranking, so they need approval (D23) and are always printed.
