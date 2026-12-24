# QA report: Noise Reduction (WS1) and Alert Gap Analysis (WS2), Sprint 2

Nour (QA Engineer), 2026-12-24. Targets: int-s2 465adca (Abd's scenarios) and 71e789a (defect retests). Synthetic data only: invented country codes and no IP addresses. Nothing has been merged into main.

## 1. Summary for the Owner

| Question | Answer |
|---|---|
| Does the system find the problems we planted? | **Yes.** At 1,000, 10,000 and 100,000 alerts, it found every planted duplicate, storm, flapping link, self-recovery, false-positive candidate, repeated alert and monitoring gap in every window that contained it. Nothing planted was wrongly labelled, and no safety trap failed (a CRITICAL recovery was never called a false positive). |
| Does it behave sensibly on your own business scenarios? | **Mostly.** 167 of Abd's 177 pre-written expected values match. Alert Gaps matches every scenario exactly. Noise has one real defect, D-8: recoveries worded "down/up" or "unreachable/reachable" are not linked. There are also four open business-rule decisions (BR-V1, V2, V5, V6). |
| Is it fast enough? | **For the default 2-hour view, yes:** about 2 s per country even at 100,000 alerts (10,000 per country). A 24-hour view takes about 7 s per country at 2,500 alerts and about 21 s at 10,000. A multi-day view takes 30 s to several minutes, which is too slow. The cause is known (D-4) and the fix is in progress. Memory is not a constraint (205 MB at 100k). |
| Can I trust the savings figures? | **Not yet.** The module output has no savings estimate, so there is nothing to validate. Abd has set the rules it must follow (section 7). |
| Acceptance recommendation | **Alert Gaps: ready for your preview.** **Noise counts, duplicates, storms and windows: ready for preview.** **Noise false-positive and self-recovery labels: not yet ready for business use** (D-8 and the BR-V decisions). |

## 2. Expected versus actual

### 2.1 Planted datasets (independent oracle: seeded generator plus injection manifest)

`tests/qa_scale/gen_scale.py` plants known items. `tests/qa_scale/evaluate.py` runs both engines exactly as the web server does and scores the results against the manifest.

| Size | Countries | Span | Planted items | Windows tested | Variants |
|---|---|---|---|---|---|
| 1,000 | 3 | 1 day | 165 alerts | 15m, 30m, 1h, 2h (default), 24h, custom, whole | with KB, without KB, without Defined Alerts |
| 10,000 | 4 | 2 days | 440 alerts | same | same |
| 100,000 | 10 | 7 days | 1,650 alerts | 15m, 2h, 24h | with KB |

Windows behave as specified:
- 15m contains only the duplicate and the storm;
- the custom window (6 h to 4 h before the reference time) contains only the old duplicate;
- 24h and whole also contain the old duplicate;
- at 2h, a recovery whose problem lies outside the window is flagged "problem outside window; not a confirmed recovery".
- The noise and gaps tabs report the same window and alert count in every run.

### 2.2 Abd's business scenarios (expectations committed before any run)

Full output: `actual/abd-scenarios-actual-465adca.json`. Comparison: `actual/abd-scenarios-compare-465adca.txt`. Runner: `tests/qa_scale/run_abd.py`.

| Scenario | Result | Difference |
|---|---|---|
| SC-01 DB outage cascade | PARTIAL | SELF_RECOVERED 2 of 5 (D-8) |
| SC-02 flapping link | PASS by spec, FAIL by business | REPETITIVE and FP on the flapping switch (BR-V1, BR-V2); at 30m, FP on sw07 (BR-V6) |
| SC-03 storm | PARTIAL | STORM 1 (24) and nothing suppressed are correct; SELF_RECOVERED 0 of 12 (D-8) |
| SC-04 transient CPU | PASS on FP (3 MEDIUM; CRITICAL not FP) | SELF_RECOVERED 3 of 4 (D-8) |
| SC-05 duplicates | PASS | Episodes are per condition: Abd's stated alternative reading applies (3 situations, 70 %, 3.33 per situation) |
| SC-06 window edge | PASS | |
| SC-07 monitoring gaps, 2h and 15m | PASS: all 8 types and 4 classes exact | |
| SC-08a no KB | FAIL by business | FP 2 (the outage symptom gw01 included); BR-V5 |
| SC-08b/c no telemetry; no catalogue or Defined Alerts | PASS | |

**Scoring by business rules versus the current spec.**
- These differences come from the rules, not from defects: SC-02 (REPETITIVE +1 and FP +1 against BR-V1/V2), SC-02 30m (FP on the flapping switch against BR-V6) and SC-08a (FP 2 against business 1 or spec 4).
- After the D-8 fix, the current spec will give 4 FP in SC-08a. That is the BR-V5 case.

**Runner adaptations (the engine was not changed):**
- the sc-07 `Tool` column is renamed "Alert Source" in a copy;
- sc-07 component `xa-gp-dbh01` has role `db_host`, which the catalogue schema rejects, so it is mapped to `os_host` in a copy. Abd should fix the scenario file.

## 3. Detection accuracy by finding type

All windows are pooled, with the KB. "Correct" includes side findings the spec allows. Examples: a flapping link also produces DUPLICATE and REPETITIVE findings, and conflicting or duplicate rules also appear in the per-source silence summary.

| Module | Finding type | 1k planted | 1k recall | 1k precision | 10k planted | 10k recall | 10k precision |
|---|---|---|---|---|---|---|---|
| Noise | DUPLICATE | 27 | 100 % | 100 % (51) | 68 | 100 % | 100 % (132) |
| Noise | STORM | 18 | 100 % | 100 % (18) | 44 | 100 % | 100 % (44) |
| Noise | FLAPPING | 12 | 100 % | 100 % (12) | 32 | 100 % | 100 % (32) |
| Noise | SELF_RECOVERED | 15 | 100 % | 100 % (72) | 36 | 100 % | 100 % (184) |
| Noise | FALSE_POSITIVE_CANDIDATE | 9 | 100 % | 100 % (54) | 24 | 100 % | 100 % (140) |
| Noise | REPETITIVE | 9 | 100 % | 100 % (33) | 24 | 100 % | 100 % (88) |
| Gaps | COMPONENT_UNMONITORED | 21 | 100 % | 100 % | 56 | 100 % | 100 % |
| Gaps | RULE_SILENT confirmed by telemetry | 21 | 100 % | 100 % | 56 | 100 % | 100 % |
| Gaps | RULE_SILENT without telemetry (never CONFIRMED) | 21 | 100 % | 100 % | 56 | 100 % | 100 % |
| Gaps | RULE_CONFLICT | 21 | 100 % | 100 % | 56 | 100 % | 100 % |
| Gaps | RULE_DUPLICATE | 21 | 100 % | 100 % | 56 | 100 % | 100 % |
| Gaps | THRESHOLD_SUSPECT (cannot fire) | 21 | 100 % | 100 % | 56 | 100 % | 100 % |

Traps: 0 violations at either size. CRITICAL self-recovery was never an FP candidate. A rule that was quiet in a short window was never CONFIRMED: at 15m and 30m the telemetry lies outside the window, so the silent rule is not confirmed, as intended.

**Without the KB:**
- Noise counts are identical.
- COMPONENT_UNMONITORED reads "unavailable: needs an approved catalogue".
- Silent rules become ENHANCEMENT, MISSING_KNOWLEDGE ("no catalogue component"). Lower confidence is correct here.

**Without Defined Alerts:**
- Rule checks read unavailable.
- After D-6, an unmonitored component is reported as MISSING_KNOWLEDGE and names the tools.

The scenarios found what the planted data did not: D-8. Planted recoveries use "high/normal" titles, which link correctly.

## 4. False positives and missed detections

| Source | False positives | Missed |
|---|---|---|
| Planted 1k / 10k / 100k | 0 / 0 / 0 | 0 / 0 / 0 |
| Abd scenarios | SC-02: REPETITIVE and FP on a flapping link; SC-08a: FP on an outage symptom (rule decisions BR-V1, V2, V5, V6) | 15 SELF_RECOVERED across SC-01, SC-03 and SC-04 (D-8) |
| Background noise | At 10k, about 650 (2h) to 9,800 (whole) ENHANCEMENT "missing knowledge" findings on uncatalogued resources. Correct per MC-10, but long. The operator needs grouping or paging (limitation L-5) | |

## 5. Processing time and scalability

Wall time in seconds for **all countries together**: one engine call per country, run one after another. Pure Python, single process, local machine. On screen, an operator sees one country at a time, roughly the total divided by the number of countries.

| Size | Countries (alerts each) | Window | Noise, total | Gaps, total | Noise per country | Peak memory |
|---|---|---|---|---|---|---|
| 1k | 3 (about 330) | 2h / 24h / whole | 0.34 / 1.08 / 1.55 | 0.13 / 0.62 / 0.86 | under 0.6 s | 49 MB |
| 10k | 4 (2,500) | 15m / 2h | 1.5 / 2.9 | 0.12 / 0.57 | 0.4 / 0.7 s | |
| 10k | 4 | 24h | 27.0 | 6.4 | about 7 s | |
| 10k | 4 | whole (2 days) | 136 to 169 | 24 to 29 | 34 to 42 s | 186 MB |
| 100k | 10 (10,000) | 15m / 2h | 17.0 / 22.2 | 0.7 / 2.5 | 1.7 / 2.2 s | |
| 100k | 10 | 24h | 215 | 32 | about 21 s | 205 MB |
| 100k | 10 | whole (7 days) | not run: by extrapolation, many minutes per country (D-4) | | | |

HTTP (10k, one country, raw store; store build 4.1 s):

| Route | 2h | 24h | 48h custom |
|---|---|---|---|
| /api/noise | 0.53 s | 5.9 s | 27.3 s |
| /api/state | 0.37 s | 1.4 s | 5.5 s |

**Where it stops being usable:**
- Per country: up to about 1,000 alerts in the window, a few seconds; about 2,500 alerts, about 7 s; 10,000 alerts in 24 h, about 21 s; a multi-day window, 30 s to minutes. Time grows roughly with the square of the window size.
- Profile: 37.7 s of 41.8 s goes in `progressive.correlation_graph`, which scans every co-occurring pair for each situation (D-4).
- The default 2h operational view is fine at these volumes.

### 5.1 100,000 alerts: accuracy

Windows 15m, 2h and 24h, with the KB. Every planted item was detected:
- DUPLICATE 100, STORM 70, FLAPPING 60, SELF_RECOVERED 60, FP candidate 60, REPETITIVE 60;
- every gap item 90.

There were 0 false positives and 0 trap violations. The window and counts agree between the tabs in every run. Memory stays modest (205 MB peak). The limit is time on long windows, not memory.

## 6. Defects found and resolved

| ID | Defect (expected vs actual) | Owner | Status / retest |
|---|---|---|---|
| D-1 | `?window=` (blank): noise 400 vs gaps 200 | Dev-2 | **Closed, not a defect.** Over real HTTP, `parse_qs` drops blank values (verified), so both routes give 200 with the default. The 400 occurred only when `App.handle` was called directly |
| D-2 | Uploaded variant with no window: noise used the whole dataset, gaps used 2h | Dev-2 | **PASS on 71e789a.** Both cover 26 of 26 alerts; gaps reads "whole dataset (uploaded mode)" |
| D-3 | Preview gaps "full" returned the 2h preset | Dev-2 | **PASS on 71e789a.** kind full, from the first alert |
| D-4 | Whole or 24h windows are too slow (quadratic pair scan in progressive.correlation_graph) | Omar | **Open, in progress.** Re-time 10k and 100k after the fix |
| D-5 | Capability text without a catalogue did not say why silent rules could not be assessed | Dev-2 | **PASS on 71e789a.** RULE_SILENT reads "unavailable: needs an approved catalogue" |
| D-6 | Without Defined Alerts, COMPONENT_UNMONITORED read "limited" but reported nothing | Dev-2 | **PASS on 71e789a.** It reads "limited: needs Defined Alerts: judged from monitored_by and alerts only", and the planted component is reported as MISSING_KNOWLEDGE |
| D-7 | XA mb-svc-auth: Overview and assistant say "is not monitored" while Alert Gaps says MISSING_KNOWLEDGE. Expected: one wording in both tabs, "no monitoring recorded in catalogue XA-CAT-1 and no Defined Alerts supplied; monitoring not confirmed (missing knowledge)" | Omar | **Open, in progress** |
| D-8 | Recovery not linked to its problem when titles use opposite words (down/up, unreachable/reachable, error/OK), although the alert is state OK on the same resource. Episodes stay ONGOING: a recovered CRITICAL database reads as an ongoing outage | Omar | **Open, in progress.** Re-run SC-01, SC-03, SC-04 and SC-08a after the fix |
| Earlier | fc7525f, 49b4e0f, d488f8d, 9484996, c432432, assistant fixes on 465adca | various | **PASS** |

Regression: on 71e789a, the team suite gives 1,636 passed (developer run). My independent WS1, WS2, window and assistant-oracle suites give 55 passed.

**Dev-2's question.** May a CONFIRMED finding carry a missing_information note about the sample interval when 2× the duration was used? **Yes**, provided:
- it reads as a note (for example, "sample interval not stated; 2 × duration used");
- the class stays CONFIRMED only because the telemetry itself shows the condition held for the rule's duration.

In my telemetry cases, CONFIRMED findings have an empty missing_information, which is also correct.

## 7. Abd's business validation (summary of `business-validation.md`, committed by Abd on the team branch)

| Area | Abd's verdict |
|---|---|
| WS2 Alert Gaps | **Accept for Owner preview.** One wording fix: B-5, the BLIND_SPOT sentence states as fact something that did not happen |
| WS1 Noise: counts, duplicates, storm, windows, country separation | **Accept for preview** |
| WS1 Noise: FP and self-recovery | **Not yet acceptable for business use.** D-8, B-1 and decisions on BR-V1, V2, V5 and V6 are needed. Safety holds: nothing is suppressed, and CRITICAL is never FP |
| Savings | **Not validated.** It is not in the output yet. It must exclude CALL-incident duplicates, FP candidates until a change is approved, and any cost figure until the D10 baseline exists |

Abd's challenges:
- **B-1:** duplicates inside an active CALL must not be noise candidates.
- **B-2:** D-8.
- **B-3:** an internal key ("tokens:…") is shown to operators; use the lead alert title instead.
- **B-4:** 12 identical DUPLICATE lines inside one storm; list them under the storm finding.
- **B-5:** BLIND_SPOT wording.
- **B-6:** "ledger not read" in SELF_RECOVERED titles.

Proposed rules (rulings by Adam and the Owner are pending):
- **BR-V1:** no REPETITIVE finding on a flapping episode.
- **BR-V2:** a flapping episode is never an FP candidate.
- **BR-V5:** without a KB, no FP candidate that overlaps a CRITICAL or CALL episode within 10 min.
- **BR-V6:** no FP candidate while FLAPPING is limited, that is, in windows shorter than 60 min.

## 8. Remaining limitations

| ID | Limitation |
|---|---|
| L-1 | Long windows (24h or more) over about 2,500 alerts in one country are slow until D-4 is fixed |
| L-2 | /api/noise.csv and /api/alert-gaps need the portal store. On a raw uploaded store they return 404 |
| L-3 | On a raw store, as_of is the latest alert, not the wall clock. The window echo states the anchor |
| L-4 | Offline preview files hold the preset windows only. A custom range needs the live server, and the preview says so |
| L-5 | Without a catalogue, large datasets produce hundreds to thousands of MISSING_KNOWLEDGE enhancement lines. They are correct but need grouping or paging for operators |
| L-6 | SELF_RECOVERED cannot confirm "no action taken" until the ledger is read (B-6) |
| L-7 | No savings estimate in the module output yet |
| L-8 | The mobile T2 snapshot cannot tell 1h, 2h and 24h apart (all alerts are 20 to 45 min old). These windows were verified with the scale datasets instead |

Consistency checks closed:
- the windowing is shared with cmon.window;
- the CSV matches the JSON and the shared export header;
- the capability key is `analysis` in both modules;
- the window and counts are the same in both tabs.

## 9. How to reproduce

```
PYTHONPATH=src python tests/qa_scale/gen_scale.py --size 10000 --out /tmp/qa10000
PYTHONPATH=src python tests/qa_scale/evaluate.py /tmp/qa10000 --out r10000.json
python tests/qa_scale/accuracy.py r10000.json
PYTHONPATH=src python tests/qa_scale/run_abd.py <abd>/scenarios --out abd_actual.json
python tests/qa_scale/compare_abd.py <abd>/scenarios abd_actual.json
```

**Still to rerun once the fixes land:**
- D-4: repeat the 10k and 100k timings;
- D-7: check the wording in both tabs;
- D-8: rerun SC-01, SC-03, SC-04 and SC-08a;
- the BR-V rulings: rescore SC-02 and SC-08a.
