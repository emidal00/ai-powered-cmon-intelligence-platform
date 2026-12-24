# QA report: Noise Reduction (WS1) and Alert Gap Analysis (WS2), Sprint 2

Nour (QA Engineer), 2026-12-24. The final target is local branch **int-s2 at 059cb5b**, which contains every developer fix and the rulings on BR-V1, V2, V5 and V6, B-1, B-3, B-4 and B-5. Synthetic data only: invented country codes and no IP addresses. Nothing has been merged into main.

## 1. Summary for the Owner

| Question | Answer |
|---|---|
| Does the system find the problems we planted? | **Yes.** At 1,000, 10,000 and 100,000 alerts it found every planted item, in every window that contained it, both with and without the Knowledge Base: duplicates, storms, flapping links, self-recoveries, false-positive candidates, repeated alerts, unmonitored components, silent rules (confirmed by telemetry, and not confirmed without it), conflicting rules, duplicate rules and impossible thresholds. Nothing planted was wrongly labelled. No safety trap failed: a CRITICAL recovery was never called a false positive, and a rule that was only quiet in a short window was never called a confirmed gap. |
| Does it match Abd's business expectations, written before any run? | **Yes, apart from one accepted reading.** 173 of 178 expected values match under the rulings. The 5 that differ are all in SC-05 XB. The engine counts episodes per condition, which is the alternative Abd wrote down in advance, so these are not defects. Alert Gaps matches every scenario exactly. |
| Is it fast enough? | **Yes, for operational use.** The default 2-hour view responds in under 1 s per country over HTTP at 2,500 alerts and in about 1.6 s per country at 10,000. A 24-hour view takes about 3.5 s per country over HTTP at 2,500 alerts and about 5 s per country at 10,000. Omar's D-4 fix cut multi-day views by 4 to 5 times. The remaining limit is a whole multi-week dataset at 100k scale, where the core correlation step is slow (L-1). |
| Were the defects fixed? | **Yes.** All 8 defects reported in this cycle are fixed and retested (D-1 was closed as not a defect). The full suite gives 1,661 passed and 0 failed on 059cb5b. The noise, gaps and portal browser flows pass on desktop and phone. |
| Can I trust the savings figure? | **It is now realistic, but it is still an estimate.** Duplicates inside an active CALL incident are excluded (B-1). On the XA demo shift that gives 0 alerts avoided, which is correct: all 6 duplicates there are incident evidence. The minutes per review is a placeholder, and no cost is shown unless a rate is supplied. |
| Recommendation | **Both modules are ready for your acceptance review.** One open rule question and the known limitations are in sections 6 and 8. |

## 2. Expected versus actual

### 2.1 Planted datasets

The seeded generator (`tests/qa_scale/gen_scale.py`) plants known items and writes a manifest of each one. The evaluator (`tests/qa_scale/evaluate.py`) runs both engines the way the web server does and scores the results against that manifest. The developers have not seen the manifest.

| Size | Countries | Span | Planted alerts | Windows | Variants |
|---|---|---|---|---|---|
| 1,000 | 3 | 1 day | 165 | 15m, 30m, 1h, 2h (default), 24h, custom range, whole dataset | with KB, without KB, without Defined Alerts |
| 10,000 | 4 | 2 days | 440 | same 7 | with KB, without KB (plus Defined Alerts absent at 1k) |
| 100,000 | 10 | 7 days | 1,650 | 15m, 2h, 24h; whole dataset for timing | with KB, without KB |

**Windows behave as specified:**
- 15m shows only what happened in the last 15 minutes.
- The custom range (6 h to 4 h before the reference time) shows only the old duplicate planted 5 h back.
- 24h and the whole dataset include that old duplicate.
- At 2h, a recovery whose problem started before the window is reported as "problem outside window; not a confirmed recovery".
- The noise and gaps tabs report the same window and the same alert count in every run.

### 2.2 Abd's business scenarios

| Scenario | Ruled expectation | Actual on 059cb5b | Result |
|---|---|---|---|
| SC-01 DB outage cascade with CALL | 10 → 5 groups → 2 situations; DUP 3, marked "no notification change" (B-1); SR 5; FP 1 | All match; CALL duplicates `noise_candidate: false` | **PASS** (was PARTIAL: D-8) |
| SC-02 flapping link, 2h | FLAPPING 1; REPETITIVE 0 (BR-V1); FP 1, on sw08 only (BR-V2) | All match | **PASS** (was FAIL against business) |
| SC-02, 30m | FLAPPING limited; no FP (BR-V6) | FP 0; FP and FLAPPING shown as "limited" | **PASS** |
| SC-03 storm | STORM 1 (24); DUP 0 as separate lines, 12 listed under the storm (B-4); SR 12; nothing marked planned or suppressed; "check for a planned change" | All match | **PASS** (was PARTIAL: D-8) |
| SC-04 transient CPU, KB present | FP 3 MEDIUM; REP 1; SR 4; CRITICAL never FP; BR-V5 must **not** apply with a KB | FP 3, SR 4, pay-db not FP | **PASS** |
| SC-05 duplicates XB/XA | DUP 2 (correct recommendations); XA isolated | Match. Episodes per condition: 3 situations, 70 %, 3.33 per situation | **PASS** (Abd's pre-declared alternative reading) |
| SC-06 window edge | 2h: no SR and "problem outside window"; 15m: n/a; custom: SR 1 | Match | **PASS** |
| SC-07 monitoring gaps, 2h and 15m | 9 findings (5 CONFIRMED, 3 INSUFFICIENT, 1 MISSING); 15m: 7 | Match. BLIND_SPOT text no longer claims pay01 alerted (B-5) | **PASS** |
| SC-08a no KB | FP 0; 4 withheld, each with its reason (BR-V5) | FP 0; 4 withheld: "within 10 min of … xa-cb-db01 (CRITICAL); no KB to rule out a link" | **PASS** (Abd accepts this as the safe outcome) |
| SC-08b no telemetry / SC-08c no catalogue or Defined Alerts | b: 8 findings; c: 0, every check "unavailable" with its reason | Match | **PASS** |

**Scoring by rule set.** Against the **ruled** expectations, 173 of 178 values match. Before the rulings, the actual results matched the then-current spec in SC-02 and SC-08a but not the business expectation. The rulings brought the spec into line with the business view.
- SC-02: REPETITIVE 1 → 0, FP 2 → 1.
- SC-02 at 30m: FP 2 → 0.
- SC-08a: FP 2 → 0, with 4 withheld.
- SC-03: separate DUPLICATE lines 12 → 0; the 12 duplicates are now listed under the storm.

The full side-by-side tables are in `actual/abd-scenarios-compare-465adca.txt` (before the fixes) and `actual/abd-scenarios-compare-059cb5b.txt` (final).

## 3. Detection accuracy by finding type (059cb5b, with KB, all windows pooled)

"Findings" includes the side findings the rules allow. For example, a flapping link also yields DUPLICATE groups, and conflicting rules also appear in the silence summary per source.

| Module | Finding type | 1k planted / recall / precision | 10k planted / recall / precision | 100k planted / recall / precision |
|---|---|---|---|---|
| Noise | DUPLICATE | 27 / 100 % / 100 % | 68 / 100 % / 100 % | 100 / 100 % / 100 % |
| Noise | STORM | 18 / 100 % / 100 % | 44 / 100 % / 100 % | 70 / 100 % / 100 % |
| Noise | FLAPPING | 12 / 100 % / 100 % | 32 / 100 % / 100 % | 60 / 100 % / 100 % |
| Noise | SELF_RECOVERED | 15 / 100 % / 100 % | 36 / 100 % / 100 % | 60 / 100 % / 100 % |
| Noise | FALSE_POSITIVE_CANDIDATE | 9 / 100 % / 100 % | 24 / 100 % / 100 % | 60 / 100 % / 100 % |
| Noise | REPETITIVE | 9 / 100 % / 100 % | 24 / 100 % / 100 % | 60 / 100 % / 100 % |
| Gaps | COMPONENT_UNMONITORED | 21 / 100 % / 100 % | 56 / 100 % / 100 % | 90 / 100 % / 100 % |
| Gaps | RULE_SILENT, confirmed by telemetry | 21 / 100 % / 100 % | 56 / 100 % / 100 % | 90 / 100 % / 100 % |
| Gaps | RULE_SILENT, no telemetry (never CONFIRMED) | 21 / 100 % / 100 % | 56 / 100 % / 100 % | 90 / 100 % / 100 % |
| Gaps | RULE_CONFLICT | 21 / 100 % / 100 % | 56 / 100 % / 100 % | 90 / 100 % / 100 % |
| Gaps | RULE_DUPLICATE | 21 / 100 % / 100 % | 56 / 100 % / 100 % | 90 / 100 % / 100 % |
| Gaps | THRESHOLD_SUSPECT (cannot fire) | 21 / 100 % / 100 % | 56 / 100 % / 100 % | 90 / 100 % / 100 % |

(1k covers 7 windows; 10k covers 7 windows; 100k covers 15m, 2h and 24h. Planted counts are summed over the windows that contain each item.)

- **Trap violations:** 0 at every size.
- **Storm folding (B-4):** at 10k and 100k, nearby plants widen the storms, and most planted duplicates then fall inside a storm. Abd's B-4 ruling lists such duplicates under the storm finding (`duplicates`), not as separate lines. I count a planted duplicate listed there as detected. This applied to 38 of 68 at 10k and 58 of 100 at 100k. The summary still counts them.
- **Without the KB:** noise accuracy is identical, at 100 % on every type.
  - COMPONENT_UNMONITORED reads "unavailable: needs an approved catalogue".
  - Silent rules become "missing knowledge" enhancements rather than confirmed gaps, which is the intended lower confidence.
- **Without Defined Alerts:** rule checks read "unavailable", and an unmonitored component is reported as MISSING_KNOWLEDGE with the tools named (D-6).

## 4. False positives and missed detections

| Source | False positives | Missed |
|---|---|---|
| Planted 1k / 10k / 100k | 0 / 0 / 0 | 0 / 0 / 0 |
| Abd scenarios (ruled) | 0 | 0 (the 5 SC-05 differences are the accepted per-condition reading) |
| Found during the cycle and fixed | FP on flapping links and on outage symptoms without a KB (now ruled out by BR-V2, V5 and V6); REPETITIVE on flapping links (BR-V1) | 15 self-recoveries missed when titles used opposite words such as down/up (D-8, fixed) |
| Background resources without a catalogue | About 650 (2h) to 9,800 (whole dataset) "missing knowledge" enhancement lines at 10k. These are correct but long (L-5) | |

## 5. Processing time and scalability (059cb5b)

Engine wall time in seconds, as the **total over all countries** (one call per country, run one after another). Pure Python, one process, on a 4-core machine. Each operator view shows one country, which takes roughly the total divided by the number of countries.

| Size | Countries × alerts | Window | Noise total (before D-4) | Gaps total | Noise per country | Peak memory |
|---|---|---|---|---|---|---|
| 1k | 3 × 330 | 2h / 24h / whole | 0.3 / 1.1 / 1.6 | 0.1 / 0.6 / 0.9 | under 0.6 | 47 MB |
| 10k | 4 × 2,500 | 15m / 2h | 1.4 / 1.8 (2.9) | 0.1 / 0.4 | 0.4 / 0.5 | |
| 10k | 4 × 2,500 | 24h | 11.7 (27.0) | 7.9 | 2.9 | |
| 10k | 4 × 2,500 | whole, 2 days | 30.1 (136) | 21.9 | 7.5 | 187 MB |
| 100k | 10 × 10,000 | 15m / 2h | 12.7 / 15.8 (17.0 / 22.2) | 0.5 / 1.9 | 1.3 / 1.6 | |
| 100k | 10 × 10,000 | 24h | 49.5 (215) | 24.1 | 5.0 | 208 MB |
| 100k | 10 × 10,000 | whole, 7 days | 1,243 | 1,080 | about 124 (gaps about 108) | 731 MB |

HTTP response time, 10k dataset, one country (2,500 alerts), raw uploaded store (build 4.5 s):

| Route | 2h | 24h | 48h custom range |
|---|---|---|---|
| /api/noise | 0.67 s (was 0.53) | 3.45 s (was 5.86) | 5.93 s (was 27.3) |
| /api/state | 0.53 s | 2.0 s | 4.5 s |

**Where it stops being usable.**
- Operational windows (15m to 24h) stay within seconds per country up to 10,000 alerts per country.
- After D-4, the remaining cost is in the core correlation step, `analyse()`, rather than in noise assessment. Omar measured `analyse()` at 899 s against noise at 143 s for the 100k whole dataset.
- Multi-week uploaded datasets at that scale should be analysed in date-filtered slices until analyse() is optimised (L-1).

## 6. Defects found and resolved

| ID | Defect (expected vs actual) | Owner | Retest result |
|---|---|---|---|
| D-1 | `?window=` blank: noise 400, gaps 200 | Dev-2 | **Closed, not a defect.** Over real HTTP, `parse_qs` drops blank values (verified), so both return 200 with the default. The 400 came only from calling the handler directly |
| D-2 | Uploaded dataset with no window: noise used the whole dataset, gaps used 2h | Dev-2 | **PASS** (71e789a): both cover 26 of 26 alerts, "whole dataset (uploaded mode)" |
| D-3 | Preview gaps "full" returned the 2h preset | Dev-2 | **PASS** (71e789a) |
| D-4 | Long windows too slow: a scan over all pairs in progressive.correlation_graph | Omar | **PASS** (2ddafa8/059cb5b): 10k whole noise 136 → 30 s; 100k 24h 215 → 49 s; HTTP 48h 27.3 → 5.9 s. Byte-identical results: accuracy unchanged |
| D-5 | No catalogue: the capability text did not say why silent rules could not be assessed | Dev-2 | **PASS**: "unavailable: needs an approved catalogue" |
| D-6 | No Defined Alerts: COMPONENT_UNMONITORED read "limited" but reported nothing | Dev-2 | **PASS**: MISSING_KNOWLEDGE finding naming the tools |
| D-7 | XA mb-svc-auth: Overview said "is not monitored" while gaps said missing knowledge | Omar | **PASS** (059cb5b over HTTP): "no monitoring recorded in catalogue XA-CAT-1 and no Defined Alerts supplied for it; monitoring not confirmed (missing knowledge)". "is not monitored" appears in no tab |
| D-8 | A recovery is not linked when titles use opposite words (down/up, unreachable/reachable), so a recovered CRITICAL database read as ongoing | Omar | **PASS**: SC-01 SR 5, SC-03 SR 12, SC-04 SR 4 |
| B-1, B-3, B-4, B-5 | Abd's challenges: CALL duplicates marked as noise; internal keys in titles; 12 identical lines in a storm; BLIND_SPOT wording | Omar, Tala, Dev-2 | **PASS** in SC-01, SC-02, SC-03 and SC-07 output |
| QA test | My savings test assumed avoided = P − G; under B-1 it is P − G − duplicates inside an active incident | Nour | **Updated**: also checks that the formula names the exclusion |

**Regression on 059cb5b:**
- `pytest`: 1,661 passed, 0 failed.
- Browser flows `noise_flow.js`, `gaps_flow.js` and `portal_flow.js`: PASS on desktop (1440 px) and phone (390 px).

**Open rule point: SC-02 flap cycle count (not a defect in the flapping decision).**
- The flapping decision counts recoveries inside the 60-min window, inclusive, as Adam ruled. All 4 recoveries in SC-02 count. At as_of − 60 min there is the *problem* (02:00), not a recovery.
- The finding text, however, shows `flap_count`, the number of times the problem came back after a recovery (3), and calls it "3 problem-recovery cycles". The scenario has 4 cycles.
- Expected: "4 problem-recovery cycles", or "came back 3 times after recovering".
- Minor wording point for Omar; it does not change any classification.

**Dev-2's question.** A CONFIRMED finding may carry a missing_information note about the sample interval when 2× the duration was used. This is acceptable if it reads as a note ("sample interval not stated; 2 × duration used") and the telemetry itself shows the condition held. In my telemetry cases, missing_information is empty, which is also correct.

## 7. Abd's business validation (from `business-validation.md` and its ruled update §4a, on the team branch)

| Area | Abd's verdict before the fixes (465adca) | Status on 059cb5b after the rulings |
|---|---|---|
| WS2 Alert Gaps | Accept for Owner preview; wording fix B-5 | B-5 done; every class matches |
| WS1 counts, duplicates, storm, windows, country separation | Accept for preview | Unchanged; B-4 storm grouping done |
| WS1 false positives and self-recovery | Not yet acceptable: D-8, B-1 and the BR-V1, V2, V5 and V6 decisions needed | D-8 fixed; B-1 and BR-V1, V2, V5 and V6 adopted; all scenarios match the ruled expectations |
| Savings | Not validated; must exclude CALL duplicates and FP candidates; no cost without a baseline | Exclusion implemented (B-1): XA T2 shows 0 alerts avoided, because all 6 duplicates are incident evidence. The formula and its exclusion are shown. No cost without a supplied rate |

Abd's business rules, as adopted:
- **BR-V1:** a flapping link gets no separate "repeated" finding, so one fault is not counted twice.
- **BR-V2:** a flapping link is never a false-positive candidate. Flapping means real instability.
- **BR-V5:** without a KB, nothing within 10 min of a CRITICAL or CALL episode is labelled a false positive. The label is withheld and the reason given.
- **BR-V6:** no false-positive labels in windows too short to rule out flapping.

**Open business point (from Omar, accepted by Abd).**
- BR-V5 also withholds the label from hr-app01 in SC-08a. Without a KB, nothing shows hr-app01 is unrelated to the outage.
- Abd originally expected 1 false-positive candidate and now accepts 0 as the safe outcome.
- If the Owner wants such cases labelled, the rule would need a catalogue.

## 8. Remaining limitations

| ID | Limitation |
|---|---|
| L-1 | Whole multi-week datasets at 100k scale are slow in the core correlation step, analyse() (Omar: 899 s for 100k whole). Analyse long uploads in date slices; operational windows are unaffected |
| L-2 | `/api/noise.csv` and `/api/alert-gaps` need the portal store. On a raw uploaded store they return 404 |
| L-3 | On a raw store, the reference time is the latest alert, not the wall clock. The window echo states this |
| L-4 | Offline preview files hold the preset windows only. A custom range needs the live server, and the preview says so |
| L-5 | Without a catalogue, large datasets produce hundreds to thousands of "missing knowledge" enhancement lines. They are correct but need grouping or paging for operators |
| L-6 | SELF_RECOVERED cannot confirm that no action was taken until the action ledger is read (B-6) |
| L-7 | The savings minutes per review is a placeholder (3 min) until the D10 baseline is agreed. Cost is shown only with a supplied rate |
| L-8 | The flap finding says "3 cycles" where 4 recoveries were counted (wording, section 6) |
| L-9 | The mobile T2 snapshot cannot tell 1h, 2h and 24h apart. These windows were verified with the scale datasets |

Consistency checks closed:
- windowing is shared through cmon.window;
- CSV output equals JSON output and uses the shared export header;
- the capability key is `analysis` in both modules;
- window and counts are the same in both tabs.

## 9. How to reproduce

```
PYTHONPATH=src python tests/qa_scale/gen_scale.py 10000 --out /tmp/qa10000
PYTHONPATH=src python tests/qa_scale/evaluate.py /tmp/qa10000 --out r10000.json   # --windows 2h,24h --variants full,nokb
python tests/qa_scale/accuracy.py r10000.json
PYTHONPATH=src python tests/qa_scale/run_abd.py <validation>/scenarios --out abd_actual.json
python tests/qa_scale/compare_abd.py <validation>/scenarios abd_actual.json
```

Results: `actual/r1000.json`, `actual/r10000.json`, `actual/r100000.json` and `actual/abd-scenarios-*-059cb5b.*`.
