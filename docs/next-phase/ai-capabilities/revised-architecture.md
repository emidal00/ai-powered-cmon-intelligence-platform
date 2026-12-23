# CMON AI architecture: revised assessment, architecture and roadmap

**Owner of the file:** Adam (Lead AI Architect).
**Joint review with:** Abd (Business Analyst).

**Status: ASSESSMENT ONLY. No code, no model, no infrastructure.** This
returns to the Owner for review before any development.

**Driver:** the Owner's review of SR-1 to SR-6, recorded in
`sponsor-decisions.md` History (2026-12-22, commit 1585dd4).

This document **revises** the earlier documents and does not restate them:
- [assessment.md](assessment.md) (SR-1 to SR-6, technical);
- [business-view.md](business-view.md) (Abd);
- [../kb-domains/](../kb-domains/) (architecture-gaps, business-fields,
  code-reuse, validation-scenarios, architecture-addendum);
- [../intelligence-roadmap.md](../intelligence-roadmap.md).

Where those documents still hold, this one points to them.

**Split of the work** (Zain's brief):
- **Abd leads:** what exists (business view), what progresses without
  outcomes, minimum data, and the acceptance criteria. He wrote these in
  [revised-business-inputs.md](revised-business-inputs.md) (abbreviated
  "**RBI**" below). This document **references RBI rather than copying it**.
  Where the two differ, §1 and §9 state which value is adopted, and why.
- **Adam leads:** §4 (knowledge graph), §5 (roles of ML, SLM, RAG and agents),
  §7 (architecture and diagram), §8 (KB phase technical shape), the technical
  roadmap in §9, and the architecture answers to Abd's questions in §10.

The Owner should read this document together with RBI. Each document has its
own change-ID series: RBI's CH-1 to CH-6 map onto this document's CH-1 to
CH-10 as shown in §1.

All data is synthetic. Countries are XA and XB. IP addresses use only the
documentation ranges 192.0.2.0/24, 198.51.100.0/24 and 203.0.113.0/24.

---

## 1. What changed compared with the earlier documents

| # | Earlier position | Revised position | Why |
|---|---|---|---|
| CH-1 | KB delivered as one release covering all four domains (architecture-gaps, option A) | Delivered in **four KB phases**: P1 System Understanding, P2 Operational Intelligence, P3 Contextual Intelligence, P4 Technology Risk (§8) | Owner direction 1 |
| CH-2 | Asset Inventory & EOL as a domain in the first release: `<CC>/assets.json` plus `GLOBAL/lifecycles.json` (addendum §3, business-fields §4) | **The whole EOL, versions and inventory source is deferred to P4.** The decision on where lifecycle dates live (global file or per item) is re-opened at P4 against the bank's actual EOL/versions source, which already holds the inventory. **No asset file before P4.** | Owner: "defer the entire EOL source to the final phase and avoid data duplication" |
| CH-3 | Servers were catalogue components; IPs were not modelled | **P1 Application Dictionary includes servers, IPs and components.** It adds optional `hostname`, `ip_addresses[] {address, kind}` (RBI §4.1) and, if the P4 source has one, `cmdb_id` (§10 RQ-1) to **existing** catalogue components. This is not a separate inventory, and one IP belongs to one component per country (§8.1). | Owner direction 1: the application dictionary holds the asset-to-application mappings |
| CH-4 | "Data capture first": SR-2 feedback was the root dependency for every SR (assessment §9, business-view §6) | **Three parallel workstreams** (§9). Feedback starts early but blocks **only** the items that need validated outcomes (§3). | Owner direction 2 |
| CH-5 | Discovery (SR-1), patterns (SR-3) and anomalies (SR-4) were sequenced after the feedback labels | They start now, as **unsupervised** methods on synthetic and available history, measured against planted truth and Lara's independent truth (§3) | Owner directions 2 and 3 |
| CH-6 | The knowledge graph was not assessed | Assessed in §4. **Recommendation:** a logical knowledge graph over the existing approved files, with no graph database now. | Owner direction 4d |
| CH-7 | Change calendar: only "maintenance windows (C1)" | A **change calendar** source in P3, which also covers maintenance windows | Owner direction 1 |
| CH-8 | Runbooks as B-10 in Phase A | Runbooks and SOPs are KB **P3**. SR-5 can start earlier on P1 text (dictionary and catalogue descriptions). | Owner direction 1 |
| CH-9 | Precursor rules (P3 in the roadmap) were mined from confirmed situations | They are first mined against an **observed** later episode, which needs no feedback (§10 RQ-3). Confirmed situations refine them later. | Owner direction 2 (RBI CH-5) |
| CH-10 | Discovered items were described only as "proposals" | Analysts see them as "Discovered by CMON, not in approved knowledge: INFERRED", with counts and examples, after the gate (RBI CH-6, AC-OI-1) | Owner direction 3 |

**How RBI's change IDs map onto this table:**

| RBI | This document |
|---|---|
| CH-1 | CH-4 |
| CH-2 | CH-1 |
| CH-3 | CH-2 and CH-3 |
| CH-4 | CH-7 and CH-8 |
| CH-5 | CH-9 |
| CH-6 | CH-10 |

The two documents agree on all of them.

**Unchanged:**
- assessment.md §0 ground rules;
- the feedback structure `cmon.feedback/1` (addendum §2);
- redundancy and the five impact states (addendum §4; now part of KB P1);
- false positives as context only (addendum §1);
- security controls (assessment §8.4);
- every SD decision and SDN-11.

---

## 2. Review of the implementation and the knowledge base

*(Abd leads the business reading. **RBI §1** is his re-check against the code,
using IMPLEMENTED, PARTIAL and MISSING. I agree with it, and the tables below
add path:line citations.)*

Citations are to the branch head. The SR-level detail with path:line is in
assessment.md §2–7, and the operator view is in business-view.md §2.

**Status by knowledge-base source:**

| KB phase / source | Implemented | Partially implemented | Missing |
|---|---|---|---|
| **P1 Alert Dictionary** | Per-country versioned dictionaries with conditions, classes, match tokens, `cause_hint`, codes, recovery policy (`src/cmon/reference.py:752`, `:797`); vocabulary merge (`:854`) | Causes as a single `cause_hint` only | Meaning text, possible causes list, false-positive notes, recommended actions; the shared `DICT-<CC>-COMMON` (architecture-gaps D1) |
| **P1 Application Dictionary** | Applications, services, components with category, role, data centre, owner, on-call, monitoring sources, ownership verification (`src/cmon/reference.py:252`–`282`, `:308`); aliases (`:1522`) | Servers exist as components (category `server`) | Server `hostname` and `ip_addresses[]`; business functions (business-fields §2) |
| **P1 Application Architecture** | 10 dependency types, physical classes, providers and dependants (`src/cmon/reference.py:337`, `:414`–`425`); dependency graph, impact paths (`src/cmon/intelligence.py:604`, `:813`); shared infrastructure (`src/cmon/correlation.py:730`) | Integrations as plain `calls` edges | Transaction flows; external integrations (role `external`); redundancy groups (addendum §4) |
| **P2 Historical alerts** | Inputs kept as files; per-situation episode history (`src/cmon/lifecycle.py:195`); planted history (`src/cmon/synthetic.py:202`) | No archive or retention rule (D14) | Per-country alert archive with retention |
| **P2 Historical incidents and confirmed RCA** | Approved records with snapshot and reference versions (`src/cmon/intelligence.py:1762`); external ITSM reference (`src/cmon/workflow.py:1076`) | Confirmed root cause not recorded | `root_cause` feedback; ITSM outcome import |
| **P2 Administrator feedback** | Ledger records decisions, overrides, accept/reject and calls; feedback actions reserved (`src/cmon/ledger.py:42`–`54`) | Metrics show NOT_AVAILABLE without feedback (`src/cmon/metrics.py:102`) | Feedback capture (B-11) |
| **P3 Change calendar** | — | — | All (no maintenance or change data anywhere in `src/cmon`) |
| **P3 Runbooks and SOPs** | — | — | All (B-10, R-KB corpus) |
| **P4 Inventory, EOL, versions** | — | Component category and role only | All. Inventory identity moved to P1 (K-7a, Owner decision 3); EOL and versions stay P4 (K-7b) |

**Status by capability (summary; detail in assessment.md §1):**

| SR | Implemented | Partially implemented | Missing |
|---|---|---|---|
| SR-1 | Topology correlation, aliases, F1–F7 | Concurrent-unmapped signal exists (`src/cmon/correlation.py:207`) but is not mined | Discovery of undefined relationships |
| SR-2 | Audit trail, versioned approved reference data | — | Feedback, proposal miner, replay |
| SR-3 | Repeats, episodes, T8, PI-1 | — | Periodic, cross-resource and sequence patterns |
| SR-4 | PI-2 built but hidden, Brier checker | PI-2 not yet gated or shown (SDN-11) | Prediction logging, AH-3 anomaly, P3 precursors, P2 capacity |
| SR-5 | Deterministic phrase matching | — | Corpus, retrieval, SLM |
| SR-6 | Rule rank, why-not | Case base exists (snapshots), not searchable | Similar-case retrieval, confirmed causes |

---

## 3. What can progress without validated historical outcomes

*(Abd leads the business view in **RBI §3**, which agrees with this table. I
adopt his **weak-label rule**: approved decisions, overrides and
accept/reject records may be used as "analyst decision" labels, but are never
shown or counted as "confirmed cause". The substitutes below are mine.)*

**Principle.** Validated outcomes are needed to **measure real-world
precision** and to **train supervised models**. They are not needed to:
- **discover candidates** (unsupervised);
- **build knowledge** (KB phases P1 and P3);
- **evaluate on synthetic data** with known answers.

| Capability item | Needs validated outcomes? | Substitute until outcomes exist | Can start |
|---|---|---|---|
| SR-1 discovery of undocumented dependencies (co-occurrence, lag direction, link prediction) | **No** to discover. Yes for real-world precision. | Unsupervised statistics on alert history. Truth: B-20 planted hidden edges, with Lara's truth. On real data: owner validation of each proposal, which is itself the label. | Now (synthetic) |
| SR-1 learned correlation weights (C4), probabilistic ranking (C5) | **Yes** | — | After L-stream labels |
| SR-2 learning loop | **Yes** (by definition) | Replay harness and miner built and tested on synthetic ledgers | Build now; run on labels |
| SR-3 recurring patterns, periodicity, sequences, episode clustering | **No** | Unsupervised. Planted patterns as truth; noise-only controls must give no pattern. | Now |
| SR-3 naming a pattern as a known failure mode with a cause | Yes (`root_cause`) | Shown as "pattern, cause not confirmed" | Display now; cause later |
| SR-4 recurrence forecast (P1/PI-2) | **No.** The outcome is "did the alert recur", which the alert stream itself shows. | Self-labelling from history; Brier score against the baseline | Now (gate per SDN-11) |
| SR-4 volume anomaly (AH-3) | **No** | Robust statistics; planted anomalies | Now |
| SR-4 precursor rules (P3) | **No** to mine; yes to confirm that they matter | Sequence mining (shared with SR-3); planted precursors | Now (synthetic) |
| SR-5 retrieval, assistant, SLM drafting | **No** | Approved KB text is the corpus. Truth: labelled synthetic Q&A set (Lara), citation and value checks. | Now: K1 and AS-0. SLM per SDN-5. |
| SR-6 similar-case retrieval | **No** to retrieve. Yes to say "confirmed cause was X". | Similarity on alerts, conditions and topology. Planted repeats as truth. Without feedback the line says "similar case; cause not confirmed". | Now |
| SR-6 learned ranking | **Yes** | — | After labels |

**Result.** Of the 11 items above, 8 can start now. Only C4/C5, SR-2's live
loop and SR-6's learned ranking wait for labels. Feedback collection (L-stream)
starts in parallel, so labels accumulate while the rest is built.

---

## 4. Is a knowledge graph justified?

**What we already have is a graph, and it is used as one.**
- **Nodes:** applications, services, components, data centres, conditions
  and aliases.
- **Edges:** 10 typed dependencies, application membership, service
  membership, condition-to-dictionary, alias-to-component.
- **Already supported:** traversal (`transitive_providers` and
  `transitive_dependants`, `src/cmon/reference.py:420`–`425`), path search
  and the per-situation `dependency_graph` (`src/cmon/intelligence.py:604`).
- **Storage:** approved, versioned, per-country JSON, loaded into memory.

**What a dedicated knowledge graph would add:**
1. One uniform traversal across **all** phases, for example: alert →
   condition → runbook; change → component → application → service; incident
   → confirmed cause → condition.
2. Provenance on every edge: asserted (approved), or discovered (proposal,
   INFERRED).
3. Context for graph-based retrieval (GraphRAG) for SR-5 and SR-6.
4. Graph ML (link prediction) for SR-1.

**What it would cost if it were a graph database:**
- new infrastructure;
- a second source of truth beside the approved files, which is duplication;
- a new security surface (query language, access control);
- operations skills;
- weaker determinism and replay than hashed files.

**Recommendation: a logical knowledge graph, with physical files.**
- **Schema.** Define one knowledge-graph schema (node types, edge types,
  provenance) that covers KB P1 to P4. The loader builds it **in memory** from
  the approved files. This extends what `ReferenceData` already does; it is
  not a new store.
- **Discovered edges.** These live in a separate approved proposal file with
  `provenance: discovered`. Rules ignore them. They are displayed only as
  INFERRED until they are approved into the catalogue, where they become
  `asserted`.
- **Offline ML.** It reads a deterministic edge-list export. Graph ML libraries
  run offline on this export; no graph server is needed.
- **No graph database now.**

**Criteria for revisiting the decision** (checked at each integration
checkpoint; any two met means re-assess):

| # | Criterion | Today (synthetic) |
|---|---|---|
| KG-1 | More than 50 000 nodes, or more than 200 000 edges, in one country | Hundreds |
| KG-2 | Interactive multi-hop queries across 4 or more sources, needing sub-second latency the in-memory view cannot meet | No |
| KG-3 | More than 3 independent systems must write to the graph (CMDB, ITSM, change, documentation) with their own update cycles | 0 (approved files only) |
| KG-4 | Analysts need ad-hoc graph queries beyond the fixed views | Not requested |

**SR-5 and SR-6 retrieval** use the in-memory graph to pull neighbours (for
example the runbooks of the conditions on the leading candidate). This gives
the benefit of graph-based retrieval without a graph server.

**Business test of the decision.** Abd's six operator questions are in RBI
§5. Each is answered by an in-memory traversal or a keyed lookup over the
logical graph, so none needs a graph database:

| Question | Answered by | Roadmap item |
|---|---|---|
| KG-Q1 dependants within 2 hops | `transitive_dependants`, which exists today | — |
| KG-Q2 flows and services | Flows, a P1 extension | K-2 |
| KG-Q3 redundancy and peer health | Redundancy groups plus heartbeats | K-2 |
| KG-Q4 changes in the last 4 hours | Change calendar joined by `resource_id` and providers | K-5 |
| KG-Q5 past incidents | Case index keyed by `resource_id` and `condition_key` | O-5 |
| KG-Q6 runbook | Condition and application to runbook link | K-5 |

**Performance target.** Every question answered within 2 seconds, with
citations, at the planning size in §10 RQ-5 (20 000 components and
100 000 edges per country). If the logical graph misses this, that counts as
meeting criterion KG-2.

---

## 5. Role of ML, SLM, RAG and AI agents per capability

"Rules" means operational controls; they stay deterministic in every row.
"Genuine AI" means discovering things that were **not predefined** (Owner
direction 3), and it is marked ★.

| SR | Rules (unchanged, decide) | Machine learning | SLM | RAG | AI agents |
|---|---|---|---|---|---|
| SR-1 | Grouping, topology situations, F1–F7 rank | ★ Co-occurrence and lag statistics, then graph link prediction, to **discover undocumented relationships**. Later C4/C5 weights. | A4: proposes alias and edge text for the owner to review (optional) | — | **None.** No benefit. |
| SR-2 | Workflow, four-eyes, approval gate | Offline miners; regularised models retrained in batch from approved labels only | — | — | **None.** Learning must stay batch and approved. |
| SR-3 | Repeat grouping, T8, PI-1 | ★ Periodicity detection, sequential episode mining, density clustering to **find unknown failure modes** | Optional: plain-language summary of a found pattern (A2 guardrails) | — | **None** |
| SR-4 | Recommendation, tiers, triggers, escalation | ★ Robust anomaly baselines, count and hazard forecasts, precursor mining | — | — | **None** |
| SR-5 | Approved KB content and citation checks | Local embeddings (A1) for retrieval | ★ On-premise SLM: cited narrative (A2), Q&A, dictionary drafts (A4); finds **knowledge gaps**, such as runbook conditions missing from the dictionary | **Yes**: per-country corpus (KB P1 text, then P3 runbooks and SOPs, then P2 decision history per SDN-4), with neighbours from the logical graph | **Limited, later.** A read-only assistant that may chain retrieval steps (report, KB, similar cases) within one country to answer one question. It has no tools that write, call, notify or change the workflow. Considered only after A2 passes its gate. |
| SR-6 | Rule rank recorded | ★ Similar-case embeddings (A1); learning-to-rank once labels exist | Optional: "why similar" text (A2 guardrails) | Yes: R-DH decision-history corpus (SDN-4) | **None** beyond the SR-5 assistant |

**On agents, explicitly.** Autonomous agents that take actions are **out of
scope** for the whole platform. Such actions would include acknowledging,
escalating, calling, closing or changing reference data. They conflict with
SD-1, SD-4, SD-5, four-eyes and ADR-001. The only agent-like role is the
read-only SR-5 assistant above.

---

## 6. Minimum data requirements per capability

*(Abd leads.)* The authoritative table is **RBI §4.2**, and RBI §4.1 gives
the P1 field minimums. I adopt them, with these technical additions and
reconciliations:

| Capability | Adopted minimum | Note |
|---|---|---|
| SR-1 discovery | **12 weeks** of alerts per country (RBI). **At least 20 co-occurrences** per proposed pair. | I had proposed 10. 20 is adopted, matching P3 (answers business-view SRQ-5), because false links are the costly error. |
| SR-1 discovery (synthetic) | At least 5 planted hidden edges per country, on at least 20 seeds | Addition: Lara's truth |
| SR-2 / C4 | 200 confirmed situations per country; at least 30 approved feedback records per kind and country before any proposal is mined | The second figure is an addition |
| SR-3 | 90 days of alerts (RBI); at least 10 occurrences per mined pattern; the change calendar, when present, excludes planned work | The occurrence floor is an addition |
| SR-4 AH-3 | 8 weeks for hour-of-week baselines | Addition (roadmap AH-3) |
| SR-5 | P1 KB text, plus a Lara Q&A set of at least 100 questions | Addition |
| SR-6 | 50 approved records per country to retrieve from; 30 approved `root_cause` records per country before any accuracy claim (RBI) | Unchanged |

---

## 7. Simplest scalable architecture

### 7.1 Design choices

1. **One deterministic core, unchanged.** Grouping, lifecycle, correlation,
   rules, review, follow-up, workflow and ledger stay as built and approved.
2. **One knowledge layer.** All KB phases are approved, versioned,
   per-country files behind the existing loader. It is a logical knowledge
   graph built in memory (§4). Moving to a database later (PR-03) keeps the
   same loader interface.
3. **One intelligence side-car**, as a separate package (`cmon_ai/`, proposed
   in roadmap §3.1). The core never imports it. It has two modes:
   - **offline batch jobs** per country: miners and model training. These
     **write proposals and insight files only**.
   - **read-only online scorers**: similarity, forecasts, retrieval and the
     SLM. These **add INFERRED `insights[]`** to the report as an additive key
     (ADR-014).
4. **One governance loop**, already designed (ADR-008):
   - a proposal goes to the owner for validation;
   - an independent person approves it;
   - the approved proposal becomes a new KB version;
   - rollback is done by pinning the previous version.

   The same loop covers discovered edges, patterns, precursor rules, weights
   and models.
5. **Scaling.**
   - Countries are independent partitions, processed in parallel.
   - Batch jobs scale by country and time window.
   - No streaming platform, graph server or GPU is needed at the volumes in
     view. The CPU SLM option is D-a (roadmap §3.1).
   - Each is added only if a measured criterion is met. KG-1 to KG-4 cover the
     graph; latency or volume thresholds would be agreed at the pilot.

### 7.2 Architecture diagram (description to draw)

**Legend:**
- **Colours:** white boxes = rules (deterministic); blue boxes = AI
  (INFERRED).
- **Borders:** solid border = exists today; dashed border = new (proposed).
- **Edges:** thick arrow = online decision path (never waits on AI); thin
  arrow = offline or learning flow; dotted arrow = read-only.

**Layers, top to bottom:**

| Layer | Components (status) | Type |
|---|---|---|
| **L7 Presentation** | Analyst web app and situation view (exists); CEO/executive view (exists, never shows PI-2 or AI forecasts); **Insights panel** (new); **Assistant panel** (new: AS-0 first, then SLM) | UI |
| **L6 Knowledge retrieval and assistant** | **K1 keyword retrieval** (new, rules); **A1 embeddings index per country** (new, AI); **SLM drafter with check_draft guardrails** (new, AI, after SDN-5 / D7) | Rules + AI |
| **L5 Intelligence side-car `cmon_ai/`** | Offline: **discovery miner** (SR-1), **pattern miner** (SR-3), **baselines and anomaly** (SR-4), **precursor miner** (SR-4), **proposal miner and replay** (SR-2). Online read-only: **case similarity** (SR-6), **forecast scorer** (PI-2 exists in the core, hidden). | AI (statistical, then ML) |
| **L4 Workflow and ledger** | Open, review, submit, four-eyes approve/return, follow-up, record call (exists); append-only per-country ledger (exists); **feedback capture B-11** (new, uses reserved actions) | Rules |
| **L3 Deterministic decision core** | Grouping, classify, lifecycle, recovery checks, correlation and rank, briefing rules 1–4/1R, review tiers and SD-10 limits, follow-up triggers, customer-impact gate (all exist) | Rules |
| **L2 Knowledge layer** (logical graph, per country, versioned, three-person approval) | P1: dictionaries, catalogue, aliases (exist) plus **servers/IPs, flows, integrations, redundancy** (new). P2: **alert archive, incident outcomes, feedback** (new; ledger exists). P3: **change calendar, runbooks and SOPs** (new). P4: **EOL, versions** (new, last; inventory identity moved to P1 as K-7a). **Proposals store** (new: discovered edges, patterns, rules, model cards; never read by L3). | Rules (data) |
| **L1 Ingestion and normalisation** | Alert model and validation, alias resolution (exist); **address-to-component resolution** (new, exact match) | Rules |
| **L0 Sources** | Synthetic generators (exist); approved connectors (PR-05, pilot) | — |

**Cross-cutting columns:**
- **Evaluation:** harness (exists), plus Lara's independent truth and the
  shadow logs (new).
- **Security:** on-premise only, egress blocked, DLP/PR-06, country
  partitions, RBAC (PR-01/02), audit to ledger or SIEM (PR-04), model supply
  chain.

**Flows to draw:**
1. **Online decision path (thick):** L0 → L1 → L3 → report → L4 → L7. L3
   reads L2 (approved versions only). Nothing from L5 or L6 is on this path.
   Escalation is never delayed (SD-1).
2. **Insights (dotted):** L5 online scorers and L6 read the report and L2 (one
   country), then add `insights[]` (INFERRED, versioned), which go to the L7
   panels. If a scorer is down, the panel says "not available" and nothing
   else changes.
3. **Learning (thin):** the L4 ledger and approved feedback, plus the L2 P2
   archive, feed a per-country, pseudonymised, hash-pinned export. The export
   feeds the L5 offline miners, which write to the L2 proposals store. From
   there a proposal goes to owner validation, then independent approval (L4,
   three people), and becomes a new L2 version. Rollback is a pin to the
   previous version.
4. **Evaluation (thin):** every L5 and L6 output in shadow mode is logged and
   scored against Lara's truth and the baselines, and the result goes to the
   Owner gate before display.

The same diagram is given in Mermaid below for convenience:

```mermaid
flowchart TB
  subgraph L0[Sources]
    SYN[Synthetic generators]:::exists
    CON[Approved connectors PR-05]:::new
  end
  subgraph L1[Ingestion]
    ING[Alert model + aliases]:::exists
    ADR[Address resolution]:::new
  end
  subgraph L2[Knowledge layer: logical graph, per country, approved versions]
    P1[P1 dictionaries, catalogue, aliases]:::exists
    P1N[P1 servers/IPs, flows, integrations, redundancy]:::new
    P2[P2 alert archive, incident outcomes, feedback]:::new
    P3[P3 change calendar, runbooks/SOPs]:::new
    P4[P4 EOL and versions, inventory identity in P1]:::new
    PROP[Proposals store: not read by rules]:::new
  end
  subgraph L3[Deterministic core: rules decide]
    CORE[Grouping, lifecycle, correlation, rules 1-4/1R, tiers, SD-10, triggers, impact gate]:::exists
  end
  subgraph L4[Workflow and ledger]
    WF[Four-eyes workflow]:::exists
    LED[Ledger per country]:::exists
    FB[Feedback B-11]:::new
  end
  subgraph L5[cmon_ai side-car: INFERRED only]
    OFF[Offline miners: discovery, patterns, anomaly, precursors, proposal+replay]:::ai
    ON[Online scorers: case similarity, forecasts]:::ai
  end
  subgraph L6[Retrieval and assistant]
    K1[K1 retrieval]:::new
    A1[A1 embeddings]:::ai
    SLM[Local SLM + check_draft]:::ai
  end
  subgraph L7[Presentation]
    UI[Analyst views]:::exists
    INS[Insights + assistant panels]:::new
  end
  SYN ==> ING ==> CORE ==> WF ==> UI
  CON ==> ING
  P1 -.-> CORE
  P1N -.-> CORE
  CORE -.-> ON
  CORE -.-> K1
  ON -.-> INS
  K1 -.-> INS
  A1 -.-> INS
  SLM -.-> INS
  LED --> OFF
  FB --> OFF
  P2 --> OFF
  OFF --> PROP
  PROP --> WF
  WF --> P1N
  classDef exists fill:#fff,stroke:#333,stroke-width:2px
  classDef new fill:#fff,stroke:#333,stroke-dasharray: 5 5
  classDef ai fill:#dbe9ff,stroke:#335,stroke-dasharray: 5 5
```

---

## 8. Knowledge-base phases: content and links

These are field-level revisions only. The field definitions stay in
business-fields.md and architecture-gaps.md.

### 8.1 P1 System Understanding

**Alert Dictionary.** As in architecture-gaps D1 and business-fields §1:
- meaning text;
- possible causes;
- false-positive notes, as context only (addendum §1);
- recommended actions;
- `DICT-<CC>-COMMON`.

**Application Dictionary.** As in business-fields §2. Servers and IPs go on
**existing** catalogue components (CH-3), using the fields and worked example
in RBI §4.1, which are adopted as written:
- optional `hostname`;
- optional `ip_addresses[] {address, kind: host | vip | management}`;
- optional `cmdb_id` (§10 RQ-1).

**Technical rules**
- **Validation at load**, each failure naming the file and the field (AC-KI-1):
  - IP addresses must be valid IPv4 or IPv6, and hostnames valid;
  - an address, a hostname and a `cmdb_id` are each unique within one
    country's catalogue;
  - the same value in another country is legal and never resolves across
    countries (ADR-013);
  - an alias name equal to a hostname or IP is refused, so there is one
    source for each value;
  - **synthetic files accept only documentation-range addresses.**
- **Resolution in L1:**
  - lookup order is exact `resource_id`, then alias, then `hostname`, then IP
    address (RBI §4.1);
  - overlaps are refused at load, so at most one step can match;
  - the result is cited as "Mapped by hostname / IP address <value> (catalogue
    version)", labelled DERIVED;
  - this extends `resolve_resource` (`src/cmon/reference.py:1557`) with the
    same exact-match, no-guessing rule.
- **The resolution order is part of the determinism contract.** It runs
  before grouping, as the C2 aliases do, so the grouping key uses the resolved
  `resource_id`. A test must show that the same alerts give the same groups,
  IDs and lead alerts in any input order and in any mix of reported names.
- **Asset-to-application mapping** uses existing fields: the components'
  `application_ids` plus the `runs_on` / `hosted_on` edges. No inventory file
  is needed (CH-2).

**Application Architecture.** As in architecture-gaps D3 and the addendum §4:
- `flows[]`, the transaction flows: ordered steps over **existing** edges;
- integrations: components with role `external` plus existing edge types;
- `redundancy_groups`;
- the five impact states, display only.

### 8.2 P2 Operational Intelligence

| Source | Content | Store |
|---|---|---|
| Historical alerts | Per-country archive of validated input alerts with the reference versions used; retention per D14 | Archive files now; database at PR-03 |
| Historical incidents and confirmed RCA | Approved records (exist), plus `confirmed_incident` and `root_cause` feedback, plus an optional import of ITSM outcomes joined by `external_ref` (read-only, per country, after PR-05 approval) | Ledger (exists) and feedback |
| Administrator feedback | `cmon.feedback/1` (addendum §2; business-view §3) | Ledger, reserved actions |

### 8.3 P3 Contextual Intelligence

**Change calendar.** One source, which replaces the earlier "maintenance
windows" (D-7 / C1); see §10 RQ-2.
- **File:** `<CC>/changes.json` (`cmon.changes/1`), approved, versioned, per
  country.
- **Fields:** RBI §2's minimum fields, plus one optional field, `kind`
  (`maintenance | change`), for filtering:

```json
{"change_id": "CHG-XA-0042", "country": "XA",
 "resource_ids": ["xa-rv-app-01"], "application_ids": [],
 "planned_start": "2026-03-14T01:00:00Z", "planned_end": "2026-03-14T02:00:00Z",
 "status": "planned", "kind": "change",
 "external_ref": "ITSM-CHG-… (synthetic)"}
```

- **Rules:**
  - every `resource_id` must exist in the same country's catalogue;
  - `planned_end` must be after `planned_start`;
  - times are UTC and timezone-aware.
- **First use:** the OBSERVED context line in RBI §2. It is display only: it
  never suppresses an alert, never changes a recommendation, tier or review
  limit, and never delays escalation (AC-KI-8).
- **Pattern miners** use it to exclude planned work from SR-3 patterns and
  SR-4 baselines, and to keep precursor rules (§10 RQ-3) from learning planned
  changes.

**Runbooks and SOPs.** The R-KB corpus (roadmap §3.2, B-10):
- approved and versioned;
- linked to `condition_id` and `application_id`;
- per country, with any global SOPs marked as such;
- SR-5 retrieval reads them.

### 8.4 P4 Technology Risk Intelligence

- **Content:** EOL and versions, from the bank's single EOL and versions
  source. That source already includes the inventory, whose **identity**
  columns are read earlier, in P1 (K-7a, Owner decision 3, 2026-12-23).
- **Links:** joined to components through the application dictionary. The
  join order is `cmdb_id`, then `hostname`, then IP address (§10 RQ-1). An
  ambiguous join, or none, reads UNKNOWN with a lint warning, and is never
  guessed.
- **Reuse:** the addendum §3 rules (EOL status at `as_of`, EXTENDED_SUPPORT,
  context only).
- **Deferred to P4** (CH-2): the file layout, including the global-lifecycles
  question.

---

## 9. Implementation roadmap: three parallel workstreams

**Workstream IDs:**
- **K** = Knowledge Intelligence;
- **O** = Operational Intelligence;
- **L** = Learning Intelligence.

KB phases P1 to P4 run within K and L. Each item is shadow first, and is shown
only after its gate and the Owner's approval.

**Acceptance criteria.** Abd's operator-facing criteria are in RBI §6:
AC-KI-1 to AC-KI-10, AC-OI-1 to AC-OI-7 and AC-LI-1 to AC-LI-7. Each row below
**cites them and adds only the technical checks**. Where my earlier figures
differed, the stricter value is adopted:
- **O-1:** precision ≥ 0.90 and recall ≥ 0.80 at 20 or more co-occurrences
  (AC-OI-1), replacing my 0.80 / 0.60.
- **O-5:** top-3 ≥ 0.90 (AC-OI-5), replacing my recall@5.

Targets marked "proposed" in RBI still need Lara's adoption (RQ-6).

### 9.1 Workstream K: Knowledge Intelligence

| ID | Item | KB phase | Depends on | Acceptance criteria (measurable) |
|---|---|---|---|---|
| K-1 | Alert and Application Dictionary extensions, including servers, IPs and hostname/IP resolution | P1 | Owner approval of this document | AC-KI-1 to AC-KI-4 pass. In addition: shuffled input with mixed reported names (ID, alias, hostname, IP) gives identical groups, group IDs and lead alerts (100 %). Existing pytest, demo and harness are byte-identical with the new fields absent. |
| K-2 | Architecture: flows, integrations, redundancy groups, five impact states (display only) | P1 | K-1 | AC-KI-5 and AC-KI-6 pass, as do business-fields KB-6 and KB-9. With no peer liveness, every case reads UNKNOWN_IMPACT, never reduced redundancy. KG-Q2 and KG-Q3 are answered in 2 s or less at the §10 RQ-5 size. |
| K-3 | Logical knowledge graph: schema, in-memory build, edge-list export, provenance (asserted or discovered) | P1 | K-1, K-2 | Built graph equals the catalogue: 100 % of edges, with 0 extra asserted edges. Export is byte-identical across shuffled loads. Rules never read discovered edges, shown by a test with discovered edges present that gives identical output. |
| K-4 | K1 retrieval plus AS-0 over P1 KB text | P1 | K-1 | Lara's labelled set, at least 100 questions: recall@5 reported as the baseline. AS-0 answers match report fields 100 %. No network imports. |
| K-5 | Change calendar, with runbooks and SOPs as corpus | P3 | K-3; Owner approval of P3 | AC-KI-8 and AC-KI-9 pass. Runbook links resolve to existing conditions and applications, with failures named at load. KG-Q4 and KG-Q6 are answered in 2 s or less. |
| K-6 | A1 embeddings and SLM A2/A4/Q&A, synthetic, shadow | P1/P3 | K-4, SDN-5 | Roadmap §3.5: citations 100 %, value fidelity 100 %, injection suite 100 %, refusal ≥ 95 %. A1 must beat K1 recall@5 by the margin agreed in advance. |
| K-7a | Inventory **identity** view (hostname, IP, type, environment, status, `cmdb_id` link); the home for hostname and IP when a component has a `cmdb_id` (vision-alignment architecture-alignment.md §2.4, BQ-29) | P1 (sub-phase M-P1b) | Owner decision 3 (2026-12-23); bank source format | MI §4.1 and AC-MI for MC-14/MC-15 pass; lifecycle and EOL columns are not read; existing pytest, demo and harness byte-identical with the inventory absent. |
| K-7b | EOL and versions | P4 | K-7a; Owner approval | Business-fields KB-8 and KB-10 pass; context only; no duplicate inventory list. |

*K-7 was split on 2026-12-23 to align with Owner decision 3. Earlier text that
placed inventory wholly in P4 is superseded; see
[../vision-alignment/architecture-alignment.md](../vision-alignment/architecture-alignment.md) §2.1.*

### 9.2 Workstream O: Operational Intelligence (synthetic and available data; no labels needed)

| ID | Item | Depends on | Acceptance criteria (measurable) |
|---|---|---|---|
| O-1 | Discovery miner: co-occurrence, lift and lag direction, producing discovered-edge proposals | K-3 (comparison graph, can be stubbed by the catalogue), B-20 planted hidden edges | AC-OI-1 and AC-OI-7 pass, on Lara's truth over at least 20 seeds. In addition: 0 proposals across countries; 0 proposals already in the catalogue; harness pair precision unchanged (≥ 0.95). |
| O-2 | Pattern miner: periodicity, cross-resource, sequences, episode clustering | Planted patterns; K-5 calendar optional | AC-OI-3 passes. In addition: recall ≥ 0.80 on planted patterns; noise-only controls give 0 patterns; patterns during planned changes are excluded when K-5 is present. |
| O-3 | AH-3 baselines and anomaly line | 8 weeks of planted history | Planted anomalies: recall ≥ 0.80; false lines per country-week ≤ the agreed limit. Expired baselines read UNKNOWN. |
| O-4 | PI-2 gate (SDN-11) plus prediction logging | Exists; Lara's gate | Brier score below `naive_recent` on 20 seeds, and calibration within bins. Never on the executive view. 100 % of hidden predictions logged with `as_of` and version. |
| O-5 | SR-6 K1 case similarity, shadow | Synthetic case base (at least 40 per profile) | AC-OI-5 passes (top-3 ≥ 0.90; weak labels never shown as confirmed). KG-Q5 is answered in 2 s or less. |
| O-6 | Precursor miner against an observed outcome (§10 RQ-3) | O-2 | AC-OI-4 passes (precision ≥ 0.80, median lead time ≥ 5 min, at least 20 occurrences). Rules are matched deterministically at run time and approved as reference data. |
| O-7 | Learned weights (C4) and ranking (C5); learning-to-rank for SR-6 | **L-3 labels** (the only O items blocked) | AC-OI-6 passes, and precision@1 is not lower than the rule rank on replay. |

### 9.3 Workstream L: Learning Intelligence (starts now, in parallel)

| ID | Item | Depends on | Acceptance criteria (measurable) |
|---|---|---|---|
| L-1 | Feedback capture B-11, plus coded reasons (D-4) | Owner approval (workflow addition), D8 | AC-LI-1 to AC-LI-4 and Lara's FB-01 to FB-14 pass: three different people; `cmon-system` cannot validate or approve; per-country; refused on personal data; approved record unchanged. |
| L-2 | Feedback metrics B-12 | L-1 | AC-LI-5 passes. Metrics move from NOT_AVAILABLE to "n of m" counts, labelled "synthetic test result" until the pilot. AC-LI-6 (adoption) is reported from the pilot. |
| L-3 | Historical import: alert archive and ITSM outcome join | D14; PR-05 for real data | Archive is re-loadable and hash-verified. Joins by `external_ref` only, with 0 cross-country joins. |
| L-4 | Proposal miner plus replay harness (C4, no model) | L-1 (synthetic ledgers until real) | Replay diff lists 100 % of changed groups, situations and ranks. Negative controls 100 % unchanged. A rollback by pin reproduces the prior output byte-identically. |
| L-5 | Supervised retraining loop for O-7 and the "confirmed cause" lines | L-3, L-4; label minimums (§6) | AC-LI-7 passes. Each retrain is a versioned model card with its training-export hash, and is promoted only by approval after the shadow gate. |

### 9.4 Integration checkpoints

| Checkpoint | Contents | Exit criterion |
|---|---|---|
| IC-1 | K-1 to K-4, O-1 to O-5 synthetic, L-1 to L-2 | All acceptance criteria above pass in **Lara's** run. Regression guard (validation-scenarios §(d)) is 100 %. |
| IC-2 | K-5 (P3), O-6, L-3 to L-4 | As above. Feedback volume is reported. KG-1 to KG-4 are re-checked. |
| IC-3 | One-country pilot in shadow (SDN-8). K-6 on real data only after D7 / SDN-9. | TD-1, TD-2 and PR-01 to PR-06 closed. D10 baseline measured. |
| IC-4 | O-7 and L-5 shown, if they pass. K-7b (P4). | Label minimums met; Owner approval per capability. |

**Parallelism.**
- K, O and L have no blocking links before IC-1. The only cross-stream inputs
  are K-3, which feeds O-1's comparison graph and can be stubbed by the
  existing catalogue, and L-3, which feeds O-7.
- Work happens in separate worktrees. The contract is the additive
  `insights[]` key and the proposal file schema (ADR-014).

---

## 10. Architecture answers to Abd's questions (RBI §8)

Abd's RQ-4 (the P1 exit targets) is left for the Owner (§11), and RQ-6 (the
proposed targets) is left for Lara.

### RQ-1: Are `hostname` and `ip_addresses` enough to join the P4 EOL and versions source?

**Answer: only as fallbacks. Prefer the source's stable record ID if it has
one.**

**Why hostname and IP are weak join keys:**
- IP addresses change: re-addressing, DHCP, NAT, and VIPs that move between
  nodes.
- Hostnames are renamed, and appear in both short and fully qualified forms.
- Inventory and CMDB sources usually key on a configuration-item ID (D20).

**Recommendation**
- **One optional field now.** P1 adds `cmdb_id` to components, unique per
  country, **only if** the bank's EOL/versions source carries such an ID
  (OQ-7). It is added in P1 because that is when the component records are
  being touched. Filling it in later would mean revisiting every component.
- **P4 join order:** `cmdb_id`, then `hostname`, then IP address `kind:
  host`. VIP and management addresses never join to an asset.
- **Ambiguity:** an ambiguous match, or no match, gives "EOL UNKNOWN (no
  inventory match)" and a lint warning. It is never guessed.
- **One source:** the P4 source holds versions and dates, and the catalogue
  holds identity and the application mapping (CH-2).
- **If the source has no CI ID,** hostname and IP suffice and `cmdb_id` is
  not added.

### RQ-2: May the "change calendar" replace D-7 "maintenance windows" as one source?

**Answer: yes, as one source.**
- Maintenance is a change with `kind: maintenance`.
- D-7 in assessment.md §8.1 and C1 "maintenance windows" in
  intelligence-roadmap.md now mean the change calendar (§8.3). Those
  documents will be corrected when approved docs may be edited.
- **One extra field** beyond RBI §2: optional `kind`, used only for filtering.
- **Context only, as RBI states.** Using it to reduce review effort would be a
  separate Owner decision.

### RQ-3: May precursor rules be mined against an observed outcome before confirmed situations exist?

**Answer: yes, architecturally, under six conditions.** The outcome
"a later episode at MAJOR or above on the same component or a catalogue
dependant, within the lag window" can be read from the alert stream. It
labels itself, exactly as PI-2's "did it recur" does, so no feedback is
needed.

**Conditions**
1. **Exclusions.** Pairs are excluded when the target alert is already open,
   is in the same group, or falls inside a planned change (§8.3).
2. **Minimum evidence.** At least 20 occurrences per rule, and a lift over the
   target's base rate (AC-OI-4).
3. **Wording.** "Often precedes … (n of m, median lead x min): INFERRED, not
   a cause". It is never "causes", because the rule may only reflect a common
   upstream fault. That is acceptable for early warning, since the value is
   lead time.
4. **Approval.** Rules are approved as versioned reference data and matched
   deterministically at run time. They never change a recommendation, tier or
   trigger, and never delay escalation.
5. **Refinement.** Confirmed situations (L-stream) later refine or retire
   rules. A rule whose precision falls below its floor on fresh data is
   retired.
6. **Testing (Lara).** Planted precursors and planted common-cause decoys,
   where both signals come from a third component. These show whether the
   wording and the floor hold.

### RQ-5: Realistic number of components per country (for the KG-Q sizing)

**Answer: a planning assumption, not a bank figure.**

| Item | Value |
|---|---|
| Design size per country | 20 000 components and 100 000 edges (four times Abd's 5 000, for headroom) |
| Alert volume | Up to 1 million alerts per month per country |
| Memory for the logical graph | Tens of megabytes |
| Two-hop query time | Milliseconds |

**Consequences**
- The 2-second target for KG-Q1 to KG-Q6 is comfortable without a graph
  database.
- The batch miners (O-1, O-2, O-6) run per country on CPU in minutes to
  hours. This is acceptable for weekly or monthly batches.
- KG-1 (more than 50 000 nodes per country) stays the trigger for
  reassessment.
- **The real count** comes from the bank's CMDB or EOL source (D20, OQ-7)
  before pilot sizing.
- **Lara:** the scale tests (B-20) generate the design size.

---

## 10a. Monitoring Intelligence (Owner clarification, 2026-12-23)

**Defined Alerts** are the bank's monitoring configurations. They are an
independent source for a separate, read-only **Monitoring Intelligence** track
(M-1 to M-6), and are never an input to the Alert Intelligence core.

The full reassessment, which is not restated here, is
[../monitoring-intelligence/architecture-reassessment.md](../monitoring-intelligence/architecture-reassessment.md).
It covers:
- the code check showing that classification is optional today;
- the separate source and how its targets are resolved;
- checks MC-1 to MC-11 and the finding record;
- additions to the §7.2 diagram and the §9 roadmap;
- acceptance criteria AC-MI-1 to AC-MI-9;
- Owner questions MQ-1 to MQ-7.

**Effect on this document** (reassessment v2, which includes the Owner's
2026-12-23 decisions):
- §7.2 gains:
  - the Defined Alerts source;
  - a `severity_standards` table;
  - an inventory view;
  - the Monitoring Intelligence checks;
  - an MI ledger for feedback on findings;
  - the findings report;
  - four forbidden arrows.
- §9 gains track M, the fourth workstream, in phases M-P1, M-P1b, M-P2,
  M-P3 and M-AI.
- K-1 (hostname and IP) and the common dictionary are unchanged, and both
  gain a second use.
- CH-2 is to be amended: the inventory **identity** columns are used early
  (M-P1b), while EOL stays in P4.
- OQ-8 is revised by the Owner: 90 % classification stays a proposed target
  pending a baseline. It is not the sole gate, but part of a multi-measure
  pilot scorecard (MI §4.2).

**AI implementation roadmap.** When actual AI is introduced, the techniques
by tier (T1 rules / T2 statistics / T3 traditional ML / T4 SLM / T5 LLM, none
planned), learning, training data, hosting, evaluation (including
independent unseen scenarios), the feedback audit trail and drift are all in
[ai-implementation-roadmap.md](ai-implementation-roadmap.md). That is the
single source; this document does not restate it.

---

## 11. Questions for the Owner

| # | Question | Adam's recommendation |
|---|---|---|
| OQ-1 | Approve the **logical knowledge graph** over the approved files, with **no graph database** now, and re-assess when 2 of KG-1 to KG-4 are met? | Approve |
| OQ-2 | Approve **servers and IPs as optional fields on existing catalogue components**, rather than a separate inventory, so P4 adds only EOL and versions? | Approve |
| OQ-3 | Confirm that **autonomous action-taking agents are out of scope**, and that only a read-only SR-5 assistant is considered, after A2 passes? | Confirm |
| OQ-4 | Approve **L-1 feedback capture** to start now in parallel, as a workflow addition with no change to existing steps? | Approve |
| OQ-5 | Should **discovered relationships and patterns** be visible to analysts after their gate, as INFERRED insights, or go to owners only as proposals until approved? | Owners only first; analysts after the gate |
| OQ-6 | Retention (D14) for the P2 archive: 13 months (Abd)? | Agree with 13 months |
| OQ-7 | Which bank system is the **EOL/versions source** for P4, and does it carry a stable record ID (CMDB ID)? Its format decides the P4 file layout (CH-2), and the ID decides whether P1 adds `cmdb_id` (§10 RQ-1). | Identify it now (only the answer is needed now; P4 work stays last) |
| OQ-8 (Abd RQ-4) | P1 exit targets before a pilot: at least 95 % of alerting resources mapped and at least 90 % of alert volume classified (AC-KI-4). Accept or adjust? | Accept as the pilot-entry bar, measured as counts per country |
| OQ-9 | The planning size of 20 000 components per country (§10 RQ-5): acceptable until the bank's real figure is known? | Accept |

*Adam (Lead AI Architect), with Abd (Business Analyst), 2026-12-22.
Assessment only; nothing is built. On approval, OQ-1 to OQ-3 become ADR
amendments (ADR-006/011 knowledge layer, ADR-007 agents). If it isn't in an
ADR, it wasn't decided.*
