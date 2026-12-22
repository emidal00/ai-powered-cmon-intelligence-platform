# ADR-010: Cross-source correlation by catalogue topology and transparent scoring

**Status:** proposed by the Architect (v2). Pending independent BA and QA review, and sponsor sign-off on weights (D18).  
**Date:** 2026-12-22

## Context
The sponsor brought forward cross-source correlation and explainable recommendations. The demonstration must distinguish symptoms from probable root causes without a hardcoded answer. There is no labelled operational data to train or validate a learned model.

## Decision
- Link problem groups into *situations* when they are in the same country, mapped, at or above WARNING, within 10 minutes of each other, and on the same component or connected by a directed catalogue path of at most 2 hops.
- Rank candidate components with six printed, additive features: deepest affected (+3), explains others (+0–3), earliest (+2), condition-class hint (±1), corroborated (+1), highest severity (+1). Ties are broken deterministically.
- Always show alternatives, probable symptoms, conflicting evidence and missing information.
- Never state a cause as fact. The output is INFERRED with fixed confidence wording.

Details are in correlation-strategy.md.

## Alternatives considered
- **Time-only clustering**: simple, but merges unrelated concurrent noise and gives no direction. Rejected.
- **Bayesian or learned causal model**: potentially better, but opaque and unvalidated without labelled data. Deferred until approved feedback with confirmed root causes exists.
- **Topology without scoring** (deepest affected only): too brittle when the catalogue misses edges or a provider is silent. Rejected in favour of multiple printed signals.

## Consequences
Operators can recompute every ranking by hand. Quality depends on catalogue completeness, and the weights are hand-set. Both limits are made visible through missing information and the alternatives list, and are revisited after the pilot (D18).
