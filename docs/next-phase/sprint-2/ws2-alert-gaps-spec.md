# WS2 Alert Gap Analysis: business rules, calculations and acceptance (G-1..G-20)

Abd (Business Analyst), 2026-12-24. For Dev-2; tests by Nour.
- Shapes and type names are in contracts §7 (0f6909b).
- Check rules MC-1..MC-15 and the matching ladder ML-1/2/3/A/0 are approved in the MI business reassessment (BR §4, §10.4) and AR §2.2. This file fixes the classes, calculations and outputs, and does not restate those rules.
- Synthetic data only. EOL stays hidden.

## 0. Reuse (already built at 9f13594)

- Incident-time M2 and M3 (`intelligence.py`).
- MISSING edges and unmapped resources (`kb.py`).
- Mapping intake (`intake.py`).
- Title normalisation for ML-3 (`similarity.py`).
- The four-eyes `same_person` check (`workflow.py`).

WS2 reads the core's outputs read-only (AC-MI-1) and adds no workflow entry (MI-G1).

## 1. Classes (Owner, 2026-12-24) and confidence

The **first** class that applies wins, in this order:

| # | Class | When | Confidence |
|---|---|---|---|
| 1 | `MISSING_KNOWLEDGE` | A source the check needs is absent. Examples: no Defined Alerts for a tool in the component's `monitored_by`; component not in the catalogue; no severity standard; no operating window | LOW |
| 2 | `INSUFFICIENT_EVIDENCE` | Knowledge is present, but the window or data is too thin. Examples: below the count minimums; only ML-3 or ML-A matches; silence alone | LOW |
| 3 | `POTENTIAL_GAP` | Knowledge is complete, and the rule holds on observed behaviour or an inference that an owner must judge. Examples: noisy threshold, peer inconsistency, co-firing, a rule that did not fire while another source saw the failure | MEDIUM. LOW when `operational_context` explains it (MI-4-B3) |
| 4 | `CONFIRMED_GAP` | Knowledge is complete (every tool exported, target resolved at ML-1), and the rule holds on **configuration facts alone** | HIGH |

"Confirmed" means confirmed from the supplied data (BA §3). `POTENTIAL_GAP` is new to the contracts §7.1 enum (Adam to add).

**Silence rule (hard).** The absence of an alert never makes a rule ineffective by itself.
- With no other evidence, `RULE_SILENT` is always `INSUFFICIENT_EVIDENCE`. The wording is "not proven to work", never "broken" (MI-6-B1).
- It becomes `POTENTIAL_GAP` only when one of these holds:
  - (a) MC-5: in the window, another source reported a failure of the same target (availability or the same condition), the rule was enabled and not suppressed, and its tool was reporting (heartbeat or alert);
  - (b) the definition states an `expected_interval`, the window is at least 2 × that interval, and there are 0 events while the tool was reporting.
- `RULE_SILENT` is `CONFIRMED_GAP` (HIGH) **only with telemetry** (revised 2026-12-24). All of the following must hold:
  1. Supplied metric readings, from a named and versioned source, show the rule's condition met continuously for at least the rule's `duration_minutes` plus one sample interval. If the sample interval is not stated, they must show it for at least 2 × the duration.
  2. The rule was enabled, not suppressed or scheduled off at that time, and has a static threshold.
  3. The rule's tool was reporting on that resource during the breach: a heartbeat or alert within 2 × its interval.
  4. No alert from that tool matched the rule at any ladder level (including ML-A candidates) from the breach start to breach end + 5 min (evaluation grace).

  If condition 1 is met only at the boundary (exactly the duration), or condition 3 or 4 cannot be shown, the result is `POTENTIAL_GAP`, MEDIUM, and the missing proof goes into `missing_information`. Silence without telemetry stays as above. The wording is "did not alert although its condition was met per <telemetry ref>", never "broken".
- Silence-only rules are **one summary finding per source**, never one per rule. The summary reads "n enabled rules had no alert in this <window>; silence alone does not show a rule is ineffective; not assessed".

## 2. Types: calculation and default parameters

| Type | MC | Rule | Class |
|---|---|---|---|
| `COMPONENT_UNMONITORED` | MC-1 | Catalogued, in-service component with 0 enabled definitions (any tool, resolved per AR §1.3) | CONFIRMED when all tools are exported. Otherwise MISSING_KNOWLEDGE naming the missing tools |
| `COVERAGE_MISSING` | MC-3, MC-1 peer variant | A tool in `monitored_by` has no enabled definition on the component. Peer variant: at least 75 % of same-role components in the same application and country have `check_type` X and this one has none (Adam to confirm 75 %) | MC-3: CONFIRMED. Peer: POTENTIAL |
| `BLIND_SPOT` | MC-2, MC-12 | MC-2: a provider within `max_hops` (2) of a monitored component has 0 enabled definitions. Ordered by hop, then criticality. MC-12: every enabled definition is suppressed for at least 50 % of a stated operating window | CONFIRMED. Without operating windows, MC-12 is UNAVAILABLE |
| `RULE_DUPLICATE` | MC-7 | Structural: same target, `check_type`, metric, operator and threshold, both enabled. Behavioural: different sources, co-firing within 1 min in at least 80 % of at least 5 episodes. A different `check_type` is never a duplicate (MI-5-B2) | Structural: CONFIRMED. Behavioural: POTENTIAL |
| `RULE_CONFLICT` | MC-8, MC-11 | MC-8: same target and metric with contradicting levels, or same role in one LB group or application with different thresholds or severities. Different applications are never compared. MC-11: severity outside an approved `severity_standards` row | Same target: CONFIRMED. Peers: POTENTIAL. MC-11: CONFIRMED, and with no row there is no finding (MI-8-B1) |
| `THRESHOLD_SUSPECT` | MC-6 | Needs at least 5 problem episodes matched in the window, and either more than 20 alerts per day (rate only when the window is at least 1 day) or at least 50 % of episodes recovered within `transient_max` (15 min). Dynamic thresholds are skipped. Kind `review_threshold` only if the related records show 0 CALLs, else `review_definition` citing them (D-3). **No numeric value is ever proposed** (MI-3-B3) | POTENTIAL. Below the minimums: no finding, and the capability is LIMITED |
| `RULE_SILENT` | MC-4, MC-5 | §1 silence rule | INSUFFICIENT or POTENTIAL |
| `ENHANCEMENT` | MC-9, MC-10, MC-13 | MC-9: target unresolved, an orphan. MC-10: an alert matched no definition (ML-0). MC-13: in at least 3 situations a common provider did not alert; the text says "leading candidate", not "root cause" | MC-9 and MC-10: MISSING_KNOWLEDGE. MC-13: POTENTIAL |

- **Definition-only facts are CONFIRMED (Lara's Q-a, 2026-12-24).** A conclusion that needs no telemetry is CONFIRMED HIGH, provided the snapshot covers that tool. Examples:
  - an exact structural duplicate;
  - an impossible threshold that can never fire (`%` above 100 or below 0; an operator that cannot be satisfied for the unit). This is `THRESHOLD_SUSPECT`, kind `review`, text "can never fire as configured". No new value is proposed. With no unit stated, it is INSUFFICIENT.
- **Rule exists but `monitored_by` omits its tool (Lara's Q-b).** This is not a monitoring gap.
  - Raise one `missing_knowledge` entry, LOW, addressed to the knowledge owner: "catalogue monitored_by for <component> omits <tool>, although <definition> targets it".
  - The definition counts as coverage for MC-1 and MC-2.
  - Incident-time M2 keeps reading `monitored_by` unchanged (MI-7-B2), so the M2 text may differ until the catalogue is corrected.
- **One finding per subject:** a component that qualifies for both `COMPONENT_UNMONITORED` and `BLIND_SPOT` gets `BLIND_SPOT` only.
- MC-14 and MC-15 (inventory) go to `missing_knowledge`, not to findings.
- **Matching:** follow the ladder (ML-1 HIGH, ML-2 MEDIUM, ML-3 LOW, ML-A not matched, ML-0 gives MC-10). A finding's confidence is the lowest level it relies on. A finding that needs ML-2 or ML-3 cannot be CONFIRMED.

**Required fields per finding.** Additive to `cmon.finding/1`; Adam to confirm.

| Field | Content |
|---|---|
| Finding and class | `type`, `title`, `assessment_class` |
| Evidence | Definition IDs with the snapshot version, alert, episode and heartbeat refs, catalogue version |
| Confidence | `confidence` |
| Affected application and component | `scope.application_ids` and `resource_ids`. With no catalogue: "UNKNOWN (no catalogue)" |
| Potential impact | `potential_impact`: criticality and business service from the KB, labelled "potential". Customer impact is UNKNOWN unless an evidence field supports it. Noise cost for MC-6 |
| Recommended action | `recommendation` (`add_monitoring`, `review`, `tune`, `consolidate`, `investigate`), with `automatic: false` |
| Missing information | `missing_information[]`, for example "Defined Alerts for apm-agent not supplied" |

**Capabilities block** (same as WS1 N-19). Every analysis is AVAILABLE, LIMITED (with the reason) or UNAVAILABLE (with the data that enables it).
- No Defined Alerts: only `COMPONENT_UNMONITORED` (POTENTIAL, from `monitored_by` and 0 alerts) and incident-time M2. The rest is UNAVAILABLE: "needs Defined Alerts".
- No catalogue: coverage, blind spots and peers are UNAVAILABLE.
- No standards: MC-11 is UNAVAILABLE. No operating windows: MC-12 is UNAVAILABLE.
- A window shorter than 1 day: the rate part of MC-6 is LIMITED.

## 3. Worked example (synthetic, XA, snapshot XA-DA-9, catalogue XA-CAT-9)

The export covers os-agent, db-mon, svc-mon and apm-agent.

**Catalogue:**
- xa-gp-pay01 (TIER1, APP-XA-PAY), `-[authenticates_via]->` xa-gp-auth01 (TIER1, no definition).
- xa-gp-db01, monitored_by [db-mon].
- xa-gp-web01 and web02, one LB group; web02 is monitored_by [os-agent, apm-agent].
- xa-gp-rpt01 and rpt02 (TIER3). rpt02 has no definition and is no one's provider.

**Definitions:**
- D1: svc-mon pay01 http availability, CRITICAL.
- D2 and D3: db-mon db01 availability, CRITICAL, identical.
- D4: os-agent web01 disk > 85, MAJOR. D5: os-agent web02 disk > 95, MINOR.
- D6: os-agent rpt01 cpu > 70, 5 min, static, WARNING.
- D7: db-mon db01 replication lag > 60 s, MAJOR.

**Alerts:**
- D6 matched 45 alerts in 30 episodes; 28 of the 30 recovered within 15 min; 0 CALL records.
- On 2026-12-10 from 10:00 to 10:20, os-agent sent G-01..G-04, "host xa-gp-db01 unreachable", CRITICAL. D2 and D3 did not fire; db-mon heartbeats continued.
- G-05 came from net-mon, a tool that is not exported.
- D1, D4 and D5 each fired at least once: S-01, W-01, W-02.
- D7: 0 alerts.

**A. Uploaded file, whole dataset (2026-12-01 to 2026-12-21, 20 days).** 9 findings:

| Type | Subject | Class / confidence | Key evidence |
|---|---|---|---|
| `BLIND_SPOT` | auth01 | CONFIRMED HIGH | Provider of pay01 at 1 hop; 0 enabled definitions across 4 exported tools. Potential impact: TIER1 APP-XA-PAY |
| `COMPONENT_UNMONITORED` | rpt02 | CONFIRMED HIGH | 0 definitions; 4 tools exported |
| `COVERAGE_MISSING` | web02 / apm-agent | CONFIRMED HIGH | apm-agent is in `monitored_by` and has no rule (MC-3) |
| `RULE_DUPLICATE` | D2 + D3 | CONFIRMED HIGH | Identical target, check, metric and threshold |
| `RULE_CONFLICT` | D4 vs D5 | POTENTIAL MEDIUM | > 85 MAJOR vs > 95 MINOR in one LB group. Missing information: no `operational_context` |
| `THRESHOLD_SUSPECT` | D6 | POTENTIAL MEDIUM | 30 episodes ≥ 5; 28/30 = 93 % ≥ 50 %; 2.25 alerts/day (≤ 20, not the trigger); 0 CALL, so `review_threshold`; no number proposed |
| `RULE_SILENT` | D2, D3 | POTENTIAL MEDIUM | MC-5: G-01..G-04 while db-mon was reporting |
| `RULE_SILENT` (summary) | db-mon: D7 | INSUFFICIENT LOW | "1 enabled rule had no alert in this window; silence alone …" |
| `ENHANCEMENT` | net-mon / G-05 | MISSING_KNOWLEDGE LOW | ML-0. "Defined Alerts for net-mon not supplied" |

Capabilities: MC-11 and MC-12 are UNAVAILABLE ("needs severity standards" and "needs operating windows"). Everything else is AVAILABLE.

**B. Operational default `2h` (as_of 2026-12-21 00:00Z, 0 alerts in window).**
- The five configuration findings (rows 1–5) are unchanged, because they are facts.
- `THRESHOLD_SUSPECT` gives no finding, and MC-6 is LIMITED ("0 episodes in window; minimum 5").
- `RULE_SILENT` MC-5 gives no finding, because G-01..G-04 are outside the window.
- There are three summaries, one per source:
  - db-mon: D2, D3, D7 (3 rules);
  - os-agent: D4, D5, D6 (3 rules);
  - svc-mon: D1 (1 rule).

  Each reads "n rules, 0 alerts in 2 h: not assessed".
- `ENHANCEMENT` for G-05 gives no finding, because G-05 is outside the window.

## 4. Edge cases

| Case | Expected |
|---|---|
| Short window (15m–2h) | Only configuration findings and the §1 summaries appear. 0 `RULE_SILENT` findings above INSUFFICIENT unless MC-5 or `expected_interval` evidence lies inside the window |
| Missing KB (no catalogue) | Scope reads "UNKNOWN (no catalogue)". The coverage, blind-spot and peer types are UNAVAILABLE. Duplicates and conflicts on the same target still run, resolved by hostname or IP |
| Missing Defined Alerts | As in §2 Capabilities. Never a CONFIRMED finding |
| CRITICAL alert | No finding changes alert handling. A CRITICAL alert from an undefined rule (MC-10) stays Rule 1 CALL. MC-11 over-severity cites Rule 1 and changes nothing |
| Recovery without its problem | A recovery alert matched to a rule counts as "the rule fired", so the rule is not silent. It never counts as a problem episode for MC-6 |
| Tool not reporting | No `RULE_SILENT` finding for its rules. One INSUFFICIENT finding: "<tool> not reporting since <last report>" (R1.17 wording) |
| Cross-country | Resolution never crosses countries. An XB definition whose target is only in XA's catalogue is an XB MC-9 orphan. Responses are per country |

## 5. Acceptance criteria

- **G-1** Example §3-A gives exactly the 9 findings, with the stated classes and confidences.
- **G-2** Example §3-B gives exactly the 5 configuration findings plus the 3 source summaries (8 findings). There is no finding from D6 or G-01..G-05.
- **G-3** 100 % of findings carry exactly one of the four classes, applied in §1 precedence order.
- **G-4** CONFIRMED is always HIGH. The other classes are never HIGH.
- **G-5** A `RULE_SILENT` finding is CONFIRMED only when all four §1 telemetry conditions are cited in its evidence. A breach of exactly the duration gives POTENTIAL. 0 silence-only rules are above INSUFFICIENT. No finding text contains "broken" or "ineffective" without MC-5 or telemetry evidence.
- **G-6** Removing apm-agent from the export turns row 3 into MISSING_KNOWLEDGE naming apm-agent (AC-B2).
- **G-7** Every finding has all seven required fields, and `missing_information` is present (possibly empty).
- **G-8** Customer impact is UNKNOWN on every finding unless an evidence field is cited.
- **G-9** `THRESHOLD_SUSPECT` never contains a proposed numeric threshold. With any CALL record, the kind is `review_definition` and the record is cited.
- **G-10** A different `check_type` is never `RULE_DUPLICATE`. Different applications are never compared in `RULE_CONFLICT`.
- **G-11** A finding relying on an ML-2 or ML-3 match is never CONFIRMED, and its confidence is no higher than that match level.
- **G-12** The capabilities block matches §2 for these inputs: no KB, no Defined Alerts, neither, and full.
- **G-13** MC-11 with no standards row gives 0 findings, and MC-12 with no window gives 0 findings.
- **G-14** WS2 adds no alert, group, situation, record, tier or ledger change (byte-identical, MI-G1).
- **G-15** `operational_context`, when present, is quoted in 100 % of findings on that definition (MI-G2).
- **G-16** Shuffled input gives byte-identical output.
- **G-17** No cross-country resolution occurs, and the cross-country case in §4 gives an XB orphan.
- **G-18** Every recommendation has `automatic: false`, and there are no write routes.
- **G-19** Summary counts equal the findings. Breakdowns sum to totals, with `UNMAPPED` included.
- **G-20** CSV equals JSON, with the injection guard applied. EOL fields never appear.

**For Adam:**
- add `POTENTIAL_GAP`, `potential_impact` and `missing_information` to `cmon.finding/1`;
- confirm the 75 % peer share and the 80 % / 5-episode co-firing rule.

*Abd (Business Analyst). Show me what the analyst sees at 3 a.m.*
