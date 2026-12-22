# ADR-003: Recovery is a separate event type that never counts as a duplicate and never auto-closes

**Status:** accepted by the sponsor (decisions 1, 2 and 3), amended by ADR-012 (recovery evidence). This is subject to independent BA and QA review.  
**Date:** 2026-12-22 (v1); updated 2026-12-22 (v2)

## Context
Today's grouping merges recovery wordings such as "Response time normal" into the failure group and counts them as duplicates (gap G1). The sponsor approved recovery classification and lifecycle, with a configurable 15-minute quiet period and application- and alert-specific policies. Recovery confirmation must not close an incident automatically.

## Decision
- Classify each alert as PROBLEM, RECOVERY or UNCLASSIFIED: source state field first, then recovery prefix, then dictionary phrase.
- Attach a recovery to the most recent matching problem group on the same key, or to a recovery-only group if none matches. Every alert ID stays in exactly one group.
- Exclude recoveries from duplicate counts, severity, corroboration and group IDs.
- Use the episode lifecycle in architecture section 3.3.
- Closure is always a human action.

## Consequences
Counts and recommendations are no longer distorted by recoveries. A vocabulary of recovery phrases is needed, maintained per application. Validation needs more than a quiet period (ADR-012).
