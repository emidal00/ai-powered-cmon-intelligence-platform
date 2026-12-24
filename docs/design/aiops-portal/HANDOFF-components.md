# CMON visual system: component handoff for Tala

Source of truth: the CSS at the top of `noise.html` / `alert-gaps.html` (shared `core.css` block) and the
JS helpers that follow it (shared `core.js` block). Every page is self-contained and makes no external requests.
Lara (UI/UX).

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
