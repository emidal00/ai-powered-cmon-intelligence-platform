# W10b part 1: independent re-test of Omar's W7a-fix2 and W7a-fix3

Lara (QA). Run on 2026-12-22. "Show me the output, not the claim."

**Head tested:** a fresh clone of `claude/gracious-ride-srn1fm` at **f7b6991**.
This includes Omar's W7a-fix2 (ceb232f..211681a) and W7a-fix3 (0e37fce, 99ee9d3,
dad04cb, 4b2d5d0), both merged at fc41bae. The commits after that (35cd901 board,
f7b6991 Abd's W6d) are documentation only.

**How I ran it:**
- New venv (`python3 -m venv`, `pip install -e ".[test]"`, Python 3.13.18).
- Playwright at the iPhone 14 device profile, with no tracing started.
- Every server ran on its own port and was stopped by its own PID: 15 started,
  15 stopped, and none were left running.
- Scratch scripts and outputs are in `/tmp/claude-0/s/147304120023/scratchpad/w10b2/`.

**Not in scope, and not tested:**
- Abd's W6d criteria (R10.12–R10.15, R12.23, R13–R16) and the features for
  SD-2/3/5/7, W7b, W7c, W8c and W8d, which are not built yet.
- W10-04, W10-05 and W10-08 (Tala), and W10-06 and W10-07 (now R1.21 and R3.15 (5)).

I note the sponsor decisions SD-1 to SD-9 (`docs/next-phase/sponsor-decisions.md`).

## 1. Verdict

**NOT DONE.**
- W10-01, W10-02 and W10-03 are fixed, and every other EXPECTED-OPEN item now
  passes except the ones listed below.
- The W7a-fix2 name rule (c6bcb2c) introduces a **High regression: the four-eyes
  rule can be bypassed**. A name made only of default-ignorable characters
  (for example U+3164) is accepted as a name. Its comparison key is empty, so the
  same typed name can open, submit and approve one record. On 5cacdae the same
  sequence was refused.

Counts (30 rows in section 3):
- **PASS 26, FAIL 4, NOT TESTED 0.**
- Omar's six design choices: PASS 3, FAIL 1, AMBIGUOUS 2 (section 4).
- Defects: High 1, Medium 1, Low 5. Questions for Abd: 6.

## 2. Commands run and headline output

```
venv/bin/python -m pytest -q                      -> 696 passed in 22.40s
venv/bin/python -m cmon.demo                      -> "CMON demo: 5 alerts -> 3 groups" ... "Counts: [3, 1, 1]"
                                                     diff against PR #1 (8d703bc) demo output: IDENTICAL
mobile_demo T1/T2 x XA/XB x base+10 variants, text and --json (88 runs) -> fails=0
  44 text outputs: byte-identical to my W10 runs (checked value by value against the oracle)
  44 JSON outputs: the only differences are 520 ADDED keys
     situations[].snapshot.{alert_ids, conflict_signals, customer_impact, episode_states} (Tala's W8-fix3/fix4)
node tests/e2e/situation_flow.js  (T1 XA V-IMPACT-HI server, OBSERVED) -> PASS
node tests/e2e/situation_flow.js  (T1 XA base server, UNKNOWN)         -> PASS
node tests/e2e/situation_flow.js  (export --country XA, V-IMPACT-HI)   -> PASS
node tests/e2e/analyst_flow.js    (unscoped shift server)              -> PASS
node tests/e2e/analyst_flow.js    (export --dataset shift --country JO)-> PASS
```

## 3. Criteria table

| # | Criterion | Expected | Actual (my run) | Result |
|---|---|---|---|---|
| 1 | W10-01 open route, encoded colon | `XA%3AMB-017` opens | HTTP: `XA%3AMB-017` 201, `XA%3aMB-018` 201, raw `XA:MB-019` 201. Hostile input: `%253A`, `%2F..%2F`, `%00`, `%ZZ`, 81-character key, `%E2%80%AE` prefix all give `404 {"error": "not found"}`. Browser (iPhone 14): all four "Open decision record" buttons give `POST /api/situations/XA%3AMB-0xx/open 201` and land on `#inc-…`. A second click gives toast "group … is already in incident INC-B3D3F226" | PASS |
| 2 | W10-02 / R9.9 / R3.15 (11) record customer impact | V-IMPACT-HI OBSERVED MB-014 = 12; otherwise UNKNOWN with the assessment's basis | HI: `Customer impact: OBSERVED - Customer-impact evidence present for Mobile Banking (synthetic): business_txn_failure_rate = 12 on MB-014 (threshold > 5).` Base: `UNKNOWN - Customer impact UNKNOWN: no business_txn_failure_rate field on any problem alert in this situation.` LO: `UNKNOWN - No impact observed in business_txn_failure_rate (MB-014: 0.5, threshold > 5) …`. All 6 T2 XA/XB situations show UNKNOWN with their own basis. Server, briefing and export agree. The old fixed line is gone | PASS (see A-8) |
| 3 | W10-03 / R3.17 / O-5 `review_needed` | one entry per update listing all new IDs; stays PENDING; approve refused, named and logged; return, review, resubmit, approve | QA-1 and QA-2 in one update: new entries `system_recommended, tier_assigned, review_needed, lifecycle_changed ×2`; `review_needed {"alert_ids": ["QA-1", "QA-2"], "reason": "new alert(s) QA-1, QA-2"}`; status `pending_approval`; approve refused "new alert(s) since submission not reviewed: QA-1, QA-2; return the record to the analyst", ledger +1 `access_denied`; call accepted while blocked; return → resubmit refused until QA-1/2 reviewed → approve accepted | PASS |
| 4 | D6 unreadable or altered later entry | state changes refused, naming the seq | Record B's `tier_assigned` made unreadable: A review, A submit and B group review all REFUSED "… read-only: the XA chain failed verification at seq 22 (entry is not valid JSON) …". Call ACCEPTED and marked "recorded on a broken chain (first bad seq 22)". XB record unaffected. A valid-JSON alteration (hash mismatch, seq 3) refuses approve. After the entry is restored, actions work again. Preview (browser engine) shows "Read-only: the XA chain failed verification at seq 2 …" | PASS (W10b2-04) |
| 5 | D3b invisible non-Cf characters | same person | U+3164, U+2800, U+034F, U+115F, U+1160, U+FFA0, U+FE0F, U+E0100, U+E0041, U+17B4, U+180B, U+1BCA1, U+1D173 after "Ana Lee": `same_person=True`. Cyrillic and Greek look-alikes, "Ana Lée" and "A. Lee": False (known limit, kept visible). Python and the browser give the same result for all 39 strings (0 mismatches) | PASS (residual note in section 6) |
| 6 | R2.9 / CLAUDE.md four-eyes | approver ≠ opener or submitter | A name made only of U+3164 (also U+2800×2, U+115F, U+E0100) opens, submits **and approves** the same record, over HTTP and at store level: `approve by the same U+3164 name: 200 approved`; briefing `Opened by ㅤ` / `Approved by ㅤ: ok`. On 5cacdae: refused "the approver must be a different person …" | **FAIL** (W10b2-01, High, regression) |
| 7 | R10.10 banner | exact text on every unscoped view; absent when scoped and in exports | shift, demo, synthetic unscoped: groups, group detail, incidents, incident detail and approvals all `banner=true visible=true`, placed above `<main>`. shift `--country JO`, mobile T2 XA, export JO and export XA: `banner=false` on every view | PASS |
| 8 | R10.11 no intelligence data unscoped | situation and ledger routes 4xx, no IDs, no entry; page shows no Situations view, intelligence report or **ledger view** | Routes: GET/POST situations, ledger GET/POST/PUT and `/api/report` all 404 with no IDs; ledger entries before/after 3/3, 0/0, 0/0. Mobile without `--country` refused. Situations section hidden. **However**: unscoped `/api/state` returns `incidents[].events` carrying `seq, hash, prev_hash, payload`, and the incident page shows "Decision history" with "Chain verified (tamper-evident): JO chain, 3 entries." | **FAIL** (W10b2-02, Medium; A-7) |
| 9 | R10.3 (amended) a | 400 without `?country=`, no entry | `400 {"error": "add ?country=<code>; this server holds one country's data"}` | PASS |
| 10 | R10.3 b | other country 404 = no-data country; logged as `"state"` in the target chain; no-data code not logged | `?country=XB` and `?country=XZ` both `404 {"error": "not found"}`. XB chain: `1 state access_denied unauthenticated request … "repeats_not_logged": 0`. 3 more attempts add none (rate-limited). XZ chain 0 entries, XA chain 0 (observed at App level; was NOT TESTABLE in W10) | PASS |
| 11 | R10.3 c | foreign = unknown, per route | GET ledger unknown: 404 "unknown incident: INC-00000000"; POST review unknown: 400; foreign situation key: 400 "unknown situation: XB:MB-101", the same as `XA:MB-999` | PASS |
| 12 | R10.3 d exports | need `--country`; one country only | shift, demo and synthetic without `--country`: rc=1, "needs --country (exports are country-scoped, R10.3)". JO export: groups `{'JO': 3}`; XA export: `{'XA': 13}`, 0 "XB" literals, 0 external URLs | PASS (W10b2-05 Low) |
| 13 | R2.8 b / O-6 `open-attempt` | refused open logged under pseudo-record `"open-attempt"` with `situation_key` and group IDs; one entry per refusal | **Store path (roles):** `record_id=open-attempt access_denied {"actor_scope": ["XB"], "attempted": "open", "group_ids": [...], "situation_key": …}`; 5 more attempts add 0 and the next entry carries `repeats_not_logged = 5`; the later real record begins `system_recommended, tier_assigned, opened`. **Server path (another country's IDs):** `POST /api/situations/XB%3AMB-101/open` logs `record_id=XB:MB-101`; `POST /api/incidents` with 2 XB groups logs **2** entries, `record_id=grp-4249…` and `record_id=grp-5148…`, with neither `situation_key` nor `group_ids` in the payload | **FAIL** (W10b2-03, Low) |
| 14 | R2.4 c / O-2 recompute before submit and approve | no change: +1 `submitted` pointing to the last `system_recommended`; change: `system_recommended` written first | No change: `['submitted']`, seq 3 = last seq 3, hash equal. Assessment changed underneath (white-box): submit `['system_recommended', 'submitted']` → 22 = 22; approve `['system_recommended', 'approved']` → 24 = 24 | PASS |
| 15 | R2.7 / O-4 briefing-only `tier_assigned` at open | one tier C entry, reason as stated | JO record: `tier_assigned {"reason": "briefing-only dataset; no tier computed", "tier": "C", …}` at seq 2 | PASS |
| 16 | O-3 "k of n" | line on the record | "10 of 10 …" (T1), "17 of 17 …" (T2), "1 of 1 …" (batch, lab, bk) | PASS |
| 17 | O-10 blocker dates | time only on the `as_of` date; full ISO otherwise; UTC | T2 shifted +14 h 30 min (`as_of` 2026-03-11 00:15): "… since 2026-03-10T23:52:30Z", "stor-mon not reporting since 2026-03-10T23:51:00Z" (V-SILENT); unshifted "since 09:22:30 UTC" | PASS (W10b2-06 is a separate line, Tala) |
| 18 | L1 ZWNJ/ZWJ kept inside a word for display | kept inside a word; removed at the edges; ignored by four-eyes | `An\u200da Lee` displays with ZWJ, `same_person=True`; ZWJ at the start or before a space is removed | PASS |
| 19 | L2 four-eyes refusals rate-limited, against R2.8 (a) | R2.8 test: each (a) refusal adds exactly 1 (only (b), (c), (e) are rate-limited) | 6 same-person approve attempts: deltas `[1, 0, 0, 0, 0, 0]`; after the interval `repeats_not_logged = 5` | **FAIL against R2.8 text** (criterion conflict; A-6. I raised L2, so this goes to Abd, not back to Omar) |
| 20 | L3 Cf escaped in briefings, except ZWNJ/ZWJ | escaped | `\u2061`, `\u2062`, `\u2063`, `\ue0041`, `\u1d173` escaped; ZWJ/ZWNJ not escaped; U+2028 → ⏎ | PASS |
| 21 | Full pytest | green | 696 passed | PASS |
| 22 | `cmon.demo` vs PR #1 | byte-identical | IDENTICAL; Counts [3, 1, 1] | PASS |
| 23 | mobile_demo matrix vs oracle | 88 runs rc 0, values = oracle | text identical to W10 (oracle-matched); JSON additions only | PASS |
| 24 | e2e analyst_flow, server | PASS | PASS, errors [] | PASS |
| 25 | e2e analyst_flow, export | PASS | PASS, errors [] | PASS |
| 26 | e2e situation_flow, server (HI and base) | PASS | PASS ×2 | PASS |
| 27 | e2e situation_flow, export | PASS | PASS | PASS |
| 28 | Country separation | XB never changes XA; chains separate | XA byte-identical after adding 2 XB alerts (one reusing an XA resource ID and title); no XA group holds an XB alert; XB records stay actionable while the XA chain is broken | PASS |
| 29 | No network | 0 attempts | IPv4/IPv6 sockets, `create_connection` and DNS blocked: 44 JSON byte-identical, demo identical, store scripts and export OK, 0 attempts logged; no network imports outside `web/` | PASS |
| 30 | Determinism | shuffles identical | T1/T2 × base, V-IMPACT-HI, V-NET × 10 shuffles: 0 differ | PASS |

## 4. Omar's design choices, judged against the criteria

| Choice | Result | Basis |
|---|---|---|
| A broken chain locks the whole country | **PASS** | Meets D6 and is stricter than required. After one bad entry, nothing later in that country chain can be trusted. Two side effects are W10b2-04: a new record can still be opened on the broken chain (+7 entries), and a self-approval attempt on a broken chain is not logged as a four-eyes refusal. The recovery procedure is A-11 |
| Decision history stays on unscoped pages | **FAIL** (R10.11) | R10.11 says no "ledger read" and no "ledger view" on an unscoped server. The route is closed, but `/api/state` serves the same entries (seq, hash, prev_hash, payload), and the page shows the chain line. The README discloses it. Either remove the ledger fields and chain line from unscoped state (a PR #1-style trail) or have Abd amend R10.11 (A-7) |
| Exports can no longer be multi-country | **PASS** | R10.3 d requires this. The refusal message is a traceback (W10b2-05) |
| ZWNJ and ZWJ kept for display | **PASS** | Four-eyes ignores them (R2.9), they are removed at name edges, and Python and the browser agree |
| Multi-situation customer-impact rule (OBSERVED if any situation observed, else the joined bases) | **AMBIGUOUS** (A-8) | It agrees with R9.9 at situation level. However, a record that **excludes** MB-014's group (alerts MB-009, MB-010, MB-012, MB-016) still says "OBSERVED … on MB-014", citing an alert that is not in the record. A mixed record (MB-014 group + batch) shows only the OBSERVED basis and drops the batch "not configured" basis |
| `review_needed` for a tier raise only | **AMBIGUOUS, Medium risk** (A-9) | Realistic repro: tier A record, group-reviewed and submitted; QA-9 (CRITICAL) joins the **situation** in a new group, not in the record → `tier_assigned previous_tier A`, `review_needed {"alert_ids": [], "reason": "tier raised from A to C"}`; review gaps `(['MB-017'], [])`; then **approve ACCEPTED**. The ledger says a review is needed, yet approval goes through with a tier C record covered only by a group review. R3.8/R3.17 cover only a new alert that joins a record's group |

## 5. Defects

### W10b2-01: four-eyes bypass with a name made only of ignorable characters (HIGH, Omar; regression from c6bcb2c)

**Cause:**
- `person_key` now removes U+3164, U+2800, U+115F, variation selectors, tags and
  similar characters, so a name made only of them has an empty key.
- `same_person` returns False when the key is empty
  (`bool(person_key(a)) and …`).
- `_require_actor` checks `clean_name`, which keeps those characters, so the name
  passes the "name is required" check.
- `index.html` has the same rule.

Repro:
```
python -m cmon.web --dataset mobile --snapshot T1 --country XA --port <p>
POST /api/situations/XA%3AMB-017/open  {"accepted_group_ids":["grp-ce483bdec6ed8170"],"analyst":"\u3164"} -> 201 INC-0F994069 (tier A)
POST /api/incidents/INC-0F994069/review-group {"group_id":"grp-ce483bdec6ed8170","shown_alert_ids":["MB-017"],"analyst":"\u3164"} -> 200
POST /api/incidents/INC-0F994069/submit   {"analyst":"\u3164","recommendation":"monitor"} -> 200
POST /api/incidents/INC-0F994069/decision {"approver":"\u3164","approve":true,"comment":"ok"} -> 200 "approved"
briefing: "Opened by ㅤ at …" / "Approved by ㅤ: ok"
```
Store level (script `w10b2/blank.py`) gives the same result for "\u2800\u2800", "\u115f"
and "\U000e0100". On 5cacdae (`w10b2/blank_abs.py`) all are refused. Suggested
fix: refuse a name whose `person_key` is empty ("name is required") in both
Python and the browser copy, and add these names to the tests.

### W10b2-02: unscoped server still serves ledger entries and a ledger view (MEDIUM, Omar, or criterion change by Abd)

Repro:
```
python -m cmon.web --dataset shift --port <p>
POST /api/incidents {"group_ids":["grp-9f42c5782c3cc2d0"],"analyst":"Ana Lee"}
GET /api/incidents/INC-538B5C55/ledger -> 404 (correct)
GET /api/state -> incidents[0].events[*] keys: action, actor, actor_role, at, country, detail, hash, incident_id, payload, prev_hash, seq
browser #inc-INC-538B5C55 -> "Decision history" panel, 3 entries, "Chain verified (tamper-evident): JO chain, 3 entries."
```
This breaks R10.11 as written. See A-7.

### W10b2-03: cross-country open attempts are not logged under `"open-attempt"` (LOW, Omar)

On a scoped server, `App._foreign` logs a foreign situation open under the
situation key, and a foreign `POST /api/incidents` once **per group ID**, with
`requested_id` only. R2.8 b asks for the pseudo-record `"open-attempt"`, with
`situation_key` and the requested group IDs, and one entry per refusal. The store
path is correct.

There is no collision risk with a real record ID, so the severity is Low.

Repro: `w10b2/o6.py` and `w10b2/r103b.py` (App level, T2, `--country XA`).

### W10b2-04: on a broken chain, opening is still accepted and the four-eyes refusal is masked (LOW, Omar)

- With the XA chain broken at seq 22, `open_from_situation("XA:MB-018", …, "Bo Chen")`
  is ACCEPTED and writes 7 entries onto the broken chain. The new record is
  read-only at once.
- A self-approval attempt on a broken chain ("Ana Lee" approving her own record)
  is refused with the broken-chain reason. It adds +0 entries: it is only counted
  into the broken-chain repeat count.

Script: `w10b2/d6.py`.

### W10b2-05: export without `--country` prints a Python traceback (LOW, Omar)

`python -m cmon.web --dataset shift --export x.html` prints a traceback ending
`ValueError: --export of the shift dataset needs --country …` with rc=1. The
mobile path gives a clean one-line message.

### W10b2-06: missing-information line omits the date and UTC on another date (LOW, Tala)

T2 shifted +14 h 30 min (`as_of` 2026-03-11 00:15):
`svc-mon not reporting on mb-svc-accounts since 23:35:00 (expected every 10 min)`.
That time is on 2026-03-10. Source: `intelligence.py:777`. It falls outside the
strict scope of O-10 (blocker times), but the same rule should apply.

### W10b2-07: duplicated status in the customer-impact line (LOW, cosmetic, Omar)

"Customer impact: UNKNOWN - Customer impact UNKNOWN: no business_txn_failure_rate
field …" and "UNKNOWN – UNKNOWN: no customer-impact field configured …".

## 6. Inputs the builders' tests do not cover (what happened)

- **Blank-only names** (U+3164, U+2800×2, U+115F, U+E0100): four-eyes bypass.
  See W10b2-01.
- **Record that excludes the impact alert's group** (V-IMPACT-HI, 4 of 10 groups):
  OBSERVED citing MB-014. See A-8.
- **Tier raise with no new record alert** (a CRITICAL alert joins the situation in a
  new group): approval accepted. See A-9.
- **Hostile percent-encodings on the open route** (`%253A`, encoded slash, NUL,
  bad escape, bidi prefix, over-length key): all 404. PASS.
- **Corrupting another record's entry** in the same country: this record is also
  locked; XB is unaffected. PASS.
- **Across midnight** (+14 h 30 min shift): lifecycle blockers show the full ISO
  date; the missing-information line does not (W10b2-06).
- **Residual blank-rendering characters** that are not Default_Ignorable:
  U+1D159 (musical null notehead) and U+16FE4 (Khitan filler) still count as
  different people from "Ana Lee". Observation only: this is the same class as
  the documented cross-script limit.

## 7. Questions for Abd (requirements-analyst)

- **A-6 (R2.8 a vs L2):** four-eyes refusals are now rate-limited (one entry per
  record per minute, with the count carried into the next entry). R2.8 rate-limits
  only (b), (c) and (e), and its test expects +1 for each (a) refusal. I recommend
  adding (a) to the rate-limited set. Also, R2.8 does not list the new
  broken-chain refusal (logged and rate-limited today).
- **A-7 (R10.11 vs legacy decision history):** may an unscoped legacy view show
  the decision history and chain line of PR #1-type records? If yes, amend R10.11
  ("no ledger read or ledger view of an intelligence record"). If no,
  W10b2-02 stands.
- **A-8 (record customer impact):** is customer impact judged on the situation or
  on the record's own alerts? Today a record without MB-014 says OBSERVED citing
  MB-014. For a mixed record, should the basis list every situation?
- **A-9 (tier raise while pending):** when a record's tier rises while
  PENDING_APPROVAL without a new alert in its groups (a new related group, a
  heartbeat-only change), should approval be refused as in R3.17 until the review
  meets the new tier? Today a `review_needed` entry is written and approval is
  accepted.
- **A-10 (`review_needed` outside PENDING_APPROVAL):** the entry is also written
  for DRAFT and RETURNED records (observed on a DRAFT record). R3.17 states it only
  for pending records. Is that acceptable?
- **A-11 (broken chain):** confirm the whole-country lock, whether opening a new
  record should also be refused, and the recovery procedure for operators. Today
  only restoring the entry unlocks the country.

**Notes for later runs, not scored:**
- R10.13 (W6d) will need the `call`, `follow-up` and `review-group` routes, which
  were added in this delivery and are still served by unscoped servers for legacy
  records, to be scoped or listed.
- R12.18 names the system actor `cmon-system`; today system entries, including
  `review_needed`, use `system`. This is for W7b.

## 8. Credit where due

- W10-01, W10-02 and W10-03 are properly fixed, end to end, in the server, the
  export and the browser.
- O-2, O-3, O-4 and O-10, the R10.10 banner and the R10.3 b `"state"` logging are
  exactly as specified.
- The name tables are identical in Python and the browser (0 mismatches over 39
  strings).
- The report output still matches the oracle, and determinism, country separation
  and no-network all hold.

Lara (QA)
