# ADR-008: Feedback takes effect only through validated, approved, versioned changes

**Status:** accepted by the sponsor (decision 7), **amended**: owner validation and independent approval. This is subject to independent BA and QA review.  
**Date:** 2026-12-22 (v1); amended 2026-12-22 (v2)

## Context
The sponsor requires feedback to be validated by the relevant technical or application owner **and** independently approved before it affects recommendations. No automatic retraining.

## Decision
- A feedback record passes two gates: validation by the owner of the affected component or application, then approval by an independent person (neither the submitter nor the validator). Both are ledger entries.
- Only then does it produce a versioned change to dictionaries, catalogue, known errors, false-positive annotations or threshold proposals.
- Each change runs the synthetic regression suite before publication.
- No model weights are changed.

## Consequences
Learning is controlled and auditable, but slower than automatic learning. Owners and approvers need capacity and deputies (D8, D13).
