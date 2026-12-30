# W10b3 re-test: W10b2-01 (four-eyes, blank-key names) and the W10b2 Lows

Lara (QA), 2026-12-22. "Show me the output, not the claim."

Branch head tested: `2744946` on `claude/gracious-ride-srn1fm`. It contains Omar's `a733e7b` (W10b2-01) and `8029984` (W10b2-03/04/05/07).
Setup: a clean clone into a new venv; `pip install -e ".[test]"`.
My scripts and raw output are outside the repo, in `/tmp/claude-0/s/147304120023/scratchpad/w10b3/t/`:
- `store_blank.py`: store level; 72 PASS, 2 FAIL.
- `http_blank.py`: HTTP; 51 PASS, 2 FAIL.
- `export_blank.js`: browser copy; 43 PASS, 1 FAIL.
- `lows.py` and `b04.py`: the Lows; 10 PASS, 2 FAIL.
Each script has a matching `.out` file.

## Verdict

**NOT DONE.**
- **W10b2-01, as reported, is fixed.** A name whose comparison key is empty is refused at every action, on the server and in the export, and the refusal is logged.
- **New High defect, same class (W10b3-01).** If an invisible blank character stands in place of the space, as in "Ana⠀Lee", the name gets a comparison key that differs from "Ana Lee". The record's own submitter can therefore approve it. I confirmed this over HTTP on a tier C record and a tier A record, on the unscoped shift server, and in the browser copy.
- **W10b2-04 is only half fixed.** Opening a record on a broken chain is still accepted (R2.10). The refusal entry names only the four-eyes reason (R2.8 W6e).
- W10b2-03, -05 and -07 PASS. There are no regressions: 882 passed, and the demo output is byte-identical to the W10b2 run.

## Commands and actual output

```
$ pytest -q        -> 882 passed in 20.98s
$ python -m cmon.demo   -> rc=0; output identical to the W10b2 run (diff -q: IDENTICAL)
```

## Results

| # | Criterion | Expected | Actual | Result |
|---|---|---|---|---|
| 1 | W10b2-01, store, every human action | A name with an empty key is refused as "name is required" for open (situation and legacy), review, review-group, record call, remove groups, submit, approve, return, follow-up complete | 21 names, including `\u3164`, `\u2800\u2800`, `\u115f`, `\U000e0100`, `\u1160`, `\uffa0`, `\u034f`, `\ufe0f`, `\u17b4`, `" \u3164 "`, `"\u200b\u3164"`, `"\u3164\u00a0\u2800"`, tags, ZWJ/ZWNJ alone, `\u00ad`, `\U0001d173`: all refused. 13 of them get the new reason "analyst name is required: the name typed has no visible characters, so it cannot be compared (R2.9)" and are logged (`access_denied`, 9 of 9 refusals). The other 8 are already emptied by `clean_name` and get the older "analyst name is required", which is not logged (unchanged behaviour). The chain verifies, and the real-name flow still reaches approved | PASS |
| 2 | W10b2-01, HTTP, every route | Same, with 400 responses | Scoped `--country XA` T1 server, 14 names × open (2 routes), review, review-group, call, remove-groups, submit, approve, return, follow-up: all 400 "name is required". The record is unchanged. Shift server (unscoped): open and approve by `\u3164`, `\u2800\u2800`, `\U000e0100` are refused | PASS |
| 3 | W10b2-01, browser copy (`--export`) | Same rule | 14 names × open, both open routes, review, reviewGroup, recordCall, removeGroups, submit, approve, return: all refused "name is required". No page errors. (To reach the engine I added one line, `window.__api = api`, to a test copy of the exported file; the product is unchanged) | PASS |
| 4 | Self-approval with invisible padding | Refused | `"Ana Lee\u3164"`, `"\u3164Ana Lee"`, `"ana lee\u2800"`, `"Ana Lee\ufe0f"`, full-width, NBSP, `"Ana Lee\u200b"`, `"ANA  LEE\U000e0100"`: all refused (store, HTTP, export) | PASS |
| 5 | Self-approval with a blank-rendering character instead of the space | Refused | `"Ana\u2800Lee"`, `"Ana\uffa0Lee"`, `"Ana\u1160Lee"`, `"Ana\u3164Lee"`, `"Ana\u115fLee"` all have key `analee` ≠ `ana lee` and are **accepted**. See W10b3-01 | **FAIL** (W10b3-01, High) |
| 6 | Python/browser parity of R2.9 examples | Same result | My W10b2 name-equivalence script (`w10b2/names.py`, ~45 cases) re-run on this head: `python/browser mismatches: 0` | PASS |
| 7 | W10b2-03 | A foreign open on a scoped server: one entry under `"open-attempt"` with `situation_key` and the group IDs | Foreign situation open: 1 XB entry `record_id=open-attempt`, `situation_key "XB:MB-101"`, `group_ids ["grp-4249…"]`. `POST /api/incidents` with 2 XB groups: **1** entry naming both groups. A mixed XA+XB open is refused. The response is the same as for an unknown ID | PASS |
| 8 | W10b2-04 (R2.10, R2.8 W6e) | With the XA chain broken: opening refused (names the seq, no `opened` entry). A same-person approval is named as both four-eyes and broken-chain | **Open on a broken chain: ACCEPTED, +7 entries** (`system_recommended, tier_assigned, opened, correlation_accepted …` for INC-8A7D644C), while `verify` says `ok: False, first_bad_seq: 4`. Self-approval on a broken chain is now refused as four-eyes and logged (fixed part), but the entry's reason names only "the approver must be a different person …", with no broken-chain reason | **FAIL** (W10b2-04 still open) |
| 9 | W10b2-05 | Export without `--country`: one-line message, no traceback | shift: rc=1 "--export of the shift dataset needs --country (exports are country-scoped, R10.3)". demo and synthetic: same pattern. mobile: "--dataset mobile needs --country (one country per server, SEG-2)". No traceback | PASS |
| 10 | W10b2-07 | No repeated status in the customer-impact line | Every record from every T1/T2 situation (both countries): 0 lines matching `UNKNOWN - (Customer impact )?UNKNOWN`. For example "Customer impact: UNKNOWN - no customer-impact field configured for Card Services (synthetic)." | PASS |
| 11 | W10b2-02 (Medium, not in this batch) | Unscoped `/api/state` events carry no `seq/hash/prev_hash/payload` (R10.11) | Still `['action','actor','actor_role','at','country','detail','hash','incident_id','payload','prev_hash','seq']` | OPEN (not part of this fix) |
| 12 | Regressions | Suite and demo unchanged | 882 passed. Demo byte-identical. The R2.9 equivalence examples are unchanged (row 6) | PASS |

Counts: 12 rows: 9 PASS, 2 FAIL, 1 OPEN (out of scope for this batch).

## Defects (for cmon-builder: Omar)

### W10b3-01: four-eyes bypass with a blank-rendering character in place of the space (HIGH, new; same class as W10b2-01)

`person_key` deletes Default_Ignorable characters and U+2800 instead of treating them as a space, so "Ana⠀Lee" has the key `analee` while "Ana Lee" has `ana lee`. Some of these characters render as a visible blank in Chromium (measured widths at 16px system-ui: "Ana Lee" 62 px; with U+FFA0 65 px, U+2800 69 px, U+1160 73 px). Others, U+3164 and U+115F, render with zero width (57 px, the same as "AnaLee"). The approval line then reads "Approved by Ana⠀Lee", which looks like the submitter's name.

Repro (scoped server):
```
python -m cmon.web --dataset mobile --snapshot T1 --country XA --port 18931
POST /api/situations/XA%3AMB-017/open {"accepted_group_ids":[…],"analyst":"Ana Lee"}   -> 201 INC-0F994069 (tier A)
POST /api/incidents/INC-0F994069/review-group … "analyst":"Ana Lee"                  -> 200
POST /api/incidents/INC-0F994069/submit {"analyst":"Ana Lee","recommendation":"monitor"} -> 200
POST /api/incidents/INC-0F994069/decision {"approver":"Ana\u2800Lee","approve":true,"comment":"ok"} -> 200 approved
briefing: "Opened by Ana Lee at …" / "Approved by Ana⠀Lee: ok"
```
The same works on a tier C record (XA:MB-001, 10 groups) with `"Ana\u3164Lee"`, on the unscoped shift server (JO), and in the browser copy (`approve` → `ACCEPTED approved`).
Store level: `same_person("Ana Lee", v)` is False for `Ana\u3164Lee`, `Ana\u115fLee`, `Ana\uffa0Lee`, `Ana\u2800Lee`, `Ana\u1160Lee`, `Ana\u2800\u2800Lee`.

Suggested fix: in both `person_key` and `personKey`, replace the blank-rendering fillers (U+3164, U+115F, U+1160, U+FFA0, U+2800, and similar characters) with a space before collapsing whitespace, rather than deleting them. Keep deleting the zero-width format characters. Add these names to the tests. "AnaLee" (no separator) remains a different person, which is the documented known limit.

For requirements-analyst (Abd): R2.9 lists "Ana" + NBSP + "Lee" as the same person, but says nothing about invisible blanks used as the separator. Please add "Ana" + U+2800 + "Lee" and "Ana" + U+3164 + "Lee" to the same-person examples.

### W10b2-04 (still open, LOW): opening on a broken chain, and the combined reason

Repro (`t/lows.py` section 04, `t/b04.py`): mobile T1, store with a shared Ledger. Open XA:MB-017 as Ana Lee, then make XA chain entry index 3 unreadable (`verify` → `ok False, first_bad_seq 4`).
1. `open_from_situation("XA:MB-018", …, "Bo Chen")`: **ACCEPTED**, adding 7 entries including `opened`. Review on the existing record is correctly refused ("read-only: the XA chain failed verification at seq 4 …").
   - R2.10 (W6e) requires the open to be refused, naming the seq, with no `opened` entry.
2. With A pending and the chain broken, `decide(A, "Ana Lee", True)` is refused and logged with reason "the approver must be a different person …". The broken-chain reason is not named.
   - R2.8 (W6e, "One refusal, every reason") requires the entry to name both reasons.

The commit message for `8029984` describes only the four-eyes ordering. The open-refusal half (A-11) was not implemented. I did not test this in the browser copy.

## Inputs the builders' tests do not cover (what happened)

- **A blank-rendering separator inside a real name** (`Ana\u2800Lee` and others): accepted as a different person. This is W10b3-01.
- **Mixed names**: blank characters plus NBSP, ZWSP plus filler, ZWJ between fillers. All refused as having no visible characters. PASS.
- **A roles map with a blank key** (`{"\u3164": ["XA"]}`): construction is accepted and the key becomes `""`. Blank names are refused before the role lookup, so I found no impact. Observation only.
- **Mixed XA+XB group IDs in one open**: refused with the same "unknown alert group" message as an unknown ID. PASS.

## Not tested

- W10b2-04 in the browser copy (it needs chain corruption inside the page).
- Typing the names through the UI fields. The browser checks call the page's own engine (`api`), which is what the UI buttons call.
- Real iOS Safari rendering of these characters. The widths above are from Chromium.

Lara (QA)
