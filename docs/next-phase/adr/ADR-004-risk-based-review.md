# ADR-004: Risk-based review tiers replace per-alert acknowledgement

**Status:** proposed (awaiting sponsor approval)  
**Date:** 2026-12-22

## Context
Ticking every alert adds manual work, contrary to CMON's purpose. Critical or conflicting evidence must still be reviewed individually.

## Decision
Three deterministic tiers: A, group acknowledgement; B, highlighted evidence; C, every alert. Conflict signals, CRITICAL alerts, CALL recommendations, overrides, flapping and TIER1 applications force tier C. The ledger records the tier and its reasons.

## Consequences
Less work on low-risk repetitive groups, with no less scrutiny on risky ones. The tier rules themselves must be validated and approved (D3, D4).
