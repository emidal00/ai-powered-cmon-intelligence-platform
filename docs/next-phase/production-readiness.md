# Production readiness: separate architecture and backlog

Package v2, after sponsor decision. Status: **design only, not in scope.**
Nothing here is built, deployed or connected without sponsor approval. The
bank's security, architecture and data-protection teams must review it, and
it must follow bank standards wherever they differ from this document.

Sponsor positions that apply:
- Centralised deployment with strict country segregation is preferred,
  subject to regulatory and security validation (decision 8).
- Real bank data stays in an approved bank environment. Local models are for
  evaluation and synthetic proof of concept only (decision 6).
- No automatic suppression, remediation or closure (decision 10).

## 1. Target architecture

```mermaid
flowchart LR
  subgraph Sources[Monitoring sources per country]
    S1[APM]:::s --- S2[Infra / OS]:::s --- S3[Network]:::s --- S4[DB / storage / gateway]:::s
  end
  Sources -->|approved read-only connector, mTLS;<br/>alerts + heartbeats| IN[Ingestion service<br/>validate, scrub, tag country]
  IN --> Q[(Queue, partitioned by country)]
  Q --> CORE[CMON core<br/>stateless, per-country partitions]
  CMDB[(CMDB export, approved, versioned)] --> REF[(Reference data per country)]
  REF --> CORE
  CORE --> DB[(Relational DB<br/>row-level security by country,<br/>per-country keys)]
  CORE --> LW[Ledger writer service<br/>sole INSERT identity]
  LW --> LED[(Ledger tables<br/>insert-only, per-country chains)]
  LED --> SIEM[(SIEM, owned by Security)]
  LED --> WORM[(Write-once storage,<br/>owned by Security)]
  VER[Independent verification job<br/>run by Security / Audit identity] --> LED
  VER --> WORM
  VER --> SIEM
  UI[Web app] -->|SSO via bank IdP| API[CMON API<br/>country scope from token + RBAC]
  API --> CORE
  API --> DB
  API --> LW
  KB[(Knowledge store per country)] --> CORE
  LLM[Local model serving<br/>no egress, NOT approved for real data]:::opt -.future, D7.-> CORE
  API --> NOTIF[Approved ITSM / paging<br/>approved incidents only]
  classDef s fill:#eee
  classDef opt stroke-dasharray: 5 5
```

## 2. Tamper-evident audit design (sponsor correction (a))

A SHA-256 hash chain makes changes **detectable** by anyone who still holds an
earlier, trusted chain-head value. It does not stop an actor who can rewrite
the whole table and recompute every hash. The ledger is therefore described
as **tamper-evident**, and production adds independent layers of protection:

| Layer | Control | What it defends against |
|---|---|---|
| 1. Restricted write access | Only the ledger-writer service identity holds `INSERT` on the ledger tables. **No identity holds `UPDATE` or `DELETE`**, including CMON administrators and application DBAs. A database trigger rejects updates and deletes as a second barrier. Schema changes go through change management and are themselves logged. Break-glass access is dual-controlled and alerts Security. | Routine or accidental edits; a compromised CMON application account |
| 2. Separation of duties | CMON administrators cannot administer the SIEM, write-once storage or verification job, and the reverse | One insider altering both the ledger and its copies |
| 3. Independent copies | Every entry is streamed to the SIEM within minutes. A daily signed export goes to write-once (object-lock) storage owned by Security. | Loss or rewriting of the primary store |
| 4. External anchoring | For each country, the current chain-head hash and sequence number are published every hour (D22) to systems outside CMON's control: the SIEM, write-once storage, and optionally a bank timestamp authority (RFC 3161 style) | Whole-chain recomputation. A rewrite is detectable back to the last anchor. |
| 5. Independent verification | A scheduled job under a Security or Audit identity recomputes each country chain, compares it with the anchors and the copies, and raises an alert on mismatch. It also runs after every restore. | Silent divergence |
| 6. Signing (optional) | The ledger writer signs each anchor with a key held in the bank HSM | Forged anchors |

Residual risk, stated plainly: an actor who controls the ledger writer **and**
every anchor target **and** the verification job could still rewrite history.
Separation of duties makes that collusion, not a single failure. The
undetected window is bounded by the anchoring interval.

## 3. Country segregation in production (sponsor correction (c))

| Layer | Control |
|---|---|
| Data (E1) | Country column on every table; row-level security; per-country encryption keys; views never join across countries; backups taggable per country |
| API (E2) | Country scope taken from the SSO token, never from a request parameter alone. Every query is scoped. Out-of-scope requests return 403 and are logged as `access_denied`. |
| Retrieval (E3) | Reference data, knowledge items and any vector index stored **per country** as separate indices or schemas, not filtered from a shared one |
| Authorization (E4) | Roles granted per country; four-eyes on identity (subject IDs), and the approver must hold the approver role in that country |
| Audit (E5) | One ledger chain per country, per-country anchors, country-scoped auditor roles, cross-country access attempts logged |
| Processing (E0) | Partition by country before any processing (same code as the prototype) |
| Logs and metrics | No alert payloads in operational logs; metrics tagged by country and environment |

If a regulator requires data residency in a country, the same design deploys
per country without code changes, because every component already processes
one country per partition (D11).

## 4. Other topics

| Topic | Proposal | To confirm with the bank |
|---|---|---|
| **SSO** | OIDC or SAML through the bank identity provider; no local passwords; MFA according to policy | IdP, protocol, session policy |
| **RBAC** | `analyst`, `approver`, `owner_validator` (technical or application owner, sponsor decision 7), `knowledge_owner` (independent approver), `cmon_admin`, `auditor` (read-only), `viewer`, each scoped by country | Role names, joiner-mover-leaver |
| **Persistent database** | Bank-standard relational database, encryption at rest, reviewed migrations | Engine, hosting |
| **Secure integration** | Read-only connectors for alerts **and heartbeat or last-poll status** (needed for recovery validation, D21); mTLS; data minimisation; text scrubbing | Approved connectors, data classification |
| **Reference data** | Approved CMDB export, versioned, at least daily (D20); dictionaries through the change workflow | CMDB owner |
| **Local model serving** | Only after a further decision (D7). Bank-hosted, no egress, pinned weights, no write access, prompts and outputs in the ledger | Hosting, model approval |
| **Notifications** | Only through approved ITSM or paging, triggered by an **approved** incident, never by a system recommendation alone | Target system |
| **HA and DR** | Stateless API and core, replicated database, DR per residency rules, restore tests including ledger verification | RPO and RTO |
| **Operations** | Health checks, metrics, structured logs without alert payloads, vulnerability scanning, dependency pinning | Bank standards |

## 5. Production backlog (separate from the intelligence backlog)

| ID | Item | Depends on |
|---|---|---|
| PR-01 | SSO integration and identity-based four-eyes | Bank IdP access |
| PR-02 | RBAC with country scoping, including owner-validator and knowledge-owner roles | PR-01 |
| PR-03 | Persistent database, migrations, row-level security, per-country keys | Bank database standard; D11 validation |
| PR-04 | Ledger: insert-only writer identity, triggers, SIEM stream, write-once export, external anchoring, independent verification job | PR-03, Sprint 2 ledger, D22 |
| PR-05 | Connectors for alerts and heartbeats: synthetic-to-test first, then one approved real source in a pilot country | Security approval, D21 |
| PR-06 | Alert text scrubbing and data classification | Data protection review |
| PR-07 | Approved notification integration | ITSM/paging approval |
| PR-08 | HA deployment and DR plan, with restore test and ledger verification | Infrastructure |
| PR-09 | Local model serving environment (only after D7) | Sponsor, infrastructure, model approval |
| PR-10 | Security review, penetration test, operational runbook for CMON itself | All of the above |
| PR-11 | Regulatory and security validation of centralised deployment (decision 8) | Compliance, Security |
| PR-12 | CMDB export pipeline to catalogue format, with approval | D20 |

**Gate:** no production data enters CMON before PR-01 to PR-04, PR-06 and
PR-11 are complete and approved.
