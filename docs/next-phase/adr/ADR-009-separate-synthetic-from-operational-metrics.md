# ADR-009: Metrics separate synthetic, pilot and production results

**Status:** accepted by the sponsor (baseline measurement in the approved sprint scope; success measured by verified business value). This is subject to independent BA and QA review.  
**Date:** 2026-12-22 (v1); updated 2026-12-22 (v2)

## Context
The sponsor requires synthetic test results to be distinguished from actual operational benefits. Success is measured by operational intelligence, less unnecessary administrator intervention, better investigation quality and verified business value, not by screens, workflows or test counts.

## Decision
Every metric record has an environment tag. Reports never mix environments. "Verified hours saved" requires a measured baseline in the same environment and team. Synthetic figures always carry the label "synthetic test result".

## Consequences
No overstated benefit claims. A baseline study is needed before any value can be reported (D10).
