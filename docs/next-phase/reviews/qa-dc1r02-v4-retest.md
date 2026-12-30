# QA re-test: DC1R-02, Decision Center page v4

Lara (QA). Run 2026-12-22/23 against `project.v4.js` (md5 b88f8495bd282b483ca6d98818ab9781, built from the live file 7b1db5ba…).
- Browser: Chromium, iPhone 14 profile, every non-local request blocked.
- Store: my own stand-in, changed to the in-page db contract 0.2.111 as briefed: no versions, last writer wins, `update` merges nested objects recursively and replaces arrays. My merge is a 1-line recursive merge of my own (`__dm`). I did not use Omar's `*_merge.js`.
- Scripts and outputs are in `/tmp/claude-0/s/147304120023/scratchpad/dc1/qa/`, named `*_v4.js` / `*_v4.out`, plus `lara_v4a.js`.

## Verdict: DC1R-02 FIXED; one new Low (DC1R-04), one accepted risk

| Suite | Result |
|---|---|
| lara_v4a.js (full suite, with the 9 history assertions changed to the v4 design) | 114 PASS, 5 FAIL. The 5 are the known test artefacts: 2.2c timing, 2.6b stub mode, 4.3 over-broad regex, and two from CORS image noise in the sandbox |
| lara_v4.js (unchanged original assertions) | 105 PASS, 14 FAIL. These are the 5 artefacts plus 9 expected design changes (below) |
| lara_rerun_v4.js (corrected artefacts) | 8 PASS, 0 FAIL |
| lara_sd10_v4.js (pasted page text, fragments) | 16 PASS, 0 FAIL |
| lara_retest_new_v4.js (N1–N10) | 13 PASS, 2 FAIL (N7, N8) |

The 9 expected design changes (`1.*.keys`, `1.*.hist`, `2.2e`) come from the new write shape. In v4 the write is exactly `{state, submission, rev, page_events:{<one key>}}`. `history` is not written, and exactly one page event is added, with `event` "Decision submitted: <action>" and `at` = `submission.at`. All 9 PASS in `lara_v4a.js`.

| # | Case | Expected | Actual | Result |
|---|---|---|---|---|
| N1 | Zain appends to `history` (and bumps `rev`) between the page's read and its write | Zain's entry survives | `events: ["Zain: Raised", "Zain: Zain note written during the save"]` | **PASS** (DC1R-02 fixed) |
| N1b | Same race; check the display and the read-back | Both entries kept and shown; save verified | history 2 entries, page_events 1, 3 lines shown, notice `ok` | PASS |
| N1c | `rev` under the same race | — | Page and Zain both wrote `rev` = old + 1 (stored rev 2). `rev` is not a reliable counter | Informational (see below) |
| N2 | Stored identity label | "Owner (CEO)" | `submission_by: "Owner (CEO)"`, nothing written to history | PASS |
| N3–N6 | Labels in legitimate text, whitespace-only text, triple tap, 4000 characters | As before | All PASS (triple tap: 1 write) | PASS |
| N7 | **Two page sessions race on one item.** Both read "pending"; the other session's submission lands between this page's read and write | The page warns that another submission exists or was overwritten | Stored `submission` is this tab's ("this tab"); the other tab's `rationale`/`comment` "OTHER TAB" is gone from `submission`. Both page events are kept: `["20261222T100000000Z-othertab", "20261222T180448995Z-…"]`. Notice: "Saved and verified…" | **FAIL, DC1R-04 (Low)** |
| N8 | Forced `page_events` key collision (same millisecond and same 64-bit random value, both stubbed) | Earlier event kept or detected | One key; the earlier event was replaced; notice "verified" | FAIL under forced conditions only. Accepted risk: the chance is about 2^-64 per pair in the same millisecond |
| N9 | 3000 page events plus malformed ones (null, array, string, nested object, numeric `at`) plus markup in by/event/detail | Renders; no overflow, script or error | 3003 lines, scrollWidth 390, `__x` 0, no `img[src=x]`, no page errors, 4.7 s in headless Chromium | PASS |
| N10 | Recorded item with page_events and a Zain history entry | No form; merged in time order | "08:00 … Owner (CEO): Decision submitted: Approve", then "09:00 … Zain: Recorded" | PASS |

## Findings

- **DC1R-04 (Low), Omar.** Two open sessions (for example phone and laptop) can both submit the same item. The second overwrites `submission` (last writer wins), and **both** sessions are told "Saved and verified". The audit trail survives, because both page events stay in `page_events`. So nothing is lost permanently, but the first decision is no longer the stored `submission`.
  - Suggested fix: during the read-back, if `page_events` holds another submission event newer than the snapshot the page read, show a warning instead of "verified", for example "Another submission was saved at <time>; tell Zain which one stands".
  - Repro: `lara_retest_new_v4.js` N7.
- **Sync procedure gap (Zain).** `decision-center-sync.md` does not mention `page_events` or the merged display. Checkpoint step 1 and check 2 ("a submission event without a matching `submission`") must now read `page_events`, not only `history`.
  - Add a check: **more than one page submission event since the item last became pending** means "ask the Owner which one stands" (this covers DC1R-04 until it is fixed).
  - Do not use `rev` to detect concurrent writes: both writers set old + 1 (N1c).
- **Known limit: the real in-page store cannot be tested from here.** My stand-in follows the written contract (recursive merge, arrays replaced, last writer wins); the real merge may differ. To verify after publish, with the Owner's agreement, on a throwaway decision document (for example `QA-MERGE-1`), Zain would:
  1. write `page_events: {a: {...}}`, then `page_events: {b: {...}}`, and read back: both keys must be present (the merge works);
  2. write `history: [x]`, then `history: [y]`, and read back: only `[y]` (arrays are replaced, as the contract says);
  3. have the Owner submit one test decision from the page, then check that `page_events` has exactly one new key, that `history` is unchanged, and that the page says "verified";
  4. delete the test document.

  If step 1 shows only `b`, v4 would lose page events in the race, and DC1R-02 must be reopened.

Lara (QA)
