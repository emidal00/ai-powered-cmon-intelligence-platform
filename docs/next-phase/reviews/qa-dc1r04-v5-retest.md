# QA re-test: Decision Center v5 (DC1R-04) and Omar's batch 142870e

Lara (QA). Run on 2026-12-23. All results below come from my own runs.

## 1. Decision Center v5 (DC1R-04)

**Input:** `project.v5.js`, md5 `99974ad4f3aefca093e1869041058475`, served from `ewv5/`. The other files are identical to v4 (`app.js`, `world.js` md5 unchanged). I used a fresh `http.server` on a free port, and stopped it by PID afterwards.

**Omar's `_v5` script copies.** I diffed them against my own v4 scripts. The only changes are the path (`/ewv4/` → `/ewv5/`); no assertion was changed. I then ran them myself.

**Owner's requirement:** conflicting submissions are detected and communicated, and a second submission never silently overwrites the first.

| Suite | Result (my run) | Notes |
|---|---|---|
| Full (`lara_v5a.js`) | 110 PASS, 9 FAIL | 4 × `1.*.keys` (see below), and 5 known artefacts identical to the v4 baseline: 2.2c (400 ms latency; 2.2c-r passes at 1.5 s), 2.6b, 2.9 and X (sandboxed-frame CORS image console line), 4.3 (`classList.add` and similar DOM calls matched by my regex) |
| Full with v5 keys rule (`lara_v5b.js`) | **114 PASS, 5 FAIL** | The 5 are the known artefacts |
| Re-run (`lara_rerun_v5.js`) | 8 PASS, 0 FAIL | |
| SD-10 (`lara_sd10_v5.js`) | 16 PASS, 0 FAIL | |
| New cases (`lara_retest_new_v5.js`) | **15 PASS, 0 FAIL** | Includes N7 and N8 |

**The 4 `1.*.keys` fails: I confirm Omar's explanation.** The v5 write now includes `submissions` by design. I did not just relax the check; I replaced it with a stricter v5 rule:
- the write holds exactly `page_events`, `rev`, `state`, `submission` and `submissions`;
- `submissions` and `page_events` each have exactly one key, and it is the **same** key;
- `submissions[key]` is byte-identical to `submission`;
- `state` is "submitted", and `history` is not written.

All 4 actions pass the stricter rule.

**DC1R-04: FIXED.** N7 (two sessions racing) used to report both sessions as "verified". It now shows `notice.kind "bad"`:

> Conflict: another decision was also submitted for this item (Reject at 2026-12-22 10:00 UTC by Owner (CEO)). Both are kept; neither replaced the other. …

Both page events are kept: `["20261222T100000000Z-othertab", "…-u973p42nrqv9"]`.

N8 (forced key collision) is now refused before writing: "A decision was already submitted at 2026-12-22 11:00 UTC by Owner (CEO); contact Zain. Nothing was saved."

Omar's V1–V4 show both submissions listed for the other session on its next load. I read those as his evidence; my own N7 covers the session that submits second.

**DC1R-05 (Low, documentation; Zain and Omar), new.** `decision-center-sync.md` still tells the coordinator to read `submission`, the singular field, which after a race holds the **last** writer: N7 shows `"stored": "this tab"`. It never mentions `submissions` or conflicts. A coordinator who follows the doc as written would record the second decision and not notice the first. The page shows the conflict to the Owner, but the recording step does not check it.

Proposed fix: sync step 2 reads every `submissions` entry later than the latest coordinator `history` entry. If there is more than one, it records nothing and asks the Owner which decision stands.

Also, step 3 says "Use the document version (`ifVersion`)". My notes on the in-page db contract (0.2.111) say it has no versions and the last writer wins. Please confirm which is true.

**Verdict:** DC1R-04 PASS on the page. **DC1R-05 open**: until it is fixed, the Owner's requirement holds on the page but is not yet guaranteed end to end.

## 2. Omar's batch (merged 142870e; run at aef7c31)

`run_all.sh aef7c31`:
- pytest **1072 passed**;
- demo runs twice with identical output.

| Item | Result | Evidence |
|---|---|---|
| W7c-Q1 (tier C "Mark group reviewed") | **FIXED** | `w7c_http.js`: `/review-group` on tier C refused 400 `Full review (tier C): "Mark group reviewed…`, nothing logged (20 → 20). The tier C record shows no "Mark group reviewed" button (`btns.js` button list). 9 class actions plus 1 individual review cover the 16 alerts exactly once; submit 200 |
| R13.8b "Group changed" wording | **FIXED** | Refusal `"Group changed: 1 new alerts"` (was "Class changed") |
| R13.8a `classes_reviewed` stale flag | **FIXED** | `w7c.py`: 18 PASS, 0 FAIL |
| R2.8 (g) repeat class action (12365a1) | **PASS** | New `r28g.py`: a second identical class action by the same or another analyst gives 400 `Already reviewed: class … covers 3 alerts`, ledger 9 → 9. After a new same-signature alert, a fresh class action is accepted, ledger +1, so the rule does not over-refuse |
| Q7-11 / Q7a successor side log | **FIXED (as far as built)** | `q7.py`: after tampering with the side log, the next call goes to a new log; side entries 35 → 35; logs `['side-3', 'side-3-2']`; `verify_side` False on side-3. Q7-12 (my assertion updated for `side-3-2`): accepted after restore. Verify-on-load and restoration carry-over are **NOT TESTED** (not built, per Zain) |
| R16 `GET /api/situations` (new route) | **PASS** (R10.13) | `route_audit.py`: no `?country` → 400; `?country=XB` → 404 and logged once in the serving chain (fresh store, 0 → 1); `?country=ZZ` → 404, not logged; `?country=XA` → 200 with no XB keys; unscoped → `404 not found` |
| W10b2-02 | **Still open** (Medium, Omar) | The unscoped `/api/state` still carries `seq, hash, prev_hash, payload` and the "Chain verified" line |
| Trigger direction (§9.10) and downgrade-override coverage | **NOT TESTED by me yet** | Covered only by Omar's pytest additions, which I have not independently checked |

Changes I made to my own suite, none of them product defects:
- RA-15 used `/api/situations` as its "unlisted" path, and that is now a real route. RA-15 now uses another path, and RA-16a–d and RA-24c were added for the new route.
- Q7-12 now accepts the Q7a `side-3-2` log.
- `known_failures.txt` now lists only W10b2-02 (×2) and the Q7-9 test limitation.

Lara (QA)
