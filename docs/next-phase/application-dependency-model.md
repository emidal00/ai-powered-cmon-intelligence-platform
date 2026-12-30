# Application catalogue and dependency model

Package v2, after sponsor decision. Owner: Architect. Status: **design for
Sprint 1**. Decision records: [ADR-006](adr/ADR-006-versioned-country-partitioned-reference-data.md)
and [ADR-011](adr/ADR-011-catalogue-and-dictionaries-as-reference-data.md).

> **v2.1 amendments (after the BA and QA reviews).**
> - **Components** gain `oncall_ref` (nullable) and `monitored_by` (a list of
>   source IDs; empty = unmonitored, which raises M2). `owner_team` may be
>   null (raises M9).
> - **Criticality:** `effective_criticality(resource)` = the maximum over the
>   component's own applications **and** the applications of its transitive
>   dependants (QA-D-17). Unmapped = UNKNOWN.
> - **Shared infrastructure:** a component with ≥ 2 applications is detected
>   and flagged when it is the only connection between candidates
>   (correlation-strategy section 2.3, QA-D-14).
> - **Cycles:** members of a strongly connected component are excluded from
>   each other's F1, F2 and C6 (QA-D-33).
> - **Customer-impact fields** carry `threshold` and `comparison`; impact is
>   OBSERVED only above the threshold (BA-30).
> - **Load validation:** requirements R7.8 (BA-24).
> - **Edge types (W8-1):** `runs_on` is added, with the same meaning as
>   `hosted_on`. Physical types are `hosted_on`, `runs_on`, `uses_storage`
>   and `stores_in`. A cycle made only of physical types is rejected (R8.8
>   supersedes CV6's list).
> - **Examples:** the JO examples below are illustrative. The demonstration
>   uses `XA-CAT-1`, `XA-CAT-2` and `XB-CAT-1` ([demonstration-scenario.md](demonstration-scenario.md)).

The catalogue answers three questions for the intelligence layer:
1. Which application and business service does this resource belong to?
2. What depends on what? This drives correlation and root-cause ranking.
3. What counts as customer-impact evidence for this application?

In the prototype, the catalogue is one synthetic JSON file per country. In
production it is an approved export from the bank CMDB (open decision D20). The
core reads the same schema either way.

## 1. Entities

| Entity | Key | Fields | Notes |
|---|---|---|---|
| `DataCenter` | `dc_id` | name | Informational. Shown in briefings. |
| `Application` | `application_id` | name, criticality, customer_facing, owner_team, oncall_ref, dictionary_id, customer_impact_evidence_fields, recovery_policy | `oncall_ref` is an opaque **synthetic** reference such as `oncall-jo-storage`. It is never a person or a phone number. |
| `BusinessService` | `service_id` | name, application_ids, customer_facing | The service a customer or business user sees, for example "Mobile payments". |
| `Component` | `resource_id` (unique per country) | name, category, role, data_center, application_ids, owner_team, oncall_ref, monitored_by | `resource_id` equals `Alert.resource_id`. `monitored_by` lists the sources expected to report this component. |
| `Dependency` | (`from`, `to`, `type`) | — | `from` depends on `to` (consumer → provider). |

### Enumerations

| Field | Values |
|---|---|
| `criticality` | `TIER1` (most critical), `TIER2`, `TIER3`. A component with no application, or an unmapped resource, has criticality `UNKNOWN` (computed, never stored). |
| `role` | `api_gateway`, `microservice`, `database`, `os_host`, `storage_array`, `network_switch`, `load_balancer`, `cache`, `message_queue`, `batch_host`, `other` |
| `category` | The existing `Category` values: `application`, `database`, `middleware`, `network`, `server`, `storage`. It must equal the category of the alerts for this resource. A mismatch is reported as M8, not an error, because tools tag differently. |
| `Dependency.type` | `calls`, `stores_in`, `hosted_on`, `uses_storage`, `routes_via`, `load_balanced_by`, `publishes_to`, `consumes_from`, `authenticates_via` |

### How the demonstration's seven source types map to the existing model

No new alert category is needed. The finer distinction is the component `role`.

| Sponsor's source type | `Alert.category` | Component `role` | Synthetic `source` |
|---|---|---|---|
| Database | database | database | db-monitor |
| Operating system | server | os_host | os-agent |
| Gateway | middleware | api_gateway | gw-monitor |
| Microservices | application | microservice | service-mesh |
| Network | network | network_switch | snmp-poller |
| Storage | storage | storage_array | storage-mon |
| Application monitoring (APM) | application or database (the component it observes) | any | apm-agent |

## 2. Derived values (computed by the core, never stored)

| Value | Rule | Label |
|---|---|---|
| Component criticality | Highest criticality among its applications (TIER1 > TIER2 > TIER3). `UNKNOWN` if unmapped or without applications. | INFERRED |
| Mixed criticality | The component's applications have different criticalities. This is conflict signal 5 in [analyst-flow.md](analyst-flow.md). | INFERRED |
| Applications possibly affected | Applications of the affected components, plus applications of their transitive dependants. | INFERRED |
| Business services possibly affected | Services that list any of those applications. | INFERRED |
| Customer impact | `UNKNOWN`, unless a problem alert on a component of the application carries one of the application's `customer_impact_evidence_fields`. Then "Evidence present", citing alert ID, field and value. | OBSERVED or UNKNOWN |
| Customer-facing note | "Customer-facing service X depends on this component." It never changes customer impact. | INFERRED |

## 3. JSON schema (draft 2020-12)

Prototype file: `src/cmon/reference_data/<COUNTRY>/catalogue.json`. The core
validates it with hand-written checks (standard library). `approval` uses the
same definition as the dictionary schema.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "cmon.catalogue/1",
  "type": "object",
  "additionalProperties": false,
  "required": ["schema", "country", "version", "approval", "data_centers", "applications",
               "business_services", "components", "dependencies"],
  "properties": {
    "schema":  {"const": "cmon.catalogue/1"},
    "country": {"type": "string", "pattern": "^[A-Z]{2}$"},
    "version": {"type": "integer", "minimum": 1},
    "approval": {"$ref": "cmon.dictionary/1#/$defs/approval"},
    "data_centers": {"type": "array", "items": {
      "type": "object", "additionalProperties": false, "required": ["dc_id", "name"],
      "properties": {"dc_id": {"type": "string", "pattern": "^[A-Z]{2}-[A-Z0-9-]{1,20}$"},
                     "name": {"type": "string", "minLength": 1}}}},
    "applications": {"type": "array", "items": {
      "type": "object", "additionalProperties": false,
      "required": ["application_id", "name", "criticality", "customer_facing", "owner_team", "oncall_ref",
                   "dictionary_id", "customer_impact_evidence_fields"],
      "properties": {
        "application_id": {"type": "string", "pattern": "^APP-[A-Z]{2}-[A-Z0-9-]{1,40}$"},
        "name":           {"type": "string", "minLength": 1, "maxLength": 120},
        "criticality":    {"enum": ["TIER1", "TIER2", "TIER3"]},
        "customer_facing":{"type": "boolean"},
        "owner_team":     {"type": "string", "minLength": 1},
        "oncall_ref":     {"type": "string", "pattern": "^oncall-[a-z0-9-]{2,60}$"},
        "dictionary_id":  {"type": ["string", "null"]},
        "customer_impact_evidence_fields": {"type": "array", "uniqueItems": true, "items": {
          "type": "object", "additionalProperties": false, "required": ["field", "description"],
          "properties": {"field": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,63}$"},
                         "description": {"type": "string", "minLength": 1}}}},
        "recovery_policy": {"$ref": "cmon.dictionary/1#/$defs/recovery_policy"}
      }}},
    "business_services": {"type": "array", "items": {
      "type": "object", "additionalProperties": false,
      "required": ["service_id", "name", "application_ids", "customer_facing"],
      "properties": {"service_id": {"type": "string", "pattern": "^BS-[A-Z]{2}-[A-Z0-9-]{1,40}$"},
                     "name": {"type": "string", "minLength": 1},
                     "application_ids": {"type": "array", "minItems": 1, "uniqueItems": true, "items": {"type": "string"}},
                     "customer_facing": {"type": "boolean"}}}},
    "components": {"type": "array", "items": {
      "type": "object", "additionalProperties": false,
      "required": ["resource_id", "name", "category", "role", "data_center", "application_ids",
                   "owner_team", "oncall_ref", "monitored_by"],
      "properties": {
        "resource_id":     {"type": "string", "minLength": 1, "maxLength": 120},
        "name":            {"type": "string", "minLength": 1},
        "category":        {"enum": ["application", "database", "middleware", "network", "server", "storage"]},
        "role":            {"enum": ["api_gateway", "microservice", "database", "os_host", "storage_array",
                                     "network_switch", "load_balancer", "cache", "message_queue", "batch_host", "other"]},
        "data_center":     {"type": "string"},
        "application_ids": {"type": "array", "uniqueItems": true, "items": {"type": "string"}},
        "owner_team":      {"type": "string", "minLength": 1},
        "oncall_ref":      {"type": "string", "pattern": "^oncall-[a-z0-9-]{2,60}$"},
        "monitored_by":    {"type": "array", "uniqueItems": true, "items": {"type": "string", "minLength": 1}}
      }}},
    "dependencies": {"type": "array", "items": {
      "type": "object", "additionalProperties": false, "required": ["from", "to", "type"],
      "properties": {"from": {"type": "string"}, "to": {"type": "string"},
                     "type": {"enum": ["calls", "stores_in", "hosted_on", "uses_storage", "routes_via",
                                       "load_balanced_by", "publishes_to", "consumes_from", "authenticates_via"]}}}}
  }
}
```

## 4. Validation rules beyond the schema

| # | Rule | Why |
|---|---|---|
| CV1 | The file's `country` equals its directory. Every ID with a country part (`APP-JO-…`, `BS-JO-…`, `DICT-JO-…`, `JO-DC1`) has the same country. | Country segregation at the data layer |
| CV2 | **No cross-country edges.** Both ends of every dependency are components in this file. A reference to an unknown component is an error, which in practice means a component from another country is an error too. | A cross-country edge cannot exist structurally |
| CV3 | `resource_id`, `application_id`, `service_id` and `dc_id` are unique in the file. | Unambiguous lookups |
| CV4 | Every `application_ids` entry and `data_center` refers to an entity in the file. Every non-null `dictionary_id` refers to an APPROVED dictionary file of the same country. | Referential integrity |
| CV5 | No self-loops (`from == to`) and no duplicate (`from`, `to`, `type`) edges. | Clean graph |
| CV6 | **Cycles are allowed but reported.** `calls` edges can be mutual in real systems. The loader computes strongly connected components and records each cycle in the load report. Ranking then treats members of a cycle as each other's providers, so no member gets F1. Missing-information item M8 says the topology cannot order them. Cycles made only of `hosted_on` or `uses_storage` edges are rejected, because they are physically impossible. | Honest handling instead of a false order |
| CV7 | Approval rules as for dictionaries (APPROVED to load, three distinct people). | Sponsor decision 7 |
| CV8 | `oncall_ref` and `owner_team` must not look like personal data: no `@`, no digit runs of 6 or more. | Synthetic-only, data minimisation |

## 5. Versioning

- `version` is an integer that increases by one per approved change. The core
  records `catalogue JO v3 (sha256:…)` in every report, where the hash is
  SHA-256 of the canonical JSON (sorted keys, no whitespace).
- Old versions are kept (`catalogue.v2.json` and so on in the prototype, or a
  history table in production). A past recommendation can then be reproduced
  with the version it used (R5.3).
- A change is proposed (`DRAFT`), validated by the technical or application
  owner, and approved by an independent person (sponsor decision 7). The
  synthetic regression suite runs before publication (ADR-008).

## 6. Lookup API (Sprint 1)

```python
class Catalogue:  # one country, immutable
    country: str
    version: int
    content_hash: str
    def component(self, resource_id: str) -> Component | None
    def applications_of(self, resource_id: str) -> tuple[Application, ...]      # sorted by application_id
    def criticality_of(self, resource_id: str) -> str                           # "TIER1".."TIER3" or "UNKNOWN"
    def providers(self, resource_id: str) -> tuple[Dependency, ...]             # direct, sorted
    def transitive_providers(self, resource_id: str) -> frozenset[str]
    def transitive_dependants(self, resource_id: str) -> frozenset[str]
    def path(self, a: str, b: str, max_hops: int) -> tuple[Dependency, ...] | None  # directed a -> b, shortest, ties by lexicographic resource IDs
    def cycles(self) -> tuple[frozenset[str], ...]
```

Every method takes a resource ID only, and the catalogue holds one country.
A caller cannot ask "resource X in any country".

## 7. Synthetic example: JO mobile banking

All names are invented.

```mermaid
flowchart LR
  GW[jo-mb-gw01<br/>api_gateway] -->|calls| AUTH[jo-mb-auth-svc<br/>microservice]
  GW -->|calls| PAY[jo-mb-pay-svc<br/>microservice]
  GW -->|routes_via| SW[jo-dc1-sw03<br/>network_switch]
  AUTH -->|calls| CACHE[jo-mb-cache01<br/>cache, unmonitored]
  AUTH -->|stores_in| DB[jo-mb-db01<br/>database]
  PAY -->|stores_in| DB
  DB -->|hosted_on| HOST[jo-mb-dbhost01<br/>os_host]
  HOST -->|uses_storage| SAN[jo-dc1-san02<br/>storage_array]
  HRDB[jo-hr-db01<br/>database, HR TIER3] -->|uses_storage| SAN
  BATCH[jo-batch-srv07<br/>batch_host] -->|routes_via| SW5[jo-dc1-sw05<br/>network_switch]
```

```json
{
  "schema": "cmon.catalogue/1",
  "country": "JO",
  "version": 3,
  "approval": {"status": "APPROVED", "submitted_by": "Analyst Rana (synthetic)",
               "validated_by": "App Owner Sami (synthetic)", "approved_by": "Knowledge Owner Lina (synthetic)",
               "approved_at": "2026-01-10T09:00:00Z", "change_reason": "Synthetic catalogue for the mobile banking demonstration"},
  "data_centers": [{"dc_id": "JO-DC1", "name": "Amman DC1 (synthetic)"}],
  "applications": [
    {"application_id": "APP-JO-MB", "name": "Mobile Banking (synthetic)", "criticality": "TIER1",
     "customer_facing": true, "owner_team": "Mobile Banking Ops (synthetic)", "oncall_ref": "oncall-jo-mb-app",
     "dictionary_id": "DICT-JO-MB",
     "customer_impact_evidence_fields": [
       {"field": "business_txn_failure_rate", "description": "Share of failed business transactions reported by APM"},
       {"field": "journey_probe_failed", "description": "Synthetic customer-journey probe failed (true/false)"}]},
    {"application_id": "APP-JO-HR", "name": "HR Portal (synthetic)", "criticality": "TIER3",
     "customer_facing": false, "owner_team": "Corporate Apps (synthetic)", "oncall_ref": "oncall-jo-corp-apps",
     "dictionary_id": null, "customer_impact_evidence_fields": []},
    {"application_id": "APP-JO-BATCH", "name": "Overnight Batch (synthetic)", "criticality": "TIER3",
     "customer_facing": false, "owner_team": "Batch Ops (synthetic)", "oncall_ref": "oncall-jo-batch",
     "dictionary_id": null, "customer_impact_evidence_fields": []}
  ],
  "business_services": [
    {"service_id": "BS-JO-MOBILE", "name": "Mobile login and payments (synthetic)",
     "application_ids": ["APP-JO-MB"], "customer_facing": true}
  ],
  "components": [
    {"resource_id": "jo-mb-gw01", "name": "Mobile API gateway", "category": "middleware", "role": "api_gateway",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-MB"], "owner_team": "Gateway Team (synthetic)",
     "oncall_ref": "oncall-jo-gateway", "monitored_by": ["gw-monitor"]},
    {"resource_id": "jo-mb-auth-svc", "name": "Auth microservice", "category": "application", "role": "microservice",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-MB"], "owner_team": "Mobile Banking Ops (synthetic)",
     "oncall_ref": "oncall-jo-mb-app", "monitored_by": ["apm-agent", "service-mesh"]},
    {"resource_id": "jo-mb-pay-svc", "name": "Payments microservice", "category": "application", "role": "microservice",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-MB"], "owner_team": "Mobile Banking Ops (synthetic)",
     "oncall_ref": "oncall-jo-mb-app", "monitored_by": ["apm-agent", "service-mesh"]},
    {"resource_id": "jo-mb-cache01", "name": "Session cache", "category": "application", "role": "cache",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-MB"], "owner_team": "Mobile Banking Ops (synthetic)",
     "oncall_ref": "oncall-jo-mb-app", "monitored_by": []},
    {"resource_id": "jo-mb-db01", "name": "Mobile banking database", "category": "database", "role": "database",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-MB"], "owner_team": "DBA Team (synthetic)",
     "oncall_ref": "oncall-jo-dba", "monitored_by": ["db-monitor", "apm-agent"]},
    {"resource_id": "jo-mb-dbhost01", "name": "Database host", "category": "server", "role": "os_host",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-MB"], "owner_team": "Unix Team (synthetic)",
     "oncall_ref": "oncall-jo-unix", "monitored_by": ["os-agent"]},
    {"resource_id": "jo-dc1-san02", "name": "Shared SAN array 02", "category": "storage", "role": "storage_array",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-HR", "APP-JO-MB"], "owner_team": "Storage Team (synthetic)",
     "oncall_ref": "oncall-jo-storage", "monitored_by": ["storage-mon"]},
    {"resource_id": "jo-hr-db01", "name": "HR database", "category": "database", "role": "database",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-HR"], "owner_team": "DBA Team (synthetic)",
     "oncall_ref": "oncall-jo-dba", "monitored_by": ["db-monitor"]},
    {"resource_id": "jo-dc1-sw03", "name": "DC1 access switch 03", "category": "network", "role": "network_switch",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-MB"], "owner_team": "Network Team (synthetic)",
     "oncall_ref": "oncall-jo-network", "monitored_by": ["snmp-poller"]},
    {"resource_id": "jo-dc1-sw05", "name": "DC1 access switch 05", "category": "network", "role": "network_switch",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-BATCH"], "owner_team": "Network Team (synthetic)",
     "oncall_ref": "oncall-jo-network", "monitored_by": ["snmp-poller"]},
    {"resource_id": "jo-batch-srv07", "name": "Batch server 07", "category": "server", "role": "batch_host",
     "data_center": "JO-DC1", "application_ids": ["APP-JO-BATCH"], "owner_team": "Batch Ops (synthetic)",
     "oncall_ref": "oncall-jo-batch", "monitored_by": ["os-agent"]}
  ],
  "dependencies": [
    {"from": "jo-mb-gw01",     "to": "jo-mb-auth-svc", "type": "calls"},
    {"from": "jo-mb-gw01",     "to": "jo-mb-pay-svc",  "type": "calls"},
    {"from": "jo-mb-gw01",     "to": "jo-dc1-sw03",    "type": "routes_via"},
    {"from": "jo-mb-auth-svc", "to": "jo-mb-cache01",  "type": "calls"},
    {"from": "jo-mb-auth-svc", "to": "jo-mb-db01",     "type": "stores_in"},
    {"from": "jo-mb-pay-svc",  "to": "jo-mb-db01",     "type": "stores_in"},
    {"from": "jo-mb-db01",     "to": "jo-mb-dbhost01", "type": "hosted_on"},
    {"from": "jo-mb-dbhost01", "to": "jo-dc1-san02",   "type": "uses_storage"},
    {"from": "jo-hr-db01",     "to": "jo-dc1-san02",   "type": "uses_storage"},
    {"from": "jo-batch-srv07", "to": "jo-dc1-sw05",    "type": "routes_via"}
  ]
}
```

There is deliberately **no IQ catalogue** in Sprint 1. IQ alerts in the
scenario therefore resolve to `UNKNOWN`, which demonstrates that a JO
catalogue entry is never consulted for an IQ alert.

## 8. Limits

- The catalogue is only as good as its source. A wrong edge produces a wrong
  ranking. That is why every ranking statement cites the catalogue version and
  the path used.
- `application_ids` on shared infrastructure must be maintained by hand in the
  prototype. In production they should be derived from the CMDB relationship
  graph (D20).
- There is no time dimension (for example, a planned migration that changes
  dependencies), and no maintenance windows in Sprint 1. `MaintenanceWindow`
  stays in the backlog (B-14).
