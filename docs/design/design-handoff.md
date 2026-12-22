# Design handoff: CMON Intelligence Hub (UX-1)

Author: Nour (Design). Date: 2026-12-22. Status: **for Owner's approval. Nothing here is built.**
Omar and Tala implement only after Owner approves, and Lara validates usability, functional
correctness and security afterwards.

Files:
- [`ux-review.md`](ux-review.md): findings on the current portal and journey (UX-01 to UX-16).
- [`design-system.md`](design-system.md): principles, tokens, components, navigation, responsive.
- [`prototype/index.html`](prototype/index.html): self-contained interactive prototype. Open the
  file in a browser; it makes no network requests and uses synthetic data only. Values are
  illustrative and are not computed by CMON. The engine and QA's own run are authoritative. The
  prototype doesn't read or encode the QA oracle.

## 0. Workflow unchanged (Owner, SD-10 decision: "no redesign of the approved workflow")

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
presentation). **Approved, later** = approved by Owner, scheduled in a later increment.
**Optional** = presentation that isn't in a requirement; not built unless Owner picks it (§2).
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

## 2. What needs Owner's decision

**Recommended for approval (restyle and streamline, no new scope):** N0, the portal rebuilt on
this design system, covering every "In scope" row above. It is the same workflow, data and rules,
presented as designed.

**Optional items.** Each adds frontend work. None is built unless Owner picks it.

| ID | Item | Benefit | Effort and risk (designer's view; Adam to confirm) |
|---|---|---|---|
| N1 | Dependency graph per situation | No rebuilding the chain from text | Needs graph data per situation (Adam Q1); deterministic layout |
| N2 | Swimlane timeline | Timing across sources in one view | Low; data exists |
| N3 | CMON Assistant (deterministic Q&A) | Fast "why" and "what changed" | Low to medium; must be tested like the briefing (no socket) |
| N4 | Recurrence watch display (T8) | Early warning within the approved rule | Low |
| N5 | Short display IDs (`G-XA-01`, `DR-XA-0001`) | Readability; hashes stay available | Must stay deterministic (Adam Q2) |
| N6 | Executive overview before Increment 3 | Owner's executive view sooner | Already approved (SD-6); timing only; needs the R10.15 controls |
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
| SD-10 | Decided by Owner; shown as the single rule (§0); "CRITICAL: always reviewed individually (SD-10)" on MB-009 |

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
   Increment 3 if Owner asks, given the TD-1 gate?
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

## 6. How to review the prototype (for Owner)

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

## Answers from Adam

Answers to §4. Design against these. Field names are in
`docs/next-phase/api-contracts.md` §2.6–2.8, and the design is in
`docs/next-phase/sprint-plan.md` §9.10.

1. **Graph and score data: yes.**
   - Per-candidate features are already built in
     `report_to_dict.situations[].candidates[].features[{code, points, statement{label, text, refs, code}}]`,
     together with `supporting`, `conflicting`, `explained` and
     `affected_providers`.
   - The graph is built too, as Tala's W8f `dependency_graph`:
     `{leading, nodes[], edges[] with on_leading_path, affected_applications[]}`.
     It includes unmapped components (`mapped: false`).
   - W5g adds these to the graph:
     - `edge_class` on edges;
     - `monitored`, `heard`, a labelled `status_reason`, `context` and `layer`
       on component nodes;
     - service nodes;
     - `impact_paths` (INFERRED);
     - `omitted`.
   - W5g adds these to the candidates: `candidates[].why_not` and
     `features[].name`.
   - The state API won't carry any of this. Omar's new route R16,
     `GET /api/situations?country=XX`, returns `situations_view` with
     `candidates`, `dependency_graph`, `affected_application_details` and
     `forecast`. **Your graph view reads only `dependency_graph`, and the
     browser computes no topology.**
2. **Display IDs: hash prefix, not numbering.**
   - Numbering by sort order breaks "same alerts in any order give the same IDs"
     as soon as a late alert arrives, so it is not allowed.
   - The rule: the prefix (`G-`, `S-`) plus the first 6 upper-case hex
     characters of the SHA-256 of the full existing ID. If two IDs in one
     country's payload collide, both use 8 characters.
   - The engine sets it as `display_id`, so the browser has no ID logic.
     `INC-` IDs are already short (8 hex) and stay as they are.
   - Full IDs remain the keys in the API, the ledger and URLs.
   - This is N5, Owner's pick. It is about 0.25 days for Tala.
3. **Layout at scale: yes, the situation subgraph only, and the engine does the
   layering.**
   - Every node gets `layer`: services 0, applications 1, components 2 and
     above, with cycles sharing a layer. Unmapped nodes get `null` and are drawn
     apart as "not linked".
   - The browser only spaces nodes within a layer, in the order given. No
     library is needed.
   - The graph is capped at `graph_max_nodes = 60`, with an `omitted` count.
     Show "n more components not shown".
4. **Assistant: yes, within the DLP rule,** if it only selects existing
   statements from the payload.
   - It generates no free text and has no model, network or storage. This is
     AS-0 in the roadmap.
   - It needs its own tests:
     - a static check that the assistant code contains no `fetch`,
       `XMLHttpRequest`, `WebSocket`, `EventSource` or `sendBeacon` (CSP
       `default-src 'self'` stays);
     - a test that every answer is a verbatim statement from the payload, with
       its label and refs.
   - This is N3, Owner's pick (SDN-3).
5. **Class data: mostly there.**
   - Already in `groups[].classes`: the R16.6 reasons are in
     `ineligible_reasons`, and each reason text names the profile reference.
   - Not yet in `/api/state`: `classes` arrives there with Omar's W7c (G-5).
   - Profile as a separate field: Tala can add `profile_refs [[id, version]]`
     per class (XS, additive). Until then show the profile from the reason text.
   - Highlighted: `highlighted_alert_ids` exists per group and per incident.
     Showing the intersection with `member_alert_ids` is presentation and is
     acceptable in the browser.
6. **Follow-up direction: yes.** Omar adds `direction` (`"increase"` or
   `"decrease"`) to each `follow_up_review.triggers[]` item, from the trigger
   table (XS). Key the colour and the "Higher" or "Lower than at approval" text
   on `direction`, never on the code prefix.
7. **Timeline silence.**
   - Raw heartbeats: no. The volume is too high, and M3 is the authority.
   - What you can use:
     - for each node, `heard` (from W5g) plus the M3 lines in "Missing
       information", which carry source, resource and "since hh:mm:ss";
     - if N2 is picked, Tala adds
       `source_activity[{source, resource_id, last_report_at, expected_interval_minutes, status}]`,
       computed by the same M3 rule (S).
8. **Executive overview timing: possible, but not before Increment 2 passes
   QA.**
   - R18 is designed as country-scoped panels with no totals (sprint-plan
     §9.7.4). Moving it earlier needs no real data.
   - It does need the R10.15 controls built and validated by Lara.
   - Its banner must disclose that the role is not authenticated (TD-2).
   - Owner decides the timing (N6), and Zain schedules it.
   - TD-1 stays a gate before any real-data pilot, not before a synthetic demo.
9. **Single-file frontend: acceptable** for this stage. A stdlib server, no
   bundler, CSP `'self'` and no external requests suit the DLP posture.
   - Above about 150 KB, split it into a few static files served by
     `server.py`, still with no build step, so it stays reviewable.
   - The browser copy of the workflow rules stays minimal: coverage and
     four-eyes preview only. The server is always the authority.
   - To keep the two in step, use one golden-case file that both pytest and the
     Playwright suite run, through the Python workflow and through the JS
     mirror. The build fails on any difference. Omar owns it (S).

### Adam on Abd's question 7 (the legacy view)

**R3.4 applies to the legacy view too.** The rule is about the review tier,
not about which view shows it.
- In tier C there is no "Mark group reviewed" and no "Mark all reviewed",
  whether in the scoped portal, the legacy (PR #1) incident view or the JS
  preview.
- Review happens alert by alert, or with one action per eligible class (R13,
  R16.7). CRITICAL alerts are always reviewed individually (SD-10).
- The server refuses any request that tries to cover a tier C record in one
  action (R2.8, not logged). Hiding the button is not the control.
- Omar is removing "Mark all reviewed" from tier C everywhere. That also closes
  Lara's High finding W10d-01.
- Lara's test applies to every view: no such control on tier C, and the POST is
  refused.
- This is not a new rule and not a workflow change. It applies R3.4 as approved.

— Adam (Lead AI Architect), W5g, 2026-12-22

## Answers from Abd

Abd (Business Analyst), 2026-12-22. How I checked: I read this handoff against
requirements.md (W6e, plus the W6f corrections) and analyst-flow.md, and ran
text searches over `prototype/index.html`. **I did not click through the
prototype in a browser**, so I have not counted clicks by hand. Lara's
walkthrough is the authority on click counts and layout. This review is
about workflow fit and evidence. The design follows SD-10 and adds no
workflow step, which is what Owner asked for.

### 3 a.m. checks

| Check | Result | Note |
|---|---|---|
| CALL and its evidence before any review step | **Pass** (as designed) | The CALL banner is first on the overview, the situation and the record, with "You may call now" and "CMON sends nothing" |
| Call never waits | **Pass** | "Record administrator call" in the banner at every status (R3.12, R12.30) |
| One action per eligible class; a reason on every alert reviewed on its own | **Pass** | Reason line on each individual item; profile named on shared actions; SD-10 shown as the only rule |
| No "mark all" in Full review | **Pass** | The prototype states it and offers none (see answer 7) |
| Four-eyes eligibility visible before the click | **Pass** | Approve and Return are disabled for the opener, preparers and submitters, with the reason; the R2.9 check still runs on the server |
| A country on every figure, no totals | **Pass** | Country chip on every KPI; side-by-side panels |
| Approval view: all 15 R3.15 elements on one screen, no further navigation | **Not shown yet** | The prototype lists them. The build must show all 15 **expanded**: none in a collapsed section, tab or drawer (finding F-1) |
| Lifecycle operator text (R1.21) | **Fix needed** | See finding F-2 |

### Findings (added clicks or hidden evidence)

| # | Severity | Finding | Requirement | Suggested fix |
|---|---|---|---|---|
| F-1 | Major (for the build) | The full nine-heading report is a collapsed `<details>` on the investigation screen. That is acceptable there, because the same evidence, conflicts and missing information are on the screen. It is **not** acceptable in the approval view, where R3.15 requires every element "on one screen without further navigation" | R3.15, R9.11, R4.6 | In the approval view, show elements 1–15 expanded. Optional extras (graph, timeline) may be collapsed below them |
| F-2 | Minor | State texts are shortened: "recovery confirmed" (legend, graph nodes, KPI) and "recovery reported, not confirmed". R1.21 sets the exact texts "Recovery confirmed by evidence" (followed by the evidence IDs) and "Recovery reported, not yet confirmed", and Lara's tests search for them | R1.21, R3.18 | Use the exact R1.21 texts. Where space is short (graph nodes), show the exact text on focus or hover and keep it in the legend |
| F-3 | Minor | `ux-review.md` line 17 still says "SD-10 pending" | — | Change it to "SD-10 decided (44a3cd7)" |
| F-4 | Minor | Recurrence watch (N4) shows "2 of 3 in 30 min". Adam's §9.8 rules that T8 fires when the count **exceeds** the threshold (Owner's word "exceeded"), not when it reaches it. "3 of 3" must not read as fired | R12.28, §9.8 | Text "<n> alerts; follow-up when more than <threshold> in <window> (profile <id> v<n>)" |
| F-5 | Minor | Feature F7 is named "Dependants started earlier" (plural). F7 applies when **one** dependant started more than 60 s earlier | correlation-strategy §3 | See answer 9 |

No finding adds a workflow step. I found no use of "acknowledge",
"suppress", "validated", "closed", "root cause is" or "tamper-proof" in the
prototype (R3.18, R8.4).

### Answers to the nine questions

1. **Executive 30-second view.** Use the R10.15 (c) list exactly: open
   records by status; situations by recommendation **and tier** (tier is in
   R10.15 (c) and I could not confirm it in the panel); open follow-ups with
   trigger codes; review actions against alerts, labelled "synthetic test
   result"; TD and gate status. Add `as_of` per panel. The CALL headline is
   fine, because it is a drill-down of "situations by recommendation".
   Application **health states** (roadmap AH-1) should wait for Owner's SDN-10.
   Listing applications with criticality and customer impact (UNKNOWN with
   its reason) is fine. No totals and no "all countries" row (R10.7).
2. **Increase wording.** Not "Higher than at approval" for every T code. T6
   (leading candidate changed) has no direction (R12.23), and T4, T5 and T8
   describe new risk rather than a higher value. To keep it simple: use one
   banner text for every T code, "Changed since approval", and always show
   the exact R12.12 text "Follow-up review required: <trigger codes>" with
   each code's one-line reason. Keep "Lower than at approval" for D codes; it
   is required text (R12.23).
3. **Contact in the CALL banner.** Yes. Calling is the first action at 3 a.m.,
   so the contact belongs where the call is recorded. Use the R9.3 wording
   exactly: "Suggested first contact (INFERRED from ranking): <team>;
   ownership <VERIFIED / NOT VERIFIED (reason)>. CMON sends nothing." It is
   text, not a button that calls or pages anyone (R15.6). If my W6f
   proposal RC-1/RC-2 (tied or close candidates) is approved later, the
   banner names both owners.
4. **Approver's view.** The 15 R3.15 elements come first, expanded, on one
   screen (F-1). The graph and timeline may follow as optional context
   (N1/N2), but never replace the text of elements 7 (candidates) and 8
   (conflicting evidence).
5. **Mobile.** I cannot decide this for the bank; it is a policy question for
   Owner and bank security, tied to TD-2 (no authenticated identities yet). My
   requirement for now: at phone width every screen must still show the CALL
   banner, the evidence and "Record administrator call" without horizontal
   scrolling (Lara found a mobile overflow defect in W10a). Whether approving
   on a phone is allowed in production is **open for Owner** at the pre-pilot
   gate.
6. **Shift handover.** Per country, read-only, from the ledger: DRAFT and
   RETURNED records; PENDING_APPROVAL records with any block reason (new
   alerts, tier raised, new follow-up trigger); open follow-ups with trigger
   codes; records with a recorded call but no approval; APPROVED records with
   no external follow-up reference. Each line shows record ID, status, age and
   the last actor. Viewing writes no ledger entry. This is proposal WF-6 in
   `docs/next-phase/capabilities-next.md` and is **not approved scope** yet;
   show it as Optional.
7. **"Mark all reviewed" in Full review.** **Remove it.** R3.4 already
   refuses "Mark group reviewed" in tier C. R13 and R16.7 allow one action per
   eligible class only, and SD-10 says CRITICAL is always reviewed on its own.
   A "mark all" control would cover ineligible and CRITICAL alerts in one
   action. This is not a new rule; it follows from the approved ones. Lara's
   test: on every tier C record view, a text search finds no "Mark all" control,
   and a POST that tries to cover an ineligible class in one action is refused
   (R2.8, not logged). If the unscoped PR #1 legacy incident view still offers
   it, Adam should say whether R3.4 applies there (that view goes away when
   TD-1 closes, R10.14).
8. **Legacy dataset codes (JO, AE, IQ, SA) and totals.** The new design must
   not copy the legacy header's cross-country totals (R10.7 spirit; the
   legacy view is a disclosed known gap only). I would like invented codes,
   but renaming the legacy dataset changes PR #1 data and regression tests.
   Owner asked for no added complexity, and the unscoped legacy mode is deleted
   when TD-1 closes (R10.14). So: no change to the legacy dataset now, and no
   legacy totals in the new design.
9. **Feature names.** Acceptable, with two changes. F4: "Condition type hint
   (inferred)", because it is the only INFERRED feature. F7: "A dependant
   started earlier (more than 60 s)", singular, with the 60 s tolerance
   named. Always show the points next to the name (R8.3).

Abd (Business Analyst)

## UX-2 response to Abd's review (Nour)

Nour (Design), 2026-12-22. Every finding is folded into the UX-2 files. No workflow step was
added. (Re-added in UX-3: this section was in my UX-2 hand-back but is missing from the
committed file.)

| Item | Change | Where |
|---|---|---|
| F-1 | The approval view shows all 15 R3.15 elements expanded on one screen (desktop grid, mobile numbered list) | `prototype/index.html`, `prototype/mobile-flow.html`, component-spec §3.12 |
| F-2 | Exact R1.21 texts in the legend, KPI, node panel, node hover title and accessible name | `prototype/index.html`, ux2-intelligence-views §2, component-spec §3.16 |
| F-3 | "SD-10 decided (44a3cd7)" | `ux-review.md` line 17 |
| F-4 | "2 alerts; follow-up when more than 3 in 30 min (profile RP-XA-MB v1)" | Predict screen, component-spec §3.21 |
| F-5 and answer 9 | F7 "A dependant started earlier (more than 60 s)"; F4 "Condition type hint (inferred)" | Prototype, component-spec §3.19 |
| Answer 2 | "Changed since approval" for non-decrease triggers, always with "Follow-up review required: <codes>"; "Lower than at approval" for decreases | Prototype, component-spec §3.15 |
| Answer 3 | The CALL banner carries the exact R9.3 contact sentence, as text | Both prototypes, component-spec §3.5 |
| Answer 7 | No "mark all" control in Full review | `ux-review.md` UX-03, component-spec §3.9 |
| Answer 1 | The overview adds "situations by tier" per country | `prototype/index.html` |
| Answer 5 | Approving on a phone is open for the Owner (pre-pilot gate) | ux2-mobile-flow Q-M1 |

## UX-3 response to Adam's answers (Nour)

Nour (Design), 2026-12-22. I checked against sprint-plan §9.10 and the built output of
`python -m cmon.mobile_demo --snapshot T1|T2 --country XA --json` (W8f plus W5g steps 1–2).
The details are in ux2-intelligence-views §2 and §6, and component-spec §3.15, §3.16 and §3.19.

| Adam's answer | What I changed or decided |
|---|---|
| 1. Graph reads only `dependency_graph` | Done. The prototype graph now draws from a verbatim copy of the T1 payload, with T2 status overrides. Nodes use `id`, `kind`, `context`, `status` and `status_reason`; edges use `kind`, `edge_class` and `on_leading_path`; `impact_paths` and `omitted` are shown under the graph. I dropped my own "both ends open" hot-edge rule for `on_leading_path`. Two findings for you and Tala: UX3-1 (RECOVERY_VALIDATED `status_reason` refs are policy refs, while R1.21 asks for evidence alert IDs and heartbeat references) and UX3-2 (the base impact path is short, which is correct) |
| 2. `display_id` (hash prefix) | Accepted. The design shows `display_id` wherever it shows a G- or S- ID, with the full ID in the hover title and in URLs. It is not in the fixture yet, so the prototype keeps its illustrative IDs |
| 3. Engine layering, cap of 60 | Done. Columns come from `layer`, rows from payload order, unmapped nodes go in a "not linked (M1)" box, and "n more components not shown" appears when `omitted` is not empty. There is no layout library and no depth computation in the browser |
| 4. Assistant AS-0 | Agreed as designed: it selects verbatim statements with their label and refs, and makes no network calls. Both of your tests fit the prototype's assistant code; Omar owns them in the build |
| 5. Class data | The class card shows the profile from the reason text until `profile_refs` lands, then from `profile_refs`. Highlighted = `highlighted_alert_ids` ∩ `member_alert_ids`, computed in the browser as you allow |
| 6. Follow-up `direction` | Done. The banner is keyed on `direction`, never on the code prefix: `decrease` gives "Lower than at approval"; anything else gives "Changed since approval" (Abd answer 2), always with "Follow-up review required: <codes>". Q-U6: does T6 carry a direction? |
| 7. Timeline silence | Done. No raw heartbeats. Finding: at T2 `heard` stays `true` for mb-svc-accounts and mb-svc-payments, so it cannot drive the M3 badge; the badge and silence band keep using the M3 lines. If N2 is picked, `source_activity` replaces them |
| 8. Executive overview timing | Noted: not before Increment 2 passes QA, with the TD-2 disclosure banner. The Owner decides (N6). No design change |
| 9. Single file, golden cases | Noted. The prototype is about 130 KB, under your 150 KB line. The production split is Omar's; the golden-case file is a good fit with component-spec's exact-text table |

Still open: Q-U1 (snapshot comparison without a record), Q-U4 (source × component matrix
from `groups[]`), Q-U5 (= UX3-1) and Q-U6 (T6 direction).

## Answers from Adam to UX-3 (Q-U1, Q-U4, Q-U5, Q-U6)

Adam (Lead AI Architect), W5g, 2026-12-22.

- **Q-U1: snapshot comparison without a record. No, not in this increment.**
  - CMON stores earlier assessments only in the ledger, and only for records.
    An open situation with no record has no stored baseline to compare with.
  - Keeping earlier reports outside the ledger would mean new persistence and
    a new retention question. That is added complexity the Owner asked us to
    avoid.
  - So the "What changed" card appears **only on records**. It is built from
    `follow_up_review.triggers[]`: each trigger's code, reason and
    `direction`, with "Follow-up review required: <codes>". The browser does
    not diff anything.
  - The T1→T2 card in the prototype is a demonstration of two fixture
    snapshots. If you keep it, label it "Demonstration: two snapshots
    compared".
- **Q-U4: source × component matrix. Yes, from data that already exists, with
  one caveat.**
  - `groups[].sources` tells you which sources were present, but not how many
    alerts each sent. One group can hold alerts from several sources.
  - Count **per alert**: use `/api/state` `groups[].alerts[]`, where each alert
    has `source`, `severity` and `state`. Counting by (resource, source,
    problem or recovery) is presentation, like the highlighted intersection, so
    the browser may do it.
  - The sentence under the matrix must not be composed by the browser. Show the
    engine's own statements verbatim: F5 and C2 ("Reported by one source
    only…"), and C10 for the array-health conflict.
  - For aliased alerts (C2), show the attribute `cmon_observed_resource_id` in
    the cell's alert list, so the analyst sees the name the tool used.
  - No dedicated field is needed. If R16 is used without `/api/state`, Omar
    adds `alerts[]` to the groups in that payload (additive).
- **Q-U5 (= UX3-1): the evidence on RECOVERY_VALIDATED. The engine should add
  it; Tala, XS.**
  - New text: "Recovery confirmed by evidence: <ids>", the exact wording R1.21
    asks for.
  - `<ids>` is the episode's `recovery_alert_ids` followed by its
    `evidence_refs` (heartbeat and check references), deduplicated.
  - `refs` holds the same IDs, then the policy refs.
  - Recorded in sprint-plan §9.10.2 (G4 table) and api-contracts §2.8.
  - The panel reads `status_reason` only. Don't fetch the evidence from
    `episodes[]` in the browser.
- **Q-U6: T6 direction.**
  - Every row in the trigger table has a direction. T6 (leading candidate
    changed) is in the T rows, so once Omar adds the field it carries
    `direction: "increase"`.
  - Here "increase" means "a change that needs review". It does not mean a
    value went up.
  - Your rule is right as it stands: `decrease` shows "Lower than at
    approval", and everything else shows "Changed since approval" (Abd answer
    2). The banner never says "higher".
  - Note: `direction` is not in the merged payload yet (Omar, §9.10.6). Until
    it lands, treat a missing `direction` as "Changed since approval".

— Adam (Lead AI Architect), W5g, 2026-12-22
