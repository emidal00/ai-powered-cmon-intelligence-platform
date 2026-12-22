# Updated analyst flow: risk-based review (sponsor section 3)

Status: **v2.1, final Business Analyst wording (W6, Abd)**. Not yet verified
by QA. This replaces "tick every alert before submitting" (gap G3) with review
effort scaled to risk. The tier is computed deterministically, shown with its
reasons, and recorded in the ledger.

**(v2.1, agreed by Abd)** The Architect's v2.1 note (after BA-10, 13, 14–20,
22 and QA-D-01, 12, 16, 17) is accepted and has been merged into the sections
below, so the body no longer differs from the binding rules. The binding
interfaces are sprint-plan I-10 and I-13; the binding criteria are
requirements R3.1–R3.18 and R2.7–R2.9. If this page and the requirements ever
disagree, the requirements apply and the BA corrects this page. Changes from
v2 are listed in [reviews/ba-w6-notes.md](reviews/ba-w6-notes.md).

Items that depend on a sponsor decision use its recommended default and are
marked: SD-1 (CMON never gates a call), SD-2 (tier C stays one by one), SD-3
(a recovered CRITICAL keeps CALL), SD-4 (decision record, no closure in
CMON), SD-5 (suggested first contact). See
[open-decisions.md](open-decisions.md).

## 1. Why change

Today an analyst ticks each original alert. Most of the workload reduction
should come from grouping, correlation and explanation. Per-alert ticking adds
manual work on exactly the low-risk, repetitive groups that CMON exists to
absorb. It must never hide critical or conflicting evidence.

What the analyst needs at 3 a.m.:
1. Is there a CALL, and on what evidence? This is visible before any review
   action.
2. Can I call now? Yes. CMON never delays a call (SD-1).
3. How much must I read before my decision is recorded? That is the tier.
4. What is uncertain or missing? Conflicting evidence and missing information
   are always on the same screen.

## 2. Review tiers

Operator text: tier A "Quick review", tier B "Key-evidence review", tier C
"Full review". The tier is computed per situation and applies to every group
of a record opened from it.

| Tier | Review required | When |
|---|---|---|
| **A: Quick review** | One "Mark group reviewed" action covers the group. The ledger lists every alert ID it covered. | **All** of: max problem severity WARNING or lower (INFO allowed; MINOR never) · recommendation MONITOR or NO ACTION · a single problem episode · one condition: every problem alert matched the same dictionary condition (an unrecognised condition gives tier B) · severity spread ≤ 1 level · component mapped, effective criticality (including transitive dependants' applications) known and not TIER1 · no UNCLASSIFIED alert, no unlinked recovery · no conflict signal · no M1, M2 or M3 · at most 20 problem alerts. Labelled "(pending D3 confirmation)". |
| **B: Key-evidence review** | The analyst reviews the **highlighted** alerts individually: the lead alert, the highest-severity alert, for each source its highest-severity (then earliest, then lowest-ID) alert, and every recovery alert. One "Mark group reviewed" then covers the rest. | Not tier A and not tier C. |
| **C: Full review** | Every alert is reviewed individually. "Mark group reviewed" is not offered. (SD-2: distinct-evidence review is a sponsor decision; until then, one by one.) | **Any** of: any CRITICAL alert, of any event type · recommendation CALL · a conflict signal (section 3) · criticality TIER1 or UNKNOWN at MAJOR or higher · customer impact observed above threshold · long-running situation (span over 60 min) · shared-infrastructure link · a recovery-only group of MAJOR or higher · flapping · the analyst's **downgrade** override. |

An **upgrade** override (for example MONITOR → CALL) needs a reason but adds
no review steps (BA-18). The tier and its reasons are shown at the top of the
record, each reason naming its alert IDs, for example "Full review: CRITICAL
alert XT-9 on xa-test-db01".

## 3. Conflict signals (always tier C)

1. Two sources differ by 2 or more severity levels on the same condition.
2. A recovery and a problem are interleaved on one episode, or the episode is
   flapping (3 or more problem-then-recovery cycles with recoveries in the last
   60 min before `as_of`; requirements R1.20).
3. The leading candidate's groups have a lower recommendation than another
   group in the situation.
4. After a recovery: a source sent a `healthy=False` check on the resource, or
   a source that reported the problem **has not cleared** (no recovery from it
   after its last problem, no `healthy=True` check from it, and it is not
   registered stateless). A source that sends a new problem after the recovery
   is a recurrence, covered by signal 2.
5. A component whose own group is MAJOR or higher maps to applications of
   different criticality.

The v1 signal 6 (approved feedback marks a frequent false positive) is
deferred, because feedback is out of this delivery.

## 4. The flow

```mermaid
flowchart TD
  G[Situations with tier, recommendation,<br/>evidence and missing information] --> CALLQ{Recommendation CALL?}
  CALLQ -->|yes| CALLNOW[Analyst may call the administrator now<br/>and record it at any status - SD-1]
  CALLQ --> O
  CALLNOW -.-> O
  G --> O[Open a decision record from a situation<br/>same country only; accept or reject each correlated group]
  O --> T{Review tier}
  T -->|A| A1[Mark group reviewed: one action]
  T -->|B| B1[Review highlighted alerts<br/>then mark the rest reviewed]
  T -->|C| C1[Review every alert]
  A1 --> R[Recommendation<br/>system choice pre-selected, with explanation]
  B1 --> R
  C1 --> R
  R -->|downgrade override| J[Reason required<br/>record becomes tier C]
  R -->|upgrade override| J2[Reason required]
  R --> SUB[Submit: ledger entry]
  J --> SUB
  J2 --> SUB
  SUB --> NEW{New alerts since submission?}
  NEW -->|yes| BLOCK[Approval refused and logged<br/>approver returns the record]
  BLOCK --> O2
  NEW -->|no| AP{Approver differs from opener<br/>and every submitter}
  AP -->|return with comment| O2[Analyst revises: earlier entries kept] --> SUB
  AP -->|approve| DONE[Decision approved<br/>recovery evidence keeps being linked]
  DONE -.->|optional| FU[Mark CMON follow-up complete<br/>external reference - SD-4]
  DONE -->|material new evidence T1-T7<br/>approved record unchanged| FR[DRAFT follow-up review opened by cmon-system<br/>linked with follow_up_of - SD-4b]
  FR --> T
```

Notes:
- A call can be recorded at any status, including before review and after
  approval. Recording it never changes the status (R3.12, SD-1). The approver
  sees "Call already placed at HH:MM by <name>".
- There is no CLOSED status. The CMON record ends at "Decision approved"
  (R3.16, SD-4). Recovery never closes or downgrades anything. A CALL whose
  episode recovered stays CALL, with the recovery state shown next to it
  (SD-3).
- An alert that joins a record after review is "not yet reviewed" and blocks
  submit until reviewed (R3.8). While the record is pending approval, it blocks
  approval (R3.17).
- A group review carries the alert IDs shown to the analyst. It is rejected
  with "Group changed: N new alerts" if the group changed meanwhile (R3.11).
- **After approval (SD-4b, W6c).** The approved record is never reopened or
  changed. New alerts show on it as "N alerts after approval, not covered by
  this decision". When the new evidence is material (a trigger T1–T7 of
  requirements R12 fires), CMON writes "Follow-up review required:
  <triggers>" on the approved record and opens a **DRAFT follow-up record**
  as `cmon-system`, linked to it. The analyst works the follow-up like any
  record: alerts already reviewed in the approved record are shown as
  "reviewed in <record>" and count as reviewed; only the new alerts need
  review, under the follow-up's own tier. It needs a human submission and a
  four-eyes approval (R12.17). Later material changes are added to the same
  open follow-up; CMON never approves or closes it (R12.12–R12.18).
- Two different things carry the word "follow-up": "Mark CMON follow-up
  complete" (R3.16, an external reference on an approved record) and the
  follow-up **review** (R12). Marking follow-up complete never removes or
  closes a follow-up review.

## 5. What the analyst sees (illustrative layout)

This is a layout illustration only. The hosts are invented and are **not**
part of the demonstration scenario, and the values are not computed. It is not
a test oracle. The expected demonstration output is only in the QA oracle.

```
Decision record   XA   Full review: CRITICAL alert XT-9 on xa-test-db01; recommendation CALL
Recommendation    CALL ADMINISTRATOR  (Rule 1, rules v1)      Call already placed at 03:12 by analyst-1 (synthetic)
What happened
  Seen in alerts        3 problem alerts, 1 recovery alert, 03:01-03:09 UTC
  Calculated by rule    1 situation, 2 groups: xa-test-db01 (database), xa-test-app01 (application)
Affected applications
  Calculated by rule    xa-test-db01 -> Test Payments (synthetic), TIER1  [XA-TEST-CAT v1]
  Inferred, not confirmed  customer-facing application may be affected
Probable root cause candidates (INFERRED, not a verified cause)
  Inferred, not confirmed  leading: xa-test-db01 (score shown per feature); alternative: ...
Supporting and conflicting evidence
  ...                   conflicting: "only one source reported a problem on xa-test-db01" (C2)
Why this recommendation
  Calculated by rule    Rule 1: CRITICAL XT-9 (db-mon). Without a CRITICAL alert this would be MONITOR.
  Inferred, not confirmed  suggested first contact: test DB on-call (pending D17). CMON sends nothing.
Missing information
  Unknown: no report from apm-agent on xa-test-app01 since 03:05 (expected every 5 min)  (M3)
Recovery
  Calculated by rule    xa-test-db01: Recovery reported, not yet confirmed. Blocker: confirmation needed (CRITICAL).
Evidence to review (Full review: all 3)
  [ ] XT-7   [ ] XT-8   [ ] XT-9
```

## 6. Effect on review effort

**Withdrawn** (v2.1). The v1/v2 table counted review clicks on the old JO
shift. Clicks are not value (BA-23), the table was not recomputed after the
tier rules changed, and it used real-looking country codes (BA-04).

What replaces it:
- The review-action count on the XA/XB demonstration is computed by QA from
  its own run and is published in the QA report, labelled "synthetic test
  result; review clicks, not time, not value".
- The Architect's and QA's design-time recount shows **no saving** on the
  demonstration, because nearly every situation there is tier C. That is why
  distinct-evidence review for tier C is a sponsor decision (SD-2).
- Value is measured only by MEA-1 to MEA-6 (requirements R6.1, R6.4), and
  claimed only against a baseline (D10).

## 7. Safeguards

- "Mark group reviewed" is never offered for tier C. A downgrade override
  moves the record to tier C before submission.
- An alert that arrives after a review is never covered by that review. If it
  raises the tier, alerts covered only by a group review must be reviewed
  again as the new tier requires, and the ledger records why
  (`tier_assigned`).
- New alerts while pending approval block approval until reviewed (R3.17).
- The approver sees, on one screen, the 14 elements of requirements R3.15,
  including which alerts were reviewed individually and which were covered by
  each group review.
- The approver must differ from the opener and from every analyst who
  submitted any version of the record (R2.9). In the prototype this compares
  typed names, which prevents accidental self-approval only. Production
  compares SSO identities.
- Governance-relevant refusals are logged as `access_denied`; input mistakes
  are shown to the user and not logged (R2.8).
- Material new evidence after approval never changes the approved decision;
  it produces a linked DRAFT follow-up that a human must review, submit and
  have approved by a different person (R12, SD-4b).
