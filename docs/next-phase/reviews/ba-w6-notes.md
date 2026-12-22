# BA W6 notes: final wording of requirements and analyst flow (v2.1)

| | |
|---|---|
| Author | Abd (Business Analyst), `requirements-analyst` agent |
| Date | 2026-12-22 |
| Input | [architect-response.md](architect-response.md) (Adam), [qa-design-review.md](qa-design-review.md) (Lara), [../open-decisions.md](../open-decisions.md), [../sprint-plan.md](../sprint-plan.md) v2.1, [../correlation-strategy.md](../correlation-strategy.md), [../demonstration-scenario.md](../demonstration-scenario.md), Lara's ledger questions on [../../project-board.md](../../project-board.md), current `src/cmon/workflow.py` (read only) |
| Not read | `qa-oracle/` (QA only) |
| Files changed | [../requirements.md](../requirements.md), [../analyst-flow.md](../analyst-flow.md), this file |
| Independence | Written without coordinating with Adam or Lara during W6. Nothing here records their agreement. |

## 1. Counts

**v2.1 items marked "(v2.1, Architect, pending BA)": 35** (34 R11 rows plus
the analyst-flow v2.1 note).

| Result | Count | Items |
|---|---|---|
| Agreed as written | 11 | R1.14 (amended), R1.18, R3.11, R7.11, R4.10, R8.10, R10.3 (amended), R10.6, R10.7, R10.8, R6.4 |
| Agreed with reworded or clarified text (same intent) | 24 | R1.16, R1.17, R1.19, R1.20, R1.21, R2.7, R3.12, R3.13, R3.14, R3.15, R3.16, R7.8, R7.9, R7.10, R4.8, R4.9, R8.9, R8.11, R9.8, R9.9, R9.10, R9.11, R10.9, analyst-flow note (merged into the body) |
| Disputed ("Abd disagrees") | 0 | — |

Every one of the 35 now carries "(v2.1, agreed by Abd)". I dispute none of the
criteria. My remaining reservations are about design choices (section 4,
D-2 and D-4). They do not change any criterion in this delivery.

**Earlier rows (v1 and v2), changed so that no two active rows conflict:**

| Result | Count | Items |
|---|---|---|
| Reworded | 48 | R1.1–R1.9, R1.13, R1.15; R2.1, R2.2, R2.4, R2.5; R3.1–R3.6, R3.8–R3.10; R4.2, R4.6; R5.2 (deferred); R6.1, R6.3; R7.1, R7.2, R7.4, R7.5, R7.6; R8.1–R8.8; R9.1, R9.3, R9.4, R9.6; R10.2, R10.4 |
| Withdrawn (ID kept) | 6 | R1.11 (superseded by R1.17), R1.12 (by R1.19), R1.14 original wording (by R1.14 amended), R4.3 (by R9.9), R9.5 (by R9.9), R10.3 original wording (by R10.3 amended) |
| Deferred (not in this delivery) | 4 | R4.5 (K1), R5.1, R5.2, R5.3 (feedback) |
| Unchanged | 15 | R1.10, R2.3, R2.6, R3.7, R4.1, R4.4, R4.7, R5.4, R6.2, R7.3, R7.7, R9.2, R9.7, R10.1, R10.5 (R5.4 still applies) |

72 earlier rows in total. R5.2 is counted as both reworded and deferred.

**New criteria (W6): 5.** R2.8 refused actions, R2.9 same-person rule,
R3.17 new evidence while pending approval, R3.18 operator wording, R9.12
missing information by situation type.

No ID was renumbered or deleted.

## 2. What changed and why

### 2.1 Lara's points routed to the BA (QA-D-20 and her open questions)

| Point | Resolution | Where |
|---|---|---|
| R1.6 not passable (needed a ledger "in Sprint 1") | The ledger is now in this delivery. The states and transitions are written into the row. Recording applies to episodes whose groups belong to an open record, one `lifecycle_changed` per new transition. | R1.6 |
| R3.1 not passable | Applies to situations in the report and to records in the UI and API. Operator tier text. Each reason names a rule and its alert IDs or M-codes. | R3.1 |
| R3.4 not passable; signal list external | Enforcement is in this delivery. Group review refused, submit refused with the unreviewed IDs. Signals 1–5 are written inline. Signal 6 is deferred with feedback. | R3.4 |
| R4.2 "blind-spot report" (B-14, not in delivery) | The blind-spot report is removed from the criterion (deferred, B-14). What remains: UNKNOWN application and criticality, M1s and M1. | R4.2 |
| R4.6 "seven questions" against ten | Replaced by the nine fixed headings of R9.11, written inline. Runbook steps (K1) deferred. | R4.6, R9.11 |
| R8.6 no defined check | The demonstration-scenario section 7 check is written into the row, and the withdrawn JO variants V1/V2 are replaced by V-NET, V-DB and V-CAT. | R8.6 |
| "One condition" for tier A (QA-D-12) | Every problem alert matched the same dictionary condition ID. An unmatched condition (class `unknown`) gives tier B. Lara's recommendation, adopted by Adam, confirmed. | R3.14 |
| Flap counting (QA-D-08) | A cycle is a problem run followed by a linked recovery, counted once at its first recovery. Flapping = at least 3 cycles with recovery time in `[as_of − 60 min, as_of]`, over all episodes of the same key and condition. A run that has not recovered is not a cycle. Worked example with both sides of the window. | R1.20 |
| Conflict signal 4 (QA-D-24) | "Has not cleared": no recovery from that source after its last problem, no `healthy=True` check from it after `recovery_at`, and not stateless. Also: any `healthy=False` check after `recovery_at`. A new problem after the recovery is a recurrence (signal 2), not signal 4. | R3.4, analyst-flow section 3 |
| Do M-items apply to unmapped, INFO and single-group situations? (QA-D-11) | Yes. Every generator is evaluated for every situation, and its own condition decides. I did not change any generator; R9.12 states what Adam's narrowed generators produce for each situation type, so the oracle and the code can be checked against one table. | R9.12 |

**Clarification for Adam (no design change intended).** Sprint-plan I-7
writes "the cycles (recurrences + 1) whose recoveries fall in the window".
For P-R-P-R-P that formula gives 3, but only 2 cycles have a recovery. R1.20
counts completed cycles (2, not flapping; the record is tier C anyway through
signal 2). Please align the I-7 wording, or tell me if you meant otherwise.

### 2.2 Adam's routed items

- **R11 criteria:** all reviewed. The rows that cited other documents for
  behaviour (R1.17, R3.14, R4.8, R9.11) now state the rule inline, and cite
  other documents only for parameter values (BA-03, as Adam proposed).
- **Analyst-flow v2.1 note:** accepted and merged into the body, so the page
  no longer says "where they differ, the note applies". Changes:
  - tier table rewritten to the I-10 rules;
  - conflict signals 1–5 as in R3.4;
  - the flow diagram no longer has CLOSED, shows the call at any status,
    blocks approval when new alerts arrive, and adds follow-up complete;
  - the JO example is replaced by a layout illustration on invented hosts
    outside the demonstration, so it cannot act as an answer key;
  - the effect table is withdrawn.
- **R3.15 approval view:** the final list has 14 elements. It merges my
  REV-8 with Adam's list and adds: the call placed (SD-1), accepted and
  rejected correlated groups (COR-5), alerts added since submission (C3), and
  earlier submissions and return comments.
- **R4.2 and R4.6 (from QA-D-20):** see 2.1.

### 2.3 Lara's ledger questions

**(a) C3: a new alert joins a record pending approval. Must it be reviewed
before approval?** **Yes.** An approver must not approve evidence that no
analyst has looked at. Approval is refused and names the new alert IDs. The
refusal is logged. Return stays possible. The analyst reviews the new alerts
under the current tier and resubmits. A call is never blocked. This applies
to any new alert, not only one that raises the tier. (R3.17; R3.8 for DRAFT
and RETURNED.)

*Implementation note for Omar:* today `update_briefing` maps new alerts into
an incident's groups while it is PENDING_APPROVAL, and `decide` still allows
approval. R3.17 needs `decide(approve=True)` to check for alerts not reviewed
since the last `submitted` entry.

**(b) QA-HIS-06: which name variants count as the same person?** Omar's
implementation is accepted as the requirement for the prototype: NFKC, then
removal of Unicode Cc/Cf characters, then whitespace collapse and trim, then
lower-case. Examples of same and different are in R2.9. Two points go beyond
what is implemented today:
1. **Scope of the rule.** The approver must differ from the opener **and from
   every analyst who submitted any version** of the record. `workflow.py`
   checks only the latest submitter (`submitted_by`) and the opener. Case: X
   submits, Y returns, Z resubmits, X approves. Today that is allowed. Under
   R2.9 it is refused, because X wrote the decision being approved. *Omar:*
   small change; *Lara:* add the case.
2. **Known limit, stated honestly.** NFKC does not fold diacritics or
   cross-script look-alikes (for example a Cyrillic "а" in place of a Latin
   "a"). More importantly, typed names are not authentication: anyone can type
   any name. Four-eyes on typed names prevents accidental self-approval only.
   Real enforcement needs SSO identities (production track). I am not asking
   for confusable folding in the prototype, because it would add complexity
   without closing the real gap.

**(c) R2.1: should refused actions other than four-eyes be logged?** **Only
the governance-relevant ones** (R2.8):
- **Logged:** four-eyes violations; actions or reads outside the country
  scope; attempts to change or delete ledger entries; approval refused because
  of new evidence (C3). Floods are limited the same way the ledger-change
  refusals are today: one entry per record per interval, with a count.
- **Not logged, shown to the user:** a missing override reason, a missing
  return comment, submit before review, a stale group review, group review on
  tier C, unknown IDs, text too long, and an action not allowed in the current
  status.

Reason: the ledger is the decision record, not an application log. Typing
mistakes record no decision and would bury the entries an approver must find,
the same argument as BA-11. The successful action that follows carries the
record.

### 2.4 Sponsor short list: criteria written against the defaults

| SD | Default used | Criteria marked "depends on SD-n" |
|---|---|---|
| SD-1 CMON never gates a call | `record_call` at any status, never changes status | R3.12, R3.15 (element 12), R3.17 (call never blocked), analyst-flow sections 1, 4 |
| SD-2 tier C one by one | No distinct-evidence review | R3.4, analyst-flow section 2 |
| SD-3 recovered CRITICAL keeps CALL | Recovery shown next to CALL, never changes it | R1.5, R9.8 |
| SD-4 decision record, no closure | No CLOSED, optional follow-up complete | R1.9, R3.16, out-of-scope list, analyst-flow section 4 |
| SD-5 suggested first contact | INFERRED, "(pending D17)", "CMON sends nothing" | R9.3, R9.8 |

If the sponsor rejects a default, I rewrite the marked criteria. R1.9 already
states the wording that would return under SD-4.

### 2.5 Effects on QA scenarios (for Lara)

- **QA-CON-04** (tier A, analyst picks CALL → tier C) conflicts with R3.13 /
  R3.5: an upgrade needs a reason but does **not** force tier C. QA-HIS-07 in
  the design review has the same expectation. Both need updating.
- **QA-REC-10** (close without reason) no longer applies while SD-4's
  default holds (R1.9).
- **QA-HIS-06**: add the "earlier submitter approves" case and the
  NFKC/zero-width/no-break-space examples from R2.9. The different-person
  examples document the known limit.
- **R4.3 and R9.5** are withdrawn in favour of R9.9. Re-map QA-FAC-06 and
  anything citing them.
- Sprint-plan section 4 maps R4.3 to Dev-1 step 1. It is now covered by R9.9
  (Dev-2, step 5).

## 3. Positions on the unresolved disagreements (architect-response section 3)

| # | Topic | Position | Reasoning |
|---|---|---|---|
| D-1 | Hop limit: 4 (BA) against 2 (Architect) | **Concede** | L3 lets one intermediate be silent, and linking is transitive through alerting components. My real concern, a missed chain through silent components, is covered by M2 (unmonitored provider) and by Lara's held-out case with two silent intermediates. A wrong merge hides a second fault, which is worse at 3 a.m. than a missed link that M2 flags. I accept 2 for this delivery. Backlog suggestion: report "near miss: X and Y are 3 hops apart, not linked (limit 2)". |
| D-2 | Lexicographic ranking (BA) against additive scoring (Architect) | **Compromise**: concede the method, keep the operator concern | Additive scoring with F7, printed points and the sensitivity line meets my main aims: no hidden logic, and timing visible. I accept 60 s tolerance and mb-db-01 shown as an alternative (showing more alternatives is safe). The open concern is the V-CAT pattern: a downstream CRITICAL database leads its quieter upstream host that started 30 s earlier. F2 is capped at 3, so the host's wider reach does not count, and severity (F6) and the class hint (F4) decide. Both are shown within 2 points and both teams are listed, so the operator is not misled. **Proposed compromise** (Adam to decide; not required for this delivery): a conflicting item on the leading candidate, "depends on alternative X, whose problem started earlier", so the analyst sees the symptom possibility without changing scores. Weights stay with the sponsor under D18. |
| D-3 | Label for reference-data lookups | **Maintain** (adopted by Adam) | An approved, versioned lookup is DERIVED and cites its version. INFERRED is kept for statements that go beyond the data. Otherwise almost every line is INFERRED and the label stops warning about real guesses. Written into R3.6. Lara still needs to confirm she can test correlation-strategy section 8 as a table. |
| D-4 | Shared infrastructure: refuse or flag | **Compromise**: flag for this delivery (Architect's ruling), plus one operator safeguard proposed for the backlog | Refusing links would hide real shared-storage faults. But in Lara's CE-8, both application databases become probable symptoms, so only the storage team is suggested. A real CRITICAL application fault could then wait for the wrong team. Tier C and C5 make the risk visible, and the analyst sees every group. **Proposed for the backlog:** when the shared-infrastructure observation fires, list the highest-ranked component of each application with its owner, so the analyst can call both teams. Lara's held-out "SAN is noise" variant should measure the cost. |
| D-5 | H-10 (V-NOCONFLICT should give "none found") | **Concede** | Adam is right. C1, C2, C4, C7 and C12 come from other data. Making them disappear would need scenario logic, which H-1 forbids. The modified H-10 (removing MB-006 removes exactly C10 and nothing else changes in the ranking) is the better test of "conflicts come from data". |
| D-6 | Healthy signal on an unaffected provider (V-NET) | **Concede** for this delivery; backlog item agreed | MB-006 stays visible as an unlinked recovery with M11, so no evidence is lost. Showing provider health as context ("storage reported healthy during the network fault") would help rule out a team quickly. I support Adam's backlog item. |

## 4. New items and open questions

1. **New alerts after approval.** R3.17 covers pending approval and R3.8
   covers DRAFT and RETURNED. For an APPROVED record, the approved decision
   must stay unchanged in the ledger. Whether new evidence should reopen it,
   or only show "N alerts after approval, not covered by this decision", is
   not decided. It touches SD-4. **Open; for Adam and, if it reopens the
   record, the sponsor.**
2. **New related groups after opening.** A record's group set is fixed when it
   is opened (`open_from_situation`). If a new group later joins the
   situation, it is not in the record. Should the record show "new related
   group, not in this record", with an option to add it? **Open; for Adam.**
   I do not want to guess the workflow.
3. **Where a cross-country `access_denied` is logged** (actor's chain or
   target's chain). The criterion only requires that it is logged and that
   the response equals an unknown ID. **For Adam.**
4. **Sponsor confirmation of the tier A list (D3).** As BA I confirm the
   R3.14 list. The sponsor still has to confirm it, and the output carries
   "(pending D3 confirmation)".
5. **Negation "anywhere in the title"** (R1.16) also makes titles such as
   "No errors, back to normal" UNCLASSIFIED, which means a problem. I accept
   this, because the error is on the safe side and is flagged. Lara may want
   a test for it.
6. **Documents owned by others that still say "pending BA":** README.md
   rows for requirements.md and analyst-flow.md, ADR-004 and adr/README.md
   (D3 list), and architect-response.md's abbreviation table. I have not
   edited them. Zain or Adam should update them.

## 5. Items that need the sponsor

No new sponsor decision comes from W6. These still stand:
- **SD-1 to SD-5**, unchanged. The criteria are written against the defaults.
- **D3**, confirmation of the tier A list (BA confirmed).
- **SD-2 matters most for value.** The design-time recount shows no saving
  from tiers on the demonstration. Without distinct-evidence review, the
  sponsor should expect the review-effort gain to come from grouping and
  correlation, not from tiers.
- If item 4.1 (reopening an approved record) is decided as "reopen", that
  needs the sponsor because it touches SD-4.

Abd (Business Analyst)

## 6. W6b addendum: Architect's rulings on Omar's phase-2 choices (sprint-plan 9.4)

Rows changed in requirements.md are marked "(W6b)". No ID was renumbered.

| Ruling | Effect on criteria | Rows |
|---|---|---|
| O-1 (legacy views unscoped, disclosed exception) | Meaning changed. R10.3 (amended) now applies to country-scoped servers only and records the legacy-view exception as a **known gap** against the sponsor's API-layer segregation correction, removed in production. R10.7 and R10.9 scoped the same way so they do not fail on legacy views. New R10.10 (exact banner text, present on every unscoped view, absent on scoped views and exports) and R10.11 (no situation, intelligence report, ledger read or intelligence-record workflow on an unscoped server). A "Known gaps" section was added at the end of the file. | R10.3, R10.3 (amended), R10.7, R10.9, R10.10, R10.11 |
| O-2 (snapshot is a reference) | Meaning changed. R2.4 (c) read as "a `system_recommended` entry at every submit and approve". Now: recompute, write a new entry only if it differs, and reference it with `system_recommended_seq` and `system_recommended_hash`. | R2.4, R2.7 |
| O-3 ("k of n groups") | No change to meaning; display detail inside R4.9. | none |
| O-4 (briefing-only: one `tier_assigned`, tier C) | R2.7 already required `tier_assigned` at open; Omar's choice would have failed it. Stated explicitly so QA tests the briefing-only case. | R2.7 |
| O-5 (`review_needed`) | Meaning changed: a new ledger action. Status stays PENDING_APPROVAL; one entry per update. | R2.1, R2.7, R3.17 |
| O-6 (`"open-attempt"`, `"state"`) | Meaning changed for R2.8 (b): target chain and pseudo-record IDs. This also answers my open item 4.3 (target country's chain). | R2.8, R10.3 (amended) |
| O-7 (identical per route) | Meaning changed: R10.3 (amended) said "the same 404" everywhere; now identical status and body per route (GET 404, POST 400 "unknown incident"). | R10.3 (amended) |
| O-8 (recovery linking order, prefix rule) | No change: R1.3 already restricts the both-phrase rule to token phrases, and R1.13 already allows a problem after the recovery inside the group. | none |
| O-9 (one-condition rule) | No change: matches R3.14. | none |
| O-10 (blocker time format) | No change to meaning; display format under R1.17. | none |

Open questions from W6b:
1. **Status code for R10.11** (for Adam). The ruling says intelligence routes
   are not served unscoped but not with which status. R10.11 accepts any 4xx;
   Adam may pin 404 (route absent) or 400 (needs `--country`).
2. **Logging of `/api/state` without `?country=`** (for Adam). O-6 says "a
   refused `/api/state`" is logged as `"state"`. The current server code logs
   only a request naming another country, and R10.3 (amended) (a) says the
   missing-parameter 400 adds no ledger entry. Adam to confirm this reading.
3. **Sponsor visibility of the known gap** (for Emi, via Zain). The legacy-view
   exception does not meet her API-layer segregation correction. Adam has
   ruled it acceptable for the prototype; Emi should see it in the PR
   description and confirm she accepts it for the demonstration.

Abd (Business Analyst), W6b

## 7. W6c addendum: SD-4b follow-up review (sprint-plan 9.5)

Input: Emi's SD-4b decision (sponsor-decisions.md) and Adam's binding rules in
sprint-plan 9.5. This answers my open item 4.1 (new alerts after approval):
never reopen; a linked follow-up review when the evidence is material.

**Rows.** New section R12 in requirements.md, R12.1–R12.22, all marked
"(SD-4b, W6c)", with two worked examples (comparator cases A1–A10, store
walkthrough B). R2.1 and R2.7 reworded to add `follow_up_required`,
`follow_up_trigger`, and the `follow_up_of` and `carried_reviewed_ids` keys of
`opened`. One out-of-scope line added. analyst-flow.md section 4 gains the
follow-up path and a note separating "follow-up complete" (R3.16) from the
follow-up review. No ID was renumbered.

**Coverage of the brief.** T1–T7: R12.3–R12.9, precondition E: R12.2. Not
material: R12.10 (a)–(g), one test each. Reference data only: R12.11. DRAFT
creation, `follow_up_required` and the unchanged approved record: R12.12,
R12.1. One open follow-up and `follow_up_trigger`: R12.15 (chain: R12.16).
Carried-over reviews: R12.14. Four-eyes with `cmon-system`: R12.17, R12.18.
Country: R12.19. Export: R12.20. Older snapshots: R12.21. Determinism: R12.22.

### 7.1 Conflicts found

| # | Between | Conflict | Effect on the rows |
|---|---|---|---|
| C-1 | §9.5.1 "Not material: a lower recommendation, tier or severity" against Emi's wording "**changes** the risk, impact or recommendation" | Emi said "changes", not "raises". §9.5 treats only escalations as material. A CALL that new evidence would now make MONITOR changes the recommendation but gets no follow-up. This is probably what she meant (a de-escalation does not undo a call already made), but it is a narrowing of her words and she has not said it. | R12.10 (g) written to §9.5 and marked W6c-Q2. |
| C-2 | §9.5.2 (2) "carried alerts count as reviewed; only new alerts need review under the follow-up's own tier" against R3.8 "if the new alert raises the tier, alerts covered only by a group review must be reviewed again as the new tier requires" | In worked example B the follow-up is tier C (Full review) but XT-201 to XT-203 may have had only a group review under tier B in A. R3.8 would make the analyst re-review them; §9.5 does not. At 3 a.m. this is a real difference: a full-review record where older evidence was never looked at one by one. | R12.14 follows §9.5, and requires the follow-up to show how each carried alert was reviewed in A (individual or group, by whom, when), so the analyst can see it. W6c-Q6 asks Adam to choose. |
| C-3 | §9.5.1 precondition E (timestamp later than baseline `as_of`) against "no lost evidence" | An alert that arrives after approval with a timestamp before the baseline `as_of` (late delivery; R1.15 allows it) is evidence the approver never saw, but cannot satisfy E. Case A10: a late CRITICAL gives no trigger. The comparator already receives `new_alert_ids`, which would be the natural basis. | R12.2 (b) written to §9.5 and marked W6c-Q1. |
| C-4 | §9.5.2 (2) "the system opens the follow-up with the groups" against R4.9 (analyst accepts or rejects each correlated group when opening) and R3.15 element 13 | Nobody accepts or rejects groups on a system-opened record. A group the analyst rejected when opening A (O-3, "k of n groups") will be pulled into the follow-up if it gets post-approval alerts, and it may already be in another record. | R12.13 written to §9.5, marked W6c-Q5. |
| C-5 | §9.5.2 (3) "further triggers are appended as `follow_up_trigger`" against the comparison running on every store update | Every update is compared with the same baseline, so T1, T3 and T7 of worked example B keep firing on each update. Read literally, F1 would get a `follow_up_trigger` entry on every update, which buries the entries the approver must find (same argument as BA-11). | R12.15 writes an entry only for trigger reasons not yet recorded. W6c-Q7 asks Adam to confirm. |
| C-6 | sprint-plan 9.1 W5b-4 ("the analyst may open a follow-up record ... Increment 2") against 9.5 (system creates it, this delivery) | Superseded, but 9.1 still reads as before. | R12 states it supersedes W5b-4. Adam to tidy 9.1 (not my file). |
| C-7 | R12.1 "byte-for-byte unchanged" against entries already allowed on an APPROVED record | R3.12 (`administrator_called`), R3.16 (`follow_up_complete`), R1.6 (`lifecycle_changed`) and R2.8 (`access_denied`) can already append to an approved record. "Unchanged" therefore means: earlier entries byte-identical, status and decision unchanged, and R12 itself adds only `follow_up_required`. | Written that way in R12.1; no conflict with Emi's "preserve". |

**Four-eyes: may the original approver approve the follow-up?** My
assessment: **yes, it is acceptable under four-eyes**, and §9.5.2 (4) agrees
with CLAUDE.md ("the approver must differ from the submitting analyst") and
with R2.9. Four-eyes is about each decision having two different people, and
the follow-up is a new decision on new evidence: the analyst who submits it
and the person who approves it are still different. Forbidding the original
approver would often leave no eligible approver on a night shift, which is the
worst moment to block a decision on escalating evidence. Two points to state
honestly:
- With `cmon-system` as opener, the opener check of R2.9 removes no human, so
  the follow-up has only the submitter exclusion. That still meets the hard
  rule. R12.17 says so explicitly, and R12.18 stops a human from typing
  `cmon-system` as an actor.
- The residual risk is **self-confirmation**: the person who approved A judges
  whether new evidence changes A's outcome. That is a governance preference,
  not a four-eyes breach. It is for Emi (W6c-Q4); the rows follow §9.5 until
  she says otherwise.

### 7.2 Open questions

| # | For | Question |
|---|---|---|
| W6c-Q1 | Adam | Should precondition E use "an alert ID not in the baseline" (`new_alert_ids`) instead of "a timestamp later than the baseline `as_of`", so a late-delivered alert counts (C-3)? |
| W6c-Q2 | Emi, via Zain | Does "changes the risk, impact or recommendation" mean only increases? Today a lower recommendation, tier or severity, a recovery and a validated recovery never create a follow-up; they only show "N alerts after approval, not covered by this decision" (C-1). |
| W6c-Q3 | Adam | With a new alert present (E holds), a trigger caused only by a reference-data change (for example a catalogue raising criticality to TIER1) does fire. Intended? Read as written, one trivial repeat alert plus a catalogue change creates a follow-up. |
| W6c-Q4 | Emi, via Zain | Do you accept that the person who approved the original decision may also approve its follow-up (a different analyst must still submit it)? My recommendation: accept. |
| W6c-Q5 | Adam | Should a group rejected when A was opened, or a group already in another open record, be pulled into the follow-up (C-4)? And how does the analyst remove a group from a system-opened follow-up? |
| W6c-Q6 | Adam | Carried alerts that had only a group review in A, when the follow-up's tier is higher: count as reviewed (§9.5) or re-review as R3.8 requires (C-2)? |
| W6c-Q7 | Adam | Confirm that `follow_up_trigger` is written only for new trigger reasons, not on every update (C-5). Also: should a `follow_up_trigger` on a PENDING_APPROVAL follow-up with no new alert (for example T5 from a source going silent) block approval as R3.17 does for new alerts? R12.15 only requires it to be shown in the approval view. |
| W6c-Q8 | Adam | Is a human action typed as `cmon-system` (R12.18) logged as `access_denied` (R2.8), or only shown to the user? |
| W6c-Q9 | Adam | Should "some checks not comparable with this approval" name the triggers concerned (for example "(T5)")? It would tell the analyst what was not checked. R12.21 uses the §9.5 text as written. |
| W6c-Q10 | Adam | Operator wording: "Mark CMON follow-up complete" (R3.16) and "Follow-up review required" (R12) are easy to confuse at 3 a.m. Consider renaming one, for example "Record external follow-up reference". |

Abd (Business Analyst), W6c
