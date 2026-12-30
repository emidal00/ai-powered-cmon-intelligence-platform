# WS1 Noise Reduction: business rules, calculations and acceptance (N-1..N-19)

Abd (Business Analyst), 2026-12-24. For Omar and Tala; tests by Nour. Shapes and type names are in
contracts §7 (0f6909b); this file defines only the calculations. Synthetic data only.

## 0. Reuse, not rebuild (already built at 9f13594)

| Need | Already built | WS1 adds |
|---|---|---|
| Duplicates, cross-source, episodes, repetitive, flapping | `grouping.py`, `lifecycle.py`, `progressive.noise()` (counts, `line`, `reduction_ratio`) | Findings per type, breakdowns, the window |
| Recovery pairing and confirmation | `classify.py`, `recovery_checks.py` (R1.17 V1–V5, Rule 1R K0–K6) | `SELF_RECOVERED` reads these. It never re-decides them |
| Cascading roles | `correlation.py` (probable symptom, R8.10) | Shown in breakdowns only. Not a noise finding type |
| Non-actionable rule | BA §4 hard rule (never suppresses) | `FALSE_POSITIVE_CANDIDATE` implements it |

Noise never regroups (contracts §7.3). Groups, episodes and situations come only from `analyse()` over the window.

## 1. Window and defaults (Owner-approved 2026-12-24)

- **Operational view default:** `2h`, i.e. [as_of − 2 h, as_of], both ends inclusive (contracts §3.6, S2-1/S2-2).
- **Uploaded historical file default:** the whole dataset, with an optional from–to filter.
- History is optional. Nothing below requires data before `from`.

| Parameter | Default | Source |
|---|---|---|
| Grouping window / similarity | 5 min / 0.6 | `GroupingConfig` |
| Episode gap | 30 min | `LifecycleConfig` |
| Flap: cycles / window | ≥ 3 / 60 min before `as_of` | R1.20 |
| `storm_min_alerts` / `storm_span` | ≥ 20 problem alerts / 5 min, one country | new (Adam to confirm) |
| `fp_transient_max` | 15 min (= quiet-period default) | new |
| `minutes_per_alert_review` | 3, labelled "assumption — replace with the D10 baseline" | contracts §7.4 |
| `cost_per_hour`, `currency` | none. Cost is shown only when supplied | contracts §7.4 |

## 2. Calculations (per country, over in-window alerts only)

Let P = problem alerts, G = problem groups, S = situations, R = recovery alerts.

| Type / KPI | Rule (one finding per scope listed) | Confidence |
|---|---|---|
| `DUPLICATE` | One finding per problem group with ≥ 2 alerts. Value = alerts − 1. Total duplicates D = P − G (= `duplicates_collapsed`) | HIGH |
| `REPETITIVE` | One finding per (resource, condition key) with ≥ 2 episodes. The key is the engine's recurrence key (`progressive._episode_keys`), so it works with no dictionary. An episode with ≥ 2 problem groups gets its own finding only if its key has no key-level finding. Value = episodes or groups | HIGH |
| `FLAPPING` | One finding per episode with `flapping = true` (R1.20). Value = cycles | HIGH |
| `STORM` | Every maximal interval in which a sliding `storm_span` holds ≥ `storm_min_alerts` problem alerts. Overlapping spans merge into one storm. Value = alerts. Evidence: start, end, distinct resources, the 3 resources with the most alerts, situations touched | HIGH |
| `SELF_RECOVERED` | One finding per episode whose last group is a recovery paired by the engine, where no ledger action exists on it. Text is "recovery confirmed" only if R1.17 V1–V5 pass, otherwise "recovery reported, not confirmed". Flapping episodes are excluded (already `FLAPPING`) | HIGH if confirmed, else MEDIUM |
| `FALSE_POSITIVE_CANDIDATE` | Episode with all of: max severity < CRITICAL; not mandatory-escalation; every problem group recovered within `fp_transient_max` of its first alert; no impact evidence field; recommendation MONITOR or NO ACTION. Label "potentially non-actionable" | LOW. MEDIUM with ≥ 3 such episodes on the same key in the window. HIGH only with approved feedback (LC-1) |
| Grouping reduction | 1 − G ÷ P | STATISTICAL |
| Situation reduction | 1 − S ÷ P (= existing `reduction_ratio`) | STATISTICAL |
| Alerts per situation | (P + R) ÷ S | STATISTICAL |
| Savings | `alerts_avoided_review` = P − review actions (R16.4), or P − G when review actions are absent. `minutes_saved` = that × `minutes_per_alert_review`. `cost_saved` = minutes ÷ 60 × `cost_per_hour` | DERIVED, "synthetic test result" |

**Breakdowns** (Tala's aggregator). The dimensions are country, application, component (`resource_id`), source and severity. Each row gives P, G, D, R, flapping episodes, self-recovered episodes and FP candidates.
- A group is attributed to its **lead alert's** source and severity, so G and D sum exactly per dimension.
- Application: a resource in several applications counts in each. That column is marked "overlapping; not additive".
- With no KB, all rows go to `UNMAPPED`.
- Ratios with P = 0 read "n/a", never 0 %.

**Recommendations** are text only, with `automatic: false`.

| Finding | Recommendation | `action_kind` |
|---|---|---|
| `FLAPPING` | "Investigate the flapping check on <resource>" | `investigate` |
| `DUPLICATE` with > 1 source | "Two sources report the same condition: review for consolidation" | `consolidate` |
| `FALSE_POSITIVE_CANDIDATE` | "Review whether this alert needs action" | `review` |
| `STORM` | "Review the storm's leading situations first" | `investigate` |

Rule-level changes (thresholds, rule redundancy) belong to WS2 (`THRESHOLD_SUSPECT`, `RULE_DUPLICATE`). WS1 only cites the alerts as evidence.

**Without and with the KB.** Every WS1 type above runs with no KB. The KB adds only three things: the application breakdown, cascading roles and the impact context. The output reports `knowledge_basis` NONE, PARTIAL or FULL as in `progressive.noise()`. No count of the six types changes when the KB is added.

## 3. Worked example (synthetic, XA, preset 2h, as_of 11:00Z)

| Alert | Time | Resource | Source | Title | Sev |
|---|---|---|---|---|---|
| A1, A3 | 09:00, 09:03 | xa-ex-db01 | db-mon | DB connection pool exhausted | MAJOR |
| A2 | 09:02 | xa-ex-db01 | apm-agent | DB connection pool exhausted | MAJOR |
| A4 | 09:20 | xa-ex-db01 | db-mon | DB connection pool OK (recovery) | — |
| A5, A7, A9 | 10:00, 10:10, 10:20 | xa-ex-web01 | os-agent | Disk /var above 90% | WARNING |
| A6, A8, A10 | 10:05, 10:15, 10:25 | xa-ex-web01 | os-agent | Disk /var OK (recovery) | — |
| A11, A12 | 10:40, 10:41 | xa-ex-pay01 | svc-mon | Payment API unavailable | CRITICAL |
| B1 | 10:30 | xb-ex-db01 | db-mon | DB connection pool exhausted | MAJOR (country XB) |

**Expected for XA.**
- Counts: 12 alerts; P 8, R 4; G 5 ({A1, A2, A3}, {A5}, {A7}, {A9}, {A11, A12}); 4 recovery groups; D 3; episodes 3; S 3, with no link because the episodes are more than 10 min apart.
- `DUPLICATE` ×2: db01 value 2, cross-source; pay01 value 1.
- `FLAPPING` ×1: web01, 3 cycles. `REPETITIVE`: 0. Under BR-V1 (adopted 2ddafa8) a flapping episode is reported only as FLAPPING; the original expectation was REPETITIVE ×1 for web01.
- `SELF_RECOVERED` ×1: db01. It reads "recovery reported, not confirmed" unless V1–V5 pass, because the fixture has no source registry.
- `FALSE_POSITIVE_CANDIDATE`: 0. Under BR-V2 (adopted) a flapping episode is never a candidate; the original expectation was web01 ×1, LOW.
- pay01 is never a candidate: it is CRITICAL, so Rule 1 CALL.
- db01 is not a candidate: the 20 min recovery exceeds `fp_transient_max`.
- `STORM`: 0.
- Ratios: grouping reduction 37.5 %; situation reduction 62.5 %; alerts per situation 4.0.
- Savings: 3 alerts avoided review (P − G) × 3 min = 9 min, assumption echoed. Cost: "not supplied".
- Breakdown by severity, as (P, G, D): MAJOR 3/1/2, WARNING 3/3/0, CRITICAL 2/1/1. The sums 8/5/3 equal the totals.
- Breakdown by source, as (G, D): db-mon 1/1, apm-agent 0/1, os-agent 3/0, svc-mon 1/1.
- B1 appears only in XB's response: 1 alert, 1 group, 0 duplicates.

## 4. Edge cases

| Case | Expected |
|---|---|
| Short window: 15m ending 11:00 | 0 alerts. Every count is 0, ratios read "n/a", and the message is "No alerts in window". No finding |
| 30m ending 11:00 | Only A11 and A12: 1 group, D 1, CALL. The flap rule sees only in-window alerts and adds the line "flap window 60 min exceeds analysis window 30 min; counted within the window" |
| Recovery without its problem: window 09:15–11:00 | A4 reads "problem outside window" (S2-10). It is not `SELF_RECOVERED`, and R counts it as 1 |
| Missing KB | Same six type counts as with the KB. Application breakdown is `UNMAPPED`. Cascading reads UNKNOWN. A "Knowledge missing: catalogue" line appears |
| CRITICAL | Never `FALSE_POSITIVE_CANDIDATE`, never hidden. Grouped duplicates still count in D. Recommendation unchanged (Rule 1) |
| Cross-country input | One response per country. The XA and XB titles never share a group, a storm or a breakdown row. Asking XA for XB data returns a logged 404 |
| Storm that crosses the window edge | Only in-window alerts are counted. The storm text says "may continue before `from`" when the first in-window minute already meets the threshold |

## 5. Acceptance criteria

- **N-1** Example §3 gives exactly the counts, findings and confidences listed, for XA and XB.
- **N-2** The `summary` counts per type equal the number of findings of that type.
- **N-3** D = P − G. Every in-window alert ID appears in exactly one group, and no out-of-window ID appears.
- **N-4** Every breakdown dimension except application sums exactly to P, G and D. Application is marked "not additive".
- **N-5** With no KB, the six type counts equal those with a full KB on the same input.
- **N-6** 0 CRITICAL or mandatory-escalation episodes are `FALSE_POSITIVE_CANDIDATE`.
- **N-7** With WS1 enabled, groups, situations, recommendations, tiers and the ledger are byte-identical to the run without it (AC-C2).
- **N-8** `SELF_RECOVERED` reads "confirmed" only when V1–V5 pass. Otherwise it reads "recovery reported, not confirmed".
- **N-9** A planted 25-alert burst in 4 min gives exactly one `STORM` with value 25. A burst of 19 alerts gives 0.
- **N-10** Ratios with P = 0 read "n/a".
- **N-11** Savings echo all assumptions and carry "synthetic test result". Cost is absent when no rate is supplied.
- **N-12** Every finding has at least one evidence item, and its version, for KB-based evidence.
- **N-13** Every recommendation has `automatic: false`, and there is no write route.
- **N-14** The edge cases in §4 each give the stated result.
- **N-15** Shuffled input gives byte-identical output, including `finding_id` and order.
- **N-16** With no window, the operational UI shows `2h`, and an uploaded file shows the whole dataset. The API with no window keeps today's output (contracts §3.6).
- **N-17** The `finding_key` for web01 `FLAPPING` is identical in the 2h and 24h windows, and the `finding_id` differs.
- **N-18** The CSV export has the same findings, in the same order, as the JSON, with the injection guard applied.
- **N-19** **Capabilities block:** the response lists each analysis as AVAILABLE, LIMITED (with the reason) or UNAVAILABLE (with the data that would enable it).
  - The six types are always AVAILABLE.
  - Cascading and the application breakdown are UNAVAILABLE with no KB ("needs catalogue") and LIMITED with a partial KB.
  - Confirmed self-recovery is LIMITED without a source registry or heartbeats.
  - `FALSE_POSITIVE_CANDIDATE` at HIGH is UNAVAILABLE without approved feedback.
  - Flapping is LIMITED when the window is shorter than 60 min.

**Open, for Adam:**
- `storm_min_alerts` and `storm_span` defaults. These are the only new numeric rules here.
- Is "no window means 2h" applied in the UI only (as N-16 assumes), or in the API as well?

*Abd (Business Analyst). Show me what the analyst sees at 3 a.m.*
