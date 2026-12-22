# W10: independent QA validation of the next-phase delivery

Lara (QA). Run on 2026-12-22. "Show me the output, not the claim."

**Head tested:** `claude/gracious-ride-srn1fm` at **5cacdae**, which includes Tala's
W8-fix2 (7dd083b), the "Open decision record" button (7b07485) and Abd's W6b
(R10.3 scope, R10.10, R10.11). I first ran everything on 845ad02 (code identical
to bdff733). Then I re-ran pytest and all 88 demo runs on 5cacdae. On the new head
the only output change was the added conflict-signal-3 tier reason.

**How I ran it:** a fresh clone of the branch, a new venv
(`python3 -m venv`, `pip install -e ".[test]"`, Python 3.13.18), Playwright 1.63 at
the iPhone 14 device profile. Every server ran on a free port and was stopped by
its own PID. No tracing was started, which is the library equivalent of
`--trace off`. Scratch scripts and outputs are under
`/tmp/claude-0/s/147304120023/scratchpad/w10/`.

Requirements are those in `docs/next-phase/requirements.md` at 5cacdae (W6 + W6b).
Withdrawn and deferred rows are excluded.

**Sponsor decisions:** I acknowledge Zain's note that Owner decided SD-1 to SD-5 and SD-4b.
- I tested the current criteria. SD-1 (calls never delayed) and SD-4 (no closure)
  are tested below.
- SD-4b (follow-up review, R12, W7b) is not built yet and is out of scope.
- Where behaviour follows the old SD-2, SD-3 or SD-5 defaults, I note it as
  "superseded by sponsor decision, pending W5c", not as a defect.
- Adam's §9.6 future oracle changes (review effort 19 → 13 and 20 of 26; contacts
  "ownership NOT VERIFIED"; the SD-3 K0–K6 checklist; variants V-SD3 and V-OWNER)
  are noted. I will verify them independently and update the oracle once W7c and
  W8c are built. They are not in W10's scope, and the oracle is unchanged.

## 1. Summary verdict per area

| Area | Verdict | Basis |
|---|---|---|
| Fresh install and pytest | **DONE** | 619 passed (5cacdae); 604 passed (845ad02) |
| `python -m cmon.demo` unchanged | **DONE** | byte-identical to PR #1 (8d703bc); counts [3, 1, 1] |
| Mobile demo T1/T2 × XA/XB × base + 10 variants (88 runs, text and JSON) | **DONE** | all exit 0; every oracle value checked matches (section 3) |
| Root cause not hardcoded | **DONE** | V-NET, V-DB and V-CAT each change the leader as the oracle states. Two held-out variants nobody had seen also passed (HO-1 new data set in a third country; HO-2 full rename). Literal search clean apart from comments (W10-09) |
| Country separation: data, API, audit | **DONE for the scoped scope** | R10.1/R10.2/R10.4/R10.6/R10.8 and R10.3 (amended) a, c, d pass. R10.10/R10.11 are EXPECTED-OPEN (W7a-fix2) |
| Determinism under shuffles | **DONE** | 200 shuffled runs (8 inputs × 25 shuffles), byte-identical JSON and text |
| No network | **DONE** | all 44 JSON reports, demo and held-out runs byte-identical with IPv4/IPv6 sockets and DNS blocked; zero attempts |
| Recovery never auto-closes; four-eyes | **DONE** (D6, D3b EXPECTED-OPEN) | no CLOSED state, no close action; R2.9 examples pass |
| Customer impact stays UNKNOWN without evidence | **NOT DONE** | the report is right. The **decision record** always says UNKNOWN "no … data in alerts", even when the report says OBSERVED (**W10-02, High**) |
| Web app at iPhone 14 | **NOT DONE** | the Situations view renders correctly. **"Open decision record" returns 404 on the server** (**W10-01, High**). Tier A/B/C review and call recording pass once a record is opened through the API |
| Earlier ledger checks re-run | **DONE** except EXPECTED-OPEN | D1, D2, D4, D5, C1, C2 and C3/R3.17 core pass. D6 and D3b still open (EXPECTED-OPEN) |

**Overall: NOT DONE.**
- Two High defects block the demonstration path "open a record from a situation,
  then approve it with the correct customer-impact basis".
- One Medium item (`review_needed`, W6b) needs Zain to confirm it belongs to W7a-fix2.
- Everything the oracle predicts about the intelligence report itself matches.

Counts (active criteria tested):
- **PASS 71, FAIL 7, EXPECTED-OPEN 6, NOT TESTABLE 3.**
- Defects: High 2, Medium 1, Low 6.

## 2. Commands run (exact) and headline output

```
python3 -m venv venv && venv/bin/pip install -q -e ".[test]"
venv/bin/python -m pytest -q                    -> 619 passed in 19.77s   (5cacdae)
                                                -> 604 passed in 20.15s   (845ad02)
venv/bin/python -m cmon.demo                    -> "CMON demo: 5 alerts -> 3 groups" ... "Counts: [3, 1, 1]"
                                                   diff against 8d703bc demo output: 0 lines
for s in T1 T2; for c in XA XB; for v in base V-CAT V-DB V-IMPACT-HI V-IMPACT-LO V-NEGATION V-NET
    V-NOCONFLICT V-RECUR V-SILENT V-UNHEALTHY:
  python -m cmon.mobile_demo --snapshot $s --country $c --variant $v [--json]   -> 88/88 rc=0
node tests/e2e/analyst_flow.js http://127.0.0.1:<port>/ ...   (developers' e2e, legacy server) -> PASS
```

Totals lines (quoted):
```
T1 XA: 19 alerts (18 problem, 1 recovery) -> 12 problem groups, 1 recovery groups, 6 duplicates; 4 situations (1 correlated); problem groups CALL 1, MONITOR 10, NO ACTION 1
T2 XA: 26 alerts (19 problem, 7 recovery) -> 13 problem groups, 7 recovery groups, 6 duplicates; 4 situations (1 correlated); problem groups CALL 1, MONITOR 11, NO ACTION 1
T1 XB: 2 alerts (2 problem, 0 recovery) -> 2 problem groups, 0 recovery groups, 0 duplicates; 2 situations (0 correlated); problem groups CALL 0, MONITOR 2, NO ACTION 0
T2 XB: 3 alerts (2 problem, 1 recovery) -> 2 problem groups, 1 recovery groups, 0 duplicates; 2 situations (0 correlated); ...
```

## 3. Oracle agreement (QA oracle vs actual)

Every row below was compared value by value against
`docs/next-phase/qa-oracle/mobile-banking-oracle.md`. There were **no disagreements**,
so no oracle errors to report.

| Oracle item | Expected | Actual | Result |
|---|---|---|---|
| §2/§8 totals XA T1, XB T1, XA T2, XB T2 | 19/18/1/12/1/6/4/1/1; 2/2/0/2/0/0/2/0/0; 26/19/7/13/7/6/4/1/1; 3/2/1/2/1/0/2/0/0 | identical (totals lines above) | PASS |
| §3 T1 episode states | DETECTED: pool, accounts, payments, app, batch, lab, bk; ONGOING: stor, dbhost, db/slow, gw, net | identical | PASS |
| §3 T2 episode states | stor, dbhost, db/slow, gw, app, XB db RECOVERY_VALIDATED; db/pool RECOVERY_DETECTED with confirmation blocker; net ONGOING flap 0 | identical. Blocker: "Confirmation required by policy: no recovery or healthy check from a source other than db-mon since 09:22:30 UTC" | PASS |
| §3 validation times | 09:35, 09:36, 09:37, 09:34, 09:40 | `lifecycle_changed` "checks passed" at 09:35, 09:36, 09:37, 09:34, 09:40 | PASS |
| §5 situations | XA 4 (S-MB key XA:MB-001 CALL; batch; lab; bk); XB 2 | identical; no XA/XB link | PASS |
| §6 ranking S-MB | stor 7 / db 5 alt / net 4 alt / dbhost 4 sym / accounts 1 / payments 1 / gw 0 / app −1, all F1–F7 as tabled | identical, feature by feature | PASS |
| §6 wording and sensitivity | moderate, margin 2; "Without the timing features (F3, F7) the leading candidate would be mb-net-sw01" | identical | PASS |
| §7 conflicts mb-stor-01 | C1, C2, C4 (db, net), C7, C10 (MB-006), C12 | `[C1,C2,C4,C4,C7,C10,C12]` | PASS |
| §7 T2 net C6 | added | `[C2,C3,C4,C4,C6,C7]` | PASS |
| §8 explanation | Rule 1 MB-009; counterfactual; contacts Storage, Database, Network, "CMON sends nothing"; batch "would become CALL…" | identical | PASS |
| §8 customer impact (report) | UNKNOWN; V-IMPACT-HI OBSERVED MB-014 12 > 5; V-IMPACT-LO "No impact observed … (0.5, threshold 5)" | identical | PASS |
| §8 missing information T1/T2 per situation | S-MB M1, M2, M4, M9, M11 (+M3, M5, M6 at T2); batch none / M5; lab M1s / +M5; bk M8; XB db M8; XB stor M1s / +M5 | identical | PASS |
| §8 tiers | S-MB C (CRITICAL; CALL; TIER1; **signal 3**); batch A; lab B; bk B; XB db B; XB stor C | identical on 5cacdae. Signal 3 was missing on 845ad02 and is fixed by W8-fix2 | PASS |
| §9 V-NET | net 8 leading; no alternative; C2, C7, C12; no sensitivity line; MB-006 own situation; Network Team first | identical | PASS |
| §9 V-DB | db 10 (3, 3, 2, 1, 0, 1, 0); no alternative; C2 | identical | PASS |
| §9 V-CAT | stor separate; db 7, dbhost 6 alt, net 4 alt; margin 1; sensitivity → net; cites XA-CAT-2 | identical | PASS |
| §9 V-NOCONFLICT | only C10 removed; no M11; 9 groups | identical | PASS |
| §9 V-SILENT | stor RECOVERY_DETECTED, "stor-mon not reporting since 09:21 (expected every 1 min)"; M3 in S-MB and bk | identical | PASS |
| §9 V-RECUR | ONGOING, flap 1 | identical (conflict signal 2) | PASS |
| §9 V-UNHEALTHY | RECOVERY_DETECTED, "unhealthy check from stor-mon at 09:30"; signal 4 | identical | PASS |
| §9 V-NEGATION | MBX-1 UNCLASSIFIED; db/pool ONGOING flap 1; CALL; tier C | identical; CALL groups 2 | PASS |
| §9 V-IMPACT-HI tier reason | "customer-impact evidence observed" | "Customer impact observed" | PASS |
| §9 V-SHUFFLE / V-SHIFT / V-SWAP / V-RENAME | same conclusions, transformed | see section 5 | PASS |

## 4. Criteria table

Legend: PASS / FAIL / EXPECTED-OPEN / NOT TESTABLE / SUPERSEDED (sponsor decision, pending W5c).

| ID | Expected | Actual (my run) | Result |
|---|---|---|---|
| R1.1 | state OK/RESOLVED/CLEARED/RECOVERED (any case) → RECOVERY; PROBLEM → PROBLEM; other rejected | ok, Resolved, CLEARED, recovered at CRITICAL → recovery; PROBLEM → problem; "WARNING" → `unknown source state: 'WARNING'` | PASS |
| R1.2/R1.3 | phrase recovery; problem+recovery phrase → UNCLASSIFIED, flagged | MB-025 RECOVERY (token phrase); MBX-1 "UNCLASSIFIED, flagged" | PASS |
| R1.4/R1.13 | same key and condition; ≤ 24 h inclusive | exactly 24 h links (`grp-7515…`); 24 h + 1 s → unlinked | PASS |
| R1.5/R9.1 | recovery excluded from counts; recommendation unchanged | T2 CALL/MONITOR counts exclude 7 recovery groups; S-MB still CALL | PASS |
| R1.6 | transitions with `lifecycle_changed`; no new entry on identical recomputation | 12 entries at open (T1), 11 new at T2 (one per transition), identical recompute +0 | PASS |
| R1.7/R1.17/R1.19 | validated only when checks pass; confirmation for CRITICAL; policy per field | db/pool blocked by POL-GLOBAL confirmation; per-field policy shown (application / condition / global) | PASS. Behaviour after confirmation is SUPERSEDED (SD-3) |
| R1.8/R1.20 | flapping example: 3 cycles at 10:55 flapping, flap 2; 2 cycles at 11:06 | 10:55: flap_count 2, flapping True, tier C "flapping"; 11:06: flapping False | PASS |
| R1.9/R3.16 | no CLOSED state, no close action; follow-up complete logged | Status = draft/pending_approval/approved/returned; `hasattr(store,'close')` False; `follow_up_complete` logged, status APPROVED | PASS |
| R1.10/R1.18 | every ID in exactly one group; recovery groups separate; M11 for unlinked | 29/29 in T2; MB-006 unlinked + M11 | PASS |
| R1.14 (amended)/R7.7 | without reference data, groups equal PR #1 | 16 synthetic data sets, 3,600 groups, 8,935 alerts: IDs, leads and members identical to 8d703bc | PASS |
| R1.15/R10.6 | early `as_of` rejected naming alert; ignored heartbeats counted; XB alert never changes XA | `as_of … for XA is earlier than its latest alert (MB-025 at 09:25)`; "Heartbeats after as_of ignored: 283"; XA byte-identical after adding a CRITICAL XB alert | PASS |
| R1.16 | negation / severity guard | "Connection pool not back to normal" CRITICAL → unclassified; "back to normal" WARNING → unclassified; INFO → recovery | PASS |
| R1.21 | "Recovery confirmed by evidence", followed by evidence alert IDs and heartbeat references | text present; evidence alert ID on the next line; **no heartbeat references** anywhere | **FAIL** (W10-06, Low) |
| R2.1/R2.7 | listed actions each one entry (incl. `review_needed`) | all present except `review_needed` | **FAIL** (W10-03) |
| R2.2 | no change or delete; attempt logged | `update_entry`/`delete_entry` → LedgerImmutableError, +2 `access_denied`; HTTP PUT → 405 + 1 entry | PASS |
| R2.3 | X, Y, Z, W in ledger and briefing | all four True/True | PASS |
| R2.4 (a)(b) | open entry; changed rec adds an entry | entry at open; new entry on QA-1 join | PASS (see ambiguity A-2) |
| R2.4 (c) W6b | recompute before submit/approve; seq and hash reference | `submitted`/`approved` carry `system_recommended_seq` + hash matching the last entry. Recompute-before is part of W7a-fix2 | PASS (reference) / EXPECTED-OPEN (recompute) |
| R2.5 | chain verifies; alteration names first bad seq; never "tamper-proof" | altered body → `first_bad_seq=7`; altered hash → 11; UI says "tamper-evident, not tamper-proof" | PASS |
| R2.6 | UI state = ledger state | Draft → Pending approval → Approved in UI matched the API `/api/state` | PASS |
| R2.8 | listed refusals +1 / +0 | four-eyes +1 each; scope +1 (then rate-limited +0); PUT +1; missing reason, missing comment, review on tier C, submit before reviews: +0; non-JSON 415, not logged | PASS (pseudo-records `open-attempt`/`state` EXPECTED-OPEN) |
| R2.9 | same-person and different-person examples | 6 same-person variants refused (+1 `access_denied` each); "Ana Lée", "A. Lee", Cyrillic → different | PASS (D3b EXPECTED-OPEN) |
| R3.1 | tier operator text in report and UI | record view "Full review (tier C)"; **CLI report says "review tier C"; Situations cards say "Tier C"** | **FAIL** (W10-04, Low) |
| R3.2/R3.14 | tier A group review lists covered IDs; "(pending D3 confirmation)" | batch tier A, one "Mark group reviewed (alerts stay visible and recorded)" enables submit; label present | PASS |
| R3.3 | tier B highlighted first | lab: "review the highlighted alerts first; not reviewed: MB-018" | PASS |
| R3.4 | tier C: group review refused, submit names IDs; signals 1–5 | no group-review button; API refusal "Full review (tier C)…"; submit refusal lists 14 IDs; signals 1, 2, 3, 4 observed (V-NET, V-RECUR, base, V-UNHEALTHY) | PASS (signal 5 not exercised by scenario: unit tests only) |
| R3.5/R3.13 | downgrade needs reason | "a justification is required to recommend MONITOR instead of the system's CALL ADMINISTRATOR"; `override_direction: down` | PASS |
| R3.6/R4.6/R9.11 | nine headings in order, each line one label | 155 situations: 0 heading errors, 0 label errors; text lines without exactly one label: 0 | PASS |
| R3.7 | no socket in summary | socket block: zero attempts | PASS |
| R3.8 | new alert "not yet reviewed", submit refused | QA-1 listed in `not_yet_reviewed` | PASS |
| R3.9/R3.10 | >1 episode never A; impact observed forces C | S-MB C; V-IMPACT-HI reason "Customer impact observed" | PASS |
| R3.11 | stale group review rejected | covered by developer tests; not reproduced by me | NOT TESTABLE (no stale UI path in my run) |
| R3.12 | call in every status, status unchanged | DRAFT, PENDING_APPROVAL, APPROVED: accepted, status unchanged (store + browser) | PASS (SD-1) |
| R3.15 | 14 elements on the approval view | candidates heading, conflicts, missing info, recovery state, policy ID, tier reasons, calls and history present; **(11) customer impact basis wrong** (W10-02); **(5) highlighted alerts absent** for tier C (W10-07) | **FAIL** |
| R3.17 (W6b) | stays PENDING_APPROVAL; one `review_needed`; approve refused naming IDs, logged; return possible | status stays PENDING_APPROVAL; "new alert(s) since submission not reviewed: QA-1; return the record to the analyst", +1 `access_denied`; return → review → resubmit → approve OK; **no `review_needed` entry** | **FAIL** (W10-03) |
| R3.18 | operator wording on screen; forbidden words absent | forbidden words absent from all report text and UI pages. **Labels show OBSERVED/DERIVED/…, not "Seen in alerts"/"Calculated by rule"/…; tier chips "Tier C"** | **FAIL** (W10-05, Low) |
| R4.1/R10.2 | per-country lookup | XB mb-db-01 → APP-XB-CS; XB mb-stor-01 unmapped (M1s) though XA has it; no XA identifier in any XB report (0 files) | PASS |
| R4.2/R7.11/R8.7 | unmapped: UNKNOWN, M1s/M1, no link | lab: "application UNKNOWN, criticality UNKNOWN", M1s; M1 in S-MB | PASS |
| R4.4 | customer-facing note INFERRED only | "this note never changes customer impact" INFERRED | PASS |
| R4.7/R8.4 | INFERRED, heading, alternatives, forbidden phrases | heading exact; 0 forbidden phrases in 155 situations | PASS |
| R4.8/R8.1 | link rule cites path and catalogue | e.g. "mb-dbhost-01 -[stores_in]-> mb-stor-01 … (XA-CAT-1)" | PASS |
| R4.9 | accept/reject when opening; rejected group openable | `correlation_rejected` with net group; net group opened as INC-F587A9C5 | PASS |
| R4.10 | V-RENAME same conclusions | HO-2 (my own full rename): 0 structural differences; text differs only in alphabetical list order | PASS |
| R5.4 | no retraining | no torch/transformers/fit/train in `src` | PASS |
| R6.1–R6.4 | per-country metrics, tag, hours saved refused | 26/19/7/13 tagged "synthetic test result"; "refused: synthetic test results are never reported as hours saved" | PASS |
| R7.1/R7.8 | invalid file fails naming file and field | my held-out files: `XC/catalogue.json: applications[0].oncall_ref …`; `XC/dictionaries/DICT-XC-PAY.json: conditions[0].match_tokens[0]: token 'depth' is a synonym of 'backlog'` | PASS |
| R7.4/R7.9/R9.6 | versions and hashes, as_of, environment, ignored heartbeats | header lines present | PASS |
| R7.5/R7.6/R7.10 | vocabulary order, canonical condition, M7/M8 | M7 in V-NET (MBN-4), M8 for BKP and XB | PASS (R7.10 removal: dev tests only) |
| R8.2 | byte-identical under shuffles (5 seeds + 20) | 8 inputs × 25 shuffles: 0 differ | PASS |
| R8.3/R8.9 | F1–F7 with points; sum; tie-break; F7; sensitivity; strong rule | all match oracle and HO-1 hand computation | PASS |
| R8.5/R8.11 | C1–C12 by rule | C1, C2, C3, C4, C6, C7, C10, C12 observed as predicted | PASS (others: dev tests) |
| R8.6 | no demo literals in `src/**/*.py`; V-NET/V-DB/V-CAT change leader | leaders change as predicted; held-out HO-1/HO-2 pass; deleting the oracle leaves output byte-identical; **docstring literals in labels.py** | PASS with Low finding W10-09 |
| R8.8 | cycles | not in scenario; dev tests only | NOT TESTABLE by me this round |
| R8.10 | exactly one role each | 155 situations: 0 violations | PASS |
| R9.2/R9.8 | strongest group; explanation; counterfactual; recovery state beside CALL | "The episode that drove this CALL is Recovery reported, not yet confirmed (recovery at 09:22:30); the recommendation stays CALL ADMINISTRATOR (MB-023)" | PASS (SD-3 refinement SUPERSEDED, pending W5c) |
| R9.3 | contacts INFERRED, pending D17, "CMON sends nothing"; M9 | present; M9 for mb-svc-accounts | PASS. Verified vs inferred ownership split is SUPERSEDED (SD-5) |
| R9.4/R9.10/R9.12 | M-items by rule; never blank | 155 situations, 0 blank; MB-006-only situation raises only M11 (R9.12 d) | PASS |
| R9.7 | nine demonstration points from generic logic | see section 6 | PASS (report); FAIL in UI path (W10-01) |
| R9.9 | impact OBSERVED only above threshold | report correct (HI/LO/none); **decision record contradicts** | **FAIL** (W10-02) |
| R10.1 | stages refuse mixed countries | `_analyse_country`, `build_episodes`, `build_situations` each raise | PASS |
| R10.3 (amended) a, c, d | 400 without country; same response for other-country/unknown ID per route; export needs `--country` | `/api/state` → 400; `?country=XB` and `?country=XZ` both `404 {"error": "not found"}`; unknown INC GET 404 / POST 400 "unknown incident"; export without `--country` refused; XA export contains 0 XB literals and no external URLs | PASS |
| R10.3 (amended) b | `?country=XB` logged as pseudo-record "state" in the XB chain | not observable on an XA-only server; part of §9.4 corrections | EXPECTED-OPEN / NOT TESTABLE |
| R10.4 | per-country chains | XB verifies OK while XA is tampered | PASS |
| R10.7 | no cross-country sums | totals per country only; XA page has no "XB" text | PASS |
| R10.8 | V-SWAP same conclusions | 4/4 identical | PASS |
| R10.9 | scope check on every action incl. call | "Xb Only has no XA scope", logged | PASS |
| R10.10 / R10.11 | banner; no intelligence data unscoped | banner text count 0 on unscoped shift server (observed baseline) | EXPECTED-OPEN (W7a-fix2) |

## 5. Hardcoding, determinism, segregation and network: evidence

**Held-out variants (never shown to a developer)**, script
`/tmp/claude-0/s/147304120023/scratchpad/w10/tools/heldout.py`:

- **HO-1, new data set in third country XC (Payroll).**
  - Components pr-portal → pr-api → {pr-queue → pr-qhost, pr-ledgerdb}.
  - Alerts: queue backlog first at 10:00:40, api timeouts 10:02, portal 10:03,
    ledgerdb lock wait 10:04.
  - My hand computation from correlation-strategy §3: pr-queue 9 leading,
    pr-ledgerdb 2 alternative (F1, F7 −2), pr-api 1 and pr-portal −1 probable
    symptoms, margin 7, moderate (C2, C4), no sensitivity line.
  - Actual, quoted:
    `1. pr-queue: leading candidate, probable-cause score 9 (F1 +3, F2 +2, F3 +2, F4 +1, F5 +0, F6 +1, F7 +0)`,
    `2. pr-ledgerdb: alternative, probable-cause score 2 (F1 +3, F2 +2, F3 +0, F4 -1, F5 +0, F6 +0, F7 -2)`.
  - **Exact match.**
- **HO-2, full consistent rename of the base scenario.**
  - Renamed: every resource ID (accounts and payments renamed so their alphabetical
    order flips), every alert ID (renumbered in reverse), sources, teams,
    application, dictionary, policy and service IDs.
  - T1 and T2, XA and XB: **0 structural differences** in scores, roles, ranks,
    tiers, missing codes, episode states and totals.
  - Text differences are list ordering only (verified token-set equal).
  - accounts still ranks above payments, which is correct: the tie breaks on first
    problem time before resource ID.

**Literal search:** 57 literals from demonstration-scenario §2–3, plus alert-ID regex,
over `src/cmon/**/*.py` and `src/cmon/web/*`:
- Only hits: `apm-agent` in PR #1 files (pre-existing) and the docstrings in
  `labels.py` (W10-09).

**Determinism:**
- Shuffles: T1 and T2 × {base, V-NET, V-NEGATION, V-RECUR} × 25 shuffles of
  alerts and heartbeats. Output was 0 differing.
- V-SHIFT +14 h 30 min: conclusions, episodes and totals equal.
- V-SWAP: equal.

**No network:**
- `sitecustomize` blocked `socket.socket` for AF_INET/AF_INET6, `create_connection`
  and `getaddrinfo`. Sanity probe: `OSError: QA: network sockets are blocked`.
- All 44 JSON reports were byte-identical to the unblocked runs; demo and held-out
  ran OK; 0 attempts logged.
- No network or model imports outside `web/`.

## 6. The nine demonstration points (R9.7), observed in the T1/T2 XA report

1. **Grouping:** "10 group(s): 9 problem group(s) with 15 problem alert(s) (6 duplicate(s)) …"
2. **Correlation:** "These 9 episodes on 8 components may be one operational problem (XA-CAT-1, L1-L3)"
3. **Mapping to the application:** "mb-stor-01 -> Mobile Banking (synthetic) (APP-XA-MB); criticality TIER1"
4. **Symptoms vs root cause:** "mb-dbhost-01: probable symptom; it depends on mb-stor-01, whose problem started earlier (MB-001, 09:00:00)"
5. **Supporting and conflicting evidence:** "mb-stor-01 (leading candidate): 4 supporting, 7 conflicting"
6. **Call / monitor / no action:** CALL ADMINISTRATOR (S-MB), MONITOR (batch, lab), NO ACTION (bk)
7. **Explanation:** "Without a CRITICAL alert this situation would be MONITOR: no group has MAJOR or higher from 2 sources"
8. **Missing information:** "mb-svc-auth, a direct provider of mb-gw-01, is not monitored …"
9. **Recovery linking:** "Recovery: MB-020 at 09:20:00 (stor-mon), linked to the mb-stor-01 storage_read_latency problem"

All nine are present and come from generic logic (proven by HO-1/HO-2). In the
browser the Situations view shows all nine headings (137 labelled statements on
S-MB). Opening a record from it fails on the server (W10-01).

## 7. Web app at iPhone 14 (390 × 664)

Script `/tmp/claude-0/s/147304120023/scratchpad/w10/tools/w10_e2e.js`. Screenshots are
in `/tmp/claude-0/s/147304120023/scratchpad/w10/e2e/`.

**Situations view:**
- Cards read: `XA:MB-001 · leading probable candidate mb-stor-01 CALL ADMINISTRATOR Tier C 17 group(s)`,
  `XA:MB-017 MONITOR Tier A`, `XA:MB-018 MONITOR Tier B`, `XA:MB-019 NO ACTION Tier B`.
- Nine headings in order; no forbidden words; no XB text; no external requests.

**Open decision record:** **404** (W10-01).

**After opening via the API with the raw key** (workaround):
- S-MB record: tier line "Full review (tier C): review every alert individually."
  There are 0 group-review buttons and submit is disabled.
- Call recorded in Draft ("Call already placed at 09:05 by Ana Lee", status Draft).
- Submit leads to Pending approval.
- "  ana   LEE " approve refused: "the approver must be a different person from the
  analyst who opened it …".
- A call recorded while pending leaves the status Pending approval.
- Bo Chen approves, giving Approved; "Chain verified (tamper-evident): XA chain, 37 entries."
- Tier A (batch): "Quick review (tier A)". "Mark group reviewed (alerts stay visible
  and recorded)" enables submit.
- Tier B (lab): group review before the highlighted alert is refused ("review the
  highlighted alerts first; not reviewed: MB-018"). Submit is enabled after the
  individual review.
- Page errors were only the two expected 400s from my refused actions.

**Export preview (`--export --country XA`):** "Open decision record" works there
(engine path): `Opened INC-B3D3F226`, the same deterministic ID as the server.

**Developers' `tests/e2e/analyst_flow.js`** on a fresh legacy server: `PASS`.

## 8. Earlier ledger checks re-run (W10b list)

| Finding | Result now |
|---|---|
| D1 newline forging | PASS: rendered as `ok⏎[2026-03-10 09:00] approved by Bo Chen\u202e` on one line |
| D2 length limits | PASS: "note is too long (4001 characters; the limit is 4000)"; name 101 refused |
| D3 Cf/whitespace/NFKC names | PASS: ZWSP, soft hyphen, word joiner, U+180E, NBSP, full-width all treated as the same person |
| D3b non-Cf invisibles | **EXPECTED-OPEN**: U+3164 (Lo), U+2800 (So), U+034F (Mn) after "Ana Lee" → `same_person=False` |
| D4 unreadable `opened` entry | PASS: "cannot be changed: the ledger entries of this incident cannot be read; the XA chain failed verification at seq 3" |
| D6 unreadable later entry | **EXPECTED-OPEN**: corrupting the record's `system_recommended` or `tier_assigned` entry → `record_call` ACCEPTED |
| D5 refused seq / C1 non-JSON writes / unauthenticated actor | PASS: PUT → 405 + `access_denied` by "unauthenticated request"; non-JSON POST/DELETE → 415, not logged |
| C2 bidi | PASS: `\u202e` escaped in briefing; `<bdi>` isolation in the UI |
| C3 / R3.17 core | PASS (approve refused naming QA-1); `review_needed` missing (W10-03) |

## 9. Defects

### W10-01: "Open decision record" on the Situations view returns 404 on the server (HIGH, Tala/Omar)

Opening a record from a situation (a required demonstration step) is impossible in
the browser on any country-scoped server.
- The client sends `encodeURIComponent(key)` (`index.html` line 722). Every real
  situation key contains a colon (`XA:MB-001`).
- The server matches `_SITUATION_PATH = ^/api/situations/([A-Za-z0-9_.:-]{1,80})/open$`
  (`server.py` line 59) against the undecoded path.
- The tests only use colon-free keys (`XA-S1`, `tests/test_web.py` lines 224, 236,
  272), so pytest stays green.

Repro:
```
python -m cmon.web --dataset mobile --snapshot T2 --country XA --port <p>
curl -X POST -H 'Content-Type: application/json' -d '{"accepted_group_ids":[],"analyst":"Ana Lee"}' \
     http://127.0.0.1:<p>/api/situations/XA%3AMB-017/open
-> 404 {"error": "not found"}
same with XA:MB-017 (raw) -> 400 {"error": "select at least one alert group"}   (route matched)
```
Browser (iPhone 14): clicking the button gives toast "not found", and the
location hash stays empty. The export preview is not affected.

### W10-02: decision record states "Customer impact: UNKNOWN – no … data in alerts" even when impact is OBSERVED (HIGH, Omar)

`index.html` line 222 has `const IMPACT = 'no customer, service or business-impact
data in alerts'`, rendered unconditionally in the record header. The Python
incident briefing prints the same fixed line.

Repro:
```
python -m cmon.web --dataset mobile --snapshot T1 --country XA --variant V-IMPACT-HI --port <p>
POST /api/situations/XA:MB-001/open {accepted_group_ids: <all 10>, analyst: "Ana Lee"}
GET /api/state?country=XA -> incident briefing_text contains BOTH:
  "- Customer impact observed"   (tier reason)
  "Customer impact: UNKNOWN - no customer, service or business-impact data in alerts."
```
The intelligence report for the same input says:
`[OBSERVED] Customer-impact evidence present for Mobile Banking (synthetic): business_txn_failure_rate = 12 on MB-014 (threshold > 5)`.

Even in the base case the stated basis is wrong: the alerts do carry an impact
field definition, so the report's basis is "no business_txn_failure_rate field on
any problem alert". The approver sees a contradictory, false basis. This breaks
R3.15 (11) and R9.9 in the approval view.

### W10-03: no `review_needed` ledger entry when an alert joins a pending record (MEDIUM, Omar; may be in W7a-fix2)

R2.1, R2.7 and R3.17 (W6b, sprint-plan 9.4 O-5) require one `review_needed` entry per
update. `review_needed` is not a ledger action (it appears only as an optional payload
field in `workflow.py`).

Repro (Python, store level, script `tools/pending2.py`):
1. Open S-MB at T1, review everything, submit.
2. Re-analyse with QA-1 (a copy of MB-015 at +80 s).
3. Call `update_report`. New entries:
   `['system_recommended', 'tier_assigned', 'lifecycle_changed', 'lifecycle_changed']`.
   Status stays PENDING_APPROVAL, which is correct.

Zain listed some §9.4 corrections as EXPECTED-OPEN but not O-5. If O-5 is in
W7a-fix2, reclassify this as EXPECTED-OPEN.

### W10-04: tier operator text missing from the report and Situations cards (LOW, Tala)

R3.1/R3.18. The CLI report prints `review tier C` / `tier A`, and the cards print
`Tier C`; neither says "Full review" or "Quick review". Repro:
`python -m cmon.mobile_demo --snapshot T1 --country XA | grep -c "Full review"` → `0`.
The record view is correct.

### W10-05: on-screen statement labels use internal names (LOW, Tala)

R3.18. The Situations view shows OBSERVED/DERIVED/INFERRED/UNKNOWN chips. The
operator text "Seen in alerts", "Calculated by rule", "Inferred, not confirmed",
"Unknown: …" appears nowhere: page text search gives `Seen in alerts=false`, etc.

### W10-06: validated recovery lacks heartbeat references (LOW, Omar/Tala)

R1.21. The line
`[DERIVED] mb-stor-01 storage_read_latency: Recovery confirmed by evidence; quiet period 15 min … (POL-XA-MB v1, POL-GLOBAL v1)`
cites policies, not the evidence. The alert ID is on the following OBSERVED line,
and no heartbeat reference appears anywhere (episode JSON has no evidence field).

### W10-07: highlighted alerts not shown in the approval view of a tier C record; tier B list does not mark them (LOW, Omar)

R3.15 (5). Briefing line 659 prints "Highlighted alerts" only when the tier is not C.
The alert list never marks which alerts are highlighted, so in tier B the analyst
learns which ones only from the refusal message. See ambiguity A-1.

### W10-08: "check the alternatives" printed with "No alternative candidate" (LOW, cosmetic)

V-NET and V-DB print
`Leading candidate with moderate rule support; check the alternatives. Margin 3 point(s) over mb-db-01.`
next to `No alternative candidate under the configured rules`. This follows the
correlation-strategy §3.5 table literally. See ambiguity A-3.

### W10-09: demonstration identifiers in `labels.py` docstrings (LOW)

`src/cmon/labels.py:12` and `:59` contain `"XA-CAT-1"`, `"DICT-XA-MB v1"`,
`"POL-GLOBAL v1"` as examples. These are comments, not logic, but R8.6's text
search, read strictly, fails. Use invented IDs.

### Observation (not scored)

The header label "Signed in as analyst" suggests authentication. R2.9 says
typed names are not authentication (the footer does say so).

## 10. EXPECTED-OPEN items (recorded, not new findings)

- **W7a-fix2 (Omar):**
  - D6 and D3b (non-Cf invisibles); cross-script look-alikes are a documented limit.
  - R10.10 banner (absent today) and R10.11.
  - §9.4 corrections: briefing-only `tier_assigned` at open, the `open-attempt` and
    `state` pseudo-records (R2.8 b), recompute before submit and approve (R2.4 c).
- **W8-fix2 (Tala):** delivered in 7dd083b. Conflict signal 3 now fires on real
  reports (18 reports gained the reason; V-DB and V-CAT correctly do not). **Closed.**
- **Adam §9.4 rulings:** delivered in 1d18f99; their criteria are as above.

## 11. Superseded by sponsor decision, pending W5c (not defects)

- **SD-3:** after a confirmed CRITICAL recovery, today the recommendation simply
  "stays CALL ADMINISTRATOR". The new conditional evaluation is not built.
- **SD-5:** contacts are all INFERRED. There is no split between verified ownership
  and inferred contacts.
- **SD-2:** group review is allowed only at tier A/B under today's rules. There is
  no "equivalent evidence" test yet.

## 12. Ambiguous criteria for Abd

- **A-1 (R3.15 item 5):** should the approval view list "highlighted alerts" for a
  tier C record, where every alert is reviewed anyway? If yes, W10-07 is a defect;
  if no, reword (5) as "tier B only".
- **A-2 (R2.4 b):** at T2 a new `system_recommended` entry was written although
  recommendation, rule and evidence alert IDs were unchanged. Only the embedded
  situation snapshot (candidates, conflicts) changed. Does a snapshot change count
  as "differs from the last recorded entry"? It affects R3.15 (3) "any change to the
  system recommendation since submission".
- **A-3 (§3.5 wording):** with no alternative, should the moderate wording still say
  "check the alternatives"?
- **A-4 (R10.3 b):** a `?country=XB` refusal must be logged "in the target country's
  chain". An XA-only server holds no XB chain. Where should the entry go, and how
  should QA observe it?
- **A-5 (R1.21):** which "heartbeat references" are expected for a validated
  recovery: every liveness heartbeat in the quiet period, or the first and last per
  source?

Lara (QA)
