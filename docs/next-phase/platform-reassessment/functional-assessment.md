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

## 7. The five learning and intelligence capabilities, by stage (Owner feedback)

The Owner asked for "what intelligence exists today, what requires additional
data, and what genuinely requires machine learning, an SLM or an LLM". The
roadmap must include five capabilities, labelled LC-1 to LC-5 here.

Stage columns:
- **Today:** IMPLEMENTED at the branch head.
- **More data:** T1 or T2 rules and statistics; needs bank data or history,
  no model.
- **ML / SLM:** T3 traditional ML or T4 SLM. Shadow first, gated, AIR §2.

No capability uses T5 LLM (AIR §1). PB IDs refer to §2; tier IDs and stages
follow AIR §2 and §3 (Adam).

### LC-1 Learning from approved administrator decisions (SR-2)

**Business outcome.** CMON gets measurably better at what it suggests
(leading candidate, correlations, findings) based on what was confirmed
afterwards, without anyone retraining rules by hand.

**User stories**
- *Analyst:* "After the fix, I record the actual cause and whether the call
  was needed, in under a minute."
- *Application owner:* "I validate the root cause recorded for my
  component."
- *Approver (a different person):* "I approve validated feedback before it
  counts."
- *Knowledge owner:* "I review a proposed change, for example a ranking
  weight, with a replay showing what would change, before approving it."

| Stage | What the user sees | Business acceptance | Bank data, and who supplies it |
|---|---|---|---|
| Today | Decisions, overrides, accepted and rejected correlations, and calls are recorded in the ledger. Accuracy figures read NOT_AVAILABLE | — (built) | — |
| More data (T1/T2; L-1, L-2, L-4) | A feedback form on approved records (confirmed incident, root cause, false positive, resolution, call needed); accuracy as "n of m"; proposals with a replay diff | business-view AC-SR2-1 to AC-SR2-7; AC-LI-5, AC-LI-7 | Feedback from analysts, owners and approvers (from the pilot); ITSM outcome references (bank ITSM team) |
| ML (T3; O-7, L-5) | "Calibrated ranking (INFERRED)" next to the rule ranking, shadow first | Precision@1 not lower than the rule rank on replay, and on Lara's planted and unseen sets; model card approved | At least 200 confirmed situations per country (assessment §8) |

**Oversight rule.**
- An administrator decision becomes a learning label only after it is
  **validated by the owner team and approved by a third person** (FB-03).
- Learned output never changes escalation, Rule 1, tiers, review limits or
  approvals.
- A learned change goes live only as an approved, versioned proposal.
- There is no online learning.

### LC-2 Discovering previously undefined relationships (SR-1)

**Business outcome.** The knowledge base improves from evidence. Fewer
incidents are split because a relationship was never documented.

**User stories**
- *Knowledge owner:* "CMON proposes a relationship nobody documented, with
  how often and how quickly the two components fail together, and I accept
  or reject it."
- *Application owner:* "I confirm whether my application really depends on
  that queue."
- *Analyst:* "I see 'possible undocumented relationship (for validation)'
  next to two situations, but they are not merged."

| Stage | What the user sees | Business acceptance | Bank data, and who supplies it |
|---|---|---|---|
| Today | Correlation over documented relationships only; unmapped components flagged (M1) | — (built) | — |
| More data (T2; O-1, PB-15) | A list of discovered-relationship proposals with counts, lag and examples, labelled "Discovered by CMON, not in approved knowledge" | AC-OI-1, AC-OI-2; AC-SR1-3 (no output change until approved) | 12 weeks of alerts per country (operations and monitoring team); architecture documents (application owners) |
| ML (T3; link prediction) | Additional proposals ranked by likelihood, with the features shown | Incremental recall on rule-invisible planted and unseen relationships (BR §10.5), with precision not lower than T2 | As above, plus at least 50 approved or rejected proposals as labels |

**Oversight rule.** A discovered relationship is never used by correlation
until it is approved by three people. It is never inferred from names.

### LC-3 Recurring failure patterns (SR-3)

**Business outcome.** Chronic problems become visible, with their last
confirmed cause, so problem management can remove them.

**User stories**
- *Analyst:* "I see 'third time this month; last two confirmed as storage
  latency' on tonight's incident."
- *Service Excellence:* "I get a monthly list of recurring patterns by
  application."
- *Monitoring team:* "I see patterns that point to a rule that needs
  review."

| Stage | What the user sees | Business acceptance | Bank data, and who supplies it |
|---|---|---|---|
| Today | Duplicates grouped, flapping, recurrence after approval (T8), recurrence watch (PI-1) | — (built) | — |
| More data (T2; O-2, PB-11) | Exact-signature recurrence lines across days; periodic and cross-resource patterns; "confirmed cause in n of m" once feedback exists | AC-SR3-1 to AC-SR3-5; AC-OI-3 | 90 days of alerts (operations); LC-1 feedback for confirmed causes |
| ML (T3; sequence mining, clustering) | Fuzzy patterns ("similar sequences") with their members | Precision at least 0.90 on planted patterns, plus the unseen set; no decision change | At least 90 days of episodes (aligned with Adam's lane c) |

**Oversight rule.** A pattern line is context only. It never changes a
decision, review limit or escalation.

### LC-4 Predictive analytics (SR-4)

**Business outcome.** Teams act before a known weak point fails again.
Success is measured in lead time and accuracy, never claimed as "incidents
prevented".

**User stories**
- *Shift lead:* "I see 'likely to recur within 24 h (forecast, not
  observed)' with the base rate."
- *Monitoring team:* "When a warning that usually comes before an outage
  arrives, I see that history."
- *Service Excellence:* "I see the forecast accuracy before trusting it."

| Stage | What the user sees | Business acceptance | Bank data, and who supplies it |
|---|---|---|---|
| Today | Recurrence watch (PI-1). The recurrence outlook (PI-2) is computed but **hidden** until Lara's gate (SDN-11) | A-16 to A-18; SDN-11 gate | — |
| More data (T2; O-3, O-6) | Volume anomaly lines; early-warning rules learned from observed outcomes (precursors) | AC-OI-4; AC-SR4-1 to AC-SR4-6 | 8–12 weeks of alerts (operations) |
| ML (T3; boosted trees, hazard models; capacity after SDN-7) | Probability bands from models, beside the statistical baseline | Brier score below the baseline on 20 or more seeds, plus the unseen set; never on the executive view without approval | Metric series for capacity (monitoring team, not collected today) |

**Oversight rule.** A forecast is always labelled "Forecast, not observed".
It never changes a recommendation, tier or escalation.

### LC-5 Natural-language interaction (SR-5)

**Business outcome.** Analysts and owners get answers in plain language, with
sources, instead of searching documents at 3 a.m.

**User stories**
- *Analyst:* "I ask 'who owns mb-db-01 and what is the runbook?' and get a
  cited answer."
- *Application owner:* "I ask 'what does CMON know about Mobile Banking?'"
- *Service Excellence:* "I ask for this week's monitoring gaps in plain
  language."

| Stage | What the user sees | Business acceptance | Bank data, and who supplies it |
|---|---|---|---|
| Today | Fixed, rule-based report text; dictionary phrase matching. **No question answering** | — | — |
| More data (T1/T2; PB-16: K1 BM25 retrieval and AS-0) | Answers assembled from existing report statements and KB text, each with a citation | K-4: citations 100%; AS-0 answers match report fields 100%; no network | Knowledge-base text and runbooks (application owners, Service Excellence) |
| SLM (T4; A2 Q&A, drafting; T3 embeddings A1) | Free-form answers drafted by an on-premise SLM, every sentence cited, or "Not found in approved knowledge" | AIR gates: citations 100%, value fidelity 100%, injection suite 100%, refusal at least 95%; A1 must beat K1 | Same corpus. D7 approval for real data. The model is never trained on bank data |

**Oversight rule.**
- Answers inform. They never decide, approve, escalate or change anything.
- No answer without a citation.
- Customer impact is never stated without a named evidence field.

### 7.6 One-page summary for the Owner

| Capability | Today | With more data (rules and statistics) | With ML or SLM | Never automated |
|---|---|---|---|---|
| Learning from approved decisions | Decisions recorded; no feedback yet | Feedback form, accuracy figures, proposed improvements with replay | Calibrated ranking learned from confirmed causes (shadow, then gated) | Changing escalation or approvals; learning from unvalidated feedback; going live without approval |
| Undefined relationships | Documented relationships only | Proposals from repeated co-occurrence, for validation | Ranked proposals from link prediction | Using a relationship nobody approved; guessing from names |
| Recurring failure patterns | Duplicates, flapping, recurrence watch | Patterns across days, with confirmed causes | Fuzzy sequence patterns | Suppressing or hiding an alert because it recurs |
| Predictive analytics | Recurrence watch; outlook hidden until its accuracy gate | Anomaly lines, early-warning rules | Model-based probabilities; capacity forecasts once metrics exist | Acting on a forecast; claiming "incidents prevented" |
| Natural-language interaction | None (fixed report text) | Cited answers from existing statements and KB text | On-premise SLM answers, every sentence cited | Answers that decide, approve or escalate; any external or cloud AI; an LLM (not planned) |

These rules apply at every stage: country separation, no lost evidence,
customer impact UNKNOWN without evidence, four-eyes, Rule 1, and escalation
never delayed.

### 7.7 Alignment with Adam's lanes (`intelligence-roadmap.md` §2)

- **LC-1, outcome-rate line (lane a, stage 2):** keep Adam's minimum of 10
  approved records per pattern, with four business conditions:
  1. the 10 records come from at least 5 different days, so that one alert
     storm cannot make the pattern;
  2. **never** shown for patterns that include a CRITICAL or
     mandatory-escalation alert (as FB-02 and AC-C3);
  3. **neutral wording** showing every outcome count, for example "approved
     outcomes for this pattern: MONITOR 9, CALL 1 (n = 10)". Not "analysts
     downgraded", which reads as advice to downgrade;
  4. the line disappears when the pattern's condition or catalogue version
     changes, until 10 new records exist.

  Lane (a) stage 3's "learned priority score" stays context only. It may
  never order or hide a CRITICAL alert below others.
- **LC-2:** the ML row's label minimum is aligned to Adam's **at least 50
  approved or rejected proposals**. Adam's SLM extraction from free-text
  architecture documents (lane b) is an LC-2 SLM stage, consistent with BA
  §1.4.
- **LC-3:** the ML row's history minimum is aligned to Adam's **90 days**,
  replacing my "6 months". Display still needs gate G, including the unseen
  set.
- **LC-4, mismatch for Adam:** lane (d) shows stage 1 as "None. Rules are
  reactive", but PI-1 (rules) and PI-2 (statistics, hidden, SDN-11) exist
  today. Lane (d) should add a stage 0 row "exists", as the other lanes do.

Abd (Business Analyst)
