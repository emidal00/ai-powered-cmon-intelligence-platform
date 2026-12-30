# QA report v2: Noise Reduction and Alert Gap Analysis, integrated build

*Nour (QA). Synthetic data only. Every accuracy figure here is a **synthetic test result**.*

| | |
|---|---|
| Final build tested | `tala-ui-v2` **b15ffc5** (team branch e3b4e80 plus the UI) |
| Comprehensive cycle | `tala-ui-v2` 8c42eed, then retests on 75ce47a, 3ffdcad, 4a41ca9 and b15ffc5 |
| Test machine | 4 cores, 16 GB; every server bound to 127.0.0.1 |
| Results and tools | branch `nour-qa-v2`; raw results in `actual/cycle-8c42eed/`, `actual/final-4a41ca9/` and `actual/final-b15ffc5/` |

## 1. Summary for the Owner

**What works (on the final build):**

- **Business scenarios.** Abd's 24 scenarios all run: 8 original and 16 new, covering ambiguous, incomplete and misleading alerts.
  - Noise passes every scenario.
  - Gaps passes every scenario after this cycle's fixes (G-A..G-E, D-11).
  - Nothing is suppressed. No CRITICAL alert is ever a false-positive candidate. Countries never mix.
- **Planted accuracy.** On data the developers had never seen, CMON found **210 of 210** planted problems, with **0 false alarms**.
  - This is a synthetic result. Section 7 explains why real accuracy will be lower and how to measure it.
- **The 2-hour operational view stays fast regardless of history stored.**
  - The dominant country (XA, about 5,600 alerts a day) answers in about 0.3 s with 2 hours, 1 day, 30 days or a full year (2 million alerts) stored.
  - Start-up takes about 7 s and memory stays near 360 MB, whatever the history.
  - Small countries answer in under 0.05 s.
- **The UI is complete end to end.** Every browser walkthrough passes on desktop and phone, including the new history-store mode.
- **False-positive candidates are now shown per alert condition (R-6).** About 450 transient episodes a day in XA collapse to about 330 keys, of which 18–30 a day need review (MEDIUM). The rest are collapsed. The screen matches the engine.
- **Tests:** 1,795 automated tests pass.
- **No defect is open.** The last one, D-13 (a history-store server failing to start during a storm), was found in the closing pass, fixed and retested.

**What is not ready:**

1. **Storm and high-volume limits** (section 5):
   - a 10,000-alert storm in 2 hours takes 4.7 s to analyse and 5.3–6.7 s over HTTP, because the response is about 236 MB;
   - in that storm, server memory peaks at 497–501 MB, right on the 500 MB line;
   - a whole-day view at twice normal volume takes 19–21 s;
   - monthly and yearly history analysis with the Knowledge Base takes minutes, or is not practical.
2. **Accuracy on real alerts is not yet known.** It needs labelled real history and administrator feedback (section 7).

**Decisions for the Owner:**

- the response-time targets (PA lines against Abd's proposal, section 5.1);
- the 24-hour operational cap (a configured default awaiting your decision).

## 2. Expected versus actual

### 2.1 Abd's business scenarios (expected results written by Abd before execution)

| Set | Result on b15ffc5 | Notes |
|---|---|---|
| SC-01..SC-08 (178 checks) | **173 / 178 match** | All 5 differences are SC-05: per-condition episodes, which Abd accepted. SC-07 matches Abd's updated expected file (R-7: after G-A, an alert with no rule ID is "could not be linked") |
| SC-09..SC-16 (new: raw rows, severity and state traps, look-alike titles, clock skew and order, storm threshold 19/20, maintenance burst, missing thresholds, catalogue contradicting alerts) | **All pass** (Abd's verdicts on 8c42eed, retested by QA) | **0 of 29 "must not flag" items hit.** Gaps on SC-14/15/16 failed on 8c42eed (G-A..G-E) and pass on the final build |
| Edge cases E1..E10 (expectations pre-registered by QA) | **10 / 10 correct** | Missing fields, mixed severities, recoveries with no problem, look-alike titles (B-7 fixed), clock skew, duplicate IDs, unknown source, casing and languages, storm 19/20 boundary, flapping at exactly 60 min (flap count fixed) |
| Shuffle check (SC-12) | 3 of 3 seeds give identical output | |

### 2.2 Key retests on the final build

| Item | Expected | Actual | Verdict |
|---|---|---|---|
| D-9 CSV export follows the screen filter | Rows = cards shown, for every filter | All classification, confidence and source filters match | PASS |
| D-11 SC-07 telemetry gap | dbh-mem-01 CONFIRMED; POTENTIAL if an unlinked alert falls in the breach + 5 min grace | 08:30 CONFIRMED (SC-07 back to 5 CONFIRMED); 08:10 and 08:17 POTENTIAL MEDIUM with the caveat; 08:18 CONFIRMED | PASS |
| D-12 bundled samples do not leak | Synthetic XA store or upload: no `mb-` findings | 0 findings, gaps "unavailable … on this dataset" with the reason | PASS |
| D-13 store start-up during a storm | Starts; memory within PA-5 | Storm store (10k-alert storm): ready in 5.7–7.5 s; first `/portal` 5.3 s, then 0.01 s; `/api/progressive` 3.9 s; peak 497–501 MB. Co-occurrence shows 500 of 2,190,296 pairs, with the exact total and "supporting context only, not evidence". 100k store: ready in 17.4 s, 461 MB | PASS (memory margin thin, section 8) |
| R-6 FP candidates per key | Keys partition the FP episodes; headline = MEDIUM keys; MEDIUM first, LOW collapsed | Engine, weekly XA set with KB, 7 days: 0 errors (exact partition, level = confidence, no duplicate key, no CRITICAL). UI: the MEDIUM lines match the engine in order and count, the LOW keys sit behind one closed line, the headline equals `fp_candidate_keys_medium`, and there are no per-episode FP cards (store 24h: 45 keys, 8 MEDIUM) | PASS |
| S-1 no money before measured minutes | Rate alone gives no cost, plus the D10 note; typed minutes give a cost "entered on screen" | As expected; clearing the minutes withdraws the cost | PASS |
| S-2 savings labelled a floor | "Estimated floor: duplicates only; …" | Shown on the card and the executive summary | PASS |
| Overview order | CALL, MONITOR, NO ACTION; CRITICAL first | Correct on 4 data variants | PASS |
| Store-mode UI | Every tab works on a history store | `store_flow` PASS on QA's own XA store (38,784 alerts), desktop and phone | PASS |

## 3. Detection accuracy by finding type (synthetic test result)

**Unseen data.** The weekly set comes from QA's own new generator (Abd's workload profile, XA at 80%). It has 3 hidden plants per type in XA, XF, XH and XK, and the developers had not seen it. The figures cover 5 windows (15m, 1h, 2h, 24h, whole), each counted once.

| Finding type | Planted | Found, with Knowledge Base | Found, without | False alarms | Missed |
|---|---|---|---|---|---|
| Duplicate | 43 | 43 | 43 | 0 | 0 |
| Storm | 42 | 42 | 42 | 0 | 0 |
| Flapping | 48 | 48 | 48 | 0 | 0 |
| Self-recovered | 36 | 36 | 36 | 0 | 0 |
| False-positive candidate | 41 | 41 | 20 + 21 withheld (BR-V5 safety rule) | 0 | 0 |

**Earlier generator** (1k, 10k and 100k alerts, all noise and gap types, with and without KB): **100% recall and precision** on every type, freshly re-run in this cycle.

**Safety checks on large data:**
- Across 2,448 false-positive-candidate groups (daily, weekly and storm sets), **0 contain a CRITICAL alert**.
- 92 duplicates involve a CRITICAL alert, and **none is marked as noise**.

## 4. False positives and missed detections

- **Planted data:** 0 false alarms and 0 misses on the final build.
- **Missed detection found and fixed in this cycle:** D-11. A gap that telemetry proved real disappeared after the G-A change. It is fixed under Abd's ruling R-5.
- **False-positive candidate volume (R-6, Abd's ruling).** With the Knowledge Base, XA gets about 400–800 false-positive *candidate* episodes a day, against about 50 without it. Nothing is suppressed. Abd ruled that the owner decides per alert condition, so the screen now shows one line per (country, resource, condition) key.
  - QA's weekly set, XA at 80%, gives 401–515 episodes a day.
  - These fall into 308–374 keys a day.
  - **MEDIUM keys (3 or more episodes): 18–30 a day, mean 24.** The rest are LOW. No key has more than 10 episodes.
  - Omar measured 15–26 a day. Both are under Abd's threshold of 50, so the 15-minute transient limit stays.
  - Whether these keys are useful to an operator can only be judged on real data (section 7).

## 5. Processing time and scalability

**Workload:** synthetic, per Abd's profile. There are about 7,000 alerts a day across 12 countries. XA carries 70, 80 or 90% of the volume, and the other 11 countries are uneven. The sets include peak hours, storms, sudden failures, a major outage day and a patch weekend.

**Volumes tested:**

| Set | Alerts | Of which XA |
|---|---|---|
| Daily | 7.4–8.5k | |
| Weekly | 48–49k | |
| Monthly | 211–213k | |
| Year | 2.55M | 2.05M |
| 100k single-country stress test | 99k | all |
| PA-3 storm | 16k | 10k-alert storm in the last 2 h |

**How times were taken:**
- Operational times come from the real path (`cmon.buffer` ingest, then `cmon.web --store`) unless marked "in memory".
- Each is a cold first call. Repeat calls are served from the App's cache, so the harness forces a fresh analysis.

### 5.1 Against Adam's performance lines (PA) and Abd's proposed targets

| Line | Target | Measured on the final build | Verdict |
|---|---|---|---|
| PA-1 2h view, history 0 to 1 year | p95 < 2 s; ≤ 10% slower with history | XA p95 0.33–0.43 s. Medians: noise 0.32 s (1 day) → 0.28 s (7 days) → 0.29 s (1 year); gaps 0.21–0.23 s. Flat once the buffer is full | **PASS.** Omar's earlier 13% / 26% history slow-down: on 8c42eed I measured +35% for gaps. After O5 it is gone |
| *Abd's proposal: 2h view < 5 s* | | Same as PA-1 | **PASS** |
| PA-2 24h p95 < 5 s; storm day < 15 s | | XA normal day: 24h noise 3.7–7.8 s in store mode (7.8 s at 7 days stored). With 2x volume (100k set): 20.7 s. Storm day: 24h 5.9 s | **FAIL on 5 s at normal volume** (borderline); **storm day PASS** |
| *Abd's proposal: whole day < 15 s* | | Normal day 3.7–7.8 s; 2x volume 19–21 s | **PASS at normal volume; FAIL at 2x** |
| PA-3 10k alerts in 2h: view < 5 s | | Analysis in memory: noise 4.7 s, gaps 0.3 s. Over HTTP: 5.3–6.7 s (the response is 236 MB, measured by QA on the storm store) | **PASS in the engine; FAIL over HTTP**. Recorded as a limitation (output contract unchanged before acceptance) |
| PA-4 12 countries, XA storm: small-country p95 < 2 s, within 20% of baseline | | Small countries p95 ≤ 0.06 s during the storm (baseline ≤ 0.07 s); XA 6.0 s | **PASS** |
| PA-5 memory < 500 MB, flat with history | | Store mode: 192–358 MB from 2 h to 1 year. In memory during the storm: 424 MB. Storm store: 497–501 MB (243 MB after start; the first `/portal` takes it to 501 MB) | **PASS with history; marginal on the storm** (501 MB in 2 of 3 runs) |
| PA-6 ingestion ≥ 50 alerts/s | | 25,000–166,000 alerts/s (`cmon.buffer`) | **PASS** |
| PA-7 daily aggregate < 60 s | | Historical Analytics aggregates are not built yet | **NOT TESTED** |
| PA-8 monthly / yearly summaries < 1 s / 2 s | | Not built. Ad hoc history with KB: 30 days 181–260 s and 3.7–4.8 GB. A year with KB is not practical (estimated > 50 GB); 7 days of a year set 42 s | **FAIL / not built**. This needs the separate Historical Analytics design |
| PA-9 analyse 100k < 60 s, byte-identical | | 100k whole, noise with KB (analysis plus assessment) 109 s at 2.4 GB; output identical across runs and orders | **FAIL on time** (as measured; it includes the noise assessment) |
| PA-10 buffer equals full rebuild | | Store versus full-file server: identical noise findings and summaries at 15m, 2h and 24h | **PASS** |
| PA-11 no history: every route works | | A 2h-only store and a 3-alert country: every route 200 | **PASS** |

### 5.2 Other measurements

- **Monthly sets (in memory, KB, XA 148–192k stored):**
  - 2h noise 0.36–0.45 s; gaps 0.1 s;
  - historical 24h with KB: 3.0–5.9 s;
  - historical 7d with KB: 29–39 s.
- **Weekly whole-week with KB:**
  - 29–36 s noise and under 1 s gaps;
  - on 8c42eed it was 629 s and 694 s (D-10, fixed).
- **100k stress test (XA only):**
  - store start-up 17.4 s at 461 MB (29.7 s during the D-13 regression);
  - 2h noise 1.5 s;
  - 24h 20.7 s.
- **Concurrency (12 country servers, weekly set):**
  - XA p95 0.56 s; the other countries ≤ 0.07 s;
  - XA plus 3 small countries: XA 0.72 s.

## 6. Defects found and resolved

| ID | What was wrong | Status |
|---|---|---|
| D-9 | CSV export ignored the screen filter (3 shown, 28 exported) | Fixed, retested PASS |
| D-10 | With KB, long windows were quadratic (week: 629 s) | Fixed, 29–36 s |
| D-11 | A telemetry-proven gap vanished after G-A | Fixed under R-5, PASS |
| D-12 | Bundled samples leaked into synthetic XA stores and uploads | Fixed, PASS |
| D-13 | Store-mode start-up during a storm: memory > 6 GB, no start. Cause: portal boot ran `progressive.co_occurrence`, which built every pair (2.2M in the storm) | Fixed: lazy boot, pairs swept in one pass, 500-row cap with the exact total. Ready in 5.7–7.5 s, 497–501 MB |
| R-6 | 500–800 FP candidate episodes a day were unreadable as separate items (Abd's challenge) | Added: per-key view, headline counts MEDIUM keys; detection, counts and exports unchanged. PASS |
| S-1 / S-2 | Money shown on placeholder minutes; savings not labelled a floor | Fixed, PASS |
| G-A..G-E | Gaps told owners to "add" rules that exist; orphan noise without a catalogue; recoveries counted; contradictions unreported; blank rule fields dropped silently | Fixed, PASS on SC-14/15/16 |
| B-7, flap count | Look-alike titles merged; cycle count off by one | Fixed (E4, E10 correct) |
| B-8 / B-10 | Unpaired recovery not explained; change-calendar absence not stated | Fixed |
| B-9 | "12 of 20 storm alert IDs" | **Withdrawn**: it was a QA runner truncation, not the engine (the runner is corrected) |
| P-2 | Storm view slow, memory high | Partly fixed: engine 4.7 s; HTTP 5.9–6.7 s remains (limitation) |
| P-3 | Gaps with KB at 100k: 12.8 s | Fixed, 0.49 s |
| P-4 | Short views slowed as history grew | Fixed by O5 (flat) |
| L-2 | CSV route 404 on raw stores | Fixed, 200 |
| O5 | Start-up grew with history (30 days 216 s; a year did not finish in 30 min, 4.4 GB) | Fixed, about 7 s and about 360 MB for a year |
| QA tooling | Cached responses timed as 0 s; 7d/30d windows not accepted; runner truncation | Corrected on `nour-qa-v2` before results were used |

## 7. Synthetic test accuracy versus expected operational accuracy

*Based on Abd's section 7 of `business-validation.md`.*

**What the synthetic score shows.** The 100% figures measure agreement with labels that we generated ourselves. The generator and the engine share assumptions:
- clean states;
- consistent wording;
- recoveries in the expected words;
- an accurate catalogue;
- synchronised clocks.

So the score proves that the rules are **implemented as specified and safe at the boundaries**. It does not prove they are right about real alerts.

**Proven today on synthetic data:**
- country separation;
- no lost evidence;
- determinism;
- nothing is suppressed, and CRITICAL is never a false-positive candidate;
- exact storm and window boundaries;
- safe degradation, with a reason, when knowledge is missing;
- the scenario counts;
- the processing times in section 5.

**Not claimable today:**
- the noise-reduction percentage on the bank's real alerts;
- precision or recall for false-positive candidates, flapping, self-recovery or repetition;
- real gap accuracy;
- the usefulness of recommendations;
- any minutes or money saved.

Real results will be lower where tools word conditions differently, omit states or skew clocks, and where catalogues are stale.

**Honest range: operational accuracy is unknown until measured.** We do not quote a number.

**What is needed to measure it** (all of it inside the bank; this repository stays synthetic):

| Need | Minimum | Gives |
|---|---|---|
| Labelled review sample, dominant country first | 2 weeks of alerts; at least 200 labelled findings per noise type (about ±7% at 95% confidence) | Precision per type |
| Audit of groups with no finding | 200 random groups reviewed | Missed detections |
| Administrator feedback through four-eyes approval | Accept or reject with a reason on every candidate; at least 50 per type before quoting a rate | Acceptance rate |
| Rule-owner confirmation of gaps | Each CONFIRMED / POTENTIAL gap confirmed or rejected in one review cycle | Gap precision |
| D10 baseline | Measured triage minutes, share of alerts opened, staffing, cost rate | Realistic savings |
| Approved catalogues, dictionaries and change calendars | As each country onboards | Accuracy with KB; maintenance recognition |

Until these exist, every report states: "Accuracy measured on synthetic data only; operational accuracy not yet measured."

## 8. Remaining limitations

1. **PA-3 storm over HTTP takes 5.3–6.7 s**, because the noise payload is about 236–238 MB: it repeats the window object in each of about 2,350 findings. QA measured 235.8 MB on the storm store, and 35 MB for the 100k 2h view. The output contract is unchanged before acceptance.
2. **The memory margin is thin.** The storm store peaks at 497–501 MB against the 500 MB PA-5 line: about 243 MB after start, and the rest from the first `/portal` render.
3. **The 100k stress test's 24h noise view takes 19–21 s**, about twice a normal XA day.
4. **Historical analytics are not built.** Monthly or yearly analysis with the KB takes minutes (30 days: 3–4 min, about 4 GB), and a year is not practical in process. PA-7 and PA-8 need the separate Historical Analytics design.
5. **Gap analysis on uploads and stores cannot yet attach an Intake knowledge load**, so it shows "unavailable, with reason".
6. **The CSV export has no per-key column yet** (R-6 keys appear on screen and in the JSON only). This is a contract 7.4 change, deferred.
7. **The Incidents tab is not yet restyled** to the new UI.
8. **The 24-hour operational cap is a configured default awaiting the Owner's decision.**
9. **No measured operational accuracy** (section 7). With the KB, the 18–30 MEDIUM false-positive keys a day in XA (from about 450 episodes) need real-data review.
10. **Synthetic recovery share is 33%**, against Abd's corrected profile (31–34% accepted).

## 9. How to reproduce

Tools are on `nour-qa-v2`: `tests/qa_ops/` and `tests/qa_scale/`. Datasets are regenerated from their seeds with `gen_ops.py`.

| Purpose | Command |
|---|---|
| Full cycle | `tests/qa_ops/run_cycle.sh <build> <work> <python>` |
| Store-mode performance | `bench_buffer.py` |
| PA-1 repeats | `pa1_repeat.py` |
| Historical, in-memory and concurrency | `bench_ops.py hist|oper|conc` |
| Unseen accuracy | `score_ops.py` |
| CRITICAL rules | `critical_check.py` |
| S-1 / S-2 probe | `probes/probe_s12.js` |
| D-9 export filter | `tests/e2e/qa_export_filter.js` |
| R-6 engine / screen | `r6_check.py`, `probes/probe_r6.js` |
