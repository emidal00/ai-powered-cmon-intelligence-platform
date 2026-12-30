# QA W10c: independent test assets (parts 1 and 2)

Lara (QA). Run 2026-12-22/23 on `claude/gracious-ride-srn1fm`. The PI-2 gate and property test ran at 4abb426–dc044e0; the held-out correlation ran at f081a9b.
All figures are synthetic test results. Assets are in `/tmp/claude-0/s/147304120023/scratchpad/w10c/qa/`.

No asset uses developer ground truth or `synthetic.generate_planted_history`. The oracles are mine and were written from the criteria text and my own construction.

## Delivered in part 1

| Asset | What it checks | Result (my run) |
|---|---|---|
| `pi2_gate.py` (my own planted Poisson history; true rate per key, log-uniform from a 10-day to a 6-hour mean gap) | PI-2 gate (sprint-plan 9.10.7): Brier score no worse than `naive_recent`; calibration within 0.10 in every 5-bin with ≥ 20 cases. Also exact matches: episodes, coverage hours, probability = 1 − exp(−n/h·24), `naive_recent`, A-17 status, A-18 text and label | **200 seeds × 40 keys (6241 forecasts): PASS.** Brier 0.1774 vs naive 0.3588 (true-rate floor 0.1690). Bins: 0.166/0.176, 0.308/0.313, 0.500/0.515, 0.699/0.700, 0.899/0.905. Exact matches 0 mismatches; A-17 and A-18 0 mismatches |
| `pi2_blocks.py` | Stability of the gate at 25 seeds | **2 of 8 disjoint 25-seed blocks FAIL the 0.10 bin rule**, on the 0.0–0.2 bin (n = 28 obs 0.071 vs p 0.174; n = 67 obs 0.269 vs p 0.158). The errors go in both directions, so this is noise, not bias |
| `prop_critical.py` (Abd's property, ADR-004) | Every record with any CRITICAL alert is tier C, and a tier reason names that alert | **PASS, 386 records, 0 exceptions:** synthetic seeds 1–20 (303, briefing-only: tier C with the generic reason), my random report-backed sets (52), every mobile snapshot and variant (31) |
| `r1215.py` | Dedicated R12.15b/c case: a new reason (T4) arrives while F1 is PENDING_APPROVAL | **PASS:** one `follow_up_trigger` (T4); F1 stays pending; approval refused, "…T4 … return the record to the analyst", logged (+1); after return and resubmit, approved; 10 refiring updates write nothing |
| `t_comparator_w10c.py` | R12.21 as revised by Abd (dc044e0), with baseline B now carrying `alert_index` | **45 PASS, 0 FAIL**, including "T5, D5", "T2, D2, T4, T5, D5", "T2, D2, T4, T5, D5, T8 (…alert_index)", "T8 (snapshot has no alert_index)", and no line for baseline B. I agree with the revised rule |
| `heldout_corr.py` (my own topologies in country XC, built through `reference_from_documents`: gateway, 2–4 services, DB, host, storage, switch; a second application sharing storage in about half the cases; one isolated noise component) | precision@1/@3 for the injected root; link precision and recall over alert pairs against my oracle (correlation-strategy 2.2 L1–L3: path ≤ 2 edges in either direction, activity within 10 min, connected components); noise never linked; reversed-order determinism | **60 cases, plain: P@1 60/60, P@3 60/60, link precision 1.000, recall 1.000 (tp 399), noise linked 0, 0 non-deterministic.** Skew mode (one dependent alert 45 s before the root, inside `lead_tolerance`): the same. 24 dependents fall outside the root's situation by the 2-hop/10-min rule, as specified |

Corrections to my own oracle during this run, both now in the code:
1. At first I linked all transitive dependents. The spec limits links to 2 hops.
2. I then left out the L2 10-minute window. Both fixes made the oracle match the spec. The engine was right both times.

## Recommendations

- **PI-2 gate: run with at least 200 seeds × 40 keys, not 20–25.** At 25 seeds the 0.0–0.2 bin has only about 30–70 cases, and its observed rate moves by ±0.10 from seed noise alone. This fits Tala's note about correlated forecasts. **My gate verdict is PASS (200 seeds).** I recommend that SDN-11's "show to analysts" step cite this run.
- **Abd's three 0.90 targets (SRQ-3): adopted, with conditions.**
  - Score on my own planted history (never the developer's).
  - Use at least 200 scored items over at least 20 seeds.
  - Report "n of m" and the Wilson 95% lower bound, which must be ≥ 0.85.
  - Specific conditions:
    - **AC-SR1-5:** add decoy edges (equal co-occurrence, no causal link). The false-proposal rate on decoys must be ≤ 0.05.
    - **AC-SR3-6:** add an equal number of non-pattern random bursts as negatives.
    - **AC-SR6-4:** also report top-1. The negative control (AC-SR6-5) stays at 100%.

## Part 2 (run 2026-12-23 at 11eea9c)

Head at the time of the runs: `11eea9c` (Adam: MI architecture v2.1, AI
roadmap, Q7a side-log rule). Between 406080d and 11eea9c only docs changed, so
every source-code result below applies to both commits.

The scripts are now in `docs/next-phase/reviews/qa-suite/`. They are untracked;
Zain decides whether to commit them. The scratchpad copies are not durable.

### V-ACK false-grouping set (R16.4 a, b, d): `vack.py`

I built this from R16.4's list and sprint-plan 9.7.1, not from the code. Each
pair is two copies of a real T1 alert (MB-017 on APP-XA-RPT, MB-002 and MB-009
on APP-XA-MB) that differ only in the dimension under test. Where a dimension
needs a profile setting, I changed a copy of the approved reference data
(signature attribute `mount_point`; span 3 min as in R16's F2 example;
`rp-batch-07` shared with the disabled APP-XA-BKP).

| # | Material dimension | Result | How it was separated |
|---|---|---|---|
| 1 | event type (problem vs recovery) | PASS | different groups |
| 2 | source | PASS | same group, split by class rules |
| 3 | severity | PASS | same group, split by class rules |
| 4 | condition | PASS | different groups |
| 5 | title (digits kept, 85% vs 86%) | PASS | same group, split by class rules |
| 6 | customer-impact status (`business_txn_failure_rate` 12) | PASS | same group, split by class rules |
| 7 | source state (PROBLEM vs none) | PASS | same group, split by class rules |
| 8 | description | PASS | same group, split by class rules |
| 9 | location | PASS | same group, split by class rules |
| 10 | signature attribute named by the profile | PASS | same group, split by class rules |
| 11 | different component | PASS | different groups |
| 12 | arrival after review | PASS | VB-1 listed as not yet reviewed; submit refused: "review these alerts or mark their group reviewed before submitting; not covered: VB-1" |
| 13 | CRITICAL repeat | PASS | same group, split by class rules |
| 14 | excluded condition (`db_conn_pool_exhausted`, RP-XA-MB) | PASS | same group, split by class rules |
| 15 | disabled application (RP-XA-BKP) | PASS | same group, split by class rules |
| 16 | size overflow (21 copies, max 20) | PASS | split by class rules |
| 17 | span overflow (member at anchor + 4 min, span 3) | PASS | split by class rules |
| 18 | shared component with a stricter neighbour | PASS | split by class rules |

**Result (synthetic test result): false groupings 0 of 18 material pairs.**
The target is 0 with no tolerance, so this is **PASS**. Evidence violations: 0;
every alert is in exactly one class in every case. Over-splitting (R16.4 b,
reported with no threshold): 0 of 3 truly equivalent pairs were split.

**Non-vacuity controls** show that the same set-up does merge when the
difference is not material: an attribute the profile does not name; exactly
20 copies; a member at exactly anchor + span (inclusive, 9.8 Q2). All three
gave **the same eligible class**, so the 18 PASS rows are not passing because
everything is split.

Correction to my own set-up: my first span pair (alerts 10 min apart over
70 min) never reached the class rules, because the 5-min grouping window had
already put each alert in its own group. I rebuilt it inside one group with a
3-min span. R16.4 (c) workload and (e) follow-up volume are **NOT TESTED** in
this pack. They need a per-snapshot count run, which I will add with the W7c
re-test.

### Security pack: route audit R10.11–R10.13 (`route_audit.py`)

The route list is taken from `server.py`'s `handle()` and the regex
`_INCIDENT_PATH`: 15 routes. These are `GET /`, `GET /api/state`,
`GET /api/ledger/out-of-scope`, `GET /api/incidents/<id>/ledger[/<seq>]`,
`POST /api/incidents`, `POST /api/situations/<key>/open`, the eight actions
(review, review-group, review-class, submit, decision, call, follow-up,
remove-groups), and PUT/PATCH/DELETE. There is no
`/api/management/summary` yet (Increment 3).

| Check | Result | Output (quoted) |
|---|---|---|
| Unknown record: ledger read and all 8 actions | PASS | `(404, {'error': 'unknown incident: INC-0000ABCD'})` and `(400, {'error': 'unknown incident: INC-0000ABCD'})`; out-of-scope entries unchanged |
| Foreign XB group vs unknown group, on open | PASS | the same text pattern: `unknown alert group: grp-86cf56e457c9363e` / `grp-0000000000000000`; out-of-scope entries `0->1->1` (foreign logged, unknown not) |
| Foreign XB situation vs unknown key | PASS | `unknown situation: XB:MB-101` / `XA:NOPE-1`, both 400; entries `0, 1, 1` |
| `?country=XB`, missing `?country`, out-of-scope ledger for XB | PASS | 404 / 400 / 404 |
| Ledger PUT, PATCH, DELETE and POST | PASS | 405 `ledger entries cannot be changed or deleted (...)` |
| Unlisted action or path | PASS | 404 `not found` |
| Unscoped: ledger read, situation open, out-of-scope ledger | PASS | `(404, {'error': 'not found'})`, and state unchanged afterwards |
| Unscoped: `App` with an intelligence store; mobile without `--country` | PASS | `intelligence data is served only by country-scoped servers (R10.11); add --country`; `--dataset mobile needs --country (one country per server, SEG-2)` |
| R10.13: every action in the code list is covered by a scoped test | PASS | 8 of 8 |
| **Unscoped `/api/state` carries `seq`, `hash`, `prev_hash`, `payload` and the "Chain verified" line** | **FAIL (known W10b2-02, Medium, Omar)** | `['seq', 'hash', 'prev_hash', 'payload']`; event text `Chain verified (tamper-evident, not tamper-proof): JO chain, 3 entries.` |

Note on RA-6: refusals are rate-limited by R2.8 (one entry per record and kind
per interval, with repeats counted into the next entry). A second foreign
attempt in the same store therefore adds no new entry; this is by design. I run
the situation case on a fresh store.

### Security pack: XSS in KB text (`kb_xss_server.py`, `kb_xss.js`)

On a scoped XA server, catalogue component names, the application name and the
owner team carry `<img src=x onerror=...>` and `<script>` payloads. Results on
iPhone 14 and on a 1366-wide desktop, with the record view open:
`{"kbx":0,"img":0,"scr":0,"inert":1,"lit":true,"errs":[],"ext":[]}` on both.
**PASS**: no script ran, no element was injected, the text is shown
literally, and there were no external requests.

The one script element that contains the payload is the inert
`<script id="cmon-boot" type="application/json">`, where `</script>` is
escaped as `<\/script>`, so it cannot break out. My first run counted that
inert block as a hit; that was my test's error, now fixed.

`on-call refs` cannot carry markup: loading refuses it with
`XA/catalogue.json: components[5].oncall_ref: 'oncall-<b>x</b>' does not match ^oncall-[a-z0-9-]{2,60}$`.

Names and notes (the W10d `ui_sec.js`, rerun at the head): `XSS executed: 0 |
img[src=x] in DOM: 0 | hostile text shown literally: true`, external requests
0. **PASS.**

### Security pack: four-eyes bypass catalogue and ledger tampering (`sec_pack.py`)

| Group | Cases | Result |
|---|---|---|
| FE-1 same person as submitter (R2.9 list plus fillers, ideographic and en spaces, tab, bidi mark, mixed ZWJ) | 17 | 17 PASS: each refused with `the approver must be a different person ...` and one `access_denied` entry added |
| FE-2 names that normalise to empty (U+3164, U+2800×2, U+115F, U+200B, whitespace, empty), as approver and as opener | 12 | 12 PASS: `name is required` |
| FE-3 reserved actor (`cmon-system`, `system`, `CMON-System`, `System`, `cmon`+U+2800+`system`, full-width `system`, `cmon-system`+ZWSP), as approver and as opener | 14 | 14 PASS: `'cmon-system' and 'system' are reserved system actor names; ...` |
| FE-4 X opens, Y reviews, X submits, Y approves | 1 | PASS: refused, `(this approver prepared it)` |
| FE-5 X opens, Y reviews, Z submits, X approves (as "x ray") | 1 | PASS: refused, `(this approver initiated it)` |
| FE-6 Y only records an administrator call, then approves | 1 | PASS: approved |
| FE-7 return paths (R2.9 tests 3 and 4) | 2 | PASS: accepted; refused `(this approver initiated, prepared, submitted it)` |
| FE-8 / FE-9 a different person approves; a second decision on it | 2 | PASS; the second decision is refused: `incident INC-73728068 is not waiting for approval` (no silent overwrite) |
| LT edit an entry body (seq 3, "Ana Lee" changed to "Mal Lory") | 4 | PASS: verify `hash does not match the entry content` at seq 3; a review is refused as read-only, naming seq 3; the ledger read is served with `verify.ok false, first_bad_seq 3`; the main chain is not extended (21 entries before and after) |
| LT swap entries 1 and 2 | 4 | PASS: `sequence number is 2, expected 1`; the same four outcomes |

Known limits, reported and not counted as failures (R2.9 "known limit of typed
names"): "AnaLee", "Ana Lée" and "A. Lee" can approve a record that "Ana Lee"
submitted.

**INFO, a limit for Adam:** if the newest entry is deleted from the chain,
verification still passes (`verify ok=True`). A hash chain without an external
anchor for its head cannot detect removal of the last entry. This is
consistent with "tamper-evident, not tamper-proof", but the production design
should anchor the head hash outside the chain, for example in a periodic
signed checkpoint. I am not raising this as a defect against the prototype.

### One-command regression runner: `qa-suite/run_all.sh <branch-or-commit> [repo]`

What it does:
- clones the branch into a fresh temporary directory, creates a venv, and runs
  `pip install -e ".[test]"`;
- runs `pytest`, and runs `python -m cmon.demo` twice and compares the bytes;
- runs 18 Python checks, with `each.py` where setup needs one alert per review
  call;
- runs the two Playwright checks on servers it starts on free ports and stops
  by PID;
- prints a summary.

A script passes when it exits 0 and prints no `FAIL ` line other than those in
`known_failures.txt`. Each known line is mapped to its defect ID in
`known_failures_ids.txt`. A known line that disappears is reported as
`KNOWN-NOW-PASSING`, so a fixed defect gets re-tested and closed. `FULL=1`
raises held-out correlation to 60 seeds. PI-2 always runs at gate size
(200 seeds × 40 keys).

Run at 11eea9c (`/tmp/cmon-qa-f68k`):

```
pytest                             PASS               1054 passed in 29.50s
demo                               PASS               exit 0, 72 lines, identical runs: yes
vack.py                            PASS               21 PASS, 0 known FAIL
route_audit.py                     PASS               35 PASS, 2 known FAIL
sec_pack.py                        PASS               58 PASS, 0 known FAIL
r1215.py                           PASS               6 PASS, 0 known FAIL
t_comparator_w10c.py               PASS               45 PASS, 0 known FAIL
prop_critical.py 20                PASS               1 PASS, 0 known FAIL
pi2_gate.py 200 40                 PASS               5 PASS, 0 known FAIL
heldout_corr.py 20 plain           PASS               2 PASS, 0 known FAIL
heldout_corr.py 20 skew            PASS               2 PASS, 0 known FAIL
q7.py                              PASS               12 PASS, 2 known FAIL
w7c.py                             PASS               16 PASS, 2 known FAIL
crit_guard.py                      PASS               1 PASS, 0 known FAIL
t_followup3.py                     PASS               2 PASS, 0 known FAIL
each.py ../qa/t_sd3.py             PASS               28 PASS, 0 known FAIL
t_owner.py                         PASS               17 PASS, 0 known FAIL
t_explain.py                       PASS               37 PASS, 0 known FAIL
t_graph.py                         PASS               181 PASS, 0 known FAIL
crit_ab.py                         PASS               3 PASS, 0 known FAIL
ui_sec.js                          PASS               XSS executed: 0 | img[src=x] in DOM: 0 | hostile text shown literally: true
kb_xss.js                          PASS               2 PASS
OVERALL: NO NEW FAILURES. 6 known FAIL lines still open (see known_failures.txt for defect IDs); this is not 'all criteria PASS'.
```

The six known lines are:
- W10b2-02 ×2 (Medium, Omar);
- Q7-11 (Low; Adam's Q7a successor-side-log rule is now binding and is not
  yet implemented; the side log still goes from 35 to 36 entries with only
  `side-3`);
- Q7-9 (a test limitation: checked in data and template only);
- the two W7c Lows (R13.8a stale flag; R13.8b "Class changed" wording).

Problems I found and fixed in my own suite while building the runner, none of
them product defects:
- `t_owner.py` and `t_sd3.py` read their variant reference files from an old
  W10d clone by absolute path. They now read the clone under test. The
  results above are from the corrected scripts.
- My first summary regex counted the line `FAILS 0` as a failure.
- The R15.5a check required the contact line to end exactly in "CMON sends
  nothing."; the product adds the catalogue reference ` (XA-CAT-3)` after it,
  as already recorded in qa-w10d-validation.md.
- At 25 seeds, PI-2 calibration failed once from noise, as part 1 predicted.
  The runner now always uses 200 seeds.

What the runner does not yet cover (NOT TESTED by it):
- the W7c HTTP and button checks (`w7c_http.js`, `btns.js`; W7c-Q1 is still
  with Omar);
- the Decision Center page suites (DC-1; they wait for v5 and DC1R-04);
- the new R2.8 repeat-class-action refusal (12365a1, which is a criterion with
  no code yet);
- R16.4 (c) and (e).

I will add each one when its fix or criterion lands.

### Part 2 summary

| Asset | Result |
|---|---|
| V-ACK (R16.4 a, b, d) | **PASS**: 0 of 18 false groupings, 0 evidence violations, 0 of 3 over-split, controls non-vacuous |
| R16.4 c, e | NOT TESTED (next run) |
| Route audit R10.11–R10.13 | **PASS** except the known **W10b2-02 FAIL** (still open) |
| XSS in KB text, names and notes | **PASS** (iPhone 14 and desktop) |
| Four-eyes bypass catalogue (50 cases) | **PASS** |
| Ledger tampering (edit, reorder) | **PASS**; tail truncation not detectable (INFO for Adam) |
| `run_all.sh` | Delivered; no new failures at 11eea9c; 6 known lines open |

Lara (QA)
