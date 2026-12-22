# ADR-007: Local-only AI, introduced in approved stages

**Status:** accepted in part by the sponsor (decision 6): local models approved for architecture evaluation and synthetic-data proof of concept only. Use with real data remains open (D7).  
**Date:** 2026-12-22 (v1); updated 2026-12-22 (v2)

## Context
External AI APIs are not allowed. Local small models may help with summaries, retrieval and dictionary authoring, but carry risks: false claims, data handling and operating cost. Real bank data must stay within an approved bank environment.

## Decision
- K1, deterministic retrieval with no model, is the default.
- Alternatives A1–A4 (local-slm-integration-alternatives.md) may be evaluated in the development environment **on synthetic data only**. A4 (offline dictionary authoring) comes first, then A2 (drafting with citations).
- Models live in a separate package behind interfaces with deterministic defaults. The core never imports them, never opens a socket, and never depends on them.
- No external calls at any stage.
- Any use with real data requires a separate sponsor decision and a security review.

## Consequences
Useful features arrive without waiting for model approval. Model benefits are evaluated honestly on synthetic data first, with the limits of that evaluation stated.
