# Production readiness: separate architecture and backlog (sponsor section 7)

Status: **proposed, not in scope.** Nothing here is built, deployed or
connected without sponsor approval. The bank's security, architecture and data
protection teams must review it, and it must follow bank standards wherever
they differ from this document.

## 1. Target architecture

```mermaid
flowchart LR
  subgraph Sources[Monitoring sources per country]
    S1[APM]:::s --- S2[Infra]:::s --- S3[Network]:::s
  end
  Sources -->|approved connector, mTLS,<br/>pull or bus| IN[Ingestion service]
  IN --> Q[(Message queue)]
  Q --> CORE[CMON core<br/>grouping, lifecycle, rules]
  CORE --> DB[(Relational DB<br/>row-level security by country)]
  CORE --> LED[(Ledger table<br/>append-only + hash chain)]
  LED --> WORM[(Write-once archive / SIEM)]
  UI[Web app] -->|SSO via bank IdP| API[CMON API + RBAC]
  API --> CORE
  API --> DB
  KB[(Knowledge store)] --> CORE
  LLM[Local model serving<br/>no egress]:::opt -.optional, D7.-> CORE
  API --> NOTIF[Approved paging / ITSM integration]
  classDef s fill:#eee
  classDef opt stroke-dasharray: 5 5
```

## 2. Topics

| Topic | Proposal | To confirm with the bank |
|---|---|---|
| **SSO** | OIDC or SAML through the bank identity provider. No local passwords. Short sessions. MFA according to bank policy. | IdP, protocol, session policy |
| **RBAC** | Roles: `analyst`, `approver` (shift lead), `knowledge_owner`, `cmon_admin`, `auditor` (read-only, including the ledger), `viewer`. Every role is scoped by **country** (and data center if needed). Four-eyes is enforced on identity: the approver's subject ID differs from the opener's and submitter's. | Role names, who grants them, joiner-mover-leaver process |
| **Persistent database** | Bank-standard relational database. Row-level security by country. Encryption at rest. Schema migrations versioned and reviewed. | Engine, hosting, retention |
| **Immutable audit** | The ledger table can only be inserted into (no update or delete grants, enforced by database permissions and triggers), plus the hash chain. A daily signed export goes to write-once storage or the SIEM, with a regular verification job. | Retention period, SIEM, legal hold |
| **Secure data integration** | Read-only connectors to monitoring tools through approved paths. mTLS. Data minimisation: only the fields CMON needs, with no personal data in alert text (scrubbing rules). Schema validation at the boundary, as the current `models.py` validation does. | Approved connectors, data classification of alert text |
| **Local model serving** | Only if D7 is approved. A model runs on bank-hosted hardware with no outbound network access. Model files are versioned and approved. Prompts and outputs are logged to the ledger. The model gets no write access to anything. | Hosting, hardware, model approval process |
| **Data segregation** | Country partitioning in the database, catalogue, knowledge store, logs and metrics. Possibly a deployment per country if data-residency rules require it (D11). | Residency rules per country |
| **Notifications** | Only through the bank's approved paging and ITSM integration, triggered by an **approved** incident, never by a system recommendation alone. | Target system, message content |
| **High availability and DR** | Stateless API and core instances behind a load balancer. Database with a synchronous replica, and a DR site per residency rules. RPO and RTO set by the business. Regular restore tests, including ledger verification after restore. | RPO and RTO, DR site |
| **Operations** | Health checks, metrics, structured logs without alert payloads, vulnerability scanning, dependency pinning, change management. | Bank standards |

## 3. Production backlog (separate from the intelligence backlog)

| ID | Item | Depends on |
|---|---|---|
| PR-01 | SSO integration and identity-based four-eyes | Bank IdP access |
| PR-02 | RBAC with country scoping | PR-01 |
| PR-03 | Persistent database, migrations, row-level security | Bank database standard |
| PR-04 | Ledger in the database with insert-only permissions, plus a write-once export and verification job | PR-03, B-01 |
| PR-05 | Ingestion connector for one synthetic-to-test source, then one approved real source in a pilot country | Security approval |
| PR-06 | Alert text scrubbing and data classification | Data protection review |
| PR-07 | Approved notification integration | ITSM/paging approval |
| PR-08 | HA deployment and DR plan, with restore test | Infrastructure |
| PR-09 | Local model serving environment (only if D7 is approved) | Sponsor, infrastructure, model approval |
| PR-10 | Security review, penetration test, operational runbook for CMON itself | All of the above |

**Gate:** no production data enters CMON before PR-01 to PR-04 and PR-06
are complete and approved.
