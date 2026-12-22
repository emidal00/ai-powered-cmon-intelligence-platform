# ADR-007: Local-only AI, introduced in approved stages

**Status:** proposed (awaiting sponsor approval)  
**Date:** 2026-12-22

## Context
External AI APIs are not allowed. Local small models and RAG may help with summaries and investigation steps, but carry risks: false claims, data handling and operating cost.

## Decision
Stage K1: deterministic retrieval, no model. K2: local embeddings, only after sponsor approval. K3: local SLM drafting from cited, retrieved items, only after separate approval and an evaluation on synthetic data. No external calls at any stage.

## Consequences
Useful features arrive without waiting for model approval. Model benefits come later, and only when they are proven.
