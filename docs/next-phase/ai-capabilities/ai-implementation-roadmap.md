# CMON AI implementation roadmap

**Owner of this document:** Adam (Lead AI Architect).

**Status: ASSESSMENT ONLY. No model, no infrastructure, no code.**

**Driver:** Owner direction, sponsor-decisions.md History, 2026-12-23 (latest
entry): a dedicated section on when actual AI is introduced, the
techniques, learning, training data, hosting, infrastructure, evaluation and
continuous improvement, with a clear distinction between rules, statistics,
traditional ML, SLM and LLM.

This is the **single AI roadmap**. It is referenced by:
- [assessment.md](assessment.md) (SR-1 to SR-6);
- [revised-architecture.md](revised-architecture.md) (RA);
- [../monitoring-intelligence/architecture-reassessment.md](../monitoring-intelligence/architecture-reassessment.md)
  (MI).

**Superseding note (Owner direction, 2026-12-24): history enhances, it never
gates.**
- The "Volume per country (minimum)" figures in §5 and the "§5 data
  minimums" entry criterion for Phase C describe **what improves accuracy,
  not prerequisites**.
- Operational analysis (root cause, correlation, noise, dependencies,
  potential impact, actions) runs from day one on any analysis window, using
  knowledge (sprint-1 contracts §3.6).
- Every statistical or ML tier runs on whatever history exists, with its
  sample size and confidence shown.
- Minimum **counts** decide only whether a rate or confidence is displayed.
- Label counts are still needed to **evaluate** a learned model, for example
  "at least 30 approved root-cause records" before learned ranking can pass
  its gate. That is a validation requirement, not a history period.
- The §6 gates are unchanged.
- Retention is a separate governance decision.

It does not restate them. Its phases and gates are RA §9 (workstreams K, O,
L, M; checkpoints IC-1 to IC-4) and intelligence-roadmap.md §5 (phases A to
D).

**Unchanged constraints:**
- on-premises only, with no external AI data processing;
- banking data confidentiality;
- country segregation;
- human oversight;
- rules decide (ADR-001);
- escalation never delayed (SD-1);
- synthetic data until D7 / SDN-9.

---

## 1. Five-tier taxonomy

Every capability carries exactly **one** tier per stage.

| Tier | What it is | Explainability | Where it runs | May it decide? |
|---|---|---|---|---|
| **T1 Deterministic rules** | Fixed, versioned rules over approved data. Same input gives same output. | Full: every output cites the rule and data version | Core (`src/cmon/`) and MI checks | **Yes.** All operational controls and escalation live here. |
| **T2 Statistical intelligence** | Counts, rates, robust baselines (median/MAD), co-occurrence lift, change-point tests, Poisson/negative binomial, Jaccard. No learned parameters beyond simple estimates. | High: parameters are printed (n of m, lift, base rate) | Side-car batch, or deterministic online scorers | No. INFERRED or DERIVED insight only. |
| **T3 Traditional ML** | Learned models with parameters fitted on data: regularised logistic regression, gradient-boosted trees, clustering (HDBSCAN), link prediction, learning-to-rank, small text-embedding models | Medium: feature contributions shown; model card | Side-car, CPU | No. INFERRED, shadow first. |
| **T4 SLM** | On-premises small language model, about 1–8 billion parameters, quantised (option D-a). Used for drafting, retrieval-grounded Q&A and parsing. | Low intrinsically, made acceptable by citations and deterministic output checks (`check_draft`) | Separate package, approved bank VM, egress blocked | **Never.** Drafts only, checked, labelled. |
| **T5 LLM** | A large model, typically 30–70 billion parameters or more | As T4 | Would need on-premises GPU servers | **None planned.** |

**When would an on-premises LLM ever be justified?** Only if **all** of the
following hold:
1. An SLM fails its gate (intelligence-roadmap §3.5) on a task where
   language breadth matters. Examples are synthesis across long multi-document
   runbooks, or mixed-language documentation. It must fail **after**
   retrieval and prompt improvements have been tried.
2. The task's value is shown on synthetic data.
3. The bank approves on-premises GPU hosting, with the same no-egress
   controls.
4. The same guardrails apply unchanged.

Otherwise T5 stays out. External or cloud LLMs are **never** an option,
because of no external processing and DLP.

---

## 2. When actual AI is introduced

| Stage | Checkpoint | Tiers active | Entry criteria |
|---|---|---|---|
| **Now / Phase A** (KB P1, M-P1) | Before IC-1 | T1, and T2 on synthetic data | Owner approves RA and MI |
| **Phase B: synthetic AI evaluation** | After IC-1 | T3 and T4 in **shadow on synthetic data only** | IC-1 passed; SDN-5 (development-environment CPU and effort); Lara's planted **and** independent unseen sets ready (§6) |
| **Phase C: pilot, shadow on real data** | IC-3 | T2 shown after gates. T3 and T4 in shadow on real data. | TD-1, TD-2, PR-01 to PR-06 closed; D10 baseline; SDN-8 (pilot country); **D7 / SDN-9** for any model on real data; PR-09 serving environment; the §5 data minimums met |
| **Phase D: gated display and learning** | IC-4 | T3 and T4 shown to users per capability | The capability passes its gate (§6) on real-data shadow logs **and** on the independent unseen set; Owner approval per capability; at least 3 months of pilot labels |

**First real AI.** The first T3 models are trained only in **Phase B**, on
synthetic data. The first T3 or T4 output seen by a user on real data comes
only in **Phase D**, capability by capability.

---

## 3. Capability register (one tier per stage)

The detail for each capability is in assessment.md §2–7, RA §5 and MI §2.6.

| Capability | Stage 1 (tier, technique) | Stage 2 (tier, technique) | Stage 3 (tier, technique) |
|---|---|---|---|
| SR-1 correlation | T1 topology L1–L3 (**implemented**) | T2 co-occurrence lift and lag direction, giving discovered-edge proposals (RA O-1) | T3 link prediction; C4 weights by logistic regression; C5 calibrated ranking |
| SR-2 learning | T1 feedback capture and approval (proposed) | T2 Beta-binomial shares; proposal miner and replay | T3 retraining of SR-1, SR-6 and MI models from validated labels |
| SR-3 patterns | T1 repeats, T8, PI-1 (**implemented**) | T2 periodicity (autocorrelation), cross-resource counts | T3 sequential episode mining, HDBSCAN episode clustering |
| SR-4 prediction | T2 PI-2 Poisson (**implemented**, hidden) | T2 AH-3 robust baselines; P3 precursor rules (observed outcome) | T3 boosted trees and hazard models for recurrence; P2 capacity forecasting (after SDN-7) |
| SR-5 language | T1 phrase matching (**implemented**); AS-0 | T2 K1 BM25 retrieval | T3 local embeddings (A1); **T4** SLM drafting, Q&A, A4 proposals (A2, A3, A4) |
| SR-6 similarity / root cause | T1 F1–F7 rank (**implemented**) | T2 K1 case similarity | T3 embeddings plus learning-to-rank |
| MI checks | T1 MC-1 to MC-3, MC-8 to MC-12, MC-14, MC-15 | T2 MC-4 to MC-7, MC-13; AD-2, AD-3 | T3 AD-1, AD-5, AD-7, AD-8; AD-6 (after SDN-7); **T4** AD-4 parsing and mapping (D7) |

**Never AI, at any tier above T1:**
- grouping;
- Rules 1–4 and 1R;
- tiers;
- SD-10 limits;
- triggers;
- customer impact;
- ownership verification;
- workflow;
- country scoping;
- the ledger (intelligence-roadmap §3.6).

---

## 4. Learning mechanisms

1. **Batch only, per country.** There is no online learning. The cadence is
   monthly (proposed), and also on demand when an owner submits a correction.
2. **Validated labels only.** These are approved feedback (ADR-008, three
   people). The system's own INFERRED output is never a label. Analyst
   decisions are weak labels: they may be used as such, but never as
   "confirmed" (RBI §3).
3. **A proposal, not a deployment.** Each training run produces a candidate
   model card containing:
   - the training-export hash;
   - code version;
   - hyper-parameters;
   - metrics against the baseline, Lara's planted truth and the independent
     unseen set;
   - known limits.
4. **Approval:** the owner validates, an independent person approves (D8),
   and Lara's gate result is attached. Only then is a model **promoted**. It
   enters shadow first, and is displayed only after its gate.
5. **Versioned and replayable.** Every output cites its model version, so any
   past output can be reproduced from the pinned weights and inputs.
6. **Rollback** pins the previous approved version. There is never an
   in-place update.
7. **Champion and challenger.** A new version runs in shadow next to the
   current one.

---

## 5. Training data requirements

**Common rules for all training data**
- Per country, with no pooling (assessment Q6).
- On premises.
- Pseudonymised (§7).
- Alert text scrubbed and classified (PR-06).
- Hash-pinned exports.
- Retention per D14.
- Hostnames, IPs and alert text are **confidential bank data**. They never
  leave the country partition or the bank.

| Capability (tier) | Volume per country (minimum, proposed) | Labels | Notes |
|---|---|---|---|
| SR-1 link prediction (T3) | 12 weeks of alerts; catalogue | Approved or rejected discovered-edge proposals (at least 50) | Trained first on synthetic planted edges |
| C4/C5 weights and ranking (T3) | — | At least 200 confirmed situations | Weak labels kept separate |
| SR-3 clustering and sequence mining (T3) | 90 days of episodes | None (unsupervised); owner naming optional | Change calendar excludes planned work |
| SR-4 boosted / hazard models (T3) | 8–12 weeks of alerts | Self-labelling: recurrence is observed | Logged predictions are scored against outcomes |
| SR-5 embeddings (T3) / SLM (T4) | Approved KB text, runbooks, SOPs | Lara's Q&A set (at least 100) for evaluation; **no fine-tuning planned** | Retrieval only. The model weights never see bank data in training. |
| SR-6 learning-to-rank (T3) | At least 50 approved records | At least 30 approved `root_cause` records | — |
| MI AD-1, AD-7, AD-8 (T3) | Defined Alerts snapshot; 90 days of alerts | At least 200 MI verdicts (AD-7) | Verdicts from the first MI release |

**No fine-tuning of SLMs on bank data is planned.** T4 uses retrieval over
approved, per-country text. That keeps bank data out of model weights. A
proposal to fine-tune would need a new Owner decision and D7.

---

## 6. Evaluation: shadow, baselines, gates, independent unseen scenarios

### 6.1 Gates (all must pass)

1. **Baseline.** The capability beats its lower-tier baseline. For example,
   T3 must beat T2 and T2 must beat T1 on the same measure (RA §9 criteria).
2. **Planted truth.** It passes on Lara's planted cases. These test regression
   and known-answer behaviour.
3. **Independent unseen scenarios** (§6.2). This is a **required** pass, to
   show discovery of genuinely new patterns.
4. **Shadow on real data** (Phase C and later): logged for every run, scored
   against approved labels as counts, never claimed below 30 labels.
5. **No regression.** T1 outputs are byte-identical with the capability on
   and off.
6. **Owner approval** per capability.

### 6.2 Independent, previously unseen test scenarios

**Purpose.** Planted cases come from the same generator family that
developers see, so they can be over-fitted. Unseen scenarios test whether the
system discovers patterns and relationships **nobody encoded**.

| Element | Rule |
|---|---|
| **Author** | Lara (QA). Abd reviews 20 % blind. Developers never author or see them. |
| **Construction** | Written by hand from operational narratives, **or** by a generator Lara writes independently. It must not be `synthetic.py`, B-20, or any developer code. Each scenario contains at least one item no T1 rule can find by design: an undocumented dependency, a new failure-mode family, a relationship type absent from planted sets, a novel topology shape. |
| **Sealing** | Before any model run, Lara commits a SHA-256 of each scenario and its answer key to a QA-only, access-controlled location. Contents are released to the run harness only at gate time. |
| **Use once** | A set used for a gate becomes "seen" and moves to the regression suite. The next gate needs a fresh set. Results are never used for tuning. A failed gate means re-work and a **new** set. |
| **Independence check** | Lara reports a simple distribution comparison (topology size, rates, vocabulary overlap) between the unseen set and the planted generator, to show it is not a near copy. |
| **Measures** | **Incremental discovery recall** on the rule-invisible items, and precision. Proposed: recall at least 0.70, precision at least 0.80 (BR §10.5); Lara sets the final figures. Plus negative controls (clean scenarios give no discoveries above the agreed allowance), and counts reported per family. |
| **Size** | At least 20 scenarios per capability family per gate (proposed), across at least 2 synthetic country profiles |

---

## 7. Feedback accountability and learning-data privacy (audit trail)

**Requirement** (Owner, latest entry):
- authorised accountability and traceability of feedback decisions, meaning
  who decided and under which role;
- learning datasets free of personal identifiers.

**Options assessed**

| Option | Description | Assessment |
|---|---|---|
| A (recommended) | **The existing per-country ledger is the access-controlled audit trail.** Identity is held in the ledger entry's actor field: typed names in the prototype; the SSO subject ID from PR-01 in production. Payloads hold role and team only. Learning exports are derived from the ledger with identities replaced by pseudonyms. | No second store and no duplication. The ledger is already append-only, hash-chained and verified on load (`src/cmon/ledger.py:136`, `:234`). It needs RBAC on reads (PR-02) and read logging. |
| B | A separate identity audit log, with the ledger holding only pseudonyms | Two stores to keep consistent, and a linkage table to protect anyway. Rejected as duplication. |

**Rules for option A**

| ID | Rule |
|---|---|
| AT-1 | Every feedback decision (submit, validate, approve), for incidents and for MI findings, records actor identity, role, team, UTC time and country in the ledger. The ledger verifies on load. |
| AT-2 | Identity is readable only by authorised roles (country approver, auditor, security) under RBAC (PR-02). Every read of identity is logged, with a SIEM copy (PR-04). Analysts see roles in the UI, not other people's identities, unless authorised. |
| AT-3 | **Learning exports contain no names, e-mail addresses or actor IDs.** Actors become a keyed pseudonym `HMAC(key_export, country ‖ actor_id)`, consistent within one export and different across exports, so datasets cannot be linked. The key is held by Security, not by the CMON team. Free text passes the personal-data check, and the export is refused on any hit. A scanner runs on every export: 0 hits required. |
| AT-4 | Re-identification is possible only through Security, using the key, under an audited procedure (for example a disputed decision). Retention follows D14. |

**Prototype limit.** Names are typed, not authenticated (SD-9 pre-pilot
gate). Real accountability exists only after PR-01 and PR-02.

**Open for the bank.** An immutable ledger may conflict with personal-data
erasure obligations. The bank's data-protection office decides. The options
include holding only the SSO subject ID (no name) in the ledger, so that
erasure happens at the identity provider.

---

## 8. Model hosting and infrastructure (assumptions, not sizing commitments)

| Tier | Hosting (on premises only) | Assumed resources (stated as assumptions) |
|---|---|---|
| T1 | Existing CMON process | As today |
| T2 | Side-car batch on a CMON VM; online scorers in process | 4–8 vCPU, 16–32 GB RAM per country batch; minutes per run |
| T3 | Same side-car; training as batch jobs | 8–16 vCPU, 32–64 GB RAM; training in minutes to hours at the RA §10 RQ-5 size (20 000 components, 1 million alerts per month per country). **No GPU needed.** |
| T3 embeddings (A1) | Same, CPU | A small sentence-embedding model (about 100 million parameters); index per country |
| T4 SLM (D-a) | Separate approved VM, `cmon_ai/` package, behind the `Drafter` and `Retriever` protocols | 16–32 vCPU, 32–64 GB RAM, quantised 1–8B model; seconds per draft. **Optional** single GPU (24–48 GB) only if the latency envelope fails, as an assumption to confirm in Phase B. |
| T5 LLM | Not planned | Would need multiple data-centre GPUs. This is the reason it is out. |

**Security controls for every tier** (assessment §8.4, intelligence-roadmap
§3.1; restated only as a list):
- egress blocked at the firewall, with a start-up route check that refuses to
  run if a route out exists;
- telemetry off;
- weights obtained through an approved channel, licence-reviewed and pinned
  by SHA-256, in a non-executable format;
- SBOM and vulnerability scanning for runtimes;
- per-country processes and indexes;
- read-only access to one country;
- every output logged with model ID, weights hash and input hashes;
- the core keeps its no-network test (`tests/test_briefing.py:240`).

---

## 9. Continuous improvement and drift

| Signal | Measure | Action |
|---|---|---|
| Input drift | Population stability index on key features, per country, monthly | Report. Investigate above the agreed limit. |
| Output drift | Distribution of scores and discoveries per run | Report |
| Performance | Rolling precision and recall on **fresh approved labels**, as counts | Below the approved floor, the capability is **automatically hidden** and the T1/T2 fallback shown. A retrain is **proposed**, never automatic. |
| Calibration | Brier score and reliability bins (forecasts) | As above |
| Verdicts (MI) | FBM verdict shares per check or discovery | High `not_valid` gives a human review, never auto-disable (BR §10.3 rule 4) |
| Review | Quarterly model review with the model card updated; yearly re-approval | Retire models that no longer beat their baseline |

---

## 10. Open questions for the Owner

| # | Question | Recommendation |
|---|---|---|
| AIR-1 | Confirm **no LLM tier (T5)** is planned, with the §1 conditions as the only route to reconsider it | Confirm |
| AIR-2 | Confirm **no fine-tuning of SLMs on bank data**, so T4 is retrieval-only | Confirm |
| AIR-3 | Approve **option A**: the ledger as the access-controlled audit trail, with pseudonymised exports and Security holding the key | Approve |
| AIR-4 | Approve the **independent unseen-scenario gate** (§6.2) as mandatory for every T3 or T4 capability | Approve |
| AIR-5 | Data-protection office: how does erasure apply to the immutable ledger (§7)? | Hold only the SSO subject ID in the ledger |

*Adam (Lead AI Architect), 2026-12-23. Assessment only. On approval, it
becomes an amendment to ADR-007 (tiers, hosting, no T5, no fine-tuning) and
ADR-008 (audit trail and pseudonymised exports). If it isn't in an ADR, it
wasn't decided.*
