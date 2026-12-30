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
| Recurrence watch PI-1 | `intelligence.py` | RULE-BASED | BUILT | Multi-day patterns are STATISTICAL, PLANNED. They run on whatever history exists and improve as it grows. Cross-wording pattern clustering is ML, PLANNED. |
| Recurrence outlook PI-2 | `intelligence.py` | STATISTICAL | **BUILT-HIDDEN** | Lara's accuracy gate (SDN-11), then Owner approval to show it |
| Time-only co-occurrence (no knowledge base; never linked) | `progressive.py` | RULE-BASED | BUILT | Co-occurrence strength (lift) is STATISTICAL, PLANNED; it needs the archive. Relationship proposals need approval before rules use them. |
| Topology correlation (situations) | `correlation.py` | RULE-BASED | BUILT | Function scoping needs documented flows (rules, PLANNED). Link prediction is ML, PLANNED; it needs at least 50 decided proposals. |
| Probable root-cause ranking (F1–F7) | `correlation.py` | RULE-BASED | BUILT | Learned ranking weights are ML, PLANNED. They need at least 30 approved root-cause records and must beat the rules on unseen tests. |
| Confidence wording | `correlation.py`, `progressive.py` | RULE-BASED | BUILT | Stays rules |
| Recommendation (Rules 1–4, 1R) | `briefing.py`, `recovery_checks.py` | RULE-BASED | BUILT | **Never AI.** Rules decide escalation. |
| Customer impact (evidence-gated) | `intelligence.py` | RULE-BASED | BUILT | **Never inferred by a model.** It needs impact fields from the tools. |
| Monitoring gaps at incident time (M2, M3) | `intelligence.py`, `progressive.py` | RULE-BASED | BUILT | Estate-wide checks MC-1 to MC-15 are rules or statistics, PLANNED. They need Defined Alerts exports, inventory and the archive. Discovering new kinds of gap is ML, PLANNED; it needs at least 200 MI verdicts. |
| Missing knowledge (M1–M11) | `intelligence.py`, `progressive.py` | RULE-BASED | BUILT | Stays rules |
| Noise counts, totals, reduction ratio | `metrics.py`, `progressive.py` | RULE-BASED and STATISTICAL (descriptive) | BUILT | Baselines and anomaly detection are STATISTICAL, PLANNED. They use whatever history exists, with the sample size shown. |
| Comparison with and without a knowledge base | `web/portal.py` (portal branch, on hold) | RULE-BASED | BUILT (not merged) | — |
| Knowledge Base intake (mapping, dry run) | `intake.py` | RULE-BASED | BUILT | Extraction from free-text documents is GENERATIVE (local SLM), PLANNED. It needs D7 on-premises hosting and gates. |
| Knowledge Base view (DOCUMENTED / INFERRED / MISSING) | `kb.py` | RULE-BASED | BUILT (routes on the portal branch, on hold) | INFERRED proposals by co-occurrence are STATISTICAL, PLANNED |
| Review tiers, equivalence classes, follow-up, four-eyes, ledger | `review.py`, `acknowledgement.py`, `followup.py`, `workflow.py`, `ledger.py` | RULE-BASED | BUILT | Stays rules (human oversight) |
| Learning from approved decisions | `ledger.py` (records only) | RULE-BASED | BUILT (records); learning PLANNED | First approved versioned rule changes (rules), then outcome rates (STATISTICAL, at least 10 records over at least 5 days, never on CRITICAL), then ML (at least 50 approved records) |
| Predictive analytics | — | — | PLANNED | Precursor statistics run on available history. A prediction is shown only after logged predictions have been scored (the validation gate). ML is used only if it beats the statistics. |
| AI Assistant (portal) | Portal redesign | RULE-BASED (answers from `progressive_view` and the knowledge base) | PLANNED (Sprint 1 design); **SLM not built** | A local SLM (GENERATIVE) needs SDN-5 for synthetic shadow, then D7 hosting for real data, then gates (citations 100 %, refusal at least 95 %), then Owner approval |
| LLM | — | GENERATIVE | **NOT PLANNED** | Only if an SLM fails its gate and the bank approves on-premises GPUs (AIR §1) |
| External or cloud AI | — | — | **NOT PLANNED, never** | Bank data confidentiality (DLP) |

**Summary.** About 25 capabilities are BUILT, all RULE-BASED apart from
descriptive statistics. One statistical forecast is BUILT-HIDDEN. ML and
generative capabilities are all PLANNED.

**History enhances, it never gates (Owner, 2026-12-24).** Operational
analysis runs from day one on any window (contracts §3.6). Historical alerts,
labelled feedback and on-premises hosting improve the planned tiers. The day
counts in this table describe what improves accuracy; they are not
prerequisites. The validation gates still apply.

---

## Page 2: Architecture review (scalability, AI architecture, security, on-premises readiness)

**Priority:** NOW = before any demonstration on bank premises; NEXT = before
the pilot; LATER = before production.

### Scalability

| # | Finding | Evidence | Priority |
|---|---|---|---|
| S-1 | **All analysis is in memory, one process, recomputed per run.** It is fine for shift-sized synthetic sets (Tala's baseline: about 200 alerts per country in seconds) but unproven at bank volume. | `intelligence.analyse()`; `web/server.py` builds the store at start-up | NEXT: measure on a generated 50k-alert day per country (`synthetic.py`) and record the result as a pilot entry criterion |
| S-2 | **Requests are serialised.** `ThreadingHTTPServer` with one lock per App, standard-library `http.server`. Adequate for a handful of analysts per country, not a NOC floor. | `server.py:44`, `:464`; `App.lock` | LATER: one process per country (this already fits ADR-013) behind the bank's reverse proxy. A framework change needs an ADR. |
| S-3 | **No alert archive.** Every run sees only its input, so history-based statistics and ML cannot start. | intelligence-roadmap §1 | NEXT: append-only JSON lines per country per day with a hash manifest (TA §2a). A database only if S-1 shows it is needed. |
| S-4 | **Correlation pairs are quadratic per country** (`correlation.py:260`–`275`), bounded by the 10-minute window. Fine for now. | — | LATER: index episodes by time bucket if S-1 shows it matters |

### AI architecture

| # | Finding | Priority |
|---|---|---|
| A-1 | **Where AI plugs in:** a separate, offline `cmon_ai/` side-car per country, reading the archive and the knowledge base and writing **proposals only** to a proposals store that rules never read (as `kb.py` already does with INFERRED edges). No AI component sits in the request path or in `briefing.py`. | NEXT (statistics); LATER (ML, SLM) |
| A-2 | **The SLM** (the assistant, document extraction) runs on its own approved VM with egress blocked, behind a narrow interface that takes facts in and returns a checked draft. Every draft is validated against `progressive_view` facts before display, and labelled. Hardware: AIR §8 (CPU first; GPU optional). | LATER (D7) |
| A-3 | **Human approval is structural.** Proposals become DOCUMENTED only through three-role approval recorded in the ledger. Rules 1–4 and four-eyes are untouched. | Holds now |
| A-4 | **Contract rule for new fields** (Omar's `correlation_graph`, Dev-2's asset, EOL and location sources): additive only; each item carries `label` and `method`; DOCUMENTED edges only; inventory identity only (EOL columns not read before P4, MR-8); no change to existing hashes without a `--diff` review. | NOW |

### Security

| # | Finding | Evidence | Priority |
|---|---|---|---|
| X-1 | **No authentication.** Names are typed in. Binding is localhost by default. Four-eyes compares names, not identities. | `server.py:6`–`15` | **NOW** for any shared network: bank SSO or directory (OQ-3) |
| X-2 | **Country scoping is good.** Every route needs a country; other countries get a logged 404 (R10.11, A-4); exports are country-scoped. | `server.py:239`–`243`, `:347`–`356` | Holds |
| X-3 | **Input limits.** 64 KB general body cap, 2 MB for intake, 10,000 rows, 413 above the limit, and mapping errors returned as 400. There is no rate limiting. | `server.py:56`; `intake.py` | NEXT: rate limit at the reverse proxy |
| X-4 | **XSS.** Output is escaped and bidi-isolated (`index.html:241`–`242`); CSP and `nosniff` headers are sent (`server.py:403`–`404`); Lara's `kb_xss` and `ui_sec` suites pass. New portal components must pass the same suites. | — | Holds. NOW for every new component. |
| X-5 | **The ledger is hash-chained but held in memory.** A restart loses decisions and audit, and there is no file persistence. | `ledger.py:151` (no file I/O) | **NEXT:** append-only file per country, verified at start-up, using the side-log rules already designed (Q7, Q7a) |
| X-6 | **Personal data.** The intake refuses `@` and long digit runs in free text (MR-9). The audit-trail design (AIR §7) is not built. | `intake.py:512`–`515` | NEXT |
| X-7 | **External requests.** None by default; web fonts are opt-in (`server.py:125`). The no-network test covers the core. | — | Holds. Drop the opt-in for bank builds (LATER). |

### On-premises readiness

| # | Finding | Priority |
|---|---|---|
| D-1 | **Packaging is a strength.** Standard library only (`pyproject.toml:12`, `dependencies = []`), Python 3.11 or later, installed as a wheel. No offline mirror is needed for the core. | Holds |
| D-2 | **Missing for a bank deployment:** a service wrapper (systemd or Windows service), configuration files per country, TLS (terminated at the bank proxy), log rotation and a log format for the SOC, a backup of the ledger and archive (after X-5), and a health endpoint. | NEXT |
| D-3 | **Missing operating process:** a release checklist (tests, hashes, `--diff` review), a vulnerability review, and a DLP review of mappings. | NEXT |
| D-4 | **AI hosting** (an approved VM, model registry, drift monitoring) is not needed until ML or SLM. | LATER |

**Top three, in order:**
1. Authentication (X-1).
2. A persistent ledger (X-5) and an alert archive (S-3).
3. A volume test (S-1).

Nothing in today's design blocks on-premises deployment. These are missing
pieces, not redesigns.

*Adam (Lead AI Architect). If it isn't in an ADR, it wasn't decided.*
