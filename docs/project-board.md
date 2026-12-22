# CMON project board

Last updated: 2026-12-22 (UTC) by Zain (Project Coordinator).
Branch: `claude/gracious-ride-srn1fm`. **PR #1 is open and unmerged; Emi decides the merge.** Synthetic data only.

## Virtual office

| | Person | Role | Character | Personality | Agent | Working on now |
|---|---|---|---|---|---|---|
| 👑 | **Emi** | CEO & Founder (sponsor) | **The Visionary**: "Intelligence, not more screens." | Sets direction, approves scope, decides the merge | — | Sponsor decisions; PR #1 merge (stays open until Emi approves) |
| 📋 | **Abd** | Technology Business Analyst (CMON and AIOps) | **The Operator's Advocate**: "Show me what the analyst sees at 3 a.m." | Methodical, operator-first. Gathers CMON business requirements, analyses operational workflows, finds gaps, defines use cases and writes acceptance criteria. Works closely with Adam, Tala, Omar and Lara. | `requirements-analyst` | **W6**: final requirements wording |
| 🏛️ | **Adam** | Lead AI Architect | **The Cartographer**: maps every dependency. "If it isn't in an ADR, it wasn't decided." | Calm systems thinker; explicit trade-offs; records decisions in ADRs | `ai-architect` | **W5**: response to Abd's and Lara's reviews |
| 🔧 | **Omar** | Software Developer (Dev-1) | **The Craftsman**: "Red test, green test, small diff." | Pragmatic, test-first, small diffs | `cmon-builder` | W7a-fix done; next: W7 package after Adam's W5 |
| 🧠 | **Tala** | AI Developer (Dev-2) | **The Detective**: follows the evidence to the root cause. "Change the facts and I'll change my answer." | Inventive, evidence-driven; proves ideas with synthetic scenarios | `cmon-builder` | Next: W8 intelligence package, after W5 |
| 🔍 | **Lara** | QA Engineer | **The Stress-Tester**: "Show me the output, not the claim." | Constructive sceptic; quotes only output she ran; never softens a FAIL | `qa-tester` | **W10b**: re-testing the ledger fixes |
| 🗂️ | **Zain** | Project Coordinator | **The Air-Traffic Controller**: "Nothing lands without a clear runway." | Concise; keeps this board current; escalates only what needs Emi | main session | Coordination, integration, previews |

Each person except Emi and Zain is a separate Claude Code project agent with its own context. They work through files in the repository and Zain's hand-offs. The names are display names for those agents.

**Disclosure.** Abd's work is done by the `requirements-analyst` agent. If Abd is also a person on the team, that person's own review is still needed. The v1 design package (commit `b101695`) was written by the main session (Zain) before the roles were split.

## Work items

| # | Item | Owner | Status | Depends on | Output |
|---|---|---|---|---|---|
| W1 | Design v2: apply the sponsor decisions and corrections; logical architecture, data flow, dictionary schema, dependency model, correlation strategy, local model alternatives, 15 decisions, sprint plan | Adam | **Done** (commit 423171c): 7 new design docs, ADR-010 to ADR-013, D1–D15 plus new D16–D23, sprint plan | Sponsor decision | `docs/next-phase/*` |
| W2 | Abd's independent review of requirements, analyst flow and criteria | Abd | **Done**: 33 findings (6 blockers, 18 major, 9 minor), 9 sponsor questions | — | `docs/next-phase/reviews/ba-review.md` |
| W3 | Mobile banking demo: operational requirements and test oracle | Abd | **Done**: 29 synthetic alerts (XA, XB), criteria MB-1 to MB-9, no-hardcoding rules H-1 to H-10, QA-only oracle | — | `docs/next-phase/reviews/mobile-banking-scenario-requirements.md` |
| W4 | Lara's independent challenge of design v2: assumptions and failure scenarios; recompute the expected demo results | Lara | **Done** (commit 312bc41): 34 findings (2 blockers, 19 major, 13 minor). Core demo numbers reproduce; the missing-information oracle is incomplete. Proposed v2 scenarios. | W1 | `docs/next-phase/reviews/qa-design-review.md` |
| W5 | Adam responds to the findings from Abd and Lara; records unresolved disagreements; agrees one demo scenario; splits implementation into two parallel work packages | Adam | **In progress** | W1, W2, W4 | `docs/next-phase/reviews/architect-response.md` |
| W6 | Abd updates requirements and acceptance criteria after Adam's response | Abd | Waiting | W5 | `requirements.md` |
| W7a | Append-only decision ledger (B-01): ledger, history in the briefing, preview mirror | Omar (Dev-1) | **Done**, awaiting QA (commit 5458d37): 26 new tests, 161 total pass; e2e PASS on server and preview; per-country tamper-evident chain; history in the briefing | W1 |
| W10a | Lara's independent validation of the decision ledger | Lara | **Done**: 17 PASS, 2 FAIL (look-alike names get past four-eyes; mobile overflow), 1 partial; 5 defects and 5 concerns | W7a |
| W7a-fix | Fix ledger defects D1–D5, C1 (other websites could add log entries), C2 | Omar (Dev-1) | **Done** (commit 0ebc597): 31 new tests, 192 pass; e2e PASS on server and preview | W10a |
| W10b | Re-test of the ledger fixes | Lara | **In progress** | W7a-fix |
| W7 | Implementation, part A: recovery classification and lifecycle, labels, review tiers, baseline metrics | Omar (Dev-1) | Waiting | W5 | `src/cmon/*`, tests |
| W8 | Sprint 1 implementation, part B: catalogue, dictionaries, dependency mapping, correlation, explainable recommendations, mobile banking scenario | Tala (Dev-2) | Waiting | W1 sprint plan, W3, W5 | `src/cmon/*`, tests |
| W9 | Portal update: intelligence view, risk-based review, history | Omar or Tala | Waiting | W7, W8 | `src/cmon/web/*` |
| W10 | Lara's independent validation of the implementation against the acceptance criteria and demo oracle | Lara | Waiting | W7–W9, W6 | QA report |
| W11 | Updated portal preview and screenshots | Zain | Waiting | W10 PASS | preview page |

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

## Zain's review of design v2 (routine items, resolved within the team)

- **Scope check:** Adam's sprint plan moves the decision ledger to Sprint 2 and baseline measurement to Sprint 3. Emi approved both for this delivery. They stay in this delivery: the ledger has started (W7a), and baseline measurement is in W7. Sprints are used only to order the work.
- **Two demo scenarios:** Adam's JO scenario (24 alerts) and Abd's XA/XB scenario (29 alerts) differ. One scenario will be agreed in W5.
- **Unverified numbers:** Adam's expected demo results were worked out by hand. Lara recomputed them in W4: the core numbers match, and the missing-information list is incomplete.

## Questions for Abd (W6)

- C3 (from Lara): a new alert added to an incident waiting for approval stays approvable without review. Should it force re-review?
- QA-HIS-06 (from Lara): which name variants count as the same person?
- R2.1: should other refused actions be logged too?

## Pending decisions for Emi (raised by Abd)

- **Q1 (from BA-13):** CMON should never hold back an administrator call. Approval would apply to the recorded decision, not to making the call. This needs your decision.
- Abd's other sponsor questions are in `docs/next-phase/reviews/ba-review.md`, at the end.

## Log

- 2026-12-22: Omar delivered the ledger fixes (0ebc597). Zain's check: 192 passed, demo 3/1/1. Lara started W10b.
- 2026-12-22: the team was given permanent names (presentation only; responsibilities unchanged).

- 2026-12-22: sponsor authorised the next sprint scope. W1 (Adam) and
  W2/W3 (Abd) started in parallel.
- 2026-12-22: W10a done (Lara): the ledger is append-only, chains verify, and JS and Python hashes match. Display and input defects went back to Omar (W7a-fix).
- 2026-12-22: W7a done (Omar, ledger). Integrated into the branch; Zain's check: 161 passed, demo 3/1/1. W10a (Lara) started.
- 2026-12-22: W4 done (Lara). Blockers: QA-D-01 ("NOT restored" read as a recovery), QA-D-02 (a silent source can still pass recovery validation). W5 (Adam) started.
- 2026-12-22: W1 done (Adam). W4 (Lara) and W7a (Omar, ledger) started in parallel.
- 2026-12-22: W2 and W3 done (Abd). Blockers: BA-05 (recovery confirmed by
  quiet period alone), BA-13 (an administrator call could wait for approval),
  BA-24/26/28 (no criteria for the new intelligence items), BA-32 (segregation
  not tested at every layer). They go to Adam in W5.
