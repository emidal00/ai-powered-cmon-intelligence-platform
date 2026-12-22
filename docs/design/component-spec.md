# CMON component specification (UX-2, for later implementation)

Author: Nour (Design). Date: 2026-12-22. Status: **specification only.** Omar implements after
Owner approves the design. This document turns [design-system.md](design-system.md) into exact
values. The reference implementations are [`prototype/index.html`](prototype/index.html) and
[`prototype/mobile-flow.html`](prototype/mobile-flow.html). It includes Abd's design review
findings F-1 to F-5 and his answers 2, 3, 7 and 9 (design-handoff.md, "Answers from Abd").

Rules for the build:
- Use the token names in §1 as CSS custom properties, exactly as written. Components never
  hard-code a colour.
- Stay with the stdlib server and vanilla JS: no build step, no external requests, CSP
  `default-src 'self'`. The UI renders engine and API fields and derives no intelligence
  (api-contracts CP-4).
- Every component lists its API fields (api-contracts §2 and §3). If the UI needs a field the
  API lacks, that goes back to Adam as a contract change (ADR-014).
- The workflow steps don't change. These are presentation components.
- Required operator texts are used **exactly** (Lara's tests search for them):

| Text | Where | Requirement |
|---|---|---|
| "Recovery reported, not yet confirmed" | Every RECOVERY_DETECTED state | R1.21 |
| "Recovery confirmed by evidence" + evidence alert IDs and heartbeat references | Every RECOVERY_VALIDATED state | R1.21 |
| "Follow-up review required: <trigger codes>" | Every follow-up | R12.12 |
| "Lower than at approval" | Follow-ups with D codes | R12.23 |
| "Changed since approval" | Follow-ups with T codes (one banner text for all T codes) | Abd answer 2 |
| "Suggested first contact (INFERRED from ranking): <team>; ownership <VERIFIED / NOT VERIFIED (reason)>. CMON sends nothing." | CALL banner | R9.3, Abd answer 3 |
| "Probable root cause candidates (INFERRED, not a verified cause)" | Candidate headings | R3.18 |
| "<n> alerts; follow-up when more than <threshold> in <window> (profile <id> v<n>)" | Recurrence watch | R12.28, §9.8, Abd F-4 |

## 1. Tokens

### 1.1 Colour (theme switch: `html[data-theme="dark" | "light"]`)

| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | `#0B1220` | `#F4F6FA` | Page |
| `--surface` | `#121B2E` | `#FFFFFF` | Cards, side bar, sheets |
| `--surface-2` | `#18243B` | `#EEF2F7` | Nested panels, KPI tiles, inputs |
| `--surface-3` | `#1F2D48` | `#E3E9F2` | Country chip, tracks |
| `--border` | `#26354F` | `#D5DCE7` | Dividers |
| `--border-strong` | `#36486A` | `#B8C3D4` | Control borders |
| `--text` | `#E7EDF6` | `#0E1726` | Primary text |
| `--text-muted` | `#A3B1C6` | `#4A5870` | Secondary text |
| `--accent` | `#2DD4BF` | `#0F766E` | Primary action, selection, leading candidate |
| `--on-accent` | `#0B1220` | `#FFFFFF` | Text on accent |
| `--focus` | `#7CC0FF` | `#1D5FB8` | Focus ring |
| `--sev-critical` | `#FF7A7A` | `#B42318` | CRITICAL |
| `--sev-major` | `#FFA552` | `#9A3D07` | MAJOR |
| `--sev-minor` | `#F5D04C` | `#8A5A00` | MINOR |
| `--sev-warning` | `#E9E46B` | `#6B6400` | WARNING |
| `--sev-info` | `#8FB8FF` | `#1D4ED8` | INFO |
| `--ev-observed` | `#7CC0FF` | `#1D5FB8` | "Seen in alerts" |
| `--ev-derived` | `#4FE0C8` | `#0B6560` | "Calculated by rule" |
| `--ev-inferred` | `#C9B6FF` | `#6D28D9` | "Inferred, not confirmed" |
| `--ev-unknown` | `#FFC86B` | `#8A4B00` | "Unknown: …", reasons, M items |
| `--rec-call` | `#FF7A7A` | `#B42318` | CALL ADMINISTRATOR |
| `--on-call` | `#0B1220` | `#FFFFFF` | Text on CALL |
| `--rec-monitor` | `#FFC86B` | `#8A4B00` | MONITOR |
| `--rec-none` | `#B6C2D4` | `#475569` | No administrator action needed now |
| `--ok` | `#5EE0A0` | `#05603A` | Reviewed, approved, recovery confirmed by evidence, chain verified |
| `--concept` | `#C9B6FF` | `#6D28D9` | Concept badges |
| `--tint` | `14%` | `14%` | Chip background: `color-mix(in srgb, <color> var(--tint), var(--surface))` |

Contrast for every pair is in design-system §3 (all WCAG AA).

### 1.2 Type, space, radius, elevation, motion

| Token | Value |
|---|---|
| `--font-ui` | `"Inter","Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif` |
| `--font-mono` | `"JetBrains Mono","SFMono-Regular",Consolas,"Liberation Mono",monospace` |
| `--fs-h1` / `--fs-h2` / `--fs-h3` | 22 / 17 / 14 px (h1 19 px at ≤ 820 px; 17 px in the mobile app bar) |
| `--fs-body` / `--fs-small` / `--fs-label` / `--fs-mono` | 14 / 12 / 11.5 / 12.5 px (body 15 px in the mobile flow) |
| `--fs-kpi` | 26 px, weight 700, `font-variant-numeric: tabular-nums` |
| `--space-1 … --space-6` | 4, 6, 8, 12, 16, 24 px |
| `--radius-tag` / `--radius-ctl` / `--radius-panel` / `--radius-card` / `--radius-pill` | 4 / 8 / 12 / 14 / 999 px (mobile: controls 12, sheet top 20) |
| `--shadow-card` | dark: `0 1px 0 rgba(255,255,255,.03) inset, 0 8px 24px rgba(0,0,0,.35)`; light: `0 1px 2px rgba(14,23,38,.06), 0 6px 18px rgba(14,23,38,.06)` |
| `--focus-ring` | `2px solid var(--focus)`, offset 2 px |
| `--motion` | 150–200 ms ease-out; none under `prefers-reduced-motion` |
| Layout | side bar 232 px (72 px icon rail); assistant 380 px; content max 1480 px; breakpoints 1280, 1100, 820 px |

## 2. Shared states

Every interactive component implements these. Values are changes from the default.

| State | Visual | Behaviour |
|---|---|---|
| Default | As specified | — |
| Hover (pointer only) | Border `--accent`; rows `--surface-2` | No layout shift |
| Focus-visible | `--focus-ring` | Keyboard only (`:focus-visible`) |
| Pressed | Brightness 0.95 | — |
| Disabled | Opacity 0.45, `cursor: not-allowed` | Always with a visible reason, for example "4 alerts left to review" or "may not approve (SD-9)" |
| Loading | Label kept, 16 px spinner at left, `aria-busy="true"` | Double submit blocked |
| Selected | `--accent` border, or `aria-pressed="true"` / `aria-current="page"` | — |
| Error | Text `--rec-call`, weight 600, `role="alert"` below the control | Operator text from the API's `{"error": …}`; never a stack trace |
| Empty | A muted sentence that says why, for example "No group matches this filter." | Never a blank card |
| Read-only (R2.10 broken chain) | Banner at the top of the record; every workflow control disabled except Record call | Text from the API |
| Stale (R3.11, R16.10) | The class card shows "Group changed: n new alerts"; its action refreshes the class | A review is never sent with outdated IDs |

## 3. Components

Sizes are in px. "Fields" are API names (api-contracts §2.2 and §3).

### 3.1 App shell
- **Side bar:** 232 wide, `--surface`, right border `--border`, sticky, full height.
  - Brand mark 30×30, radius 8.
  - Nav item: height 36, padding 8×10, radius 8, icon 18 (stroke 1.7), gap 10. Current item:
    16 % `--accent` tint plus a 3 px inset left bar.
  - Group headings 11 px upper case, `--text-muted`.
- **Top bar:** sticky, padding 10×24, `--bg` at 88 % with an 8 px backdrop blur, bottom border.
  In order: breadcrumb · spacer · country segmented control · snapshot and `as_of` (12 px
  muted) · theme button · assistant button.
- **Bottom nav (≤ 820 px):** six equal items, icon 20, label 10 px, padding 6 plus the safe
  area. Current item in `--accent`.
- **Mobile app bar (flow screens):** back button 44×44, title 17/700, country chip. Primary
  actions go in the footer.

### 3.2 Buttons

| Variant | Background / border / text | Use |
|---|---|---|
| `primary` | `--accent` / `--accent` / `--on-accent` | The one main action per area |
| `call` | `--rec-call` / `--rec-call` / `--on-call` | Record administrator call only |
| `secondary` | `--surface-2` / `--border-strong` / `--text` | Everything else |
| `ghost` | none / transparent / `--text` | Icon actions, Cancel |

Desktop: height 34 (padding 7×12), radius 8, 13 px weight 600, icon 16. Mobile: height 48,
radius 12, full width in footers, 15 px weight 700. At most two buttons side by side.

### 3.3 Chips, labels and badges

| Component | Spec | Fields |
|---|---|---|
| **Country chip** | Mono 11/700, padding 1×6, radius 5, `--surface-3`, 1 px `--border-strong`, `title="Country XA"` | `country` |
| **Severity chip** | Pill, padding 2×8, 11.5/700, tint background, coloured text. 7×7 marker: CRITICAL diamond, MAJOR triangle, others a dot | `max_severity` (compare case-insensitively, gap G-3) |
| **Recommendation chip** | Radius 6, padding 3×9, 11.5/800, letter-spacing .04 em. CALL filled `--rec-call`; MONITOR 1 px outline `--rec-monitor`; none 1 px dashed `--rec-none`, may wrap | `recommendation` |
| **Evidence label** | Radius 4, padding 1×7, 11/700, tint. OBSERVED and DERIVED solid; INFERRED 1 px dashed; UNKNOWN 1 px dotted. Text per R3.18 | statement `label` |
| **Check chip (K0–K6)** | Radius 4, padding 1×7, 11/800. PASS green outline; FAIL red outline on red tint; UNKNOWN amber dotted | `recovery_checks[].outcome` |
| **Status badge** | Upper case 10.5/800, padding 2×6, radius 4. Concept violet dashed; Future amber dotted; Approved or later muted outline; OK green outline | — |
| **HIGHLIGHTED tag** | 10.5/800, `--accent` text and border, radius 4 | `highlighted_alert_ids` |
| **Evidence ref** | Mono 11, `--accent`, 1 px `--border`, radius 4, padding 0×5, `white-space: nowrap`. A `<button>` that opens the evidence | alert IDs in `refs` |

### 3.4 Statement row
Flex, gap 8, padding 6 vertical, 1 px dashed bottom border (none on the last row). Contents:
evidence label (no shrink) · text (`overflow-wrap: anywhere`) · evidence refs. Exactly one
label per row (R3.6). Fields: `{label, code, text, refs}`.

### 3.5 CALL banner
- Box: padding 12×16, radius 12, 1 px `--rec-call`, background 12 % `--rec-call` over
  `--surface`.
- Contents:
  - warning icon 26;
  - title "Administrator call recommended now · <country>", 14/700;
  - small text with the rule, the alert ref and "You may call now: no review or approval is
    needed first (SD-1).";
  - the R9.3 contact sentence (table at the top), as text only, never a button that calls or
    pages (R15.6);
  - when a call is recorded, "Call already placed at HH:MM by <name>" in `--ok` 700.
- Actions: `call` "Record administrator call" (or "Record another call") and `secondary`
  "Open decision record". **Never disabled by status.**
- Fields: `recommendation`, `explainability.why`, `contacts`, incident `calls[]`.

### 3.6 KPI tile
`--surface-2`, 1 px border, radius 12, padding 12. Country chip floated top-right
**(required)** · value at `--fs-kpi` · label 12 muted. Add "synthetic test result" in the
label where R6.2 applies. Fields: `totals.*` with `totals.tag`.

### 3.7 Card
`--surface`, 1 px border, radius 14, padding 16 (12 on mobile), `--shadow-card`. Header row:
h2 · country chip · spacer · meta 12 muted. Any card with figures shows a country chip.

### 3.8 Data table and responsive cards
- Header 11 px upper case, letter-spacing .06 em, muted, 8 px padding, bottom border.
- Cells 9×8, top-aligned, bottom border. Row hover `--surface-2`. IDs in mono.
- At ≤ 820 px, rows become cards (1 px border, radius 10, padding 6×8), each cell prefixed with
  its label (`data-l`).
- A wide table scrolls inside a `.scroll-x` wrapper, never the page.

### 3.9 Class review card
`--surface-2`, 1 px border (`--ok` when done), radius 12, padding 12, gap 12.
- Line 1: severity chip · resource (mono, bold) · title · optional HIGHLIGHTED tag.
- Line 2: member refs with time and source.
- Line 3, exactly one of:
  - the **reason** for individual review, 12 px `--ev-unknown`, for example "CRITICAL: always
    reviewed individually (SD-10)" or "Class of one: …";
  - the **profile line**, 12 px muted: "Equivalent MAJOR alerts: allowed together by profile
    RP-XA-MB" or "WARNING: global default".
- Action: `secondary` "Mark these n alerts reviewed" (accessible name adds "(same evidence;
  alerts stay visible and recorded)"), or "Mark reviewed" for a class of one. When done:
  "✓ Reviewed by <name>" in `--ok`. Mobile: a 96×44 outlined button on the right ("n reviewed"
  or "✓ Done").
- **No "mark all" control in Full review** (Abd answer 7, decided; R3.4, R13, R16.7, SD-10).
- Fields: `groups[].classes[{class_key, alert_ids, representative, eligible, reasons, chunk_index}]`,
  profile ID (R16.5). Call: API route R13 `review-class` with `shown_alert_ids`.

### 3.10 Review progress footer
"<b>n</b> of N alerts covered · k of K actions" (12.5) · progress bar 8 high, radius 99, track
`--surface-3`, fill `--accent` with a 200 ms width transition, `role="progressbar"` · primary
Submit, disabled with "x alerts left to review".

### 3.11 Four-eyes approval panel
A card with:
- Opened by / Prepared by / Submitted by / Acting as (13 px, values bold);
- an eligibility line shown **before any action**: green "independent, may approve" or red
  "may not approve: opened, prepared or submitted this record (SD-9)";
- a comment textarea (required for Return, with an inline error);
- `primary` Approve decision and `secondary` Return to analyst, both disabled when the actor
  is ineligible.

An API refusal shows as an error and appears in the history as `access_denied`. Fields:
incident `opened_by`, `preparers`, `submissions[]`, ledger entries; API route R9.

### 3.12 Approval view: the 15 R3.15 elements (Abd F-1)
Shown whenever a record is PENDING_APPROVAL (and kept on APPROVED). **All 15 elements are
expanded on one screen.** None goes in a collapsed section, tab, drawer or second screen.
Optional context (graph, timeline) may follow below in collapsed sections, and never replaces
the text of element 7 (candidates) or element 8 (conflicting evidence).
- **Desktop:** a card titled "Approval view: all 15 elements (R3.15)" with the country chip and
  "expanded, no further navigation". Grid of 3 columns (2 at ≤ 1100, 1 at ≤ 820), gap 10.
- **Element tile:** `--surface-2`, 1 px border, radius 10, padding 10. Number disc 22×22 on
  `--surface-3`, 11/800 · title 12.5/700 · body 12 px.
- **Mobile:** an ordered list of cards (padding 10×12, gap 8), numbers as list markers.
- **Elements in order:**
  1. system recommendation (rule, version, input alerts, plus K0–K6 when R14.1 applies);
  2. analyst decision and override direction with reason;
  3. changes since submission;
  4. tier and reasons;
  5. highlighted alerts;
  6. individual, group and class reviews with reviewer and time;
  7. probable root cause candidates (INFERRED, not a verified cause);
  8. conflicting evidence;
  9. missing information;
  10. recovery state per episode (R1.21 texts);
  11. customer impact and its basis;
  12. administrator call;
  13. correlated groups accepted and rejected;
  14. submissions and return comments;
  15. approval history of this chain (§3.14).
- **Fields:** the record snapshot (`snapshot.*`), ledger entries, `report_to_dict` keys
  (api-contracts §2.2).

### 3.13 Decision-history timeline
- Left rule 2 px `--border-strong` at x = 7; item padding 4×0×12.
- Node: a 10×10 circle with a 2 px border, `--accent` for people, `--ev-inferred` for
  `cmon-system`, `--rec-call` for `access_denied`.
- Time line: mono 11.5 muted, "HH:MM:SS UTC · actor". Body: ledger action (mono 12, bold) ·
  detail.
- Newest first. Fields: API route R3 ledger `entries[]`.

### 3.14 Chain approval history table
Columns: Record · Status · Submitted by · Returned by (with comment) · Approved by. Oldest
first. Responsive cards on mobile. Fields: ledger along `follow_up_of` (R3.15 element 15).

### 3.15 Follow-up card
- Box: a card with a 1 px border in `--ev-derived` (direction `decrease`) or `--rec-call`
  (otherwise).
- Header: "Follow-up review <id>" · country · DRAFT badge · "opened by cmon-system · linked to
  <id>".
- Banner, keyed on `direction` and **never on the code prefix** (Adam answer 6):
  - "**Lower than at approval**" when every trigger has `direction: "decrease"` (teal);
  - otherwise "**Changed since approval**" (red; Abd answer 2), including triggers with no
    direction (T6, open question Q-U6).
- Under the banner, always the exact line "Follow-up review required: <trigger codes>", then one
  line per trigger: code chip (D1, D5, T6, T8 …) and its reason.
- Footer: "The approved record <id> is unchanged…". For a CALL, add the R12.30 escalation
  sentence.
- Fields: `follow_up_review.triggers[{code, text, direction}]` (Omar adds `direction`, §9.10.6).

### 3.16 Dependency graph
Reads **only** `situations[].dependency_graph` (W8f plus G1–G10). The browser computes no
topology. SVG with `viewBox 0 0 1000 480`, width 100 %. On mobile, `min-width 880` inside
`.scroll-x`.
- **Layout:**
  - column x = 50 + 112 × `layer` (layer 0 service, 1 application, 2 and above components);
  - rows within a column in payload order, y = 50 + 400 / (n + 1) × (i + 1);
  - `layer: null` nodes in a dashed "not linked (M1)" box at x = 898–994 (centre 945),
    `--border-strong` 4 4 dash, radius 12;
  - layer headings 12 px muted at y = 22 ("service", "application", "layer n").
- **Component node:**
  - ring r = 21, stroke 3 (5 when selected);
  - fill `--surface`, or an 18 % severity tint while `status` is DETECTED or ONGOING;
  - category code 10 px muted in the centre;
  - label 15/650 at y + 40 (y + 47 for the leading node);
  - sub-label 12.5 muted at y + 54 (y + 61): "leading · 7", "alternative · 5", "symptom · 1",
    "not monitored (M2)" or "not in catalogue (M1)";
  - labels have a 4 px `--surface` halo (`paint-order: stroke`) so edges never cut through
    text.
- **Application and service node:** rounded rectangle 100×40, radius 10, `--surface-2` fill,
  2 px `--border-strong` (3 px `--accent` when selected); `id` in mono 11.5 inside; two
  sub-lines 12.5 muted below (application: "application", "<criticality> · <n> components";
  service: "service", "customer-facing"). Never dimmed by the explains overlay.
- **Ring colour:** `--sev-*` by max severity; `--ok` when `status` is RECOVERY_VALIDATED;
  `--border-strong` when NO_ALERT. **Dashed** (5 3) when RECOVERY_DETECTED, `monitored: false`
  or `mapped: false`.
- **Badge:** r = 8 at (x + 16, y − 16): ✓ on `--ok`; "?" on `--ev-unknown`; "M3" outlined in
  `--ev-unknown` (from the M3 lines, not from `heard`). The exact `status_reason.text` goes in
  the SVG `<title>`, the accessible name and the side panel (Abd F-2).
- **Leading halo:** r = 29, 2 px dashed (3 3) `--accent`.
- **Explains overlay:** a ring at r = 27, 2 px solid `--accent`, on each explained component;
  other components at opacity 0.35.
- **Edges:**
  - dependency: cubic path, 1.6 px `--border-strong`, 7×7 arrow marker; the type in operator
    words (12 px, halo) ends 8 px before the arrowhead, 9 px above it;
  - `on_leading_path`: 2.2 px dashed (5 4) `--accent` with animated `stroke-dashoffset`; static
    under reduced motion;
  - membership: dotted (2 4), drawn only from the lowest component layer;
  - serves: as dependency, from the application to the service;
  - `<title>`: "<from> <type words> <to> · <edge_class> edge · on the leading candidate's path
    (<catalogue_ref>)".
- **Under the graph:** legend; `impact_paths[].statement` rows (INFERRED, verbatim);
  "n more components not shown: <reason>" when `omitted.nodes` is not empty; the M1 line.
- **Interaction:** `<g role="button" tabindex="0">` with `aria-label` "id, role or context,
  status_reason text, max severity". Enter or Space selects. The side panel is a live region.
- **Fields:** `graph_version`, `catalogue_ref`, `edge_classes`, `leading`,
  `nodes[{id, kind, name, category, layer, context, status, status_reason, monitored, heard, mapped, candidate_role, candidate_rank, criticality, customer_facing, relation}]`,
  `edges[{kind, from, to, type, edge_class, on_leading_path}]`, `impact_paths`, `omitted`;
  `candidates[].explained` and `score`.

### 3.17 Swimlane timeline
SVG `viewBox 0 0 800 (34 + 28 × lanes)`, `min-width 620` inside `.scroll-x`.
- Lanes: label 11/600 at x = 8; one lane every 28 px.
- Time axis from x = 100 to 780, dashed grid ticks every minute for spans of 10 min or less,
  every 5 min up to 30.
- Markers:
  - problem: a circle r = 6.5 in the severity colour;
  - CRITICAL: a 14×14 square rotated 45°;
  - recovery: a 12×12 rounded square with a 2.5 px `--ok` stroke.
- Silence band: a rectangle 18 high, hatched, with a 1 px dashed `--ev-unknown` border and the
  label "not reporting since HH:MM (M3)".
- Markers are focusable buttons with labels.
- Fields: alerts (source, time, severity, state), M3.

### 3.18 Source × component matrix
- Table: component column left-aligned (mono, bold), one column per source (10 px headers).
- Counts **per alert** from `groups[].alerts[]`, split into problems and recoveries by the
  engine's classification (never by state or title in the browser).
- Cell: a button at least 34×26, radius 6, 1.5 px border in the worst problem severity's colour,
  22 % tint fill (`--ok` border when recoveries only). Text: the problem count, plus "n✓" in
  `--ok`. `title` and `aria-label` list each alert ID, time and event type, plus
  `cmon_observed_resource_id` for aliased alerts.
- An empty cell is a muted "·".
- Beneath: a muted line explaining the counts, then the engine's F5, C2 and C10 statements as
  statement rows, verbatim (the leading component open, the others in a `details` section). The
  browser composes no sentence here.
- Fields: `groups[].alerts[{alert_id, source, severity, state}]`, the classification, and
  `candidates[].features[F5].statement`, `candidates[].conflicting[C2, C10]`.

### 3.19 Candidate card and feature rows
- Box: a flat card, with an accent border for the leading candidate.
- Header: rank badge · resource (mono) · score 20/700.
- Score bar 8 high, `--accent` for the leading candidate, muted otherwise.
- DERIVED line: "Explains n affected components · <R1.21 state>".
- **Feature row:** grid `34px 1fr auto`, gap 8, padding 5×0, dashed divider. Contents: code
  (mono bold) · operator name, then the evidence label and statement (11.5 muted) · points (mono
  bold; green > 0, red < 0, muted 0).
- **Feature names** (Abd answer 9; points always beside the name, R8.3):

  | Code | Operator name |
  |---|---|
  | F1 | Deepest affected component |
  | F2 | Explains other affected components |
  | F3 | Earliest problem |
  | F4 | Condition type hint (inferred) |
  | F5 | Two or more sources |
  | F6 | Highest severity |
  | F7 | A dependant started earlier (more than 60 s) |

- **Why not leading** (alternatives only): a `details` section; the summary shows the first
  `why_not` line, the body one statement row per further line, each with its own label.
- Action: "Show what it explains".
- Fields: `candidates[].features[{code, name, points, statement}]`, `why_not`, `explained`.

### 3.20 K0–K6 checklist
- Rows use the feature-row grid: code · name and evidence · check chip.
- Footer: "Any FAIL or UNKNOWN keeps CALL. All PASS would give MONITOR under Rule 1R."
- When R14.1 doesn't apply, show the muted sentence "Not shown: no CRITICAL episode has a
  linked recovery yet (R14.1)".
- Fields: `recovery_checks`.

### 3.21 Recurrence watch
- When PI-1 is in the payload, show `forecast.recurrence_watch[].statement` (RWATCH)
  verbatim with a `status` chip; the wording below is the fallback the prototype uses until then.
- Text (Abd F-4): "<n> alerts; follow-up when more than <threshold> in <window> (profile
  <id> v<n>)".
- Bar: the count against threshold + 1, so the bar is never full at the threshold. Scale
  labels "<n> alerts · <country>" and "fires above <threshold>".
- DERIVED. It never reads as fired until the count exceeds the threshold.
- Fields: T8 counter and profile (R12.28).

### 3.22 Snapshot switch and "What changed" card
- **Product:** "What changed" appears only on decision records, built from
  `follow_up_review.triggers[]` (Adam, Q-U1). The snapshot switch and the T1→T2 card are
  **demonstration only**, titled "Demonstration: two snapshots compared", with a Demonstration
  tag.
- Segmented control: radius 9, padding 2; buttons 5×10, 12.5/600; pressed = `--surface` plus
  shadow. Labels "T1 · HH:MM:SS".
- The "What changed since <earlier>" card has an accent border and holds statement rows only.
- Fields: Adam Q-U1.

### 3.23 Bottom sheet (mobile confirmations)
- Scrim `rgba(0,0,0,.55)`.
- Sheet: `--surface`, top radius 20, padding 10×16 plus the safe area. Contents: a 40×5 grab
  handle, title 17/700, key-value list, the primary action, then a ghost Cancel.
- `role="dialog" aria-modal="true"`. Focus moves to the first control. Escape or a tap on the
  scrim closes it.
- Used for Record call, Submit, Approve, and Return (comment required).

### 3.24 Assistant panel
- A 380-wide column (full screen on mobile).
- Header: avatar 26 · "CMON Assistant" · "Answers only from CMON's own results · <country>" ·
  close.
- Body, in order:
  - a notice banner;
  - suggested-question pills (radius 999, padding 4×10, 12 px);
  - messages: user messages on the right with an 18 % accent tint, max width 85 %; CMON
    messages on `--surface-2`, as statement rows with the source line "CMON deterministic
    results for <country>, as of <time> (<snapshot>)".
- Input with an Ask button.
- An unknown question gets the fixed reply plus the "Future · needs sponsor approval" badge.
- `aria-live="polite"`. The assistant may only select existing statements (ADR-007; SDN-3).

### 3.25 Gate row, banners, manual-steps note
- **Gate row:** icon 20 (stroke 2: an `--ok` check or an `--ev-unknown` alert), the title in
  bold on its own line with the country, and an explanation in 12 px.
- **Banners:** padding 12×16, radius 12. Variants: `call`, `info` (`--surface-2`), `concept`
  (dashed `--concept`), `lower` (`--ev-derived`).
- **Manual-steps note:** prototype only, **not built**.

## 4. Accessibility checklist (each component)

- Contrast per design-system §3; never colour alone (shapes, border styles, words).
- Every control is a native `button`, `a`, `input`, `select` or `details`, or has a `role` and
  `tabindex`.
- A visible focus ring; a logical tab order; Escape closes overlays.
- Live regions for the node detail, assistant answers and inline errors.
- Touch targets of 44 px or more on mobile.
- No page-level horizontal scroll at 390 px.
- A text search finds none of "acknowledge", "suppress", "validated", "closed", "root cause
  is", "tamper-proof" or "Mark all" (R3.18, R8.4, Abd answer 7).

— Nour (Design)
