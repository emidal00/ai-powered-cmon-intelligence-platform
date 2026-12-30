# QA result: the Owner's Mobile Banking demonstration (DM-1 to DM-9, DM-G) against sealed key v2

Lara (QA). Run on 2026-12-23. **Synthetic test result.**

## Run details

| Item | Value |
|---|---|
| Commit | `c68a9f3`, branch `claude/gracious-ride-srn1fm`. Fresh clone and venv |
| Fixture | `docs/next-phase/vision-alignment/demo/` (aef7c31), 17 files. Their SHA-256 values are kept with my run files |
| Key | `vd_answer_key_v2.txt`, SHA-256 `f9ba1937…1a54d`, sealed and committed (c68a9f3) before this run |
| Not read before or during the run | Tala's raw output (`vd_run.txt`) and Adam's §4.3 |
| Commands | `run_demo.py` under a network guard (socket `connect`, `create_connection` and `urlopen` replaced by functions that raise). Then my own full extraction (`analyse` + `render_report_text` + `report_to_dict`), my own determinism check, and an edge-provenance check |
| Network attempts | **0** |
| `run_demo.py` | Exit 0, 188 lines, SHA-256 `4f87f3ae…d43b` |

## Expected (key v2) versus actual (my run)

| Key item | Expected | Actual | Result |
|---|---|---|---|
| Totals | 26 alerts; 20 problem; 14 problem groups; 6 recovery groups; 6 duplicates; 4 situations | `26 alerts (20 problem, 6 recovery) -> 14 problem groups, 6 recovery groups, 6 duplicates; 4 situations (2 correlated)` | PASS |
| K-3 S-MAIN XA:VD-01 | 15 alerts: VD-01, 02, 03, 04, 07–12, 14, 15, 16, 25, 26; components stor01, db01, xfer01, gw01, mq01, stmt01 | Identical | PASS |
| K-3 links | 8 links in S-MAIN plus 1 in S-CRM, using 6 distinct DOCUMENTED edges | 9 links; edges crm01→crmvm01, db01→stor01, gw01→stmt01, gw01→xfer01, xfer01→mq01, xfer01→db01; **not in catalogue: 0** | PASS |
| K-3 layers and sources | At least 4 layers; at least 3 sources | Under Abd's Q-1 mapping: API (gw01), microservice (xfer01, stmt01), middleware (mq01), database (db01), storage (stor01) = **5**. The demo prints categories (4). Sources: 4 | PASS |
| K-3/K-4 other situations | XA:VD-17 (VD-05, VD-17..24); XA:VD-13; XA:VD-06 | Identical. XA:VD-06 and XA:VD-13 show "No related events … under rules L1-L3" | PASS |
| K-4 reasons | Unmapped → M1/M1s: IMPLEMENTED. Mapped no-path and off-flow reasons: NEEDS DEVELOPMENT | As keyed; run_demo: "Exclusion reasons … not produced" | PASS (partly NEEDS DEVELOPMENT, as keyed) |
| K-3b VA-2 set | stmt01 leaves S-MAIN | Not produced (flows not read) | NOT TESTED (NEEDS DEVELOPMENT) |
| K-5 scores and roles | stor01 9 (3,3,2,1,0,0,0) leading; db01 3 probable symptom; mq01 3 alternative (F7 −2); stmt01 2 alternative (F7 −2); xfer01 1; gw01 0 | Identical, point by point | PASS |
| K-5 wording and evidence | "moderate rule support; check the alternatives"; conflicting evidence C2, C4 (mq01; stmt01), C7, C12; supporting P and R; no sensitivity line | "6 supporting, 5 conflicting": exactly these; "Without the timing" appears 0 times | PASS |
| K-5 close candidates (Abd Q-5: close = the alternative role) | mq01 and stmt01 | Both shown as alternatives with per-feature why-not lines | PASS. The ordered "evidence that would separate them" list (IS-1): NEEDS DEVELOPMENT |
| K-5 S-CRM | crmvm01 7 leading, crm01 1, C9 | Identical | PASS |
| K-5 recommendation | S-MAIN CALL (Rule 1; CRITICAL VD-04, VD-07..12) | Identical | PASS |
| K-6 blind spot | Estate findings: NEEDS DEVELOPMENT (Abd Q-6: all of DM-6). Incident-time M2 vm01 | M2 vm01 present. **Also M2 hci01 in S-CRM**: "xa-vd-hci01, a direct provider of xa-vd-crmvm01, is not monitored (monitored_by is empty …)" | PASS for the built part. **Key error:** I wrote "no M2 for hci01"; the engine follows the M2 rule. So the blind spot on hci01 is already surfaced at incident time today, though not as a CONFIRMED GAP finding |
| K-7 noise (amended to Abd's Q-7 units) | Duplicates 6 alerts; repetitive 0 episodes; flapping 1 episode (total flap count 3); cascading 4 problem groups (db01, xfer01, gw01 in S-MAIN; crm01 in S-CRM). My key counted cascading as 10 alerts; that was a unit difference, now amended | `duplicates 6`; crmvm01 `flap count 3, flapping True`; stor01 flap count 0; probable-symptom roles db01, xfer01, gw01 and crm01, each with 1 problem group | PASS. Summary line and non-actionable label: NEEDS DEVELOPMENT |
| K-8 headings and labels | 9 R9.11 headings in order; one statement label each | Identical | PASS. One delivery label per line (Q-8) applies to the demonstration document, not the engine. Next checks: NEEDS DEVELOPMENT |
| K-9 S-MAIN missing information | M1; M2 vm01; M5 db01, xfer01, stmt01; M6 stor01 and mq01; M7 mq01, stmt01; no M3, M4, M8–M11 | All present; none of the excluded items appears | PASS (see VD-F1) |
| K-9 S-CRM missing information | M1, M5 crm01, M8 | Those, **plus** M2 hci01 and M6 crmvm01 | **Key errors (2 items I missed)**; the engine is correct |
| K-9 S-FRAUD | M7, M5 | Those, **plus M4** (no impact field in this situation) | **Key error**; the engine is correct (M4 is evaluated per situation) |
| K-9 S-UNM | M1s | M1s **plus M5** | **Key error**; the engine is correct |
| K-9 incomplete knowledge (Abd Q-9, Q-10) | fraud01: not linked; MISSING relationship NEEDS DEVELOPMENT; no INFERRED suggestion (no planted history); unmapped IP: M1 IMPLEMENTED, MISSING KNOWLEDGE NEEDS DEVELOPMENT | As keyed | PASS |
| K-9 invented edges | 0 | 0 | PASS |
| K-10 determinism (Q-12: byte-identical with fixed `as_of`) | Identical | Mine: text SHA-256 identical in **6 of 6** (5 seeded shuffles plus reversed); run_demo: 5 of 5 | PASS |
| K-11 VD-V1 (not blind) | {gw01, mq01, stmt01} as XA:VD-07, and {stor01} | Identical, plus M2 lines for silent providers (Q-13: the split is shown with its M-item) | PASS (not blind) |
| K-1 facts (Q-2, Q-3) | Per-line citation; purpose "Not in supplied knowledge" | Facts cite XA-CAT-1; purpose "not produced by today's engine" | PASS for the built part |
| K-2 (Q-4: function named in the narrative) | Path edges DOCUMENTED; flow matching: NEEDS DEVELOPMENT | As keyed | PASS |

**Summary.**
- Every membership set, score, role, conflict item, recommendation, noise count (in Abd's units) and edge matched the sealed key.
- **5 differences, all in the engine's favour.** They are missing-information items I failed to derive: M2 hci01 and M6 crmvm01 in S-CRM, M4 in S-FRAUD, and M5 in S-UNM. They are reported as key errors; the key is not re-opened.
- Nothing the key expected was missing from the output.

**Amendment note (Abd §7, 34b8f82; recorded here, key unchanged):**
- Q-1 makes the layer count 5.
- Q-7 changes the cascading unit to problem groups (4), not alerts (10). Duplicate, repetitive and flapping are unchanged.
- Q-5: "close" means the alternative role.
- Q-6 and Q-9/Q-10 move all of DM-6, the MISSING-relationship status and the INFERRED suggestion to NEEDS DEVELOPMENT, which matches my key's labels.
- Q-8 and Q-12 apply as keyed.
- Q-11: mocks show expected values from my key, marked "expected".

**Delivery labels, from my run:**
- IMPLEMENTED (reproduced): situation membership and links, unmapped and no-path separation, ranking with evidence, recommendation, M-items including incident-time blind spots (M2 hci01 and vm01), duplicates, flapping, cascading roles, headings and labels, 0 invented edges, determinism.
- NEEDS DEVELOPMENT, confirmed absent from the output: purpose and layer view; function and flow scope; edge status; mapped or off-flow exclusion reasons; DM-6 `assessment_class` findings; the summary line; the non-actionable label; Next checks.
- FUTURE AI: nothing required.

## Findings

- **VD-F1 (Low; Omar for the wording, Abd for the rule).** The M6 blockers say "stor-mon not reporting since no report on record (expected every 15 min)", and the same for mq-mon and infra-mon. But stor-mon sent alerts on stor01 at 09:00, 09:06 and 09:14 (VD-01, VD-16, VD-26), so "no report on record" is false as worded. The engine appears to count only heartbeats as reports for R1.17 V2. **Question for Abd:** does an alert count as a report for V2? If not, the text should say "no heartbeat on record"; if it does, the blocker is wrong. The recommendation is not affected.
- **Process (mine).** A hand-derived key missed low-salience M-items. I am adding a per-situation M1–M11 checklist to the key template, before the unseen-scenario work.

## Tala's KB comparison: planted causes confirmed against my keys and oracle

I checked only the two asserted causes; I did not read Tala's worktree.

- **xa-vd-stor01 (VD): CONFIRMED.**
  - Rank 1 in my sealed key v2, K-5: score 9, margin 6.
  - It is the fault the spec designed: VD-01 is the first problem, at 09:00:00.
  - My run reproduces rank 1.
- **mb-stor-01 (XA mobile): CONFIRMED for the base scenario only (T1/T2).**
  - My oracle (`qa-oracle/mobile-banking-oracle.md`, table at line 127) gives mb-stor-01 rank 1 with score 7, margin 2, wording "moderate".
  - The oracle also records a **sensitivity line**: without F3 and F7, the leader would be mb-net-sw01. The rank-1 result therefore depends on the timing features.
  - In the variants, the planted or leading cause differs:
    - V-NET: mb-net-sw01;
    - V-DB: mb-db-01;
    - V-CAT: mb-stor-01 is a separate situation.
  - Any KB-value claim should name the snapshot and variant.
  - "Without KB" has no catalogue, so no ranking exists. The comparison should say "not available without KB", not "wrong".

Lara (QA)
