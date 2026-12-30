# Sprint 2: requirements gap, demo priorities and AI business gap

Abd (Business Analyst), 2026-12-23, revised 2026-12-24 (no history prerequisite; day-one window analysis). Code baseline: team branch `claude/gracious-ride-srn1fm` at 9f13594.
Synthetic data only. The AI method and tier of each capability are not repeated here; they are in
[../sprint-1/capability-classification.md](../sprint-1/capability-classification.md) (CC).
Demo numbers come from Lara's run in [../reviews/qa-vision-demo-result.md](../reviews/qa-vision-demo-result.md) (QA-VD).
Detail for each row is in the documents cited: BA = [business-alignment](../vision-alignment/business-alignment.md),
FA = [functional-assessment](../platform-reassessment/functional-assessment.md), S1 = [acceptance](../sprint-1/acceptance.md).

**Status key:**
- BUILT: in the code at 9f13594 and reproduced by QA or by tests.
- PARTIAL: some of it is built, or it is built on a held branch (Tala's portal) but not on the team branch.
- MISSING: not in the code.

## 1. Vision capabilities against the code

| Area | Capability | Status | Evidence / what is missing |
|---|---|---|---|
| Use case A | Cross-layer correlation and probable root cause | PARTIAL | BUILT: situations, paths, F1–F7 ranking, evidence for and against (`correlation.py`; QA-VD K-3, K-5 PASS). MISSING: flow-based function scope, Next checks (IS-1), past-incident similarity (BA §2 A2, A6, A1) |
| Use case B | Monitoring Intelligence and blind spots | PARTIAL | BUILT at incident time only: M2 provider not monitored, M3 source not reporting (`intelligence.py`; QA-VD K-6). MISSING: estate-wide checks MC-1..MC-15, `assessment_class`, Defined Alerts (BA §2 B1–B6) |
| Use case C | Noise reduction | BUILT (core) | Duplicates, flapping, episodes, cascading roles, recovery pairing (`grouping.py`, `lifecycle.py`; QA-VD K-7 PASS). Without a KB: `progressive.py` noise() and co-occurrence. MISSING: the non-actionable label and multi-day patterns |
| Source | Condition Dictionary | BUILT | `reference.py`, `vocabulary.py` |
| Source | Application Dictionary | PARTIAL | Catalogue holds components, owners and criticality. Purpose and business functions are MISSING. `criticality` and `owner_team` are still mandatory (BA OPT-1/2) |
| Source | Application Architecture | PARTIAL | Dependencies and paths are BUILT. Flows, integrations and redundancy are MISSING |
| Source | Mapping-driven intake and dry run | PARTIAL | `intake.py` (engine and CLI) is BUILT. HTTP routes and screen are only on the held portal branch |
| Source | Edge status DOCUMENTED / INFERRED / MISSING | PARTIAL | `kb.py` kb_view is BUILT. Routes are on the held branch, and it is not shown in the situation report (QA-VD K-9) |
| Source | CMON Dictionary, Defined Alerts, inventory identity, location mapping, EOL | MISSING | Location mapping: the `runs_on`/`hosted_on` mechanism exists, but there is no data (BA §1.1) |
| Demo DM-1 | Understand the application | PARTIAL | Facts cite XA-CAT-1. Purpose and layer view are MISSING (QA-VD K-1) |
| Demo DM-2 | Transaction and dependency path | PARTIAL | Path edges are DOCUMENTED. Flow matching is MISSING (K-2) |
| Demo DM-3 | Correlate across layers | BUILT | 15 alerts, 5 layers, 4 sources, 0 invented edges (K-3) |
| Demo DM-4 | Exclude unrelated alerts | PARTIAL | Separation is BUILT. Exclusion reasons for mapped alerts with no path are MISSING (K-4) |
| Demo DM-5 | Potential root cause | PARTIAL | stor01 leads with 9 points, alternatives have why-not lines. The ordered separating evidence (IS-1) is MISSING (K-5) |
| Demo DM-6 | Monitoring blind spot | PARTIAL | M2 vm01 and hci01 are BUILT. A CONFIRMED GAP finding with five fields is MISSING (K-6) |
| Demo DM-7 | Unnecessary noise | PARTIAL | Counts match the key. The summary line is built in `progressive.py`, not yet QA'd. The non-actionable label is MISSING (K-7) |
| Demo DM-8 | Explain conclusions and actions | PARTIAL | R9.11 headings and labels are BUILT. Next checks are MISSING (K-8) |
| Demo DM-9 | Incomplete knowledge, nothing invented | PARTIAL | M1 and 0 invented edges are BUILT. MISSING/INFERRED statuses exist in `kb.py` but are not in the report (K-9) |
| Portal | Intelligence-first portal, KPI cards, drill-down | PARTIAL | Team branch has the legacy `web/index.html` and `/api/progressive`. The portal and the with/without-KB comparison are on `tala-sprint1-portal` and held for Owner review (CC row "Comparison") |
| Portal | Visual correlation / root-cause flow across layers | MISSING | Only in the design prototype (`docs/design/platform/prototype.html`) |
| Assistant | Integrated assistant (rule-based, cited answers) | MISSING | Design only (CC row "AI Assistant"). No code on any branch at 9f13594 |
| Workflow | Decision record, four-eyes, ledger, follow-up | BUILT | `workflow.py`, `ledger.py`, `followup.py` |

## 2. Top 10 missing items for the CIO/CTO demo (ranked by business value)

| # | Item | One-line acceptance criterion (synthetic VD fixture, XA) |
|---|---|---|
| 1 | Portal with KPI cards on the team branch (merge needs Owner approval) | The first screen shows total 26, problem 20, recovery 6, groups 14+6, situations 4, CALL 1. It says total = problem + recovery, and every value equals `/api/progressive` |
| 2 | Visual cross-layer flow with probable cause | S-MAIN draws 6 components in layer order and 6 DOCUMENTED edges. stor01 is marked "probable cause (INFERRED)", db01 "probable symptom". There are 0 edges not in the catalogue |
| 3 | Rule-based assistant panel | Ten scripted questions (what happened, affected, cause, impact, gaps, actions…) are answered only from `progressive_view` and the KB, with 100% citations. An out-of-scope question gets "not in CMON results". 0 network calls |
| 4 | With/without KB side by side, on screen | Same 26 alerts: groups are identical in both columns (14). Situations, links and cause appear only with the KB. Every no-KB card shows "Knowledge missing" |
| 5 | Next checks (IS-1) | S-MAIN lists, in this order: owner of stor01 with its evidence, the evidence that separates mq01/stmt01, then the open M-items. Same order on every shuffle |
| 6 | Blind-spot findings with `assessment_class` | hci01 is a CONFIRMED GAP with all five fields. fraud01 is MISSING KNOWLEDGE. No finding is left unclassed |
| 7 | Knowledge Base screen (intake dry run, edge status) | The sample mapping dry run shows accepted and rejected rows with reasons and writes only a draft. DOCUMENTED/INFERRED/MISSING counts equal `kb_view` |
| 8 | Exclusion reasons for mapped alerts | Each simultaneous alert outside S-MAIN shows "no dependency path within 2 hops" or "unmapped". 0 unrelated alerts are inside S-MAIN |
| 9 | Application purpose and layer view (DM-1) | Every fact cites source and version. An absent fact reads "Not in supplied knowledge". 0 uncited facts |
| 10 | Non-actionable label | One pattern is labelled "potentially non-actionable". No recommendation or tier changes, and every CRITICAL stays CALL |

## 3. Demo storyline (built, or in progress this sprint)

1. **Overview.** 26 alerts become 4 situations. The one CALL is first, and customer impact reads Unknown unless there is evidence. (Portal is in progress; the counts already come from the engine.)
2. **What happened.** Open S-MAIN: 15 alerts from 5 layers and 4 sources join on documented dependency edges (BUILT).
3. **Probable cause.** stor01 leads with 9 points, marked "INFERRED, not verified". mq01 and stmt01 are alternatives with why-not lines, and 6 supporting and 5 conflicting items are shown (BUILT).
4. **Noise.** 6 duplicates, crmvm01 flapping (3), 4 cascading symptom groups. The CRITICAL alerts still force CALL (BUILT).
5. **The value of knowledge.** The same alerts with no KB: grouping is unchanged, but there are no links or cause, and each card says what knowledge is missing (BUILT engine; the screen is in progress).
6. **Gaps and honesty.** M2 for vm01 and hci01, M1 for the unmapped IP, 0 invented edges. Then the CC slide: everything shown is rule-based; ML and SLM are planned and gated.
7. **Human decision.** Open the decision record, submit, and approve with a different person. The ledger entry is visible (BUILT).

## 4. Gap against the Owner's original AI business requirements

The full design is in FA §7 (LC-1..LC-5) and the SR-1..SR-6 business view. Tiers are in CC.

| Requirement | Exists | Partial | Missing | Data and approval needed | One-line acceptance criterion |
|---|---|---|---|---|---|
| Learning from approved administrator decisions (SR-2, LC-1) | Append-only ledger with approved decisions and overrides. Feedback actions are reserved | Override direction is recorded, but not as structured feedback | Feedback form (MI and alert), outcome rates, approved rule-change proposals, learned weights | Feedback validated by the owner and independently approved. At least 10 records over 5 days per pattern before showing a rate; at least 50 for ML. Never on CRITICAL. Owner approves each rule change | An approved feedback record yields a draft rule proposal citing its record IDs. Nothing changes until a second person approves it |
| Discovering undefined relationships (SR-1, LC-2) | Time co-occurrence without a KB, never linked (`progressive.py`). INFERRED status in `kb.py` | INFERRED proposals only from a supplied file | Co-occurrence strength across whatever history is held; proposal review screen; link prediction | Works on any held history (no fixed period). The evidence count is shown with each proposal. Three-person approval before any proposal becomes DOCUMENTED | A planted undocumented pair appears as INFERRED with its evidence counts and is used by correlation 0 times until approved |
| Recurring failure patterns (SR-3, LC-3) | PI-1 recurrence watch (same day) | — | Multi-day patterns, clustering across different wording | Any held history; more history gives more patterns. Labelled titles for clustering | A pattern planted on 3 different days is reported with all its alert IDs. An unplanted set gives 0 patterns |
| Predictive analytics (SR-4, LC-4) | — | PI-2 outlook built but hidden (SDN-11) | Precursor statistics, scored predictions | Any held history, Lara's accuracy gate, Owner approval to show | Each prediction is logged with time and later scored. It is shown only after precision ≥ the gate on unseen synthetic sets |
| Natural-language interaction (SR-5, LC-5) | — | — | Rule-based assistant (top-10 #3); local SLM | Rule-based version: none beyond this sprint. SLM: SDN-5 synthetic shadow, D7 on-premises hosting, 100% citation and ≥95% refusal gates, Owner approval. No external calls ever | Every answer cites CMON result IDs. Questions outside CMON data are refused |

**Measurable business value: proposed KPIs.** Report every figure as a synthetic test result until the pilot. Targets are for the Owner to set.

| KPI | Definition | Source today | Status | Acceptance criterion |
|---|---|---|---|---|
| Alerts per situation | total alerts ÷ situations, per country | `metrics.py`, `progressive.py` | BUILT (VD: 26 ÷ 4 = 6.5) | Portal value equals the engine value on the VD fixture |
| Noise reduction | Grouping: 1 − problem groups ÷ problem alerts (VD 30 %). Situation: 1 − situations ÷ problem alerts (= `reduction_ratio`, VD 80 %). Both are always labelled | `progressive.noise()` | BUILT | Equals Lara's hand count, per ws1-noise-spec §2 |
| Review actions saved | VK-2 | ledger, `review.py` | BUILT | Matches R16.4 on the XA fixture |
| Time to triage | first alert of a situation → decision record opened | ledger timestamps + alerts | PARTIAL: needs a per-situation computation | Median minutes per country are shown. A synthetic replay with known times gives the exact value |
| False-CALL rate | CALLs whose approved outcome says no administrator action was needed ÷ CALLs | needs the outcome field on the feedback record | MISSING | 0 outcome records shows "insufficient data", never 0% |
| False-grouping rate | VK-4: groups split by analysts ÷ groups | needs split feedback | MISSING | Planted false group detected = 1 |
| Recommendation agreement | VK-5: approved decision equals CMON recommendation | ledger | PARTIAL | Computed only from approved records, per rule |
| KB coverage | alerting resources mapped ÷ alerting resources | `kb.py` MISSING edges | PARTIAL (no screen) | Equals 1 − the M1 count share on the VD fixture |

**History principle (Owner, 2026-12-24).** No fixed history period is a prerequisite for any capability. Held history only enhances learning, patterns and prediction. Retention is a separate governance decision. Where a minimum count is stated (for example 10 records before a rate is shown), it governs confidence display, not whether analysis runs. With no history, those items read "No history held; not used", and nothing else changes. This supersedes the "90 days" wording in FA §7.7 (LC-3).

## 5. Day-one analysis on a configurable window (new requirement)

The KB is loaded, and no history exists outside the window. Worked example: VD fixture, XA, `as_of` fixed.

| # | One-line acceptance criterion |
|---|---|
| S2-1 | The window selector offers last 15 min, 30 min, 1 h, 2 h, 24 h, and a custom from–to range. Every screen shows the active window as from–to with time zone |
| S2-2 | Only alerts with from ≤ timestamp ≤ to are analysed. Every in-window alert ID is in exactly one group, 0 out-of-window IDs appear, and each group holds one country only |
| S2-3 | With KB and zero history, all six outputs below appear. None of them reads "insufficient history" |
| S2-4 | Root-cause inference: a 2 h window covering all VD alerts gives stor01 leading with the same 9 points as the full run, labelled "INFERRED, not a verified cause" |
| S2-5 | Cross-layer correlation: the same window gives S-MAIN with the same 15 alerts across 5 layers |
| S2-6 | Noise reduction: duplicate, flapping and cascading counts and the "n → g → s" line are computed over in-window alerts only |
| S2-7 | Dependency analysis: every path edge shown is DOCUMENTED. 0 invented edges, 0 INFERRED edges used |
| S2-8 | Potential business impact: affected applications and business services from the KB are labelled "potential (from knowledge)". Customer impact stays UNKNOWN unless a named evidence field supports it |
| S2-9 | Recommended actions: S-MAIN is CALL, every CRITICAL stays CALL, and recovery groups are NO ACTION and excluded from counts |
| S2-10 | A recovery in the window whose problem alert is before `from` reads "problem outside window" and is never shown as a confirmed recovery |
| S2-11 | A narrower window that excludes part of the fixture changes only counts and membership. Nothing outside the window is inferred |
| S2-12 | A custom range with from > to is refused with a message. The same window with alerts in any order gives identical output |

**Open questions (for the Owner):** OQ-4 is answered (Owner, 2026-12-24): operational analysis defaults to the last 2 h. Uploaded historical files default to the whole dataset, with an optional date and time filter. OQ-1: KPI targets. OQ-2: is a "false CALL" defined by the administrator's outcome or by the approver's override? OQ-3: may the rule-based assistant ship before any SLM decision?

*Abd (Business Analyst). Show me what the analyst sees at 3 a.m.*
