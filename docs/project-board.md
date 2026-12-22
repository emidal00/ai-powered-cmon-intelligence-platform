# CMON project board

Last updated: 2026-12-22 (UTC) by the coordinator (main Claude Code session).
Branch: `claude/gracious-ride-srn1fm`. **PR #1 is open and unmerged; the
sponsor decides the merge.** Synthetic data only.

## Team

Each role is a separate Claude Code project agent (`.claude/agents/`). Each
runs in its own context, and the roles communicate only through files in the
repository and the coordinator's hand-offs.

| Member | Agent | Owns |
|---|---|---|
| **Abd**, Business Analyst | `requirements-analyst` | Operational requirements, analyst experience, acceptance criteria, demo scenario requirements |
| **Architect** | `ai-architect` | Design, ADRs, sprint plan, response to BA and QA findings |
| **Developers** (Dev-1, Dev-2) | `cmon-builder` | Implementation of the approved sprint scope and the demonstration |
| **QA Engineer** | `qa-tester` | Independent design challenge and validation of every deliverable |
| Coordinator | main session | Assignments, this board, integration, commits and pushes, previews. No role work. |

**Disclosure.** "Abd" is the Business Analyst role carried out by the
`requirements-analyst` agent. If Abd is also a person on your team, that
person's own review is still needed. The v1 design package (commit `b101695`)
was written by the main session, before roles were split.

## Work items

| # | Item | Owner | Status | Depends on | Output |
|---|---|---|---|---|---|
| W1 | Design v2: apply the sponsor decisions and corrections; logical architecture, data flow, dictionary schema, dependency model, correlation strategy, local model alternatives, 15 decisions, sprint plan | Architect | **Done** (commit 423171c): 7 new design docs, ADR-010 to ADR-013, D1–D15 plus new D16–D23, sprint plan | Sponsor decision | `docs/next-phase/*` |
| W2 | Independent BA review of requirements, analyst flow and criteria | Abd | **Done**: 33 findings (6 blockers, 18 major, 9 minor), 9 sponsor questions | — | `docs/next-phase/reviews/ba-review.md` |
| W3 | Mobile banking demo: operational requirements and test oracle | Abd | **Done**: 29 synthetic alerts (XA, XB), criteria MB-1 to MB-9, no-hardcoding rules H-1 to H-10, QA-only oracle | — | `docs/next-phase/reviews/mobile-banking-scenario-requirements.md` |
| W4 | Independent QA challenge of design v2: assumptions and failure scenarios; recompute the expected demo results | QA | **Done** (commit 312bc41): 34 findings (2 blockers, 19 major, 13 minor). Core demo numbers reproduce; the missing-information oracle is incomplete. Proposed v2 scenarios. | W1 | `docs/next-phase/reviews/qa-design-review.md` |
| W5 | Architect responds to BA and QA findings; records unresolved disagreements; agrees one demo scenario; splits implementation into two parallel work packages | Architect | **In progress** | W1, W2, W4 | `docs/next-phase/reviews/architect-response.md` |
| W6 | Abd updates requirements and acceptance criteria after the Architect's response | Abd | Waiting | W5 | `requirements.md` |
| W7a | Append-only decision ledger (B-01): ledger, history in the briefing, preview mirror | Dev-1 | **Done**, awaiting QA (commit 5458d37): 26 new tests, 161 total pass; e2e PASS on server and preview; per-country tamper-evident chain; history in the briefing | W1 |
| W10a | Independent QA validation of the decision ledger | QA | **In progress** | W7a |
| W7 | Implementation, part A: recovery classification and lifecycle, labels, review tiers, baseline metrics | Dev-1 | Waiting | W5 | `src/cmon/*`, tests |
| W8 | Sprint 1 implementation, part B: catalogue, dictionaries, dependency mapping, correlation, explainable recommendations, mobile banking scenario | Dev-2 | Waiting | W1 sprint plan, W3, W5 | `src/cmon/*`, tests |
| W9 | Portal update: intelligence view, risk-based review, history | Dev-1 or Dev-2 | Waiting | W7, W8 | `src/cmon/web/*` |
| W10 | Independent QA validation of the implementation against the acceptance criteria and demo oracle | QA | Waiting | W7–W9, W6 | QA report |
| W11 | Updated portal preview and screenshots | Coordinator | Waiting | W10 PASS | preview page |

Parallel where possible: W1 ∥ W2 ∥ W3 now; W7 ∥ W8 once the sprint plan is
ready; QA starts each review as soon as its input exists.

## Pending sponsor decisions

Resolved by the sponsor: recovery lifecycle, the 15-minute quiet-period
default, no automatic closure, append-only history, risk-based review (with
WARNING group acknowledgement when eligible), local models for synthetic PoC
only, feedback validated by the owner then independently approved,
centralised deployment with country segregation, customer impact UNKNOWN
without evidence, and no automatic suppression, remediation or closure.

Still open: the full list with risks and dependencies is being updated in W1
(`docs/next-phase/open-decisions.md`). PR #1 stays unmerged until your
approval.

## Coordinator review of design v2 (routine items, resolved within the team)

- **Scope check:** the Architect's sprint plan moves the decision ledger to Sprint 2 and baseline measurement to Sprint 3. The sponsor approved both for this delivery. They stay in this delivery: the ledger has started (W7a), and baseline measurement is in W7. Sprints are used only to order the work.
- **Two demo scenarios:** the Architect's JO scenario (24 alerts) and Abd's XA/XB scenario (29 alerts) differ. One scenario will be agreed in W5.
- **Unverified numbers:** the Architect's expected demo results were worked out by hand. QA is recomputing them in W4.

## Pending decisions raised by Abd (for the sponsor)

- **Q1 (from BA-13):** CMON should never hold back an administrator call. Approval would apply to the recorded decision, not to making the call. This needs your decision.
- Abd's other sponsor questions are in `docs/next-phase/reviews/ba-review.md`, at the end.

## Log

- 2026-12-22: sponsor authorised the next sprint scope. W1 (Architect) and
  W2/W3 (Abd) started in parallel.
- 2026-12-22: W7a done (Dev-1, ledger). Integrated into the branch; coordinator check: 161 passed, demo 3/1/1. W10a (QA) started.
- 2026-12-22: W4 done (QA). Blockers: QA-D-01 ("NOT restored" read as a recovery), QA-D-02 (a silent source can still pass recovery validation). W5 (Architect) started.
- 2026-12-22: W1 done (Architect). W4 (QA) and W7a (Dev-1, ledger) started in parallel.
- 2026-12-22: W2 and W3 done (Abd). Blockers: BA-05 (recovery confirmed by
  quiet period alone), BA-13 (an administrator call could wait for approval),
  BA-24/26/28 (no criteria for the new intelligence items), BA-32 (segregation
  not tested at every layer). They go to the Architect in W5.
