# ADR-009: Metrics separate synthetic, pilot and production results

**Status:** proposed (awaiting sponsor approval)  
**Date:** 2026-12-22

## Context
The sponsor requires synthetic test results to be distinguished from actual operational benefits.

## Decision
Every metric record has an environment tag. Reports never mix environments. "Verified hours saved" requires a measured baseline in the same environment.

## Consequences
No overstated benefit claims. A baseline study is needed before any value can be reported (D10).
