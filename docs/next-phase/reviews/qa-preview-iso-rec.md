# QA: preview scenario isolation and header reconciliation (Owner observations, 2026-12-23)

Lara (QA). Code at `b9ca4b3` (`src/cmon/web/index.html`). Previews from `scratchpad/preview/`. iPhone 14 profile, Chromium.

**Handed to:**
- Omar: the fix.
- Nour: the tests. Adopt `qa-suite/test_preview_isolation_reconciliation.py` into `tests/`, and `qa-suite/preview_iso_rec.js` into e2e.

## 1. Scenario isolation: CONFIRMED, severity Medium

**Cause.** The preview ledger key is `'cmon-preview-ledger-' + incidentId(sorted group IDs)` (index.html `LocalEngine`, line 502). A variant changes alert attributes, not group membership. So T1 base and V-IMPACT-HI have **identical group IDs**:

- group-ID hash `250b0ce1ccad` in both;
- the same key, `cmon-preview-ledger-6FDF706D`.

The export boot also carries no snapshot or variant (keys: `country`, `dataset`, `mode`, `situations`, `state`), so the page cannot tell the two scenarios apart.

Two more stores are shared per origin:
- `cmon-drafts` is keyed by incident ID, and incident IDs also collide;
- `cmon-prefs` is shared across all previews.

**Reproduced (Playwright, one origin).** Open a record in T1, then load V-IMPACT-HI:

> FAIL ISO-1 … {"inc":"INC-917D19ED","ledger_keys":["cmon-preview-ledger-6FDF706D"]}

The record and its history appear in the other scenario. T2 (different groups) is not affected: ISO-2 PASS.

**Why Medium.**
- Cross-scenario evidence and decision history: a record decided against one scenario shows under another, which has different customer-impact evidence.
- Previews only, same country, no data loss.
- The live server keeps its ledger server-side, so only drafts and prefs are origin-shared there. That matters only if two servers run on the same host and port one after the other.

**Fix direction (Omar):**
1. Add `snapshot` and `variant` (and `seed`/`incidents` for synthetic) to the boot.
2. Make the ledger, drafts and prefs keys include dataset, country, snapshot, variant and a hash of the scenario's alert content.
3. Clear or ignore a stored ledger whose `opened` entries reference groups not in this scenario. The index already does this for groups that are absent, but here the groups are present.

**Tests (FAIL today):**
- pytest `test_iso_boot_identifies_the_scenario`;
- pytest `test_iso_different_scenarios_have_different_storage_scope`;
- e2e `ISO-1`.

## 2. Header reconciliation: the numbers are consistent, but the header misleads. Severity Medium (UX/explainability)

**Expected versus actual.** "From data" means the problem/recovery split and the recommendations taken from the export boot or the server's `/api/state`.

| Preview / server | Header total | Legend (call + monitor + no action) | From data | Reconciles? | Header explains it? |
|---|---|---|---|---|---|
| mobile-xa-t1 | 13 alert groups | 1 + 10 + 1 = 12 | 12 problem + 1 recovery | Yes | **No** |
| mobile-xa-V-IMPACT-HI | 13 | 1 + 10 + 1 = 12 | 12 + 1 | Yes | **No** |
| mobile-xa-t2 | 20 | 1 + 11 + 1 = 13 | 13 problem + 7 recovery | Yes | **No** |
| shift-jo | 3 | 2 + 1 + 0 = 3 | 3 problem, 0 recovery | Yes | n/a (no recovery groups) |
| live server, XA T2 (`/api/state`) | 20 | 1 + 11 + 1 | problem: call 1, monitor 11, no_action 1; recovery: no_action 7 | Yes | **No** |

**The rule.** Total groups = problem groups + recovery groups. The recommendation legend counts **problem groups only**, because recovery groups are excluded from recommendation counts (R1.18). In the data every recovery group carries `no_action`, but the legend correctly leaves them out. The header shows the total and the problem-only legend side by side and never names "recovery groups". So the Owner's 13 ≠ 12 and 20 ≠ 13 are presentation, not arithmetic.

**Fix direction (Omar or Tala):** the header reads "20 alert groups: 13 problem groups (1 call, 11 monitor, 1 no action) and 7 recovery groups". Alternatively, label the legend "problem groups".

**Tests:**
- pytest `test_rec_counts_reconcile`, 3 scenarios: PASS today. The data reconciles; this guards it.
- e2e `REC-1`: FAILS today: `{"total":20,"call":1,"mon":11,"na":1,"rec":7,"named":false}`.

**Note.** My first pytest version grepped the export HTML for "recovery group" and passed hollowly, because the words occur in the page code. I removed it; the rendered-header check is the e2e test.

Lara (QA)
