# ADR-005: Every statement is labelled OBSERVED, DERIVED, INFERRED or UNKNOWN

**Status:** accepted by the sponsor (evidence labels in the approved sprint scope; decision 9). This is subject to independent BA and QA review.  
**Date:** 2026-12-22 (v1); updated 2026-12-22 (v2)

## Context
The sponsor requires a clear difference between observed facts and inferred conclusions. Customer impact must stay UNKNOWN without explicit evidence.

## Decision
Every briefing and situation statement carries one label and its references: alert IDs, a rule ID, or a catalogue or dictionary version. UNKNOWN is a first-class answer. It is used for customer impact without evidence and for every missing-information item. Root-cause ranking is always INFERRED.

## Consequences
Analysts and approvers can see at a glance what is fact and what is inference. Briefings get longer. The web panel uses label badges to keep them scannable.
