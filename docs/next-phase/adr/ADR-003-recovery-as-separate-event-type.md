# ADR-003: Recovery is a separate event type that never counts as a duplicate and never auto-closes

**Status:** proposed (awaiting sponsor approval)  
**Date:** 2026-12-22

## Context
Today's grouping merges recovery wordings such as "Response time normal" into the failure group and counts them as duplicates (gap G1). The sponsor requires correlation without inflation, and validation before closure.

## Decision
Classify each alert as PROBLEM, RECOVERY or UNCLASSIFIED, using the source state field first, then the application dictionary. Pair recoveries with problem episodes by condition key. Exclude recoveries from duplicate counts, severity and corroboration. Use the episode lifecycle from architecture section 3.2. Closure is always a human action.

## Consequences
Counts and recommendations are no longer distorted by recoveries. A dictionary of recovery phrases is needed, and the quiet period has to be chosen (D1).
