# ADR-001: Deterministic rules decide; models only assist

**Status:** accepted by the sponsor (decisions 6 and 10, explainable operational recommendations in scope). This is subject to independent BA and QA review.  
**Date:** 2026-12-22 (v1); updated 2026-12-22 (v2, after sponsor decision)

## Context
The bank's DLP rules block external LLMs. Operators and auditors must be able to see why CMON recommended a call. The sponsor asks for explainable recommendations, approves local models only for evaluation and synthetic proof of concept, and does not approve autonomous action.

## Decision
Recommendations, severities, event types, risk tiers, root-cause ranking and customer impact come only from deterministic, versioned rules and approved reference data. A model, if one is ever used, may only draft wording, rank documents or propose dictionary entries for human approval. Its output is labelled INFERRED with citations and is checked deterministically. Models live outside the core, behind an interface with a deterministic default.

## Consequences
Every recommendation can be reproduced and explained. Model quality cannot change a decision. Some flexibility is lost: new behaviour needs a rule or reference-data change, a review and a regression test.
