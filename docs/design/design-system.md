# CMON Intelligence Hub design system (v0.1, UX-1)

Author: Nour (Design). Status: proposal for Owner's approval. Reference implementation: the CSS
custom properties at the top of [`prototype/index.html`](prototype/index.html).

Character: **the Calm Command Center**. Dark first, quiet surfaces, colour reserved for meaning.
Every click must earn its place.

## 1. Principles

1. **Decision first.** Each screen answers its main question in the first viewport: is there a
   CALL, on what evidence, and can I call now? (Yes: SD-1.)
2. **Evidence beside every claim.** Each statement carries one evidence label (OBSERVED,
   DERIVED, INFERRED, UNKNOWN) in operator wording, plus clickable alert IDs. Nothing appears
   without a basis.
3. **Uncertainty is visible, never hidden.** Missing information and conflicting evidence share
   the screen with the recommendation. INFERRED and UNKNOWN have their own shapes, not only
   colours.
4. **One country at a time.** Every figure carries its country code. Cross-country views compose
   panels side by side and never total them (R10.7, R10.15).
5. **Nothing automatic.** No control sends, pages, calls or closes. Status changes need a human,
   and approval needs a different human (four-eyes, SD-9).
6. **Progressive disclosure.** Summaries first. The complete nine-heading report, provenance and
   hashes are always one click away and never removed.
7. **Built, approved later and concept are labelled apart.** A badge marks anything approved but
   scheduled later, anything still a concept, and anything that would need an LLM.

## 2. Typography

| Token | Use | Size / line height / weight |
|---|---|---|
| `font-ui` | All UI text | `Inter, "Segoe UI", system-ui, -apple-system, Arial, sans-serif` (system fallbacks, so no web-font request) |
| `font-mono` | Alert IDs, resource names, record IDs, timestamps | `"JetBrains Mono", SFMono-Regular, Consolas, monospace`, 12.5 px |
| `h1` | Screen title | 22 / 1.25 / 650 (19 px on mobile) |
| `h2` | Card title | 17 / 1.25 / 650 |
| `h3` | Section in a card | 14 / 1.25 / 650 |
| `body` | Text | 14 / 1.5 / 400 |
| `small` | Metadata, hints | 12 / 1.5 |
| `kpi` | KPI value | 26 / 1.1 / 700, tabular numbers |
| `label` | Chips, tags | 11–11.5 / 700, letter-spacing 0.02–0.06 em |

Fonts are system or locally installed only (no Google Fonts, bank DLP). Timestamps are always
UTC and labelled "UTC".

## 3. Colour tokens

All pairs below were checked with the WCAG 2.1 relative-luminance formula (Nour's working script, not committed). Text and
chip contrast is computed for chip text on its tinted chip background (14 % of the colour over
`surface`), which is how the chips render.

### 3.1 Dark (default)

| Token | Value | Use | Contrast |
|---|---|---|---|
| `bg` | `#0B1220` | Page | — |
| `surface` | `#121B2E` | Cards, side bar | — |
| `surface-2` | `#18243B` | Nested panels, KPI tiles | — |
| `surface-3` | `#1F2D48` | Country code chip, tracks | — |
| `border` / `border-strong` | `#26354F` / `#36486A` | Dividers / controls | — |
| `text` | `#E7EDF6` | Primary text | 14.6 : 1 on surface |
| `text-muted` | `#A3B1C6` | Secondary text | 7.9 : 1 on surface, 7.1 on surface-2 |
| `accent` | `#2DD4BF` (CMON teal) | Primary action, selection, leading candidate | 9.2 : 1 on surface; button text `bg` on accent 10.1 : 1 |
| `focus` | `#7CC0FF` | Focus ring, 2 px | — |

### 3.2 Light

| Token | Value | Contrast |
|---|---|---|
| `bg` / `surface` / `surface-2` | `#F4F6FA` / `#FFFFFF` / `#EEF2F7` | — |
| `text` | `#0E1726` | 18.0 : 1 on surface |
| `text-muted` | `#4A5870` | 7.2 : 1 on surface, 6.4 on surface-2 |
| `accent` | `#0F766E` | 5.5 : 1 on surface; white on accent 5.5 : 1 |

### 3.3 Severity (problem severity, R1)

Severity is a **pill chip** with a leading marker. The shape repeats the meaning for colour-blind
users: CRITICAL ◆ diamond, MAJOR ▲ triangle, others ● dot.

| Severity | Dark | Text on tint | Light | Text on tint |
|---|---|---|---|---|
| CRITICAL | `#FF7A7A` | 5.5 : 1 | `#B42318` | 5.2 : 1 |
| MAJOR | `#FFA552` | 6.8 : 1 | `#9A3D07` | 5.5 : 1 |
| MINOR | `#F5D04C` | 8.4 : 1 | `#8A5A00` | 4.9 : 1 |
| WARNING | `#E9E46B` | 9.1 : 1 | `#6B6400` | 5.0 : 1 |
| INFO | `#8FB8FF` | 6.5 : 1 | `#1D4ED8` | 5.4 : 1 |

### 3.4 Evidence labels (R3.6, operator wording R3.18)

Evidence labels are **square-cornered tags**, never pills, so they can't be mistaken for
severity.

| Label | Operator text | Style | Dark | Light |
|---|---|---|---|---|
| OBSERVED | Seen in alerts | Solid tint | `#7CC0FF` (6.7 : 1) | `#1D5FB8` (5.1 : 1) |
| DERIVED | Calculated by rule | Solid tint | `#4FE0C8` (7.7 : 1) | `#0B6560` (5.6 : 1) |
| INFERRED | Inferred, not confirmed | Tint and **dashed** border | `#C9B6FF` (7.1 : 1) | `#6D28D9` (5.6 : 1) |
| UNKNOWN | Unknown: <what is missing> | Tint and **dotted** border | `#FFC86B` (8.2 : 1) | `#8A4B00` (5.5 : 1) |

### 3.5 Recommendation

| Recommendation | Style | Contrast |
|---|---|---|
| CALL ADMINISTRATOR | **Filled** red block (`rec-call`), text `bg` (dark) or white (light) | 7.4 : 1 dark, 6.6 : 1 light |
| MONITOR | Amber outline | 8.2 : 1 dark, 5.5 : 1 light |
| No administrator action needed now (alerts kept) | Grey **dashed** outline | 7.1 : 1 dark, 6.1 : 1 light |

### 3.6 State and status

`ok` `#5EE0A0` dark / `#05603A` light (6.1 : 1): verified chain, reviewed, approved.
`concept` uses the INFERRED violet with a **dashed** border and the word "Concept". "Future,
needs sponsor approval" uses the UNKNOWN amber, dotted.

## 4. Spacing, radius and elevation

- 4 px base grid. Steps: 4, 6, 8, 12, 16, 24. Card padding 16 (12 on mobile). Grid gap 16
  (12 on mobile).
- Radius: chips 999 px, tags 4 px, controls 8 px, panels 12 px, cards 14 px.
- Elevation: one card shadow in dark mode, a subtle shadow in light mode. Nested panels are flat.
- Content maximum width 1480 px. Side bar 232 px, assistant 380 px.

## 5. Components

Each component lists its anatomy, behaviour and rules. The prototype implements every one.

| Component | Anatomy | Rules |
|---|---|---|
| **Card** | Title (h2), country chip, optional right-aligned meta, body | Every card that shows figures carries a country chip |
| **KPI tile** | Value, label, country chip top-right | No tile without a country. "Illustrative" or "synthetic test result" wording where the source needs it (R6.2, R6.4) |
| **Country chip** | Monospace code in a bordered box (`XA`) | On every figure, heading and panel that holds country data (Abd's check) |
| **Severity chip** | Shape marker, upper-case severity | Never used for anything but alert severity |
| **Recommendation chip** | Filled (CALL), outline (MONITOR), dashed (no action) | CALL is the only filled red element on a screen besides its banner |
| **Evidence label** | Square tag, operator wording, border style per label | Exactly one per statement, at its start (R3.6) |
| **Statement row** | Label, text, evidence references (alert ID buttons) | An ID opens its evidence (graph node or alert) in one click |
| **CALL banner** | Warning icon, "Administrator call recommended now · <country>", rule and alert, the SD-1 sentence, "CMON sends nothing", "Record administrator call", "Open decision record" | First element on the situation and the record. Shows "Call already placed at HH:MM by <name>". Never disabled by status |
| **Reduction funnel** | Alerts → groups → situations → review actions, per country | Labelled "synthetic test result; review actions, not time, not value" |
| **Data table** | Header row, sortable later, mono IDs | Turns into labelled cards under 820 px |
| **Class review card** | Severity, resource, title, "HIGHLIGHTED" tag, member IDs with time and source, a **reason line** for individual review (for example "CRITICAL: always reviewed individually (SD-10)"), a profile line for shared actions (for example "allowed together by profile RP-XA-MB"), action button | Wording: "Mark these n alerts reviewed" plus the R3.18 qualifier; "Mark reviewed" for a class of one. No "mark all" in Full review. Reason text in UNKNOWN amber |
| **Eligibility rule card** | "Who may share one review action": CRITICAL always individual; WARNING and below by global default; MINOR and MAJOR only where the application profile allows (profile ID named); escalation never delayed | Reflects SD-10 as decided. One answer only: no switch, no alternative path |
| **Topology graph** | SVG nodes (category code inside, ring colour = max severity), label, role and score below, curved dependency edges with arrows | Leading candidate: dashed teal **halo** plus the text "leading candidate". Unmonitored: dashed ring (M2). Propagation path: animated dashed red edges (static with reduced motion). Unmapped resources are listed under the graph as "not linked" (M1). Nodes are focusable and open with Enter or Space. Heading "Probable root cause candidates (INFERRED, not a verified cause)" wherever roles are shown |
| **Swimlane timeline** | One lane per source, minute grid, markers | CRITICAL ◆, other problems ●, recovery hollow ■ in `ok`. Markers are focusable. Scrolls inside its card on mobile |
| **Recommendation card** | Recommendation chip, rule and version, tier; "Why this recommendation" (rule, counterfactual, other groups); "Who to contact" (INFERRED contact plus DERIVED ownership VERIFIED or NOT VERIFIED, "CMON never calls, pages or notifies anyone"); "What would change it" (K0–K6, Rule 1R) | Rule based, so never called "AI". Confidence wording comes from the engine ("moderate rule support", margin, sensitivity line) |
| **Candidate card** | Rank tag, resource, score, score bar, F1–F7 rows (name, label, points, evidence), "Show on the dependency graph" | Alternatives always shown when present (R4.7) |
| **Decision-history panel** | Vertical timeline, newest first: time UTC, actor, ledger action (mono), detail | `cmon-system` entries get a violet node. Refusals (`access_denied`) get a red node. Read from the ledger, append-only |
| **Four-eyes approval panel** | Opened by, prepared by, submitted by, acting as, eligibility line, comment, Approve, Return, the R3.15 checklist | Eligibility is shown **before** any click. Approve and Return are disabled for the opener, preparers and submitters (SD-9). Return needs a comment. Production uses SSO |
| **Follow-up card** | Record ID, DRAFT status, "opened by cmon-system", direction banner, trigger chips (T or D code plus text) | "**Lower than at approval**" in teal for D codes, "Higher than at approval" in red for T codes. States that the approved record is unchanged and that a call needs no approval (R12.30) |
| **Chain approval history** | Table: record, status, submitted by, returned by (with comment), approved by | Oldest first, read from the ledger (R3.15 element 15) |
| **Assistant panel** | Header with country, a "only CMON's own results" notice, suggested questions, answer cards (statement rows with evidence links), input | Answers only from deterministic results. Unknown questions get a fixed reply plus the "Future · needs sponsor approval" tag. No model, no network |
| **Gate row** | Status icon, title with country, explanation | For chain verification, TD-1 and TD-2, pre-pilot gate |
| **Manual-steps-removed note** | Check icon plus a list | Prototype only, for Owner's review; not in the product |
| **Badges** | `Concept` (violet dashed), `Future · needs sponsor approval` (amber dotted), `Approved · built in Increment n` (grey) | Mandatory on anything not built |

## 6. Navigation

Desktop: a fixed side bar grouped by the analyst's questions.

- **Command**: Executive overview · Alert intelligence
- **Investigate**: Situation investigation · Recommendation
- **Decide**: Decision records
- **Concepts**: Predictive insights (concept badge)

The top bar holds the breadcrumb, **country scope** (XA | XB; hidden on the overview, which shows
both), `as_of` and snapshot, the theme switch and the **CMON Assistant**. The assistant opens a
right-hand column (380 px) on every screen. Below 1280 px with the assistant open, the side bar
shrinks to icons.

Cross-links: every alert ID and resource name is a link. "Investigate" on an overview panel opens
that country's scoped situation. "Show on the dependency graph" selects the node.

## 7. Responsive rules

| Width | Layout |
|---|---|
| ≥ 1281 px | Side bar plus content plus optional assistant column |
| 1101–1280 px | As above; with the assistant open the side bar is icons only |
| 821–1100 px | Four-column KPI grids become two; main and side columns stack |
| ≤ 820 px (phone) | No side bar. **Bottom navigation** with six items (Overview, Alerts, Investigate, Advice, Decisions, Concept), a floating **Assistant** button, and the assistant full screen. All grids one column (KPIs two). Tables become labelled cards. The graph and timeline pan sideways **inside their cards** (minimum width 700 px and 620 px), never the page. Touch targets ≥ 40 px. Safe-area padding for the home indicator |

Rule: no horizontal page overflow at 390 px. Verified on iPhone 14 for every screen (Playwright,
scroll width 390 = viewport 390).

## 8. Accessibility

- WCAG 2.1 AA contrast for all text and chips in both themes (§3).
- Meaning never depends on colour alone: shapes for severity, border styles for evidence labels,
  filled versus outline for recommendations, and words everywhere.
- Skip link, landmarks (`nav`, `main`, `aside`), a visible 2 px focus ring, Escape closes the
  assistant, and graph nodes and timeline markers are keyboard operable.
- `prefers-reduced-motion` stops the edge animation.
- Live regions: the node detail and the assistant answers.

## 9. Wording rules (from R3.18 and SD decisions)

- Use "decision record", "Quick review", "Key-evidence review", "Full review", "Mark group
  reviewed (alerts stay visible and recorded)", "Mark these n alerts reviewed (same evidence;
  alerts stay visible and recorded)", and "No administrator action needed now (alerts kept)".
- Never use "acknowledge", "suppress", "validated", "closed" or "root cause confirmed" without
  the qualifier. The prototype passes a text search for these words.
- Use "Record external follow-up reference" (R3.16); "Lower than at approval" (SD-8);
  "CMON sends nothing" (SD-5); "You may call now" (SD-1).

— Nour (Design)
