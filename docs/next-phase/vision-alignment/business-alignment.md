# CMON Intelligence vision alignment: business view

Status: **ASSESSMENT ONLY.** Synthetic data only. No new mandatory datasets, no
scope expansion, and the approved workflow is unchanged.

Adam designs the architecture and the demonstration scenario in
`architecture-alignment.md`. This file gives the business side and refers to
earlier documents rather than restating them:
- RBI: `ai-capabilities/revised-business-inputs.md`
- RA: `ai-capabilities/revised-architecture.md`
- BR: `monitoring-intelligence/business-reassessment.md`
- AR: `monitoring-intelligence/architecture-reassessment.md`
- REQ: `requirements.md`

Author: Abd (Business Analyst).

**The Owner's restated vision.** CMON Intelligence builds a contextual
understanding of the technology environment. It uses that understanding to:
- analyse actual alerts (A, cross-layer correlation);
- find monitoring weaknesses (B);
- reduce unnecessary workload (C).

## 1. Knowledge sources: the Owner's six against our plan

### 1.1 Mapping

| Owner's source | Where it lands in our plan | Role | Status (code today) |
|---|---|---|---|
| **Application Dictionary** (purpose, business functions, components, details) | Catalogue `applications`, `business_services`, `components` (P1); K-1 (hostname and IP); business-fields §2 (`purpose`, `business_functions`) | **Core** for A (affected applications, owners) | PARTIAL: catalogue exists; purpose and functions proposed |
| **Application Architecture** (design, integrations, dependencies, flows, infrastructure relations) | Catalogue `dependencies` (10 types); K-2 (flows, integrations, redundancy); K-3 (logical graph with provenance) | **Core** for A. Correlation needs components to be mapped (R8.1, R8.7) | PARTIAL: dependencies and paths exist; flows, integrations and redundancy proposed |
| **CMON Dictionary** (CMON terms, DB tables, field definitions, alert structures, thresholds, severity, monitoring logic): new | Not in our plan. Closest: the input alert model (`models.py`), severity mapping per tool, the SR-5 text corpus (K-4). Overlaps the **Condition Dictionary** (alert structures) and **Defined Alerts** (thresholds, severity) | **Optional enrichment:** field and severity mapping of actual alerts, glossary for explanations, corpus for retrieval. **Not a prerequisite** | MISSING |
| **Defined Alerts** | AR M-1 and M-2: an independent P1 source (decided 2026-12-23) | **Core for B only.** Never read by Alert Intelligence (AC-MI-1) | MISSING (proposed) |
| **Infrastructure Assets, Versions and EOL** | Identity part: BR §10.1 (P1, MI first). Lifecycle part: K-7 (P4) | Identity: **optional enrichment** for A and B. EOL: context, P4 | MISSING (proposed) |
| **Infrastructure Location Mapping** (planned: Power machines, HCI clusters, other hosting) | Existing `runs_on` / `hosted_on` edges and `data_centers`. Feeds shared infrastructure detection (`correlation.py:730`) when hosting is modelled as components | **Optional enrichment** for A (shared hosting) and B (hosting with no monitoring) | Mechanism exists; data and hosting roles missing |
| *(ours, not the Owner's)* **Condition Dictionary** (`DICT-*`) | P1, optional for Alert Intelligence (BR §1) | Refinement: grouping precision, F4, review effort | IMPLEMENTED |

Notes:
- Our roadmap has K-1 to K-7 (RA §9), not K-1 to K-10. The other tracks are
  O-1 to O-7, L-1 to L-5 and M-1 to M-6.
- The KB phases P1 to P4 stay as decided. The Owner's six sources fit them as
  listed above.

### 1.2 Items we treat as mandatory that should be optional

| # | Item | Today | Should be | Smallest change |
|---|---|---|---|---|
| OPT-1 | Application `criticality` | Required, TIER1 to TIER3 only (`reference.py:42`, `:585`). A dictionary without criticality fails to load | Optional: `UNKNOWN` allowed | Allow `UNKNOWN`. It already forces tier C at MAJOR or above (ADR-004), so it is the safe direction |
| OPT-2 | Application `owner_team` and `oncall_ref` | Required strings | Optional | Allow null. The SD-5 "owner not verified" texts and R9.3 contact fallbacks already exist |
| OPT-3 | Flows (K-2) | Proposed as P1 content | Optional: only where the architecture documents describe them | Without flows, function scope is "unknown" and correlation uses topology as today (§2, A2) |
| OPT-4 | Classification as a pilot gate | Already revised (BR §11.1) | Not the sole gate | Done |
| OPT-5 | CMON Dictionary, Location Mapping, inventory identity | — | Optional enrichment. No output may fail because they are absent; only missing-information lines change | State it in the K-items' acceptance criteria |

### 1.3 Duplication risks

| # | Fact | Two homes | Recommendation |
|---|---|---|---|
| DUP-1 | Hostname and IP | K-1 puts them on catalogue components; BR §10.1 reads them from the inventory | **One home:** the inventory, when the component has a `cmdb_id`. K-1 fields only for components the inventory lacks. A conflict is a data-quality item (MC-15), never silently resolved (BQ-29) |
| DUP-2 | Thresholds and severity | CMON Dictionary ("thresholds, severity, monitoring logic") and Defined Alerts | Defined Alerts is the home for **configured** values per rule. The CMON Dictionary explains **meaning** (scales, terms). Neither copies the other (BQ-27) |
| DUP-3 | Alert structures and conditions | CMON Dictionary and Condition Dictionary | The Condition Dictionary stays CMON Intelligence's matching vocabulary. CMON Dictionary text may **seed draft conditions** as proposals for approval, never automatically (BQ-27) |
| DUP-4 | Hosting relations | Location Mapping and `runs_on` / `hosted_on` edges | Location Mapping supplies the edges; there is no separate hosting list |
| DUP-5 | Inventory phase | RA K-7 still says "Inventory, EOL, versions, P4" | Align K-7 with decision 3: identity in P1 (BR §10.1), EOL in P4 (for Adam) |

### 1.4 What "no Service Mapping dataset" changes

1. **The catalogue is derived, not hand-authored.** Relationships are
   established from the architecture documents and dictionaries through an
   import that produces **catalogue proposals with provenance**: source
   document, version and section. Owners validate them; they do not author
   them. The three-person approval stays (R7.2). BQ-34 proposes validating in
   bulk per document version.
2. **Every relationship has one of three statuses** (smallest addition, on
   top of RA K-3 provenance):
   - **DOCUMENTED:** taken from a supplied source and approved. The only
     status rules may use.
   - **INFERRED (for validation):** proposed from alert co-occurrence (O-1),
     Defined Alert targets, hosting in the Location Mapping, or shared
     hostnames and IPs. Shown as a suggestion with evidence. **Never used by
     correlation until approved.**
   - **MISSING:** an expected relation is absent. Examples: a component with
     no edges; a Defined Alert or inventory asset not in the catalogue
     (MC-14); an alerting resource that is unmapped (M1).
3. **Function scope comes from documents when they have it**, and otherwise
   is stated as unknown. No dataset is made mandatory to fill the gap.
4. **Never invent:** no link is made from a name similarity, a guess or an
   unapproved inference (DM-9).
5. **Extraction method** depends on the document format (BQ-28):
   - structured tables can be imported deterministically;
   - free text and diagrams need human transcription now, or later an
     on-premise SLM producing proposals (D7). That is FUTURE AI.

## 2. Reassessment against the three outcomes

Coverage key:
- **COVERED:** a requirement exists and the code implements it.
- **PARTLY:** some of it is implemented, or it is proposed.
- **MISSING.**

"Smallest addition" names the least new work. Most of it is already
proposed.

### A. Intelligent cross-layer alert correlation

| # | Required output | Coverage | Where | Smallest addition |
|---|---|---|---|---|
| A1 | Related alerts and incidents | Alerts: COVERED. Past incidents: MISSING | Situations R8.1, R8.2; heading "Related events" R9.11. Past incidents: O-5 (K1 similarity, proposed) | O-5 as planned |
| A2 | Relevant dependency paths, and only the components relevant to the affected function | Paths: COVERED. Function scope: PARTLY | Link path with catalogue version (R8.1, `render_path`). Flows are K-2, proposed. Today any path of at most 2 hops links, whatever the function | K-2 flows where documented. Without flows the report says "function scope unknown; linked by topology" |
| A3 | Potential root causes ranked by evidence | COVERED | R8.3, R8.4, R8.9–R8.11; ties and why-not (9.10.3) | — |
| A4 | Upstream and downstream impact | PARTLY | "Affected applications" (R9.11); "Possible impact path (INFERRED)" (`intelligence.py:721`); customer impact R9.9. Impact states (redundancy) are K-2, proposed | K-2 as planned |
| A5 | Shared infrastructure dependencies | PARTLY | Shared infrastructure statement (`correlation.py:730`) and its tier C reason. Hosting (Power, HCI) appears only if modelled | Location Mapping as optional edges, plus hosting roles (BQ-31) |
| A6 | Recommended investigation steps | PARTLY | Counterfactual (R9.8); suggested contacts (R9.3); C13; M-items. "Evidence that would separate them" (capabilities-next RC, B-21, B-22) and recommended actions and runbooks (business-fields §1, K-5) are proposed | **IS-1 (proposed):** a deterministic "Next checks" list assembled from existing statements only, in a fixed order: (1) the leading candidate's owner and its evidence; (2) the evidence that would separate tied or close candidates; (3) the M-items to resolve. It is a new view of existing facts (AS-0 style), with no new rule |
| A7 | Missing evidence and confidence levels | COVERED | R9.4, R9.10, R9.12 (missing information); R8.4 (confidence wording); tier reasons | — |
| A8 | Relationships established, missing, or inferred for validation | PARTLY | M1 for unmapped (R8.7); K-3 provenance and O-1 proposals are proposed | The relationship status in §1.4 |

Business note on path length: correlation links at most 2 hops (R4.8, R8.1).
A cross-layer chain links through intermediate components only if they also
alert. If a middle layer is silent, the two ends stay separate, with an M2 or
M1 line. This is safe (no invented link) but can split one incident. BQ-33
asks whether a longer path may be allowed along a **documented flow** only.

### B. Monitoring Intelligence and blind-spot detection

| # | Required output | Coverage | Where |
|---|---|---|---|
| B1 | Missing monitoring | PARTLY | At incident time: M2 "provider not monitored" (implemented). Estate-wide: MC-1, MC-2, MC-14 (proposed) |
| B2 | Ineffective configurations | PARTLY | M3 "source not reporting" (implemented, incident time). Rule level: MC-4, MC-5, MC-9 (proposed) |
| B3 | Inappropriate thresholds | MISSING | MC-6 plus BR MI-3 wording; values need M-4 or M-6 (deferred, SDN-7) |
| B4 | Redundant monitoring | MISSING | MC-7 (proposed) |
| B5 | Enhancement opportunities | MISSING | MC-13 (proposed); AD-1 to AD-7 (future) |
| B6 | Confirmed gap vs missing knowledge vs insufficient evidence | MISSING | **Smallest addition:** one required field on every finding, `assessment_class`, defined in §3 |

### C. Intelligent alert noise reduction

The definitions are in §4.

| # | Required output | Coverage | Where |
|---|---|---|---|
| C1 | Duplicates across sources | COVERED | Grouping (CLAUDE.md, R1.10, `grouping.py`); class review R13 |
| C2 | Repetitive | PARTLY | Episodes (R1.6); T8 (R12.28); PI-1 (9.10.4). Multi-day patterns: O-2 (proposed) |
| C3 | Flapping | COVERED | R1.8, R1.20; conflict signal 2 (R3.4) |
| C4 | Cascading | PARTLY | Situations plus the "probable symptom" role (R8.10). Function scope (K-2) and discovered edges (O-1) are proposed |
| C5 | Potentially non-actionable | PARTLY | Rule 4 NO ACTION and Rule 1R (implemented); MC-6 noisy (proposed); false-positive context (L-1, proposed) |
| C6 | Learn from history and validated feedback | PARTLY | L-1 to L-5 and O-7 (proposed; learning deferred) |
| C7 | Preserve evidence and escalation | COVERED | R1.10 (no lost alert IDs); Rule 1; SD-1; SD-10 |
| C8 | Noise reduction visible as a number | PARTLY | metrics.py `total_alerts`, `problem_groups`, `duplicate_problem_alerts`, `calls_per_situation`. **Smallest addition:** one summary line per run, "n problem alerts → g groups → s situations (synthetic test result)", from existing metrics |

## 3. B: confirmed gap, missing knowledge, insufficient evidence

Every Monitoring Intelligence finding carries exactly one `assessment_class`.
When more than one could apply, the **first** in this order wins: missing
knowledge, then insufficient evidence, then confirmed gap. A gap can only be
"confirmed" when knowledge and evidence are both sufficient.

| Class | Business definition | One-line example (synthetic) |
|---|---|---|
| **MISSING KNOWLEDGE** | CMON cannot judge because a knowledge source lacks the subject or a fact the check needs. Examples: component not in the catalogue or inventory; a tool's Defined Alerts not supplied; no operating window; no severity standard. Addressed to the **knowledge owner**, not the monitoring team | Alerts arrive from 192.0.2.150, which no catalogue component or inventory asset holds: "unknown asset, cannot assess its monitoring" |
| **INSUFFICIENT EVIDENCE** | The knowledge is present, but the observed data is too thin to decide. Examples: history shorter than the minimum window (90 days for MC-4); only ambiguous or ML-3 matches; fewer episodes than the rule minimum. Says what more data would decide it | DA-XA-07 has been silent for 20 days, against a 90-day minimum: "cannot assess yet; re-check on 2027-03-01" |
| **CONFIRMED GAP** | The knowledge is complete for the subject (mapped, in service, production, all relevant tools exported), the evidence meets the check's minimums, and the check's rule holds. "Confirmed" means **confirmed from the supplied data**. Owner validation through feedback (BR §10.3) makes it a **validated gap** | HCI cluster `xa-mi-hci-01`, which hosts the Mobile Banking database, is in service in the inventory; all 4 tools are exported; no enabled definition targets it |

**Business criteria**
- AC-B1: 100% of findings carry exactly one `assessment_class`. A CONFIRMED
  GAP never has confidence below HIGH, and the other two classes are never
  HIGH.
- AC-B2: Remove one tool's snapshot from a planted CONFIRMED GAP case. It
  becomes MISSING KNOWLEDGE and names the tool.
- AC-B3: Shorten the history below the minimum. It becomes INSUFFICIENT
  EVIDENCE and states the date it can be re-assessed.
- AC-B4: MISSING KNOWLEDGE findings are routed to the knowledge owner and
  CONFIRMED GAP findings to the monitoring or application owner, so the two
  can be counted separately.

## 4. C: noise categories

| Category | Business definition | What CMON already does | Missing |
|---|---|---|---|
| **Duplicate** | The same condition on the same resource in the same country, from one or more sources, within the grouping window | Grouped into one group; every alert ID kept (R1.10). Cross-source grouping. One review per equivalence class (R13) | — |
| **Repetitive** | The same condition on the same resource recurring as separate episodes beyond the window | Episodes and flap counts (R1.6, R1.8); T8 after approval (R12.28); PI-1 watch | Multi-day and cross-resource patterns (O-2); the BQ-4 display decision |
| **Flapping** | Problem and recovery alternating on one episode within the flap window | Flap count and FLAPPING state (R1.8, R1.20); tier C conflict signal 2 (R3.4) | — |
| **Cascading** | Alerts on dependants that follow a provider problem in the same situation | One situation; dependants shown as "probable symptom" (R8.10) with the path | Function scope (K-2); approved discovered edges (O-1); undocumented cascades stay separate, by design |
| **Potentially non-actionable** | An alert pattern that history shows rarely needs action. Examples: validated recovery within the quiet period; repeated NO ACTION or MONITOR records with no calls; validated false-positive feedback | Rule 4 NO ACTION; Rule 1R (K0–K6) for recovered CRITICAL | The label itself, based on MC-6 counts and approved feedback (L-1); it is shown as INFERRED context |

**Non-actionable never suppresses (hard rule).** A "potentially
non-actionable" label:
- never hides, suppresses, acknowledges or closes an alert;
- never lowers severity, recommendation, tier or review limit;
- never delays escalation.

CRITICAL and mandatory-escalation alerts are **never** labelled (Lara's "0
CRITICAL marked", validation-scenarios §c). The most the label adds is a
context line citing its evidence.

**Business criteria**
- AC-C1: On the demonstration input, the duplicate, repetitive, flapping and
  cascading counts equal Lara's hand count (100%).
- AC-C2: With "potentially non-actionable" labels present, groups,
  situations, recommendations, tiers, review limits and the ledger are
  byte-identical to the run without them.
- AC-C3: 0 CRITICAL or mandatory-escalation alerts carry the label.
- AC-C4: Every label cites its evidence: counts, window, record IDs or the
  feedback reference.

## 5. Acceptance criteria for the Owner's required demonstration

These are written so they hold whatever scenario Adam builds. One Mobile
Banking scenario, synthetic, one country, run end to end. Lara writes the
expected answers before the run (validation-scenarios §c).

| # | Owner's point | Business acceptance criterion (testable) |
|---|---|---|
| DM-1 | Understand the application from the supplied knowledge sources | The demonstration lists the application's purpose, business functions, components by layer (API, microservice, middleware, database, network, storage, hosting), owners and criticality. Every fact cites its source and version. Facts the sources lack read "Not in supplied knowledge". **0 facts without a source** (Lara checks every line) |
| DM-2 | Identify the relevant transaction and dependency path | For the failing function, the path is shown component by component, each edge marked DOCUMENTED. Where no flow is documented, the line reads "function scope unknown; dependency topology used". No INFERRED edge is used in the path |
| DM-3 | Correlate related alerts across technology layers | Alerts from at least 4 layers and at least 3 sources form one situation. Each link shows its path and timing (within the 10-minute window, at most 2 hops). The membership equals Lara's expected set exactly |
| DM-4 | Exclude unrelated alerts occurring at the same time | At least two simultaneous alerts off the path are in separate situations, each with a stated reason ("no dependency path within 2 hops" or "unmapped"). If flows are used, also an alert on a Mobile Banking component that is off the failing function's flow. **0 unrelated alerts in the situation** |
| DM-5 | Identify a potential root cause | Ranked candidates with points and evidence, headed "INFERRED, not a verified cause" (R8.4). The planted fault is rank 1. Any tie or close candidate shows the evidence that would separate it |
| DM-6 | Discover a monitoring blind spot | At least one CONFIRMED GAP on a component of the path, with all five finding fields and the right `assessment_class`. Also one MISSING KNOWLEDGE item, correctly classed (§3) |
| DM-7 | Identify unnecessary alert noise | The line "n problem alerts → g groups → s situations" plus the duplicate, repetitive, flapping and cascading counts equal Lara's hand count. One "potentially non-actionable" pattern is labelled without changing any decision. Any CRITICAL in the scenario is still Rule 1 CALL |
| DM-8 | Explain conclusions and recommended actions | The report uses the R9.11 headings. Every statement carries exactly one label (R3.6). The "Next checks" list (IS-1) and the monitoring recommendations are ordered and cite their reasons. Nothing is applied automatically |
| DM-9 | Handle incomplete knowledge without inventing relationships | The scenario includes an unmapped IP alert, a component missing from the architecture, and an undocumented co-occurring pair. They give M-items or UNKNOWN, a MISSING relationship, and an INFERRED suggestion "for validation". **Every link edge used exists as DOCUMENTED in the supplied sources (0 invented)** |
| DM-G | General | Shuffled input gives the identical result. Synthetic data only. No network call. Every line carries a delivery label (below) |

**Delivery labelling rule.** Every line of the demonstration output carries
exactly one label:
- **IMPLEMENTED:** produced by the code at the branch head, reproduced in
  Lara's own run.
- **NEEDS DEVELOPMENT:** rules or statistics that are specified (REQ, RA, AR,
  BR) and buildable without a trained model. It is shown from a design mock,
  clearly marked.
- **FUTURE AI:** needs a trained model, an SLM, labelled history or D7. It is
  shown as an illustration only.

A line may be labelled IMPLEMENTED only if Lara reproduces it. The summary
counts the lines per label.

## 6. New business questions (continuing from BR §11.3)

| # | Question | Abd's recommendation |
|---|---|---|
| BQ-27 | What exactly is the **CMON Dictionary** (the platform's data model, severity scales, terms)? May it seed draft conditions as proposals, and serve as the glossary and corpus, without becoming a prerequisite? | Yes: optional enrichment; thresholds stay in Defined Alerts |
| BQ-28 | In what format are the architecture documents (tables, diagrams, text)? This decides deterministic import now versus transcription or later SLM extraction | Supply one Mobile Banking document set first, to size the import |
| BQ-29 | One home for hostname and IP: the inventory first, with catalogue fields only as fallback? | Yes (DUP-1) |
| BQ-30 | Allow application `criticality: UNKNOWN` and null `owner_team` / `oncall_ref` when the Application Dictionary lacks them? | Yes. Both are safe directions already handled |
| BQ-31 | Location Mapping: add hosting roles (Power host, HCI cluster, hypervisor) to the catalogue, and when? | Yes, as optional values when the mapping arrives |
| BQ-32 | Which Mobile Banking functions (for example login, fund transfer) have documented flows? Without them, is the topology fallback with "function scope unknown" acceptable? | Accept the fallback; add flows where documents have them |
| BQ-33 | May a link span more than 2 hops along a **documented flow** when middle layers are silent? | Assess with Adam; keep 2 hops elsewhere |
| BQ-34 | May owners validate imported relationships **in bulk per document version**, keeping three-person approval? | Yes |
| BQ-35 | Should "potentially non-actionable" be visible to NOC analysts in the first release, or only in the monitoring report? | Monitoring report first; an analyst context line after validation |

## 7. Addendum: answers to Lara's demonstration testability questions

Lara's questions are in `reviews/qa-vision-demo-plan.md`. These answers amend
§5 where stated. No new rule is added: each answer uses an existing field or
setting, or labels the item NEEDS DEVELOPMENT.

| Q | Answer |
|---|---|
| Q-1 Layers | Use a **fixed mapping** from the existing `role`, then `category`. There is no new field. The mapping is listed below the table. A scenario may later supply an explicit layer, but it is not needed |
| Q-2 Purpose, functions | Accept "Not in supplied knowledge" unless the scenario's knowledge files supply `purpose` and `business_functions` (business-fields §2, proposed). In that case each is cited to that file and version. DM-1 tests "0 facts without a source", not their presence |
| Q-3 Citation granularity | **Per line**, as Lara recommends |
| Q-4 Failing function | **Named in the scenario narrative** (the reported error, for example "Mobile Banking login failures"). It is matched by name to a documented flow if one exists. CMON does not infer the function from alerts, and the demonstration says so |
| Q-5 Close candidate | Use the existing settings, with no new threshold. **Tied** = margin 0. **Close** = any candidate in the **alternative** role (score at least leader − `alternative_margin`, default 2, or with F1; `correlation.py:431`) |
| Q-6 Finding fields, Defined Alerts | **Confirmed:** evidence, confidence, potential business impact, missing information, recommended enhancement. The demonstration **includes a Defined Alerts snapshot** for the Mobile Banking components (source-intake §7 item 5). All of DM-6 is NEEDS DEVELOPMENT, because Monitoring Intelligence is not built |
| Q-7 Noise units | The categories **overlap and are not summed**. The reconciling total is the line "n problem alerts → g groups → s situations". Units are listed below the table |
| Q-8 Two labels | Agreed. Wording for DM-8 and DM-G: "exactly one statement label (R3.6) and exactly one delivery label" |
| Q-9 Inferred suggestion | The criterion accepts **"not linked; MISSING relationship"** with no suggestion. The INFERRED suggestion is shown as **NEEDS DEVELOPMENT** unless Adam's scenario supplies a planted history of at least 20 co-occurrences. DM-9 is amended accordingly |
| Q-10 Unmapped IP vs missing component | Today both give M1, and that part is labelled IMPLEMENTED. The distinguishing output is labelled **NEEDS DEVELOPMENT** (§1.4): <br>- unmapped IP gives MISSING KNOWLEDGE, "unknown asset", routed to the knowledge owner; <br>- a component known in alerts or the inventory but absent from the architecture gives a **MISSING relationship**, "component has no documented dependencies" |
| Q-11 Mocks | Nour owns screen mocks and Adam owns output-data mocks. Every mock line carries NEEDS DEVELOPMENT or FUTURE AI **and** cites a spec ID (REQ, AC, MC, PB or DM). A mock may show only specified behaviour. Expected values are marked "expected" and come from Lara's key, never presented as results |
| Q-12 Identical result | **Byte-identical with a fixed `as_of`**. Any generated timestamp must derive from `as_of` |
| Q-13 2-hop rule | **Confirmed:** the key follows the rules at the pinned commit. If a silent middle layer splits the incident, the demonstration shows the split with its M-item (IMPLEMENTED). A flow-based link is shown only as NEEDS DEVELOPMENT, pending BQ-33 |

**Q-1 layer mapping (role first, then category).**

| Role or category | Layer |
|---|---|
| `api_gateway` | API |
| `microservice`, category `application` | microservice and application |
| `message_queue`, `cache`, category `middleware` | middleware |
| `database`, category `database` | database |
| `network_switch`, `load_balancer`, category `network` | network |
| `storage_array`, category `storage` | storage |
| `os_host`, `batch_host`, category `server` | hosting |

**Q-7 noise units**

| Category | Unit and what is counted |
|---|---|
| Duplicate | Alerts beyond the first in each problem group: the existing `duplicate_problem_alerts` |
| Repetitive | Episodes beyond the first per (resource, condition key) in the run window |
| Flapping | Episodes with a flap count of at least 1, with the total flap count shown |
| Cascading | Problem groups whose component has the role "probable symptom" (R8.10) |
| Potentially non-actionable | Problem groups carrying the label (NEEDS DEVELOPMENT) |

Abd (Business Analyst)
