# UX-1 deviations: current portal versus the approved master design (SD-11)

Author: Lara (UI/UX), 2026-12-26. **Proposals only. Nothing here is decided.** The Owner approves or rejects each row; until then nothing is built or removed.

Master design: UX-1, CMON Intelligence Hub ([`prototype/index.html`](prototype/index.html), [`design-system.md`](design-system.md), [`design-handoff.md`](design-handoff.md)). It is unchanged by this work.

Compared against:
- **Product portal** at 6fd1ba4: `src/cmon/web/portal.html` (`/portal`), plus the shift desk `src/cmon/web/index.html`.
- **Lara mockups** at a118dda: `docs/design/aiops-portal/*.html`.
- **Tala build** on `tala-ui-v2` (b15ffc5).

## A. Changes in the KB workspace (`aiops-portal/kb-workspace.html`, built now inside the UX-1 shell)

| # | UX-1 | KB workspace now | Proposal (pending approval) |
|---|---|---|---|
| D-1 | The sidebar has no Knowledge Base item | One new item, **Knowledge Base**, in the **Investigate** group after Recommendation, with a "New" tag. Order: Command (Executive overview, Alert intelligence) · Investigate (Situation investigation, Recommendation, **Knowledge Base**) · Decide (Decision records) · Concepts (Predictive insights) | **Approve the placement.** Rationale: the KB answers "what is this application and what does it depend on", which feeds investigation (the dependency graph, ownership and who to contact). Alternative: a fifth group, "Knowledge", after Decide |
| D-2 | Six bottom-nav items on phones | Seven: Overview, Alerts, Investigate, Advice, **Knowledge**, Decisions, Concept. Labels drop from 10 px to 9.5 px | Approve 7 items, or replace Concept with a "More" sheet that holds Concept and Knowledge |
| D-3 | Evidence labels OBSERVED / DERIVED / INFERRED / UNKNOWN | KB facts use the contract's evidence classes (ADR-014): DOCUMENTED, APPROVED ALIAS, INFERRED, ADMIN-PROVIDED, CONFLICTING, UNKNOWN. INFERRED and UNKNOWN keep UX-1's colours and border shapes (dashed and dotted); the others use existing UX-1 tokens. No new colours | Approve the different vocabulary for KB facts. It is fixed by the KB contract and kb-business-rules v2 |
| D-4 | UX-1 has no KB-specific visuals | Elements added on existing UX-1 tokens: the five map line styles (approved solid `ok`; documented, not approved dashed `ev-observed`; inferred dotted `ev-inferred`; missing dashed `ev-unknown`; conflicting double rail `sev-major`), the amber draft state (`rec-monitor`), the shared halo (`sev-minor`) and the country-specific border (`sev-info`) | Approve. Note: `rec-monitor` and `sev-minor` mean other things on UX-1's alert screens. They never appear together with the KB map, but the Owner may prefer dedicated KB tokens |
| D-5 | The country scope XA/XB sits in the top bar | Same. The country selector moved from KB section A to the UX-1 top bar. Section A keeps application, environment, site, version, knowledge status and acting user | None (aligned) |
| D-6 | The top bar holds the as-of line | The as-of line shows the KB version ("as of … UTC · KB-XA-v7 active · KB-XA-v8 draft · synthetic"). It is hidden while the KB detail drawer is open on desktop, so the top bar stays on one line | Approve |
| D-7 | The CMON Assistant answers situation questions | On the KB page it offers 3 suggested questions ("What does this application depend on?", "What is shared with other countries?", "What does CMON not know yet?"), answered from the active KB statements, each with an evidence link. Free text gets UX-1's fixed reply. No model, no network | Approve |
| D-8 | Detail opens in the screen's own cards | KB detail opens in a right drawer (a bottom sheet on phones). Opening the Assistant closes the drawer | Approve. It is the progressive disclosure the KB brief asks for |

## B. Current portal versus UX-1 (integration after KB acceptance; engines unchanged)

| # | Element | UX-1 version | Current portal instead | Proposed placement in the UX-1 sidebar |
|---|---|---|---|---|
| P-1 | Navigation | Left sidebar grouped by the analyst's question: Command, Investigate, Decide, Concepts. Phones use a bottom nav | **Top tabs.** Product `/portal`: Overview · Noise and patterns · Alert gaps · Knowledge Base · Intake. Mockups a118dda and tala-ui-v2: Overview · Noise reduction · Alert gaps · Knowledge Base · Intake · Incidents. Phones use a bottom bar of the same tabs | Replace the tabs with the UX-1 sidebar and bottom nav, as below |
| P-2 | Overview | **Executive overview** (Command): one panel per country side by side, no cross-country totals (R10.7, R10.15, SD-6). Approved, not built (SD-11 history) | Product **Overview** tab: a "Situations" list for one shift. Mockup `overview.html`: module summary cards. Neither is the Executive overview | Build the UX-1 Executive overview at **Command › Executive overview**. Move the current Situations list into **Command › Alert intelligence** (nothing dropped) |
| P-3 | Noise reduction | **Alert intelligence** (Command): "from raw alerts to the few decisions that matter", with the funnel and groups | **Noise and patterns** / **Noise reduction** tab: funnel, repetitive and flapping episodes, false-positive candidates, trend, savings (DERIVED), exports | Make it the content of **Command › Alert intelligence**: UX-1 layout, current engine output and every current control |
| P-4 | Alert gaps | No equivalent in UX-1 | **Alert gaps** tab: four gap classes, coverage heatmap, missing knowledge by tool, exports | Option (a): a new item **Command › Monitoring coverage (Alert gaps)** after Alert intelligence. Option (b): a section inside Alert intelligence. Owner to choose |
| P-5 | Intake | No equivalent | **Intake** tab: alert-file upload, dry run | Option (a): an "Upload data" button in the screen head of Alert intelligence. Option (b): an item at the end of Command. Owner to choose |
| P-6 | Incidents / workflow | **Situation investigation**, **Recommendation** (Investigate) and **Decision records** (Decide) carry the approved workflow (SD-10: no change to steps) | Shift desk `index.html` (incident workflow) and mockup **Incidents** tab | Map the shift desk onto these three UX-1 screens with the workflow unchanged; no separate Incidents tab |
| P-7 | Header | Breadcrumb, country scope (hidden on the Executive overview), as-of and snapshot, theme switch, CMON Assistant | Brand plus tabs. Mockups add an analysis-window and filter bar under the tabs (default "Last 2 h", "Entire dataset" for uploads) | Adopt the UX-1 header. Keep the approved window and filter controls as a toolbar in the screen head of Alert intelligence and Alert gaps (an approved requirement, not dropped) |
| P-8 | Visual identity | UX-1 tokens (e.g. `bg #0B1220`, `accent #2DD4BF`), Inter / system fonts, 22/17/14 px type scale, cards 14 px radius, **light and dark themes with a switch** | Mockups: their own `core.css` tokens (e.g. `bg #0a1020`), dark only. Product `/portal`: `light-dark()` colours that follow the system setting, with no switch | Use the UX-1 tokens, type and theme switch everywhere |
| P-9 | CMON Assistant | On every screen, deterministic, with "future · needs sponsor approval" for free text | None in the current portal | Add it per UX-1 to each integrated screen, with deterministic answers only |
| P-10 | Phone navigation | Six bottom items | Product: tab bar; mockups: six tabs | Follows from D-2, P-4 and P-5: 7–8 items, or a "More" sheet. Owner to choose |

## C. Finding in UX-1 itself (unchanged on purpose)

| # | Finding | Evidence | Proposal |
|---|---|---|---|
| U-1 | On phones (≤ 820 px) a 1 px vertical line runs down the page at x = 232 px. The `.app` background gradient that draws the sidebar divider is not reset when the sidebar is hidden | Seen in `prototype/index.html#overview` on iPhone 14 (Playwright screenshot). Computed `.app` background-image starts `linear-gradient(to right, rgb(18, 27, 46) 231px, rgb(38, 53, 79) 231px …`. The KB page inherits it | Add `.app{background:none}` inside the ≤ 820 px rule, in UX-1 and in every page built on it. **Not applied**, pending approval |

— Lara (UI/UX)
