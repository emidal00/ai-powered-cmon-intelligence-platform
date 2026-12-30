# Knowledge source intake checklist (six sources)

Status: **ASSESSMENT ONLY.** No code; nothing is loaded. This document
complements `business-alignment.md`, which covers source roles, duplication
rules and relationship status, and does not repeat it.

Author: Abd (Business Analyst). All examples are synthetic.

## 0. Ground rules for intake

1. **Only today's catalogue is mandatory for Alert Intelligence.** The
   catalogue is built from the Application Dictionary and Application
   Architecture minimums in §1 and §2. Every other source, and every optional
   field, is enrichment. Correlation, grouping, ranking, recommendations and
   escalation run without them.
2. **Absent means visible, never invented.** A missing field gives one of
   three results, named in each table:
   - **VISIBLE:** the alert or item is still shown and processed.
   - **UNKNOWN:** the value is stated as "Unknown" with what would resolve
     it.
   - **MK:** a missing-knowledge item (M-items for incidents; the
     MISSING KNOWLEDGE class for Monitoring Intelligence findings,
     business-alignment §3).

   No value is guessed from names, and no relationship is inferred into use
   without approval.
3. **Synthetic first.** Real extracts stay inside the bank environment and
   are used only after the Owner approves real data (BQ-15). For the
   demonstration, send **format samples**: the real column headers with
   invented values (§7).
4. **Per country.** Every row carries, or is filed under, one country code.
   Rows that mix countries are refused.
5. **Wait for Adam's branch check (W).** The Owner's earlier Copilot
   implementation (FastAPI, Streamlit) may already define file formats,
   column names or IDs. Fields marked **W** keep their business meaning, but
   their final name, format and ID scheme wait for that result, so existing
   data does not have to be reshaped twice.

Column key:
- **Req.:** **MIN** (minimum CMON needs from this source) or **OPT**.
- **Phase:** KB phase P1 to P4.
- **Use:** the use cases it serves. A is cross-layer correlation, B is
  Monitoring Intelligence, C is noise reduction.

## 1. Application Dictionary

| Field | Req. | CMON field | If absent | Phase | Use |
|---|---|---|---|---|---|
| Application ID and name | MIN | `application_id`, `name` (W: ID scheme) | Row refused (an application cannot exist without an ID) | P1 | A B C |
| Components of the application (name or host per component) | MIN | `components[].resource_id`, `application_ids` (W: ID scheme) | Alerts from unlisted components are VISIBLE, unmapped, with M1 | P1 | A B C |
| Component type or layer (API, microservice, middleware, database, network, storage, host) | MIN | `category`, `role` | Category from the alert itself; role `other`. The F1 "deepest" feature is weaker, but the alert stays VISIBLE | P1 | A C |
| Criticality | OPT (proposed, BQ-30) | `criticality` | UNKNOWN, which forces full review at MAJOR or above. **Today the loader refuses a missing value**; BQ-30 proposes allowing UNKNOWN | P1 | A B |
| Owner team, on-call reference | OPT (proposed, BQ-30) | `owner_team`, `oncall_ref` | UNKNOWN; "owner not verified" (SD-5). CALL still recommended. Today required at application level (BQ-30) | P1 | A B |
| Customer-facing flag, business services | OPT | `customer_facing`, `business_services` | Not stated; customer impact stays UNKNOWN anyway (R9.9) | P1 | A |
| Purpose, business functions | OPT | `purpose`, `business_functions` (proposed) | Shown as "Not in supplied knowledge" | P1 | A |
| Hostname and IP per component | OPT | `hostname`, `ip_addresses` (K-1), or the inventory first (BQ-29) | Alerts reported by IP or hostname are VISIBLE, unmapped, with M1 | P1 | A B |
| Customer-impact evidence fields (field, threshold) | OPT | `customer_impact_evidence_fields` | Customer impact stays UNKNOWN | P1 | A |
| Monitoring tools per component | OPT | `monitored_by` | M2 "not monitored" cannot be distinguished from "unknown". Monitoring Intelligence uses Defined Alerts instead | P1 | A B |

## 2. Application Architecture

| Field | Req. | CMON field | If absent | Phase | Use |
|---|---|---|---|---|---|
| Dependencies between components (from, to, type: calls, stores in, runs on, routes via, load balanced by, publishes to, consumes from, authenticates via) | MIN | `dependencies{from, to, type}` | Components with no edges are **not correlated** with others (VISIBLE, separate situation, M-items). A MISSING relationship is listed | P1 | A C |
| Source document and version for each relationship | MIN | Provenance (RA K-3; business-alignment §1.4) | The edge cannot be DOCUMENTED, so it is not used | P1 | A |
| Integrations with external systems | OPT | Component role `external` plus edges (proposed) | External failures appear only as symptoms on internal components | P1 | A |
| Transaction flows per business function (ordered steps) | OPT | `flows[]` (K-2, proposed) | "Function scope unknown; dependency topology used" (business-alignment A2) | P1 | A C |
| Redundancy (active-active, active-passive, cluster, LB pool, minimum healthy) | OPT | `redundancy_groups` (K-2, proposed) | Impact reading UNKNOWN; no "reduced redundancy" statement (RD-16) | P1 | A B |
| Data centre of each component | OPT | `data_center` | Empty; no site statement | P1 | A |

## 3. CMON Dictionary (optional enrichment; BQ-27)

| Field | Req. | CMON use | If absent | Phase | Use |
|---|---|---|---|---|---|
| Alert record structure: field names and meanings (W) | OPT, **high value** | Maps the bank's alert export onto the CMON alert model (`alert_id`, `timestamp`, `resource_id`, `source`, `category`, `severity`, `title`, `state`, `attributes`) | Mapping agreed by hand for each export | P1 | A B C |
| Severity scale per tool, and its meaning (W) | OPT, **high value** | `tool_severity` → CMON `severity` mapping, so Rule 1 sees CRITICAL correctly | Mapping agreed by hand; an unknown severity value is refused at intake, never guessed | P1 | A B C |
| Terms and abbreviations | OPT | Glossary for explanations; retrieval corpus (K-4) | Explanations use the raw terms | P1 | A |
| State values (OK, RESOLVED and similar) | OPT | Recovery recognition (R1.1) | BASE vocabulary; unknown states are treated as problems (the safe direction) | P1 | C |
| Thresholds and monitoring logic (descriptive) | OPT | Explains meaning only. Configured values come from Defined Alerts (DUP-2) | — | P1 | B |
| Database tables (W) | OPT | Intake mapping only | — | — | — |

## 4. Defined Alerts (Monitoring Intelligence only)

Business fields as in BR §3 and AR §1.3. Intake minimum:

| Field | Req. | If absent | Phase | Use |
|---|---|---|---|---|
| Tool, rule name or ID (W), target host, IP or component | MIN | A row without a target is listed as an orphan (MC-9); it is never dropped | P1 | B |
| Check or metric, severity, enabled | MIN | The finding is MISSING KNOWLEDGE for that rule | P1 | B |
| Threshold, operator, duration | OPT (MIN for threshold checks) | Threshold findings are not raised | P1 | B |
| Schedule, owner team, last modified, operational context | OPT | MC-12 not raised; MC-9 age not raised; context not quoted | P1 | B |
| Rule ID carried on actual alerts | OPT (decided optional) | Matching ladder ML-2 or ML-3 with lower confidence (BR §10.4) | P1 | B C |

**Alert Intelligence never reads this source** (AC-MI-1).

## 5. Infrastructure Assets, Versions and EOL (identity now, EOL later)

| Field | Req. | If absent | Phase | Use |
|---|---|---|---|---|
| Record ID (W), hostname, IP, country | MIN for any use | The source is not used. "Inventory not available" line (AR MC-1) | P1 | A B |
| Asset type, environment, operational status | OPT | All assets are treated as in scope, at lower confidence; non-production is not excluded | P1 | B |
| Data centre, support team, last verified | OPT | Missing information; freshness unknown caps confidence at MEDIUM | P1 | B |
| Product, version, vendor, support and EOL dates | OPT | "Lifecycle unknown", never "supported" (EL-07) | **P4** | context |

## 6. Infrastructure Location Mapping (planned)

| Field | Req. | If absent | Phase | Use |
|---|---|---|---|---|
| Component or host → hosting platform (Power machine, HCI cluster, hypervisor, chassis) | MIN for any use | No shared-hosting statement. Hosting-level blind spots are not assessed (MK) | P1 (when supplied) | A B |
| Hosting platform ID, type (W), data centre | MIN | As above | P1 | A B |
| Cluster membership and redundancy of the hosting layer | OPT | Hosting impact reading UNKNOWN | P1 | A |

These rows become `runs_on` / `hosted_on` edges. The hosting roles depend on
BQ-31.

## 7. What to send first: the smallest useful set for the Mobile Banking demonstration

Send **format samples**: the real column headers or document structure, with
5 to 20 **invented** rows. No real hostnames, IPs, names or data.

| # | Item | Why it is needed | Mandatory for the demo? |
|---|---|---|---|
| 1 | Application Dictionary entry for Mobile Banking: application ID, name, purpose, criticality, owner team, component list with type or layer, and hostname or IP | Understanding the application (DM-1); mapping alerts | **Yes** |
| 2 | One architecture document set for Mobile Banking, covering components, dependencies and integrations, plus **one** transaction flow (for example login or fund transfer) | Dependency path, cross-layer correlation, excluding unrelated alerts (DM-2 to DM-4) | **Yes** (the flow is optional, but makes DM-4 stronger) |
| 3 | One sample export of actual alerts (one shift, all tools) with its field list | The operational input (DM-3, DM-5, DM-7) | **Yes** |
| 4 | CMON Dictionary pages: alert record structure and severity scales | Correct field and severity mapping, so Rule 1 is right | Strongly recommended |
| 5 | Defined Alerts export for the Mobile Banking components (one or two tools) | Blind-spot demonstration (DM-6) | Yes for DM-6 only |
| 6 | Inventory rows for the Mobile Banking hosts (identity columns only) | MISSING KNOWLEDGE versus CONFIRMED GAP (DM-6) | Optional |
| 7 | Location Mapping rows for the Mobile Banking hosts (Power or HCI) | Shared hosting dependency (A5) | Optional |

Not needed for the demonstration: EOL and version dates, runbooks, change
calendar, history beyond one shift, and feedback.

## 8. Field choices waiting for Adam's branch check (W)

| Item | Why it waits |
|---|---|
| ID schemes for applications, components and alerts | The earlier implementation may already use IDs that existing data depends on |
| File formats and column names (CSV, Excel, JSON) for every source | Its ingestion code may define them. Reuse them rather than inventing a second format |
| The alert export field mapping and severity scales | Its alert analysis may already map them |
| The CMON Dictionary structure and database tables | It may hold the CMON data model |
| Defined Alerts rule ID format; inventory record ID; hosting type values | Possibly present in its data models |

Until that result arrives, the business meanings above stand and only names
and formats are open.

Abd (Business Analyst)
