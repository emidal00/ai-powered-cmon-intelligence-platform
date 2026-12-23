# CMON AI capability assessment: SR-1 to SR-6

Owner of this document: Adam (Lead AI Architect), working with Abd (Business
Analyst).

**Status: ASSESSMENT AND ARCHITECTURE PLANNING ONLY.**
- No model, no infrastructure and no code is introduced.
- Nothing here is approved scope until the Owner reviews it.

> **Superseded in part (2026-12-23):**
> - Phasing, workstreams and the knowledge graph:
>   [revised-architecture.md](revised-architecture.md).
> - Tiers, hosting, training data, evaluation, audit trail and drift:
>   [ai-implementation-roadmap.md](ai-implementation-roadmap.md).
>
> The per-SR analysis below still applies.

**Split of the work** (agreed brief from Zain):

| Part | Where |
|---|---|
| Business use cases, business value, operator-side data and feedback fields, operator acceptance criteria | Abd, in [business-view.md](business-view.md) |
| Technology, algorithms, integration, security, phasing, technical accuracy gates | Adam, in this file |

Where this file says "Abd §SR-n", the operator-facing detail lives in his
file, and the two files are meant to be read together.

**Source of the requirements:** sponsor-decisions.md, row SR-1 to SR-6
(2026-12-22).

**Constraints from the Owner, verbatim:**
- "All capabilities should operate within the bank's controlled environment,
  with no external AI data processing."
- "Preserve human oversight, explainability and approved escalation rules."
- "Assessment and architecture planning only at this stage."

**Existing material is reused, not restated.** It is cited by section:
- [intelligence-roadmap.md](../intelligence-roadmap.md) §0–7, including
  SDN-1 to SDN-10;
- SDN-11 / PI-2 (decided);
- [local-slm-integration-alternatives.md](../local-slm-integration-alternatives.md);
- ADR-001, ADR-007 and ADR-008;
- the knowledge-base assessment in [../kb-domains/](../kb-domains/),
  especially [architecture-addendum.md](../kb-domains/architecture-addendum.md)
  §2 (feedback structure) and §4 (redundancy).

All `path:line` citations refer to the current branch head.

---

## 0. Ground rules every capability keeps

These are intelligence-roadmap.md §0, restated as one rule set:

1. **Rules decide, models assist (ADR-001).** None of SR-1 to SR-6 may set
   any of the following:
   - grouping or group IDs;
   - event type or recovery status;
   - Rules 1–4 and 1R;
   - review tier, equivalence class or the SD-10 limits;
   - follow-up triggers;
   - root-cause rank;
   - customer impact;
   - ownership verification;
   - any workflow transition.

   AI output is an **INFERRED** statement that cites evidence. It has a
   deterministic fallback.
2. **Escalation is never delayed (SD-1).** No AI step sits between an alert
   and the administrator-call recommendation. A model being down, slow or
   unsure changes nothing on that path.
3. **Learning only from validated data (ADR-008).** The cycle is: propose
   offline, owner validates, an independent person approves, a versioned
   artefact is produced, and the system can roll back by pinning the previous
   version.
   - No online learning.
   - No training on the system's own unvalidated output.
4. **On premise, per country.** Data, indexes, features and models are
   partitioned by country (ADR-013). No external processing of any kind.
5. **Shadow first, then gate.** Every AI capability first runs hidden, and its
   output is logged and scored. It is shown to analysts only after it beats
   its deterministic baseline on **Lara's independent ground truth**, and only
   with the Owner's approval. This is the same pattern the Owner approved for
   PI-2 (SDN-11).
6. **Explainable by construction.** Each output names its inputs, its version
   and a human-readable reason, for example: "similar to INC-… (shared
   condition, same application)".
7. **Synthetic until D7 / SDN-9.** Any model on real data needs D7.

---

## 1. Summary

| SR | Capability | IMPLEMENTED today (deterministic) | MISSING | HOW (phase: see §9) | Baseline that AI must beat | First gate |
|---|---|---|---|---|---|---|
| SR-1 | Correlation and discovery of undefined relationships | Grouping, topology situations L1–L3, aliases, F1–F7 ranking, dependency graph | Discovering relationships **not** in the catalogue; learned weights | A: offline co-occurrence miner, giving catalogue proposals. B: lagged-dependency and link-prediction models on synthetic data. D: C4/C5 | Topology rules today, plus the co-occurrence lift miner | Harness pair precision ≥ 0.95, not lower than today; planted-edge recovery |
| SR-2 | Continuous learning from validated feedback | Ledger with decisions, overrides, accepted/rejected correlations, calls and follow-ups; feedback actions reserved; versioned approved reference data | Feedback capture (B-11), proposal miner (C4), replay harness on ledgers, model registry | P0: capture feedback. A: miner and replay, with no model. B: learned weights on synthetic ledgers | Hand-set weights and counts | Replay diff, four-eyes approval, Lara's truth |
| SR-3 | Recurring failure patterns | Repeat grouping, episodes, T8 recurrence trigger, PI-1 recurrence watch | Cross-resource, periodic and sequence patterns; episode clustering | A: statistical periodicity and cross-resource counts. B: sequence mining and clustering | Per-key counts and hour-of-week histogram | Planted-pattern recall and precision |
| SR-4 | Predictive and proactive detection | PI-2 Poisson outlook (hidden, SDN-11), Brier and calibration checker, planted-history generator | Precursor rules (P3), volume anomaly (AH-3), capacity (P2, no metrics) | A: AH-3 robust baselines. B: P3 mining; boosted-tree and hazard models compared with Poisson. P2 after SDN-7 | `naive_recent`, then P1-poisson v1 | Brier below baseline on 20 or more seeds; Lara's gate (SDN-11) |
| SR-5 | Natural-language understanding of knowledge and documentation | Deterministic dictionary and phrase matching, forbidden-phrase check; no model | Document corpus (B-10), retrieval, local SLM | A: K1 keyword retrieval and AS-0. B: local embeddings (A1) and SLM drafting and Q&A (A2/A4) on synthetic data. C: real data only after D7 | K1 (BM25 plus condition ID) and AS-0 | Citations 100 %, value fidelity 100 %, injection suite 100 % |
| SR-6 | Historical similarity and probable root cause | F1–F7 rank, why-not, root-cause statements, decision snapshots | Similar-case retrieval (K1 over R-DH, SDN-4), confirmed causes, learned ranking | P0: capture confirmed causes (SR-2). A: K1 case similarity. B: embeddings and learning-to-rank shadow. D: C5 | Rule rank (F1–F7) and K1 similarity | Precision@1 not lower; similar-case recall@5 |

**Reading the table.**
- **What exists:** the deterministic core and the audit trail. These are the
  foundations every SR needs.
- **What is missing everywhere:** validated outcome labels, which is SR-2.
  This is why §8 puts data capture first.

---

## 2. SR-1: Intelligent correlation and discovery of previously undefined relationships

**Use cases.** Abd §SR-1.

Technical example on synthetic XA data: `mb-api-02` and `mb-cache-03` raise
problems within 90 s of each other in 14 of 16 episodes over 6 weeks, but the
catalogue has no edge between them. CMON proposes "possible undocumented
dependency `mb-api-02 → mb-cache-03`". The catalogue owner validates the
proposal, an independent person approves it, and it becomes a catalogue edge
in the next version.

**IMPLEMENTED**
| What | Where |
|---|---|
| Same-condition grouping, per country | `src/cmon/grouping.py:221`, `src/cmon/classify.py:121` |
| Topology situations L1–L3 | `src/cmon/correlation.py:233` |
| Ranking features F1–F7, why-not, shared infrastructure | `src/cmon/correlation.py:386`, `:489`, `:701`, `:730` |
| Cross-source aliases (C2) | `src/cmon/reference.py:1522`, `:1569` |
| Concurrent **unmapped** groups: the raw signal for discovery | `src/cmon/correlation.py:207` |
| Dependency graph | `src/cmon/intelligence.py:604` |
| Pair precision and recall gate | `tests/eval/harness.py:113`, `:211` |

**MISSING**
- Any way to find relationships the catalogue does not hold.
- Learned feature weights (D18 is open).
- Lag profiles (C3).

**HOW**
1. **Baseline, statistical, Phase A.**
   - An offline miner works per country over approved episode history.
   - For every component pair it computes a lagged co-occurrence count, a
     lift, and a one-sided test against the base rate.
   - A pair qualifies at a minimum support of 10 co-occurrences, a minimum
     lift and a lag spread consistent with one direction.
   - Output is a **catalogue proposal file**, citing episode IDs.
   - Alias candidates come from the same miner (C2/A4): two names that always
     co-occur on one host.
2. **AI, Phase B, synthetic.**
   - Lagged dependency tests (Granger-style on event counts, transfer entropy)
     for direction.
   - Graph link prediction over the catalogue graph plus co-occurrence
     features, for example node2vec-style embeddings or logistic regression on
     graph features. The output is a ranked list of candidate edges.
   - Learned F-weights (C4) and a calibrated score next to the rules (C5).
3. **Runtime rule.** A discovered relationship **never** links alerts until it
   is approved into the catalogue. Before that it may appear only as an
   INFERRED note: "co-occurs often with X (proposal P-…, not in catalogue)".
   That note is display-only and gated like PI-2.

**Data to collect now**
- Retain raw alerts and heartbeats with all attributes (D14).
- Already in the ledger: `correlation_rejected` reasons and accepted
  correlations (`src/cmon/workflow.py:1575`), and the candidate snapshot with
  reference versions.
- Add a **coded** reason to the R14 removal, next to the free text. This needs
  the Owner's approval as a small form change.

**Accuracy**
- The B-20 generator plants **hidden edges**, real in the simulation but
  removed from the catalogue.
- Measures:
  - discovered-edge precision ≥ 0.8 and recall ≥ 0.6 at the approved support;
  - harness pair precision ≥ 0.95, and never lower than today;
  - zero cross-country pairs.
- Lara owns the hidden-edge truth.

**Dependencies:** SR-2 (validated situations), B-20, D14, D18.

---

## 3. SR-2: Continuous learning from validated feedback and confirmed outcomes

**Use cases and operator fields.** Abd §SR-2. The data structure is the
knowledge-base addendum §2 (`cmon.feedback/1`), reused here unchanged.

**IMPLEMENTED**
| What | Where |
|---|---|
| Append-only per-country hash chain; feedback actions **reserved** | `src/cmon/ledger.py:42`–`54`, `:145`, `:234` |
| Override direction and justification on submit | `src/cmon/workflow.py:107`, `:952` |
| Correlation rejection with reason (R14) | `src/cmon/workflow.py:1575` |
| Call recorded; external ITSM reference | `src/cmon/workflow.py:1054`, `:1076` |
| Independence check (four-eyes, SD-9) | `src/cmon/workflow.py:246` |
| Follow-up after a reference-data change | `src/cmon/followup.py:416` |
| Versioned, hash-pinned approved reference data | `src/cmon/reference.py` (`versions()`, approval-status check) |

**MISSING**
- The feedback form and record (B-11).
- Coded outcomes: confirmed incident, actual root cause, false positive,
  resolution effectiveness, call needed (D9).
- The offline proposal miner (C4).
- A replay harness over real ledgers.
- A model registry.

**HOW: the learning loop. It is a batch loop, not online.**
1. **P0 Capture.** Feedback is recorded as `feedback_submitted`, validated by
   the owner team as `feedback_validated`, and approved by a third person as
   `feedback_approved`.
2. **A Mine.** On a schedule, per country (monthly is proposed), approved
   records and approved feedback are turned into **proposals**, each citing its
   record IDs. Possible proposals:
   - weights;
   - edges and aliases (SR-1);
   - lag profiles (C3);
   - precursor rules (SR-4);
   - dictionary and false-positive notes (KB addendum §1).
3. **A Replay.** Past weeks are re-run under the proposal. A diff shows every
   group, situation, rank and statement that would change.
4. **Approve.** Owner validation and independent approval (D8), with the
   replay diff and Lara's gate result attached. The approved proposal becomes
   a new version.
5. **Rollback.** Pin the previous version. Every report cites the versions it
   used, so any past output can be replayed.

**Algorithms**
- **Baseline:** counting and Beta-binomial updating. Example: the
  false-positive share per `(resource_id, condition_key)`.
- **Phase B:** regularised logistic regression over F1–F8 for the C4 weights.
  It is still printed as a weights table, so it stays explainable.
- **Later:** active learning to pick which records to ask feedback on.

**Guards against learning habits instead of truth**
- The unchanged-acceptance rate is reported to approvers.
- Records where the analyst simply accepted the system's suggestion are
  weighted, or held out.
- A record approved by the same person who later validates its feedback is
  excluded.
- The system's own INFERRED output is never used as a label.

**Accuracy:** the replay shows no regression on Lara's truth set, and the
negative controls are 100 % unchanged (validation-scenarios §(c), §(d)).

**Dependencies**
- B-11 (Owner approval: a workflow addition).
- D8 (who the independent approver is).
- D9 (definition of an unnecessary call).
- D14 (retention).
- PR-01 and PR-02, which turn typed names into real identities before any
  pilot.

---

## 4. SR-3: Automatic identification of recurring failure patterns

**Use cases.** Abd §SR-3.

Technical examples:
- "`db_connection_pool` on any XA mobile-banking DB recurs every Monday
  02:00–02:30 (batch window): 7 of the last 8 weeks."
- "Storage latency WARNING, then app timeout within 10 min: 9 occurrences in
  60 days."

**IMPLEMENTED**
| What | Where |
|---|---|
| Repeats grouped into one group | `src/cmon/grouping.py:221` |
| Episodes per resource and condition | `src/cmon/lifecycle.py:195` |
| T8 recurrence trigger | `src/cmon/followup.py:337` |
| PI-1 recurrence watch; episode start index | `src/cmon/intelligence.py:561`, `:507` |
| Planted-history generator | `src/cmon/synthetic.py:202` |

**MISSING**
- Patterns that span **resources**, for example the same condition on many
  components of one class.
- **Periodic** patterns.
- **Sequence** patterns (A then B).
- Clustering of past episodes into "known failure modes".

**HOW**
- **Baseline, Phase A, statistical, DERIVED.**
  - Hour-of-week histograms per `(application, condition_key)`, using AH-3
    median and MAD.
  - Periodicity via autocorrelation of daily counts.
  - Cross-resource counts per `(component class, condition_key)`.
  - Output: a "recurring pattern" card citing episode IDs, and a proposed
    known-error entry for the Alert Dictionary.
- **AI, Phase B.**
  - Sequential episode mining (WINEPI/MINEPI-style, or PrefixSpan) with
    minimum support and a lag window. This is shared with P3.
  - Density clustering (HDBSCAN) of episode feature vectors: condition,
    component class, duration, time of week, neighbours.
  - A cluster becomes a named failure-mode **proposal** only after owner
    approval.

**Data to collect now:** episode history with resolution outcome and
maintenance windows (C1). Maintenance windows are needed so planned work is
not learned as a "pattern".

**Accuracy:**
- The generator plants periodic and sequence patterns.
- Targets: recall ≥ 0.8 and precision ≥ 0.9 at the approved support.
- Planted noise only (EOL-only noise, random repeats) must yield **no**
  pattern.

**Dependencies:** AH-3 (8 weeks or more of history), SR-2 for named failure
modes, C1 maintenance windows.

---

## 5. SR-4: Predictive intelligence and proactive incident detection

**Use cases.** Abd §SR-4. Proactive here means **shown earlier to the
analyst**, never paging. CMON sends nothing (SD-5).

**IMPLEMENTED**
| What | Where |
|---|---|
| PI-2 recurrence outlook (P1-poisson v1), computed but hidden | `src/cmon/intelligence.py:521`, `:476` |
| Brier score and calibration checker over 20 seeds | `tests/eval/forecast_check.py:24`, `:49`, `:54` |

**MISSING**
- Logging of each hidden prediction with its `as_of`, so it can be scored
  against what happened.
- P3 precursor rules.
- AH-3 volume anomaly.
- P2 capacity, which needs metrics CMON does not collect (SDN-7).

**HOW**
| Step | Phase | Method | Must beat |
|---|---|---|---|
| Volume anomaly (AH-3) | A | Robust z-score against the hour-of-week median and MAD | — (this is the baseline) |
| P1 improvements | B | Negative binomial with seasonality; gradient-boosted trees on count features; hazard (survival) model for time to next episode | `naive_recent`, then P1-poisson v1 |
| P3 early warning | B → D | Precursor rules from SR-3 sequence mining, approved as reference data, matched deterministically at run time | Base rate of the target condition |
| P2 capacity | After SDN-7 | Theil–Sen trend or seasonal ETS with a prediction interval of the time to threshold | Linear extrapolation |
| Multivariate anomaly | D, only if justified | Seasonal decomposition, then isolation forest | AH-3 robust z |

**Display**
- Its own panel, labelled INFERRED, with the base rate and version, as in
  PI-2.
- Never on the executive view (SDN-11).
- Never changes a recommendation, tier or trigger.

**Accuracy**
- Brier score below the baseline on 20 or more seeds, and calibration within
  bins.
- For P3: precision and recall per rule, median lead time, and false warnings
  per week.
- A rule is retired below its approved floor.

**Dependencies:** prediction logging (P0), SR-3, SDN-7 for P2, and 8–12 weeks
of history.

---

## 6. SR-5: Natural-language understanding of enterprise knowledge and technical documentation

**Use cases.** Abd §SR-5. Examples: "What does `ORA-xxxx pool exhausted` mean
on this DB, and what is the runbook?", a situation narrative for handover, and
drafting dictionary entries.

**IMPLEMENTED (deterministic, no model)**
| What | Where |
|---|---|
| Dictionary parsing; vocabulary merge | `src/cmon/reference.py:752`, `:854` |
| Phrase matching; condition classification | `src/cmon/similarity.py:100`, `src/cmon/classify.py:82` |
| Forbidden-phrase check (impact and root-cause claims) | `src/cmon/intelligence.py:1920` |
| No-network test for the core | `tests/test_briefing.py:240`, `tests/test_intelligence.py:427` |

**MISSING**
- The R-KB corpus of approved runbooks and known errors (B-10), plus the
  knowledge-base domain text.
- Retrieval.
- The `Drafter` and `Retriever` packages.
- Any local model.

**HOW**
This is intelligence-roadmap.md §3 and
local-slm-integration-alternatives.md, unchanged.
- **Phase A:** K1 retrieval (BM25 plus condition-ID match, printed score),
  and AS-0.
- **Phase B, synthetic, SDN-5:**
  - local sentence embeddings (A1), which must beat K1;
  - a 1–8B quantised SLM on CPU (D-a) for A4 (dictionary and alias drafts),
    A2 (cited narrative) and Q&A;
  - A3 (condition suggestion) later.
- **Corpus rules:**
  - only approved, versioned items;
  - chunks keep `{corpus, item_id, version, country}`;
  - one index per country;
  - the access filter runs before ranking.
- **Guardrails:** roadmap §3.4. Citations are required, values are checked
  against the report, impact text is copied and never generated, alert text is
  delimited as untrusted, and there is a template fallback.

**Accuracy:** roadmap §3.5 targets:
- citation validity 100 %;
- value fidelity 100 %;
- prompt-injection suite 100 %;
- correct refusal ≥ 95 %;
- A1 must beat K1 by a margin agreed in advance;
- A2 must be rated better than AS-0.

**Dependencies:**
- B-10 and the knowledge-base domains (the corpus);
- SDN-3 and SDN-5;
- D7 / SDN-9 and PR-09 for any real data.

---

## 7. SR-6: Historical incident similarity and probable root cause recommendations

**Use cases.** Abd §SR-6. Technical example: "In 7 of 9 approved XA cases with
this condition pattern on mobile banking, the confirmed cause was the shared
storage pool (INC-…, INC-…)". This is shown next to the rule rank, labelled
INFERRED.

**IMPLEMENTED**
| What | Where |
|---|---|
| Probable root-cause rank (F1–F7) | `src/cmon/correlation.py:386`, `:489` |
| Why-not statements | `src/cmon/correlation.py:701` |
| Root-cause statements | `src/cmon/intelligence.py:1273` |
| Decision snapshot per record, with reference versions: the case base | `src/cmon/intelligence.py:1762` |

**MISSING**
- Confirmed root causes (SR-2).
- Similar-case retrieval over decision history (R-DH, SDN-4 pseudonymised).
- A learned ranking.

**HOW**
- **Phase A, deterministic K1 case similarity.** A weighted overlap on:
  - condition keys;
  - application and component class;
  - dependency path shape;
  - category and severity profile.

  The score is printed per factor, and the top 5 cases are listed with their
  confirmed cause.
- **Phase B.**
  - Local embeddings of the case summary (A1), which must beat K1.
  - Learning-to-rank (gradient-boosted ranker) that combines F1–F7, K1 and
    historical cause frequency.
  - Both run in **shadow**: logged, scored, and not shown.
- **Phase D.** C5 is shown next to the rule rank only if it beats the rule
  rank on Lara's truth and the Owner approves. The rule rank stays the
  recorded rank.

**Accuracy**
- Precision@1 and @3 of the combined recommendation, which must not be lower
  than the rule rank (Lara: ≥ 0.85 and ≥ 0.95).
- Similar-case recall@5 on planted repeats.
- Reported per case family.

**Dependencies:** SR-2 (confirmed causes, 200 or more per country for C5),
SDN-4, SR-5 (shared retrieval).

---

## 8. Cross-cutting architecture

### 8.1 Data to start recording now (P0)

Without this data no SR can be trained or measured later.

| # | Record | Status | Feeds |
|---|---|---|---|
| D-1 | Raw alerts and heartbeats, all attributes, per country, for the retention period | Prototype keeps files; retention is D14 | SR-1, SR-3, SR-4 |
| D-2 | Decision snapshot with reference versions | **Built** (`candidates_snapshot`, `src/cmon/intelligence.py:1762`) | SR-2, SR-6 |
| D-3 | Override direction, justification; correlation accept/reject | **Built** | SR-1, SR-2, SR-6 |
| D-4 | Coded reasons next to free text, for overrides and R14 removals | Missing: small form change, needs Owner approval | SR-1, SR-2 |
| D-5 | Feedback: confirmed incident, actual root cause, false positive, resolution action, call needed | Missing (B-11; KB addendum §2) | All |
| D-6 | Every hidden prediction (PI-2 and later) with `as_of`, version and later outcome | Missing (additive, hidden) | SR-4 |
| D-7 | Maintenance windows as reference data (C1) | Missing | SR-3, SR-4 |
| D-8 | Analyst action timestamps | **Built** (ledger) | D10 baseline, value claims |
| D-9 | Knowledge-base versions and approved knowledge text | Partly built (dictionaries); domains as in KB assessment | SR-5, SR-6 |

### 8.2 Feedback store

**No new store.** Feedback lives in the existing per-country ledger, using the
reserved actions and the `cmon.feedback/1` payload (KB addendum §2).
Training sets are **derived, read-only exports**:
- per country;
- pseudonymised;
- hash-pinned;
- citing the ledger range they came from.

### 8.3 MLOps on premise (planning only, Phase B onwards)

- **Model registry = reference data.** A model is a versioned, approved
  artefact with a model card containing:
  - purpose and SR;
  - training-data export hash;
  - code version;
  - metrics against the baseline and Lara's truth;
  - known limits;
  - approvers.

  Weights are pinned by SHA-256, in a safe tensor format (no executable
  serialisation).
- **Lifecycle:** shadow, then gated display, then periodic re-evaluation.
  Drift is measured as metric decay on fresh approved labels. Below the floor,
  the model is automatically hidden and its deterministic fallback shown.
- **Champion and challenger:** a new version runs in shadow next to the
  current one, and is promoted only by approval.
- **Rollback:** pin the previous version. There is no in-place update.
- **Infrastructure:** none now. Phase B uses the development-environment CPU
  (SDN-5). Any serving environment is PR-09, after D7.

### 8.4 Security and banking controls

| Control | Design |
|---|---|
| No external processing | Models and indexes run only inside the bank environment. Egress is blocked, a start-up route check refuses to run, and telemetry is off (roadmap §3.1). The core keeps its no-network tests. |
| DLP and data classification | Alert text is scrubbed and classified (PR-06) before any corpus or training export. Synthetic only until D7. |
| Data residency | Per-country partitions for data, indexes, features and models (ADR-013). Training never mixes countries unless the Owner and compliance approve. Management views aggregate outputs, never inputs (SD-6). |
| Access control | RBAC with country and service scope (PR-01, PR-02). Model services have read-only access to one country and write nothing to the workflow. |
| Audit | Every AI output is logged with model ID, weights hash, prompt or feature version, and retrieval hashes (ledger or SIEM, PR-04). |
| Model supply chain | Approved acquisition channel, licence review, SHA-256 pinning, SBOM for runtimes, no executable model formats, vulnerability scan |
| Adversarial input | Alert and document text are untrusted, with a prompt-injection suite in the gate (roadmap §3.4) |
| Model risk governance | Each model goes through the bank's model risk management process. The independent validator is named before Phase C (Owner question Q5). |

### 8.5 Governance summary

| Step | Who |
|---|---|
| Propose | Engine team or offline miner |
| Validate | Owner team |
| Approve independently | Knowledge owner (D8) |
| Gate | Lara, on her independent truth |
| Decide | Owner, for anything shown to analysts or used with real data |

Each approved capability becomes an amendment to ADR-007 and ADR-008, or a
new ADR.

---

## 9. Priorities and dependencies

Phases follow intelligence-roadmap.md §5.

| Order | Item | Phase | SR served | Depends on |
|---|---|---|---|---|
| 1 | **Data capture P0:** D-4 coded reasons, D-5 feedback (B-11), D-6 prediction logging | P0 / A | All | Owner approval of B-11 and D-4 (workflow additions), D8, D14 |
| 2 | Lara's independent truth sets per SR (hidden edges, planted patterns, precursors, repeat cases) and harness extension | A | All | B-20 |
| 3 | Deterministic baselines: co-occurrence miner (SR-1), K1 case similarity (SR-6), periodicity and cross-resource counts (SR-3), AH-3 (SR-4), K1 retrieval and AS-0 (SR-5) | A | All | SDN-1, SDN-2 |
| 4 | Proposal miner plus replay (C4, no model) | A | SR-2 | Item 1 |
| 5 | Synthetic AI evaluation in shadow: link prediction, sequence mining, boosted and hazard forecasts, embeddings (A1), SLM A4/A2/Q&A, learning-to-rank | B | All | Items 2–3, SDN-5 |
| 6 | One-country pilot in shadow, collecting labels | C | All | TD-1, TD-2, PR-01–06, D10, SDN-8; D7/SDN-9 and PR-09 for any model |
| 7 | Gated display of models that pass; C5 only if justified | D | All | 3 months or more of pilot labels; Owner approval per capability |

**Suggested order of value**
1. SR-2 data capture: it unblocks everything.
2. SR-6 and SR-3 baselines: high analyst value, no model needed.
3. SR-1 discovery: improves the catalogue.
4. SR-4 beyond PI-2.
5. SR-5 model use, which is the most dependent on D7.

FC-1 (grouping CRITICAL alerts) is **not** part of any SR and stays a future
candidate only.

---

## 10. Questions for the Owner

| # | Question | Adam's recommendation |
|---|---|---|
| Q1 | Approve **feedback capture** (B-11, KB addendum §2) and **coded reasons** (D-4) as the first step, because they are additions to the approved workflow? | Approve |
| Q2 | Approve **logging hidden predictions** (D-6) for accuracy scoring only, with no display change? | Approve |
| Q3 | Decide **retention** of alerts, ledger and feedback (D14). Learning needs at least 12 months of history per country. | Follow the bank records policy, with a minimum of 12 months |
| Q4 | Confirm that SDN-1 to SDN-10 (intelligence-roadmap.md §7) remain the decision points. SR-1 to SR-6 make SDN-1, SDN-2, SDN-5 and SDN-6 more urgent. | Decide SDN-1, SDN-2 and SDN-6 next |
| Q5 | Who is the **independent model validator** (the bank's model risk function) before Phase C? | Name them before pilot planning |
| Q6 | May training ever pool **across countries** (for example for rare failure modes), or is it strictly per country? | Strictly per country until compliance reviews it |

*Adam (Lead AI Architect), 2026-12-22. Assessment and planning only; nothing
is built. If it isn't in an ADR, it wasn't decided.*
