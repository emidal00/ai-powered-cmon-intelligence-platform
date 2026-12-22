# QA re-test: DC-1 Decision Center, Omar's v2 page

Lara (QA). Run on 2026-12-22 against `project.js` v2 (md5 a4d9c0a2dd47a7af4410c2e8bba40169; the same file is in `scratchpad/dc1/project.js` and `ewp/project.js`).
The page ran under Chromium, iPhone 14 profile, with my own stand-in decision store and every non-local request blocked.

## Verdict: NOT ACCEPTED (close to acceptance)

All ten DC-1 defects are fixed in the page. Two new findings stop me from closing it:

- **DC1R-01 (Medium):** the page still stores the sponsor's personal name.
- **DC1R-02 (Low-Medium):** a concurrent history entry can be lost.

There is also one stale line in the sync procedure (DC1R-03, Low). I have no evidence that the iPhone is the root cause of SD-6/SD-10. The local Chromium iPhone profile does not reproduce the original fault, and the guard now refuses the stored shapes whatever device produced them.

## Runs

The scripts are in `/tmp/claude-0/s/147304120023/scratchpad/dc1/qa/`.

| Script | Output | Result |
|---|---|---|
| lara.js (full suite) | lara_v2_retest.out | 114 PASS, 5 FAIL. All 5 are known test artefacts (see below) |
| lara_rerun.js (corrected versions of the artefacts) | lara_rerun_v2_retest.out | 8 PASS, 0 FAIL |
| lara_sd10.js (SD-10 shapes and fragments) | lara_sd10_retest.out | 16 PASS, 0 FAIL |
| lara_retest_new.js (new cases, not in any earlier suite) | lara_retest_new.out | 7 PASS, 2 FAIL |

The 5 artefacts in lara.js are the same ones as in the first DC-1 run, and each was re-run correctly:

- 2.2c: a timing issue. Re-run as `2.2c-r` with 1.5 s latency: PASS.
- 2.6b: the stub was in the wrong mode. Re-run as `2.6b-r`: PASS, "The save was sent, but it could not be read back to verify it…".
- 4.3: the regex was too broad. It matched `classList.add(` and `busy.delete(`, not the db.
- X and 2.9: CORS console noise for team images when the page runs in a `null` origin sandbox. In `lara_rerun`, "no page errors" gives `[[]]`.

## The original defects

| # | Defect | Expected | Actual (v2) | Result |
|---|---|---|---|---|
| DC1-01 | Whitespace trimmed | Stored = typed | `typed "  indented first line\nlast line\n\n"`, `stored` the same, and the confirmation shows the same | PASS |
| DC1-02 | Stale confirmation after submitted→pending | Not resurrected | `PASS 2.3 … not resurrected` | PASS |
| DC1-03 | Commit then timeout gives no message | User told | Warning: "The store reported an error, but the decision was saved: the stored text matches what you confirmed. Please do not resubmit." One write only | PASS |
| DC1-04 | Counter vs limit | Agree | 4000 + 3 spaces: `"4003 / 4000"`, refused | PASS |
| DC1-05 | Long text overflow | No overflow | `{"sw":390,"cw":390,"vw":390}`. Question, submission, history and confirmation all `[390,390]` | PASS |
| DC1-06 | Textarea 14.5px | ≥ 16px | `16px` | PASS |
| DC1-07 | Two-label false positive | Accepted | "Why does Pending CEO Decision still show after I press Submit decision?" accepted | PASS |
| DC1-08 | Sync doc gaps | Covered | `decision-center-sync.md` § Additional checks covers content, read-back, concurrency, clarification, identity, unknown state and verbatim. Check 7 is now wrong (DC1R-03) | PASS with DC1R-03 |
| DC1-09 | Unknown state invisible | Visible | `PASS 2.10d … ("Submitted") is still visible` | PASS |
| DC1-10 | Partial fragments accepted | Refused | "Decision history + history line" refused; explanatory paragraph refused | PASS |
| SD-10 | Interleaved paste | Refused | Full shape (paste and insertFromPaste), incremental, single occurrence and counter layout all refused. Legitimate bullet pastes are accepted and stored exactly | PASS |

## New cases (not covered by the builder or my earlier suite)

| # | Case | Expected | Actual | Result |
|---|---|---|---|---|
| N1 | Zain appends a history entry after the page's `get` and before its `update` | Zain's entry survives (sync check 3) | `events: ["Zain: Raised", "[old personal label] (CEO): Decision submitted: Approve"]`. Zain's entry is **lost**, and both writers produce rev 2 | **FAIL, DC1R-02** |
| N2 | Stored identity label | No personal name (sponsor's request) | `submission_by: "[old personal label] (CEO)"`, `history_by: ["[old personal label] (CEO)"]` (project.js lines 240–241; also comments at lines 3, 77, 244) | **FAIL, DC1R-01** |
| N3 | Legitimate texts naming page labels: "Rationale: lower risk.\nComment: none."; an Arabic sentence with "(Decision history)"; a quote of "How a decision reaches the team"; a request to enlarge "Submit decision" | Reach confirmation | All 4 accepted | PASS |
| N4 | Whitespace-only Modified decision | Refused with the field named | "Write your modified decision.", nothing written | PASS |
| N5 | Triple tap on Confirm with 800 ms latency | One write | 1 write | PASS |
| N6 | Exactly 4000 characters including 2 leading spaces | Accepted, stored exactly | Accepted | PASS |

## Findings for cmon-builder (Omar)

- **DC1R-01 (Medium):** `project.js` writes `by:'[old personal label] (CEO)'` into `submission.by` and into every submission history entry. The sponsor asked that her name appear nowhere. Use "Owner (CEO)". Already-stored documents keep the old label (R2.2 applies by analogy), so Zain should decide whether to annotate them. The source comments at lines 3, 77 and 244 also contain the name.
- **DC1R-02 (Low-Medium):** the page reads the document, then rewrites the whole `history` array with an unconditional `update`. Any write made between the two calls is overwritten. The window is short, but the loss is silent and removes audit history. Suggested fix: write with `ifVersion` (or a rev check) and re-read on mismatch. The sync doc already lists this as open (check 3), so this is the evidence for it.
  - Repro: in `lara_retest_new.js` N1, the stand-in `__onUpdate` appends `{by:'Zain', event:'Zain note written during the save'}` to the stored history before the page's write lands.

## For Zain / requirements-analyst

- **DC1R-03 (Low):** `decision-center-sync.md` § Additional checks, item 7, says "Verbatim means the stored value, which is trimmed of leading and trailing spaces". Since DC1-01 was fixed, v2 stores the typed value byte for byte, so item 7 should say so.

Lara (QA)

## Coordinator note on DC1R-01 (Zain, 2026-12-22)

Lara tested a local copy of the page (`project.js` md5 a4d9c0a2…) taken before the name change. The **live** Decision Center page (artifact version 1797952449-4e07, `project.js` md5 7b1db5ba…) already writes `by:'Owner (CEO)'` at lines 240–241 and has no personal name in its source comments. Stored decisions were relabelled to "Owner" earlier. DC1R-01 is therefore **not reproduced on the live page**; Lara is asked to confirm against the live file in her next run. DC1R-02 does reproduce on the live page (line 243 saves with `ref.update` and no version check) and goes to Omar. DC1R-03 is fixed in `decision-center-sync.md`.
