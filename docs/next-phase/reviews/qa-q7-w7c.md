# QA: Q7 broken-chain side log and W7c equivalence-class review

Lara (QA). Run 2026-12-23 on a clean clone of `claude/gracious-ride-srn1fm` at **6f69323** (code as at 68d8663).
- `pytest -q`: **1054 passed in 32.78s**.
- `python -m cmon.demo`: rc=0, byte-identical to the 4abb426 run.

Scripts and outputs are in `/tmp/claude-0/s/147304120023/scratchpad/w10g/t/`:
- `q7.py`
- `w7c.py`
- `w7c_http.js`
- `btns.js`
- `crit_guard.py`

## Verdict: both mostly PASS. One Medium-priority question and four Lows

| Area | PASS | FAIL / open |
|---|---|---|
| Q7 side log | 12 | 1 Low (Q7-11) |
| W7c class review | 21 | 2 Low (R13.8b wording, `stale` flag); 1 spec conflict for Abd (W7c-Q1) |

## Q7 (sprint-plan 9.8 Q7, R2.10, R2.8 f)

Setup: tamper XA seq 3 (content changed, hash kept), giving "hash does not match the entry content".

| # | Check | Actual | Result |
|---|---|---|---|
| Q7-1 | Open and review are refused naming seq 3; a call is accepted | "cannot open a new record: the XA chain failed verification at seq 3 …"; call ACCEPTED | PASS |
| Q7-2 | Nothing is appended to the broken chain | 14 entries before, 14 after (and after 31 calls) | PASS |
| Q7-3 | One side log `side-3`, whose genesis `side_log_opened` is written by cmon-system | Payload has `first_bad_seq 3`, `last_good_hash`, `stored_head_hash`, `detected_at`, `reason` | PASS |
| Q7-4 | The side log is its own valid hash chain | `verify_side` ok, 5 entries | PASS |
| Q7-5 | The (f) refusals and the call go to the side log | `side_log_opened`, `access_denied` ×3 (open-attempt and 2 records), `administrator_called` | PASS |
| Q7-6 | R2.8 rate limit in the side log | 5 repeats add 0 entries | PASS |
| Q7-7 | Calls are never lost | 31 calls from 3 people: all 31 in the side log; main chain +0 | PASS |
| Q7-8 | The record marks the call | "Call already placed at 09:02 by Bo Chen (phoned the DBA); recorded on a broken chain (first bad seq 3) in side log side-3"; 16 calls on the record | PASS |
| Q7-9 | "Read-only: the XA chain failed verification at seq 3" | `read_only_reason` = "the XA chain failed verification at seq 3"; `index.html` line 1144 renders "Read-only: ${reason}" | PASS (data plus template; not rendered, because a broken chain cannot be reached over HTTP) |
| Q7-10 | XB is unaffected | XB open accepted, XB chain grows, no XB side log, XB verifies | PASS |
| Q7-11 | **A tampered side log** (side seq 4 actor changed) | `verify_side` fails at seq 4, but the next call is **appended to the same broken side log** (35 → 36 entries), and no new side log is opened | **FAIL (Low)**, Omar/Adam |
| Q7-12 | Restoring the original entry unlocks | Review accepted and appended to the main chain; side log kept | PASS |
| Q7-13 | Side-log calls stay visible after the restore | 17 calls on the record | PASS |

**Q7-11.** Q7 says "never extend untrusted history", but the side log's own integrity is not checked before an append. Suggested fix: verify the side log before each append, and if it is broken, open `side-<n>-b` (or refuse with a message while still keeping the call somewhere). The spec does not say which. Adam to decide, Omar to build. Calls are still never lost.

Not in scope: steps 1–5 and 7 (quarantine, restore, carrying calls), which are an Increment 3 offline command. "Carry calls" is therefore not tested.

## W7c (R13.1–R13.11, R3.4, R3.11, R3.18, 9.7.1, 9.7.5 Q2)

**My own multi-class group:** base T1 plus equivalent copies of MB-017 (L-E0, L-E1, L-E2), a MINOR copy (L-M1), and copies of MB-002 (L-Q1, L-Q2). Omar is right that T1 has no multi-class group. Every T1 group has one class.

| # | Check | Actual | Result |
|---|---|---|---|
| R13.1 | Equal signatures share a class; a different severity is its own class | `[('L-E0','MB-017','L-E1','L-E2'), ('L-M1',)]` | PASS |
| R13.7a | Classes partition the group | 5 alerts, each once | PASS |
| R13.5 | Representative = earliest (time, ID); a tie goes to the lower ID | L-E0 (same time as MB-017) | PASS |
| R13.9a | "Mark group reviewed" on a multi-class group | 400-type refusal "has 2 evidence classes; review each class (or alert) separately", not logged | PASS |
| R13.9b | Stale/unknown class key, unknown chunk, bad `chunk_index` type, unknown incident | All refused (HTTP 400), ledger +0 | PASS |
| R13.8b | Shown IDs miss a member | Refused, nothing recorded. The message is **"Class changed: 1 new alerts"**; R13.8(b) requires the R3.11 message "Group changed: 1 new alerts" | **FAIL (Low, wording)** |
| R13.8b2 | Shown IDs contain an extra alert | "Class changed: 1 alerts no longer in the class", nothing recorded | PASS |
| R13.7b | One class action writes one `group_reviewed` entry | Payload `basis equivalent_evidence`, `class_key`, `chunk_index`, `representative_alert_id L-E0`, `covered_alert_ids` listed individually, `tier`, `shown_alert_ids`, `group_id` | PASS |
| 3.4 | `classes_reviewed` | Lists the action, `stale: false` | PASS |
| R13.8a | A new same-signature alert (L-E3) arrives | The group gets a new ID (members changed), and the record follows it. L-E3 shows as not yet reviewed and submit is refused until it is covered. A class action on the new group is accepted. **But `classes_reviewed` still shows the old action as `stale: false`**, because the old group ID no longer resolves and so `stale` is never computed | **FAIL (Low)**, Omar |
| R13.8d | The earlier class entry is unchanged and never lists L-E3 | Confirmed | PASS |
| R13.4/R3.8 | Every class covered gives submit accepted | ACCEPTED | PASS |
| R2.9 | The class reviewer cannot approve | Refused: "…(this approver initiated, prepared, submitted it)" | PASS |
| SD-10 | A class containing CRITICAL MB-009 | Refused: "MB-009 must be reviewed individually: reviewed individually: severity CRITICAL above MAJOR (RP-XA-MB v1); …", not logged | PASS |
| SD-10 guard | The class is wrongly marked eligible (test patch) but holds CRITICAL | "CRITICAL alerts are always reviewed individually: MB-009", not logged | PASS |
| R13.4 | Tier C: one action covers an eligible class (MB-001, MB-002, L-Q1, L-Q2) | ACCEPTED | PASS |
| R13.11 | 20 shuffles | Identical keys, chunks, representatives and eligibility | PASS |
| R13.3 | An XB copy with the same resource | Never in an XA class | PASS |
| HTTP R13 | POST `/api/incidents/{id}/review-class` on tier C XA:MB-001 | 10 class actions plus 1 individual review (MB-009) cover all 16 alerts; submit 200 | PASS |
| R13.12 | Review actions, counted from the service's classes (synthetic test result; review actions, not time, not value) | XA T1 **13 of 19**, XA T2 **20 of 26**, XB T1 2 of 2, XB T2 3 of 3. These equal the Architect's estimates. The QA oracle file has no figure, so this count is not independent of the class computation | PASS (see note) |
| R3.18 | Forbidden words in the rendered record view and overview | None found | PASS |

**W7c-Q1 (Medium priority, for Abd and Omar): "Mark group reviewed" on tier C.** R3.4 and R13.4 say "the ordinary 'Mark group reviewed' stays refused in tier C". The design handoff also removes group controls from tier C. In the build:
- the tier C record XA:MB-001 shows **"Mark group reviewed (alerts stay visible and recorded)" on 9 of 10 groups**;
- `POST /review-group` on a one-class tier C group returns **200** and writes a class action (`basis: equivalent_evidence`, `workflow.py:1187`, "SD-7 (W7c): 'Mark group reviewed' is the action for a one-class group").

The effect is a valid class action, and CRITICAL groups are still refused, so the Owner's limits hold. But the label and the route contradict R3.4/R13.4 as written. Either:
- (a) change the tier C label to the class wording, "Mark these n alerts reviewed (same evidence; alerts stay visible and recorded)", and send it through `review-class`; or
- (b) Abd amends R3.4/R13.4 to allow it.

Until one of these happens I record it as open.

Also noticed (Low): a second class action on an already-covered class is accepted and writes another `group_reviewed` entry (my HTTP run covered MB-001/MB-002 twice). This is harmless, but it inflates the action counts. Abd to say whether a repeat should be refused.

Lara (QA)
