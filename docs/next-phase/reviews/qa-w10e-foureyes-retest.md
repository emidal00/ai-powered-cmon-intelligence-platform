# QA re-test: W10b3-01 and W10b2-04 at branch head

Lara (QA). Run on 2026-12-22 on a clean clone of `claude/gracious-ride-srn1fm` at **da41389**, which contains ef1e2d0.
Scripts and outputs are in `/tmp/claude-0/s/147304120023/scratchpad/w10e/t/`.

## Baseline

- `pip install -e ".[test]"`: OK.
- `pytest -q`: **1002 passed in 23.70s**.
- `python -m cmon.demo`: rc=0.

## Verdict: both fixed (PASS)

| # | Criterion | Expected | Actual | Result |
|---|---|---|---|---|
| W10b3-01 | Self-approval with a blank-rendering separator (U+2800, U+3164, U+FFA0, U+1160, U+115F, doubled, with ZWJ, U+2000, U+205F, U+3000, U+1680, upper case, padded, trailing filler, fullwidth, double space, tab) | Refused on real PENDING_APPROVAL records | `person_key` gives `'ana lee'` for every one. Over HTTP each was refused on a fresh pending record: synthetic server 23 PASS, mobile XA tier C XA:MB-001 4 of 4 refused, and "Bo Chen" then approves (200 approved). The message reads "the approver must be a different person from everyone who initiated, prepared or submitted this record (this approver initiated, prepared, submitted it)" | **PASS** |
| W10b3-01 export | Same in the browser copy (`--export`, XA T1, tier C) | Refused | 11 of 11 look-alike names refused; 53 PASS, 0 FAIL; no page errors | **PASS** |
| W10b2-01 regression | Names with no visible character refused at every action | Refused | store_blank.py: 74 PASS, 0 FAIL. http_blank.py: all blank-name refusals PASS | PASS |
| W10b2-04a | Opening a record on a broken chain | Refused, one logged entry | "REFUSED: cannot open a new record: the XA chain failed verification at seq 4 (entry is not valid JSON); state changes are refused (tamper-evident check) \| chain + 1" (was ACCEPTED, +7) | **PASS** |
| W10b2-04b | Self-approval on a broken chain names both reasons | Both reasons | "…(this approver initiated, prepared, submitted it); also, incident INC-0F994069 is read-only: the XA chain failed verification at seq 2…", payload `"reasons":["four_eyes","broken_chain"]` | **PASS** |

## Notes

- **Zero-width characters are deleted, not treated as separators.** Self-approval by "Ana\u200bLee", "Ana\u00adLee" or "Ana\u180eLee" is **accepted**: key `analee`, 200 approved. These names display as "AnaLee". That is exactly what typing the different name "AnaLee" gives, and R2.9 treats "AnaLee" as a different person (`same_person('Ana Lee','AnaLee') = False`). This follows my own W10b3 suggestion (keep deleting zero-width format characters), so it is **not a defect** under the current criteria. It is the TD-2 limit (typed, unauthenticated names).
  - For requirements-analyst (Abd): if R2.9 should treat "AnaLee" and "Ana Lee" as the same person, that is a criteria change, not a bug.
- **Distinct names stay distinct:** "Anna Lee", "Ana Le", "Wei Li"/"Li Wei", and Cyrillic "Аna Lee" are all different from "Ana Lee".
- **lows.py 04b FAIL is my test setup, not the product.** Breaking the last entry also breaks the submitted state. b04.py covers the case correctly.
- **The old http_blank.py self-approval PASSes were hollow at this head.** Tier C now needs one alert per review call, so the submit failed and the refusals were "not waiting for approval". I replaced them with fe_retest.py, which reaches a real PENDING_APPROVAL record first. Lesson for my regression suite: assert the setup state before scoring a refusal.
- **Not tested:** byte-level parity of `personKey` (browser) with `person_key` (Python) for zero-width inputs. Behaviour matched on every look-alike name I tried.

Lara (QA)
