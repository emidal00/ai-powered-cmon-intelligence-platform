# ADR-008: Feedback takes effect only through approved, versioned changes

**Status:** proposed (awaiting sponsor approval)  
**Date:** 2026-12-22

## Context
The sponsor requires feedback to be reviewed before it affects decisions, and no automatic retraining.

## Decision
Feedback records are reviewed under four-eyes. Approved feedback produces versioned changes to dictionaries, known errors, false-positive annotations or threshold proposals, which go through code review and regression tests. No model weights are changed.

## Consequences
Learning is controlled and auditable, but slower than automatic learning.
