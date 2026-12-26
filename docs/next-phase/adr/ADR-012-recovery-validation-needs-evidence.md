# ADR-012: Recovery validation needs evidence, not only a quiet period

**Status:** proposed by the Architect (v2) in response to sponsor correction (b). Pending independent BA and QA review.  
**Date:** 2026-12-22

## Context
The sponsor corrected v1: a quiet period alone does not prove service recovery. A monitoring tool that stops reporting produces the same silence as a recovered component.

## Decision
`RECOVERY_VALIDATED` requires all four:
1. an explicit RECOVERY event;
2. the quiet period without recurrence (15 min default; per application and per condition);
3. **monitoring availability**: every source that reported the problem has reported again (a heartbeat or any alert on the resource) within 2 × the expected reporting interval of the end of the quiet period;
4. **confirmation** where policy requires it (default: CRITICAL or TIER1): a second source's recovery, or an explicit healthy check from another source.

Heartbeats are a separate input type and are never grouped as alerts. Each failed check is a visible blocker and a missing-information item. Validation is evaluated at an explicit `as_of`. Validation never closes anything and does not change the recommendation in Sprint 1 (D16).

## Consequences
Fewer false "recovered" states. Where tools expose no heartbeat or last-poll data, validation is never reached (D21). That is shown honestly rather than assumed. More TIER1 recoveries wait for confirmation (D2).
