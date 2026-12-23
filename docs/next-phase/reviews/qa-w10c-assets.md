# QA W10c: independent test assets (interim: part 1 of 2)

Lara (QA). Run 2026-12-22/23 on `claude/gracious-ride-srn1fm`. The PI-2 gate and property test ran at 4abb426–dc044e0; the held-out correlation ran at f081a9b.
All figures are synthetic test results. Assets are in `/tmp/claude-0/s/147304120023/scratchpad/w10c/qa/`.

No asset uses developer ground truth or `synthetic.generate_planted_history`. The oracles are mine and were written from the criteria text and my own construction.

## Delivered in part 1

| Asset | What it checks | Result (my run) |
|---|---|---|
| `pi2_gate.py` (my own planted Poisson history; true rate per key, log-uniform from a 10-day to a 6-hour mean gap) | PI-2 gate (sprint-plan 9.10.7): Brier score no worse than `naive_recent`; calibration within 0.10 in every 5-bin with ≥ 20 cases. Also exact matches: episodes, coverage hours, probability = 1 − exp(−n/h·24), `naive_recent`, A-17 status, A-18 text and label | **200 seeds × 40 keys (6241 forecasts): PASS.** Brier 0.1774 vs naive 0.3588 (true-rate floor 0.1690). Bins: 0.166/0.176, 0.308/0.313, 0.500/0.515, 0.699/0.700, 0.899/0.905. Exact matches 0 mismatches; A-17 and A-18 0 mismatches |
| `pi2_blocks.py` | Stability of the gate at 25 seeds | **2 of 8 disjoint 25-seed blocks FAIL the 0.10 bin rule**, on the 0.0–0.2 bin (n = 28 obs 0.071 vs p 0.174; n = 67 obs 0.269 vs p 0.158). The errors go in both directions, so this is noise, not bias |
| `prop_critical.py` (Abd's property, ADR-004) | Every record with any CRITICAL alert is tier C, and a tier reason names that alert | **PASS, 386 records, 0 exceptions:** synthetic seeds 1–20 (303, briefing-only: tier C with the generic reason), my random report-backed sets (52), every mobile snapshot and variant (31) |
| `r1215.py` | Dedicated R12.15b/c case: a new reason (T4) arrives while F1 is PENDING_APPROVAL | **PASS:** one `follow_up_trigger` (T4); F1 stays pending; approval refused, "…T4 … return the record to the analyst", logged (+1); after return and resubmit, approved; 10 refiring updates write nothing |
| `t_comparator_w10c.py` | R12.21 as revised by Abd (dc044e0), with baseline B now carrying `alert_index` | **45 PASS, 0 FAIL**, including "T5, D5", "T2, D2, T4, T5, D5", "T2, D2, T4, T5, D5, T8 (…alert_index)", "T8 (snapshot has no alert_index)", and no line for baseline B. I agree with the revised rule |
| `heldout_corr.py` (my own topologies in country XC, built through `reference_from_documents`: gateway, 2–4 services, DB, host, storage, switch; a second application sharing storage in about half the cases; one isolated noise component) | precision@1/@3 for the injected root; link precision and recall over alert pairs against my oracle (correlation-strategy 2.2 L1–L3: path ≤ 2 edges in either direction, activity within 10 min, connected components); noise never linked; reversed-order determinism | **60 cases, plain: P@1 60/60, P@3 60/60, link precision 1.000, recall 1.000 (tp 399), noise linked 0, 0 non-deterministic.** Skew mode (one dependent alert 45 s before the root, inside `lead_tolerance`): the same. 24 dependents fall outside the root's situation by the 2-hop/10-min rule, as specified |

Corrections to my own oracle during this run, both now in the code:
1. At first I linked all transitive dependents. The spec limits links to 2 hops.
2. I then left out the L2 10-minute window. Both fixes made the oracle match the spec. The engine was right both times.

## Recommendations

- **PI-2 gate: run with at least 200 seeds × 40 keys, not 20–25.** At 25 seeds the 0.0–0.2 bin has only about 30–70 cases, and its observed rate moves by ±0.10 from seed noise alone. This fits Tala's note about correlated forecasts. **My gate verdict is PASS (200 seeds).** I recommend that SDN-11's "show to analysts" step cite this run.
- **Abd's three 0.90 targets (SRQ-3): adopted, with conditions.**
  - Score on my own planted history (never the developer's).
  - Use at least 200 scored items over at least 20 seeds.
  - Report "n of m" and the Wilson 95% lower bound, which must be ≥ 0.85.
  - Specific conditions:
    - **AC-SR1-5:** add decoy edges (equal co-occurrence, no causal link). The false-proposal rate on decoys must be ≤ 0.05.
    - **AC-SR3-6:** add an equal number of non-pattern random bursts as negatives.
    - **AC-SR6-4:** also report top-1. The negative control (AC-SR6-5) stays at 100%.

## Still to do in part 2

- V-ACK false-grouping set (R16.4, one pair per signature dimension, target 0).
- Security scenario pack. The four-eyes, Q7 and side-log cases are in other reports already; this pack adds XSS in KB text and a route audit (R10.11–R10.13).
- The one-command regression runner (`run_all.sh <branch>`) that bundles every script from W10b3–W10g and W10c with a PASS/FAIL summary.

Lara (QA)
