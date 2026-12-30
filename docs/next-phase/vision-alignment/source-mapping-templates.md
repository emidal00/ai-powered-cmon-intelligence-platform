# Source mapping templates: a flexible intake with no fixed file format

Status: **BUSINESS SPECIFICATION, ASSESSMENT ONLY.** Nothing is loaded and
nothing is built. Adam decides later how mappings are stored and applied.

This builds on `source-intake-checklist.md`, which lists the minimum and
optional fields per source and what happens when one is absent. That content
is not repeated here.

Author: Abd (Business Analyst). All column headers, values and hosts below are
**invented**.

Blank templates, which can be opened in any spreadsheet tool:
- `templates/mapping-header.csv`
- `templates/field-mapping.csv`
- `templates/value-mapping.csv`

## 1. The idea

- The bank's sources arrive **as they are**: CSV, Excel exports, JSON, or
  documents, with their own column names.
- **CMON imposes no file format.** A **mapping** declares, for one source in
  one country, how **their** fields become **CMON's** business fields.
- **One mapping per source, per country, per version**, with three-person
  approval (R7.2 pattern: submitter, validator and approver are three
  different people; roles only in the mapping file).
- A change to the bank's export means a new mapping version. CMON's business
  fields do not change.
- **The W items are not blocking.** If the Owner's earlier implementation
  (FastAPI, Streamlit) is found, its formats become just another source
  format with its own mapping. Nothing has to be reshaped, and nothing waits
  for it.

## 2. What a mapping contains (three tables)

### 2.1 Mapping header (`mapping-header.csv`)

| Column | Meaning | Example |
|---|---|---|
| `mapping_id` | Unique ID | `MAP-XA-APPDICT-1` |
| `source_kind` | One of: `application_dictionary`, `application_architecture`, `cmon_dictionary`, `defined_alerts`, `inventory`, `location_mapping`, `actual_alerts` | `application_dictionary` |
| `country` | One country. A mapping never spans countries | `XA` |
| `version` | Mapping version (integer) | `1` |
| `source_system` | The system or tool the data comes from | `SynthCatalogue export` |
| `source_format` | **Descriptive only**: `csv`, `xlsx`, `json`, `document`, `other` | `xlsx` |
| `source_document`, `source_document_version` | Provenance: the file or document name, and its version or export date | `MB_AppCatalogue.xlsx`, `2026-12-01` |
| `row_meaning` | What one row or record means | "one component of an application" |
| `date_format`, `time_zone` | How dates are written, and their zone (converted to UTC) | `DD/MM/YYYY HH:mm`, `+03:00` |
| `list_separator` | Separator inside a cell that holds lists | `;` |
| `submitted_by_role`, `validated_by_role`, `approved_by_role` | Three different people, by role | `analyst`, `application owner`, `knowledge owner` |
| `status` | `DRAFT`, `APPROVED`, `RETIRED` | `APPROVED` |

### 2.2 Field mapping (`field-mapping.csv`)

There is one row per CMON business field.

| Column | Meaning |
|---|---|
| `cmon_field` | A CMON business field from source-intake-checklist.md |
| `required` | `MIN` or `OPT`, as in the checklist |
| `source_field` | **Their** column name, sheet!column, JSON path, or document section. Empty if they have none |
| `transform` | One of the fixed transforms in §2.4, or `none` |
| `value_map_id` | Points to a value mapping when values need translating |
| `default` | A constant to use when the source has no value. **Forbidden** for `alert_id`, `timestamp`, `severity` and `resource_id`. Allowed for `country` only when the whole feed belongs to the mapping's country. Every defaulted value is shown as "from mapping default" (DERIVED), never as observed |
| `if_absent` | `REFUSE_ROW`, `VISIBLE`, `UNKNOWN` or `MISSING_KNOWLEDGE` (checklist §0) |

### 2.3 Value mapping (`value-mapping.csv`)

There is one row per source value, for example a tool's severity labels to
CMON severity, or criticality labels to TIER1–TIER3. Each value map also
states what happens to a value it **does not list**:
- **severity:** the row is refused, with the value named. It is never
  guessed, because Rule 1 depends on CRITICAL being recognised.
- **criticality:** UNKNOWN (BQ-30).
- **role or category:** `other`, or the category from the alert.
- **dependency type:** the relationship is **not used** and is listed as
  MISSING (never forced into a default type).

### 2.4 Allowed transforms (business list; Adam decides implementation)

| Transform | Meaning |
|---|---|
| `none` | Copy as is |
| `trim`, `lower`, `upper` | Whitespace and case |
| `split_list` | Split a cell on `list_separator` |
| `first_non_empty(A, B)` | Use A, or B when A is empty, for example host, then IP |
| `prefix(text)` | Make IDs unique across tools, for example `SAPM-` + event ID |
| `to_utc(date_format, time_zone)` | Convert a date to UTC |
| `epoch_ms_to_utc` | Convert a millisecond epoch to UTC |
| `parse_threshold(pattern)` | Split a combined text such as "> 85 for 5m" into operator, value and duration, using **declared** patterns only. A non-matching text leaves the threshold absent (MISSING_KNOWLEDGE); it is never guessed |
| `constant` | Use the `default` column only |

There are no free-form scripts, and no inference from names or text
similarity.

## 3. Rules every mapping follows

| # | Rule | Testable check |
|---|---|---|
| MR-1 | Every MIN field of the source is either mapped, or marked absent with its `if_absent` behaviour | A mapping with an unaddressed MIN field cannot be approved |
| MR-2 | A **dry-run intake report** comes before approval: rows read, rows refused (with reasons), source values not in any value map, fields absent, and rows per `if_absent` outcome | The report counts add up to the rows read (100%) |
| MR-3 | Each loaded record keeps its provenance: mapping ID and version, source document and version, and the row reference (row number, record key or document section) | Every CMON fact can be traced to a source row |
| MR-4 | No defaults for safety fields: `alert_id`, `timestamp`, `severity`, `resource_id` (§2.2) | A mapping with such a default is refused |
| MR-5 | A value not listed in a value map follows its declared rule; a severity value is never guessed | A planted unknown severity is refused, and the value is named |
| MR-6 | Country is fixed per mapping. A row whose own country column differs from the mapping is refused | 0 cross-country rows loaded |
| MR-7 | The same input file with the same mapping version gives identical CMON records, in any row order | Shuffled input gives identical results |
| MR-8 | Fields marked P4 (lifecycle) are mapped but **ignored before P4** | P1 output is unchanged with those columns present or absent |
| MR-9 | Free text passes the personal-data check | A name or e-mail address in a mapped field is refused or flagged under the CV8 rule |
| MR-10 | Mapping files never contain real data. The examples use invented values | Review at approval |

## 4. Worked synthetic examples

### 4.1 Application Dictionary: an Excel export with two sheets

Source `MB_AppCatalogue.xlsx`:
- sheet "Apps": `App Code | Application Name | Business Purpose | Tier | Support Group | OnCall Rota`
- sheet "Components": `App Code | Component | Component Type | Host FQDN | IP Address(es) | DC`

| cmon_field | required | source_field | transform | value_map | default | if_absent |
|---|---|---|---|---|---|---|
| `application_id` | MIN | Apps!App Code | `prefix(APP-XA-)` | — | — | REFUSE_ROW |
| `name` | MIN | Apps!Application Name | trim | — | — | REFUSE_ROW |
| `purpose` | OPT | Apps!Business Purpose | trim | — | — | UNKNOWN |
| `criticality` | OPT | Apps!Tier | upper | VM-TIER | — | UNKNOWN |
| `owner_team` | OPT | Apps!Support Group | trim | — | — | UNKNOWN |
| `oncall_ref` | OPT | Apps!OnCall Rota | lower | — | — | UNKNOWN |
| `resource_id` | MIN | Components!Component | lower | — | — | REFUSE_ROW |
| `application_ids` | MIN | Components!App Code | `prefix(APP-XA-)` | — | — | VISIBLE (component unassigned; M-item) |
| `role` / `category` | MIN | Components!Component Type | — | VM-ROLE | — | VISIBLE (`other`) |
| `hostname` | OPT | Components!Host FQDN | lower | — | — | VISIBLE |
| `ip_addresses` | OPT | Components!IP Address(es) | split_list | — | — | VISIBLE |
| `data_center` | OPT | Components!DC | upper | — | — | UNKNOWN |

Value maps:
- **VM-TIER:** `GOLD` → TIER1, `SILVER` → TIER2, `BRONZE` → TIER3. Anything
  else → UNKNOWN.
- **VM-ROLE:**
  - `API GW` → api_gateway / middleware;
  - `MICROSVC` → microservice / application;
  - `ORACLE DB` → database / database;
  - `MQ` → message_queue / middleware;
  - `LINUX VM` → os_host / server;
  - `F5` → load_balancer / network;
  - anything else → other.

Sample row: `MB | Mobile Banking (synthetic) | Retail mobile payments | Gold | XA Mobile Support | xa-mob-rota`.
Result: APP-XA-MB, TIER1, owner "XA Mobile Support".

### 4.2 Application Architecture: from a document, via a transcription sheet

Source: "MB Solution Architecture" (document, version 3.2). Free-text
documents are transcribed into a sheet whose rows cite the document section.
The sheet is the mapped source. Later an on-premise SLM could draft it as a
proposal (FUTURE AI, D7).

Sheet columns: `From | To | Interaction | Doc Section`. A second sheet holds
flows: `Flow | Step | Component | Doc Section`.

| cmon_field | required | source_field | transform | value_map | if_absent |
|---|---|---|---|---|---|
| `from`, `to` | MIN | From, To | lower | — | REFUSE_ROW |
| `type` | MIN | Interaction | upper | VM-DEP | Relationship not used; listed as MISSING |
| provenance | MIN | Doc Section | none | — | Relationship not DOCUMENTED, so not used |
| `flows[]` | OPT | Flow, Step, Component | none | — | "function scope unknown" |

**VM-DEP** value map:

| Source value | CMON dependency type |
|---|---|
| `REST CALL` | calls |
| `JDBC` | stores_in |
| `MQ PUT` | publishes_to |
| `MQ GET` | consumes_from |
| `LDAP BIND` | authenticates_via |
| `HOSTED ON VM` | runs_on |
| `BEHIND F5` | load_balanced_by |

Sample row `mb-api-01 | mb-auth-01 | SAML redirect | §4.3`: "SAML REDIRECT"
is not in VM-DEP, so the relationship is **not used**. It is listed as
"unmapped interaction type 'SAML redirect' (document v3.2 §4.3)". An owner
then adds a value-map row, or confirms the relationship as out of scope.

### 4.3 CMON Dictionary: severity scale and alert structure

Source "CMON Data Dictionary" (document, version 1.4), with two tables:
- `Sev Code | Meaning`: 1 Critical, 2 Major, 3 Minor, 4 Warning, 5 Info. This
  is an **inverted** scale.
- `Field | Description | Example`.

This source does not create CMON records. It **feeds** the alert mappings:
- the severity table becomes value map VM-SEV-INFRA (§4.7);
- the field table guides which alert column maps to which CMON field.

Provenance is recorded on those value-map rows ("from CMON Data Dictionary
v1.4, table 2").

### 4.4 Defined Alerts: a monitoring tool export with a combined condition text

Source `SynthMon_monitors.csv` with columns
`Monitor Name | Target | Metric | Condition | Priority | Active | Maint Window | Owner Group | Last Edit`.

| cmon_field | required | source_field | transform | value_map | if_absent |
|---|---|---|---|---|---|
| `tool_rule_id` | MIN | Monitor Name | trim | — | REFUSE_ROW |
| `target` | MIN | Target | lower | — | Orphan (MC-9) |
| `metric` | MIN | Metric | lower | — | MISSING_KNOWLEDGE |
| `operator`, `threshold`, `duration` | OPT | Condition | `parse_threshold("{op} {value} for {n}m")` | — | Threshold absent; threshold findings not raised |
| `tool_severity` / `severity` | MIN | Priority | upper | VM-PRIO | REFUSE_ROW |
| `enabled` | MIN | Active | upper | VM-YN | MISSING_KNOWLEDGE |
| `schedule` | OPT | Maint Window | none | — | MC-12 not raised |
| `owner_team` | OPT | Owner Group | trim | — | UNKNOWN |
| `last_modified` | OPT | Last Edit | `to_utc(DD/MM/YYYY, +03:00)` | — | MC-9 age not raised |

Value maps:
- **VM-PRIO:** P1 → CRITICAL, P2 → MAJOR, P3 → MINOR, P4 → WARNING.
- **VM-YN:** Y → true, N → false.

Sample row: `disk-web-03 | xamiweb03.xa.example | disk.used | > 95 for 5m | P3 | Y | | XA Monitoring | 15/01/2025`.
Result: operator `gt`, value 95, duration 5 min, MINOR, enabled. This is the
DA-XA-04 case in BR §3.

### 4.5 Inventory (EOL and Versions dataset): identity now, lifecycle later

Source `CMDB_Extract.csv` with columns
`CI ID | CI Name | IP | Class | Env | Status | Location | OS | OS Version | EOS Date`.

| cmon_field | required | source_field | transform | value_map | if_absent | Phase |
|---|---|---|---|---|---|---|
| inventory record ID | MIN | CI ID | trim | — | REFUSE_ROW | P1 |
| `hostname` | MIN | CI Name | lower | — | REFUSE_ROW | P1 |
| `ip_addresses` | OPT | IP | split_list | — | VISIBLE | P1 |
| asset type | OPT | Class | upper | VM-CLASS | UNKNOWN | P1 |
| environment | OPT | Env | upper | VM-ENV | UNKNOWN (treated as in scope, lower confidence) | P1 |
| operational status | OPT | Status | upper | VM-STATUS | UNKNOWN | P1 |
| product, version, end of support | OPT | OS, OS Version, EOS Date | — | — | "Lifecycle unknown" | **P4, ignored before** (MR-8) |

Value maps:
- **VM-ENV:** PRD → production, DR → dr, UAT → test.
- **VM-STATUS:** OPERATIONAL → in_service, RETIRED → decommissioned.

### 4.6 Infrastructure Location Mapping (planned)

Source `Hosting.xlsx` with columns
`Server | Platform | Platform Type | Cluster | Site`.

| cmon_field | required | source_field | transform | value_map | if_absent |
|---|---|---|---|---|---|
| hosted component | MIN | Server | lower | — | REFUSE_ROW |
| hosting platform ID | MIN | Platform | lower | — | REFUSE_ROW |
| platform type (role) | MIN | Platform Type | upper | VM-HOST (`POWER LPAR` → power host; `HCI NODE` → hci node; BQ-31) | VISIBLE (role `other`) |
| cluster | OPT | Cluster | lower | — | UNKNOWN (no cluster-level shared statement) |
| site | OPT | Site | upper | — | UNKNOWN |

Each row becomes a `runs_on` edge, DOCUMENTED with this mapping as its
provenance.

### 4.7 Actual alerts from two different tools

**Tool A, "SynthAPM" (JSON events)**

Event shape: `{"eventId", "ts" (epoch ms), "host", "app", "sev": "critical|major|warning", "msg", "status": "open|closed", "ruleRef"}`

| cmon_field | source_field | transform | value_map | default | if_absent |
|---|---|---|---|---|---|
| `alert_id` | eventId | `prefix(SAPM-)` | — | forbidden | REFUSE_ROW |
| `timestamp` | ts | epoch_ms_to_utc | — | forbidden | REFUSE_ROW |
| `country` | — | constant | — | `XA` (single-country feed) | — |
| `resource_id` | host | lower | — | forbidden | REFUSE_ROW |
| `source` | — | constant | — | `synthapm` | — |
| `category` | — | constant | — | `application` | — |
| `severity` | sev | upper | VM-SEV-APM: CRITICAL → CRITICAL, MAJOR → MAJOR, WARNING → WARNING | forbidden | REFUSE_ROW (unknown value named) |
| `title` | msg | trim | — | — | REFUSE_ROW |
| `state` | status | upper | OPEN → PROBLEM, CLOSED → RESOLVED | — | VISIBLE (treated as problem) |
| `tool_rule_id` | ruleRef | trim | — | — | VISIBLE (matching ladder ML-2/ML-3) |

**Tool B, "SynthInfra" (CSV)**

Columns: `Alert No | Raised | Node | IP | Severity | Summary | State | Class`
- `Raised` is in local time, +03:00.
- `Severity` uses the inverted 1–5 scale from the CMON Dictionary (§4.3).

| cmon_field | source_field | transform | value_map | if_absent |
|---|---|---|---|---|
| `alert_id` | Alert No | `prefix(SINF-)` | — | REFUSE_ROW |
| `timestamp` | Raised | `to_utc(DD/MM/YYYY HH:mm, +03:00)` | — | REFUSE_ROW |
| `resource_id` | Node, IP | `first_non_empty(Node, IP)`, lower | — | REFUSE_ROW |
| `severity` | Severity | none | VM-SEV-INFRA: 1 → CRITICAL, 2 → MAJOR, 3 → MINOR, 4 → WARNING, 5 → INFO | REFUSE_ROW |
| `category` | Class | upper | VM-CAT: LINUX → server, STORAGE → storage, SWITCH → network | VISIBLE (`server` default declared) |
| `title` | Summary | trim | — | REFUSE_ROW |
| `state` | State | upper | ACTIVE → PROBLEM, CLEARED → CLEARED | VISIBLE |
| `tool_rule_id` | — | — | — | Absent: matching ladder only |

Country is a constant `XA`, and source is a constant `synthinfra`.

**Same incident, two tools, normalised (synthetic)**

| Raw | CMON alert |
|---|---|
| A: `{"eventId":"77120","ts":1767060600000,"host":"mb-api-01","sev":"major","msg":"Login API latency high","status":"open","ruleRef":"apm-lat-3"}` | `SAPM-77120`, 2025-12-30T02:10:00Z, XA, `mb-api-01`, synthapm, application, MAJOR, "Login API latency high", PROBLEM, tool_rule_id `apm-lat-3` |
| B: `40551 \| 30/12/2025 05:11 \| \| 192.0.2.21 \| 1 \| Storage volume latency critical \| ACTIVE \| STORAGE` | `SINF-40551`, 2025-12-30T02:11:00Z, XA, `192.0.2.21` (resolved by the P1 lookup if catalogued; otherwise unmapped, M1), synthinfra, storage, **CRITICAL** (code 1, inverted scale), PROBLEM |

Checks this example demonstrates:
- **The inverted scale is handled by the value map, not by assumption.**
  Without VM-SEV-INFRA, the row is refused rather than read as INFO.
- Local time becomes UTC, so the 1-minute gap between the tools is correct
  for the 10-minute correlation window.
- `first_non_empty` keeps the alert VISIBLE when the node name is blank.

## 5. Business acceptance criteria for the mapping approach

- MAP-B1: All seven worked examples (§4.1 to §4.7) can be expressed in the
  three template tables with no extra column.
- MAP-B2: A source with renamed columns needs only a new mapping version.
  The CMON records are identical to those from the old file with the old
  mapping (hand check).
- MAP-B3: The dry-run report (MR-2) for each example lists exactly:
  - the planted unknown severity;
  - the unmapped interaction type;
  - the blank node handled by `first_non_empty`.
- MAP-B4: Removing any OPT field from a source changes only the absent
  results declared in the checklist. No other output changes, and nothing is
  invented.
- MAP-B5: Alert Intelligence runs with only the Application Dictionary,
  Application Architecture and alert mappings present. All other mappings
  are absent (checklist §0).

## 6. Open points

- **Storage and loading:** Adam decides how mappings are stored (for
  example as reference data next to the catalogue) and applied.
- **W items:** if the Owner's earlier implementation formats are found, they
  get their own mapping. No change is needed to this specification.
- No new Owner questions. The examples use BQ-27 (CMON Dictionary as the
  source of value maps), BQ-30 (UNKNOWN criticality) and BQ-31 (hosting
  roles).

Abd (Business Analyst)
