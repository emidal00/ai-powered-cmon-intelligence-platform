# CMON platform reassessment: what intelligence exists, what needs data, what genuinely needs AI

**Owner of this note:** Adam (Lead AI Architect). Date: 2026-12-23.

**Status: ASSESSMENT ONLY.**
- No implementation.
- Merge freeze in force.
- Synthetic data only.

**This note is a companion to:**
- [technical-assessment.md](technical-assessment.md) (abbreviated **TA**);
- Abd's business view of the same Owner request.

It is distinct from the older `../intelligence-roadmap.md`. Tiers, hosting,
gates, data governance and the LLM conditions live in
[../ai-capabilities/ai-implementation-roadmap.md](../ai-capabilities/ai-implementation-roadmap.md)
(abbreviated **AIR**). They are referenced here, not repeated.

**Owner request:** "Include a clear assessment of what intelligence exists
today, what requires additional data, and what genuinely requires machine
learning, an SLM or an LLM. Ensure the roadmap includes learning from
approved administrator decisions, discovering previously undefined
relationships, recurring failure patterns, predictive analytics and
natural-language interaction."

**Superseding note (Owner direction, 2026-12-24).** Every history period in
this note ("90 days", "8–12 weeks", "12 weeks") is **what improves accuracy,
never a prerequisite**.
- Operational analysis runs from day one on any analysis window, using
  knowledge (contracts §3.6).
- Statistical and ML tiers run on whatever history exists.
- Minimum *counts* (for example n ≥ 10 records over ≥ 5 days) decide only
  whether a rate or a confidence is **shown**. They never decide whether
  analysis runs.
- The validation gates are unchanged.
- Retention is a separate governance decision.

**Vocabulary** (AIR §1 tiers, in the Owner's four categories):
- RULE-BASED = T1;
- STATISTICAL = T2: counts, rates, baselines, lift, with no learned model;
- MACHINE LEARNING = T3: parameters fitted on data;
- GENERATIVE AI = T4 (local SLM) and T5 (LLM).

**Honesty rule used throughout.** A capability is listed under ML, SLM or LLM
only if rules and statistics **cannot** do it, with the reason stated. Where
a capability is often marketed as "AI" but is really statistics, this note
says so.

---

## 1. Three columns of honesty

| Capability | EXISTS TODAY (rules or statistics, file:line) | NEEDS ADDITIONAL DATA ONLY (still rules or statistics) | GENUINELY NEEDS ML / SLM / LLM |
|---|---|---|---|
| Duplicate and cross-source grouping | Yes, rules: `src/cmon/grouping.py:221`, `:251`. Exact on all baseline datasets with no knowledge base (`noise-baseline/baseline.md` §4). | — | **No.** |
| Episodes and flapping | Yes, rules: `src/cmon/lifecycle.py:195`, `:285`–`308` (60 min before `as_of`) | A historical flap count needs a **rule decision** (P2-5), not data | **No.** |
| Recurring failure patterns | Within a shift: episodes, PI-1 (`src/cmon/intelligence.py:561`), T8 after approval (`src/cmon/followup.py`) | Multi-day and periodic recurrence ("every Monday 02:00") is **statistics**: per-key counts, rates, periodicity and change-points. It needs the **alert archive**, at least 90 days per country. | **Only** for grouping differently worded, cross-resource sequences that no dictionary condition unites (clustering and sequence mining, T3). Rules plus dictionary conditions should be tried first. |
| Time-based correlation without a knowledge base | Partly. Unmapped alerts are never linked (`src/cmon/correlation.py:254`–`255`); concurrent ones are named in M1 (`src/cmon/intelligence.py:1481`–`1486`). | A display-only "co-occurred within W" line is a **rule decision**. Repeated co-occurrence strength (lift, n of m) is **statistics** over the archive. | **No.** |
| Architecture-aware correlation | Yes, rules: `src/cmon/correlation.py:233`–`275`. Function-agnostic today (VA §1). | **Flows** (K-2) for function scope (VA-1, VA-2); optional flow links (VA-13) | **No.** |
| Probable root-cause ranking | Yes, rules F1–F7 with printed points: `src/cmon/correlation.py:489`–`563` | Flows, dictionary cause hints, and a second source improve it **without** any model | **Only** for *learning the weights* from outcomes (learning-to-rank, T3). Fitting parameters to confirmed causes is what ML is. It is justified only if it beats the fixed weights on the harness and on unseen scenarios. Needs at least 30 approved `root_cause` records (AIR §5). |
| Customer and business impact | Yes, evidence-gated: `src/cmon/intelligence.py:1205`. Stays UNKNOWN without a named field. | Impact fields sent by tools; services and flows in the knowledge base | **Never** by model. Impact must not be inferred (CLAUDE.md hard rule). |
| Missing knowledge and confidence | Yes, rules: M1–M11 (`src/cmon/intelligence.py:1468`–`1580`); confidence wording (`src/cmon/correlation.py:459`–`476`) | Completeness report and relationship status (VA §2.3) | **No.** |
| Escalation recommendation | Yes, Rules 1–4 and 1R (`src/cmon/briefing.py:6`–`12`, `:149`) | — | **Never.** Rules decide (ADR-001). |
| Monitoring blind spots (MC checks) | Incident time only: M2 and M3 (`src/cmon/intelligence.py:1491`–`1523`) | Estate-wide MC-1 to MC-15 are **rules and statistics**. They need **Defined Alerts** exports, **inventory identity** (K-7a) and the **archive** (90 days for behavioural checks). | **Only** for discovering *kinds* of gap nobody wrote a rule for (MI AD-1, AD-7, AD-8; T3). Needs at least 200 MI verdicts (AIR §5). |
| Threshold appropriateness (noisy or silent definitions) | No | **Statistics**: alert rates, recovery-within-minutes shares, percentiles. Needs the archive, plus metric values where tools send them (M-4/M-6 deferred). | **No.** "AI threshold tuning" is statistics here. |
| Anomaly detection | No | **Statistics**: robust baselines (median/MAD), change-point tests per key. Needs 8–12 weeks of archive. | **Only** for multivariate anomalies across many signals at once (T3). Single-series "AI anomaly detection" is statistics. |
| Learning from approved decisions | Recorded, not learned. The ledger (`src/cmon/ledger.py`) reserves feedback actions (`:42`–`54`); the follow-up comparator exists (`src/cmon/followup.py`). | **Rules:** approved, versioned changes to dictionaries, aliases, thresholds and the catalogue (ADR-008) are the main learning, and that is not ML. **Statistics:** override and "call needed" rates per pattern. Needs **feedback volume** (B-11 capture). | **Only** for models that generalise from decisions to unseen cases, such as a learned non-actionable or priority score or ranking (T3). Needs at least 200 confirmed situations, or at least 50 approved records (AIR §5). |
| Discovering undefined relationships | No. MISSING gaps are visible through M1 and M2. | **Rules:** import from structured architecture tables. **Statistics:** co-occurrence lift, shared hostname or IP, Defined Alert targets, all as INFERRED proposals. Needs the archive (12 weeks) and the inventory. | **ML** to combine many weak signals into one link score (link prediction, SR-1; at least 50 decided proposals). **SLM** to read **free-text or diagram-described** architecture documents (language understanding is the task). |
| Predictive analytics | No | **Statistics**: precursor rules ("A preceded B within 30 min in 8 of 10 cases; base rate 5 %"), recurrence hazard (Poisson), trend extrapolation on value-bearing alerts. Needs 8–12 weeks of archive and **logged, scored predictions** before anything is shown. | **ML** (boosted or hazard models, SR-4) only if it beats the statistical precursors on logged outcomes. Much of what is marketed as "predictive AI" is the statistics column. |
| Potentially non-actionable label | No (Rule 4 NO ACTION only) | **Statistics**: counts over the archive and approved feedback (VA-10, NB P2-6), after a rule decision | **ML** only for a learned version (T3) after enough labels |
| Classifying unmatched alert titles | Tokens and dictionary conditions (`src/cmon/classify.py:82`–`118`); M7 when nothing matches | More dictionary conditions and synonyms; CMON Dictionary terminology | **ML** (small embeddings) for *semantic* similarity of differently worded titles. Output is dictionary **proposals** only, never automatic matches. |
| Knowledge-source intake | No | Structured spreadsheets and tables: **rules** (mapping templates, TA §2a) | **SLM** for free text and narrative documents. Output is proposals with section citations. |
| Natural-language Q&A | No | **Rules:** fixed question types answered from report fields (AS-0, K-4). **Statistics:** lexical retrieval K1, returning cited passages without generating text. | **SLM** for free-form questions and grounded, cited answers. Understanding and generating language is the task itself. |
| Narrative summaries | Rule templates: `src/cmon/briefing.py:266`; the text report in `src/cmon/intelligence.py` | — | **SLM** only for fluent prose. Correctness never depends on it; output is checked against the facts (`check_draft`, AIR §1). |
| Noise and value metrics | Yes: `src/cmon/metrics.py:102`; totals line `src/cmon/intelligence.py:1704` | Operational baseline (D10) | **No.** |
| **LLM** (T5), any capability | — | — | **Not planned.** It is revisited only under the four AIR §1 conditions, all of which must hold: an SLM fails its gate after retrieval improvements; value is shown on synthetic data; the bank approves on-premises GPU hosting; and the guardrails are unchanged. **External or cloud LLMs: never.** |

**Reading the table:**
- Most of the remaining value comes from **data, not models**: the alert
  archive, flows, Defined Alerts, inventory identity and feedback volume.
- ML is genuinely needed in **six** places:
  - learned ranking;
  - learned non-actionable and priority scores;
  - link prediction;
  - multivariate anomaly detection;
  - cross-wording pattern clustering;
  - discovering monitoring gaps of kinds nobody wrote a rule for.
- An SLM is genuinely needed in **four** places:
  - free-text knowledge intake;
  - relationship extraction from documents;
  - free-form Q&A;
  - fluent narrative.

---

## 2. Roadmap lanes for the five named capabilities

**Shared definitions for all five lanes:**
- **Phases** are those of AIR §2:
  - A: now, rules plus statistics on synthetic data;
  - B: ML and SLM in shadow on synthetic data, after IC-1 and SDN-5;
  - C: shadow on real data in the pilot, after D7 / SDN-9 for any model on
    real data;
  - D: gated display.
- **"Archive"** means the per-country alert archive (TA §2a). Nothing
  history-based can start on real data before it exists.
- **Gate G**, required before anything at stage 2 or higher is shown to
  users:
  1. Lara's **planted** scenarios pass.
  2. Lara's **sealed, independent, unseen** scenarios pass, used once. At
     least 20 per capability family. Proposed thresholds: incremental recall
     at least 0.70 and precision at least 0.80, with negative controls (AIR
     §6).
  3. **Shadow** on real data in Phase C, with logs scored.
  4. **Owner approval** per capability.
  5. **Decisions byte-identical** with the capability on and off (BA AC-C2).
- **Never**, at any stage:
  - a model changes a recommendation, tier, severity or escalation (SD-1);
  - a model changes monitoring configuration;
  - a model writes approved knowledge. Models write proposals only.

### (a) Learning from approved administrator decisions

| Stage | Technique | Data prerequisite (minimum) | Gate | What the user sees | Earliest |
|---|---|---|---|---|---|
| 0, exists | Rules: every decision recorded in the hash-chained ledger | — | — | Decision history per incident | Now |
| 1 | Rules: feedback captured as structured records (B-11, MI §2.5). An approved feedback item becomes a **versioned knowledge change** (ADR-008), for example a new dictionary condition, an alias or a threshold standard. | Feedback capture built | Three-role approval; regression harness | "This condition was added from feedback F-…, approved on …" | Phase A |
| 2 | Statistics: per-pattern outcome rates (overrides, "call needed", accepted or rejected cause), always with n shown | Archive; proposed **at least 10 approved records per pattern** before display; 3 months of pilot | G | Context line: "In 9 of 10 approved records analysts downgraded this pattern" (INFERRED) | Phase C |
| 3 | ML: learning-to-rank for candidates (SR-6); learned non-actionable or priority score | **At least 50 approved records and at least 30 `root_cause` records** (SR-6); **at least 200 confirmed situations** (ranking weights) | G; it must beat the fixed F1–F7 weights | Alternative ordering shown *beside* the rule ranking, with feature contributions | Phase B (synthetic), D (display) |
| SLM | Not needed | — | — | — | — |

### (b) Discovering previously undefined relationships

| Stage | Technique | Data prerequisite (minimum) | Gate | What the user sees | Earliest |
|---|---|---|---|---|---|
| 1 | Rules: deterministic import of **structured** architecture tables into proposals; MISSING detection (component with no edges, unmapped alerting resource) | Architecture documents in table form (BQ-28) | Three-role approval (in bulk per document, BQ-34) | "Imported from ARCH-…, §4.1: awaiting validation"; "fraud01 has no DOCUMENTED relationships" | Phase A |
| 2 | Statistics: co-occurrence lift between components, shared hostname or IP, Defined Alert targets, location mapping. All are INFERRED proposals. | Archive, **at least 12 weeks**; inventory identity (K-7a) | G; precision first. Planted undocumented edges in the unseen set. | "Suggested: xfer01 → fraud01; co-occurred in 14 of 16 episodes, lift 9.2; not used until approved" | Phase A (synthetic), C (real) |
| 3 | ML: link prediction combining graph and co-occurrence features (SR-1) | **At least 50 approved or rejected proposals** from stage 2; 12 weeks of alerts | G | One link score with the contributing signals; still a proposal | Phase B / D |
| SLM | Extraction from **free-text** architecture documents into proposals, each citing document and section | Approved document set; D7 hosting for real documents | G, plus citation 100 % and no proposal without a source span | "Proposed from ARCH-…, §3.2, sentence 4" | Phase B (synthetic), C (real) |

**Approved relationships enter the catalogue as DOCUMENTED. Only then do
rules use them.**

### (c) Recurring failure patterns

| Stage | Technique | Data prerequisite (minimum) | Gate | What the user sees | Earliest |
|---|---|---|---|---|---|
| 0, exists | Rules: episodes, flapping (60 min), PI-1 watch, T8 after approval | — | — | Flapping marker; recurrence note in the situation | Now |
| 1 | Rules (decisions P2-5, P2-7): historical flap count; cross-episode repetition summary per run | Rule decisions only | Harness; Owner | "Same key recurred in 4 episodes this shift" | Phase A |
| 2 | Statistics: multi-day recurrence per key (rate, periodicity by hour and weekday, change-point); same condition across resources | Archive, **at least 90 days**; change calendar (KB P3) to exclude planned work | G | "Disk full on xa-…: recurs Mondays 02:00, in 11 of 12 weeks" (INFERRED) | Phase A (synthetic), C (real) |
| 3 | ML: clustering and sequence mining across differently worded episodes (SR-3) | **90 days of episodes** | G | Pattern families, with member examples; owner may name them | Phase B / D |
| SLM | Optional draft name or description for a cluster | Stage 3 | G (`check_draft`) | Draft label marked SLM | Phase B / D |

### (d) Predictive analytics

| Stage | Technique | Data prerequisite (minimum) | Gate | What the user sees | Earliest |
|---|---|---|---|---|---|
| 0, exists | Rules: PI-1 recurrence watch against the approved T8 threshold (`src/cmon/intelligence.py:477`). Statistics: PI-2 recurrence outlook, an INFERRED forecast from the key's episode history (`src/cmon/intelligence.py:522`–`557`). PI-2 is built but **hidden from analysts** until Lara's accuracy gate passes (SDN-11). | Episode history inside the run (archive for real depth) | SDN-11 accuracy gate | PI-1 note in the situation. PI-2: nothing until SDN-11. | Now |
| 1 | No further rules planned. Escalation stays reactive. | — | — | — | — |
| 2 | Statistics: precursor mining (lead time, support, lift against base rate), recurrence hazard, trend extrapolation on value-bearing alerts | Archive, **8–12 weeks**; predictions **logged and scored** in shadow before display | G, plus measured lead time and precision from the logged predictions | "Early warning (INFERRED): A usually precedes B within 30 min (8 of 10; base rate 5 %)". **Never** delays or replaces escalation. | Phase C (shown in Phase D) |
| 3 | ML: boosted or hazard models (SR-4), self-labelled by observed recurrence | **8–12 weeks**, with outcomes scored | G; must beat stage 2 on the logged outcomes | Risk score with contributing factors | Phase B (synthetic), D |
| SLM | Not needed | — | — | — | — |

### (e) Natural-language interaction

| Stage | Technique | Data prerequisite (minimum) | Gate | What the user sees | Earliest |
|---|---|---|---|---|---|
| 1 | Rules: fixed question types answered from report fields (AS-0, K-4), for example "What affects APP-XA-MB now?" | Report fields | AS-0 answers match report fields 100 % | Answers with links to evidence | Phase A |
| 2 | Statistics: lexical retrieval K1 over knowledge text, runbooks and reports. Cited passages, no generated text. | Approved knowledge text; Lara's Q&A set, **at least 100** questions | recall@5 baseline | Ranked cited passages | Phase A |
| 3 | ML: small embeddings (A1) for semantic retrieval | As stage 2 | Must beat K1 recall@5 by the margin agreed in advance (K-6) | Better passage ranking | Phase B |
| SLM | Grounded Q&A and summaries over CMON's own results and knowledge. Retrieval only; **no fine-tuning on bank data**. | D7 hosting for real data; SDN-5 for synthetic | G, plus citations 100 %, value fidelity 100 %, injection suite 100 %, refusal at least 95 % (AIR §6) | A "CMON Assistant" answer with citations, labelled SLM. It never decides and never changes configuration. | Phase B (synthetic shadow), C (real shadow), D (display) |
| LLM | **Not planned.** Revisit only under the AIR §1 conditions. External never. | — | — | — | — |

---

## 3. Summary for the Owner

- **Exists today:** rule-based deduplication, episodes, flapping, topology
  correlation, explainable cause ranking, evidence-gated impact, missing
  knowledge reporting, escalation rules and audit. None of it is ML.
- **Needs data only:**
  - multi-day recurrence;
  - monitoring blind spots;
  - threshold review;
  - anomaly baselines;
  - relationship proposals by co-occurrence;
  - precursor-based prediction;
  - outcome-rate learning.

  The key data items are the **alert archive** (first priority), **flows**,
  **Defined Alerts**, **inventory identity** and **feedback volume**.
- **Genuinely needs ML:** six capabilities, all shadow first, all needing
  labels or history.
- **Genuinely needs an SLM:** four language tasks, all needing D7 hosting for
  real data.
- **LLM:** not planned; external never.

*Adam (Lead AI Architect), 2026-12-23. Assessment only; no implementation.
If it isn't in an ADR, it wasn't decided.*
