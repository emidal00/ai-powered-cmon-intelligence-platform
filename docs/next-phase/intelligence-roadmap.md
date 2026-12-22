# CMON intelligence roadmap beyond this delivery (W5f)

Owner: Adam (Lead AI Architect).

> **Status: PROPOSALS ONLY. This is not approved scope.**
> - Nothing here is built, connected or scheduled until Owner decides the items
>   marked **SPONSOR DECISION NEEDED** (section 7).
> - This document adds nothing to the current delivery (Increment 2: W7b, W7c,
>   W8c and the W10 series) and changes no part of the approved workflow.
> - Owner asked for no added complexity and no redesign of the approved workflow
>   (SD-10, 44a3cd7). Every proposal below sits **next to** the approved
>   workflow, as an extra view, an offline step or reference data. None of
>   them replaces a step of that workflow.
> - The approved review limits stand unchanged: CRITICAL alerts are always
>   reviewed individually; WARNING is the global acknowledgement limit;
>   application profiles may allow MINOR and MAJOR; escalation is never
>   delayed.

Builds on: ADR-001 (rules decide, models assist), ADR-006 (versioned
country-partitioned reference data), ADR-007 (local-only staged AI), ADR-008
(feedback only through approved versions), ADR-010 (topology correlation),
ADR-013 (country segregation), ADR-014 (contracts),
[local-slm-integration-alternatives.md](local-slm-integration-alternatives.md),
[backlog.md](backlog.md), [api-contracts.md](api-contracts.md).

---

## 0. Principles every proposal keeps

1. **The decision path stays deterministic.** These are pure functions of
   (alerts, heartbeats, approved reference-data versions, `as_of`): grouping,
   event type, episode state, recommendation (Rules 1–4 and 1R), review tier,
   root-cause rank, customer impact, equivalence classes and follow-up
   triggers. The same input in any order gives byte-identical output.
2. **Learning changes reference data, never code paths at run time.** Anything
   learned becomes a **versioned reference-data proposal**: weights, lag
   profiles, precursor rules, baselines, dictionary entries or aliases. It
   takes effect only after owner validation and independent approval
   (decision 7, ADR-008). Every output cites the version it used, so it can be
   replayed.
3. **Models assist, in a separate package.** A model never sets anything listed
   in principle 1. Its output is INFERRED, cites existing evidence, passes a
   deterministic check and has a deterministic fallback.
4. **Country is a partition, not a filter.** Every index, baseline, model
   input, corpus and forecast is per country.
5. **Customer impact stays evidence-gated.** No prediction, health state or
   model text changes UNKNOWN. Only a configured impact field above its
   threshold does.
6. **CMON sends nothing.** There is no paging, notification or remediation,
   and escalation never waits for approval (SD-1, SD-5, SD-10).
7. **Synthetic first.** Every capability is shown first on synthetic data with
   planted ground truth (B-20), and the results are labelled "synthetic test
   result" (ADR-009). No value claim is made before the D10 baseline.
8. **No workflow redesign.** The analyst flow stays as approved: open, review
   (tiers and classes), submit, four-eyes approve or return, follow-up records,
   and record call. Proposals add only read-only views or offline steps.

---

## 1. Correlation strategy evolution

Built today: situations come from catalogue topology (L1–L3: same country,
10-minute window, at most 2 hops). Seven printed ranking features F1–F7, with
weights pending D18. Supporting and conflicting evidence, and missing
information M1–M11.

| Stage | Proposal | Benefit | Determinism and audit | Needs |
|---|---|---|---|---|
| **C1 Topology-aware refinements** | B-21 to B-24, already accepted for the backlog. **Typed edges:** each catalogue dependency gets a `kind` (runtime, data, network, storage or auth) and may have its own hop limit and window. **Maintenance windows** become reference data and add a DERIVED "in planned maintenance" line. | Fewer false merges through shared infrastructure | Same pure function. New catalogue fields are versioned. | Catalogue schema (Tala); D20 CMDB fields |
| **C2 Cross-source entity resolution** | A per-country **resource alias table** (reference data) maps each tool's name for a resource to one catalogue component. Heartbeat health is shown as context (B-24). | Alerts from different tools about the same thing land together | Aliases are approved and cited. A name with no alias stays unmapped and is never guessed. | Owner time; A4 can propose aliases offline |
| **C3 Time-lagged causality** | **Lag profiles** per edge kind or per edge: the typical delay from a provider problem to a dependant problem. A new feature **F8 "lag consistent with profile"** (+1, or −1 when the timing is implausible) refines the fixed `lead_tolerance` in F3 and F7. | Tolerates detection delay and penalises implausible orderings | Profiles are computed **offline** from confirmed situations and approved as a versioned file. At run time F8 is a lookup, printed with its version. | Confirmed root causes (B-11, D9); at least 30 per edge kind |
| **C4 Learning from analyst decisions** | An offline **proposal miner** reads approved ledger records, one country at a time: accepted and rejected correlations, override direction, and root causes confirmed by feedback. It **proposes** changes to weights (D18), edges, aliases, lags and dictionaries, each citing its record IDs. A **replay harness** re-runs past weeks under the proposal and shows every change before approval. | Improves with use, and every change is reviewed | Nothing is learned online. The replay diff is attached to the approval (`feedback_validated` and `feedback_approved`, already reserved at `ledger.py:51`). | B-11, B-12, D8, D9 |
| **C5 Probabilistic ranking** (only if C1–C4 stop improving) | A calibrated score over F1–F8, shown **next to** the rule ranking as INFERRED and never replacing it | Possibly better precision on large topologies | Pinned version; deterministic inference | At least 200 confirmed situations per country; Owner's decision |

**Evaluation, per country and synthetic first.** Today's rules are the
baseline. Measures:
- precision@1 and precision@3 of the leading candidate, against confirmed
  causes;
- pairwise precision and recall of situations (false links against missed
  links);
- how often analysts changed the leading candidate;
- the unmapped-alert rate.

A stage ships only if precision@1 does not drop and the false-link rate does
not rise.

**What this will still get wrong:**
- Catalogue gaps still cause missed links. M1 and M2 keep them visible.
- Profiles learned from few cases overfit, so each one needs a minimum count.
- Analyst habits, such as always accepting the first proposal, are reported
  to the approver as the unchanged-acceptance rate.

---

## 2. Application intelligence

Built today:
- catalogue applications and services;
- `effective_criticality`;
- INFERRED "may be affected" lines;
- evidence-gated customer impact (R9.9);
- per-application review profiles (SD-7, SD-8, SD-10).

### 2.1 Application health model (AH-1)

A rule-based health state per application and country at `as_of`. Each state
cites its evidence.

| State | Rule |
|---|---|
| IMPAIRED | A component has a DETECTED or ONGOING episode at MAJOR or above, **or** a configured impact field above its threshold (OBSERVED) |
| DEGRADED | Otherwise: an episode at WARNING or above is not yet RECOVERY_VALIDATED, or a direct provider is IMPAIRED or DEGRADED |
| HEALTHY | Every component has fresh liveness (no M3) and no open episode at WARNING or above |
| UNKNOWN | Anything else (missing heartbeat, unmapped component, M2 or M3) |

Health is shown **separately from customer impact**. It never changes a
recommendation or a tier. Output: an additive `applications[]` key in
`report_to_dict` (ADR-014), with
`{application_id, name, criticality, customer_facing, health, reasons[Statement], components[], services[]}`.

### 2.2 Dependency-aware impact (AH-2)

- **Blast radius:** the transitive dependants and services of every affected
  component, ordered by criticality and marked as one of:
  - "affected (own episode)";
  - "may be affected (INFERRED)";
  - "no problem evidence".
- **Upstream view:** for one application, which providers are not healthy.
- These are pure graph functions. `reference.py` already has
  `transitive_dependants` and `providers`.

### 2.3 Per-application baselines (AH-3)

- **What:** the normal alert rate per (application, condition key, hour of
  week), and the normal recovery time. Both are computed **offline** as robust
  statistics (median and MAD), with no model.
- **Use:** a DERIVED line, for example "alert volume for APP-X is 6× its usual
  Tuesday 09:00 level (baseline BL-XA-MB v3)". Later it can serve as evidence
  when owners propose SD-8 thresholds. It changes no recommendation.
- **Governance:**
  - versioned, approved and per country;
  - past `valid_until`, it reads "baseline expired" (UNKNOWN).
- **Needs:** at least 8 weeks of history per application.

---

## 3. SLM and RAG under bank DLP (DESIGN ONLY)

> Nothing in this section is implemented, installed or connected.
> - Sponsor decision 6 allows architecture evaluation and a synthetic proof of
>   concept only.
> - Real data needs D7.
> - The core (`src/cmon/`) never imports a model library or opens a socket,
>   and its no-network test stays.

### 3.1 Deployment boundary

- **Model:** an **on-premise small language model only**, about 1–8 billion
  parameters, quantised and CPU-first (option D-a).
- **Network:** it runs in an approved bank environment with **no external
  network**. Egress is blocked at the firewall, and a start-up check refuses
  to run if any route out exists. Telemetry is off.
- **Weights:** obtained through an approved channel and pinned by SHA-256,
  after a licence review.
- **Packaging:** a separate package (`cmon_ai/`, proposed) behind the
  `Drafter` and `Retriever` protocols. The deterministic default is always
  present, and CMON works fully with the model off.
- **Access:** read-only, one country. It writes nothing to the workflow. Its
  outputs are logged (in production, to the ledger or SIEM).

### 3.2 Retrieval corpus (per country, versioned)

| Corpus | Content | Access rule |
|---|---|---|
| R-EV **CMON evidence** | The labelled statements of the current `report_to_dict` | Situations the user can see, in that country |
| R-KB **Runbooks and known errors** | B-10 K1 knowledge base: approved, versioned items linked to conditions and applications | Approved versions only |
| R-DH **Decision history** | Approved records: summary, recommendation, override direction, justification, confirmed cause | Approved, same country, names pseudonymised (SDN-4) |

Retrieval is deterministic first: keyword and condition-ID match (K1) with a
printed score. Local embeddings (A1) are optional and must beat K1 in
evaluation. Each country has its own index, and the access filter runs before
ranking. Each retrieved item carries `{corpus, item_id, version, country}` and
is logged with its query.

### 3.3 What a model may do

| Use | Description | Phase |
|---|---|---|
| A4 | Offline proposals of dictionary entries and aliases; these become draft reference-data versions | B |
| A2 | Situation narrative for approvers and shift handover, built only from R-EV and R-KB, with a citation on every sentence | B |
| Q&A | The assistant panel in Nour's UX-1. It answers questions about the situation on screen only from retrieved items, with citations. Otherwise it answers "not in the evidence". | B (synthetic); C only after D7 |
| A3 | Suggested condition class for UNCLASSIFIED alerts, marked "not used by rules" | Later |

**AS-0, an assistant with no model (proposal).** A deterministic "explain"
panel that answers a fixed set of questions from report fields:
- why this recommendation;
- why this rank;
- what is missing;
- what changed since approval;
- who to contact (VERIFIED or NOT VERIFIED).

It needs no D7, adds no workflow step, and sets the bar A2 must beat.

### 3.4 Guardrails (deterministic, outside the model)

1. **Citations are required.** A sentence without a valid citation is removed.
   If too little is left, the draft is rejected and the template text is
   shown instead (`check_draft`).
2. **It never overrides the deterministic rules.** No recommendation, tier,
   severity, rank, impact or ownership value may differ from the report;
   this is checked by value. There is no tool-calling and no workflow action.
3. **Customer impact stays evidence-gated.** Impact text is copied from the
   report. Phrases like "no impact", "customer impact confirmed" and "root
   cause is" are blocked.
4. **A human approves.** Output is labelled "Draft by local assistant
   (INFERRED)". It enters a record only if an analyst copies it into their own
   justification, and four-eyes approval applies as usual.
5. **Alert text is untrusted.** It goes in delimited data blocks, and the
   output check always runs. A synthetic prompt-injection suite is part of the
   gate.
6. **One country.** A draft that mentions another country, or a resource
   outside the situation, is rejected.
7. **Reproducibility.** Each run records the model ID, weights hash, prompt
   version, retrieval hashes and greedy decoding. This is acceptable only
   because nothing in the decision path depends on the output.

### 3.5 Evaluation (synthetic now; pilot only after D7)

| Measure | Target |
|---|---|
| Citation validity after the check | 100 % |
| Value fidelity (numbers, times, recommendation, tier, impact) | 100 % |
| Unsupported claims (BA review of 50 drafts) | 0 after the check |
| Correct refusal on planted unanswerable questions | ≥ 95 % |
| Retrieval recall@5, K1 against A1 (labelled synthetic set) | A1 only if it beats K1 by a margin agreed in advance |
| Prompt-injection suite | 100 % |
| Usefulness against AS-0 | A2 must be rated better |
| p95 latency, CPU and memory on D-a | within the agreed envelope |

### 3.6 What must stay deterministic

These are never given to a model:
- grouping and group IDs;
- event type and recovery classification;
- the lifecycle and recovery validation;
- Rules 1–4 and 1R, and K0–K6;
- review tier and conflict signals;
- equivalence classes and eligibility, including the SD-10 limits;
- follow-up triggers;
- root-cause rank;
- customer impact;
- ownership verification;
- four-eyes approval and every workflow transition;
- country scoping;
- the ledger.

---

## 4. Predictive intelligence roadmap

Predictions are **INFERRED insights** in their own panel, with the base rate
and the version. They **never** change a recommendation, a tier or a trigger.
Outcomes are recorded only to measure accuracy.

| ID | Capability | Method (simplest first) | Data needed | Accuracy measures | Earliest |
|---|---|---|---|---|---|
| **P1 Recurrence forecasting** | "This condition is likely to recur within 24 h" | Per recurrence key `(resource_id, condition_key)`, the same key as T8: an empirical rate with hour-of-week seasonality, then a Poisson or negative binomial model, giving a probability band | 8–12 weeks of alerts per country | Brier score and calibration; precision at top-k against the naive baseline "it recurred in the last 7 days" | B (synthetic), D (real) |
| **P2 Capacity and saturation** | "TS-A reaches 95 % in about 3 days (2–5)" | Robust linear or seasonal trend with a prediction interval of the time to threshold | **Metric series, which CMON does not collect today.** Needs numeric attributes or a metrics feed (PR-05 scope change). | Mean absolute error of the time to breach; lead time; false early warnings per week | After a metrics feed is approved |
| **P3 Early warning from leading indicators** | "Storage latency WARNING usually comes before pool exhaustion within 15 min (PR-XA-7 v1)" | **Precursor rules** mined offline (lagged association with minimum support), approved as reference data, and matched deterministically at run time | Confirmed situations with ordered episodes; at least 20 occurrences per rule | Precision and recall per rule; median lead time; alerts per true warning; retirement below the approved floor | D |

The B-20 generator plants recurrences, trends and precursors with known
ground truth, so each method is checked where the answer is known.

---

## 5. Phased increments (proposed)

| Phase | Contents | Gate | Rough size |
|---|---|---|---|
| **0: this delivery (approved)** | Increment 2: W7b-1/2, W7c, W8c, W10c/d; W5f contracts; UX-1 prototype | — | in flight |
| **A: pre-pilot foundations** | TD-1 and the management view (Increment 3, already designed); ADR-014 versioning; AS-0; AH-1; AH-2; C1; B-21 to B-24; B-10; B-11; B-12; B-20 | Owner approves the Phase A list and Nour's prototype | about 4–6 developer weeks |
| **B: synthetic AI evaluation** | A4, A2, Q&A (synthetic); K1 against A1; C4 harness on synthetic ledgers; AH-3 and P1 on generated history | Phase A complete; decision 6 (synthetic); D-a hardware in the development environment | about 4–6 weeks |
| **C: one-country pilot, shadow mode** | Approved connector; output not used for decisions at first; D10 baseline; label collection | TD-1 and TD-2 closed; PR-01–06, PR-10, PR-11; D10; pilot country chosen; for any model use, D7 and PR-09 | about 8–12 weeks elapsed |
| **D: learning and prediction** | C3; approved C4 changes (D18); P1 real; P3; P2 if metrics are approved; C5 only if justified | At least 3 months of pilot labels and the minimum counts above | ongoing |

**Critical dependencies:**
- B-11 feedback produces the confirmed labels that C3, C4, P3 and D18 need.
- TD-1 and TD-2 must close before any pilot.
- B-10 feeds R-KB, which A2 and Q&A need.
- P2 needs a metrics feed.
- ADR-014 keeps parallel UI work safe.
- Nour's approved prototype orders the Phase A UI work.

---

## 6. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Few confirmed labels | C3, C4, P1 and P3 cannot be validated | Minimum counts; synthetic planted truth; quick feedback capture in the UI |
| Analyst habits fed back | The system learns habits, not truth | Unchanged-acceptance rate reported; replay diff; independent approval; never online |
| Hallucination or prompt injection | False statements in front of approvers | Section 3.4 checks; template fallback; INFERRED label; human approval |
| Over-reliance on the assistant or predictions | Analysts skip the evidence | Tiers never depend on model text; predictions in a separate panel with base rates |
| DLP or regulators refuse local models | Section 3 stays synthetic | AS-0 gives most of the explanation value with no model |
| Stale catalogue or aliases (D20) | Wrong links and wrong health | Versioned CMDB export; M1 and M2 visible; `valid_until` on baselines |
| Scope creep from the redesign | Engine work stalls; workflow drift | Contract changes go through Adam (ADR-014); Phase A approved as a fixed list; principle 8 |
| SD-8 D5 follow-up volume (C-5) | Offsets the SD-7 reduction | Lara measures it; per-application thresholds |
| Synthetic results overstate quality | Wrong expectations | ADR-009 labels; no claim before D10 |

---

## 7. SPONSOR DECISION NEEDED

None of these is urgent for the current delivery. All of them can wait until
Increment 2 passes QA.

| # | Decision | Adam's recommendation | Default if undecided |
|---|---|---|---|
| **SDN-1** | Approve the roadmap **direction** (the section 0 principles) as the basis for planning Phase A | Approve | Nothing beyond Phase 0 is planned |
| **SDN-2** | Approve the **Phase A** list in section 5 | Approve: no model and no real data | Only TD-1 and the management view (already designed) |
| **SDN-3** | Assistant panel in UX-1: first release as AS-0 (deterministic), with model Q&A evaluated only on synthetic data in Phase B | Yes. A model-backed chat waits for D7. | The prototype shows the panel as a concept only |
| **SDN-4** | May approved **decision history** be retrieved for analysts in the same country, with names pseudonymised? | Yes. The ledger itself is unchanged. | Not used as a corpus |
| **SDN-5** | Effort and development-environment CPU hardware for **Phase B** synthetic evaluation (A4, A2, Q&A, A1); decision 6 already allows the use | Approve, A4 first | No model work |
| **SDN-6** | Approve the **offline learning loop** (C4). It proposes only; changes take effect after owner validation and independent approval. Decision 7 would be extended to correlation weights (D18). | Approve | Weights stay hand-set |
| **SDN-7** | **Metrics data** for P2 (connector scope PR-05, retention D14) | Defer to the pilot | P2 not pursued |
| **SDN-8** | Pilot country and timing (with the D10 baseline design) | Decide after TD-1 and TD-2 | No pilot |
| **SDN-9** | D7: a local model on **real** data in the pilot | Decide after the Phase B results | Synthetic only |
| **SDN-10** | Show **application health** (AH-1) on the executive dashboard, separate from customer impact, with UNKNOWN shown as it is | Approve. Abd may prefer to hide UNKNOWN from executives; I think hiding it implies a health state CMON cannot support. Owner decides. | Not shown |

The team resolves these without escalation: ADR-014, route names R13–R18,
gaps G-1 to G-9 in api-contracts.md, and the §9.9 estimate corrections.

*Adam (Lead AI Architect), W5f, 2026-12-22. If it isn't in an ADR, it wasn't
decided. On approval, SDN-1, SDN-3 and SDN-6 become amendments to ADR-007 and
ADR-008, and C3 an amendment to ADR-010.*
