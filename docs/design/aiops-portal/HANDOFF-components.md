# CMON visual system: component handoff for Tala

Source of truth: the CSS at the top of `noise.html` / `alert-gaps.html` (shared `core.css` block) and the
JS helpers that follow it (shared `core.js` block). Every page is self-contained and makes no external requests.
Lara (UI/UX).

> **SD-11 (2026-12-26):** UX-1 (`docs/design/prototype/index.html`, `design-system.md`, `design-handoff.md`) is the master design for the whole platform. The tokens, top tabs and components in the first sections below describe the top-tab mockups (a118dda, tala-ui-v2). They were **never approved**. Keep them only as a record of the current build, and do not use them for new work. The KB workspace (last section) is now built in the UX-1 shell. Each difference between the current portal and UX-1 is listed for the Owner's approval in [`../ux1-deviations.md`](../ux1-deviations.md); do not integrate other modules into the UX-1 shell before those approvals and KB acceptance.

## Tokens
| Token | Value | Use |
|---|---|---|
| `--bg` / `--bg2` | #0a1020 / #0e1628 | page / filter bar, nested panels |
| `--panel` / `--panel2` | #121c33 / #16223d | cards / chips, tabs |
| `--line` | #22304f | borders, table rules |
| `--text` / `--muted` / `--dim` | #e7eef9 / #93a3c0 / #6b7a99 | body / secondary / axis labels |
| `--brand` / `--brand2` | #2dd4bf / #0f766e | selection, primary button, active window |
| `--accent` | #8b9cff | DERIVED labels, groups |
| Severity | crit #f43f5e, major #fb923c, warning #facc15, minor #60a5fa, info #94a3b8 | chips, bars |
| States | ok #34d399, inferred #c084fc, unknown #d6b98c | labels |
| Radius | 14 px cards, 12 px groups, 10 px buttons, 7 px chips | |
| Type | system UI stack; 21/15/12 px headings; KPI value 27 px (22 px mobile) | |
| Breakpoints | 1100 px (KPI 3 columns), 760 px (mobile: 1 column, 2-column KPI, filters behind a button) | |

## Components and states
| Component | Class / function | States |
|---|---|---|
| Header + module nav | `header.top`, `.mnav a.on` | active module |
| Filter bar | `.fbar`, `shell()` | country, data mode (operational / uploaded file), application, source, severity; mobile: `.fbar.open` |
| Analysis window | `.win button.on`, `drawWin()` | presets 15m, 30m, 1h, **2h default**; 24h; Custom (popover `.pop.on`); "Entire dataset" only in uploaded-file mode (its default) |
| KPI card | `.card.kpi` with `--c` accent | value, sub-line, one-line definition; `n/a` with reason |
| Executive summary | `.card.exec` | normal; empty-window message (never "insufficient history") |
| Available analyses | `.avail .av.yes / .part / .no` | AVAILABLE / PARTIAL / NOT AVAILABLE, with reason from the engine `capabilities` |
| Labels | `.lab.l-obs / l-der / l-inf / l-unk / l-ill` | OBSERVED, DERIVED, INFERRED, UNKNOWN, ILLUSTRATIVE; alert evidence in gap cards uses `SUPPORTING` |
| Gap class badge | `.cls.cls-c / -p / -i / -m` | Confirmed (solid red), Potential (amber dashed), Insufficient (grey dotted), Missing knowledge (purple hatched) |
| Class summary card | `.clsk.clsk-c / -p / -i / -m` | click: opens that class group, closes others |
| Finding card | `details.fcard` (+ `.fk-c/-p/-i/-m` for gaps; left border colour per noise type) | collapsed: title, type chip, confidence; open: application, component, source/rules, evidence (with versions), trigger chart, impact, action (automatic: false), missing information |
| Grouped list | `groupedList(el, groups, card)`, `.lgrp`, `.lhead`, `.pager` | group open/closed, 5 per page, Show more / Show all / Show fewer, search, Expand all / Collapse all |
| Horizontal bars | `hbars(rows,{click})` | stacked problem/recovery; clickable to filter; UNMAPPED kept |
| Trend chart | inline SVG, `trendBuckets()` | bucket size follows the window |
| With/without KB | `.hbar` pairs + table | raw only (grey) vs with KB (brand) |
| Coverage heatmap | `table.heat .hg / .ha / .hr / .hu`, badge `.hn` | all / partly / none covered; `?` when no Defined Alerts; badge = findings count |
| Match ladder bar | `.stack` | ML-1, ML-2, ML-2s, ML-A, ML-0 |
| Trigger validation | `trig(f)` SVG | readings line, threshold line, observed run vs required span |
| Export | `exportCSV()`, `exportJSON()` | RFC 4180, formula-injection guard, window in first comment row |
| Tooltip | `.tip`, `bindTips()` | hover on desktop, tap on mobile |

## Rules the components must keep
- CRITICAL is never hidden; customer impact stays UNKNOWN without a named evidence field; INFERRED stays labelled.
- Noise headline counts noise candidates only; self-recoveries inside CALL or protected situations sit in "Incident evidence, not noise".
- A component that sends alerts is never "unmonitored": show it as missing knowledge, naming the tool export.
- Recommendations only; never offer suppress, close or delay actions.
- No EOL dates.

## Executive summary, trend chart, coverage heatmap (specs for tala-ui-v2)

These field names were checked against what tala-ui-v2 (14e6320) actually returns, using `App.handle` with `build_portal` on mobile T2. That build returns XA 2h data; XA 15m returns an empty window; XB 2h has no Defined Alerts. If a field is missing, render the state named below. Do not invent a number. Every figure is labelled "synthetic test result" (`summary.tag`).

### 1. Executive summary (one card at the top of each module)

**Noise: `GET /api/noise?country=XA&window=2h`**

| Slot | Source field | XA 2h value |
|---|---|---|
| Headline | `summary.line` | "19 problem alerts -> 13 groups -> 4 situations" |
| Reduction KPI | `summary.situation_reduction.text`; tooltip: `.reason` + `.method` | 78.9% (STATISTICAL) |
| Secondary KPI | `summary.grouping_reduction.text` | 31.6% |
| Noise candidates | `summary.noise_findings`; chips from `summary.noise_by_type` (show non-zero only) | 1 (REPETITIVE 1) |
| "Incident evidence, not noise" | `summary.duplicates_within_call.{findings,alerts}` + `summary.self_recovered.within_call_or_protected` | 5 findings / 6 alerts; 6 recoveries |
| Savings line | `savings.hours_saved`, `savings.excluded.text`, `savings.assumptions.source` | 0.0 h, "6 duplicates inside active incidents not counted", "assumption — replace with the D10 baseline" |
| Knowledge line | `knowledge_basis` + first `missing_knowledge[].text` | PARTIAL; "Catalogue entries for xa-lab-srv99: absent…" |
| Footer | `policy` | "Recommendations only: nothing is suppressed…" |

- Text template: `{line}. {noise_findings} noise candidate(s); {within_call} finding(s) are incident evidence, not noise. Situation reduction {situation_reduction.text}.` Build the sentence only from these fields; never add your own adjectives.
- Label savings DERIVED. If `savings.assumptions.cost_per_hour` is null, show hours only, with "cost not supplied".

**Gaps: `GET /api/alert-gaps?country=XA&window=2h`**

| Slot | Source field | XA 2h value |
|---|---|---|
| Headline | `summary.components_with_definition` / `summary.components` | "5 of 11 components have an enabled Defined Alert (45%)" |
| Class strip | `summary.by_class` in the fixed order CONFIRMED_GAP, POTENTIAL_GAP, INSUFFICIENT_EVIDENCE, MISSING_KNOWLEDGE | 3 / 1 / 5 / 19 |
| Top findings | up to 3 `findings` with `assessment_class=="CONFIRMED_GAP"`, sorted by confidence (HIGH first), then `title` | e.g. the stor-pct-01 "can never fire" finding |
| Rules | `summary.definitions_fired` / `summary.definitions_enabled` | fired / enabled |
| Caveats | `limits[]` (all) + `method_note` (collapsed) | 2 limits |

- Always show this fixed sentence under the class strip: "Silence in a short window is Insufficient evidence, not a gap."

**States (both modules)**

| State | Trigger | Render |
|---|---|---|
| Normal | data present | as above |
| Empty window | noise `empty==true` or `summary.alerts==0`; gaps `summary.alerts_in_window==0` | Noise: `message` ("No alerts in window"), the window range and a "Widen window" button with the presets. KPIs show 0, never "—". Gaps: **still show** config-only findings. XA 15m returns 3 CONFIRMED (2 RULE_CONFLICT, 1 THRESHOLD_SUSPECT), and these are valid with no alerts. Add the line "No alerts in this window: only rule-configuration findings can be drawn". |
| Limited | any `capabilities[].status=="limited"` | Amber "Limited" pill on the card, linking to the capabilities panel. List the limited names inline, e.g. noise SAVINGS_ESTIMATE; gaps COVERAGE_MISSING, RULE_DUPLICATE, RULE_SILENT, THRESHOLD_SUSPECT. |
| No KB / partial | noise `knowledge_basis` in {NONE, PARTIAL} | Slate "Partial knowledge" pill, plus the comparison row from `breakdowns.with_kb.totals` vs `breakdowns.without_kb.totals` |
| No Defined Alerts | gaps `summary.definitions==0` (XB) | Replace the headline with "No Defined Alerts supplied: coverage cannot be measured". Show the `missing_knowledge` MK-DA text and the action "Load the Defined Alerts export". Class strip shows 0/0/0/0, greyed out. **Never** say "unmonitored". |

### 2. Trend chart (Noise module, plus an optional mini-trend on Gaps)

- Neither API returns time buckets yet. Noise `groups[]` has `kind`, `first`, `last`, `alerts` and `alert_ids` per group, which is enough to derive the chart client-side.
- **Interim (Tala, client-side):**
  - Bucket each group by `first` into the window `[window.from, window.to)`.
  - Stack `problem` and `recovery` (from `kind`) using `alerts` counts.
  - Overlay a line for noise-candidate alerts: alert_ids of findings with `noise_candidate==true`, matched to groups.
- **Bucket rule:** use the smallest of 1, 2, 5, 10, 15, 30 or 60 min that gives at most 30 buckets. For 2h that is 5 min (24 buckets); for 24h, 60 min; for 15m, 1 min.
- **Requested from Omar** (so all clients compute it identically): add `trend` to cmon.noise/1:
  `{"bucket_minutes":5,"buckets":[{"start":"…Z","problem":n,"recovery":n,"noise_candidate":n,"critical":n}]}`. Include zero buckets so gaps in the data are visible.
- **States:**
  - Empty: draw the axis with zero bars, plus `message`.
  - A single bucket: show a bar, not a line.
  - CRITICAL: mark with a red tick above the bucket; never hidden.
- **Accessibility:** provide a table toggle ("View as table") with the same numbers.
- **390 px:** at most 12 visible bars, with horizontal scroll inside `.scroll-x`. The page itself must not widen.

### 3. Monitoring coverage heatmap (Gaps module)

- Rows are applications; columns are layers (category).
- **Fields available today:**
  - `breakdowns.by_application` and `breakdowns.by_component` give alert counts only.
  - Coverage per component must come from findings: a component is uncovered when a COMPONENT_UNMONITORED, COVERAGE_MISSING or hop_1 finding has it in `scope.resource_ids`.
  - The component list and its layer need the catalogue, which the gaps payload does not include (only `knowledge.catalogue_ref`).
- **Requested from Dev-2:** add `coverage` to cmon.alert-gaps/1:
  `{"layers":["application","database","middleware","network","server","storage"],"rows":[{"application_id":"APP-XA-MB","cells":{"storage":{"components":["mb-stor-01"],"with_definition":1,"findings":{"CONFIRMED_GAP":1,"MISSING_KNOWLEDGE":2}}}}],"unmapped":{"components":[…],"alerts":3}}`.
  Each cell needs `components` (array), `with_definition` (int) and `findings` (counts by class).
- **Cell rules:**

  | Cell condition | Display |
  |---|---|
  | `with_definition == len(components)` | green "covered" |
  | `0 < with_definition < len(components)` | amber "partial n/m" |
  | `with_definition == 0` and components present | red "no enabled rule" |
  | `summary.definitions == 0` | dashed "?": unknown, not red |
  | no components | `·`, not clickable |

  - Add a badge with the cell's findings total. Clicking a cell filters findings to the cell's `components`.
  - Put the colour key under the grid, and add a pattern to every colour as well (state is never shown by colour alone).
- **States:**
  - No catalogue: show the panel with "Needs a catalogue: load the CMDB export to map components to applications and layers". No grid.
  - UNMAPPED alerts: a separate row, "Alerts on components not in the catalogue (n)". This links to the missing-knowledge group and is never coloured red.
  - Empty window: the grid still renders, because coverage is configuration. Cell badges count only findings for the window.
- **390 px:** transpose the grid (layers as rows, one application per tab), or scroll it horizontally inside `.scroll-x` with a sticky first column.

## Missing-knowledge grouping and pagination (Gaps)

Prototype: `alert-gaps.html`, class "Missing knowledge". Screenshots are at 1440 and 390 (paths in the hand-back). XA 2h has 19 findings in 9 groups.

- **Level 1: tool or export.**
  - Key = `scope.sources[0]`. If that is empty, use the tool the engine names in its text. The interim client parses this today; Dev-2's aggregation should emit it as a field.
  - `orphan_rule` goes under "Defined Alerts export (orphan rules)".
  - A finding with no tool goes under "No monitoring tool named". Today that is mb-svc-auth hop_1.
  - Sort by finding count descending, then by name.
- **Group header (collapsed):**
  - The "Tool" or "Source" chip and the name.
  - "n findings · m components", where m is the distinct `scope.resource_ids`.
  - Condition chips, `label: count`, built from the type or subtype:
    - alert_without_definition: "Alerts with no matching rule"
    - COMPONENT_UNMONITORED: "Alerting components without an enabled rule"
    - COVERAGE_MISSING: "Tool in monitored_by without a rule"
    - hop_1: "Providers of monitored components without a rule"
    - orphan_rule: "Rules whose target is not catalogued"
- **Group body:**
  - One recommended action for the group. For a tool: "refresh the {tool} Defined Alerts export and confirm the catalogue's monitored_by…". Mark it "recommendation only; automatic: false".
  - Then the individual finding cards, unchanged: evidence, confidence, missing information.
  - Show the first 6 cards, then "Show n more in this group".
- **Pagination:** the groups are items in the standard `groupedList`: 5 groups per page, with "Show n more", "Show all", "Show fewer", search across all cards and "Expand all / Collapse all". Every card stays in the DOM, so search and export are unchanged.
- **Wording:** a component that sends alerts is never "unmonitored". The chip says "without an enabled rule" and names the tool export.
- **Requested aggregate shape from Dev-2:** `missing_knowledge_groups:[{"tool":"os-agent","kind":"TOOL","finding_keys":[…],"components":[…],"conditions":{"alert_without_definition":3,"COMPONENT_UNMONITORED":1},"recommendation":{"text":…,"automatic":false}}]`. Findings stay in `findings[]`; groups only reference them, so exports keep all rows.
- Page-level `missing_knowledge[]` items (MK-DA, MK-MONITORED-BY) stay in the separate "Missing knowledge sources" panel. They are not grouped with the findings.

## Remaining tabs: Overview, Knowledge Base, Intake, Incidents (mockups)

The files are `overview.html`, `knowledge.html`, `intake.html` and `incidents.html`. They use the same `core.css` and `core.js` as the Noise and Gaps mockups. Their data is the real tala-s3 boot for mobile T2: `PortalData.boot()`, `page_boot()`, and `POST /api/intake/dry-run` for each bundled sample. EOL and lifecycle fields are removed from that data.

- **Navigation.** Six modules in one header row at desktop size. Below 760 px they move to a fixed bottom bar with icon and label: Overview, Noise, Gaps, Knowledge, Intake, Incidents. The page gets 84 px of bottom padding so the bar never covers content.
- **Filter bar per tab.**
  - Overview: country and analysis window. No application, source or severity filters.
  - Knowledge Base, Intake and Incidents: country only, with a fixed line saying why the window does not apply ("Configuration data", "Dry run: nothing is stored", "Incident workflow: unchanged").
- **Overview.**
  - Reconciliation strip: `reconciliation.text`, `.legend`, and a "Totals reconcile" pill. If `groups_add_up` or `recommendations_add_up` is false, show the red "report this to QA" text.
  - Six KPIs: situations, CRITICAL situations, problem alerts, alert groups, noise candidates, confirmed gaps. Confirmed gaps shows `?` when `summary.definitions==0`.
  - Four module tiles that link to the tabs. The tiles follow the window.
  - Situation cards: CALL first, then CRITICAL. The six answers sit in a 2-column grid (1 column on mobile). Root cause carries the INFERRED label. Customer impact is UNKNOWN unless an evidence field supports it.
  - CALL cards also get a dependency view from `card.graph`: layers left to right, status colours, the path from the inferred lead in teal, and a legend.
  - "Open in incident workflow" links to `incidents.html#<situation_key>`. In the app, keep the existing `appHref` link.
- **Knowledge Base** (read-only).
  - Six count KPIs.
  - Topology SVG by layer. Line style and colour both carry link status: documented solid green, inferred dashed purple ("not used until approved"), missing dotted red. Box style shows rule status: solid teal means the component has a Defined Alert rule; dashed amber means monitored but no rule.
  - Sources and mappings panel with DRAFT badges.
  - Applications table and Components table with search and a layer filter. On mobile the secondary columns are hidden with `td.hm`.
  - Relationships list.
  - Knowledge gaps grouped by `code` using the standard `groupedList`.
  - LIFECYCLE_UNKNOWN gaps are hidden (EOL stays hidden), so the count is 15, not `counts.gaps` 21. In the app, filter them the same way and label the difference.
- **Intake.**
  - Sample list on the left; horizontal scroll on mobile.
  - Mapping header and a 4-step strip: Mapping (DRAFT), Dry run, Validate, Approve. The last two steps happen outside the screen.
  - "Run dry run" shows: rows read, loaded and refused; cross-country count; a loaded-versus-refused bar (refused is hatched); the rows-add-up check; refused rows with reasons; value-map, absent-field, default and fallback notes; draft records.
  - "Try a mapping" is shown disabled (server mode only).
  - XB has no samples and shows an empty state.
- **Incidents** (the workflow is unchanged; this mockup only mirrors its rules).
  - Tabs: Situations, Incidents, Waiting for approval.
  - Detail flow: Open incident → prepare (recommendation, justification, note) → Submit for approval → Approve or Return to analyst.
  - Justification is required when the recommendation differs from the system's. A return requires a comment.
  - Approval is refused when the approver opened, prepared or submitted the incident (NFKC plus lower-case compare, as `independenceGrounds`).
  - An administrator-call panel appears for CALL situations.
  - The append-only decision history is shown alongside. Form input is kept when a submit is refused.
  - One pending incident is seeded and labelled ILLUSTRATIVE. Nothing is stored.
- **Checks (my run of shootmod.js).** All six pages: 0 page errors, 0 external requests, width 1440 at 1440 px and 390 on iPhone 14. I clicked through the incidents flow in the browser:
  - four-eyes refusal for analyst-1;
  - Return with no comment refused, then returned with a comment;
  - a changed recommendation refused without justification, then submitted with it;
  - approved by approver-9.
  The screens matched each step.

### Engine fields now available (dev2-s3 c09d893)

- `coverage` and `missing_knowledge_groups` now match the shapes in the specs above, so Tala can drop the client-side interim rules.
- Note for the heatmap: XB `coverage` cells show `with_definition: 0` next to listed components, and there is no flag inside `coverage` itself. Read `summary.definitions==0` and draw `?` (dashed), never red.

## Design QA: tala-ui-v2 c4c8ae8 (rebased onto D-9 14385c2), mobile T2 XA, 1440 and 390

I ran this build locally (`python -m cmon.web --dataset mobile --country XA --page portal`) and drove it with Playwright.
- Page errors: 0. Horizontal overflow: none at 1440 or 390.
- **CSV export defect: fixed in this build.** With Classification set to Confirmed gap, the screen shows "3 shown" and the export has 3 data rows. The first line reads `# country XA; window 2h …; filter: classification=CONFIRMED_GAP type=all confidence=all; 3 of 28 findings`.
- Before the rebase, 14e6320 and tala-s3 43059b6 exported all 28 rows with the same filter.

Mismatches against the mockups. M = must fix before the Owner review; S = should fix.

| # | Tab | Viewport | Mismatch | Fix |
|---|---|---|---|---|
| Q1 | Noise, Gaps | both | Two window controls: the segmented presets **and** the old "Analysis window" select with Apply. On a phone the window block fills the first screen. | Keep only the segmented control. Custom opens the date-time popover. Remove the select and Apply, or hide them once JS is running. (M) |
| Q2 | Noise | both | No executive summary card. The capabilities panel takes the top of the page. | Executive summary (spec 1) on the left, capabilities on the right (collapsed on mobile), then the KPIs. (M) |
| Q3 | Noise | both | The KPI row has no **Noise candidates** KPI (the headline number) and no per-type KPIs (storms, flapping, FP candidates, self-recovered). | Use the mockup's 10 KPIs, or at least add Noise candidates = `summary.noise_findings` beside Situations. (M) |
| Q4 | Noise | both | "Noise reduced 79%" is rounded on the client; the engine says 78.9%. | Show `summary.situation_reduction.text` as given. (M) |
| Q5 | Noise | both | The findings header and the "Incident evidence, not noise" subtitle say "Recoveries inside CALL…" and "6 self-recovered, 6 within CALL", but the group holds 11 findings: 5 duplicates and 6 recoveries. | Text: "{duplicates_within_call.findings} duplicate finding(s) and {self_recovered.within_call_or_protected} recoveries inside CALL or protected situations". Sub-group by type, as the mockup does. (M) |
| Q6 | Noise | both | No trend chart. | Trend chart from spec 2. Use Omar's `trend` block once merged; until then derive it from `groups[]`. (M) |
| Q7 | Noise | 1440 | The breakdown chart shows "x of y" with no legend. Its rows differ from the table: array-health is in the table but not the chart. | Label the measure; show the same rows in chart and table; use severity-stacked, clickable bars as in the mockup. (S) |
| Q8 | Noise, Gaps | both | Resource IDs in the first table column are upper-cased by CSS ("MB-STOR-01"). IDs are case-sensitive. | Remove `text-transform` on ID cells. (M) |
| Q9 | Gaps | both | No executive summary, no coverage KPI ("5 of 11 components, 45%"), and no heatmap. "Where the gaps are" is plain teal bars. | Spec 1 summary plus spec 3 heatmap from `coverage` (dev2-s3). Keep the bars as a secondary view at most. (M) |
| Q10 | Gaps | both | Missing knowledge (19) is one flat list. | Group by `missing_knowledge_groups` (tool or export → conditions → cards), as in the `alert-gaps.html` prototype. (M) |
| Q11 | Gaps | both | Page-level `missing_knowledge[]` (MK-MONITORED-BY) and `method_note` are not shown. There is no JSON export. | Add the "Missing knowledge sources" panel and a collapsed method note. Add an Export JSON button, which the mockup has. (S) |
| Q12 | Gaps | both | The Confirmed-gap KPI card is filled solid red. Red fill is kept for CRITICAL severity; the class styles are solid / dashed / dotted / hatched borders. | Use a solid red **border** and a 10 % tint, as on the other class cards. (S) |
| Q13 | Gaps | both | Potential-gap card: the impact text repeats its prefix ("potential (from knowledge): Potential (from knowledge): …"). | Show `potential_impact.text` once. The label already says POTENTIAL IMPACT. (S) |
| Q14 | Gaps | both | No trigger-validation chart on telemetry findings (dbhost-mem-01: 7 min observed against 10 min required). | Add the mockup's `trig()` mini chart: readings, threshold line, observed span against required span. (S) |
| Q15 | Noise, Gaps | 1440 | The header uses two rows (logo row, then tabs row), and the tab is still called "Noise and patterns". | One 56 px row as in the mockup, tab named "Noise reduction". (S) |
| Q16 | Gaps | both | The "3 shown" counter appears twice. | Keep one counter, in the list bar. (S) |

## Knowledge Base workspace (`kb-workspace.html`) in the UX-1 shell (SD-11), aligned to kb-contract.md 9c803d9 and kb-business-rules.md v2

One page replaces the separate `knowledge.html` mockup. Since SD-11 it is built inside the UX-1 shell; the earlier top-tab version is in git at 47e33de. All data in the mockup is invented: countries XA and XB, the applications "Payments Hub" (XA and a distinct same-name XB app, R-7) and "Customer Portal". Counts in the page are computed from the mock records; they are not engine output. Names and enums below are the contract's; where the mockup needed a value the contract does not define, it is marked **(mock)**.

### UX-1 shell (what Tala must reproduce)

- **Build.** `build-src/build_ux1.py` writes `kb-workspace.html`. It copies the UX-1 `<style>` block and shell markup **unchanged** from `docs/design/prototype/index.html`, which it only reads. KB styles are a separate layer (`build-src/kb.ux1.css`) that uses **UX-1 tokens only** (no hex colours). Sources: `kb.data.js`, `kb.js`, `ux1-core.js`, `ux1-shell.js`, `kb.ux1.body.html`. The top-tab build (`build2.py kbw`) no longer produces this page.
- **Sidebar** (`aside.side`, 232 px): UX-1 items and order unchanged, plus one item, **Investigate › Knowledge Base**, after Recommendation, with a "New" tag (`tag tag-later`) and `aria-current="page"`. The other items link to the UX-1 prototype screens (`../prototype/index.html#overview` …). The placement is proposed, not approved: deviation **D-1**.
- **Phone bottom nav** (≤ 820 px): the UX-1 six items plus **Knowledge** in 5th position. That makes 7 columns, with labels at 9.5 px: deviation **D-2**.
- **Top bar** (UX-1 `header.topbar`, sticky, 57 px desktop, 52 px phone):
  - crumb "CMON / Knowledge Base";
  - **country scope XA | XB** (the UX-1 segmented control; it replaces the country select that used to be in section A, and switching resets application, site, diff and selection as before);
  - as-of line "as of … UTC · KB-XA-v7 active · KB-XA-v8 draft · synthetic", hidden while the drawer is open on desktop (D-6);
  - theme switch (`html[data-theme]` dark | light);
  - **CMON Assistant**.
- **CMON Assistant** (UX-1 `aside.assist`, 380 px column): **SD-12, D-7 pending clarification. Build no KB Assistant functionality.** The panel shows UX-1's notice ("Answers come only from CMON's own results … future · needs sponsor approval"), and any typed question gets UX-1's fixed reply. Opening the Assistant closes the KB drawer; Escape closes the Assistant, then the drawer.
- **SD-12 scope:** D-1, D-3, D-4, D-6 and D-8 are approved. **Only the desktop (PC) view is a deliverable now**; the phone rules in this section are kept for later, are not reviewed, and D-2 is moot. U-1 is left as UX-1 renders it.
- **Content** sits in UX-1's `main.content`: a `screen-head` with an h1 "Knowledge Base", the lead text and a "Design mockup · not built" tag; then sections A–H in UX-1 `.card`s.
- **Class names.** UX-1 owns `.side` and `.stmt`, so the KB drawer is `#kpanel.kpanel` and KB narrative statements are `.kst`. Assistant answers use UX-1 `.stmt` rows.
- **Breakpoint.** UX-1's 820 px, replacing the old 760 px. The sticky context bar uses `top: var(--tbh)` (57 px / 52 px).
- **Theme.** Every KB colour is a UX-1 token, so light and dark both work. The map background is `--mapbg: color-mix(in srgb, var(--bg) 70%, var(--surface))`.

| KB element | UX-1 token |
|---|---|
| Line: documented and approved / not approved / inferred / missing / conflicting | `--ok` / `--ev-observed` / `--ev-inferred` / `--ev-unknown` / `--sev-major` |
| Evidence badge DOCUMENTED · APPROVED ALIAS · INFERRED · ADMIN-PROVIDED · CONFLICTING · UNKNOWN | `--ok` solid · `--ev-derived` tinted · `--ev-inferred` dotted · `--ev-observed` / `--sev-info` tinted · `--sev-major` double · `--ev-unknown` dashed |
| Draft state (banner, dots, draft column, PROTOTYPE ROLES, absent diff) | `--rec-monitor` (D-4) |
| Shared halo and tag / country-specific border | `--sev-minor` / `--sev-info` (D-4) |
| Upstream / downstream highlight, search hit, selected node | `--ev-observed` / `--accent`, `--sev-minor`, `--text` |
| Blocked reasons, conflicts | `--sev-major`; failures `--sev-critical` |
| Primary actions (Confirm, Save answer, Submit, Approve, Activate, Confirm and process, Save correction) | UX-1 `.btn.primary`; others UX-1 `.btn` / `.btn.ghost` / `.btn.sm` |

### Page order (desktop 1440 and phone 390)

| # | Section | Placement | API (contract §6.1) |
|---|---|---|---|
| A | Context selector: application, environment, site/DC, knowledge version (ACTIVE / draft), knowledge status (fact `status`), acting user. Country is the UX-1 top-bar scope | sticky bar under the UX-1 top bar. On phones it collapses to a one-line summary with a "Change" button; it closes after each change so it never covers content | `GET /versions`, user scope |
| B | Summary counts (12 tiles); each tile jumps to its section, "Unconfirmed" also filters the map | 6 columns desktop, horizontal scroll on phone | `GET /summary` |
| D | **What CMON understands**, with the questions aside (aside drops below the narrative on phone) | first content block after B | `GET /understanding`, `GET /clarifications` |
| C | Map: search, zoom −/+/Fit, pan (drag), wheel zoom, expand/collapse tiers, "Highlight shared", "View as list", line-style filters | full width; on phone the first view shows the left 640 units of the map, pan for the rest | `GET /graph?root=&depth=&types=` |
| E | Documents (accordion) | | `/documents`, `/mapping`, `/runs`, `/runs/{id}/reconciliation` |
| F | Quality and missing information (accordion) | | `GET /summary`, `GET /entities` |
| G | Review and approval (accordion) | | `POST /facts/actions`, `/versions/{id}/submit`, `/approve`, `/reject` |
| H | Change history and versions (accordion) | | `GET /versions/{id}/diff?against=`, `/activate`, `/rollback`, `GET /audit` |
| — | Side panel `#kpanel` (right drawer 410 px under the top bar on desktop, which pushes `.main` left; bottom sheet on phone ≤ 820 px) for a node, a relationship or a statement | | `GET /facts/{id}`, `/facts/{id}/evidence` |

Accordion summaries carry a live count line (for example "6 documents · 1 to confirm · 2 OCR to review · 1 failed").

### Evidence and status vocabulary

- **Evidence badges** (`evidence_class`): colours per the token table above: DOCUMENTED solid, APPROVED ALIAS tinted, INFERRED dotted, ADMIN-PROVIDED tinted, CONFLICTING double border, UNKNOWN dashed. Each is also told apart by its border style, not by colour alone.
- **Fact status chip** (`status`): Pending review (dashed `--ev-observed`), Requires clarification (dashed `--rec-monitor`), Approved (solid `--ok`), Rejected (struck through).
- **Confidence** is shown as HIGH / MEDIUM / LOW plus its basis text ("architecture row 6 and CMDB relationship 120 agree"). Never as a percentage.
- **Provenance** list in the panel: quoted text, then `document_id · sheet/table/row/col/page/section/paragraph · method`. An OCR provenance line adds the badge **OCR · NEEDS REVIEW**.
- **New badges**:
  - `OCR · NEEDS REVIEW` (dotted purple, like INFERRED, because OCR facts stay INFERRED, §7);
  - `DIAGRAM CONNECTIONS · NOT READ` / `NOT READ` (grey hatched; result `DIAGRAM_EDGES_NOT_READ`: labels can be read, arrows never are);
  - `PROTOTYPE ROLES` (dashed amber, next to "Acting as", plus the OP-1 sentence under the context bar).

### Map line styles (each differs by stroke pattern as well as colour; filter checkboxes in the legend)

| Style | Rule (from `evidence_class` + `status`) | Stroke |
|---|---|---|
| Documented and approved | `status` APPROVED and class DOCUMENTED / APPROVED_ALIAS / ADMIN_PROVIDED | solid `--ok` 2 px, arrow |
| Documented, not approved | class DOCUMENTED, status not APPROVED | `--ev-observed` dash `10 5`, arrow |
| Inferred (not a fact) | class INFERRED | `--ev-inferred` dotted `1.5 6`, round caps, "?" marker at mid-point. The panel says it never reaches the analysis until it is confirmed, approved and activated |
| Missing or unresolved | class UNKNOWN (target not in inventory; ghost node in a dashed box) | `--ev-unknown` dash `4 4` (was red in the top-tab version; UX-1 uses amber for UNKNOWN) |
| Conflicting | class CONFLICTING | `--sev-major` double rail (6 px under a 2.2 px `--mapbg` line), "≠" marker |

- Arrows point from the consumer to what it depends on.
- `supports` and `part_of` are drawn in the same direction (child to parent tier).
- `failover_of` has no arrow and is labelled "failover · mode" or "mode ?".
- Collapsed tiers aggregate edges: they take the weakest style and show a count. Clicking one asks the user to expand the tier first.
- Selecting a node highlights upstream (the "used by" set) and downstream (the "depends on" set) and dims the rest.
- A small amber dot marks anything changed in the draft.

### Shared and country-specific components

- A shared CI (`country: null`, `owning_country`, `shared_by` edges) gets:
  - a dashed `--sev-minor` halo;
  - the tag `SHARED · owner XA`;
  - a lock icon when the user's country is not the owner.
- The panel shows "Owned by XA. Read-only in XB: only an XA kb_approver approves its facts." There are no Edit buttons, and the confirm and reject actions are replaced by **Raise a clarification**.
- In the owning country the same panel says "Owned by XA (this country). Serves XA, XB. Consuming countries see it read-only", and the fields are editable.
- In G, facts that touch a foreign-owned CI show a lock and cannot be selected.
- A country-specific component has a solid `--sev-info` border and the tag `XA ONLY`, and the narrative lists it under "Shared and country-specific".

### What CMON understands

- **Content.** It is a list of `Statement {label, text, refs, code}` built by templates over **ACTIVE facts only**. In the draft view a note says the draft appears here after activation.
- **Headings:** What it is · Services · How a request flows (numbered) · Dependencies · Shared and country-specific · Redundancy · Risks to availability · Unknowns.
- **Badges.** Every statement carries its badge. Gaps are stated as UNKNOWN ("Not yet known: whether …").
- **Evidence.** Clicking a statement opens its `refs` (fact and entity chips, which can be clicked through) and their provenance.
- **Questions aside.**
  - Order: shared (QT-2), then conflicts (QC), then the rest (QT-1, QT-3, QT-4, QT-5).
  - Each question shows `q_id`, its `asked_reason`, the question text and the cited documents with locators.
  - Options always include Other (free text) and Unknown.
- **Answers.**
  - Saving an answer creates ADMIN_PROVIDED (or APPROVED_ALIAS for QT-4) facts in the draft with `method: CLARIFICATION`, and switches to the draft view.
  - "Unknown" records the answer and changes no fact.
  - Only a kb_editor scoped to the country can answer.

### Documents (E)

- **Upload.** A multi-file drop zone with the limits stated: 50 files and 100 MB per batch, 20 MB per file.
  - Accepted formats are listed. Binary `.xls`, `.doc` and `.vsd(x)` become FAILED · UNSUPPORTED_FORMAT, and a file over 20 MB is rejected.
  - Upload is disabled for roles other than kb_editor.
- **Document card.** Shows the status chip, using document `status` UPLOADED (dashed amber) / PROCESSING (blue) / EXTRACTED (green) / FAILED (red). It also shows:
  - the suggested class with the rule's reason and confidence; the class can be changed until processing;
  - the field-mapping table (column → contract field, confidence, reason), shown as editable while SUGGESTED and as "confirmed (reused for the same header signature)" once confirmed;
  - "Confirm and process".
- **Reconciliation.**
  - It shows read / accepted / rejected / skipped / unresolved, a stacked bar, and the invariant check "read = accepted + rejected + skipped + unresolved". A red "Does not add up" appears if the invariant fails.
  - Each item has its `reason_code` and reason.
- **Rules shown in the data:**
  - P-6: versions are not extracted, so they are counted as skipped with INVALID_VALUE.
  - OUT_OF_SCOPE_COUNTRY rows.
  - DUPLICATE_ROW.
  - AMBIGUOUS_IDENTITY linked to its question.
  - IMAGE_NOT_READ for the diagram connections.
  - A scanned PDF with OCR · NEEDS REVIEW.
  - A version note: "v2 of this extract: row for stor-p01 is missing".

### Quality (F)

- **Coverage bars:** CIs with an owner (own or "via application", N-4), with a monitoring tool, located in a site; relationships approved; facts with provenance.
- **Missing-information table.** Record, then what is missing as UNKNOWN, why it matters, then "Answer Q-n" or "listed only (N-2)".
- **Conflicts list.** Each document's value is shown, with "No automatic winner (C-2)".

### Review and approval (G)

- **Facts to review.** A table of PENDING_REVIEW and REQUIRES_CLARIFICATION facts.
  - Use a checkbox for bulk work, then "Confirm selected" or "Reject selected…". A rejection needs a reason.
  - REQUIRES_CLARIFICATION facts are resolved through their question.
  - Single-fact actions are in the panel: Confirm / Confirm reading (INFERRED) / Reject… / Retire… / Keep host X / Map to….
- **Two columns, ACTIVE and draft.**
  - The ACTIVE column (green border) is read-only.
  - The draft column (dashed amber) shows the diff counts: added / changed / absent / retired.
  - It names the creator, submitter and approver, and the list of editors in the diff.
- **Version status flow:** DRAFT → Submit → PENDING_REVIEW → Approve, Return to draft… (comment required), or Reject… (reason required) → APPROVED → Activate (in H).
- **Four-eyes.** Approve is disabled for a kb_editor. An approver who edited anything in the diff gets the refusal "Refused (four-eyes): X edited facts in KB-XA-v8".
- **Draft visual state.** The whole page gets an amber inset line and a banner whenever the draft is in view. The ACTIVE banner says which classes reach the analysis.

### History and versions (H)

- **Timeline.** One card per version: number, `status`, note, created_by, approved_by, activated_at and activated_by.
- **Activate and roll back.**
  - DRAFT, PENDING_REVIEW and APPROVED cards show **Activate**. SUPERSEDED cards show **Roll back to this version…**, which asks for a reason and writes an audit entry.
  - When an action is blocked, the button is disabled and **every applicable reason is printed under it**, AP-4 first. Example: "You created KB-XA-v8. Whoever created a version cannot activate it (AP-4). Needs the kb_approver role; you are kb_editor. KB-XA-v8 is DRAFT; it must be approved first."
- **Compare versions.**
  - Pick from and to versions. Diff states: **Added**, **Changed**, **Absent from new version: review** (dashed amber) and **Retired** (grey).
  - Absent rows offer **Keep** (logged, carried forward with the earlier provenance) or **Retire…**. Retire needs a reason and goes through the draft, so it gets four-eyes.
  - Nothing is deleted on absence (V-2).
- **Audit trail.** Append-only, newest first: ts, actor, role, country, action, object, reason. The app adds `before_hash`/`after_hash`, which the mockup does not show.

### Inline editing (node panel)

- Owner team, Located in, Environment and Monitored by have **Edit**. Edit opens an input plus a required reason and saves a protected `correction {fact_id, field, value, by, reason}` to the draft.
- An owner that comes from the application is labelled "via application" (N-4).
- **Add a dependency from here** puts the map in pick-target mode, with a banner and Cancel. The new `depends_on` is ADMIN_PROVIDED in the draft.

### Mapping of mockup values to the contract

- Entity types and subtypes: business_service, application, technical_service, `ci` with `subtype` ∈ load_balancer, vm, middleware, db_instance, host, server, storage; `external_system`.
- Relationships: depends_on, hosted_on, communicates_with {port, protocol, direction}, failover_of {mode}, supports, part_of, shared_by.
- Fact IDs in the mockup are `F-…` placeholders. The app uses the sha256 IDs.
- **(mock)** user names: editor-xa-1/2, approver-xa-1/2, editor-xb-1, approver-xb-1, auditor-1. The app takes the typed prototype names.
- **(mock)** the "unresolved" node type is a display-only ghost for an UNKNOWN relationship target. It is not a contract entity.
- **(mock)** the tier columns on the map are a display grouping by type and subtype.

### Checks I ran on the mockup (Playwright, desktop 1440×900 and iPhone 14 390), UX-1 build of 2026-12-26

See the hand-back for the exact output.
- 0 page errors, 0 external requests, no horizontal overflow (scroll width 1440 / 390).
- UX-1 shell:
  - sidebar order "[Command] Executive overview, Alert intelligence · [Investigate] Situation investigation, Recommendation, Knowledge Base · [Decide] Decision records · [Concepts] Predictive insights";
  - bottom nav (phone only) with Knowledge current;
  - crumb and as-of line;
  - sticky offset equal to the top-bar height (57 / 52 px);
  - light theme switches the page and cards and switches back;
  - Assistant (SD-12): UX-1 notice only, no suggested questions; a typed question gets the fixed reply.
- Scripted flows:
  - statement → evidence;
  - search selects a node (5 up, 8 down);
  - an INFERRED edge shows its warning, then Confirm reading → DOCUMENTED / Approved in the draft;
  - the narrative is unchanged until activation;
  - a reject without a reason is refused;
  - submit; approve is disabled for an editor; approve as approver-xa-1;
  - the AP-4 reason is shown to the creator;
  - activate v8, after which the narrative updates;
  - diff states;
  - XB (via the top-bar scope) editor read-only on shr-mq-01 → raise clarification;
  - XA editor can edit (4 Edit buttons).

### Open points for Adam and Abd

1. Can one person hold both kb_editor and kb_approver? If so, AP-4 needs to be checked in the UI. In the mockup a creator is always an editor.
2. Rollback in the mockup only switches the ACTIVE marker. The app must restore the snapshot of that version. Please confirm what happens to an open draft when a rollback happens.
3. "Keep" on an absent fact: is it a draft change (four-eyes) or only an audit entry? The mockup logs an audit entry only.
4. "Raise a clarification" from a consuming country: the contract says such countries raise clarifications, but §6.1 has no route for raising one. It needs `POST /clarifications`, scoped to the owning country.
