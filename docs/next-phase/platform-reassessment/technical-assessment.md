# CMON platform reassessment: technical assessment (Monitoring Intelligence first)

**Owner of this note:** Adam (Lead AI Architect). Date: 2026-12-23.
Companion notes: Abd's `functional-assessment.md` and Nour's UI/UX proposal,
both in this folder.

**Status: ASSESSMENT ONLY.**
- No merges, deletions, rebuilds, `src/` or `tests/` changes.
- Workflow enhancements are paused, by Owner direction.
- Synthetic data only.

**Owner direction (2026-12-23):** "The primary objective is to build an
AI-powered Monitoring Intelligence Platform, with incident review and approval
as supporting capabilities."

**Baseline:** team branch `claude/gracious-ride-srn1fm` at HEAD 53a4784;
1108 collected tests, as the coordinator reported.

**Earlier notes referred to, not restated:**
- **RA:** `../ai-capabilities/revised-architecture.md` (logical graph §4;
  roadmap §9, with K-7 now split into K-7a and K-7b);
- **MI:** `../monitoring-intelligence/architecture-reassessment.md`
  (Defined Alerts, checks MC-1 to MC-15, matching ladder, feedback log);
- **AIR:** `../ai-capabilities/ai-implementation-roadmap.md` (tiers T1–T5,
  gates, hosting);
- **VA:** `../vision-alignment/architecture-alignment.md` (code traversal
  assessment, flows, BQ-29, BQ-33, demonstration);
- **BRANCH:** `../vision-alignment/branch-assessment.md`;
- **NB:** `../noise-baseline/baseline.md` (Tala's baseline).

---

## 0. Summary

1. **What exists.** A deterministic, standard-library alert-intelligence
   engine: about 12,000 lines of Python in 28 files, plus a 1,292-line web
   page. Its strengths are noise reduction, topology correlation, explainable
   ranking, knowledge-gap reporting and audit.
   - About **one third** of the Python (workflow, review, follow-up,
     acknowledgement and recovery checks: about 3,600 lines, plus most of
     `server.py`) serves incident review and approval. Under an MI-first
     platform that is SUPPORTING work.
2. **What is missing for an MI-first platform.** In the Owner's priority
   order:
   - (a) a source-mapping ingestion layer, plus an alert archive;
   - (b) KB management: intake, proposals, relationship status, browsing;
   - (c) Defined Alerts loading and matching;
   - (d) the Monitoring Intelligence engine (MC-1 to MC-15, findings, feedback);
   - (e) four noise gaps, all needing rule decisions;
   - (f) every AI tier above rules.

   None of these needs a rewrite. Each is a new component beside the
   existing core.
3. **No module is recommended for retirement.** One RETIRE-CANDIDATE is
   noted for the Owner's review: the browser copy of the workflow rules in
   `web/index.html`, which is a maintenance-duplication risk.
4. **The architecture keeps every hard rule:**
   - on-premises only;
   - country segregation at every layer;
   - no external AI;
   - rules decide and models assist (ADR-001);
   - human approval unchanged.

   Monitoring Intelligence becomes the centre. The incident workflow becomes
   one consumer of its outputs.

---

## 1. Inventory of the current implementation

**How to read this table:**
- *Lines* are physical lines at HEAD.
- *Tests* counts the `def test_` functions in the matching test files.
  Pytest parametrisation brings the total to 1108. Line-coverage
  percentages were not measured; I have no run tool.
- *Role* classes:
  - CORE: reuse as is;
  - INTEGRATE: reuse behind a new component;
  - ENHANCE: extend it;
  - SUPPORTING: incident review and approval;
  - RETIRE-CANDIDATE: no action until the Owner reviews.

### 1.1 Alert-intelligence core

| Module | What it does | Lines | Tests | Role under MI-first |
|---|---|---|---|---|
| `models.py` | `Alert` and `Heartbeat` models, validation (ISO country, UTC, attribute keys `:14`), JSON loading (`load_alerts_json` `:227`) | 282 | 18 | **CORE.** The mapping layer (§2a) produces these objects; the model itself is unchanged. |
| `similarity.py` | Title normalisation, Jaccard matching | 198 | 10 | CORE |
| `vocabulary.py` | Synonyms, noise words, phrases, conditions; BASE vocabulary | 261 | 21 | CORE. The CMON Dictionary feeds terminology here (VA §2.1). |
| `classify.py` | PROBLEM, RECOVERY or UNCLASSIFIED; condition match (`:82`–`118`); `same_condition` (`:121`) | 136 | 16 | CORE |
| `grouping.py` | Duplicate grouping, key `(country, resource_id, category)` (`:251`); anchored window; recovery groups; deterministic IDs | 346 | 35 | **CORE.** Noise reduction foundation. Runs with no knowledge base (NB §2). |
| `lifecycle.py` | Episodes, recovery evidence V1–V5, flapping (`:70`–`74`, `:285`–`308`) | 412 | 26 | CORE. A historical flap count is P2-5, which needs a rule decision. |
| `correlation.py` | Situations through catalogue paths (`:233`–`275`); ranking F1–F7 (`:386`–`563`); shared infrastructure (`:730`) | 771 | 36 | **ENHANCE.** Flow scoping and flow links (VA-1, VA-2, VA-13; VA §2.2, §2.5) |
| `labels.py` | OBSERVED, DERIVED, INFERRED, UNKNOWN statements | 117 | 5 | CORE. It also becomes the label carrier for MI findings. |
| `briefing.py` | Rules 1–4 (`:6`–`12`, `:149`); text briefing | 304 | 25 | **CORE.** The escalation guard; CRITICAL is never hidden. |
| `intelligence.py` | Per-country report: partition (`:269`–`306`), affected applications, impact, dependency graph (`:604`), M1–M11 (`:1468`–`1580`), Rule 1R (`:1017`), totals line (`:1704`) | 1,922 | 110 | **INTEGRATE.** It is the analysis entry point for Alert Intelligence. MI consumes its outputs (episodes, M2, M3) rather than editing it. Its size is a refactor risk; leave it as it is. |
| `reference.py` | Versioned, approved, country-partitioned reference data with strict parsing (`:117`–`128`): catalogue (`:352`, `:545`), dictionaries (`:752`), sources (`:926`), policies (`:977`), review profiles (`:1078`), aliases (`:1507`, `:1557`), loader (`:1650`), `empty_reference` (`:1667`) | 1,674 | 49 | **ENHANCE.** The base of the knowledge base. It gains flows, relationship status, the inventory identity view and hostname/IP (K-1, K-2, K-3, K-7a). It stays the only reader of approved knowledge. |
| `metrics.py` | Measurement per country (`compute_metrics` `:102`); synthetic and operational kept separate (ADR-009) | 249 | 7 | **ENHANCE.** Noise KPIs and the MI pilot scorecard (MI §4.2) |
| `ledger.py` | Append-only, SHA-256 hash-chained ledger per country; side logs; reserved feedback actions (`:42`–`54`) | 351 | 60 (3 files) | **INTEGRATE.** It is reused as the audit chain for KB approvals and the MI feedback log (MI §2.5; AIR §7). |
| `synthetic.py` | Seeded generator; planted history (`:202`); noise datasets (P2-1, `generate_noise_dataset`) | 475 | 22 + 13 (noise baseline) | CORE. The test-data source for every new component |

### 1.2 Incident review and approval

| Module | What it does | Lines | Tests | Role |
|---|---|---|---|---|
| `workflow.py` | Incident model, `IncidentStore` (`:424`), four-eyes rules (`:234`–`271`), ledger projection (`:345`), briefing text | 2,189 | 42 + 32 (w10b3, w10d, r12_1, a4, 9_10) | **SUPPORTING.** Kept and frozen while enhancements are paused. |
| `review.py` | Risk-based review tiers A, B and C | 263 | 18 + 22 (w7c) | SUPPORTING |
| `acknowledgement.py` | SD-7 equivalence classes: one review per class | 329 | 26 | SUPPORTING. It also reduces review effort, which is a noise benefit. |
| `followup.py` | Comparator for material new evidence after approval; T8 recurrence | 526 | 46 | SUPPORTING. T8 counts can feed MC-6 later. |
| `recovery_checks.py` | Recovered-CRITICAL checklist K0–K6 (Rule 1R inputs) | 308 | 32 | SUPPORTING. It is a decision guard and stays. |

### 1.3 Demonstration, scenarios and web

| Module | What it does | Lines | Tests | Role |
|---|---|---|---|---|
| `demo.py` | `python -m cmon.demo` | 83 | 2 | CORE. Referenced by CLAUDE.md and NB as the path with no knowledge base. |
| `scenario.py` | Curated morning shift for the web app | 59 | (web) | SUPPORTING (demo data). Superseded once datasets arrive through ingestion. No action. |
| `mobile_scenario.py`, `mobile_demo.py`, `scenarios/mobile_banking/` | Mobile Banking demonstration data and CLI, with variants | 152 + 52 (+ data) | 43 | CORE (test assets). They underpin the harness and Lara's oracle. |
| `web/server.py` | Standard-library HTTP app; localhost by default; **no login**, names typed in (`:6`–`15`); datasets (`:72`–`95`); routes (`:58`–`65`, `:214`, `:255`); external fonts opt-in only (`:67`, `:125`) | 494 | 41 + 3 Playwright files | **INTEGRATE.** It becomes the shell of the platform UI. It needs authentication (§6) and `analyse()` for raw datasets (NB P2-3). |
| `web/index.html` | Single page with Alert groups, Incidents, Approvals and Situations views (`:125`–`168`); a browser copy of the workflow rules for `--export` | 1,292 | (e2e) | **ENHANCE** (Nour's MI-first information architecture). **RETIRE-CANDIDATE: the browser workflow-rule mirror only.** It duplicates `workflow.py`, and `mirror_parity.js` exists only to police that duplication. Owner review first. |

### 1.4 Evaluation and test assets (reuse as is)

- `tests/eval/harness.py`, `ground_truth.json`, `baseline.json`: pair
  precision and recall. This is the gate for every correlation change.
- `tests/test_noise_baseline.py` and `docs/next-phase/noise-baseline/`:
  Tala's knowledge-level baseline and datasets.
- `docs/next-phase/reviews/qa-suite/`: Lara's independent checks.

**Totals** (excluding `__init__` and generated helpers):
- core and knowledge: about 7,500 lines;
- review and approval: about 3,600;
- web: about 1,800;
- demonstration: about 400.

---

## 2. Technical gap analysis, in the Owner's priority order

Effort: S is up to 1 week, M is 2–4 weeks, L is more than 4 weeks, for one
developer on synthetic data with gates included.

### (a) Data ingestion

| | |
|---|---|
| **Exists** | Strict JSON alert loader (`models.py:227`); alias and hostname resolution designed (RA §10 RQ-1) and partly implemented (`reference.py:1557`); synthetic generators; the web app loads four built-in datasets (`server.py:72`–`95`). |
| **Missing** | <br>- A **declarative source mapping** (Abd's templates) from a tool's export to `Alert`: field map, severity map, time zone, country rule, state map;<br>- file intake (CSV or JSON exports) with a **quarantine** report of rejected rows and reasons;<br>- source provenance (file SHA-256, mapping version);<br>- an **alert archive** for history. MI, repetition and statistics all need it, and today nothing persists alerts beyond a run;<br>- knowledge-source intake: the same mapping approach for Application Dictionary spreadsheets, architecture tables and inventory. |
| **Smallest architecture** | A new package `cmon.ingest`:<br>- a mapping spec `cmon.mapping/1`, as data (not code), versioned and approved;<br>- one generic tabular adapter (CSV, JSON lines, JSON array);<br>- output: valid `Alert` objects, plus `quarantine.jsonl`.<br>The archive starts as **append-only JSON lines per country per day**, with a SHA-256 manifest, and has the same ledger-style discipline. A database is introduced only if volume requires one (ADR needed). **No live connectors** until PR-05: file drop first. |
| **Dependencies** | Abd's mapping templates; tool export samples (synthetic replicas); BQ-28 (architecture document format); PR-05; MQ-8 (CI ID) |
| **Effort / risk** | **M** (alerts) + **M** (KB intake). The risks are format variety, time-zone and country derivation errors, and personal data in free-text fields. Mitigation: the quarantine report, a field allow-list, and a DLP review of mappings. |

### (b) Knowledge Base management

| | |
|---|---|
| **Exists** | Versioned, approved, strictly validated reference files per country (`reference.py:545`, `:752`, `:1650`); approval block with three distinct roles (`variants/XA-catalogue-v2.json:5`–`12`); file-and-field error messages; read-only use everywhere; M1, M2, M7, M8 and M9 report gaps at incident time. |
| **Missing** | <br>- Intake of bank documents into **proposals**;<br>- **relationship status** DOCUMENTED / INFERRED / MISSING (VA §2.3);<br>- a proposals store;<br>- version **diff** and change impact;<br>- a **completeness report** (components with no edges, no owner, no dictionary);<br>- flows (K-2);<br>- inventory identity (K-7a);<br>- hostname/IP (K-1, BQ-29);<br>- a **browse UI** (applications, components, graph, provenance);<br>- **edit as proposal**, with approval recorded in the ledger. |
| **Smallest architecture** | **Approved files remain the single source of truth**, as now. A thin "KB service" around them:<br>1. import into proposals (from `cmon.ingest`);<br>2. validate with the existing parsers plus the new completeness checks;<br>3. show a diff against the current version;<br>4. approve (three roles, actions recorded in the ledger; bulk per document version, BQ-34);<br>5. publish a new version file.<br>Browsing is read-only first; editing produces proposals, never direct writes. Graph: the logical graph in memory (RA §4); **no graph database** (KG-1 to KG-4 are the revisit triggers). |
| **Dependencies** | (a) for intake; Owner decisions BQ-29, BQ-31, BQ-34; sample document set (BQ-28) |
| **Effort / risk** | **L.** The risks are drifting into a CMDB build, and approval fatigue. Mitigation: proposals only, bulk validation, and a completeness report instead of mandatory fields. |

### (c) Defined Alerts analysis

| | |
|---|---|
| **Exists** | Nothing in code. Design: MI §1 (schema `cmon.defined_alerts/1`, matching ladder ML-1 to ML-0, never loaded by the core). |
| **Missing** | A loader and validator; target resolution (resource ID, alias, hostname, IP, inventory); a coverage join against catalogue, inventory and alert history; export-completeness flags per tool (OQ-MI-7). |
| **Smallest architecture** | `cmon.mi.definitions`: parse, validate, resolve (with confidence per ladder step), and produce an in-memory coverage table per country. Input arrives through (a) with a tool-specific mapping. |
| **Dependencies** | Tool configuration exports; K-7a inventory; MQ-8; severity standards from Service Excellence (MQ-4) |
| **Effort / risk** | **M.** The risk is that exports are incomplete or lack target IDs. In that case `assessment_class` is MISSING KNOWLEDGE, never a false gap. |

### (d) Monitoring Intelligence

| | |
|---|---|
| **Exists** | Incident-time signals only: M2 (unmonitored or silent provider, `intelligence.py:1491`–`1511`), M3 (source not reporting, `:1512`–`1523`), heartbeats, the source registry. The dependency graph with monitored and heard flags (`intelligence.py:661`–`676`). |
| **Missing** | <br>- The estate-wide engine: checks MC-1 to MC-15 (MI §2.2);<br>- the finding record (`finding_key`, `finding_id`, the five fields, `assessment_class`);<br>- the findings report and UI;<br>- the structured feedback log (MI §2.5);<br>- the pilot scorecard;<br>- AI discovery hooks (AD-1 to AD-8). |
| **Smallest architecture** | `cmon.mi`: an **offline batch per country**. It reads approved knowledge, Defined Alerts, inventory identity and the alert archive, and writes `findings-<country>-<date>.json`. It is deterministic, never changes monitoring configuration, and uses the ledger for feedback. It is phased M-P1 → M-P1b → M-P2 (MI §3). |
| **Dependencies** | (a) archive, (b) knowledge, (c) definitions |
| **Effort / risk** | **L.** The risks are false confidence and noisy findings. Mitigation: `assessment_class` precedence (BA §3) and AC-MI-1 to AC-MI-15. |

### (e) Noise reduction (from NB)

| | |
|---|---|
| **Exists (measured)** | Grouping is exact (pair precision and recall 1.0 on every dataset). Reduction is 2.4–2.6 alerts per group on generator shifts, with **no knowledge base needed** (NB §1, §4). Cross-source duplicates, episodes, flapping, equivalence classes, and the totals line (`intelligence.py:1704`). Cascades appear only with full topology. All safety invariants hold. |
| **Missing** | <br>- P2-3: the web app's raw datasets bypass `analyse()` (`server.py:85`–`86`);<br>- P2-4: joining unmapped same-resource episodes;<br>- P2-5: a historical flap count;<br>- P2-6: the "potentially non-actionable" label;<br>- P2-7: a cross-episode repetition summary;<br>- multi-day patterns (O-2);<br>- visibility of catalogue gaps when a cascade breaks (NB finding 3). |
| **Smallest architecture** | P2-3 is wiring only (S). P2-4 to P2-7 are rule changes (each S once decided), plus statistics over the archive (P2-6, P2-7 and O-2, after (a)). No new component. |
| **Dependencies** | Rule decisions (P2-4 to P2-7: Abd and Adam, Owner approval); the archive for history-based items |
| **Effort / risk** | **S to M.** The risk is that a noise label is mistaken for suppression. Mitigation: BA AC-C2 byte-identity, and never on CRITICAL. |

### (f) AI capabilities

| | |
|---|---|
| **Exists** | No model, by design: ADR-001 (rules decide, models assist) and ADR-007 (local-only, staged AI). The core is deterministic and explainable, which is what any later model is evaluated against. The test harness and planted history already exist. |
| **Missing** | All of T2 to T4: co-occurrence and relationship proposals, baselines and anomaly detection, a pattern miner, learned non-actionable and priority models, local SLM summaries, Q&A and document extraction (AIR §3). Also missing: model hosting, a model registry, and drift monitoring. |
| **Smallest architecture** | An **offline side-car `cmon_ai/`**, the existing design (RA §7, AIR §2). It reads the archive and knowledge, and writes **proposals only** to the proposals store, which rules never read. T2 statistics come first (no hardware). The local SLM comes after D7 hosting and the gates (AIR §6). No external AI ever. |
| **Dependencies** | The archive (a); labelled feedback (d); D7 on-premises hardware; SDN-5 and SDN-9 |
| **Effort / risk** | **L.** The risks are data volume and labels, hosting, and DLP. Mitigation: AIR gates, synthetic shadow first, and sealed unseen scenarios. |

---

## 3. Target platform architecture

```mermaid
flowchart TB
  subgraph SRC[Sources - on premises, per country]
    T[Monitoring tool exports]:::new
    KS[Knowledge documents: App Dictionary, Architecture, CMON Dictionary, Location Mapping]:::new
    DA[Defined Alerts exports]:::new
    INV[Inventory and EOL dataset]:::new
  end
  subgraph ING[Ingestion - cmon.ingest]
    MAP[Source mappings, versioned and approved]:::new
    Q[Quarantine report]:::new
  end
  subgraph KB[Knowledge Base - approved files are the source of truth]
    PROP[Proposals: imported, INFERRED]:::new
    APPR[Validate, diff, 3-role approval]:::new
    REF[reference.py: logical graph, DOCUMENTED only]:::exist
  end
  ARCH[(Alert archive, append-only per country)]:::new
  subgraph AI[Alert Intelligence core - deterministic]
    CORE[models, classify, grouping, lifecycle, correlation, briefing Rules 1-4]:::exist
    REP[intelligence.py report and M-items]:::exist
  end
  subgraph MI[Monitoring Intelligence - centre]
    DEF[Defined Alerts matching]:::new
    CHK[Checks MC-1..MC-15 and findings]:::new
    FB[Structured feedback]:::new
  end
  SIDE[cmon_ai side-car: statistics, ML, local SLM - proposals only]:::new
  LED[(ledger.py: hash-chained audit per country)]:::exist
  subgraph UI[Platform UI - web/server.py shell]
    VMI[MI dashboard and findings]:::new
    VKB[KB browse and approve]:::new
    VNO[Noise and situations]:::exist
    VWF[Incident review and approval - supporting]:::exist
  end
  T --> MAP --> CORE
  MAP --> Q
  MAP --> ARCH
  KS --> MAP --> PROP --> APPR --> REF
  INV --> MAP
  DA --> MAP --> DEF
  REF --> CORE --> REP
  REF --> CHK
  DEF --> CHK
  ARCH --> CHK
  REP --> CHK
  ARCH --> SIDE
  REF --> SIDE
  SIDE --> PROP
  CHK --> VMI
  FB --> LED
  APPR --> LED
  REP --> VNO
  REP --> VWF --> LED
  REF --> VKB
  classDef exist fill:#dfe9d8,stroke:#4a6b3a
  classDef new fill:#f4e3c9,stroke:#8a5a1f
```

**Invariants the architecture preserves:**
- **On-premises.** No component calls an external service. The UI's external
  fonts stay opt-in and off by default (`server.py:125`).
- **Country segregation.** Every store (archive, knowledge, findings, ledger,
  proposals) is partitioned by country. Every engine runs per country
  (ADR-013).
- **No external AI.** The side-car is local. Its outputs are proposals that
  need human approval before any rule reads them (ADR-001, RA §4).
- **Human oversight unchanged.**
  - Rules 1–4, four-eyes approval and the SD-10 limits are untouched.
  - MI recommends and never changes monitoring configuration.
  - Noise labels never suppress anything.
- **Logical graph.** Built in memory from approved files. No graph database
  unless KG-1 to KG-4 trigger.

---

## 4. Capability classification (the Owner's four categories)

**Category mapping:**
- RULE-BASED = T1;
- STATISTICAL = T2;
- MACHINE LEARNING = T3;
- GENERATIVE AI = T4 (local SLM) and T5 (LLM, not planned).

**Status:** IMPLEMENTED (at HEAD), PROPOSED (designed; awaiting build or
decision) or DEFERRED (needs data, hardware or later approval).

| Category | Capability | Status | Reference |
|---|---|---|---|
| **RULE-BASED** | Alert validation, country partition | IMPLEMENTED | `models.py`, `intelligence.py:269` |
| | Duplicate and cross-source grouping; recovery pairing | IMPLEMENTED | `grouping.py` |
| | Classification, condition matching | IMPLEMENTED | `classify.py` |
| | Episodes and flapping (recent window) | IMPLEMENTED | `lifecycle.py` |
| | Topology correlation; ranking F1–F7; roles; why-not | IMPLEMENTED | `correlation.py` |
| | Briefing Rules 1–4 and 1R; recovery checklist K0–K6 | IMPLEMENTED | `briefing.py`, `recovery_checks.py` |
| | Knowledge-gap items M1–M11; customer impact only from evidence | IMPLEMENTED | `intelligence.py` |
| | Review tiers, equivalence classes, follow-up comparator, four-eyes | IMPLEMENTED (supporting) | `review.py`, `acknowledgement.py`, `followup.py`, `workflow.py` |
| | Source mapping and quarantine | PROPOSED | §2a |
| | KB validation, completeness, relationship status | PROPOSED (validation partly implemented) | §2b, VA §2.3 |
| | Flow scoping and flow links (VA-1, VA-2, VA-13) | PROPOSED | VA §2.2, §2.5 |
| | Defined Alerts matching; MC rule checks; `assessment_class` | PROPOSED | MI §1–2 |
| | Next checks (IS-1); historical flap count; unmapped same-resource join | PROPOSED | BA; NB P2-4, P2-5 |
| **STATISTICAL** | Descriptive metrics; harness precision and recall (test-time) | IMPLEMENTED | `metrics.py`, `tests/eval/harness.py` |
| | Recurrence watch PI-1, T8 counts | IMPLEMENTED (counting rules with thresholds) | `intelligence.py:561`, `followup.py` |
| | Co-occurrence relationship proposals (O-1) | PROPOSED | RA §9.2 |
| | Behavioural MC checks (silent definitions, noisy thresholds) | PROPOSED | MI §2.2 |
| | Non-actionable counts; cross-episode repetition; multi-day patterns | PROPOSED | NB P2-6, P2-7; O-2 |
| | Baselines and anomaly scores; lexical retrieval K1 | PROPOSED | AIR §3 |
| **MACHINE LEARNING** | Learned non-actionable and priority models; anomaly models; classifying unmatched alerts | DEFERRED (needs archive and labelled feedback) | AIR §3–5 |
| | AI discovery of monitoring gaps (AD-1 to AD-8, ML part) | DEFERRED | MI §2.3 |
| **GENERATIVE AI** | Local SLM: summaries, Q&A over CMON results, extraction of relationships from architecture text into proposals | PROPOSED for synthetic shadow (after SDN-5); DEFERRED on real data (after D7 and SDN-9) | AIR §2, §6 |
| | LLM | DEFERRED, **not planned**; only under AIR §1 conditions, on-premises | AIR §1 |
| | External or cloud AI | **Excluded** (bank DLP) | CLAUDE.md, ADR-007 |

For each capability, which column it falls in (exists today, needs data
only, or genuinely needs ML, SLM or LLM), and the roadmap lanes for the five
capabilities the Owner named, see
[intelligence-roadmap.md](intelligence-roadmap.md).

---

## 5. Comparison framework for the original VS Code and Copilot implementation

**Status: not yet provided.** BRANCH confirmed it is not in this repository.
Nothing here guesses its contents.

### 5.1 Intake procedure (read-only)

1. Receive a copy, never a merge.
2. Place it in its own empty directory outside the repository.
3. Record its file tree and SHA-256 manifest.
4. **Scan before reading:**
   - secrets and keys;
   - real customer, employee or infrastructure data, which must not enter the
     repository (CLAUDE.md);
   - outbound network calls and external AI SDKs.
5. Run its own tests, if any, offline, in an isolated environment with no
   network.
6. Fill in §5.2 within a timebox of 2 days for the first pass.

### 5.2 Checklist

| Area | Questions | Evidence collected |
|---|---|---|
| Architecture | Layers? FastAPI routes? Streamlit pages? Where do state and logic live? Is it country-partitioned? | Module map, dependency graph |
| Data model | Alert fields, types, validation, time zones, country codes; KB entities | Schemas compared with `models.py` and `reference.py` |
| Ingestion | Sources, formats, field mappings, error handling, any real connectors | Parsers and mappings; value for `cmon.ingest` |
| Knowledge Base | Entities, relationships, provenance, versioning, approval | Compared with §2b |
| Analytics | Grouping and noise logic, correlation, statistics; determinism (shuffle test), evidence preservation | Run Tala's datasets through it where feasible |
| AI | Models and libraries used; where inference runs; prompts; data sent anywhere | Any external call is a blocker for reuse |
| UI | Screens, flows, mobile fit, accessibility | Screenshots for Nour |
| Security and DLP | Authentication, secrets, logging of personal data, outbound traffic, dependency licences and CVEs | Scan results |
| Tests | Count, coverage, what they assert | Test run output |
| Code quality | Structure, typing, duplication, dependencies pinned and available offline | Review notes |

### 5.3 Decision rules, applied per component

| Decision | Rule |
|---|---|
| **REUSE AS IS** | It meets every hard rule (determinism, country separation, no lost evidence, no network, synthetic data), it has tests or is easy to test, and it adds no dependency outside the standard library. Otherwise an ADR is needed for the dependency. |
| **INTEGRATE** | The logic is valuable but the structure differs. Wrap or port it behind a team interface, for example a parser becoming a `cmon.ingest` adapter, or a chart becoming a UI view, and add tests against existing datasets. |
| **ENHANCE (ideas only)** | A capability we lack or do worse. Implement it in the team module, crediting the original, and keep one implementation per capability. |
| **REFERENCE ONLY** | It conflicts with a hard rule: external AI calls, a network dependency, real data, non-determinism, or no country separation. |
| **Framework question** | FastAPI or Streamlit adoption is a platform decision, not a component decision. It needs an ADR covering offline wheel availability in the bank, the security review, and the trade-off against the current standard-library server. |

**Duplication rule.** One capability has one implementation. When both
exist, the one that passes the harness and the safety invariants is kept;
the other becomes a reference.

---

## 6. Open technical questions

1. **Runtime constraints.** What Python version and packages are permitted
   in the bank's environment, and is there an offline package mirror? This
   decides FastAPI, Streamlit or a database.
2. **Alert volume.** Alerts per day per country, and the retention period?
   This sizes the archive: JSON lines versus SQLite versus a bank database.
3. **Authentication.** What single sign-on or directory is available for the
   web app? Today names are typed in (`server.py:6`–`15`), which is not
   acceptable beyond synthetic pilots.
4. **Export samples.** Synthetic replicas of the real tool-export and
   Defined Alerts formats, so we can design `cmon.mapping/1` (BQ-28,
   OQ-MI-7)?
5. **Hosting for the local SLM (D7).** Hardware, and its timing.
6. **Where the earlier Copilot code lives,** and when a copy can be provided
   for §5.

*Adam (Lead AI Architect), 2026-12-23. Assessment only; nothing merged,
deleted or rebuilt. If it isn't in an ADR, it wasn't decided.*
