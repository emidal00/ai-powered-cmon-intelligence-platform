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
3. **Sponsor visibility of the known gap** (for Owner, via Zain). The legacy-view
   exception does not meet her API-layer segregation correction. Adam has
   ruled it acceptable for the prototype; Owner should see it in the PR
   description and confirm she accepts it for the demonstration.

Abd (Business Analyst), W6b

## 7. W6c addendum: SD-4b follow-up review (sprint-plan 9.5)

Input: Owner's SD-4b decision (sponsor-decisions.md) and Adam's binding rules in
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
| C-1 | §9.5.1 "Not material: a lower recommendation, tier or severity" against Owner's wording "**changes** the risk, impact or recommendation" | Owner said "changes", not "raises". §9.5 treats only escalations as material. A CALL that new evidence would now make MONITOR changes the recommendation but gets no follow-up. This is probably what she meant (a de-escalation does not undo a call already made), but it is a narrowing of her words and she has not said it. | R12.10 (g) written to §9.5 and marked W6c-Q2. |
| C-2 | §9.5.2 (2) "carried alerts count as reviewed; only new alerts need review under the follow-up's own tier" against R3.8 "if the new alert raises the tier, alerts covered only by a group review must be reviewed again as the new tier requires" | In worked example B the follow-up is tier C (Full review) but XT-201 to XT-203 may have had only a group review under tier B in A. R3.8 would make the analyst re-review them; §9.5 does not. At 3 a.m. this is a real difference: a full-review record where older evidence was never looked at one by one. | R12.14 follows §9.5, and requires the follow-up to show how each carried alert was reviewed in A (individual or group, by whom, when), so the analyst can see it. W6c-Q6 asks Adam to choose. |
| C-3 | §9.5.1 precondition E (timestamp later than baseline `as_of`) against "no lost evidence" | An alert that arrives after approval with a timestamp before the baseline `as_of` (late delivery; R1.15 allows it) is evidence the approver never saw, but cannot satisfy E. Case A10: a late CRITICAL gives no trigger. The comparator already receives `new_alert_ids`, which would be the natural basis. | R12.2 (b) written to §9.5 and marked W6c-Q1. |
| C-4 | §9.5.2 (2) "the system opens the follow-up with the groups" against R4.9 (analyst accepts or rejects each correlated group when opening) and R3.15 element 13 | Nobody accepts or rejects groups on a system-opened record. A group the analyst rejected when opening A (O-3, "k of n groups") will be pulled into the follow-up if it gets post-approval alerts, and it may already be in another record. | R12.13 written to §9.5, marked W6c-Q5. |
| C-5 | §9.5.2 (3) "further triggers are appended as `follow_up_trigger`" against the comparison running on every store update | Every update is compared with the same baseline, so T1, T3 and T7 of worked example B keep firing on each update. Read literally, F1 would get a `follow_up_trigger` entry on every update, which buries the entries the approver must find (same argument as BA-11). | R12.15 writes an entry only for trigger reasons not yet recorded. W6c-Q7 asks Adam to confirm. |
| C-6 | sprint-plan 9.1 W5b-4 ("the analyst may open a follow-up record ... Increment 2") against 9.5 (system creates it, this delivery) | Superseded, but 9.1 still reads as before. | R12 states it supersedes W5b-4. Adam to tidy 9.1 (not my file). |
| C-7 | R12.1 "byte-for-byte unchanged" against entries already allowed on an APPROVED record | R3.12 (`administrator_called`), R3.16 (`follow_up_complete`), R1.6 (`lifecycle_changed`) and R2.8 (`access_denied`) can already append to an approved record. "Unchanged" therefore means: earlier entries byte-identical, status and decision unchanged, and R12 itself adds only `follow_up_required`. | Written that way in R12.1; no conflict with Owner's "preserve". |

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
  not a four-eyes breach. It is for Owner (W6c-Q4); the rows follow §9.5 until
  she says otherwise.

### 7.2 Open questions

| # | For | Question |
|---|---|---|
| W6c-Q1 | Adam | Should precondition E use "an alert ID not in the baseline" (`new_alert_ids`) instead of "a timestamp later than the baseline `as_of`", so a late-delivered alert counts (C-3)? |
| W6c-Q2 | Owner, via Zain | Does "changes the risk, impact or recommendation" mean only increases? Today a lower recommendation, tier or severity, a recovery and a validated recovery never create a follow-up; they only show "N alerts after approval, not covered by this decision" (C-1). |
| W6c-Q3 | Adam | With a new alert present (E holds), a trigger caused only by a reference-data change (for example a catalogue raising criticality to TIER1) does fire. Intended? Read as written, one trivial repeat alert plus a catalogue change creates a follow-up. |
| W6c-Q4 | Owner, via Zain | Do you accept that the person who approved the original decision may also approve its follow-up (a different analyst must still submit it)? My recommendation: accept. |
| W6c-Q5 | Adam | Should a group rejected when A was opened, or a group already in another open record, be pulled into the follow-up (C-4)? And how does the analyst remove a group from a system-opened follow-up? |
| W6c-Q6 | Adam | Carried alerts that had only a group review in A, when the follow-up's tier is higher: count as reviewed (§9.5) or re-review as R3.8 requires (C-2)? |
| W6c-Q7 | Adam | Confirm that `follow_up_trigger` is written only for new trigger reasons, not on every update (C-5). Also: should a `follow_up_trigger` on a PENDING_APPROVAL follow-up with no new alert (for example T5 from a source going silent) block approval as R3.17 does for new alerts? R12.15 only requires it to be shown in the approval view. |
| W6c-Q8 | Adam | Is a human action typed as `cmon-system` (R12.18) logged as `access_denied` (R2.8), or only shown to the user? |
| W6c-Q9 | Adam | Should "some checks not comparable with this approval" name the triggers concerned (for example "(T5)")? It would tell the analyst what was not checked. R12.21 uses the §9.5 text as written. |
| W6c-Q10 | Adam | Operator wording: "Mark CMON follow-up complete" (R3.16) and "Follow-up review required" (R12) are easy to confuse at 3 a.m. Consider renaming one, for example "Record external follow-up reference". |

Abd (Business Analyst), W6c

## 8. W6d addendum: sponsor decisions SD-1 to SD-9 (sprint-plan 9.6; 9.7 pending)

Input: Owner's decisions, verbatim in sponsor-decisions.md (SD-1 to SD-5 and
SD-4b re-confirmed; then SD-7, SD-8 and SD-9 at commit cc9b793; SD-6 at commit
ace0ccc), Adam's sprint-plan 9.6, and Lara's W10 ambiguities A-1 to A-5
(qa-w10-validation.md section 12). Every changed row in requirements.md is
marked "(W6d)". No ID was renumbered. Sprint-plan 9.7 (SD-6 centralized view,
SD-7 eligibility, SD-8 triggers and thresholds) was not yet written, so those
parts are marked "pending §9.7".

### 8.1 Rows

| Topic | New rows | Reworded rows |
|---|---|---|
| SD-2 equivalence classes | R13.1–R13.12, worked example C | R3.4, R3.15 (6), analyst-flow 2, 4, 5, 6 |
| SD-3 recovered CRITICAL | R14.1–R14.16, worked example D (D1–D5) | R1.5, R9.8, R3.15 (1), analyst-flow 4 |
| SD-5 contact and ownership | R15.1–R15.7, worked example E | R9.3, R9.8, analyst-flow 5, 7 |
| SD-1, SD-4 (equal to defaults) | none | R3.12 (test extended), R3.15 (12), R1.9, R3.16, out of scope |
| sprint-plan 9.6.6 answers | worked example A cases A11, A12 | R12.2, R12.11, R12.13, R12.14, R12.15, R12.18, R12.21, A10, worked example B, R2.8 (d) and (e) |
| R3.16 operator text (Q10) | none | R3.16, R12.12, analyst-flow 4 |
| SD-6 | R10.12, R10.13, R10.14, R10.15; known gaps TD-1, TD-2 | R10.3 (amended) |
| SD-7 | R16.1–R16.4 | R3.2, R3.14, analyst-flow 2 |
| SD-8 | R12.23 | R12.10 (a), (b), (g) |
| SD-9 | none | R12.17, worked example B step 4 |
| Lara W10 A-1, A-3, A-5 | none | R3.15 (5), R8.4, R1.21 |

### 8.2 Where Owner's words and the design do not match

| # | Owner's words | What the design does | Effect | Rows |
|---|---|---|---|---|
| M-1 | SD-2 "equivalent evidence" | The seven-part signature leaves out `description`, `location` and every attribute other than the configured impact fields. Two alerts that differ only in the description (for example a different error code or tablespace) are "equivalent", and only the representative is shown in full. | At 3 a.m. the analyst would not see the second error code. This is the main gap against "material differences require additional review". | R13.1; W6d-Q1 |
| M-2 | SD-2 "material differences" | Impact is grouped into three buckets: a value of 9 and a value of 90 above the same threshold are equivalent. | Low risk: the record is already tier C with impact OBSERVED. Noted only. | R13.1 |
| M-3 | SD-3 "residual risk" | K5 checks only: open episodes of MAJOR or higher in the situation, conflict signal 4, and M2 or M3 on a CRITICAL component. It ignores open WARNING or MINOR episodes, conflict signals 1, 3 and 5, other missing-information items (for example M1, M1s, M5, M11), and anything outside the situation. | Narrower than her word. Safe for what it checks, but an M-item means missing evidence, and Owner said insufficient evidence keeps CALL. | R14.9; W6d-Q10 |
| M-4 | SD-3 "mandatory escalation policies" (plural) | K6 is one boolean, `mandatory_call`, in CMON's `policies.json`. Bank escalation policies kept outside CMON, time-based policies, and escalation to anyone other than the administrator are not represented. A missing field gives UNKNOWN, which keeps CALL. | Safe, because absent means CALL. But no current policy file has the field, so Rule 1R cannot fire until policy owners fill it in under R7.2. Owner should know the downgrade does nothing in practice until then. | R14.10; W6d-Q10 |
| M-5 | SD-3 "if evidence is insufficient, retain the call" | K3 looks for recurrence "within the supplied data". If the data covers less than the 24 h before `as_of`, K3 can PASS without the evidence existing. | Contradicts her rule. K3 should be UNKNOWN when the window is not covered. | R14.7; W6d-Q7 |
| M-6 | SD-3 "duration", "recurrence" | The values 10 min (`transient_max`) and 24 h are design defaults, not Owner's. | Configurable; whoever owns the policy should confirm them. | R14.6, R14.7; W6d-Q10 |
| M-7 | SD-4b and SD-8 "customer impact", "materially changes" | The 9.6.6 Q3 gate: if **any** reference file version differs from the baseline, T2–T6 never create a follow-up, even when a genuinely new alert shows impact above threshold or a new leading candidate. A routine catalogue release therefore turns off impact follow-ups for every approved record older than that release. | **Material conflict** with SD-4b and SD-8. The gate should apply only to changes the reference data explains, for example by recomputing the baseline alerts under the current reference and comparing. | R12.11 (b), cases A11 and A12; W6d-Q4 |
| M-8 | SD-8 "either direction", "recovery status", "recurrence risk" | T1–T7 detect increases only. T5 detects only a regression. There is no recurrence trigger and no per-application threshold. | Needs §9.7. R12.10 (g) is no longer tested; R12.23 states what is decided. | R12.10, R12.23 |
| M-9 | SD-7 "material difference in severity requires additional review" | R3.14 tier A allows a severity spread of one level (for example INFO and WARNING) in one group review. | Conflict, pending §9.7. | R3.14, R16.2; W6d-Q12 |
| M-10 | SD-9 "initiate, prepare or submit" | The design excluded only submitters. "Prepared" has no definition in the design. | BA reading in R12.17: anyone who reviewed, class-reviewed, accepted, rejected, removed or added groups on the follow-up. To be confirmed. | R12.17; W6d-Q11 |
| M-11 | SD-9 "authorized approver within country and service scope"; SD-6 "authorized centralized management visibility" | The prototype has typed names, no roles, and no service scope. | Disclosed as TD-2, a pre-pilot gate. | R12.17, R10.15, known gaps |
| M-12 | SD-6 "centralized management visibility across countries" | R10.7 forbids any cross-country sum, and CLAUDE.md requires country separation. | A view that shows each country side by side fits both. Totals do not; they need Owner and Adam. | R10.15; W6d-Q14 |

SD-1, SD-4 and SD-5 match the design as written. For SD-5 I checked that the
recommendation is INFERRED even when ownership is VERIFIED. That is how I
read "distinguishing verified ownership from inferred recommendations", and
it is what the design does.

### 8.3 Lara's W10 ambiguities (qa-w10-validation.md section 12)

| # | Answer | Where |
|---|---|---|
| A-1 | **Yes**, for tier B and tier C. Under SD-2 the highlighted alerts are the ones shown in full in tier C (R13.6), so the approver needs them. Tier A shows "none (Quick review)". W10-07 is therefore a defect. | R3.15 (5) |
| A-2 | **Needs Adam.** R2.4 (b) lists recommendation, rule and evidence set, so on its face a snapshot-only change should write no entry. But the snapshot is also the SD-4b baseline (R12): if the candidates change between the last entry and the approval, the baseline is not what the approver saw, and T6 can fire or be missed wrongly. My position: R3.15 (3) shows only recommendation, rule or evidence changes; whether R2.4 writes a new entry for a snapshot-only change (at least at submit and approve) is an architecture choice. I have not changed R2.4. | W6d-Q16 |
| A-3 | **No.** With no alternative candidate the text must not tell the analyst to check alternatives; it states that none was found. The Architect sets the exact sentence in correlation-strategy 3.5. | R8.4 |
| A-4 | **Needs Adam.** An XA-only server holds no XB chain, so "logged in the target country's chain" (W6b, O-6) cannot be met as written. My requirement for any answer: the refusal is never silently dropped, it never adds XB-related content to the XA chain without the design saying so, and QA can observe it through a documented read. | W6d-Q17 |
| A-5 | Per source checked under V2: the first and last heartbeat after `recovery_at`, plus the count in between, and every `healthy=True` check used for V3 or V5. Not every heartbeat. | R1.21 |

### 8.4 Open questions

| # | For | Question |
|---|---|---|
| W6d-Q1 | Adam, then Owner | Should the SD-2 signature include `description` (and other non-impact attributes)? Or should the class screen at least list member fields that differ from the representative? (M-1) |
| W6d-Q2 | Adam | Is `review_class` on a tier A or B record refused (logged or not) or simply not offered? R13.9 tests only that tier A and B behaviour is unchanged. |
| W6d-Q3 | Adam | When Rule 2 also holds (R14.2, path D5), what is the exact retained-CALL wording next to the checklist? |
| W6d-Q4 | Adam (material) | The 9.6.6 Q3 reference-data gate turns off T2–T6 follow-ups whenever any reference version changed, even for genuinely new impact evidence (M-7). Can the gate be limited to changes the reference data explains? |
| W6d-Q5 | Adam | Under a reference change, are the triggers that create nothing (T3 in case A12) also listed in the `follow_up_required` payload? Is the informational line prefixed with the trigger code, as I wrote? And how does the system tell "a T1 caused by Rule 1R" from a Rules 1–4 T1 (R14.15)? |
| W6d-Q6 | Adam | Does `carried_reviewed_ids` list every alert reviewed in the approved record, or only those that count under the follow-up's tier (R12.14)? |
| W6d-Q7 | Adam | Should K3 be UNKNOWN when the supplied data starts after `as_of − 24 h` (M-5)? I recommend yes. |
| W6d-Q8 | Adam | Confirm how items combine within one check (FAIL, then UNKNOWN, then PASS). For K6, does one application at `false` and another with no field give UNKNOWN (my reading)? |
| W6d-Q9 | Adam | Can K0 be UNKNOWN, for example when the only blocker is "monitoring availability UNKNOWN for <source>"? |
| W6d-Q10 | Owner, via Zain | Do you accept K5 (residual risk) and K6 (a single CMON policy flag) as written, and the 10 min and 24 h values (M-3, M-4, M-6)? Note that Rule 1R stays inactive until policy owners set `mandatory_call: false`. |
| W6d-Q11 | Adam, for §9.7 | Confirm the meaning of "prepared" (M-10). Should the SD-9 exclusion also apply to ordinary records, so that a reviewer who did not submit cannot approve? Today R2.9 excludes only the opener and the submitters. |
| W6d-Q12 | Adam, for §9.7 | SD-7 against R3.14's severity spread (M-9). BA proposal for the per-application eligibility fields: allowed severities; allowed condition IDs; maximum alerts per acknowledgement; maximum span in minutes; criticality ceiling; whether customer-facing applications are excluded; the impact fields that must be present and below threshold. Strictest across applications. |
| W6d-Q13 | Adam | SD-5: what status does a `verified_on` later than `as_of` get (I suggest NOT VERIFIED, "date after as_of")? What are the exact texts for "incomplete" and "too old", and for the VERIFIED line? |
| W6d-Q14 | Owner and Adam, for §9.7 | May the centralized management view show cross-country totals, which R10.7 forbids today, or only countries side by side (M-12)? |
| W6d-Q15 | Adam | At 3 a.m., a group that shows CALL (Rule 1) inside a situation that shows MONITOR (Rule 1R) can confuse. Should the group line say "situation: MONITOR under Rule 1R (see checklist)"? |
| W6d-Q16 | Adam | Lara's A-2 (8.3). |
| W6d-Q17 | Adam | Lara's A-4 (8.3). |

### 8.5 For Lara (flag only)

- R12.2 (b) changed meaning: case A10 now gives T7. R12.14 changed: F1
  re-review of XT-202 and XT-203. R12.10 (g) is not tested until §9.7.
- R3.15 (5): highlighted alerts are expected in tier C (W10-07 is a defect).
- R3.16: the operator text changed. Searches for the old text must now find
  nothing.
- R10.12–R10.14 are new SD-6 controls for you to validate. R16.4 and SD-7 ask
  you to measure false grouping and workload, pending §9.7.

Abd (Business Analyst), W6d

## 9. W6e addendum: sprint-plan 9.7 (W5d) and Lara's W10b questions

Input: Adam's sprint-plan 9.7 (binding), Owner's verbatim words in
sponsor-decisions.md (SD-6 to SD-9), and Lara's qa-w10b-retest.md section 7
(A-6 to A-11, plus two notes). Every changed or new row is marked "(W6e)". No
ID was renumbered. No row carries "pending §9.7" any more. Not read:
`qa-oracle/`. I could not pull the branch (no shell in this run), so I worked
on the checked-out files.

### 9.1 Rows

| Topic | New rows | Reworded rows |
|---|---|---|
| SD-7 profiles, one mechanism | R16.5–R16.11, worked example F (F1–F9), worked example C′ | R3.2, R3.3, R3.4, R3.14, R3.18, R13.1, R13.4, R13.5, R13.7, R13.8, R13.9, R13.11, R13.12, R16.1–R16.4, worked example C (note), worked example B step 4 |
| SD-8 codes, thresholds, B′ | R12.24–R12.31; cases A13–A26 | R12.4, R12.9, R12.10, R12.11, R12.21, R12.23, A9, A11, A12, R2.7 |
| SD-9 "prepared" | none | R2.9 (all records), R12.17, R3.15 (element 15) |
| SD-6 | none | R10.7, R10.12 (tagging), R10.13, R10.14 (remediation), R10.15 (design), out of scope, TD-1, TD-2 |
| SD-3 (K0, K3, K5, Q3, Q8, Q15) | worked example D paths D6–D8 | R14.2, R14.3, R14.4, R14.7, R14.9, R14.10, R14.11, R14.15, R14.16, worked example D |
| SD-5 texts (Q13) | none | R15.2, R15.3 |
| Lara A-2, A-4 | none | R2.4 (d), R2.8 (b) |
| Lara W10b A-6 to A-11 | R2.10, R9.13 | R2.8, R2.9 (empty name), R3.17, R10.11, R10.13, R12.18 |

**A11 and A12 re-derived.** A11 (a repeat plus a catalogue release) still
creates **no** follow-up under B′: compare(B′, current) is empty, and the T3
and T6 changes are now definitely "explained by" the release. Sprint-plan
9.7.2 describes A11 as "a new leading candidate caused by a new alert", which
is not the case as written. I kept A11's inputs (tests may cite it) and added
**A13** for Adam's scenario; A13 creates a T6 follow-up. A12 gives T1 and T7,
with T3 **and T6** under `reference_explained` (the W6d case missed T6). A14
covers the older-snapshot fallback. Adam, please correct the A11 sentence in
9.7.2 or tell me if you meant to change A11's inputs.

### 9.2 Where §9.7 still does not match Owner's words

| # | Owner's words | What §9.7 does | My view | Rows |
|---|---|---|---|---|
| W6e-M1 | SD-2: "YES. Repeated alerts with equivalent evidence may be reviewed once as a group." SD-7 delegates "application-specific eligibility criteria". | C-12: CRITICAL is never class-eligible, in any application. RP-GLOBAL's ceiling is WARNING, so MINOR and MAJOR repeats are class-eligible only where an owner writes a profile. | This takes back part of an explicit YES. A global floor is not an "application-specific" criterion. It is the safe direction, and the demonstration counts do not change. But in practice, tier C repeats lose most of the SD-2 saving: worked example C goes from 6 actions to 8. **I recommend putting it to Owner as a decision**: "May identical CRITICAL repeats in one group share one review action (all alerts still listed), or must each be reviewed on its own?" The rows follow Adam until she answers. | R13.4, R16.7, worked example C |
| W6e-M2 | SD-8: "unless recurrence thresholds are **exceeded**" | T8 fires when the count **reaches** `recurrence.count`. Adam's own example fires at 3 against a threshold of 3. | Off by one against her words. **For Adam, not Owner**: fire at count + 1, or rename the field so that "threshold 3" means "more than 3". The boundary is not tested until then (W6e-Q1). | R12.28 |
| W6e-M3 | SD-8: "materially **changes**" | D codes in both directions, always on (C-4). | "Either direction" is our reading of "changes", not her literal words. My W6d note M-8 put "either direction" in quotation marks as if she had said it; that was wrong, and I correct it here. I agree with the reading. D5 adds about one follow-up per approved situation that later fully recovers (C-5). **Inform Owner** together with C-5, saying it is a reading. | R12.24–R12.27, R12.31 |
| W6e-M4 | SD-9 is about the approver of "a follow-up review" | The same exclusion is applied to **every** record (C-9). | It goes beyond her words, but it tightens four-eyes and is easier to explain. The operator cost: when a second analyst helps review, a third person must approve. I accept it. **Inform Owner.** | R2.9 |
| W6e-M5 | SD-8: "Materiality thresholds must be configurable by application" | Thresholds exist only for severity, impact and recurrence. Recommendation, services, root cause and recovery are categorical, with no threshold. For a situation that spans applications, the strictest value applies, not one application's. | This is reasonable: a changed leading candidate has no size. But an owner cannot set "a root-cause change is not material for us". Information only. | R12.29, R16.5 |
| W6e-M6 | SD-6: "Support authorized centralized management visibility across countries" | Designed now, built in Increment 3. In the prototype the role is not authenticated (TD-2). | It is a scheduling choice. Owner should know it is not in this delivery. Information only. | R10.15 |

SD-7's other terms (severity, affected component, customer impact,
evidence, preserving alerts, Tala implements, Lara validates) and SD-9's
original-approver clause now match the design. M-1, M-3, M-5, M-7, M-9, M-10
and M-12 from section 8.2 are resolved. M-11 stays as TD-2.

### 9.3 Q10 and Q14: my position after §9.7.6

- **Q10: I accept Adam's resolution**, sent to Owner as **information, not a
  decision**. K5 is widened, K3 is UNKNOWN on short data and K0 can be
  UNKNOWN. Every change keeps CALL more often, so nothing narrows her rule
  "if evidence is insufficient, retain the call". One condition: the
  information note must say plainly that, until policy owners set
  `mandatory_call: false`, **Rule 1R never gives MONITOR**, so SD-3's
  conditional downgrade does nothing in practice. It must also say that
  escalation policies outside CMON and risk outside the situation are not
  checked. R14.10 now prints these limits in the report.
- **Q14: I accept.** The view is side by side, with no totals (R10.7 stands).
  Owner is asked only if management wants a bank-wide total row.
- So the items for Owner are: **W6e-M1 (decision; decided as SD-10, W6f)**, and Q10, C-5/W6e-M3,
  W6e-M4, W6e-M5 and W6e-M6 (information).

### 9.4 Lara's W10b questions (qa-w10b-retest.md section 7)

| # | Answer | Where | Needs Adam? |
|---|---|---|---|
| A-6 | **Yes.** Four-eyes refusals (a) join the rate-limited set, so W10b test 19 passes against the amended text. New (f): a refusal because of a broken chain. When a refusal has several reasons, the entry or carried count names all of them, so a four-eyes violation is never hidden behind "broken chain" (the second half of W10b2-04). | R2.8 | Where (f) entries are written, given that the chain is already broken (W6e-Q7). |
| A-7 | **No ledger view unscoped.** The ledger is a new feature, and SD-6 keeps new features segregated. An unscoped legacy page may show a PR #1-style history (action, actor, role, time, comment), but no `seq`, `hash`, `prev_hash`, `payload` and no chain line. **W10b2-02 stands** (Omar). | R10.11 | No |
| A-8 | **A record is judged on its own alerts.** OBSERVED evidence outside the record is shown on a separate line, "Customer impact observed outside this record: …", so the approver still sees it at once. A mixed record lists every basis, OBSERVED first. Tier and T2/D2 stay per situation. | R9.13 (new) | Confirm the snapshot and T2 are unaffected (W6e-Q8). |
| A-9 | **Yes, block.** A tier raise while pending blocks approval even with no new alert in the record, with "tier raised from <old> to <new> since submission; return the record to the analyst", logged as R2.8 (d). Lara's repro (approval accepted) is now a defect. | R3.17 | No |
| A-10 | **Acceptable** on DRAFT and RETURNED (one per update; it blocks nothing beyond R3.8). It is **never** written on an APPROVED record, where R12.1 allows only `follow_up_required`. | R3.17 | No |
| A-11 | **Whole-country lock confirmed.** **Opening a new record is also refused** (the first half of W10b2-04 is now a defect). A call is always accepted and marked. Views say "Read-only: …; contact the platform administrator; no entry is deleted or rewritten". | R2.10 (new) | **Yes:** the recovery procedure: who restores the chain, how, and how the restoration is itself recorded (W6e-Q7). Until then, restoring the original entry is the only unlock. |
| System actor | **`cmon-system`.** It is already in R2.8 (e), R12 and the design, and it is less likely than "system" to match a typed name. Omar changes the code in W7b. Old `system` entries are read as system entries and never rewritten. A human typing "system" is refused the same way. | R12.18 | No |
| R10.13 routes | `call`, `follow-up` and `review-group` are new in this delivery, so they are **not** legacy routes and must answer 4xx on unscoped servers, also for legacy records. A route counts as legacy only if it is in PR #1's route list. | R10.13 | No |

Also from W10b: R2.9 now states that a name whose normalised form is empty is
refused as "name is required" (W10b2-01, already a FAIL against R2.9).

### 9.5 Open questions

| # | For | Question |
|---|---|---|
| W6e-Q1 | Adam | T8 at exactly `count` alerts: fire (§9.7, "reach") or not (Owner, "exceeded")? See W6e-M2. |
| W6e-Q2 | Adam | Is the T8 window inclusive at anchor + `window_minutes`? |
| W6e-Q3 | Adam | R12.2 says T5 satisfies precondition E for every code. Does D5, which also needs no new alert, do the same (for example D1 with D5 and no new alert)? |
| W6e-Q4 | Adam | What is the R12.15 dedup key's "new value" for T8? Is it one reason per key and window? Should a second window crossing on the same key add a `follow_up_trigger`? |
| W6e-Q5 | Adam | Where does the per-alert R10.12 environment tag sit? `Alert` has no environment field today. Is it an attribute named `environment`? |
| W6e-Q6 | Adam | How many hex characters does the A-4 truncated SHA-256 keep? |
| W6e-Q7 | Adam | Broken-chain recovery procedure. Also, where are (f) refusals written once the chain is broken? |
| W6e-Q8 | Adam | A-8: confirm that record-level impact display (R9.13) does not change the snapshot, tier or T2/D2. |
| W6e-Q9 | Adam (low) | The exact reason texts for explained changes and for ineligibility other than severity. The tests check only the prefix, the code and the profile. |
| W6e-Q10 | Owner, via Zain | W6e-M1 (CRITICAL repeats and the RP-GLOBAL ceiling against SD-2). **Decided SD-10 (W6f): global limits approved as recommended; see section 10.** |

### 9.6 For Lara and the builders (flag only)

- Worked example C now needs **8** actions. The class-action tests moved to
  worked example **C′** (R13.4, R13.7, R13.8). R13.9 counts change in
  general, though not on the demonstration.
- Worked example D now declares `coverage_start`. Without it, D1 becomes K3
  UNKNOWN (path D6).
- R12.10 (g) is now testable: only a lower tier or a conflict signal
  disappearing is not material.
- W10b test 19 passes under the amended R2.8. W10b2-02 stands. W10b2-04 is
  now two defects against R2.10 and R2.8. Lara's A-9 repro is a defect
  against R3.17.
- Omar: `system` → `cmon-system`; the three unscoped routes; R9.13; the
  R10.12 tagging rule (W7c).

Abd (Business Analyst), W6e

## 10. W6f addendum: next capabilities, KPI framework, corrections

Input: Zain's W6f assignment at Owner's direction (whole team in parallel; CMON
intelligence first), then Owner's later directions relayed by Zain: core
capabilities first (cross-source correlation, application dependency
mapping, probable root cause analysis, predictive intelligence); SD-10
decided (44a3cd7) with "no added complexity, no redesign of the approved
workflow"; the CRITICAL grouping study is future candidate FC-1 only.
Also: sprint-plan 9.8 and 9.9 (Adam), intelligence-roadmap.md (Adam, W5f),
and Nour's design handoff (b2e1305). Adam's §9.10 (W5g) had **not** landed
when I wrote this; capabilities-next.md must be re-aligned with it (AQ-1
there). Not read: `qa-oracle/`.

### 10.1 New document

[../capabilities-next.md](../capabilities-next.md), **PROPOSED, not approved
scope**:
- **Section 1, core intelligence, in depth**, each with operator need,
  synthetic worked example with exact expected output, KPIs (method and
  baseline) and numbered criteria:
  - 1.1 cross-source correlation: per-country alias table (changes
    situations; reference data), and "not linked" lines (display);
  - 1.2 application dependency mapping (roadmap AH-1 and AH-2);
  - 1.3 probable root cause analysis: tied and close candidates, evidence
    that would separate them, B-21 and B-22 (display);
  - 1.4 predictive intelligence from data CMON already holds (escalating
    pattern, recurrence in the supplied window). P1–P3 are marked as needing
    sponsor approval or labels.
- Section 2: explanations (why, why not, what would change it) and the
  deterministic assistant (AS-0), kept short behind the core.
- Section 3: the end-to-end workflow (intake to bank handover and shift
  handover), with the manual or repeated steps and the requirement IDs they
  touch. Only read-only views are proposed (WF-1 to WF-6). Ideas that would
  change an approved step (structured call contact, reason picklist, lighter
  D-code follow-ups) are listed as **not proposed**, because of SD-10.
- Section 4: KPI framework VK-1 to VK-6 plus guard metrics G-1 to G-4, with
  reporting rules so synthetic results are never presented as value.
- Sections 6 and 7: AQ-1 to AQ-10 for Adam, and W6f-E1 to W6f-E3 for Owner
  (SPONSOR DECISION NEEDED). Adam's SDN-1 to SDN-10 are not repeated.

Main finding for the value case: **"time to correct contact" cannot be
measured from the ledger**. `record_call` stores only a time and a free-text
note. Adding a field would change the call step, so VK-3 uses the rank of
the correct owner in CMON's suggestions instead.

### 10.2 Corrections made to requirements.md (marker "W6f")

| Change | Rows | Source |
|---|---|---|
| Worked example D title "Service unavailable" → "Login gateway unavailable" (XT-401, XT-402, XT-403). Under BASE v1 the old title strips to no tokens, so it could never match a condition. Tala's fixture already uses the new title. No path result changes | Worked example D, path D5 | Tala via Zain |
| K3 reason text at demonstration T2: "no data before 08:50:00 UTC" (was 09:00:00) | R14 row on the demonstration checklist | sprint-plan 9.9-1 |
| Follow-up volume: V-RECUR 1 through **T4** (was T5); V-IMPACT-HI approved at T1 and re-checked at T2: **0** (was 1, T2); Lara's new V-FU sequence with the impact value first at T2: 1 (T2). Five figures, not four | R12.31 | sprint-plan 9.9-2, 9.9-3 |
| T8 fires when the count **exceeds** the threshold (was "reaches"); the window edge is inclusive; new boundary test. Closes W6e-Q1, W6e-Q2 and W6e-M2 | R12.28 | sprint-plan 9.8 |
| Blank-rendering fillers (U+115F, U+1160, U+3164, U+FFA0, U+2800) used as a separator count as a space: "Ana" + filler + "Lee" is the same person as "Ana Lee". Five new same-person examples. A name of fillers only is still refused as empty; "AnaLee" stays different (known limit). Lara's W10b3-01 is therefore a defect against R2.9 (Python and browser copy) | R2.9 | Lara, qa-w10b3-retest.md, via Zain |
| SD-10 decided; W6e-M1 closed; no row change, worked example C stays at 8 actions | Note under worked example C; section 9.3 and W6e-Q10 above marked decided | SD-10 (44a3cd7) |

Worked example B's baseline `as_of` 2026-03-10 09:00:00 is a different
synthetic example, not the demonstration T2 data start, so it is unchanged.

### 10.3 Zain's item (1): Omar's reading of R12.1

Omar's reading: "an approved record gains no ledger entry after approval
except `follow_up_required`; its alerts are followed into current groups in
memory only, so a store rebuilt from the ledger shows approval-time group
IDs."

**First half: correct it.** R12.1 limits what **R12 rules** add to an
approved record: only `follow_up_required`. Other approved rows still append
to an APPROVED record (my W6c note C-7):
- `administrator_called`: R3.12 requires a call to be recordable on an
  APPROVED record, and R12.30 on an approved record with an open follow-up;
- `follow_up_complete`: R3.16, "Record external follow-up reference", exists
  **only** on APPROVED records;
- `access_denied`: R2.8 refusals (four-eyes, scope, ledger change,
  `cmon-system` typed as an actor, broken chain) on that record;
- `lifecycle_changed`: R1.6 writes it for "an episode whose groups belong to
  an open record". CMON has no closed status (R1.9), and analyst-flow says
  recovery evidence keeps being linked after approval, so my reading is that
  an APPROVED record counts as open. **Adam to confirm** (W6f-Q1). Until he
  does, Lara does not test either way.

Never on an APPROVED record: `review_needed` (R3.17), `reviewed`,
`group_reviewed`, `submitted`, `returned`, `approved` (R12.1).
`follow_up_trigger` goes on the follow-up, not the approved record (R12.15).
If Omar's code refuses a call or an external reference on an APPROVED
record, that is a defect against R3.12 or R3.16. If it only skips
`lifecycle_changed`, it waits for W6f-Q1.

**Second half: confirmed, with three conditions.** Showing approval-time
group IDs after a rebuild is right: they record what was approved. Following
current groups in memory only is acceptable, provided that:
1. the approved record's evidence is identified by **alert IDs** (the
   `opened` payload and the snapshot's `alert_ids`), never by group IDs alone,
   so no alert is lost if group IDs change;
2. after a rebuild from the ledger with the **same alerts re-applied**, the
   "N alerts after approval, not covered by this decision" list,
   `new_alert_ids`, the triggers and any follow-up record IDs are identical
   to the run that was never rebuilt (R2.6, R12.22). Lara's test: run worked
   example B, rebuild from the ledger, re-apply the alerts, compare;
3. after a rebuild **without** the alerts (ledger only), the approved record
   still shows its approval-time alert IDs, and does not show "0 alerts after
   approval". It must say that post-approval alerts are not loaded.

### 10.4 Zain's item (2): worked example D

Fixed in requirements.md as in 10.2. The worked example now states why the
title changed, so the old title is not reused.

### 10.5 Nour's design handoff

Reviewed against operational requirements. "Answers from Abd" is appended to
[../../design/design-handoff.md](../../design/design-handoff.md): 3 a.m.
checks, findings F-1 to F-5 and answers to her nine questions. No finding
adds a workflow step. The main build condition: the approval view shows all
15 R3.15 elements expanded on one screen. Her question 7: **remove** "Mark
all reviewed" from Full review; this follows from R3.4, R13, R16.7 and
SD-10. I checked by text search only, not by clicking through; Lara's
walkthrough counts the clicks.

### 10.6 Open questions

| # | For | Question |
|---|---|---|
| W6f-Q1 | Adam | Does R1.6 write `lifecycle_changed` on APPROVED records ("open record" = any record, since nothing closes)? (10.3) |
| W6f-Q2 | Adam | Re-align capabilities-next.md section 1 with §9.10 (W5g) when it lands: which XC, DM, RC and PI criteria are accepted, changed or rejected (AQ-1 there)? |
| W6f-Q3 | Adam | In the unscoped PR #1 legacy incident view, does R3.4 apply to its "mark all" control, or does it stay until TD-1 removes the view? (design answer 7) |
| W6f-Q4 | Owner, via Zain | W6f-E1 to W6f-E3 in capabilities-next.md section 7 (none urgent; all after Increment 2 passes QA). Also: may approvers act on phones in production? (design answer 5; pre-pilot gate with TD-2) |

### 10.7 For Lara (flag only)

- R12.28: T8 now fires at count + 1, with an inclusive window edge; new
  boundary test in the row.
- R12.31: five figures, with V-RECUR on T4 and V-IMPACT-HI at 0.
- Worked example D: XT-401 to XT-403 use the title "Login gateway
  unavailable".
- R12.1: test a call and an external reference on an APPROVED record (both
  must be accepted), and the rebuild comparison in 10.3.
- Design: on tier C views, no "Mark all" control; R1.21 exact state texts
  (finding F-2).

Abd (Business Analyst), W6f
