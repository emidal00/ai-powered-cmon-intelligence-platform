# Enterprise context and CMON logical architecture

Package v2, after sponsor decision. Owner: Architect.

The strategic objective is **CMON Intelligence**: operational decision
support for monitoring alerts. CMON is not a standalone incident-management
system. It hands approved decisions to the bank's existing ITSM and paging
tools (production track) and does not replace them.

## 1. Enterprise context

Centralised deployment with strict country segregation is the preferred model
(sponsor decision 8). It is subject to regulatory and security validation.
Real bank data stays inside an approved bank environment (sponsor decision 6).

```mermaid
flowchart LR
  subgraph EXT[Outside the bank]
    XAI[External AI APIs<br/>BLOCKED by DLP]
    INET[Internet]
  end

  subgraph BANK[Approved bank environment: production / pilot, real data only after the production gate]
    subgraph SRC[Monitoring sources, per country JO / IQ / AE / SA]
      APM[APM]
      OS[OS / infra agents]
      DBM[Database monitoring]
      NET[Network SNMP]
      STO[Storage management]
      GWM[Gateway / service mesh]
      LOG[Log analytics]
      PRB[Synthetic journey probes]
    end
    CMDB[(CMDB / service catalogue)]
    KBS[(Runbooks, known errors)]
    IDP[Bank identity provider SSO]
    ITSM[ITSM and paging]
    SIEM[(SIEM, owned by Security)]
    WORM[(Write-once archive<br/>independent of CMON admins)]
    TSA[Bank timestamp authority<br/>optional anchor]

    subgraph CMONZ[CMON zone, centralised, country-segregated]
      CMON[CMON Intelligence<br/>rules decide]
      MODEL[Local model serving zone<br/>NOT approved for real data yet<br/>no egress]
    end

    SRC -->|read-only connectors, mTLS| CMON
    CMDB -->|approved export, versioned| CMON
    KBS -->|approved items only| CMON
    IDP -->|OIDC/SAML, country-scoped roles| CMON
    CMON -->|approved incidents only| ITSM
    CMON -->|ledger stream| SIEM
    CMON -->|signed ledger exports| WORM
    CMON -->|chain-head hashes| TSA
    MODEL -.future, separate approval.- CMON
  end

  subgraph LAB[Development and evaluation environment: synthetic data only]
    PROTO[CMON prototype<br/>this repository]
    SLMPOC[Local SLM PoC<br/>sponsor decision 6: allowed on synthetic data]
    PROTO -.offline evaluation files.- SLMPOC
  end

  CMON -. no connection .- XAI
  LAB -. no real data .- BANK
```

| Boundary | Rule |
|---|---|
| Bank / outside | No external AI API and no outbound calls from CMON. DLP stays in force. |
| Approved bank environment | The only place real alert data may exist. The production gate (PR-01 to PR-04, PR-06 and PR-11) applies before any real data enters ([production-readiness.md](production-readiness.md)). |
| Local model serving zone | Inside the approved environment, with no egress. **Not approved for real data.** Using it with real data needs a separate sponsor decision (D7, partly open). |
| Development and evaluation environment | Synthetic data only. This repository and the local SLM proof of concept live here (sponsor decision 6). |

## 2. CMON logical architecture and segregation enforcement points

Country segregation is enforced at the **data, API, retrieval, authorization
and audit** layers, plus the processing layer, not in the user interface
alone (sponsor correction (c)).

```mermaid
flowchart TD
  UI[Web UI / exported preview<br/>display only] --> API
  subgraph API_L[API layer]
    API[CMON API<br/>E2: every request carries a country scope;<br/>queries without a scope are rejected]
    AUTHZ[Authorization<br/>E4: RBAC roles scoped by country;<br/>four-eyes on identity]
    API --> AUTHZ
  end
  AUTHZ --> PIPE
  subgraph CORE[Intelligence core: pure functions, no network]
    PIPE[E0: partition by country<br/>before any processing]
    PIPE --> CLS[Classify + normalise]
    CLS --> GRP[Group + recovery placement]
    GRP --> LCY[Episode lifecycle + recovery evidence]
    GRP --> COR[Correlation + ranking]
    LCY --> ASM[Evidence, recommendation,<br/>missing info, risk tier]
    COR --> ASM
  end
  subgraph RET[Retrieval layer]
    REF[(Reference data per country<br/>catalogue, dictionaries)]
    KB[(Knowledge items per country)]
    RIX[E3: lookups keyed by country;<br/>separate files / indices per country,<br/>not a filter on a shared index]
    REF --- RIX
    KB --- RIX
  end
  RIX --> CLS
  RIX --> COR
  subgraph DATA[Data layer]
    ST[(Alerts, groups, incidents<br/>E1: partitioned by country;<br/>row-level security; per-country keys in production)]
  end
  subgraph AUD[Audit layer]
    LED[(Decision ledger<br/>E5: one hash chain per country;<br/>every entry carries country)]
    ANC[External anchoring + independent copies]
    LED --> ANC
  end
  ASM --> ST
  API --> ST
  AUTHZ --> LED
  ASM --> LED
```

### Enforcement points

| Point | Layer | Mechanism | Prototype (Sprint 1–2) | Production |
|---|---|---|---|---|
| E0 | Processing | `analyse` partitions alerts, heartbeats **and `as_of`** by country first, and each stage asserts a single country. The grouping key includes country. Correlation runs per country. Totals are per country, with no cross-country sum (v2.1, QA-D-10, QA-D-19). | Built in this delivery (R10.1, R10.6, R10.7) | Same code |
| E1 | Data | Every record carries `country`. Separate partitions per country. | Every model has `country`; reference files sit in per-country directories | Row-level security by country, per-country encryption keys, no cross-country joins in views |
| E2 | API | The country scope comes from the caller's identity and is applied to every query. An incident can never mix countries. | Cross-country incident rejected (exists). **v2.1:** `?country=` is **mandatory** on `/api/state` (400 without it). Another country's ID returns the same 404 as an unknown ID and is logged as `access_denied`. The preview export requires `--country` and embeds one country only (R10.3 amended). Synthetic per-country role scopes are checked by the workflow (R10.9). There is no real identity yet: gap G4. | The scope claim comes from the SSO token. Requests outside the scope return 403 and are logged. |
| E3 | Retrieval | Catalogue, dictionary and knowledge lookups are keyed by country. One index per country. | `ReferenceData` holds one country; the catalogue API takes a resource ID only (R10.2); caches keyed by `(country, resource_id)` (v2.1, R10.8) | Separate stores or indices per country, including any future vector index (K2) |
| E4 | Authorization | Roles are granted per country. The approver must hold the role in the same country and differ from the opener and submitter by identity. | Typed names only (G4); four-eyes by name | RBAC on IdP groups (PR-01, PR-02) |
| E5 | Audit | Each country has its own ledger chain. Entries carry country. Cross-country access attempts are logged. Auditors are country-scoped. | Sprint 2: per-country chains in memory | Insert-only store, independent copies, external anchoring ([production-readiness.md, section 2](production-readiness.md#2-tamper-evident-audit-design-sponsor-correction-a)) |

The UI only displays what the API returned, so it is not an enforcement point.
Hiding something in the UI is never relied on.

## 3. Component responsibilities

| Component | Responsibility | Not responsible for |
|---|---|---|
| Intelligence core | Classification, grouping, lifecycle, correlation, ranking, explanation, tier | Notifications, closure, suppression, remediation (sponsor decision 10) |
| Reference data | Catalogue, dictionaries: versioned and approved | Editing itself. Changes come only through approved versions (sponsor decision 7). |
| Workflow | Incidents, review, submit, approve or return; closure in Sprint 2 | Automatic closure (sponsor decision 3) |
| Ledger | Append-only record of every recommendation and human action | Being tamper-proof on its own (sponsor correction (a)) |
| Model serving (optional) | Drafting or suggestions behind an interface, with a deterministic default | Any decision, severity, tier or customer impact (ADR-001) |
