# CMON project board

Last updated: 2026-12-23 (UTC) by Zain (Project Coordinator).
Branch: `claude/gracious-ride-srn1fm`. **PR #1 is open and unmerged; Owner decides the merge.** Synthetic data only.

## Virtual office

| | Person | Role | Character | Personality | Agent | Working on now |
|---|---|---|---|---|---|---|
| 👑 | **Owner** | CEO & Founder (sponsor) | **The Visionary**: "Intelligence, not more screens." | Sets direction, approves scope, decides the merge | — | Sponsor decisions; PR #1 merge (stays open until Owner approves) |
| 📋 | **Abd** | Technology Business Analyst (CMON and AIOps) | **The Operator's Advocate**: "Show me what the analyst sees at 3 a.m." | Methodical, operator-first. Gathers CMON business requirements, analyses operational workflows, finds gaps, defines use cases and writes acceptance criteria. Works closely with Adam, Tala, Omar and Lara. | `requirements-analyst` | V-3 done; on call |
| 🏛️ | **Adam** | Lead AI Architect | **The Cartographer**: maps every dependency. "If it isn't in an ADR, it wasn't decided." | Calm systems thinker; explicit trade-offs; records decisions in ADRs | `ai-architect` | V-1 and V-2 done; on call |
| 🔧 | **Omar** | Software Developer (Dev-1) | **The Craftsman**: "Red test, green test, small diff." | Pragmatic, test-first, small diffs | `cmon-builder` | W7c batch, §9.10, Q7a and Decision Center v5 done; waiting for QA |
| 🧠 | **Tala** | AI Developer (Dev-2) | **The Detective**: follows the evidence to the root cause. "Change the facts and I'll change my answer." | Inventive, evidence-driven; proves ideas with synthetic scenarios | `cmon-builder` | **V-5** noise reduction without a catalogue: review and baseline |
| 🔍 | **Lara** | QA Engineer | **The Stress-Tester**: "Show me the output, not the claim." | Constructive sceptic; quotes only output she ran; never softens a FAIL | `qa-tester` | **V-6** demo answer key, then Decision Center v5 and Omar's batch re-test |
| 🗂️ | **Zain** | Project Coordinator | **The Air-Traffic Controller**: "Nothing lands without a clear runway." | Concise; keeps this board current; escalates only what needs Owner | main session | Coordination, integration, consolidated assessment |

Each person except Owner and Zain is a separate Claude Code project agent with its own context. They work through files in the repository and Zain's hand-offs. The names are display names for those agents.

**Disclosure.** Abd's work is done by the `requirements-analyst` agent. If Abd is also a person on the team, that person's own review is still needed. The v1 design package (commit `b101695`) was written by the main session (Zain) before the roles were split.

## Consolidated board (updated 2026-12-24): two functional workstreams

Owner decisions (2026-12-24): operational window defaults to the last 2 hours; uploaded historical files default to the entire dataset with optional date/time filter; history optional; EOL hidden; ML study must not delay the two modules. Shared contract: contracts §7 (0f6909b).

Rules: parallel work on own branches; synthetic data only; no history prerequisite (configurable window incl. last 2 h); nothing auto-suppressed or auto-changed; no merge into `main` without the Owner's approval. Team branch: `claude/gracious-ride-srn1fm`.

| Owner | Workstream | Current activity | Completed deliverables | Dev status | Test status | Blockers | Next deliverable |
|---|---|---|---|---|---|---|---|
| Omar | WS1 Noise | Analysis window (§3.6); noise detection engine: storms, flapping, false-positive candidates, self-recovered, evidence-based recommendations | progressive_view, EX-1..EX-4 (merged 9f13594) | In progress | Nour: window + noise tests | None | Window API + `noise` engine commit |
| Tala | WS1 Noise | Noise breakdowns (country, application, component, source, severity), effort/cost savings estimate, `/api/noise`, module page from shared components | Portal v2 (held for Owner review), components started | In progress | Nour gates on hand-back | Lara's mockups for final look | Working noise module page (functional styling) |
| Dev-2 | WS2 Alert gaps | Gap engine: defined vs observed, unmonitored components, duplicate/conflicting rules, threshold suspects, silent rules, blind spots, recommendations with evidence and confidence; `/api/alert-gaps` | Intake, KB view (merged); Defined Alerts, inventory, location sources (71e2513) | In progress | 71e2513 in Nour's gate | None | Gap engine commit + functional page |
| Abd | WS1 + WS2 | Functional spec per workstream: rules, calculations, outputs, edge cases, acceptance criteria | Sprint 1 criteria, requirements and AI gap, S2-1..S2-12 | In progress | n/a | None | `sprint-2/ws1-noise-spec.md`, `ws2-alert-gaps-spec.md` |
| Lara | WS1 + WS2 UI | Enterprise mockups for both modules, desktop and mobile | Portal design direction, phone reviews | In progress | n/a | None | Noise and Alert-gap mockups for Owner review |
| Adam | Architecture | Shared services and module contracts (window filter, breakdowns, evidence/confidence, export), KB integration, reviews | Contracts v1, §3.6 window, on-prem AI architecture, capability classification | In progress | n/a | None | Contracts §7 (both module schemas) |
| Nour | QA | Accuracy, edge-case, data-quality and regression scenarios for both modules; gate Dev-2 71e2513 | Regression gate, S1 tests, AI validation scenarios (merged) | In progress | Gate green at b4e76c6 | None | WS1/WS2 test suites |
| Zain | Coordination | This board, merges on Adam's approval and Nour's pass, previews | Merges 001d686, 9f13594, b4e76c6 | Ongoing | n/a | None | First working module previews |

Paused (lower priority, resumable): Omar's offline ML study; Omar's correlation_graph (if not near done); Tala's portal assistant polish.

## Sprint 1 (started 2026-12-23): intelligence-first portal, whole team in parallel

Goal and rules: `docs/next-phase/sprint-1/brief.md`. Nothing merges into `main` without the Owner's approval.

| Person | Role | Sprint 1 task | Status |
|---|---|---|---|
| Adam | Lead architect | Shared contracts (`sprint-1/contracts.md`), reviews, integration decisions | In progress |
| Abd | Business analyst | Sprint acceptance criteria (`sprint-1/acceptance.md`), answers to the team | In progress |
| Tala | Lead developer | Intelligence-first portal UI, module integration, phone and export preview | In progress |
| Dev-2 | Backend developer | Mapping-driven intake with dry-run report; KB API with DOCUMENTED / INFERRED / MISSING edges | In progress |
| Omar | AI and analytics engineer | Progressive analysis with and without KB, noise summary, method labels; preview storage isolation fix | In progress |
| Nour | QA engineer | Regression gate per branch, Sprint 1 acceptance tests, count reconciliation check | In progress |
| Lara | Product and UX review | Finish demo and isolation findings; review the portal against the Owner's words | In progress |
| Zain | Coordinator | Board, merges on Adam's approval, sprint-end phone preview | In progress |

## Current status (2026-12-23)

**Owner priorities now:** the vision alignment against the three core outcomes (cross-layer correlation, Monitoring Intelligence, noise reduction), one end-to-end Mobile Banking demonstration before implementation approval, and the Decision Center conflict fix. Monitoring Intelligence is **not** being implemented until the Owner's review.

| # | Item | Owner | Status | Output |
|---|---|---|---|---|
| CA-1 | Consolidated assessment: Monitoring Intelligence, AI implementation roadmap, pilot scorecard, unseen-scenario validation, audit trail, BQ-1..26 | Zain (from Abd, Adam, Lara) | **Delivered for Owner review**; held open to add the vision alignment | Claude Doc "CMON Monitoring Intelligence and AI roadmap: consolidated assessment" |
| V-1 | Branch assessment of main, claude/gracious-ride-srn1fm and claude/laughing-dirac-eb3zir | Adam | **Done** (dde97af): the earlier VS Code/Copilot implementation is not in this repository; the Owner is checking the local workspace. Not a blocker | `vision-alignment/branch-assessment.md` |
| V-2 | Architecture and business alignment with the three outcomes; graph approach (no graph DB); demo design (15 components, 26 alerts) | Adam, Abd | **Done** (626b115, dde97af) | `vision-alignment/architecture-alignment.md`, `business-alignment.md` |
| V-3 | Knowledge-source intake checklist; then flexible source mapping templates (no fixed file formats) | Abd | **Done**: checklist (4c1b1bb) and mapping templates | `vision-alignment/source-intake-checklist.md`, `source-mapping-templates.md`, `templates/` |
| V-4 | Mobile Banking demonstration fixture on today's engine | Tala | **Built** (aef7c31); results not yet verified by QA | `vision-alignment/demo/` |
| V-5 | Basic noise reduction on actual alerts without a full catalogue: review, synthetic datasets, baseline per knowledge level; then non-overlapping fixes within approved rules | Tala | **In progress** | `noise-baseline/` |
| V-6 | Demo answer key sealed before the run; independent run of the demonstration | Lara | **In progress** | `reviews/qa-vision-demo-plan.md` |
| DC-1 | Decision Center: conflicting submissions detected and shown, never silently overwritten (DC1R-04, v5) | Omar, Lara | v5 built, Omar's tests pass; **waiting for Lara's re-test**; not published | scratchpad v5 |
| W7c+ | Class-review fixes, repeat class action refused, R16 `/api/situations`, trigger direction, Q7a successor side log | Omar | **Merged** (142870e; 1072 tests pass, demo unchanged); waiting for Lara's re-test | `src/cmon/*` |
| W10c | Independent test assets and one-command regression suite | Lara | **Done** (95e0951): no new failures; 6 known open lines | `reviews/qa-suite/run_all.sh` |

**Still waiting for Owner decisions:** CA-1 decisions (SD-1, audit trail, AIR-1..5, AV-1..5, MQ-9/10), BQ-1..35, Adam's vision questions (VA-1/VA-2/VA-13, endpoint on alerts, hostname/IP home, hosting roles), KB K-1..K-7, SDN-1..10, office avatar file names. PR #1 stays open and unmerged.

The tables below are the history of earlier work items.

## Work items

| # | Item | Owner | Status | Depends on | Output |
|---|---|---|---|---|---|
| W1 | Design v2: apply the sponsor decisions and corrections; logical architecture, data flow, dictionary schema, dependency model, correlation strategy, local model alternatives, 15 decisions, sprint plan | Adam | **Done** (commit 423171c): 7 new design docs, ADR-010 to ADR-013, D1–D15 plus new D16–D23, sprint plan | Sponsor decision | `docs/next-phase/*` |
| W2 | Abd's independent review of requirements, analyst flow and criteria | Abd | **Done**: 33 findings (6 blockers, 18 major, 9 minor), 9 sponsor questions | — | `docs/next-phase/reviews/ba-review.md` |
| W3 | Mobile banking demo: operational requirements and test oracle | Abd | **Done**: 29 synthetic alerts (XA, XB), criteria MB-1 to MB-9, no-hardcoding rules H-1 to H-10, QA-only oracle | — | `docs/next-phase/reviews/mobile-banking-scenario-requirements.md` |
| W4 | Lara's independent challenge of design v2: assumptions and failure scenarios; recompute the expected demo results | Lara | **Done** (commit 312bc41): 34 findings (2 blockers, 19 major, 13 minor). Core demo numbers reproduce; the missing-information oracle is incomplete. Proposed v2 scenarios. | W1 | `docs/next-phase/reviews/qa-design-review.md` |
| W5 | Adam responds to the findings from Abd and Lara; records unresolved disagreements; agrees one demo scenario; splits implementation into two parallel work packages | Adam | **Done** (commit 11f5f74): 67 findings answered (55 accepted, 9 accepted with changes, 0 rejected, 3 for Owner); 6 disagreements recorded; one XA/XB scenario; a QA-only oracle (hand-computed, not yet run) | W1, W2, W4 | `reviews/architect-response.md`, `demonstration-scenario.md`, `sprint-plan.md` |
| W6 | Abd finalises requirements wording after Adam's response; answers Lara's ledger questions; states his position on the disagreements | Abd | **Done**: 35 v2.1 items agreed (0 disputed), 5 new criteria, 6 withdrawn with IDs kept; concedes D-1, D-5, D-6, holds D-3, compromises on D-2 and D-4 | W5 | `requirements.md`, `analyst-flow.md`, `reviews/ba-w6-notes.md` |
| W7a | Append-only decision ledger (B-01): ledger, history in the briefing, preview mirror | Omar (Dev-1) | **Done**, awaiting QA (commit 5458d37): 26 new tests, 161 total pass; e2e PASS on server and preview; per-country tamper-evident chain; history in the briefing | W1 |
| W10a | Lara's independent validation of the decision ledger | Lara | **Done**: 17 PASS, 2 FAIL (look-alike names get past four-eyes; mobile overflow), 1 partial; 5 defects and 5 concerns | W7a |
| W7a-fix | Fix ledger defects D1–D5, C1 (other websites could add log entries), C2 | Omar (Dev-1) | **Done** (commit 0ebc597): 31 new tests, 192 pass; e2e PASS on server and preview | W10a |
| W10b | Re-test of the ledger fixes | Lara | **Done**: all 7 original findings PASS; 2 new medium defects (D6: an unreadable entry other than the first leaves the incident actionable; D3b: invisible characters that aren't format characters still get past four-eyes). The ledger is **not done yet**. | W7a-fix |
| TD-1 | Technical debt: legacy multi-country views are not API-segregated (synthetic demonstrations only, labelled). API-level segregation and authorized cross-country management visibility must be designed (Adam), specified (Abd) and independently validated (Lara) before any real-data pilot | Adam, Abd, Lara | Open: pre-pilot gate | SD-6 |
| DC-1 | Decision Center defect: the SD-6 submission arrived with page text in every field. Zain made a root-cause fix (form fields built with DOM APIs). Omar reviews it independently and fixes anything further (in progress); Lara then validates the full submit-and-sync workflow on his result | Omar, Lara | **In progress** (separate from the CMON sprint) | — |
| UX-1 | CMON Intelligence Hub design: review the current portal and analyst journey; design system (type, colours, components, navigation); executive dashboard, alert intelligence, incident investigation, correlation and dependency views, AI recommendations with evidence and decision history, assistant panel, predictive-insights concept; desktop and mobile; interactive prototype for CEO approval **before** any frontend build | Nour (with Abd, Adam) | **Delivered for CEO approval**: ux-review, design system, interactive prototype, handoff. Recommended scope N0 (restyle of approved items); optional items need Owner's pick | — |
| W5f | API contracts (engine to backend, backend to UI, module ownership) so Tala, Omar and Nour can work in parallel; AI and intelligence roadmap (correlation, application intelligence, SLM/RAG design under DLP, predictive), as proposals | Adam | **Done**: api-contracts.md, intelligence-roadmap.md (proposals; SDN-1 to SDN-10, none urgent), ADR-014 proposed | — |
| W6f | Operational workflow refinement; proposed next capabilities with scenarios, KPIs and acceptance criteria; KPI framework | Abd | **Done**: capabilities-next.md (proposed; four core capabilities in depth; KPIs VK-1 to VK-6), ba-w6-notes §10, design review of UX-1. Section 1 to re-align with W5g | — |
| W10c | Independent test assets: datasets for W7b, W8c and W8d, AI accuracy harness, security scenarios, one-command regression suite | Lara | Queued after DC-1 validation; re-test of W10b2-01 comes first | — |
| W7a-fix2 | Fix D6, the invisible-character part of D3b, R3.17 (a new alert must be reviewed before approval) and R2.9 (the approver must differ from every submitter). Cross-script look-alikes (Cyrillic or Greek letters) are recorded as a known limit of typed names until bank sign-in exists (PR-01). | Omar (Dev-1) | **In progress**: D6 and D3b re-run on bdff733 and still open | W10b |
| W7b | SD-4b follow-up review (sprint-plan §9.5): material-change comparator for triggers T1–T7; automatic DRAFT follow-up record opened by `cmon-system`, linked by `follow_up_of`; nothing is approved or closed automatically | Omar (Dev-1) | **Done (W7b-1)**: integrated, 813 tests; W7b-2 (new triggers) next | W7a-fix2, W8-fix3, W6c |
| W7c | SD-2 class review (one action per equivalence class; every alert ID kept in the ledger) and the SD-3 override direction (§9.6.1) | Omar (Dev-1) | Queued after W7b (size M) | W7b, W6d |
| W8c | SD-3 recovered-CRITICAL checks K0–K6 and Rule 1R; SD-5 verified versus not-verified ownership; variants V-SD3 and V-OWNER (§9.6.2–3) | Tala (Dev-2) | **Done**: integrated, 874 tests | W6d |
| W8e | Snapshot gaps (max_severity, effective_criticality, affected_applications, impact value and threshold) and an explainability block (why / why not / what would change it), using existing rules only | Tala (Dev-2) | **Done**: integrated, 882 tests | — |
| W5g | Detailed design for the prioritized core intelligence: cross-source correlation, application dependency mapping, probable root cause ranking, predictive intelligence (deterministic, no LLM) | Adam | **Done**: §9.10 (C2 alias table plus C1 edge labels; graph additions G1–G10; why-not reasons and conflict C13; PI-1 recurrence watch; PI-2 outlook pending SDN-11) | Owner's priority |
| W8f | Dependency graph output for the UI and a correlation and root-cause evaluation harness on synthetic data; then build to W5g | Tala (Dev-2) | **Parts 1–2 done; part 3 (build §9.10) in progress** | W5g |
| FC-1 | Controlled grouping of CRITICAL alerts: **future candidate only**, needs evidence of actual operational need (Owner) | — | Not started | — |
| W5d | Design for SD-7 (application-specific group acknowledgement), SD-8 (material-change triggers, per-application thresholds), SD-9 (independence exclusion); conflict check (§9.7) | Adam | **Done**: §9.7, nothing escalated | SD-7/8/9 |
| W8d | SD-7 unified group acknowledgement: `acknowledgement.py` plus the `review_profiles` loader (§9.7.1); critical path | Tala (Dev-2) | **Done**: integrated (760 passed); Lara validates in W10d | W5d, W6d |
| W10b | Re-test of W7a-fix2/fix3; SD-7 false-grouping risk and workload reduction | Lara | Queued | W7a-fix3, W8d |
| W8-fix4 | Snapshot key `alert_ids` (precondition E, §9.6.6 Q1) | Tala (Dev-2) | **Done**: integrated (642 passed) | §9.6 |
| W6d | Criteria for SD-2, SD-3 and SD-5; R12 updates for §9.6.6; mark the "depends on SD-n" rows as decided; rename the R3.16 button | Abd | **In progress** | §9.6 |
| W8-fix3 | `assessment_snapshot` gains `customer_impact`, `episode_states` and `conflict_signals` | Tala (Dev-2) | **Done**: integrated (639 passed) | §9.5 |
| W6c | Acceptance criteria for SD-4b follow-up (T1–T7, the not-material cases, DRAFT creation, carried-over reviews, four-eyes) | Abd | **Done**: R12.1–R12.22; 7 conflicts noted; 2 questions for Owner (SD-8, SD-9), 8 for Adam | §9.5 |
| W7 | Dev-1 package: labels, model extension, recovery classification and groups, lifecycle with recovery evidence, review tiers enforced (Python and preview), record_call, country scope, baseline metrics | Omar (Dev-1) | **Done (phase 2)**: merged; real modules run with Tala's, no stand-ins | W5 |
| W8 | Dev-2 package: vocabulary, reference data (catalogue, dictionaries, sources, policies), correlation and root-cause ranking, situation explanation with missing information, mobile banking scenario data, demo CLI, read-only Situations view | Tala (Dev-2) | **Done (phase 2)**: reference data, correlation and ranking, per-country report, XA/XB scenario with 10 variants, Situations view; 459 tests pass. End-to-end runs use test stand-ins until Omar's W7 modules land. | W5 |
| W8-fix | Adam's rulings (sprint-plan §9.3): Related events shows one joining link per episode plus a count, with the full list kept in JSON; a lint warning for an ignored dictionary recovery_policy; the SINGLE confidence line keyed on one candidate | Tala (Dev-2) | **Done**: integrated | W8 |
| W8-fix2 | Fill TierInput.leading_group_ids so conflict signal 3 fires | Tala (Dev-2) | **In progress** | W7 |
| W9 | Portal update: intelligence view, risk-based review, history | Omar or Tala | Waiting | W7, W8 | `src/cmon/web/*` |
| W10 | Lara's independent validation of the implementation against the acceptance criteria and demo oracle | Lara | **NOT DONE** (71 PASS, 7 FAIL): High W10-01, W10-02 → W7a-fix3 (Omar); re-test after the fix | W7–W9, W6 | QA report |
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

- **Scope check:** Adam's sprint plan moves the decision ledger to Sprint 2 and baseline measurement to Sprint 3. Owner approved both for this delivery. They stay in this delivery: the ledger has started (W7a), and baseline measurement is in W7. Sprints are used only to order the work.
- **Two demo scenarios:** Adam's JO scenario (24 alerts) and Abd's XA/XB scenario (29 alerts) differ. One scenario will be agreed in W5.
- **Unverified numbers:** Adam's expected demo results were worked out by hand. Lara recomputed them in W4: the core numbers match, and the missing-information list is incomplete.

## Questions for Abd (W6)

- C3 (from Lara): a new alert added to an incident waiting for approval stays approvable without review. Should it force re-review?
- QA-HIS-06 (from Lara): which name variants count as the same person?
- R2.1: should other refused actions be logged too?

## Decisions for Owner

**SD-1 to SD-5 and SD-4b were decided by Owner on 2026-12-22.** See `docs/next-phase/sponsor-decisions.md`. SD-1 and SD-4 match the defaults. **SD-2** changes a default: repeats with equivalent evidence may be reviewed once as a group. **SD-3** and **SD-5** refine defaults. Adam is assessing the design impact (W5c).

Pending in the CEO Decision Center:
- **SD-6**: accept that the legacy multi-country views are not API-segregated (disclosed prototype limit)?
- **SD-7**: confirm the tier A eligibility list (D3).
- **SD-8**: SD-4b: does "changes" mean increases only?
- **SD-9**: may the original approver also approve the follow-up?

## Unresolved disagreements between Abd and Adam (for Owner to rule on if she wishes; none blocks work)

| # | Topic | Abd | Adam |
|---|---|---|---|
| D-1 | How many dependency hops can link two alerts | Up to 4 | 2 |
| D-2 | Root-cause ranking method | Time first, 30 s clock tolerance | Points-based score, 60 s tolerance, plus a timing feature and a printed line when timing decides the result |
| D-3 | Label for approved reference lookups | DERIVED | Adam adopted Abd's rule (Lara had said INFERRED) |
| D-4 | Shared storage linking unrelated applications | (Lara: refuse the link) | Keep the link, flag it, add a conflict item, require full review |
| D-5 | Rule H-10 (removing a conflicting alert) | Removes every conflict | Removes only its own conflict item |
| D-6 | Healthy-storage alert as counter-evidence | Show it | No generic rule yet; moved to the backlog |

After W6, Abd concedes D-1, D-5 and D-6, holds D-3 (Adam already adopted his rule), and proposes compromises on D-2 and D-4 for the backlog. **No disagreement remains that blocks this delivery.**

## Pending decisions for Owner (raised by Abd)

- **Q1 (from BA-13):** CMON should never hold back an administrator call. Approval would apply to the recorded decision, not to making the call. This needs your decision.
- Abd's other sponsor questions are in `docs/next-phase/reviews/ba-review.md`, at the end.

## Log

- 2026-12-22: Joint AI architecture review (Adam + Abd) per Owner directions committed (22b3ef9) and consolidated into the Owner's review document with architecture diagram and roadmap; decisions 1-9 pending. DC1R-02 v4 (Omar) with Lara for re-test; not published.
- 2026-12-22: AI capability assessment SR-1..SR-6 (Adam technical, Abd business) consolidated into the Owner's review document; decisions A-1..A-8 pending. Tala fixed R12.4-21a (Not-comparable order T2, D2, T4, T5, D5, T8): **1026 passed**, demo 3/1/1, mirror parity 8/8. Lara's repro expects pre-W6e lines without D2/D5/T8; Lara to update her repro, Abd to update R12.21 example lines. Abd confirmed CRITICAL always forces tier C (ADR-004, review.py:168).
- 2026-12-22: Lara's W10d re-test at 4abb426: **W10d-01..05 and R12.4d PASS; W10d accepted.** Earlier Lows R14.10, EX-1, C-1, C-2 pass. Open: R12.4-21a (Low, new: Not-comparable codes out of R12.21 order) for Tala; C-3 (Low, R17 404) with Omar's A-4/R17 item. R12.15b/c untested pending W10c.
- 2026-12-22: KB four-domain assessment consolidated (Adam gaps and addendum, Abd business fields, Tala and Omar code reuse, Lara validation scenarios) into the Owner's review document; decisions K-1..K-10 pending. Owner registered SR-1..SR-6 (AI capabilities); Adam and Abd assessing. DC1R-02: the in-page db has no versions, so Omar's v3 cannot close the race; v4 (merge-keyed page events, no history-array rewrite) requested. DC1R-01 withdrawn by Lara.
- 2026-12-22: Lara's re-tests. **Four-eyes W10b3-01 and W10b2-04: PASS** (20 look-alike name forms refused; broken-chain open refused). **DC-1: NOT ACCEPTED.** All ten DC1-01..10 now pass, but DC1R-02 (Low-Medium, Omar): the page saves without a version check, so a history entry written between its read and save is lost. DC1R-01 (name label) was tested on a pre-rename copy; the live page already writes 'Owner (CEO)', to be confirmed by Lara. DC1R-03 fixed in decision-center-sync.md. Root cause of SD-6/SD-10 still unknown; no evidence for the iPhone.
- 2026-12-22: Adam confirmed Tala's PI-2 readings 1–4; item 5 corrected (XS, Tala): `describe()` must list all three forecast parameters when any differs from its default. Harness false links (coincident switch warnings) recorded as a known limit, no change; revisit only with labelled pilot data. Sprint-plan §9.10.4 updated.
- 2026-12-22: Tala's W5g steps 5–6 and Q-U5 merged: harness link precision/recall, unmapped rate and a baseline gate (PASS; link precision 0.78, false links all from the coincident switch warnings); planted-history generator; PI-2 recurrence outlook computed but hidden from every analyst output (SDN-11), all mobile items `insufficient_history`; recovery-confirmed graph status names its evidence. Zain re-ran: **1024 passed**; demo 3/1/1; harness gate PASS. Adam to confirm Tala's five 9.10.4 readings; PI-2 stays hidden until Lara's gate.
- 2026-12-22: Omar's W10d fixes merged: 'Mark all reviewed' removed and multi-alert tier C review refused (W10d-01); actor cmon-system (W10d-02); system names refused for people (W10d-03); R12.4d reason gives value and threshold. W10d-04/05 confirmed fixed by 65d8bfe. Zain re-ran: **1002 passed**; demo 3/1/1; analyst_flow PASS. All await Lara's re-test.
- 2026-12-22: Tala's W5g steps 3–4 merged: cross-tool aliases (C2; exact match, per country, three-person approval), variants V-ALIAS and V-ALIAS-NOFILE, PI-1 recurrence watch (calculated by rule; the outlook never appears in the analyst view), EX-1 and R14.10 fixes. Zain re-ran: **979 passed**; demo 3/1/1; harness 15/15 correct, 16/16 stable. Steps 5–6 next.
- 2026-12-22: Merged Omar's DC-1 page fixes, W10b3-01 and W10b2-04 fixes (f471e92), W7b-2 triggers, contract alignment and R14.14 (65d8bfe), plus Tala's W5g steps 1–2 (graph G1–G10, why-not, C13). Zain re-ran: **955 passed**; demo 3/1/1; harness 13/13; blank-looking separators are now the same person. Lara's W10d (at 6f1bdff, before these merges): not done; High W10d-01, 'Mark all reviewed' works on tier C. SDN-11 approved (PI-2 hidden until Lara's gate). Sponsor name replaced with 'Owner'.
- 2026-12-22: Lara's W10b3 re-test: **not done**, 9 of 12 criteria PASS. W10b2-01 is fixed: names with no visible characters are refused at every action. **New High W10b3-01, confirmed by Zain:** a blank-looking character in place of the space ('Ana\u2800Lee') is treated as a different person from 'Ana Lee', so the submitter can approve their own record. W10b2-04 is half fixed: on a broken chain, opening a record is still accepted (R2.10). Omar fixes both straight after DC-1, ahead of W7b-2.
- 2026-12-22: Adam's W5g (§9.10) landed: build-ready design for the four core capabilities, using existing rules only (no change to any recommendation, tier, trigger or class). API contract updated to match the merged names; Nour's 9 questions answered. Tala builds it in the order: graph, why-not, aliases, PI-1, harness. PI-2 is held for SDN-11 (Owner).
- 2026-12-22: Abd's W6f: proposed criteria for correlation (alias table), dependency mapping, root-cause display and predictive patterns; KPIs, with the finding that time to correct contact can't be measured from the ledger. His review of Nour's design found that no step is added; condition F-1: the approval view must show all 15 R3.15 elements on one screen; remove 'Mark all reviewed' from Full review (R3.4, R13, R16.7). He corrected Omar's R12.1 reading: calls and external references stay accepted on approved records.
- 2026-12-22: Tala's contract alignment and W8f parts 1–2 merged. Zain re-ran: **894 passed**; demo 3/1/1; harness: leading candidate correct in 13 of 13 scored cases, rank and grouping stable in 14 of 14. Five differences between the contract and the merged code have been sent to Adam.
- 2026-12-22: Lara's DC-1 validation: **not done**. 18 of 28 checks pass, 9 fail, 1 is information only. Defects: 2 Medium (DC1-02, a stale confirmation can reappear; DC1-08, procedure gaps) and 8 Low. Both garbled shapes seen so far (SD-6, SD-10) are refused, and legitimate pastes are accepted. Omar's version stays live. Omar is fixing DC1-01 to 07, 09 and 10 first. Zain closed DC1-08 in decision-center-sync.md. The cause is still not reproduced. DC-1 stays open until Lara's re-test passes.
- 2026-12-22: Nour's UX-1 delivered (docs/design/): 16 portal findings (the CALL is buried about 6,500 px down; the call control is below the fold; 'Mark all reviewed' sits next to Full review, among others), a dark-first design system with WCAG AA tokens, and a six-screen interactive prototype for desktop and mobile with an assistant drawer. No workflow redesign. Awaiting Owner's approval; no frontend build until then.
- 2026-12-22: Tala's W8e merged (882 passed; demo 3/1/1). Owner: no CRITICAL grouping study (FC-1, future candidate only). Core intelligence prioritized: Adam W5g design, Tala W8f, Abd's criteria in W6f. DC-1 stays open until Lara's QA passes.
- 2026-12-22: Adam's W5f: API contracts (engine to backend, HTTP to UI, module ownership, additive change rule; gaps G-1 to G-9) and the intelligence roadmap (correlation C1–C5, application intelligence, on-premise SLM/RAG design only, predictive; proposals for Owner). §9.9 corrects the K3 data-start text, the V-RECUR code (T4) and the V-IMPACT-HI count (0).
- 2026-12-22: DC-1 recurred: Owner's SD-10 page submission (14:40) had page text interleaved with her own lines. This rules out a pure form-parsing cause: her real typing is present between copies of the page's on-screen text. Omar's guarded version (confirm step, read-back, typed-text and page-text guards) made live at 14:44, ahead of Lara's validation because the live page was failing. Lara's validation continues.
- 2026-12-22: SD-10 decided: global limits approved (CRITICAL always individual; WARNING default; application profiles may allow MINOR and MAJOR classes; escalation never delayed). Matches what is built; no change. Decision Center counter 0.
- 2026-12-22: Omar's W7b-1 (linked follow-up review: table-driven comparator, B′ re-assessment, SD-9 exclusion on all records, remove_groups, approval history) and Tala's W8c (SD-5 verified ownership; SD-3 checks K0–K6 and Rule 1R; variants V-OWNER and V-SD3) merged. Zain re-ran: **874 passed**; demo 3/1/1; both e2e PASS; T2 XA keeps CALL with the checklist. Lara validates both in W10d.
- 2026-12-22: Owner asked for all workstreams in parallel. Running now: Nour (UX-1), Adam (W5f), Abd (W6f), Omar (W7b-1), Tala (W8c), Lara (DC-1 validation, then W10c). Omar's four-eyes fix W10b2-01 and the W10b2 Lows were integrated early from his worktree (a733e7b). Zain re-ran: 775 passed, demo 3/1/1, `person_key('\u3164')` is empty and refused. Lara re-tests next. Tala's SD-5 is committed in her worktree, with SD-3 in progress.
- 2026-12-22: **Priority changed by Owner to the CMON Intelligence Hub.** Virtual office and avatar enhancements paused; all completed work kept. New team member Nour (Senior UI/UX & Product Designer) assigned UX-1. Omar and Tala continue the approved scope: the four-eyes fix (W10b2-01) first, then the intelligence engine (W7b-1, W8c). Adam's §9.8 answers Abd's W6e questions (T8 fires above the threshold, per Owner's word 'exceeded'; broken-chain side log and restoration).
- 2026-12-22: Abd's W6e: every 'pending §9.7' row is now testable (SD-3 to SD-9). Lara's A-6 to A-11 answered: W10b2-02 stands; opening a record on a broken chain is refused (R2.10); `cmon-system`. New sponsor item SD-10 (CRITICAL repeats and class review). Adam to answer W6e-Q1 to Q9 and M2.
- 2026-12-22: Tala's W8d (SD-7 `acknowledgement.py`, `review_profiles`) and W10-04/05/08 merged. Zain re-ran: 760 passed; demo 3/1/1; review actions XA 13 of 19 (T1) and 20 of 26 (T2), matching Adam's estimate. Synthetic counts, not yet validated by Lara. Tala resumes W8c.
- 2026-12-22: Lara's W10b re-test of W7a-fix2 and W7a-fix3: **NOT DONE**. 26 of 30 PASS. W10-01, W10-02 and W10-03 fixed; no other regressions (696 passed; demo byte-identical; 88 mobile runs). **High regression W10b2-01:** a name made only of invisible characters (for example U+3164) gets past four-eyes, because its comparison key is empty. Zain reproduced it. Assigned to Omar as an immediate fix, ahead of W7b-1. Also: W10b2-02 (Medium, R10.11 ledger data still in `/api/state` on unscoped servers) and five Lows. Abd's questions A-6 to A-11.
- 2026-12-22: Adam's §9.7 (W5d): SD-7 tier A and SD-2 class review merged into one mechanism with per-application `review_profiles`; SD-8 decrease triggers D1–D7 and recurrence trigger T8, and the reference-data gate replaced by re-assessing the baseline (Abd's M-7); SD-9 'prepared' defined and applied to all records; SD-6 central view (side by side, no totals, Increment 3). Nothing escalated. Next: Omar W7b-1, Tala W8d (critical path), Abd re-derives A11/A12 and the pending §9.7 rows.
- 2026-12-22: Omar's W7a-fix2 and W7a-fix3 merged (fc41bae). Zain re-ran: 696 passed; demo 3/1/1; mobile_demo exit 0. The d4b repro now refuses approval on a broken chain. e2e situation_flow on the XA V-IMPACT-HI server: PASS (record opened from the situation; customer impact OBSERVED, MB-014 = 12). analyst_flow on the unscoped server: PASS. W10-03 is covered by O-5. W10-04, W10-05 and W10-08 are in Tala's code; W10-06 and W10-07 wait for Abd. Lara re-tests (W10b).
- 2026-12-22: SD-6 decided (approved with conditions), recorded on the same record with no duplicate. TD-1 opened. Decision Center defect DC-1 assigned to Omar (investigation and fix) and Lara (validation), run separately so CMON work isn't interrupted. **All of SD-1 to SD-9 are now decided**, and the Decision Center counter reads 0.
- 2026-12-22: Owner decided SD-7, SD-8 and SD-9, approved with modifications (cc9b793). Relayed to Adam (W5d design and conflict check), Abd (W6d) and Omar (W7b triggers on hold for §9.7). Tala and Lara receive them with their next assignment. SD-6 is still pending: the submitted text was unreadable and Owner has been asked to restate it.
- 2026-12-22: Lara's W10 validation: **NOT DONE**. 71 PASS, 7 FAIL, 6 EXPECTED-OPEN, 3 not testable. The report is correct (88/88 demo runs match her oracle; held-out variants pass; no network; determinism holds). Two High defects block the browser path: W10-01, "Open decision record" returns 404 on the server (an encoded colon in the key); W10-02, the decision record always says customer impact UNKNOWN. Both went to Omar as W7a-fix3. Report: `docs/next-phase/reviews/qa-w10-validation.md`.
- 2026-12-22: Tala's W8-fix4 (`alert_ids`) integrated. Zain re-ran: 642 passed; demo 3/1/1. W8c starts once W6d lands.
- 2026-12-22: Adam's W5c (§9.6) gives designs for SD-2 (equivalence classes; review actions 19→13 at XA T1, hand-computed), SD-3 (checks K0–K6; CALL kept unless all pass, then MONITOR under Rule 1R), SD-5 (verified ownership within 180 days), and answers to Abd's W6c questions. Everything is in this delivery, queued behind the current work. The CEO Decision Center is live in the office preview, backed by its own database: 6 decisions recorded, 4 pending (SD-6 to SD-9).
- 2026-12-22: Abd's W6c done (R12, follow-up criteria). Two questions became sponsor items SD-8 and SD-9; eight design questions went to Adam.
- 2026-12-22: **Owner decided SD-1 to SD-5 and re-confirmed SD-4b**, recorded and relayed. Adam assesses the impact of the changed defaults (W5c) without interrupting the sprint. The CEO Decision Center is being built (Zain), separate from CMON.
- 2026-12-22: Tala's W8-fix3 integrated. Zain re-ran: 639 passed; demo 3/1/1. W7b's data dependency is ready.
- 2026-12-22: Adam's §9.5 turns SD-4b into rules: material change means triggers T1–T7; the system opens a linked DRAFT follow-up that still needs a human analyst and four-eyes approval. In this delivery as W7b (Omar, after W7a-fix2), with W8-fix3 (Tala) and W6c (Abd).
- 2026-12-22: **Owner decided SD-4b**, recorded in `sponsor-decisions.md` and relayed. Tala's W8-fix2 integrated (619 passed): signal 3 now fires, with no tier change. Abd's W6b done: R10.3 rescoped, new R10.10 (banner) and R10.11 (no unscoped intelligence data), and the legacy views listed as a known gap.
- 2026-12-22: Adam ruled on Omar's 10 choices (§9.4): 8 confirmed, 2 corrected. #4: one `tier_assigned` entry at open for briefing-only datasets. #6: an out-of-scope open goes under the pseudo-record `open-attempt`. Also added to W7a-fix2: recompute before submit and approve, and a banner on legacy views. Abd to reword R10.3. **Disclosed prototype limit:** the legacy multi-country views are not country-segregated at the API layer; country-scoped servers are.
- 2026-12-22: Omar's W7 phase 2 merged, with Tala's W8-fix on top (head bdff733). Zain re-ran: **604 passed**; analyst-flow e2e PASS; `mobile_demo` T1 XA exit 0 with real modules; demo still 3/1/1. Lara started W10 independent validation. Omar is on W7a-fix2, Tala on W8-fix2, and Adam is confirming Omar's 10 design choices (§9.4).
- 2026-12-22: Adam answered Tala's questions (§9.3). No interface or oracle change; three small display and lint fixes went to Tala as W8-fix.
- 2026-12-22: Tala's W8 phase 2 integrated (7 commits, cherry-picked). Zain re-ran: 459 passed; `python -m cmon.demo` still 3/1/1. With the stand-ins, T1 XA shows 19 alerts → 12 problem groups, 4 situations; the leader comes from generic rules (base mb-stor-01; V-NET, V-DB and V-CAT each change it). Lara's PASS has to wait until Omar's real modules are on the branch. Interface questions sent to Omar; two design questions sent to Adam.
- 2026-12-22: W5b done (Adam). These are clarifications only: no interface or oracle change. Flap counting is aligned with R1.20; a cross-country `access_denied` entry goes in the target country's chain; groups that join after a record is opened are shown, not added; new evidence never reopens an approved record (new sponsor decision **SD-4b**). Abd's D-2 and D-4 proposals are in the backlog (B-21 to B-24). Clarifications relayed to Omar and Tala.
- 2026-12-22: W6 done (Abd). Follow-ups: design questions to Adam (W5b); two workflow rules added to Omar's queue (W7a-fix2).
- 2026-12-22: the Emira Works virtual office page now shows Abd as Technology Business Analyst (CMON and AIOps) and names the whole team; Owner wears a hijab and a tailored suit.
- 2026-12-22: W10b done (Lara). The ledger isn't done until D6 and D3b are fixed; queued for Omar after phase 2.
- 2026-12-22: shared interfaces from Omar and Tala integrated (987b772). Zain's check: 266 passed, demo 3/1/1. Both started phase 2.
- 2026-12-22: W5 done (Adam). W6 (Abd), W7 (Omar) and W8 (Tala) started in parallel. The developers deliver their shared interfaces first, then Zain integrates them. Developers are told not to read the QA-only oracle.
- 2026-12-22: Abd's role updated to Technology Business Analyst (CMON and AIOps).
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
