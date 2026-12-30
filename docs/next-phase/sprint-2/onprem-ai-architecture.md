# CMON on-premises AI architecture (design for Owner review)

**Owner:** Adam (Lead AI Architect). Date: 2026-12-23.

**Status: DESIGN ONLY.** Nothing here is implemented without the Owner's
review.

**Refines, without repeating:**
- [../ai-capabilities/ai-implementation-roadmap.md](../ai-capabilities/ai-implementation-roadmap.md)
  (**AIR**: tiers T1–T5, phases A–D, gates, data minimums);
- [../platform-reassessment/intelligence-roadmap.md](../platform-reassessment/intelligence-roadmap.md)
  (what genuinely needs ML or an SLM);
- [../sprint-1/capability-classification.md](../sprint-1/capability-classification.md)
  (today, nothing is ML or generative).

**Non-negotiable restrictions:**
- no external API or network egress;
- country segregation in every store and process;
- **no LLM or SLM in the core or the briefing**: generative output is
  advisory, comes from a separate service, and always cites its sources;
- rules decide escalation (ADR-001);
- four-eyes approval and three-role knowledge approval are unchanged;
- synthetic data until D7 / SDN-9.

## 1. Components

```mermaid
flowchart LR
  subgraph Z1[Zone A - CMON application zone, per country]
    ING[Ingestion and mappings<br/>intake.py]:::b
    ARC[(Alert archive<br/>append-only, hashed)]:::n
    KB[(Approved KB<br/>reference.py, kb.py)]:::b
    CORE[Deterministic core<br/>grouping, lifecycle, correlation,<br/>briefing Rules 1-4]:::b
    PROG[progressive_view<br/>portal and API]:::b
    LED[(Ledger<br/>decisions, approvals, feedback)]:::b
    PROP[(Proposals store<br/>INFERRED, never read by rules)]:::b
  end
  subgraph Z2[Zone B - AI zone, per country, egress blocked]
    FEAT[Feature and dataset builder<br/>snapshot plus hash]:::n
    STAT[Statistical jobs<br/>baselines, lift, precursors]:::n
    ML[ML jobs<br/>clustering, anomaly, link prediction, ranking]:::n
    REG[(Model registry<br/>cards, versions, gate results)]:::n
    IDX[(RAG index<br/>KB text, runbooks, approved decisions)]:::n
    SLM[SLM service<br/>retrieve, draft, check_draft]:::n
  end
  ING --> ARC
  ING --> CORE
  KB --> CORE --> PROG
  ARC --> FEAT
  KB --> FEAT
  LED --> FEAT
  FEAT --> STAT --> PROP
  FEAT --> ML --> PROP
  ML --- REG
  KB --> IDX
  LED --> IDX
  PROG -->|facts only| SLM
  IDX --> SLM
  SLM -->|cited, checked draft, labelled GENERATIVE| PROG
  PROP -->|human approval, 3 roles, ledger| KB
  classDef b fill:#dfe9d8,stroke:#4a6b3a
  classDef n fill:#f4e3c9,stroke:#8a5a1f
```

Green components are built; amber components are proposed.

- **Data flows into the AI zone only through read-only snapshots.**
- **The AI zone writes only:**
  - **proposals**, which become knowledge only after human approval;
  - **drafts**, which are displayed and labelled, never decided on.
- **No arrow goes from the AI zone into `CORE` or the briefing.**

## 2. Local ML models (T2 → T3)

**Owner direction, 2026-12-24: history enhances, it never gates.**
- From day one, CMON analyses any window (15 min to a custom range)
  against the knowledge base, with no history needed:
  - root-cause inference;
  - cross-layer correlation;
  - noise reduction;
  - dependency analysis;
  - potential business impact;
  - recommended actions.

  This is today's rule-based core (contracts §3.6).
- The "data that improves it" column below is **not a prerequisite.**
  - Each statistical or ML capability runs on whatever history exists.
  - It shows its sample size and confidence, and stays labelled INFERRED.
  - It gains accuracy as history grows.
- What still protects users is the **validation gate** (planted and unseen
  scenarios, shadow, Owner approval), not a fixed number of days.
- Retention is a separate governance decision.

| Capability | First technique (STATISTICAL) | ML when it is justified (T3) | Data that improves it (not a prerequisite) |
|---|---|---|---|
| Anomaly detection | Median/MAD baselines and change-points per key | Isolation forest or boosted model over many signals at once | 8–12 weeks of archive |
| Recurring patterns | Per-key periodicity, multi-day counts | HDBSCAN clustering and sequence mining across wordings | 90 days of episodes |
| Relationship discovery | Co-occurrence lift; shared host or IP | Link prediction (gradient-boosted trees) | 12 weeks; at least 50 decided proposals |
| Prediction | Precursor rules with lead time; Poisson recurrence | Hazard or boosted models | 8–12 weeks plus logged, scored predictions |
| Learning from decisions | Outcome rates (n ≥ 10, ≥ 5 days, never on CRITICAL) | Learning-to-rank, priority score (context only) | ≥ 50 approved records; ≥ 30 root causes |

**Libraries.** CPU-only, offline-installed wheels (scikit-learn, a gradient
boosting library, hdbscan), pinned by hash from the bank's mirror.

**Placement.** They live in the side-car only. The core stays standard
library. Adding these dependencies needs an ADR (the `cmon_ai` packaging
decision).

**Training data.** Training uses the country's own snapshot only. There is no
cross-country training unless the Owner and Compliance approve a policy that
allows it.

## 3. SLM and LLM integration, and RAG

**SLM (T4).** A quantised 1–8B open-weight model, served by a local runtime
on an approved VM. The model weights are imported once, verified by hash,
and come from a licence-approved list.

**Uses:**
- the assistant;
- summaries;
- extraction of relationships from free-text documents into proposals.

**Never:** decisions, severity, impact or configuration.

**Request contract:** facts in, draft out.
- **Input:** the `progressive_view` and KB facts for one country, plus the
  retrieved passages.
- **Output:** a draft whose every sentence cites a fact ID or passage ID.
- **`check_draft` (deterministic):**
  - every number and identifier must exist in the input facts;
  - every claim must carry a citation;
  - otherwise the draft is refused and the rule-based answer is shown.
- **Labels:** GENERATIVE, plus "advisory".
- **Prompt injection:** retrieved text is data, not instructions, and the
  injection test suite must pass (AIR §6).

**RAG.**
- **Corpus:**
  - approved KB text and dictionaries;
  - runbooks and SOPs (KB P3);
  - **approved** ledger decisions only, with personal identifiers replaced
    by role.
- **Retrieval order:**
  1. lexical (K1) first;
  2. embeddings (A1) only if they beat K1 recall@5.
- **Index:** one per country, rebuilt from approved versions and
  hash-stamped.
- **No fine-tuning on bank data.** Learning comes through approved knowledge
  and retrieval, not through changing model weights.

**LLM (T5).** Not planned. It is revisited only under AIR §1: an SLM fails
its gate after retrieval improvements, value is shown on synthetic data, and
the bank approves on-premises GPUs. The same contract and controls would
apply. **External LLMs are never used.**

## 4. Model governance

| Control | Design |
|---|---|
| **Registry** | A per-country registry, as files plus hashes. Each model card records: purpose, tier, training snapshot hash, features, metrics, gate results, approver, and expiry date. |
| **Versioning** | A model version is (code version, snapshot hash, parameters). Results are reproducible from the registry. |
| **Validation gates** | 1. Lara's planted scenarios.<br/>2. Her sealed, unseen scenarios: at least 20 per family; recall ≥ 0.70 and precision ≥ 0.80 proposed.<br/>3. Decisions byte-identical with the model on and off.<br/>4. Shadow on real data (Phase C).<br/>5. Owner approval per capability (AIR §6). |
| **Monitoring** | Logged predictions are scored against outcomes. Drift is checked with PSI or rank-correlation thresholds (AIR §9). Feedback acceptance rate is tracked. |
| **Rollback** | A switch per capability (registry flag). Switching off returns to the rule-based view, which is always present. One-step revert to the previous approved version. |
| **Audit** | Every model output shown cites the model version. Approval, enable, disable and rollback are ledger actions. Identity follows the audit-trail design (AIR §7, option A). |
| **Human approval** | Proposals are approved by three roles. Decisions keep four-eyes approval. No automatic learning loop writes to rules or knowledge. |

## 5. Infrastructure tiers (per country, or per shared AI zone with country partitions)

| Tier | When | Compute | Storage | Notes |
|---|---|---|---|---|
| **S0: today** | Now | The app VM; 2–4 vCPU, 8 GB RAM | < 10 GB | Standard library only |
| **S1: statistics** | Phase A/C | Add a side-car batch: 4–8 vCPU, 16 GB | Archive: about 1 KB per alert; 1M alerts/day ≈ 1 GB/day ≈ 400 GB per year, compressed about 5× | Nightly jobs |
| **S2: ML** | Phase B/D | 8–16 vCPU, 32–64 GB, CPU only | Plus snapshots, about 2× the archive window | No GPU needed |
| **S3: SLM** | Phase B (synthetic), C (real, after D7) | 16–32 vCPU, 32–64 GB (quantised); optional one GPU with 24–48 GB if latency fails | Models 5–20 GB; index under 50 GB | A separate VM |
| **S4: LLM** | Not planned | GPU servers | — | Only under AIR §1 |

**Isolation:**
- zone B has no route to the internet; outbound is denied by firewall and
  proxy;
- model artefacts arrive by an approved offline transfer;
- each country's data is in a separate directory, key and process;
- service accounts have least privilege;
- the AI zone reads snapshots and cannot write to the core or the ledger,
  except through approval APIs.

## 6. Architecture review: scalability, security, on-premises readiness

Details and evidence are in classification page 2. Ratings: NOW = before a
demonstration on bank premises; NEXT = before the pilot; LATER = before
production.

| Area | Finding | Rating |
|---|---|---|
| Security | **No authentication.** Names are typed in. Bank SSO is needed (X-1). | **NOW** |
| Security | All new components must pass the XSS and CSP suites (X-4) | **NOW** |
| Security | The ledger is hash-chained but held in memory only. A persistent, verified, per-country file is needed (X-5). | NEXT |
| Security | Rate limiting at the reverse proxy (X-3); the audit trail (X-6) | NEXT |
| Scalability | A volume test (50k alerts/day per country) as a pilot entry criterion (S-1) | NEXT |
| Scalability | An alert archive (S-3). It enhances patterns, learning and prediction, and is not a prerequisite for operational analysis. Retention is a governance decision. | NEXT |
| Scalability | One process per country behind the proxy; a framework change needs an ADR (S-2). Time-bucket correlation if needed (S-4). | LATER |
| Readiness | Service wrapper, per-country configuration, TLS at the proxy, SOC logs, backup, health endpoint (D-2); release and DLP checklist (D-3) | NEXT |
| Readiness | AI hosting: registry, drift monitoring, VM (D-4, §5) | LATER |
| Holds today | Country scoping and logged 404s; input limits; no external requests by default; standard library only, so no third-party supply chain in the core | — |

**Owner decisions needed:**
1. An ADR for side-car ML dependencies, installed from an offline mirror.
2. D7 hosting for the SLM VM.
3. Whether a shared AI zone with country partitions is acceptable, or one
   zone per country is required.
4. Bank SSO, which is a NOW item.

*Adam (Lead AI Architect). Design only. If it isn't in an ADR, it wasn't
decided.*
