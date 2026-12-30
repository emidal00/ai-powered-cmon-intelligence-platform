# QA re-test: W10d-01 to 05, R12.4d and the W10d Lows at the branch head

Lara (QA). Run on 2026-12-22 on a clean clone of `claude/gracious-ride-srn1fm` at **4abb426**, which contains ada3c74 and 0549c02.
Scripts and outputs are in `/tmp/claude-0/s/147304120023/scratchpad/w10f/t/`.

- Scripts that use multi-alert reviews only for setup were run through Omar's one-alert-per-call wrapper (`each.py`).
- W10d-01 itself was tested **without** the wrapper, over HTTP and in the store.
- `t_followup*.py` now reads `follow_up_review.required_entries` (G-6).

## Baseline

- `pytest -q`: **1025 passed in 24.44s**.
- `python -m cmon.demo`: rc=0, byte-identical to the da41389 run.

## Verdict: all five W10d defects and R12.4d are fixed (PASS)

One new Low (R12.4-21a) and one carried-over Low (C-3) remain open. Neither blocks acceptance of W10d.

| # | Criterion | Expected | Actual | Result |
|---|---|---|---|---|
| W10d-01a | No "Mark all reviewed" on tier C | No Mark-all control | XA:MB-001 (tier C, 23 alerts, CRITICAL MB-009): no `#review-all`, no "Mark…" button. Tier A/B views show only "Mark group reviewed (alerts stay visible and recorded)" | PASS |
| W10d-01b | Multi-alert `reviewed` POST on tier C | 400, not logged | `400 "Full review (tier C): every alert must be reviewed individually; mark one alert per action (23 were sent at once)"`, ledger +0 | PASS |
| W10d-01c | One alert per call | Accepted | 200 | PASS |
| W10d-01e | Store: a multi-alert review covering CRITICAL, on synthetic seeds 1–5 | Refused, ledger +0 | Refused on every case tried. The group action is also refused on tier C | PASS |
| W10d-01f | CRITICAL inside a tier A/B record | Refused when the call covers several alerts | Not reachable: in 5 seeds × 80 synthetic incidents, all 64 multi-alert groups containing a CRITICAL were tier C | NOT TESTED (no such record exists in the data; Abd to confirm whether the tier rules guarantee it) |
| W10d-02 | One system actor name | Every system entry `cmon-system` | XA chain actors with role system: `['cmon-system']`. F1: opened, system_recommended, tier_assigned and lifecycle_changed are all cmon-system | PASS |
| W10d-03 | "System" typed by a human | Refused, +1 access_denied | Submit and review both refused: "'cmon-system' and 'system' are reserved system actor names; a person cannot act under that name", +1. After the interval the next entry carries `repeats_not_logged: 5` | PASS |
| W10d-04 | Rule 1R MONITOR needs no override | Record system recommendation = MONITOR; MONITOR submit accepted with no reason | `monitor`; `ACCEPTED none` | PASS |
| W10d-05 | Server path takes coverage_start | V-SD3 over HTTP: XA:SD3-1 MONITOR, Rule 1R | `XA:SD3-1 monitor Rule 1R`, K0–K6 all PASS (`--variant V-SD3` server) | PASS |
| R12.4d | T2 reason gives alert, field, value, threshold | All four | "customer impact OBSERVED (txn_failure_rate = 9 (threshold > 5) on XT-205; was not observed at approval)" | PASS (see correction 1) |
| R14.10 | Two limit statements | Present | "Limit: escalation policies held outside CMON are not checked; until policy owners set mandatory_call: fa…" | PASS |
| EX-1 | Why not, for every other level | NO ACTION situations list monitor and CALL | XA:MB-019: `['call_administrator', 'monitor']` (T1 and T2); 12 of 12 situations PASS | PASS |
| C-1 | `follow_up_review` present | Present | `follow_up_review.required_entries` is read by my scripts | PASS |
| C-2 | `approval_history` shape | `{incident_id, submitters[], returners[], approver, approved_at}` | Present, plus `follow_up_of`, `status` and `entries` (an additive superset) | PASS |
| C-3 | R17 `GET /api/ledger/out-of-scope` | 200 | 404. The contract still marks it P (W7b-1) | **Open (Low)**, unchanged |

## Regression (my W10d scripts at this head)

| Script | Result |
|---|---|
| t_followup.py | 32 PASS. One FAIL is my test artefact (correction 2). R12.31 figures unchanged: base 0, V-RECUR 1 (T4), V-IMPACT-HI 0, L-VFU 1 (T2). R12.30a escalation banner now present on A and F1: "Administrator call recommended now; no approval is needed to call. CMON sends nothing." |
| t_followup2.py and t_followup3.py | All PASS |
| t_sd3.py | 28 PASS, 0 FAIL |
| t_owner.py | 16 PASS. The R15.5a artefact is unchanged (the line ends in the " (XA-CAT-3)" ref) |
| t_explain.py | 37 PASS, 0 FAIL. "What would change it" still verified by re-running the rules |
| t_comparator.py | 40 PASS, 3 FAIL: R12.21a and R12.21c are a real Low (below); R12.21d is an artefact (correction 3) |

## New finding (Low), for Tala/Omar

**R12.4-21a: "Not comparable" codes are in the wrong order.** R12.21 (W6e) requires the order T2, D2, T4, T5, D5, T8. `followup.not_comparable_line` sorts by `TRIGGER_TABLE`, so T8 comes before the D codes.

| Baseline lacks | Actual | Expected |
|---|---|---|
| episode_states and alert_index | "Not comparable with this approval: T5, T8, D5 (snapshot has no episode_states, alert_index)" | "…T5, D5, T8 …" |
| customer_impact, conflict_signals, episode_states and alert_index | "…T2, T4, T5, T8, D2, D5 …" | "…T2, D2, T4, T5, D5, T8 …" |

Repro: `t/t_comparator.py`, cases R12.21a and R12.21c.

## Corrections to my earlier reports

1. **R12.4d in W10d.** My hand-built observed entry had no threshold. With an engine-shaped entry (`threshold`, `comparison`, `threshold_text`), the reason includes "(threshold > 5)". My earlier check was also weak: the "5" it accepted came from "XT-205". `t_comparator_thr.py` uses the realistic entry.
2. **R12.17 "analyst\u2800x" in W10d.** I attributed this to W10b3-01, which was wrong. The submitter in that test is "analyst-x" (with a hyphen), so "analyst x" is a different name by design. The W10b3-01 class is covered properly in qa-w10e-foureyes-retest.md, where it PASSES.
3. **R12.21d.** My baseline B predates T8, so it has no `alert_index`, and the line correctly names T8.
4. **DC1R-03.** Confirmed fixed at the head: `decision-center-sync.md` item 7 reads "the stored value exactly as typed, byte for byte, including any leading or trailing spaces (page v2)". I had read the copy from before ada3c74.

## Still not tested

- **R12.15b/c:** my inputs have not yet produced a `follow_up_trigger` while a record is pending. W10c will build a dedicated case.
- **W10d-01f:** see the table above.

Lara (QA)
