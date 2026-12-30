# Business validation of WS1 Noise and WS2 Alert Gaps (int-s2 465adca)

Abd (Business Analyst), 2026-12-24.
- **Input:** Nour's run of my pre-committed scenarios (`actual/abd-scenarios-actual-465adca.json`, `…-compare-465adca.txt`, branch nour-qa-sprint1 at 3900940).
- **What is checked:** findings, classes, recommendations and capability lines against the business expectations, not only the counts.
- Synthetic data only.

## 1. Expected versus actual, per scenario

| Scenario | Expected (business) | Actual | Verdict |
|---|---|---|---|
| SC-01 DB cascade, CALL | 10 → 5 groups → 2 situations; DUP 3; SR 5 (4 protected); FP 1 (hr-app01) | Counts and ratios match; DUP 3; FP 1 (hr-app01); SR 2 (gw01 protected, hr-app01) | **PARTIAL.** SR is short by 3 (D-8). FP is correct; no CALL member is flagged. **Challenge B-1** |
| SC-02 flapping link, 2h | FLAPPING 1 (4 cycles); REP 0; FP 1 (sw08) | FLAPPING 1 with **3** cycles; REP 1 (sw07); FP 2 (sw07, sw08) | **FAIL (business), PASS (spec).** BR-V1 and BR-V2. Cycle count 3 vs 4: the 02:00 cycle sits exactly on the 60-min boundary; Omar to confirm R1.20 inclusivity. **B-3** |
| SC-02, 30m | FLAPPING 0 with capability LIMITED | LIMITED shown; FP 2 (**sw07 included**) | **FAIL (business).** A 30-min view labels the flapping uplink "potentially non-actionable". **BR-V6** |
| SC-03 storm | STORM 1 (24); DUP 12; SR 12; FP 0; nothing suppressed | STORM 1 (24); DUP 12; FP 0; SR 0 | **PARTIAL.** SR 0 is D-8 ("unreachable" vs "reachable"). The storm is correct and nothing is suppressed. **B-2** |
| SC-04 transient CPU | FP 3 MEDIUM; REP 1; SR 4; CRITICAL never FP | FP 3 MEDIUM; REP 1; SR 3; pay-db not FP | **PASS on FP**, the key business case. SR short by 1 (D-8 "down" vs "up"). The CRITICAL is correctly not a candidate |
| SC-05 duplicates XB/XA | DUP 2 (mq-01 cross-source, app-02); D-07 separate; REP 0; XA isolated | DUP 2, recommendations correct ("review for consolidation" / "review its re-notification"); REP 0; XA 1 alert separate | **PASS.** The engine builds episodes per condition (my stated alternative): 3 situations, 70.0 %, 3.33 per situation. This also removes the BR-V3 risk |
| SC-06 window edge | 2h: no SR, recovery counted; 15m: n/a; custom: SR 1 (50 min), not FP | All match | **PASS** |
| SC-07 gaps, 2h and 15m | 9 findings (5 CONFIRMED, 3 INSUFFICIENT, 1 MISSING); 15m: 7 | All types and classes match. dbh-cpu-01 stays INSUFFICIENT; stor-pct-a is not in the silence summary; wording "did not alert although its condition was met" | **PASS.** Wording point **B-5** |
| SC-08a no KB | FP 1 (hr-app01) | FP 2: hr-app01 **and xa-cb-gw01**, the outage symptom; 4 after D-8 | **FAIL (business).** BR-V5 |
| SC-08b/c | b: 8 findings; c: 0, all UNAVAILABLE | Match | **PASS** |

## 2. Challenges to classifications and recommendations

| # | Finding | Problem for operations | Ask |
|---|---|---|---|
| B-1 | SC-01 `DUPLICATE` on xa-cb-db01 (CRITICAL) and on the CALL members gw01 and svc-acct: `noise_candidate: true`, "review its re-notification" | During an active CALL, recommending a review of CRITICAL re-notification invites someone to quieten an escalation path. These duplicates are incident evidence | **Omar:** in protected situations, `noise_candidate: false`. Recommendation: "Duplicates of an active CALL incident; no notification change". Exclude them from savings (savings-realism) |
| B-2 | D-8: opposite-word recoveries not paired (down/up, unreachable/reachable) | Safe direction: a CALL is never shortened. But the noise view under-reports recoveries, and "verify recovery" work is hidden. Real tools use exactly these word pairs | **Omar:** fix as routed. Re-test SC-01, SC-03, SC-04 and SC-08a |
| B-3 | REPETITIVE text "tokens:gi link" and "tokens:cpu usage"; "the condition on …" in every title without a dictionary | An internal key is shown to operators, and titles name no condition | **Omar/Tala:** with no dictionary, use the lead alert's title ("Interface Gi1/0/24 down") |
| B-4 | SC-03: 12 identical DUPLICATE recommendations inside one STORM | Repetitive (the Owner asked to eliminate repetition). At 3 a.m. the operator needs one storm line | **Omar:** DUPLICATEs fully inside a STORM are listed under the storm finding (counts unchanged). The storm text adds "check for a planned change; change calendar not supplied" |
| B-5 | SC-07 BLIND_SPOT: "a fault there is not seen while xa-gp-pay01 alerts" | pay01 did not alert, so the sentence reads as a fact that did not happen | **Dev-2:** "a fault on xa-gp-auth01 would not be detected directly; it would appear only as symptoms on xa-gp-pay01" |
| B-6 | SELF_RECOVERED titles end "(no action check: ledger not read)" | Honest, but an operator cannot act on it | Acceptable for the preview. Before acceptance, read the ledger (spec §2) or drop "no recorded action" from the title |

## 3. Business case for the proposed rules

**BR-V1: a flapping episode gets no REPETITIVE finding.** SC-02 shows one physical fault reported twice: "flapping" (investigate) and "re-raises within one open problem" (review). Operators would open two work items for one cable or optic, and noise KPIs would double-count the same 8 alerts.
- *Risk if not adopted:* inflated noise counts on exactly the alerts most often shown to management. Duplicate tickets for network teams also erode trust in the tool.

**BR-V2: a flapping episode is never a false-positive candidate.** Flapping is evidence of real instability. "Potentially non-actionable" on a flapping uplink (SC-02, sw07) invites the network owner to tune the alert away, when the link needs fixing. The FP rule's logic (recovers quickly, below CRITICAL) is the signature of flapping itself, so the two will always collide.
- *Risk if not adopted:* the label steers owners to silence a degrading link. The next symptom may be a full outage with no early warning. The label never suppresses (hard rule), but it carries weight in reviews.

**BR-V5: without a KB, no FP candidate overlapping a CRITICAL or CALL episode in the same country within 10 min.** SC-08a: removing the catalogue turns the gateway's 5xx errors during the database outage into "potentially non-actionable". After D-8, the accounts and transactions services follow. These are the very symptoms an analyst uses to judge customer impact. The rule uses only time and country, so it is consistent with "no relationships assumed": it does not link anything, it only withholds a label. It is also the only way N-5 (same counts with and without the KB) can hold.
- *Risk if not adopted:* in the first weeks, while most countries have no catalogue, every outage produces FP labels on its symptoms. Owners may retune symptom alerts that matter, and the FP KPI becomes unreliable from day one.

**BR-V6 (new from SC-02 30m): no FP candidate while flapping is LIMITED.** When the window is shorter than the 60-min flap window, the engine cannot rule out flapping. It should not issue FP labels on resources that recover within that window. Instead it shows "FP assessment limited: window shorter than flap window".
- *Risk if not adopted:* the default operational views (15m, 30m) label flapping links as noise.

## 4. Savings

The actual output carries **no savings estimate** (N-11, Tala's estimator, not yet in the module output), so no figure can be validated yet. Two findings already affect it:
- **Inclusion bug in waiting:** `noise_candidate: true` on duplicates inside the CALL situation (B-1) would feed SC-01's 5 duplicates into savings: the 15 min that savings-realism.md says should be 0.
- **Expected business figures** once built, at the 3-min placeholder (savings-realism.md):

| Scenario | Spec formula | Business view |
|---|---|---|
| SC-01 | 15 min | 0 min |
| SC-03 | 36 min | 64 min |
| SC-05 XB | 21 min | 21 min |
| SC-02 | 0 min | 18 min (flapping) |
| FP candidates | — | 0 min until approved changes |

  No cost figure may be shown until the D10 baseline exists.

## 4a. Ruled expectations (after int-s2 2ddafa8; Adam adopted BR-V1, V2, V5, V6 and B-1)

Nour rescores against these. Each scenario file keeps the original value in a `ruling_note`.

| Scenario | Ruled expectation | Was |
|---|---|---|
| SC-01 | DUP 3 with `noise_candidate: false` and the text "duplicates of an active CALL incident"; SR 5 (D-8 fixed); FP 1 (hr-app01; KB present, no path) | SR 5 / DUP noise candidates |
| SC-02 2h | FLAPPING 1, REP 0, FP 1 (sw08), SR 1 | spec: REP 1, FP 2 |
| SC-02 30m | FP 0, FP capability LIMITED (BR-V6) | FP 2 |
| SC-03 | DUPLICATE findings 0 (12 groups listed under the STORM; summary.duplicates stays 12); SR 12 (D-8 fixed) | DUP 12 |
| SC-04 | Unchanged: FP 3 MEDIUM, SR 4 (D-8 fixed). BR-V5 must not apply with a KB; if it did, T-03 would be withheld (FP 2), a defect | — |
| SC-08a | FP 0, with 4 withheld (hr-app01, svc-acct, svc-txn, gw01), each with a "withheld" reason line | business 1, spec 4 |
| ws1 spec §3 (N-1) | web01 is FLAPPING only (REP 0, FP 0) | REP 1, FP 1 |

**hr-app01 in SC-08a: I accept 0 as the safe outcome.** Without a KB, CMON has nothing that shows hr-app01 is unrelated to the database outage. Using a different layer (server versus database) or a severity cutoff as a separator would assume an unsupported relationship: a database outage commonly shows up as CPU or connection symptoms on other hosts. Withholding a label hides nothing and suppresses nothing, while a wrong label could lead an owner to tune away a real symptom. The cost is one missed candidate during a CRITICAL. hr-app01 regains its label as soon as a catalogue shows no path to db01 (as in SC-01), or when it recurs outside the overlap. The withheld line should name the CRITICAL episode, so the operator sees why.

## 5. Business verdict

| Area | Verdict |
|---|---|
| WS2 Alert Gaps | **Accept for Owner preview.** Every class, the silence rule, telemetry confirmation, definition-only facts and knowledge degradation behave as intended. Wording fix B-5 only |
| WS1 Noise: counts, duplicates, storm, windows, country separation | **Accept for preview** |
| WS1 Noise: FP and self-recovery | **Not yet acceptable for business use.** D-8, B-1, and the decisions on BR-V1, V2, V5 and V6 are needed first. Safety holds (nothing suppressed, CRITICAL never FP), but the labels can mislead owners |
| Savings | **Not validated.** Not in the output; it must apply the exclusions first |

## 6. Integrated build tala-ui-v2 8c42eed (2026-12-25)

**Status of the scenario checks.**
- **SC-01..SC-08** at 059cb5b: 173 of 178 values match. All 5 DIFFs are SC-05 XB values (episodes, situations, situation reduction, alerts per situation, and the spec-reading REPETITIVE). They are the per-condition episode reading I already accepted in §1, so there is no open business DIFF.
- **SC-09..SC-16** (scenarios-v2) and SC-01..08 on 8c42eed: awaiting Nour's actual output. Scoring rule: every `must_not_flag` hit is a business FAIL, whatever the counts say.

**Savings (src/cmon/savings.py and portal.html at 8c42eed), checked against savings-realism.md**

| Check | Result |
|---|---|
| Recovery alerts excluded | **PASS** (uses problem alerts only) |
| FP candidates count 0 | **PASS** (not in the formula) |
| CALL / protected duplicates excluded (B-1) | **PASS** (`excluded_duplicates`, with the line "N duplicates inside active incidents not counted") |
| CRITICAL excluded | **PASS by dependency.** Rule 1 makes every CRITICAL a CALL, so B-1 covers it. Nour: one check that a CRITICAL duplicate always has `noise_candidate: false` |
| No double counting inside storms | **PASS** (P − G counts each collapsed alert once) |
| Storm and flapping savings (N-11b) | **Not built; conservative.** Only the duplicate floor is shown: SC-03 shows 36 min against 64 min in the business view, SC-02 shows 0 against 18 min. Acceptable for the preview if it is labelled "floor: duplicates only" (S-2) |
| No money figure before the D10 baseline | **FAIL (S-1).** A cost appears as soon as a cost per hour is typed, even while minutes per alert is still the 3-minute placeholder (portal.html `savings()`, savings.py `estimate`) |

**Defects (to the coordinator)**
- **S-1 (business, medium):** while the minutes per alert come from the placeholder, do not compute `cost_saved`, and show "Cost: enter the measured triage minutes (D10) first". A value typed on screen is acceptable and stays echoed as "entered on screen". Keep savings.py and portal.html in step.
- **S-2 (low):** label the figure "Estimated floor: duplicates only; storm and flapping consolidation not yet counted".

**Rulings**
- **R-1, recovery share:** I accept Nour's measured 33 % (31–34 % passes). My 40 % was an arithmetic error, and workload-profile.md is corrected.
- **R-2, missing-knowledge grouping:** XA shows 18 findings in 9 groups, 27 findings in total. I accept this if it meets five conditions:
  - (a) the KPI and class counts stay per finding (27), with "in N groups" beside them;
  - (b) each group expands to all its findings, each with its own reason line;
  - (c) a group never spans countries or classes, and its key names the missing source or field;
  - (d) CSV and JSON exports list every finding individually, with a group column;
  - (e) exports follow the active filter (the "Confirmed gaps shows 3, CSV has 28" defect). Nour checks (e) on 8c42eed.

## 6a. Scenarios-v2 (SC-09..SC-16) on 8c42eed: expected versus actual

Input: Nour's `cycle1/results/abd-v2.json`, with no runner adaptations. The expectations were committed before the run.

**must_not_flag: 0 of 29 hit.** One item is unverified: in SC-15, th-swap-01 appears nowhere in the output (G-E).

| Scenario | Expected (business) | Actual | Verdict |
|---|---|---|---|
| SC-09 raw rows | 7 read, 3 accepted, 4 refused with reasons; DUP 1 (50101 + 50106); IP-only row stays unmapped | Exactly as expected; each refused row is named with its field; DUP 1 with "review its re-notification" (MAJOR, not CALL) | **PASS** |
| SC-10 severity and state | 1 cross-source group at CRITICAL, CALL; DUP 1 not a noise candidate; "OK button" alert is not a recovery; orphan OK is not SR; FP 0 | All counts match (5/4/1, 3 groups, 25 %/25 %); "No notification change: duplicates of active CALL incident"; recovery_alerts 1; SR 0 | **PASS.** Low: V-05 is not explained to the operator (B-8) |
| SC-11 near-identical titles | 6 groups, DUP 0 | 6 groups, DUP 0 | **PASS.** B-7 not needed; the identifier tokens are kept |
| SC-12 skew and order | K-03 not paired; one CALL group with lead K-04; identical under shuffle | Match; SR 0; recommendation cites K-04; 3 of 3 shuffles identical | **PASS** |
| SC-13 storm 19/20 | XA STORM 0; XB STORM 1 (20, HIGH); not cross-country | Match | **PASS.** B-9 withdrawn: the 12-ID cap was in the runner, not the engine |
| SC-14 maintenance burst, noise | 6 CALLs, 6 protected SR, FP 0, no "planned" label | Match; all SR have `noise_candidate: false` and "record the recovery in the incident" | **PASS** |
| SC-14 maintenance burst, gaps | Alerts linked to mw-ping-0n; nothing says "add monitoring"; change correlation UNAVAILABLE | 8 MISSING_KNOWLEDGE findings: 6 "orphan … review the rule for retirement", plus "Host unreachable" **and "Host reachable"** "match no Defined Alert: add the os-agent definition"; no change-calendar line | **FAIL (business)**: G-A, G-B, G-C, B-10 |
| SC-15 missing thresholds | MISSING_KNOWLEDGE naming the field for th-mem-01, th-disk-01, th-cpu-01, th-swap-01; no CONFIRMED; control > 120 % CONFIRMED | No field-level finding at all; 5 orphan findings (no catalogue); T-01 "no enabled definition" although th-disk-01 exists; control INSUFFICIENT LOW ("no unit stated"); th-swap-01 absent | **FAIL (business), safe**: G-A, G-C, G-E. The control result is accepted as safe degradation (ruling R-3) |
| SC-16 catalogue contradicts alerts | MISSING_KNOWLEDGE for the db01 category mismatch and for apm-agent missing from app01 `monitored_by`; new01 unmapped; XB alert not linked to XA; CONFIRMED 0 | Countries separate; new01 named as missing; CONFIRMED 0; COMPONENT_UNMONITORED 0; BLIND_SPOT INSUFFICIENT on mq01 (reasonable, impact labelled potential); **no contradiction finding** | **PARTIAL (safe)**: G-D |

**Score:**
- SC-09..SC-13 pass outright.
- On the noise part, all 8 scenarios pass and there is no business defect. B-8 is a wording item.
- Gaps passes 0 of 3 scenarios with Defined Alerts or contradictions (SC-14, SC-15, SC-16). None of these failures is unsafe: there is no false CONFIRMED and nothing is suppressed. But two of them tell the owner to add monitoring that already exists, or to retire rules.

**Defects for the coordinator** (code references are from my reading of `src/cmon/alert_gaps.py`)

| # | Severity | Defect | Expected |
|---|---|---|---|
| G-A | High | Without a dictionary or tool rule ID, alerts reach ML-0. The output then says "match no Defined Alert … add the os-agent definition", although an enabled rule from the same source on the same target exists (SC-14: mw-ping-0n; SC-15: th-disk-01). ML-0 is the designed v1 outcome, but the text and the recommendation are false | When enabled rules exist for the same source and target, use the class INSUFFICIENT_EVIDENCE and the text "could not be linked to <rules> (same source and target): alerts carry no tool rule ID and no dictionary condition; link not inferred from titles". Recommendation: "supply tool rule IDs in the feed or an alert dictionary". Never "add the definition" |
| G-B | High | Recovery alerts ("Host reachable") are counted as alerts without a definition, and the engine recommends adding a definition for them | Exclude recovery alerts from MC-10 |
| G-C | High | With **no catalogue loaded**, every rule becomes an "orphan … review the rule for retirement" (line 582: the target is None because there is no catalogue). This also inflates the missing-knowledge count (it likely contributes to the 27 in XA) | Without a catalogue, there are no per-rule orphan findings. Show one capability line instead: "orphan-rule check unavailable: no approved catalogue". Use "orphan" only when a catalogue is loaded and the target is not in it |
| G-D | Medium | Catalogue-versus-observation contradictions are not reported (SC-16: category server vs database; apm-agent alerting on a component whose `monitored_by` is empty) | One MISSING_KNOWLEDGE finding per contradiction, "catalogue may be stale", recommendation "review the catalogue entry". The alert keeps its own category |
| G-E | Medium | SC-15: no field-level reason for the empty, unparseable or non-numeric Condition, or for the blank Active flag. th-swap-01 does not appear at all, so it may have been dropped silently, which is a must_not_flag item | Each such row gives a MISSING_KNOWLEDGE line naming the field and the value. Nour: check the intake report for th-swap-01 |
| ~~B-9~~ | Withdrawn | The STORM finding showed 12 of 20 IDs, but Nour's runner set that cap; the engine holds all 20. 3ffdcad adds `alert_ids` and `alerts_total` | — |
| B-8 | Low | An orphan recovery (SC-10 V-05) is counted but not explained | A line "recovery with no problem on record in this window" |
| B-10 | Low | SC-14 has no line saying change or maintenance correlation is unavailable | Capability line "change correlation unavailable: change calendar not supplied" |

**Rulings**
- **R-3, unit for THRESHOLD_SUSPECT:** I accept INSUFFICIENT_EVIDENCE when no knowledge source states the metric's unit. A unit guessed from the metric name (".pct") would be assumed knowledge. My SC-15 expectation is revised from CONFIRMED 1 to 0. **Closed, 2026-12-25:**
- Dev-2 confirmed that stor-pct-a's unit (`volume.used.pct`) is declared as percent in the loaded XA mapping, and a test proves that removing that entry drops the finding to INSUFFICIENT. So SC-07 and SC-15 are consistent.
- `disk.used.pct` is deliberately left out of the SC-15 mapping, because that scenario tests the case where no unit is stated.
- **R-5, D-11 (SC-07 regression from G-A): ruling reversed in part. dbh-mem-01 stays CONFIRMED.**
  - I agree with the principle: a same-source, same-target alert that cannot be linked to a rule makes TELEMETRY-4 ("no alert matched the rule") unproven, and the finding becomes POTENTIAL_GAP MEDIUM with the caveat "supply tool rule IDs to confirm".
  - But TELEMETRY-4 is scoped to the breach: from breach start to breach end + 5 min grace. Only an unlinked alert inside that span can be the rule's alert for that breach.
  - G7-01 (08:30) is outside dbh-mem-01's span (08:01–08:17), so condition 4 still holds, and dbh-mem-01 stays CONFIRMED.
  - dbh-cpu-01 (span 08:20–08:29) stays INSUFFICIENT for its own reason: the breach is shorter than the 10-minute duration.
  - Outside telemetry confirmation, an unlinked candidate may still keep a rule out of the "silent" list. That is conservative and acceptable.
  - **SC-07 expectation unchanged: 5 CONFIRMED.** Nour adds a variant with G7-01 at 08:10, which expects POTENTIAL_GAP MEDIUM.
- **R-4:** RULE_DUPLICATE 0 for th-mem-01 + th-mem-02 is acceptable (safe), but G-E's field line must say "threshold unknown; cannot compare".

## 6b. Rulings on qa-report v2 (ef6dd3b), 2026-12-25

**R-6. FP candidate volume: 496–784 per day in XA with the KB, against about 50 without.**

*Is the volume plausible?* Yes. It is what my own workload profile produces, so this is not an over-broad rule:
- A day in XA at 80 % has 5,600 alerts. About 3,750 are problem alerts, and after 30 % re-notification about 2,600 are distinct conditions.
- Two in three recover, about 1,750. The profile puts about 55–60 % of those within the 15-minute `fp_transient_max`, about 1,000.
- Removing CRITICAL alerts, flapping, mandatory escalations and alerts with impact evidence leaves 500–800.
- Every one of these meets the spec rule: below CRITICAL, recovered within 15 minutes, no impact field, MONITOR or NO ACTION.
- The profile's "half of all recoveries are transient" is an invented assumption. The real share is unknown until labelled data exists (§7).
- The 50 without the KB is BR-V5 working as designed. In the dominant country, CRITICAL episodes happen often enough that the 10-minute overlap covers most of the day.

*Is it useful to an operator?* Not as 500–800 separate items. At 3 minutes each, that is 25–40 hours of review a day, so nobody would read them, and the label would lose credibility. Even the 2-hour default view would show about 60–100.

The fault is the unit of presentation, not the detection. The decision an owner can take ("does this alert definition need action?") is per condition, not per episode.

**Ruling (detection unchanged, presentation only):**
1. Keep the detection rule, the counts and the safety rules as they are. `by_type.FALSE_POSITIVE_CANDIDATE` stays per episode, so accuracy tests do not change.
2. List FP candidates **per key**: country, source, resource and condition key. Each line gives the number of episodes in the window, the median time to recovery, and the lead title. Text: "Review whether <title> on <resource> from <source> needs action: N transient episodes, median M min".
3. The headline KPI and the first screen count **keys at MEDIUM** (3 or more episodes on the key). LOW keys (1–2 episodes) are counted and sit behind one collapsed line, "N single transient episodes".
4. Exports keep every episode, with the key as a column.

The spec already supports this: LOW and MEDIUM are defined per key in ws1 §2 (MEDIUM needs at least 3 episodes on the same key).

**Expected on Nour's weekly set:** I cannot compute this by hand. Nour reports the number of keys per day against the number of episodes. If XA still shows more than 50 MEDIUM keys a day, I re-open the question of whether the 15-minute `fp_transient_max` is too wide.

**This needs sign-off.** If Adam or the coordinator classes it as new scope while requirements are frozen, it goes to the Owner as a presentation decision.

**R-6 outcome (Omar, weekly set):**
- **Result:** XA with the KB gives about 432 FP episodes a day, which fall into 325 keys: 19 MEDIUM (15–26 a day) and 306 LOW. No key has more than 8 episodes.
- **The limit stays.** 19 MEDIUM keys is about one hour of owner review a day, well under the threshold of 50, so the 15-minute `fp_transient_max` stays.
- **Key accepted:** the key is (country, resource, condition), with sources listed on each line. This keeps a key's level consistent with the confidence of its findings, as ws1 §2 defines MEDIUM per key.

**R-7. SC-07 expected file:** updated for G-A. G7-01 moves from MISSING_KNOWLEDGE to INSUFFICIENT_EVIDENCE: INSUFFICIENT_EVIDENCE goes from 3 to 4 and MISSING_KNOWLEDGE from 1 to 0, with the same totals.

Wording point: G7-01 is in fact a filesystem alert with no rule. The G-A text should therefore name both outcomes: "could not be linked to <rules> … supply tool rule IDs or a dictionary; if no listed rule applies, add the definition".

## 7. Synthetic test accuracy versus expected operational accuracy (for qa-report v2)

**What synthetic accuracy measures.** It measures agreement between the engine and labels that we wrote or injected ourselves. The generator and the engine share assumptions:
- clean state fields;
- consistent title wording;
- recoveries that use the expected words;
- an accurate catalogue;
- synchronised clocks.

So a high synthetic score shows that **the rules are implemented as specified and behave safely at boundaries**. It does not show that they are right about real alerts. Every accuracy figure in qa-report v2 must carry the tag "synthetic test result".

**What can be claimed today** (proven on synthetic data):
- country separation;
- no lost evidence;
- deterministic output;
- nothing is suppressed, and CRITICAL is never an FP candidate;
- exact boundary behaviour (storm 19/20, window edges);
- safe degradation with stated reasons when knowledge is missing;
- the scenario counts match hand-computed expectations;
- the processing times measured on the synthetic workload profile.

**What cannot be claimed today:**
- a noise-reduction percentage for the bank's real alerts;
- precision or recall of FP candidates, flapping, self-recovery or REPETITIVE;
- real coverage-gap accuracy;
- recommendation usefulness;
- any saving in minutes or money.

Real results will likely be lower where tools word conditions differently, omit states or skew clocks, and where catalogues are stale. The challenges B-7 and sc-10..sc-12, sc-16 cover exactly these cases.

**What is needed to state operational accuracy.** All of it stays inside the bank's environment. None of it enters this repository, which stays synthetic only.

| Need | Minimum | Gives |
|---|---|---|
| Labelled review sample per country (start with the dominant country) | 2 weeks of alerts; analysts label at least 200 findings per noise type, about ±7 % at 95 % confidence | precision per finding type |
| Audit of unflagged groups | 200 random groups with no finding, reviewed by analysts | missed detections (recall estimate) |
| Administrator feedback through the four-eyes workflow | accept or reject with a reason code on every FP candidate, recommendation and gap finding; at least 50 decisions per type before a rate is quoted | acceptance rate; the basis for learning from approved decisions |
| Owner confirmation of gap findings | each CONFIRMED and POTENTIAL gap confirmed or rejected by the rule owner within one review cycle | gap precision per class |
| D10 baseline | measured triage minutes by tool and severity; share of alerts actually opened; staffing; cost rate | realistic savings |
| Approved catalogues, dictionaries or aliases, and a change calendar per country | as each country onboards | operational accuracy with a KB; maintenance recognition |

**Until these exist,** reports state: "Accuracy measured on synthetic data only; operational accuracy not yet measured."

*Abd (Business Analyst). Show me what the analyst sees at 3 a.m.*
