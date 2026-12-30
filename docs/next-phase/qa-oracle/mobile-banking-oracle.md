# TEST ORACLE: mobile banking demonstration (QA only)

> **QA only. This is not a specification for the software.** Developers must
> not read it, copy values from it, or encode any of it in `src/`. The
> software must not read it, and deleting this file must leave the
> demonstration output byte-identical (BA rule H-3).
>
> **Hand-computed by the Architect** from the v2.1 rules
> ([correlation-strategy.md](../correlation-strategy.md),
> [sprint-plan.md](../sprint-plan.md) interfaces, [architecture.md](../architecture.md)
> section 3) and the frozen inputs in [demonstration-scenario.md](../demonstration-scenario.md).
> It has **not** been produced by running an implementation. QA must verify
> every value by running the implementation, and must report any difference as
> either an implementation defect or an oracle error. The Architect corrects
> oracle errors in writing.
>
> Where this oracle differs from the BA's oracle (O-1 to O-9 in the BA
> scenario), the difference and its reason are listed in section 9.

Group names below are "resource / condition". Group IDs are hashes; QA
computes them.

## 1. Classification

| Alert | Event type | Basis | Label |
|---|---|---|---|
| MB-006, MB-020, MB-021, MB-022, MB-023, MB-024, MB-103 | RECOVERY | source state OK | OBSERVED |
| MB-025 | RECOVERY | token phrase "back to normal" (INFO, no negation, no problem phrase) | DERIVED |
| All others | PROBLEM | source state PROBLEM, or default | OBSERVED / DERIVED |

Canonical conditions (XA, DICT-XA-MB v1): storage_read_latency (MB-001, 002,
020); disk_io_wait (003, 005, 021); slow_query (004, 007, 022);
db_conn_pool_exhausted (009, 023); downstream_timeout (008, 010); http_5xx
(011, 013, 015, 024); interface_errors (012, 016, 026); response_time (014,
025); filesystem_usage (017, DICT-XA-RPT). No condition: MB-006 (array health;
no match in DICT-XA-MB), MB-018 (unmapped; BASE), MB-019 (no dictionary for
APP-XA-BKP), MB-101/102/103 (XB; BASE, no conditions).

## 2. Groups

### T1 (as_of 09:08:30)
XA problem groups (12): stor/latency {MB-001, MB-002}; dbhost/io {MB-003,
MB-005}; db/slow {MB-004, MB-007}; db/pool {MB-009}; accounts/timeout
{MB-008}; payments/timeout {MB-010}; gw/5xx {MB-011, MB-013, MB-015};
net/interface {MB-012, MB-016}; app/response {MB-014}; batch/filesystem
{MB-017}; lab/ntp {MB-018}; bk/backup {MB-019}.
XA recovery groups (1): {MB-006}, unlinked.
XB: db/slow {MB-101}; stor/latency {MB-102}.
Lead alerts: MB-001, MB-003, MB-004, MB-009, MB-008, MB-010, MB-011, MB-012,
MB-014, MB-017, MB-018, MB-019; XB MB-101, MB-102.
Duplicate problem alerts: XA 6 (18 − 12); XB 0.

### T2 (as_of 09:45:00)
XA: the 12 groups above plus net/interface-2 {MB-026} = **13 problem groups**,
19 problem alerts, duplicates 6.
XA recovery groups (7): {MB-020} → stor/latency; {MB-021} → dbhost/io;
{MB-022} → db/slow; {MB-023} → db/pool; {MB-024} → gw/5xx; {MB-025} →
app/response; {MB-006} unlinked.
XB: db/slow {MB-101}, stor/latency {MB-102}, recovery {MB-103} → XB db/slow.
Every one of the 29 IDs appears in exactly one group. That is 20 XA groups
plus 3 XB groups, 23 in total.

## 3. Episodes and lifecycle

### T1
DETECTED: db/pool, accounts, payments, app, batch, lab, bk; XB db, XB stor.
ONGOING: stor, dbhost, db/slow, gw, net. No recoveries are linked yet.

### T2

| Episode | Recovery | Policy (level) | Quiet end | Liveness | Confirmation | State |
|---|---|---|---|---|---|---|
| stor/latency | MB-020 09:20 OBSERVED | POL-XA-MB v1 (application), 15 min | 09:35 | stor-mon: covered, last 09:45 | not required (MAJOR) | **RECOVERY_VALIDATED at 09:35** |
| dbhost/io | MB-021 09:21 | POL-XA-MB, 15 | 09:36 | os-agent ok | not required | **VALIDATED 09:36** |
| db/slow | MB-022 09:22 | POL-XA-MB, 15 | 09:37 | db-mon ok | not required | **VALIDATED 09:37** |
| db/pool (CRITICAL) | MB-023 09:22:30 | POL-XA-MB 15; confirmation from POL-GLOBAL v1 (CRITICAL) | 09:37:30 | db-mon ok | **required, absent** | **RECOVERY_DETECTED**, blocker "second-source confirmation required (CRITICAL; POL-GLOBAL v1)" |
| gw/5xx | MB-024 09:24 | POL-XA-MB-5XX v1 (condition), 10 | 09:34 | gw-mon ok | not required | **VALIDATED 09:34** |
| app/response | MB-025 09:25 DERIVED | POL-XA-MB, 15 | 09:40 | apm-agent reports 09:30, 09:35, 09:40, 09:45 | not required | **VALIDATED 09:40** |
| accounts/timeout | none | — | — | svc-mon last 09:05 | — | DETECTED, no recovery |
| payments/timeout | none | — | — | svc-mon last 09:05 | — | DETECTED, no recovery |
| net/interface (groups 1 and 2, one episode, gap 15 min) | none | — | — | — | — | ONGOING, flap 0 |
| batch, lab, bk | none | POL-GLOBAL | — | ok | — | DETECTED |
| XB db/slow | MB-103 09:21:30 | POL-GLOBAL v1, 15 | 09:36:30 | XB db-mon ok | not required | **VALIDATED 09:36:30** |
| XB stor | none | — | — | — | — | DETECTED |

Nothing is closed, and no alert is suppressed.

## 4. Recommendations (Rules 1–4, problem alerts only)

T1 and T2 per problem group: db/pool **CALL ADMINISTRATOR** (Rule 1, MB-009).
NO ACTION (Rule 4): bk/backup. MONITOR (Rule 3) for everything else:
- T1, XA: stor, dbhost, db/slow, accounts, payments, gw, app (MAJOR, 1
  source); net and batch (WARNING); lab (MINOR). That is **10**.
- T2, XA: the same plus net-2, so **11**.
- XB: 2 at T1 and T2.

Recovery-only groups are not counted in recommendation totals.

T1 counts: 1 CALL, 12 MONITOR (10 XA + 2 XB), 1 NO ACTION.

## 5. Situations

### T1
XA: **S-MB** = the 9 problem groups on stor, dbhost, db (both), accounts,
payments, gw, net, app, plus MB-006 (unlinked recovery on mb-stor-01, within W).
Key `XA:MB-001`. Singletons: batch, lab, bk. **4 XA situations.**
XB: db/slow; stor/latency. **2 XB situations.**

### T2
S-MB gains net-2 (through the net episode) and the 6 linked recovery groups,
so 17 groups. Other situations are as at T1, and XB db/slow gains MB-103.
XA 4, XB 2.

No link crosses XA and XB. bk-stor-02 is not linked: it is INFO, and it has no
path anyway. rp-batch-07 has no edges.

Situation recommendation: S-MB **CALL ADMINISTRATOR** (from the db/pool group,
Rule 1, MB-009). Batch MONITOR; lab MONITOR; bk NO ACTION; XB db MONITOR; XB
stor MONITOR. Per-group view: 1 CALL group. Situation view: 1 call.

## 6. Ranking in S-MB (T1, unchanged at T2)

Situation first problem 09:00:00 (MB-001). Max severity CRITICAL (MB-009).

| Rank | Candidate | F1 | F2 (explained) | F3 | F4 | F5 | F6 | F7 | Score | Role |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | mb-stor-01 | 3 | 3 (6) | 2 | −1 | 0 | 0 | 0 | **7** | leading |
| 2 | mb-db-01 | 0 | 3 (4) | 0 | +1 | 0 | +1 | 0 | **5** | alternative (within margin; depends on leading) |
| 3 | mb-net-sw01 | 3 | 3 (6) | 0 | 0 | 0 | 0 | −2 | **4** | alternative (independent branch, F1) |
| 4 | mb-dbhost-01 | 0 | 3 (5) | 0 | +1 | 0 | 0 | 0 | 4 | probable symptom (of mb-stor-01) |
| 5 | mb-svc-accounts | 0 | 2 (2) | 0 | −1 | 0 | 0 | 0 | 1 | probable symptom |
| 6 | mb-svc-payments | 0 | 2 (2) | 0 | −1 | 0 | 0 | 0 | 1 | probable symptom |
| 7 | mb-gw-01 | 0 | 1 (1) | 0 | −1 | 0 | 0 | 0 | 0 | probable symptom |
| 8 | mb-app-mobile | 0 | 0 | 0 | −1 | 0 | 0 | 0 | −1 | probable symptom |

Tie-breaks:
- net and dbhost tie at 4. net ranks higher because it explains more (6
  against 5).
- accounts and payments tie at 1, with equal explained counts. accounts ranks
  higher because its first problem is earlier (09:04:00 against 09:04:30).

F7 on net: dbhost (09:01:30), db (09:02:00) and accounts (09:04:00) started
more than 60 s before 09:05:30. payments, at 09:04:30, is exactly 60 s
earlier, so it is not included.

The margin is 2, so the wording is **"Leading candidate with moderate rule
support; check the alternatives."**

Sensitivity line present: without F3 and F7 the scores are stor 5, db 5, net
6 and dbhost 4, so the line reads **"Without the timing features (F3, F7) the
leading candidate would be mb-net-sw01 …"**.

MB-009 (CRITICAL) does not make mb-db-01 the leading candidate (BA MB-4.3).

## 7. Evidence

| Candidate | Supporting | Conflicting |
|---|---|---|
| mb-stor-01 (T1) | F1; F2 (dbhost, db, accounts, payments, gw, app); F3 (09:00:00); P: every dependant started later (MB-003 09:01:30, MB-004 09:02, MB-008 09:04, MB-010 09:04:30, MB-011 09:05, MB-014 09:06) | C1 (read latency is symptom-type); C2 (only stor-mon); C4 db (explains accounts, payments, gw, app) and net (explains all 6); C7 (CRITICAL on mb-db-01, MB-009); **C10** (MB-006 array-health OK at 09:03 while the latency episode is open; see the note); C12 (xa-lab-srv99, MB-018) |
| mb-stor-01 (T2 adds) | R: MB-020 at 09:20, before dbhost 09:21, db 09:22 and 09:22:30, gw 09:24, app 09:25; accounts and payments have no recovery yet | — |
| mb-db-01 | F2, F4 (resource_exhaustion), F6 | C2 (only db-mon); C4 (stor and net explain accounts, payments, gw, app); depends on the leading candidate |
| mb-net-sw01 (T1) | F1; F2 (6) | C2 (only net-mon); C3 (dbhost, db and accounts started earlier); C4 (stor explains the same 6; db explains 4); C7 |
| mb-net-sw01 (T2 adds) | — | C6: no recovery, while its dependants dbhost (MB-021), db (MB-022, MB-023), gw (MB-024) and app (MB-025) recovered; and MB-026 (09:23) continues the problem |

**Note on C10, an oracle self-check that QA must resolve with the Architect.**
C10 as written requires the healthy signal to fall inside c's problem
*activity interval*. For mb-stor-01 at T1 that interval is [09:00:00,
09:01:00], and MB-006 is at 09:03:00, which is outside it. The intended
reading is "while c's episode is open" (from the first problem until a
recovery event, or until as_of). **Architect ruling for v2.1:** C10 uses the
open-episode interval [first problem, first recovery event or as_of]. Under
that reading MB-006 produces C10 at T1 and at T2 (MB-020 is at 09:20). The
same wording is fixed in correlation-strategy C10 (section 4).

## 8. Explanation, impact, missing information, tiers, totals

### Explanation (S-MB)
- Rule 1, rule-set version, inputs: max severity CRITICAL, MB-009, db-mon.
- Counterfactual: "Without a CRITICAL alert this situation would be MONITOR:
  no group has MAJOR or higher from 2 sources."
- Leading candidate's group: "mb-stor-01: MAJOR from 1 source (stor-mon);
  Rule 2 needs 2 sources."
- Suggested first contact (INFERRED, pending D17): XA Storage Team
  (oncall-xa-storage), then XA Database Team (oncall-xa-database), then XA
  Network Team (oncall-xa-network). "CMON sends nothing."
- At T2: the recommendation is still CALL, and each episode's recovery state
  is shown next to it.
- Batch (MONITOR): "Would become CALL ADMINISTRATOR with a CRITICAL alert, or
  MAJOR or higher from 2 sources."

### Customer impact
UNKNOWN, with the basis "no business_txn_failure_rate on any problem alert of
APP-XA-MB components", plus an INFERRED customer-facing note. With
V-IMPACT-HI: OBSERVED, MB-014, field `business_txn_failure_rate`, value 12,
threshold 5. With V-IMPACT-LO: "No impact observed in business_txn_failure_rate
(0.5, threshold 5); overall customer impact UNKNOWN".

### Missing information

| Situation | T1 | T2 |
|---|---|---|
| S-MB | M1 xa-lab-srv99 (MB-018); M2 mb-svc-auth unmonitored (dependency of mb-gw-01); M4 APP-XA-MB; M9 mb-svc-accounts has no owner or on-call; M11 MB-006 recovery with no matching problem | All T1 items, plus: M3 svc-mon on mb-svc-accounts and mb-svc-payments (last 09:05, expected every 10 min); M5 accounts, payments and net (no recovery; quiet since 09:04, 09:04:30 and 09:23); M6 db/pool second-source confirmation |
| batch | "No gaps detected against the configured checks" | M5 (no recovery; quiet since 09:02:10) |
| lab | M1s (not in XA-CAT-1) | M1s; M5 (since 09:05:10) |
| bk | M8 APP-XA-BKP has no dictionary | M8 (no M5, because INFO) |
| XB db | M8 APP-XB-CS has no dictionary | M8 |
| XB stor | M1s (not in XB-CAT-1) | M1s; M5 (since 09:03) |

### Review tiers (T1 and T2)

| Situation | Tier | Reasons |
|---|---|---|
| S-MB | C | CRITICAL MB-009; CALL; TIER1 at ≥ MAJOR; conflict signal 3 (CALL and MONITOR groups) |
| batch | **A** | All tier A conditions hold: ≤ WARNING, MONITOR, one episode, matched condition filesystem_usage, TIER3, no M1/M2/M3, no conflict, 1 alert ≤ burst threshold |
| lab | B | criticality UNKNOWN below MAJOR |
| bk | B | condition not matched (no dictionary) |
| XB db | B | condition not matched |
| XB stor | C | criticality UNKNOWN at MAJOR (D4) |

Review effort at T1 (synthetic test result): XA 19 alerts → 16 (S-MB, every
alert) + 1 (batch, group review) + 1 + 1 = 19 actions. **No saving on this
scenario.** The saving question is the sponsor decision on distinct-evidence
review (BA-17).

### Totals (per country; no cross-country sum)

| | Alerts | Problem | Recovery | Problem groups | Recovery groups | Duplicates | Situations | CALL groups | CALL situations |
|---|---|---|---|---|---|---|---|---|---|
| XA T1 | 19 | 18 | 1 | 12 | 1 | 6 | 4 | 1 | 1 |
| XB T1 | 2 | 2 | 0 | 2 | 0 | 0 | 2 | 0 | 0 |
| XA T2 | 26 | 19 | 7 | 13 | 7 | 6 | 4 | 1 | 1 |
| XB T2 | 3 | 2 | 1 | 2 | 1 | 0 | 2 | 0 | 0 |

## 9. Variants (T1 unless stated)

| Variant | Expected |
|---|---|
| V-NET | Leading **mb-net-sw01** 8 (F1 3, F2 3, F3 2). db 5, dbhost 3 (MBN-4 has no condition in DICT-XA-MB: F4 0, M7), accounts 1, payments 1, gw 0, app −1. No alternative ("No alternative candidate under the configured rules"). Wording moderate (C2, C7, C12; no C4, because mb-db-01 is not an alternative here). No sensitivity line. MB-006 is its own situation (mb-stor-01 has no problem episode). First contact XA Network Team. |
| V-DB | Leading **mb-db-01** 10 (3, 3, 2, 1, 0, 1, 0). accounts 1, payments 1 (tie broken by resource ID), gw 0, app −1. No alternative. Wording moderate (C2). |
| V-CAT | mb-stor-01 is a separate situation (with MB-006). In S-MB: **mb-db-01 7** (F3 applies: 09:02:00 is within 60 s of 09:01:30), dbhost 6 (alternative), net 4 (alternative, F1, F7), accounts 1, payments 1, gw 0, app −1. Margin 1, moderate. Sensitivity line: without timing, net 6 leads. The report cites XA-CAT-2. |
| V-NOCONFLICT | Ranking unchanged. mb-stor-01 loses only C10. No M11. S-MB has 9 groups at T1. |
| V-SILENT (T2) | stor/latency RECOVERY_DETECTED, blockers "stor-mon not reporting since 09:21 (expected every 1 min)" (coverage gap and current). M3 for stor-mon in S-MB and in bk. |
| V-RECUR (T2) | MBR-1 forms a new stor group in the same episode (gap 10 min). Episode ONGOING, flap_count 1, not validated. |
| V-UNHEALTHY (T2) | stor/latency RECOVERY_DETECTED, blocker "unhealthy check from stor-mon at 09:30". Conflict signal 4. |
| V-NEGATION (T2) | MBX-1 is UNCLASSIFIED ("not" next to a recovery phrase), treated as PROBLEM. It forms a new db/pool group in the same episode, so the episode returns to ONGOING with flap 1. That group is CALL (Rule 1). Tier C. |
| V-IMPACT-HI | Customer impact OBSERVED (MB-014). S-MB tier reason "customer-impact evidence observed". |
| V-RENAME / V-SHUFFLE / V-IDS / V-SHIFT / V-SWAP | The same conclusions, transformed. Under V-RENAME, a fully tied pair ordered by resource ID (accounts and payments) may swap if the renaming changes their alphabetical order. |

## 10. Differences from the BA oracle, with reasons

| BA oracle item | This oracle | Reason |
|---|---|---|
| O-4: alternatives = mb-net-sw01 only; mb-db-01 a symptom | Alternatives = mb-db-01 (rank 2) and mb-net-sw01 (rank 3) | The Architect's rule shows a dependant that scores within 2 of the leading candidate as an alternative, labelled "may be its symptom or an independent fault". The CRITICAL connection-pool exhaustion is a plausible independent cause, so showing it is safer. |
| O-1 note: recovery-in-own-group "if REC-8 adopted" | Adopted: every recovery is in a recovery group | BA-07 accepted |
| O-8 T1 | Adds M1 xa-lab-srv99, M2 mb-svc-auth and M11 MB-006 at T1 | MB-006 exists at T1. auth is unmonitored in this scenario on purpose. |
| H-10 / V-NOCONFLICT "none found" | Only the C10 item disappears | C1, C2, C4 and C7 come from other data (section 7 of the scenario) |
| V-CAT: leading mb-dbhost-01 | Leading mb-db-01 (7) against dbhost (6) | db starts 30 s after dbhost, which is inside the 60 s tolerance, so both get F3. db also has F4 and F6. BA proposed a 30 s tolerance with the same inclusive result. Unresolved; see the response file. |
| V-NET: MB-006 shown as evidence that storage is healthy | MB-006 is its own situation (recovery with no matching problem) | There is no generic rule that attaches a healthy signal on an unaffected component to a situation. Proposed as a later enhancement. |
| MB-6.1 counts | Same | — |
