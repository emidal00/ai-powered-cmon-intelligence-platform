# ADR-001: Deterministic rules decide; models only assist

**Status:** proposed (awaiting sponsor approval)  
**Date:** 2026-12-22

## Context
The bank's DLP rules block external LLMs. Operators and auditors must be able to see why CMON recommended a call. The sponsor asks for explainable recommendations and AI-generated summaries.

## Decision
Recommendations, severities, risk tiers and customer impact come only from deterministic, versioned rules. A model, if one is ever approved, may only draft wording or rank documents, and its output is labelled INFERRED with citations.

## Consequences
Every recommendation can be reproduced and explained. Model quality cannot change a decision. Some flexibility is lost: new behaviour needs a rule change, a review and a regression test.
