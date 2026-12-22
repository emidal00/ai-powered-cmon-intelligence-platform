# QA W10d: independent validation of W7b-1, W8c, W8e, W8f and contract alignment

Lara (QA). Branch head 6f1bdff, clean clone, run on 2026-12-22. All figures are synthetic test results.
Workspace and scripts: `/tmp/claude-0/s/147304120023/scratchpad/w10d/t/` (each script has a `.out` file beside it).

## Verdict: NOT DONE

5 open defects block acceptance: 1 High, 3 Medium and 1 already-open High (W10b3-01). There are also 5 Lows and 2 questions for Abd.

| Area | PASS | FAIL | NOT TESTED / not in scope |
|---|---|---|---|
| Install, pytest, demo | 3 | 0 | 0 |
| W7b-1 comparator (t_comparator) | 41 | 1 (R12.4d) | A15–A19 D codes, A26 impact_step (W7b-2, to be confirmed) |
| W7b-1 store follow-ups (t_followup, t_followup2, t_followup3) | 33 | 3 (R12.18 x2, R12.17 blank char) | R12.15b/c, R12.30a banner (W7b-2) |
| W8c SD-3 (t_sd3) | 24 | 4 (R14.10, R14.14a, R14.14b, R14.16) | R14.3 |
| W8c SD-5 (t_owner) | 16 | 0 | 0 |
| W8e explainability (t_explain) | 35 | 2 (EX-1 MB-019, one in T1 and one in T2) | the Rule 1R item (covered by SD-3) |
| W8f graph and harness (t_graph, harness) | 156 | 0 | independent held-out oracle (planned for W10c) |
| UI security and Mark all reviewed (ui_sec.js) | 2 | 1 (tier C Mark all) | 0 |
| Contract alignment | 4 | 3 (Low) | 0 |

## 1. Baseline

- `pip install -e ".[test]"` on a clean clone: OK.
- `pytest`: **894 passed in 22.44s**.
- `python -m cmon.demo`: rc=0, byte-identical to the W10b3 run.

## 2. R12.31 figures (synthetic test result, my run against my own oracle)

My oracle implements T1–T7 and precondition E as written in R12.2–R12.9. It is computed from the snapshots on its own and compared with the store's `follow_up_required` entries.

| Sequence | Store | My oracle | Adam §9.9 |
|---|---|---|---|
| Base: approve at T1, re-evaluate at T2 | 0 | 0 | 0 |
| V-RECUR approved at T1 | 1 (T4, XA:MB-001) | 1 (T4) | 1 via T4 (corrected) |
| V-IMPACT-HI T1 to T2 | 0 | 0 | 0 (corrected) |
| L-VFU (my own case: business_txn_failure_rate 12 only on the T2-only alert MB-026) | 1 (T2) | 1 (T2) | — |
| FU-CALL (my own case: CRITICAL L-CRIT1 joins MONITOR situation XA:MB-017) | 1 (T1, T3, T4, T7) | T1, T3, T4, T7 | — |

The §9.9 K3 correction is confirmed. On the demonstration at T2 the line reads exactly "CALL retained: K3 UNKNOWN: no data before 08:50:00 UTC; 24 h window not covered" (in t_sd3 and in the T2 `why_not` block).

## 3. Results table (failures and notable passes; full lists are in the .out files)

| # | Criterion | Expected | Actual | Result |
|---|---|---|---|---|
| R12.1 | Approved record unchanged | Earlier entries byte-identical, still APPROVED, only `follow_up_required` added | `['follow_up_required']`, chain verifies | PASS |
| R12.12a–d | Automatic DRAFT follow-up | F1 DRAFT, `opened` by cmon-system with `follow_up_of`; "Follow-up review required: T1, T3, T4, T7 -> INC-…"; "Follow-up of INC-…" | As expected; every reason starts "Calculated by rule" and cites L-CRIT1 | PASS |
| R12.4d | T2 reason gives alert, field, value, threshold | Value and threshold in the reason | "Calculated by rule: customer impact OBSERVED (txn_failure_rate on XT-205; was not observed at approval); situation S-XA-1". The value and threshold are missing, although the snapshot now has `"value": "12", "threshold": "5"` | **FAIL (Low)** |
| R12.13/14 | Carried reviews | `carried_reviewed_ids` = MB-017; L-CRIT1 never carried; a submit before review names only L-CRIT1 | `('MB-017',)`; "review every alert before submitting; not reviewed: L-CRIT1" | PASS |
| R12.15/18 | 20 identical updates | F1 stays DRAFT, no new entries | 5 entries before, 5 after | PASS |
| R12.15b/c | Trigger while pending blocks approval | — | Two attempts (a MINOR from a second source, then a CRITICAL from a new source) wrote only `system_recommended`/`tier_assigned`, with no `follow_up_trigger` | NOT TESTED (I could not produce a new reason; builder tests cover it, so W10c will add a case) |
| R12.16 | Chain | A gains no entry once F is approved | 11 -> 11 | PASS |
| R12.17 | Independence matrix (8 cases) | Self-approval, a later resubmitter, a preparer and cmon-system are refused; the original approver and a caller are accepted | 7 of 8 as expected; refusals are logged | PASS x7 |
| R12.17 | Blank-character name | 'analyst\u2800x' cannot approve X's follow-up | **ACCEPTED** | **FAIL**: same root cause as W10b3-01 (already open, Omar), now confirmed on follow-ups |
| R12.18a | "CMON-System" | Refused, +1 access_denied, 5 more add 0, next entry carries 5 | Refused; +1; `[0,0,0,0,0]`; after the clock moves on, `'repeats_not_logged': 5` | PASS |
| R12.18 W6e (a) | One system actor name | Every system-written entry after the change has actor `cmon-system` | Actors seen in XA chain: `['cmon-system', 'system']`. F1's `system_recommended`, `tier_assigned` and `lifecycle_changed` have actor `system` | **FAIL (Medium)** |
| R12.18 W6e (b) | "System" typed by a human | A submit typed "System" is refused and adds one `access_denied` | `('ACCEPTED', 0)`; a review typed "System" was also ACCEPTED | **FAIL (Medium, security)** |
| R12.19 | Country | An XB copy of L-CRIT1 causes no XA follow-up; an XB report cannot be applied to XA | XA chain +0; "update_report needs a report store of the same country" | PASS |
| R12.22 | Determinism | Same and shuffled input give identical payloads and IDs | Identical, `INC-136EC35C` both times | PASS |
| R12.30 | Call never gated | `record_call` accepted on approved A, DRAFT F1 and PENDING F1 | All ACCEPTED, +1 `administrator_called`, no status change | PASS |
| R12.30a | Escalation banner | "Administrator call recommended now; …" | Text not in `src/cmon` | Not in scope (contract lists `escalation_banner` as W7b-2) |
| R14.10 | Two limit statements | Present in the briefing | Not found anywhere in `src/cmon` | **FAIL (Low)** |
| R14.14a/b | Rule 1R MONITOR needs no override | Submitting MONITOR without a reason is accepted | Refused: "a justification is required to recommend MONITOR instead of the system's CALL ADMINISTRATOR" (the record's `system_recommendation` ignores Rule 1R) | **FAIL (Medium)** |
| R14.16 | Server shows Rule 1R | V-SD3 at T2: XA:SD3-1 is MONITOR, Rule 1R | Over HTTP (`--variant V-SD3`): `XA:SD3-1 call_administrator None [K3 UNKNOWN, others PASS]`. `server.load_mobile` does not pass `coverage_start` | **FAIL (Medium)** |
| R14 rest | K0–K6, Rule 1R, wording, boundaries | — | 24 PASS (see t_sd3.out) | PASS |
| R15 | SD-5 ownership | — | All PASS. The earlier R15.5a fail was my test: the line ends in " (XA-CAT-3)" after "CMON sends nothing." | PASS |
| EX-1 | Why not, for every other level | NO ACTION situation XA:MB-019 has why_not for monitor **and** call_administrator | `['monitor']` only (T1 and T2) | **FAIL (Low)** |
| EX-2/EK-1 | Each "what would change it" item holds when the rules are re-run | 100% | **20 of 20** verified by my own changed inputs (CRITICAL capped, all set to INFO, +CRITICAL, +MAJOR from 2 sources, +WARNING) | PASS |
| W8e keys | Snapshot keys | max_severity, effective_criticality, affected_applications(+details); observed impact has value and threshold | Present in every situation | PASS |
| W8f graph | Graph per situation | Same country only, no dangling edges, `leading` = rank 1, identical under shuffle | 155 of 155 situations (base and all variants, T1/T2, XA/XB) | PASS |
| W8f harness | Reproduce Zain's figures | 13/13, 14/14, 14/14 | "Leading candidate correct: 13 of 13 …; rank stable: 14 of 14; grouping consistent: 14 of 14" | PASS (developer ground truth, not my oracle) |
| XSS | Hostile name and note | Shown as literal text; no script runs | `__xss` 0, no `img[src=x]` in the DOM, literal text shown, 0 external requests | PASS |
| Mark all reviewed | No one-action review of CRITICAL on tier C (Owner's decision; design-handoff test) | No control on tier C, and a multi-alert POST covering CRITICAL is refused | Tier C view "Full review (tier C): review every alert individually." **shows the button**. One click wrote one `reviewed` entry covering **23 alerts, including CRITICAL MB-009**, and submit then returned **200 pending_approval** | **FAIL (High)**; see Q1 |

## 4. Contract alignment (`api-contracts.md`)

- PASS: every B key in 3.4 Incident is present; the 3.1 headers are present; `follow_up_required` and `follow_up_trigger` are in `ACTIONS`; `follow_up_of`, `carried_reviewed_ids` and `approval_history` are present.
- C-1 (Low): `follow_up_review` is not present. The data comes out under undocumented keys instead: `follow_ups_required`, `follow_up_triggers`, `follow_up_info`, `triggers_since_submission`, `carried` and `related_not_included`. Either the code or the contract needs to change.
- C-2 (Low): the `approval_history[]` shape is `{incident_id, follow_up_of, status, entries[{action, actor, at, comment}]}`, but the contract says `{incident_id, submitters[], returners[], approver, approved_at}`.
- C-3 (Low): R17 `GET /api/ledger/out-of-scope?country=XA` returns 404, although the contract marks it as W7b-1 with a fixed path. R16 `/api/situations` returns 404 as planned (§9.10.6).

## 5. Defects for cmon-builder

Reproduce in a venv on the branch, `cd clone`.

1. **W10d-01 (High), Omar/Nour: Mark all reviewed on tier C.** Start `python -m cmon.web --dataset mobile --snapshot T2 --country XA`. Open XA:MB-001 (tier C), click "Mark all reviewed", then POST submit. Result: one `reviewed` entry by "Ana Lee" with 23 alert IDs including CRITICAL MB-009, and submit returns 200. Script: `t/ui_sec.js`.
2. **W10d-02 (Medium), Omar: system actor `system`.** It is still written on `system_recommended`, `tier_assigned`, `lifecycle_changed`, `candidates_snapshot` and `review_needed` (`workflow.py` lines 480, 518, 772, 873, 1148). Script: `t/t_followup.py`.
3. **W10d-03 (Medium, security), Omar: a human may act as "System".** `s.submit(F, "System", rec)` returns ACCEPTED with 0 `access_denied`, because `_refuse_system_actor` compares only with cmon-system. Script: `t/t_followup3.py`.
4. **W10d-04 (Medium), Omar/Tala: Rule 1R is not reflected in the record's `system_recommendation`.** The MONITOR submit on XA:SD3-1 is refused for want of a justification. Script: `t/t_sd3.py`.
5. **W10d-05 (Medium), Omar: `server.load_mobile` omits `coverage_start`.** The V-SD3 web app shows CALL with K3 UNKNOWN. Repro: `curl /api/state?country=XA` on a `--variant V-SD3` server.
6. Lows:
   - R12.4d T2 reason lacks the value and threshold (Tala).
   - R14.10 limit statements are missing (Tala).
   - EX-1 why_not for NO ACTION lacks call_administrator (Tala).
   - C-1 to C-3 (Omar/Tala with Adam).
7. Already open: **W10b3-01** also affects follow-up independence ('analyst\u2800x' approved X's follow-up).

## 6. Questions for requirements-analyst (Abd)

- **Q1 (Nour Q7):** R3.4 forbids only "Mark group reviewed" on tier C. Does one `reviewed` action that lists every alert ID count as "individual review"? Owner's decision ("CRITICAL alerts require individual review") and the design handoff (remove the control; refuse a one-action POST covering an ineligible class, R2.8, not logged) say no. The R-criteria do not say so explicitly, so please add a testable clause. Until then I score it FAIL against Owner's decision.
- **Q2:** Is `impact_step` (A26: a rise from 9 to 14 with step 5 should give T2) W7b-1 or W7b-2? It is not implemented. I recorded it as not in scope pending your answer.

## 7. Housekeeping note

My first `ui_sec.js` run reached port 18941. A server that I did not start was already listening there, because my own start failed with "Address already in use". On that server's in-memory state the run opened INC-B3D3F226 as "Eve<img …>" and recorded one call by "Bo" with a hostile note. All of it is synthetic. I re-ran everything on my own port 18951. I stopped only my own servers (18942, 18951). The 18941 server (pid 25674) is still running and is not mine.

Lara (QA)
