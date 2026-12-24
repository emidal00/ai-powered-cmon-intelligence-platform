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

*Abd (Business Analyst). Show me what the analyst sees at 3 a.m.*
