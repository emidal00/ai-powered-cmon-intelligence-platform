# Scenarios v2: ambiguous, incomplete and misleading alerts

Abd (Business Analyst), 2026-12-24. All expectations were written before any
engine run, and all data is synthetic (XA/XB, documentation IP ranges).

| File | Owner's case | Safe expected outcome |
|---|---|---|
| sc-09-raw-incomplete-rows | no resource; no or unknown severity; unknown state; IP-only | 4 rows refused with reasons, 3 accepted, 1 DUPLICATE; IP stays unmapped |
| sc-10-severity-and-state-traps | severity contradicts title; misleading "OK"; recovery with no problem | group takes max severity (CALL); "OK" title is not a recovery; orphan recovery is not SELF_RECOVERED |
| sc-11-title-ambiguity | near-identical titles; same condition worded by two tools | 6 separate groups, DUPLICATE 0; proposes B-7 (identifier tokens matter) |
| sc-12-clock-skew-and-order | out-of-order input; clock skew | a recovery stamped before its problem does not close it; output identical under shuffle |
| sc-13-storm-boundary | 19 vs 20 | XA 19 gives STORM 0; XB 20 gives STORM 1; no cross-country storm |
| sc-14-maintenance-burst | maintenance burst looks like an outage | 6 CALLs kept, FP 0, no "planned" label; change calendar stated as missing |
| sc-15-defined-alerts-missing-thresholds | missing thresholds | MISSING_KNOWLEDGE per field; no CONFIRMED except the > 120 % control |
| sc-16-catalogue-contradicts-alerts | catalogue contradicts alerts | MISSING_KNOWLEDGE; CONFIRMED_GAP 0; no country or category rewrite |

## How to run

- sc-09 uses the intake path (MAP-XA-SINF-1). The others take the same inputs as sc-01..sc-08.
- For sc-12, also run 3 seeded shuffles and diff the output.
- Each `must_not_flag` entry counts as a business FAIL if it occurs.
- Where a scenario lists an `acceptable_degradation` (sc-11), that path passes evidence checks but is recorded as challenge B-7.
