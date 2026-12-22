# ADR-004: Risk-based review tiers replace per-alert acknowledgement

**Status:** accepted by the sponsor (decision 5). The tier A eligibility list is pending BA confirmation (D3). *W6 status: the BA confirmed the list (requirements R3.14, ba-w6-notes.md); sponsor confirmation of D3 is still pending.* This is subject to independent BA and QA review.  
**Date:** 2026-12-22 (v1); updated 2026-12-22 (v2)

## Context
Ticking every alert adds manual work, contrary to CMON's purpose. Critical or conflicting evidence must still be reviewed individually. The sponsor approved risk-based review. WARNING-level groups may use group acknowledgement only when eligibility rules are satisfied.

## Decision
Three deterministic tiers:
- **A**, group acknowledgement: max severity ≤ WARNING, plus every other eligibility rule.
- **B**, highlighted evidence.
- **C**, every alert.

Conflict signals, CRITICAL alerts, CALL recommendations, overrides, flapping, TIER1 or UNKNOWN criticality at MAJOR or higher, customer-impact evidence and long-running situations force tier C. A group that shares a situation with other groups is never tier A. Sprint 1 computes and displays tiers. Sprint 2 enforces them in the workflow and records them in the ledger.

## Consequences
Less work on low-risk repetitive groups, with no less scrutiny on risky ones. The tier rules themselves must be validated (D3, D4).
