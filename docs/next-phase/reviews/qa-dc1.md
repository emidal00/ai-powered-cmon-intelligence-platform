# DC-1 independent validation: CEO Decision Center submit/sync hardening

Lara (QA), 2026-12-22. "Show me the output, not the claim."

Tested: /tmp/claude-0/s/147304120023/scratchpad/dc1/project.js (Omar's DC-1 version, identical to ewp/project.js, `diff` clean).
My tests use my own stand-in db and scenarios; dctest.js was not reused:
- /tmp/claude-0/s/147304120023/scratchpad/dc1/qa/lara.js: full suite. Output: qa/lara.out, 105 passed, 14 failed.
- /tmp/claude-0/s/147304120023/scratchpad/dc1/qa/lara_rerun.js: diagnosis reruns. Output: qa/lara_rerun.out, 5 passed, 3 failed.
- /tmp/claude-0/s/147304120023/scratchpad/dc1/qa/lara_sd10.js: the SD-10 paste shape (14:40 evidence). Output: qa/lara_sd10.out, 14 passed, 2 failed.

Screenshots: qa/lara-flow.png, qa/lara-confirm.png, qa/lara-long.png, qa/lara-overflow.png.
Run: serve the dc1 folder (`python3 -m http.server 8791 --bind 127.0.0.1`), then `cd qa && NODE_PATH=$(npm root -g) LARA_PORT=8791 node lara.js` (likewise lara_rerun.js, lara_sd10.js).
The CMON repository was not touched, apart from reading docs/next-phase/decision-center-sync.md.

## Verdict

**Not accepted as done: 2 Medium and 8 Low defects open. Recommendation: keep Omar's version live.**
- It refuses every complete SD-6 and SD-10 shape I built, whether typed, pasted with a real Ctrl+V, or sent as `insertFromPaste`.
- It does not refuse legitimate pastes.
- Every action stored exactly what the confirmation showed.
- Double submits give one write, and the page never writes "recorded".

Rolling back to the previous version would remove all of these protections. Fix the defects below in place.

## Results

| # | Criterion | Expected | Actual (my run) | Result |
|---|---|---|---|---|
| 1a | Confirmation shows the exact text (approve, reject, modify, clarify) | Every field exactly as typed | `PASS 1.<action>.confirm` for all four. Arabic, emoji ZWJ and flag sequences, NFD `e\u0301`, tabs, blank lines, `</textarea><script>`, `&amp;`, `${}` and backticks shown literally | PASS |
| 1b | Stored equals typed, interior content | Byte for byte | `PASS 1.<action>.bytes` for all four, for example `"قرار معدّل: نعم، مع شرط ✓\nSecond line <b>bold</b> </textarea><script>window.__x=1</script> &amp; ..."` | PASS |
| 1c | Stored equals typed, leading/trailing whitespace | Byte for byte | `FAIL 1.trim {"typed":"  indented first line\nlast line\n\n","stored":"indented first line\nlast line","confirmShown":"indented first line\nlast line"}`. The confirmation does show the trimmed value | FAIL (DC1-01, Low) |
| 1d | Write sets state "submitted" only | Only state, submission{action,text,rationale,comment,at,by}, history, rev | `PASS 1.<action>.keys`; the only write call is `.update({state:'submitted',submission,history,rev})` | PASS |
| 1e | History entry | One entry appended, earlier ones kept, `at` = submission.at | `PASS 1.<action>.hist` for all four | PASS |
| 1f | rev bump | +1 (missing rev becomes 1) | `{"before":1,"after":2}`, `{"after":1}` | PASS |
| 1g | Badge and status counts | 4→3→2→1→hidden | `3 pending · 1 awaiting synchronization · 1 recorded` … `0 pending · 4 awaiting synchronization · 1 recorded`; badge hidden at 0 | PASS |
| 2a | Re-render while typing | No lost keystrokes, focus kept, draft restored | Snapshots every 25 ms while typing: `PASS 2.1a … "f":true`; `2.1b`, `2.1d`, `2.1e` PASS | PASS |
| 2b | Double submit | One write | Double click on Submit decision gives one panel. 5 synchronous Confirm clicks plus Enter plus Space give exactly 1 write (`2.2d`, `2.2e`) | PASS |
| 2c | Snapshot while confirming or saving | Panel kept; Saving… stays disabled | `PASS 2.2b`; `PASS 2.2c-r {"btn":{"d":true,"t":"Saving…"},"q":true}` | PASS |
| 2d | Item leaves pending and comes back (clarification cycle) | Old unconfirmed panel discarded | `FAIL 2.3 {"a":"Reject",…,"c":"OLD reject from first session"}` | FAIL (DC1-02, Medium) |
| 2e | Refused write | Error, still pending, retry possible | invalid_argument, quota_exceeded, a thrown Error, and a failing get() all PASS; the retry saves and verifies | PASS |
| 2f | Write commits but the call rejects (timeout) | The user is told it is uncertain | `FAIL 2.5a {"err":null,"state":"submitted","cfm":false,"notice":null}`. One write only (`PASS 2.5b`) | FAIL (DC1-03, Low) |
| 2g | Read-back mismatch / unavailable | "bad" notice with the confirmed text | One trailing space added by the store is caught (`2.6a`); "could not be read back" (`2.6b-r`) | PASS |
| 2h | Not pending at confirm (submitted elsewhere, recorded, deleted) | No write; warning with the confirmed text | `2.7 A submitted`, `2.7 B recorded`, `2.7 deleted` PASS | PASS |
| 2i | 4000-character limits | 4000 accepted; 4001 refused with the field named; no truncation | 3 × 4000 stored and verified. 4001/4002 refused with both fields named. Emoji counted in UTF-16 units consistently. But `FAIL 2.8e {"counter":"4003 / 4000","accepted":true}` | PASS with DC1-04 (Low) |
| 2j | Iframe sandbox without allow-forms | Save works; Enter on a radio does not navigate | `PASS 2.9 allow-scripts`, `PASS 2.9 allow-scripts allow-same-origin` | PASS |
| 2k | Escaping/XSS of stored decisions | Everything renders as text | Markup in every stored field (title, question, alternatives, submission incl. action, history at/by/event/detail, sync commit/branch/relayed_to/note) and a doc id containing `"`: `PASS 2.10a` | PASS |
| 2l | No page errors | None from project.js | Empty in all same-origin runs. The opaque-origin sandbox frame shows CORS errors for `team/*.png` from app.js 3D textures, not the Decision Center | PASS |
| 2m | iPhone 14 layout | No horizontal overflow; targets ≥ 40 px | Normal content `[390,390]`, targets OK. A long unbroken URL in question, submission or history: `[2309,390]`, `[2309,390]`, `[2260,390]`. Textarea font `14.5px` | FAIL (DC1-05, DC1-06, Low) |
| 3a | Guards block the SD-6 shape | Blocked, fields named | No input events: `PASS 3.1` (typed-text guard, all 3 fields named). With input events: `PASS 3.2` (page-text guard). Short tails: `PASS 3.3` ×2 | PASS |
| 3b | Guards accept legitimate input | Paste, autocorrect/dictation, IME, undo, draft, one quoted phrase | Real Ctrl+V, `insertFromPaste`, `insertReplacementText`, CDP IME (Arabic), Ctrl+Z, changing the choice after typing, a restored draft, "Please add this to the Decision history." all PASS | PASS |
| 3c | No false positive when quoting the page | Accepted | `FAIL 3.4 "Why does Pending CEO Decision still show after I press Submit decision?"` refused | FAIL (DC1-07, Low) |
| 5a | SD-10 shape is refused (page text interleaved before each pasted bullet, words split) | Refused, nothing written | All PASS: one real Ctrl+V paste; one `insertFromPaste` into Rationale; typed intro followed by 3 separate pastes; a single tail plus one bullet; the same shape in the DC-1 layout (`Rationale\n0 / 4000\nComment\n0 / 4000\nSubmit decision…`). Each was refused, for example `"The Modified decision or question field contains this page's own text …"` | PASS |
| 5b | A legitimate paste is not refused by the typed-text guard | Accepted, stored exactly | Clean bullets by real Ctrl+V, by `insertFromPaste`, by 3 separate pastes after typing, and a paste of card text all PASS, and stored equals the pasted text (`… (stored)` PASS) | PASS |
| 5c | Partial page-text fragments are refused | Refused | `FAIL 5 fragment: only "Decision history" + history line` (accepted); `FAIL 5 fragment: only the explanatory paragraph` (accepted) | FAIL (DC1-10, Low) |
| 4a | The page never sets "recorded" | No code path | One `update()` with literal `state:'submitted'`; no db `set/add/delete` (manual review); at runtime, every write had state "submitted" | PASS |
| 4b | Sync procedure matches what the page writes | Zain cannot miss or misread a submission | Gaps below | FAIL (DC1-08 Medium, DC1-09 Low) |

Counts: 28 rows, of which 18 PASS (2 of them, 2i and 3a, with a defect noted), 9 FAIL and 1 INFO (3d below). Defects: 2 Medium, 8 Low.

3d (INFO): the page-text guard threshold is ≥ 2 hits, by design. A tail with one UI phrase (`"Comment\n  Submit decision\nSD-7: …"`) passes it. It is still blocked by the typed-text guard unless input events fired.

## SD-10 observation for Zain (where the split words may come from)

In my test "three separate pastes of clean bullets after typing", my helper clicks the field before each Ctrl+V, as a user taps the field to bring up iOS's Paste menu. The click moved the caret to the tap point inside the existing text, and the result was `"Approved with limits:\n- CRITICAL alerts requi\n- WA…"`: a later paste split an earlier word mid-word, the same symptom as "Allo\nw" and "CRITICAL ale\nring". So tap-to-paste caret placement is a plausible cause of the split words, separate from wherever the page text came from. Neither guard can detect this, because it is genuine user input. The only protection is the confirmation panel, which shows the exact text, and the panel did show it in that run. Not verified on a real iPhone.

## Defects (for cmon-builder: Omar)

Repro setup: serve the dc1 folder; open `/ewp/test.html` in Chromium (iPhone 14 profile) with the `stub()` stand-in db from qa/lara.js; open the Project panel.

**DC1-02 (Medium): a stale confirmation comes back after submitted → pending.**
Steps: on pending A choose Reject, Comment "OLD reject from first session", press Submit decision, do not confirm. The store sets A `state:'submitted'` (snapshot), then `state:'pending'` (snapshot; Zain answering a clarification).
Expected: a fresh form. Actual: the old "Check before saving. This is exactly what will be stored: Reject … OLD reject from first session" panel is back, one tap from saving (`FAIL 2.3`).
Cause: `confirmFor[id]`/`drafts[id]` are not cleared when a snapshot shows the item is no longer pending. Fix idea: clear them in `render()` for non-pending ids, or key them by `rev`.

**DC1-03 (Low): if the write commits but the call rejects, there is no message.**
Steps: confirm on A with a store whose `update()` applies the write and then throws `{code:'deadline_exceeded'}`. Actual: `{"err":null,"state":"submitted","cfm":false,"notice":null}`. `errs[id]` renders only inside the form, which is gone once the card moves to Submitted. Owner gets no "not verified" warning. Fix idea: also set `notices[id]`, or re-read in the catch and verify as on success.

**DC1-01 (Low): leading/trailing whitespace is trimmed** (`p[n]=raw[n].trim()`). What is stored equals what was confirmed, not what was typed. Use trim only for the empty check, or record this as accepted behaviour.

**DC1-04 (Low): the counter uses the raw length and the check uses the trimmed length.** 4000 + 3 trailing spaces shows `4003 / 4000` in red but is accepted.

**DC1-05 (Low, also present in project.orig.js): long unbroken text overflows on iPhone 14.** A 284-character URL in question, submission or history detail makes `.pn` scrollWidth 2309 px against 390 px (qa/lara-overflow.png). Fix idea: `#pp dd,#pp ol.hist li,#pp .note{overflow-wrap:anywhere}`.

**DC1-06 (Low, not verified on a device): the textarea font is 14.5px** (`#pp textarea{font:inherit}` overrides the page's 16px). iOS Safari zooms on focus below 16px. Use `font-size:16px`.

**DC1-07 (Low): a false positive on a real question naming two labels.** "Why does Pending CEO Decision still show after I press Submit decision?" is refused. Fix idea: match the SD-6/SD-10 structure (labels on their own lines, or label runs such as "RationaleComment", or the history-line format), not a plain phrase count; or offer "Save anyway" after a warning.

**DC1-10 (Low): partial page-text fragments pass the page-text guard.**
Inputs, each sent as `insertFromPaste` into Modified decision with Modify selected:
(a) `"Decision history\n2026-12-22 14:30 UTC · Zain: Raised as a sponsor decision — Recorded in sponsor-decisions.md (f910564)\n- CRITICAL alerts require individual review."`
(b) `"How a decision reaches the team: you submit here → Zain checks this store … leave a comment for Claude on this page.\n- CRITICAL alerts require individual review."`
Both reach the confirmation panel, and only one phrase hits. The full SD-10 shape is refused, but a smaller selection captured by the same mechanism would not be. Fix idea: treat the explanatory paragraph and the history-line pattern (`YYYY-MM-DD HH:MM UTC · Name: `) as hits on their own. The confirmation panel remains the backstop.

**DC1-09 (Low): an unrecognised state is invisible.** `state:'Submitted'` (a typo) appears in no list and no count (`FAIL 2.10d`). Show unknown states in Pending with the existing "Unknown state" chip.

## Synchronization review (DC1-08, Medium, for Zain and requirements-analyst)

Document reviewed: /home/user/ai-powered-cmon-intelligence-platform/docs/next-phase/decision-center-sync.md. The page writes `state:'submitted'`, `submission{action,text,rationale,comment,at,by}`, the whole `history` array, and `rev`. Gaps:
1. **Read-back failures are invisible to Zain.** The "bad" notices exist only in Owner's browser, so Zain sees a normal `submitted` document. That is how SD-6 and SD-10 went through. Either the page writes a flag (for example `submission.verified:false`), or the procedure requires a content check before recording.
2. **No content sanity check.** Step 2 says "copy verbatim". Add: if any field contains interface text (labels, history lines, the "How a decision reaches the team" paragraph) or obviously split words, do not record; ask Owner to confirm.
3. **`rev` is not mentioned.** The page bumps `rev` and does not use `ifVersion`. Zain should note `rev` and `submission.at` at step 1 and abort the Recorded write if either has changed. Whether the real store supports `ifVersion` is unverified.
4. **History is read-modify-write.** The page writes the whole array built from its own earlier `get()`, so a history entry Zain appends in that window is lost.
5. **The clarification cycle is unspecified at the data level.** Back to Pending, but should the old `submission` be kept, moved into history, or cleared? The page shows it above the new form, and with DC1-02 a stale panel comes back.
6. **`submission.by` is the constant 'Owner (CEO)'.** It is not an authenticated identity; authorship rests on the owner-only write rule.
7. **"Verbatim" means the trimmed value** (DC1-01).
8. **Unknown states** (DC1-09): the exact `state == "submitted"` query misses typos.

## Test artefacts (not product defects)

- First-run `2.2c`: the 400 ms latency ran out during the key presses. Re-run with 1.5 s: `PASS 2.2c-r`.
- First-run `2.6b`: my stub failed the confirm-time read as well. Corrected: `PASS 2.6b-r`.
- `4.3`: my regex matched `Set`/`classList` methods. Manual review found no db `set/add/delete` calls.
- `2.9 … errors` and `X`: CORS errors for app.js textures in an opaque-origin frame. The same-origin sandbox run was clean.

## Limits

- Chromium only (Playwright headless with the iPhone 14 profile, not WebKit). Real iOS paste, selection, dictation, autocorrect commit, button-tap focus and the 16px zoom were not observed. Input events were simulated with WebKit's inputType values.
- Stand-in db (my stub), not `claude.use('db')`. Real error codes, latency, snapshot ordering, `fromCache`, size limits and `ifVersion` were not tested.
- The real claude.ai host was not tested. The SD-6/SD-10 cause has not been reproduced. The guards detect and refuse the observed shapes; they do not prove the cause is gone.
- Only one session was tested. Two-device races were simulated by changing the store between review and confirm.

Lara (QA)
