# CMON capability classification: rule-based, AI-powered, planned

**Owner:** Adam (Lead AI Architect). Date: 2026-12-23. Team branch at 9f13594.

**Sources:**
- the tier definitions in
  [../ai-capabilities/ai-implementation-roadmap.md](../ai-capabilities/ai-implementation-roadmap.md)
  §1;
- the detailed analysis in
  [../platform-reassessment/intelligence-roadmap.md](../platform-reassessment/intelligence-roadmap.md).

**Plainly:**
- **Nothing in CMON today is machine learning or generative AI.**
- Everything built is RULE-BASED (fixed, versioned rules), apart from a few
  STATISTICAL counts and one hidden statistical forecast.
- No model is trained, no SLM or LLM runs, and nothing is sent outside the
  bank.
- The "AI Assistant" in the portal design is **rule-based** and answers from
  CMON's own results. A local SLM for it is **planned, not built**.

**Method:**
- RULE-BASED: deterministic, cites rule and data.
- STATISTICAL: counts, rates, baselines; no learned model.
- ML: parameters fitted on data.
- GENERATIVE: a local SLM. An LLM is not planned; external AI is never used.

**Status:** BUILT, BUILT-HIDDEN, PLANNED, NOT PLANNED.

| Capability | Where it lives | Method | Status | What it needs to move up a tier |
|---|---|---|---|---|
| Alert validation, country separation | `models.py`, `intelligence.py` | RULE-BASED | BUILT | Stays rules |
| Deduplication and grouping, including across sources | `grouping.py`, `similarity.py` | RULE-BASED | BUILT | Stays rules. Exact on all test sets, with or without a knowledge base. |
| Recovery pairing | `grouping.py`, `classify.py` | RULE-BASED | BUILT | Stays rules |
| Problem/recovery classification, condition matching | `classify.py`, `vocabulary.py` | RULE-BASED | BUILT | ML (small embeddings) could *propose* dictionary entries for differently worded titles. Needs labelled titles and an on-premises model. PLANNED. |
| Episodes | `lifecycle.py` | RULE-BASED | BUILT | Stays rules |
| Flapping (last 60 min) | `lifecycle.py` | RULE-BASED | BUILT | A historical flap count needs a rule decision (P2-5), not AI |
| Recurrence watch PI-1 | `intelligence.py` | RULE-BASED | BUILT | Multi-day patterns are STATISTICAL, PLANNED; they need about 90 days of alert archive. Cross-wording pattern clustering is ML, PLANNED; it needs the archive. |
| Recurrence outlook PI-2 | `intelligence.py` | STATISTICAL | **BUILT-HIDDEN** | Lara's accuracy gate (SDN-11), then Owner approval to show it |
| Time-only co-occurrence (no knowledge base; never linked) | `progressive.py` | RULE-BASED | BUILT | Co-occurrence strength (lift) is STATISTICAL, PLANNED; it needs the archive. Relationship proposals need approval before rules use them. |
| Topology correlation (situations) | `correlation.py` | RULE-BASED | BUILT | Function scoping needs documented flows (rules, PLANNED). Link prediction is ML, PLANNED; it needs at least 50 decided proposals. |
| Probable root-cause ranking (F1–F7) | `correlation.py` | RULE-BASED | BUILT | Learned ranking weights are ML, PLANNED. They need at least 30 approved root-cause records and must beat the rules on unseen tests. |
| Confidence wording | `correlation.py`, `progressive.py` | RULE-BASED | BUILT | Stays rules |
| Recommendation (Rules 1–4, 1R) | `briefing.py`, `recovery_checks.py` | RULE-BASED | BUILT | **Never AI.** Rules decide escalation. |
| Customer impact (evidence-gated) | `intelligence.py` | RULE-BASED | BUILT | **Never inferred by a model.** It needs impact fields from the tools. |
| Monitoring gaps at incident time (M2, M3) | `intelligence.py`, `progressive.py` | RULE-BASED | BUILT | Estate-wide checks MC-1 to MC-15 are rules or statistics, PLANNED. They need Defined Alerts exports, inventory and the archive. Discovering new kinds of gap is ML, PLANNED; it needs at least 200 MI verdicts. |
| Missing knowledge (M1–M11) | `intelligence.py`, `progressive.py` | RULE-BASED | BUILT | Stays rules |
| Noise counts, totals, reduction ratio | `metrics.py`, `progressive.py` | RULE-BASED and STATISTICAL (descriptive) | BUILT | Baselines and anomaly detection are STATISTICAL, PLANNED; they need 8–12 weeks of archive |
| Comparison with and without a knowledge base | `web/portal.py` (portal branch, on hold) | RULE-BASED | BUILT (not merged) | — |
| Knowledge Base intake (mapping, dry run) | `intake.py` | RULE-BASED | BUILT | Extraction from free-text documents is GENERATIVE (local SLM), PLANNED. It needs D7 on-premises hosting and gates. |
| Knowledge Base view (DOCUMENTED / INFERRED / MISSING) | `kb.py` | RULE-BASED | BUILT (routes on the portal branch, on hold) | INFERRED proposals by co-occurrence are STATISTICAL, PLANNED |
| Review tiers, equivalence classes, follow-up, four-eyes, ledger | `review.py`, `acknowledgement.py`, `followup.py`, `workflow.py`, `ledger.py` | RULE-BASED | BUILT | Stays rules (human oversight) |
| Learning from approved decisions | `ledger.py` (records only) | RULE-BASED | BUILT (records); learning PLANNED | First approved versioned rule changes (rules), then outcome rates (STATISTICAL, at least 10 records over at least 5 days, never on CRITICAL), then ML (at least 50 approved records) |
| Predictive analytics | — | — | PLANNED | Precursor statistics need 8–12 weeks of archive and logged, scored predictions. ML only if it beats the statistics. |
| AI Assistant (portal) | Portal redesign | RULE-BASED (answers from `progressive_view` and the knowledge base) | PLANNED (Sprint 1 design); **SLM not built** | A local SLM (GENERATIVE) needs SDN-5 for synthetic shadow, then D7 hosting for real data, then gates (citations 100 %, refusal at least 95 %), then Owner approval |
| LLM | — | GENERATIVE | **NOT PLANNED** | Only if an SLM fails its gate and the bank approves on-premises GPUs (AIR §1) |
| External or cloud AI | — | — | **NOT PLANNED, never** | Bank data confidentiality (DLP) |

**Summary.** About 25 capabilities are BUILT, all RULE-BASED apart from
descriptive statistics. One statistical forecast is BUILT-HIDDEN. ML and
generative capabilities are all PLANNED. The first prerequisite for nearly
all of them is the **alert archive**, followed by labelled feedback and
on-premises model hosting.

*Adam (Lead AI Architect). If it isn't in an ADR, it wasn't decided.*
