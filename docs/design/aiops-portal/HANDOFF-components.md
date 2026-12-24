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
