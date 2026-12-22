# Design handoff: CMON Intelligence Hub (UX-1)

Author: Nour (Design). Date: 2026-12-22. Status: **for Emi's approval. Nothing here is built.**
Omar and Tala implement only after Emi approves, and Lara validates usability, functional
correctness and security afterwards.

Files:
- [`ux-review.md`](ux-review.md): findings on the current portal and journey (UX-01 to UX-16).
- [`design-system.md`](design-system.md): principles, tokens, components, navigation, responsive.
- [`prototype/index.html`](prototype/index.html): self-contained interactive prototype. Open the
  file in a browser; it makes no network requests and uses synthetic data only. Values are
  illustrative and are not computed by CMON. The engine and QA's own run are authoritative. The
  prototype doesn't read or encode the QA oracle.

## 0. Workflow unchanged (Emi, SD-10 decision: "no redesign of the approved workflow")

The design **restyles and streamlines** the approved workflow. It changes no step, rule, status
or actor. Open from a situation → review per tier (one action per eligible class) → recommend
(system choice preselected, reason for overrides) → submit → independent approval or return →
"Decision approved" → optional "Record external follow-up reference" → linked follow-up review
by `cmon-system` on material new evidence. The call can be recorded at any status and never
waits (SD-1).

What "streamline" means here is presentation only: put what is already computed where the
analyst needs it (CALL first, reasons on alerts, eligibility shown before the approve click), and
remove scrolling and retyping. The "show new evidence" buttons on the approved record exist only
to demonstrate follow-ups in the prototype; they are not product controls.

**SD-10 as decided** is the only rule shown on the class-review screens: CRITICAL alerts are
always reviewed individually; WARNING is the global default limit for one shared action;
application profiles may allow equivalent MINOR and MAJOR alerts together (in the demonstration,
RP-XA-MB allows up to MAJOR; XB has no profile, so RP-GLOBAL applies); escalation is never
delayed. There is no switch or alternative path.

## 1. Screen-by-screen mapping to requirements

Legend: **In scope** = covered by an approved requirement (the design changes only its
presentation). **Approved, later** = approved by Emi, scheduled in a later increment.
**Optional** = presentation that isn't in a requirement; not built unless Emi picks it (§2).
**Concept** = out of scope.

### 1.1 Executive overview (`#overview`)

| Element | Requirement | Status |
|---|---|---|
| Country panels side by side, one response per country, read-only, no totals, no workflow controls | R10.15 (a)–(e), R10.7, SD-6 | **Approved, later** (Increment 3) |
| Banner "Management view (prototype): role not authenticated (TD-2)" | R10.15 (g) | Approved, later |
| Per panel: records by status, situations by recommendation, follow-ups, review actions against alerts ("synthetic test result"), TD and gate status, every figure with its country | R10.15 (c), R6.2, R10.14 | Approved, later |
| CALL headline per country, "Investigate" opens that country's scoped view | R10.15 (c), SD-1 | Approved, later |
| Applications with criticality; customer impact UNKNOWN with reason | R9.9, R4.2 | In scope |

### 1.2 Alert intelligence (`#alerts`)

| Element | Requirement | Status |
|---|---|---|
| Reduction funnel per country, "review actions, not time, not value" | R6.1, R6.4, R13.12, R16.4 (b) | In scope |
| Group table: severity, resource, condition, alert IDs, time, recommendation and rule, situation | R1.10, R9.1, R9.2 | In scope |
| Filters (CALL, CRITICAL, Monitor, No action) | — | Optional (small) |
| Classes of equivalent evidence; a reason on every alert reviewed on its own; the profile named on shared actions | R13.1–R13.6, R16.5–R16.7, R3.18, SD-10 | In scope |
| "Who may share one review action" card (SD-10 as decided) | SD-10, SD-7, R16.3 | In scope |

### 1.3 Situation investigation (`#investigate`)

| Element | Requirement | Status |
|---|---|---|
| CALL banner first: rule, alert, "You may call now…", "CMON sends nothing", "Record administrator call", "Open decision record" | SD-1, R3.12, R12.30, R15.6 | In scope |
| KPIs: alerts, groups, sources, span, criticality, customer impact UNKNOWN with reason | R9.9, R9.11 | In scope |
| Dependency graph with the leading candidate highlighted, roles, scores, unmonitored provider (M2), unmapped resource "not linked" (M1) | R8.3, R8.4, R8.7, R8.10, R9.4, R4.7 | **Optional** visual over existing data (N1) |
| Cross-source swimlane timeline and propagation sentence | R9.11 "Related events", R4.8 | **Optional** visual over existing data (N2) |
| Supporting and conflicting evidence, labelled, with alert links | R8.5, R8.11, R3.6 | In scope |
| Missing information with "what would resolve it" | R9.4, R9.10, R9.12 | In scope |
| Full nine-heading report on demand, order kept | R9.11, R4.6 | In scope |
| XB scope: no edges; same resource names never resolve across countries | R10.2, R4.1 | In scope |

### 1.4 Recommendation (`#recommend`)

| Element | Requirement | Status |
|---|---|---|
| Recommendation, rule ID and version, tier | R9.2, R2.4 | In scope |
| Why: rule and input alert, counterfactual, other groups | R9.8 | In scope |
| Who to contact: INFERRED suggestion, DERIVED ownership NOT VERIFIED, "CMON never calls, pages or notifies anyone" | R9.3, R15.2–R15.6, SD-5 | In scope |
| What would change it: K0–K6, Rule 1R gives MONITOR, never no action | R14.11–R14.13, SD-3 | In scope |
| Confidence wording, margin, sensitivity line | correlation-strategy §3, R8.3 | In scope |
| Candidate cards with F1–F7 points, labels and evidence; alternatives; probable symptoms | R8.3, R8.10, R4.7 | In scope (needs per-feature data in the API, Adam Q1) |

### 1.5 Decision records (`#decisions`)

| Element | Requirement | Status |
|---|---|---|
| CALL banner at the top at every status; "Call already placed at HH:MM by <name>" | R3.12, R3.15 (12), SD-1 | In scope |
| Status and progress (Open → Review → Recommend → Submit → Approve), ending at "Decision approved" | R3.16, R1.9, SD-4 | In scope (same steps as today) |
| Full review: one action per eligible class, reasons, HIGHLIGHTED tags, no "mark all" | R3.4, R13.4–R13.7, R16.7, R3.18, SD-10 | In scope |
| Decision with system choice preselected; downgrade needs a reason | R3.5, R3.13 | In scope |
| Four-eyes panel: opener, preparers, submitters, eligibility shown before the click, Approve and Return disabled for them, Return needs a comment, refusal logged | R2.9, R2.8, R12.17, SD-9 | In scope |
| R3.15 elements in the approval view | R3.15 | In scope (the prototype lists them; the build shows all 15 on one screen) |
| "Record external follow-up reference" | R3.16 | In scope |
| Follow-up card: DRAFT by cmon-system, "Lower than at approval" (D codes) or "Higher than at approval" (T codes), approved record unchanged, call never waits | R12.12–R12.18, R12.23–R12.30, SD-4b, SD-8 | In scope ("Higher than at approval" wording: Abd Q2) |
| Decision history (ledger timeline) | R2.1–R2.7 | In scope |
| Approval history of this chain | R3.15 (15), R12.16 | In scope |
| "Acting as" selector | TD-2 | Prototype stand-in for typed names; production uses SSO |

### 1.6 CMON Assistant (drawer)

| Element | Requirement | Status |
|---|---|---|
| Suggested questions answered by **selecting existing deterministic statements** with their labels and evidence links | R3.6, R3.7 | **Optional** (N3). No new inference, no network |
| Fixed reply for other questions, with "Future · needs sponsor approval" | CLAUDE.md (no LLM) | Future |

### 1.7 Predictive insights (`#predict`)

| Element | Requirement | Status |
|---|---|---|
| Recurrence watch, "2 of 3 in 30 min" against the profile threshold | R12.28 (T8), R12.29 | **Optional** display (N4) |
| Latency trend forecast | — | **Concept**, out of scope |
| Free-form assistant, summaries | — | **Future, needs sponsor approval** |

## 2. What needs Emi's decision

**Recommended for approval (restyle and streamline, no new scope):** N0, the portal rebuilt on
this design system, covering every "In scope" row above. It is the same workflow, data and rules,
presented as designed.

**Optional items.** Each adds frontend work. None is built unless Emi picks it.

| ID | Item | Benefit | Effort and risk (designer's view; Adam to confirm) |
|---|---|---|---|
| N1 | Dependency graph per situation | No rebuilding the chain from text | Needs graph data per situation (Adam Q1); deterministic layout |
| N2 | Swimlane timeline | Timing across sources in one view | Low; data exists |
| N3 | CMON Assistant (deterministic Q&A) | Fast "why" and "what changed" | Low to medium; must be tested like the briefing (no socket) |
| N4 | Recurrence watch display (T8) | Early warning within the approved rule | Low |
| N5 | Short display IDs (`G-XA-01`, `DR-XA-0001`) | Readability; hashes stay available | Must stay deterministic (Adam Q2) |
| N6 | Executive overview before Increment 3 | Emi's executive view sooner | Already approved (SD-6); timing only; needs the R10.15 controls |
| C1 | Predictive forecasting | — | Concept only; not designed for build |
| F1 | LLM-based assistant | — | Future; needs sponsor approval and DLP review |

Not changed by this design: grouping, correlation, tiers, rules, the ledger, country segregation
and every sponsor decision. The design adds no automatic action.

## 3. Abd's operational checks (relayed by Zain)

| Check | Where the prototype answers it |
|---|---|
| CALL and its evidence first, before any review step | CALL banner first on the overview, situation and record (UX-01, UX-02) |
| One action per eligible class, a reason on every alert reviewed individually | Decision record review list and Alert intelligence: amber reason line on each individual item; profile line on each shared action |
| "Lower than at approval" follow-ups (SD-8 decrease triggers) | Follow-up card with the teal "Lower than at approval" banner and D-code chips |
| Approval history of the whole chain | "Approval history of this chain" table on the record |
| A country label on every figure | Country chip on every KPI, panel, heading and legend |
| SD-10 | Decided by Emi; shown as the single rule (§0); "CRITICAL: always reviewed individually (SD-10)" on MB-009 |

## 4. Feasibility questions for Adam

1. **Graph and score data.** The state API gives candidates as `{resource_id, rank, score,
   role}`. Can a situation response add per-candidate features (F1–F7 points, label, evidence
   text), the catalogue edges within the situation, and the unmapped and unmonitored components?
2. **Display IDs.** Can short IDs be derived deterministically without breaking "same alerts in
   any order give the same IDs"? Numbering by sort order shifts when an earlier alert arrives; a
   short hash prefix may be safer.
3. **Graph layout at scale.** For real catalogues, is a deterministic layered layout of the
   situation subgraph only, computed in the browser with no library, acceptable?
4. **Assistant.** Is a rule-based assistant that only selects and links existing report
   statements within the DLP rule? Should it get its own no-socket test like R3.7?
5. **Class data.** Are the R16.6 failed-check reasons, the applied profile ID (R16.5) and the
   R13.6 "highlighted" flag in the record API for each class?
6. **Follow-up direction.** Can each trigger carry its direction (higher or lower) so the UI
   doesn't hard-code T and D prefixes?
7. **Timeline silence.** Can heartbeats per (source, resource) be returned so lanes show "not
   reporting since" (M3)?
8. **Executive overview timing.** Could the R10.15 per-country summary come forward from
   Increment 3 if Emi asks, given the TD-1 gate?
9. **Single-file frontend.** The prototype is about 95 KB of vanilla HTML, CSS and JS with no build
   step. Is keeping the product frontend in that style (stdlib server, no bundler) acceptable,
   and how do we keep the browser copy of the workflow rules in step?

## 5. Operational questions for Abd

1. **Executive 30-second view.** Are the panel contents right (CALL situation, situations by
   recommendation, records by status, follow-ups, review actions, applications, gates)?
2. **Increase wording.** Is "Higher than at approval" right for T triggers, mirroring "Lower than
   at approval"?
3. **Contact in the CALL banner.** Should the banner name the suggested contact (INFERRED)?
4. **Approver's view.** Should the approval view include the graph and timeline, or only the
   R3.15 elements?
5. **Mobile.** Will analysts or approvers act on phones, or is mobile read-only under bank policy?
6. **Shift handover.** Which lines belong in the handover answer?
7. **"Mark all reviewed" in Full review.** The current portal offers it in tier C beside "review
   every alert individually". Now that SD-10 says CRITICAL is always reviewed individually,
   should it be removed (the design removes it)? Lara may want to test it.
8. **Legacy dataset codes.** The unscoped legacy shift uses JO, AE, IQ and SA and shows
   cross-country totals in its header. Should it move to invented codes?
9. **Feature names.** Are the operator names for F1–F7 acceptable ("Deepest affected component",
   "Explains other affected components", "Earliest problem", "Condition type hint", "Two or more
   sources", "Highest severity", "Dependants started earlier")?

## 6. How to review the prototype (for Emi)

Open `docs/design/prototype/index.html`. A five-minute path:
1. **Overview**: XA has a CALL, XB doesn't. Each figure carries its country, and there are no
   totals.
2. **Investigate** (from the XA panel): CALL banner, dependency graph with `mb-stor-01` leading,
   timeline. Click any alert ID.
3. **Recommendation**: why CALL, who to contact (INFERRED, NOT VERIFIED), candidate scores.
4. **Decision records**: record the call, use the 10 review actions, Submit as Analyst A.
   Approve is blocked for Analyst A, with the reason. Switch to Analyst B and Approve (or Return
   with a comment). Then "Recoveries confirmed (lower)" shows a "Lower than at approval"
   follow-up and the chain history.
5. **CMON Assistant** (top right, or the floating button on a phone): "Why CALL?".
6. **Alert intelligence**: the SD-10 rule card. **Concept**: predictive ideas, clearly marked.

Verified with Playwright at 1440x900 and on iPhone 14 on all six screens and the assistant: no
console errors, no external requests, no horizontal overflow on mobile, graph nodes keyboard
reachable, four-eyes blocks the submitter and allows a different person, and Return requires a
comment.

— Nour (Design)
