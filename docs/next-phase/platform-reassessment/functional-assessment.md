# Functional reassessment: Monitoring Intelligence first

Status: **ASSESSMENT ONLY.** Workflow enhancements are paused. All existing
work is preserved, and nothing is merged, deleted or rebuilt. Synthetic data
only.

**The Owner's direction:** "The primary objective is to build an AI-powered
Monitoring Intelligence Platform, with incident review and approval as
supporting capabilities."

Author: Abd (Business Analyst). Adam covers the technical side and Nour the
UI/UX. This file refers to earlier documents and does not restate them:
- REQ: `requirements.md`
- RA: `ai-capabilities/revised-architecture.md`
- AIR: `ai-capabilities/ai-implementation-roadmap.md`
- AR: `monitoring-intelligence/architecture-reassessment.md`
- BR: `monitoring-intelligence/business-reassessment.md`
- BA: `vision-alignment/business-alignment.md`
- SIC: `vision-alignment/source-intake-checklist.md`
- SMT: `vision-alignment/source-mapping-templates.md`
- BRA: `vision-alignment/branch-assessment.md`

## 1. Functional gap analysis: what is built against the vision

Status key:
- **BUILT:** in the code at the branch head, visible in the preview or
  reports.
- **PARTLY:** some of it is built.
- **NOT BUILT.**

I read the code but did not run it. Lara's verified results are the
authority on what passes.

### 1.1 Primary: Monitoring Intelligence and its foundations

| Capability | Status | Evidence / requirement | Gap against the vision |
|---|---|---|---|
| Data ingestion of actual alerts | PARTLY | JSON alert loader and validation (`models.py`); seeded synthetic generator (`synthetic.py`); web dataset loader (BRA §3) | Only a CMON-shaped JSON input. There is no mapping of bank formats (SMT), no intake report, and no connectors (PR-05) |
| Knowledge base: catalogue, condition dictionaries, sources, policies, review profiles, aliases | PARTLY | Per-country, versioned, hashed, approval-stamped files loaded with refusals (R7.x; `reference.py`) | No management: no import from the Owner's documents (BA §1.4), no browse or search view, no relationship status, no knowledge-gap worklist |
| Defined Alerts analysis | NOT BUILT | Designed: AR M-1; BR §3 | The whole capability |
| Monitoring Intelligence checks and findings | NOT BUILT, except incident-time M2 (unmonitored provider) and M3 (silent source), R9.4 | Designed: AR MC-1 to MC-11; BR MC-12 to MC-15 | Estate-wide findings, `assessment_class`, report, feedback |
| Severity standards and exceptions | NOT BUILT | BR §10.2 | The whole capability |
| Inventory identity, location mapping | NOT BUILT | BR §10.1; SIC §5, §6 | The whole capability |
| Dashboards (management or executive view) | NOT BUILT | TD-1 management view designed (intelligence-roadmap Phase A) | No MI dashboard. The web app is analyst-facing (BRA §3) |

### 1.2 Alert Intelligence (it feeds Monitoring Intelligence and noise reduction)

| Capability | Status | Evidence / requirement |
|---|---|---|
| Duplicate grouping across sources, every alert ID kept | BUILT | `grouping.py`; R1.10; CLAUDE.md hard rules |
| Recovery recognition, episodes, flapping | BUILT | R1.1–R1.8, R1.13–R1.21 |
| Recurrence watch (PI-1); recurrence outlook (PI-2, hidden) | BUILT | sprint-plan 9.10.4; SDN-11 |
| Cross-source correlation into situations (topology and time) | BUILT | R8.1, R8.2, R8.7, R8.8 |
| Probable root-cause ranking, roles, conflicting evidence | BUILT | R8.3–R8.5, R8.9–R8.11 |
| Rule-based briefing with fixed headings and labels, no network | BUILT | R9.1–R9.4, R9.8–R9.12, R3.6, R3.7 |
| Missing information M1–M11 | BUILT | R9.4, R9.10, R9.12 |
| Noise metrics | PARTLY | `metrics.py`. Four items are NOT_AVAILABLE pending feedback |
| Function-scoped correlation (flows), past-incident similarity, "potentially non-actionable" label | NOT BUILT | K-2, O-5, BA §4 |

### 1.3 Supporting: incident review and approval (kept as is, no enhancements)

| Capability | Status | Evidence / requirement |
|---|---|---|
| Open, review, submit, approve or return | BUILT | `workflow.py`; R2.x, R3.x |
| Review tiers A, B, C; class review; SD-10 limits | BUILT | R3.1–R3.4, R13, R16 |
| Four-eyes and independence | BUILT | R2.9 (SD-9) |
| Append-only per-country ledger with refusals | BUILT | R2.2–R2.10 |
| Follow-up review after approval (T1–T8) | BUILT | R12 (`followup.py`) |
| Local web app (synthetic) | BUILT | `src/cmon/web/` |

The Decision Center is the project's sponsor-decision page, not a product
function. It is outside this assessment.

**Summary.** The **Alert Intelligence and incident workflow foundations are
built**. Most of the **Monitoring Intelligence platform the Owner names as
primary is not built**: ingestion of bank formats, knowledge management,
Defined Alerts, the checks, and dashboards. The re-sequencing in §3 follows
from this.

## 2. Prioritised functional backlog (the Owner's order)

Columns:
- **Reuse:** existing capability it builds on.
- **Bank data:** what the bank must supply.
- **Synthetic now:** whether it can start without bank data.

All items are T1 or T2 unless they appear under 2.6.

### 2.1 Data ingestion

| ID | User stories | Value | Acceptance (brief) | Reuse | Bank data | Synthetic now |
|---|---|---|---|---|---|---|
| PB-1 Mapping-based intake with dry-run report | *Knowledge owner:* "I declare how our export columns map to CMON fields, and see refused rows and unmapped values before approving." *Monitoring team:* "I send our tool export as it is." | No reformatting by the bank; problems visible before use | SMT MR-1 to MR-10; MAP-B1 to MAP-B5 | Loader validation and refusal style (`reference.py`) | Format samples (SIC §7) | **Yes** (SMT examples) |
| PB-2 Alert feeds from at least two tools, normalised | *Analyst:* "Alerts from APM and infrastructure tools appear on one UTC timeline with correct severity." | Cross-source analysis on real feed shapes | SMT §4.7 example reproduced exactly; an unknown severity is refused and named; 0 alert IDs lost | `models.py` alert model; groups | One shift export per tool | **Yes** |

### 2.2 Knowledge Base management

| ID | User stories | Value | Acceptance | Reuse | Bank data | Synthetic now |
|---|---|---|---|---|---|---|
| PB-3 Import of the Application Dictionary and Architecture into catalogue proposals with provenance; bulk validation per document version | *Application owner:* "I validate what CMON read from our architecture document instead of writing a service map." *Knowledge owner:* "I approve one document version at a time." | No manual service mapping (Owner) | Every imported fact cites document and section; unmapped interaction types are listed (SMT §4.2); three-person approval kept; BQ-34 | Catalogue schema and loader; R7 approval | Mobile Banking dictionary and architecture samples | **Yes** |
| PB-4 Read-only KB browser: applications, components, dependencies, versions, sources | *Analyst / application owner:* "I can see what CMON knows about Mobile Banking and from which source." | Trust and correction of knowledge | Each fact shows source and version; "Not in supplied knowledge" where absent (DM-1) | Catalogue graph (`reference.py` paths, dependants) | — | **Yes** |
| PB-5 Relationship status and knowledge-gap worklist | *Knowledge owner:* "I see DOCUMENTED, INFERRED (for validation) and MISSING relationships, plus the top unmapped resources and unclassified alert types." | Directs knowledge work by impact | Lists match a hand count; INFERRED never used by rules (BA §1.4); counts per country | M1 and M7 items; metrics | — | **Yes** |

### 2.3 Defined Alerts analysis

| ID | User stories | Value | Acceptance | Reuse | Bank data | Synthetic now |
|---|---|---|---|---|---|---|
| PB-6 Defined Alerts snapshot: load, resolve targets, list orphans | *Monitoring team:* "CMON reads our monitor export and shows which rules point at unknown or retired targets." | First view of monitoring configuration against knowledge | AC-MI-1, AC-MI-5, AC-MI-9; BR §3 | P1 lookup (alias, then hostname, then IP) | Defined Alerts export per tool | **Yes** (BR §3 snapshot) |
| PB-7 Matching ladder: actual alerts to definitions | *Monitoring team:* "I see which rules fire, which never fire, and which alerts match no rule, each with a confidence level." | Basis for silent, noisy and undefined findings | BR MAT-B1 to MAT-B5 | Groups and episodes | Rule ID on alerts if available (optional) | **Yes** |

### 2.4 Monitoring Intelligence

| ID | User stories | Value | Acceptance | Reuse | Bank data | Synthetic now |
|---|---|---|---|---|---|---|
| PB-8 Structural findings report (MC-1 to MC-3, MC-8, MC-9, MC-11, MC-12, MC-14, MC-15) with `assessment_class` | *Monitoring team / application owner:* "I get a list of gaps with evidence, confidence, potential impact, missing information and a recommendation, and I can tell a real gap from missing knowledge." *Service Excellence:* "I see gaps by application criticality." | The Owner's core B outcome | AC-MI-2 to AC-MI-7; BR MI-n-B criteria; BA AC-B1 to AC-B4 | M2 and M3 logic; catalogue graph | Defined Alerts; catalogue; optional inventory identity | **Yes** |
| PB-9 Severity standards and justified exceptions | *Service Excellence:* "I publish standards, and owners request time-limited exceptions." | Consistent severity governance (decision 4) | BR SEV-B1 to SEV-B5 | Approval pattern (R7.2) | Standards from Service Excellence | **Yes** (synthetic standard) |
| PB-10 Structured feedback on findings, plus access-controlled audit trail | *Application owner:* "I mark a finding valid or not valid with a reason." *Approver / auditor:* "I can trace who decided, with authorised access." | Learning data from release 1; accountability | BR FBM-B1 to FBM-B6; AUD-B1 to AUD-B5 | Ledger chain mechanism | — | **Yes**. Identities need authentication (SD-9 pre-pilot) |
| PB-11 Behavioural findings (MC-4 to MC-7, MC-10, MC-13) | *Monitoring team:* "I see silent, ineffective, noisy and redundant rules, and where detection came late." | Removes noise at the source | AC-MI-4, AC-MI-8; BR MI-3 to MI-6, MI-9 | Episodes, situations, ranking | At least 90 days of alert history | **Yes** (planted history) |

### 2.5 Noise reduction

| ID | User stories | Value | Acceptance | Reuse | Bank data | Synthetic now |
|---|---|---|---|---|---|---|
| PB-12 Noise summary and categories | *Service Excellence / analyst:* "Per run I see n alerts → g groups → s situations, with duplicate, repetitive, flapping and cascading counts." | Makes the workload reduction visible | BA AC-C1; labelled "synthetic test result" until the pilot | Grouping, episodes, PI-1, situations, `metrics.py` (**reuse**) | Alert feeds | **Yes** |
| PB-13 Basic noise reduction without a complete catalogue | *Analyst:* "Even before Mobile Banking is fully mapped, duplicates, repeats and flapping are grouped." | Value from day one (Owner direction) | With an empty catalogue: grouping, flapping and recurrence counts equal a hand count; correlation adds nothing and says why (M1) | Grouping and lifecycle already work without the catalogue (BR §1) | Alert feeds only | **Yes** |
| PB-14 "Potentially non-actionable" label, monitoring report first | *Monitoring team:* "I see alert patterns that history shows rarely need action, with evidence, so I can review the rule." | Targets unnecessary workload | BA AC-C2 to AC-C4: no decision changes; 0 CRITICAL labelled | Rule 4, Rule 1R, MC-6 | At least 30 days of history | **Yes** |

### 2.6 AI capabilities (T2 to T4, staged per AIR)

| ID | User stories | Value | Acceptance | Reuse | Bank data | Synthetic now |
|---|---|---|---|---|---|---|
| PB-15 Discovered relationships and anomalies (T2: co-occurrence O-1/AD-2, change-point AD-3) | *Knowledge owner:* "CMON proposes relationships nobody documented, with evidence, for validation." | Knowledge beyond predefined rules | AC-OI-1; BR §10.5 proof steps including unseen scenarios | Situations, PB-5 | 12 weeks of alerts | **Yes** (planted plus unseen) |
| PB-16 Knowledge retrieval and assistant without a model (K1 BM25 plus AS-0) | *Analyst:* "I ask 'who owns this' or 'what is this alert' and get a cited answer." | Faster look-ups | K-4 criteria; citations 100% | Report statements, KB text | KB text | **Yes** |
| PB-17 Similar past incidents (T2 K1) | *Analyst:* "I see similar past situations and what was decided." | Faster diagnosis | AC-OI-5 | Ledger records | History | **Yes** |
| PB-18 Shadow evaluation of T3 models and T4 SLM (Phase B) | *Owner:* "I see whether ML and SLM beat the rules on synthetic and unseen data before any use." | Evidence-based AI adoption | AIR §2 and §6 gates | Harness (`tests/eval/`) | None (synthetic); real data only after D7 | **Yes**, after IC-1 and SDN-5 |

## 3. Re-sequenced release plan (business view)

| Release | Content | Why |
|---|---|---|
| **MI-1: Monitoring Intelligence first** | PB-1, PB-2 (ingestion); PB-3 for Mobile Banking only; PB-4, PB-5 (KB view and gaps); PB-6, PB-7 (Defined Alerts); PB-8, PB-9, PB-10 (structural findings, standards, feedback); PB-12, PB-13 (noise summary, basic noise reduction). Existing Alert Intelligence unchanged | Delivers outcome B and the visible part of C on synthetic data. It needs no history and no AI. It prepares labels for learning |
| **MI-2: history and assistance** | PB-11 (behavioural findings), PB-14 (non-actionable label), PB-16 (retrieval and assistant), PB-17 (similar incidents); MI dashboard for Service Excellence (Nour); remaining applications in PB-3 | Needs 30 to 90 days of history and more KB coverage |
| **MI-3: discovery and AI evaluation** | PB-15 (T2 discovery); PB-18 (T3/T4 shadow on synthetic data); P4 EOL context | AIR Phase B. Real-data AI only in Phases C and D, after gates |

**Incident review and approval:** kept as is. MI-1 to MI-3 need no workflow
change, because findings and feedback stay outside the incident workflow
(AC-MI-2; BR FBM-B6). Only defect fixes already approved continue, for
example the R2.8 W6f clarification (BQ-38). The pilot criteria (BR §11.1)
still apply.

## 4. Comparison checklist for the Owner's original implementation (not yet provided)

BRA §6 confirms that it is **not in this repository**. This checklist makes no
guess about its contents. When the code or a demonstration is available,
check each business function and each fit criterion.

### 4.1 Business functions to look for

| # | Function | What to record |
|---|---|---|
| OF-01 | Data ingestion (FastAPI endpoints, file uploads, connectors) | Input formats and fields. These can become source mappings (SMT) rather than rework |
| OF-02 | Knowledge base (dictionaries, application data, schemas) | Fields and relationships against SIC §1 to §6 |
| OF-03 | Alert analysis (deduplication, grouping, correlation, root cause) | Method, and whether every alert stays traceable |
| OF-04 | Noise reduction (suppression, filtering, scoring) | Whether anything is suppressed or hidden |
| OF-05 | Dashboards (Streamlit) | Screens, KPIs, users. Input to Nour |
| OF-06 | Local Assistant | Which model, where it runs, whether any call leaves the machine |
| OF-07 | Analytics (statistics, ML) | Category: rule-based, statistical, ML or generative AI |
| OF-08 | Synthetic data | Generators and datasets that could support Lara's unseen sets |

### 4.2 How to judge fit (each criterion: FITS / ADAPTABLE / CONFLICTS)

| # | Criterion | How to test, business view |
|---|---|---|
| FIT-1 | Country separation | Feed the same resource ID in XA and XB: they never share a group, finding or answer |
| FIT-2 | No lost evidence | The count of input alert IDs equals the count traceable in the output; no alert is deleted or merged away |
| FIT-3 | Customer impact UNKNOWN unless evidenced | Without an impact field, no output claims customer impact |
| FIT-4 | Four-eyes | An approval by the submitter is refused (if approvals exist) |
| FIT-5 | DLP: no external AI and no network calls in analysis | No cloud API keys, no external model endpoints, no telemetry. The assistant runs fully on premise |
| FIT-6 | Determinism | Shuffled input gives identical results |
| FIT-7 | Escalation never suppressed or delayed | A CRITICAL alert is never filtered, down-ranked or delayed by noise logic |
| FIT-8 | Synthetic data only in code and samples | No real hosts, names or customer data |
| FIT-9 | Explainability | Each conclusion shows its evidence and how it was derived |

Third-party dependencies (FastAPI, Streamlit) are a **security and
dependency review item for Adam**, not a business rejection. A function that
CONFLICTS with FIT-1, FIT-2, FIT-5 or FIT-7 can be reused only after redesign.

## 5. Capability list in the Owner's four categories

Mapping to AIR tiers:
- **Rule-based** = T1.
- **Statistical** = T2.
- **Machine learning** = T3.
- **Generative AI** = T4 SLM. T5 LLM is not planned, and external or cloud
  LLMs never.

| Capability | Category | Status |
|---|---|---|
| Grouping, recovery, flapping, episodes | Rule-based | IMPLEMENTED |
| Correlation L1–L3, ranking F1–F7, briefing, missing information | Rule-based | IMPLEMENTED |
| Incident workflow, tiers, four-eyes, ledger, follow-ups | Rule-based | IMPLEMENTED |
| PI-1 recurrence watch; T8 | Rule-based | IMPLEMENTED |
| PI-2 recurrence outlook (Poisson) | Statistical | IMPLEMENTED, hidden until gate |
| Mapping-based intake; KB import, browser, gap worklist | Rule-based | PROPOSED (PB-1 to PB-5) |
| Defined Alerts load and matching ladder | Rule-based | PROPOSED (PB-6, PB-7) |
| MC-1 to MC-3, MC-8, MC-9, MC-11, MC-12, MC-14, MC-15; standards and exceptions; feedback | Rule-based | PROPOSED (PB-8 to PB-10) |
| MC-4 to MC-7, MC-13; noise summary and labels; peer baseline | Statistical | PROPOSED (PB-11 to PB-14) |
| Discovery O-1/AD-2, AD-3; K1 retrieval; K1 similarity | Statistical | PROPOSED (PB-15 to PB-17) |
| Link prediction, clustering (AD-1), learning-to-rank, C4/C5, embeddings A1, recurrence models | Machine learning | DEFERRED (Phase B shadow, then gates) |
| SLM drafting, Q&A, parsing (A2–A4, AD-4) | Generative AI (SLM) | DEFERRED (Phase B synthetic; D7 for real data) |
| LLM | Generative AI (LLM) | Not planned (AIR §1) |

## 6. New business questions (continuing from BA §6)

| # | Question | Abd's recommendation |
|---|---|---|
| BQ-36 | Who are the first Monitoring Intelligence users, and how many: monitoring team, application owners, Service Excellence? This sets MI-1 screens and feedback roles | Monitoring team plus Service Excellence for one country |
| BQ-37 | Should MI-1 deliver findings as a report and export only, with Nour's screens in MI-2, or with read-only screens from the start? | Read-only screens for findings and the KB in MI-1; no workflow |
| BQ-38 | During the pause, may approved defect fixes and QA on the existing workflow continue (for example R2.8 W6f, the R13.4 class coverage)? | Yes: defects only, no enhancements |
| BQ-39 | Which KPIs should the first MI dashboard show to Service Excellence? | Gaps by assessment class and criticality, accepted-findings share, the noise summary |
| BQ-40 | When can the original implementation be shared? The plan proceeds without it (Owner direction) | Share when available; compare using §4 |
| BQ-41 | Does the pilot country and scope change now that MI is primary (SDN-8)? | Same country; add the monitoring team as a pilot user group |

Abd (Business Analyst)
