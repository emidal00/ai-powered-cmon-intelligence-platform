# Administrator-managed Knowledge Base: team contract (v1, 2026-12-25)

**Owner:** Adam (Lead AI Architect).

The whole team builds against this contract. Open points are marked **OP-n**.
Where an Owner decision is needed, the point says so.

**Standing rules (unchanged):**
- synthetic data only;
- stdlib only, no network, no external AI;
- country separation and determinism;
- four-eyes for the incident workflow (KB activation: see SD-13 below);
- customer impact stays UNKNOWN without an evidence field;
- no automatic change to monitoring configuration.

> **SD-13 (Owner decision, team branch e1cd4b0, 2026-12-26).** An authorised
> KB administrator alone may confirm facts and approve, activate or roll back
> a KB version.
>
> **Superseded by SD-13** (kept in place, struck by this note):
> - four-eyes on KB versions (§1, §6.2);
> - the four-eyes condition on retirement (§2.5);
> - AP-4;
> - §10 R-1 (three-person rule) and R-2's four-eyes line.
>
> **Still in force:**
> - role and country/application scope;
> - the owning-country rule for shared CIs: only an administrator scoped to
>   the owning country may approve them, alone;
> - audit of every action;
> - versions, diff, `absent` handling and rollback;
> - active-only reads (§4).
>
> **Compiled reference.** `ActiveKB.reference()` builds `ReferenceData`
> directly from the active version. It does not go through the JSON-file
> `approval` validator. Its approval metadata is
> `{"approval": "kb_administrator (SD-13)", "activated_by": <admin>, "activated_at": …, "kb_version": …}`.
>
> **Unchanged:** the three-person check for JSON catalogue files
> (`reference.py:181`, sponsor decision 7). Nour tests both paths: a
> catalogue file with two people is still rejected, and KB-compiled data
> loads with one administrator.

> **SD-13a (Owner clarification, team branch 0f55364, 2026-12-26).** An
> administrator's upload alone is enough. Where SD-13 and the sections below
> require manual steps, this note takes precedence.
>
> - **Automatic run.** Upload → map → validate → reconcile → approve →
>   activate, with no manual step.
>   - A mapping is confirmed automatically only when **every mapped column
>     is HIGH**. Otherwise that table is held.
>   - Only **clearly supported** facts are approved automatically:
>     - from a HIGH table mapping or an exact identifier (I-2);
>     - class `DOCUMENTED` or `APPROVED_ALIAS`;
>     - passing validation;
>     - with no conflict, no pending merge proposal and no protected
>       correction contradicted.
>   - Each run produces a new version that is **activated automatically**,
>     made up of the previous active facts plus the auto-approved ones.
>   - Held items never block the rest.
>   - The audit records `actor: "auto (SD-13a)"`, the uploader and the run
>     ID. Rollback remains one administrator action.
> - **Held for the administrator** (clarification questions; nothing else
>   waits):
>   - a mapping with any MEDIUM or LOW column;
>   - ambiguous identity (`ASSET_AMBIGUOUS`, merge proposals by similarity);
>   - `CONFLICTING` facts and contradictions of protected corrections;
>   - `INFERRED` facts (text rules, OCR, unconfirmed aliases);
>   - shared-CI facts uploaded by a non-owning country;
>   - validation or personal-data flags;
>   - `absent` facts, which are carried forward and never retired
>     automatically;
>   - **mass-change guard: PROPOSAL ONLY, not approved, do not build until the Owner decides (SD-11):** a run that would change
>     more than 50 % of a country's active facts is held as a whole. This
>     usually means the wrong file or mapping.
> - **Optional actions:** mapping review, fact confirmation, validation and
>   approval stay available but are never required. An administrator's
>   answer to a held item takes effect in the next automatic version.
> - **JSON catalogue and dictionary files** keep their existing
>   three-person approval (`reference.py:181`, sponsor decision 7). They are
>   unchanged until the Owner decides.

**Paused:** Noise, Gaps, Correlation and Prediction. Their code stays as it
is. Noise keeps working with no KB: `reference=None` stays valid everywhere.

**Generic:** nothing names an application, country or scenario. Mobile
Banking appears only in synthetic fixtures.

## 1. Pipeline

```
upload ─► reader (per format) ─► extracted blocks ─► classify + mapping suggestion ─► admin reviews/corrects mapping
       ─► extraction → candidate facts ─► entity resolution (across documents) ─► draft KB version
       ─► review + clarification ─► approval (four-eyes) ─► ACTIVE version ─► single read interface (§4)
```

| Stage | Output | Rule |
|---|---|---|
| Upload | `document` (sha256, name, size, type, uploader, country scope) | Content is untrusted data (§7.2). Stored as a blob in SQLite and never written to a path taken from the upload. The same sha256 means the same document, with a new upload event |
| Reader | `block[]` | Deterministic. Formats in §7.1 |
| Extracted blocks | `{block_id, document_id, kind: table\|text\|image\|unsupported, locator, content}` | Locators: table `{sheet, table, row, col}`; text `{page, section, paragraph}`. Embedded images are `kind: image`, flagged "not read" |
| Classify + suggest | `mapping_suggestion` per table or section: entity type, column → field, confidence, reason | Rule-based: header vocabulary, value patterns (hostname, IP, port, ISO country, PROD/DR). The admin confirms or corrects it. A confirmed mapping is stored and reused for the same header signature |
| Extraction | `candidate_fact[]` (§2.2) | Only from confirmed mappings, or from text rules marked INFERRED |
| Entity resolution | merged entities, `merge_proposal[]` | §3 |
| Draft version | `kb_version` with status `DRAFT` and a diff against the active version | Protected manual corrections are re-applied on top (§2.5) |
| Review and clarification | `clarification[]` | Each answer becomes an `ADMIN_PROVIDED` fact with provenance "clarification Q-n" |
| Approval | the version becomes `APPROVED`, then `ACTIVE` | ~~Four-eyes (§6.2)~~ An authorised administrator (SD-13). Activation is atomic, and the previous version becomes `SUPERSEDED` |

**Nothing is silently ignored.** Every run writes a `reconciliation`, per
document, sheet, table, section and row:
`{read, accepted, rejected, skipped, unresolved}`.
- Each non-accepted item carries `{locator, reason_code, reason}`.
- Reason codes include `UNSUPPORTED_FORMAT`, `IMAGE_NOT_READ`,
  `NO_MAPPING`, `EMPTY`, `DUPLICATE_ROW`, `INVALID_VALUE`, `AMBIGUOUS_IDENTITY`,
  `CONFLICT`, `OUT_OF_SCOPE_COUNTRY` and `ADMIN_SKIPPED`.
- Invariant: `read = accepted + rejected + skipped + unresolved`, for every
  container. Nour tests this.

**Processing triggers:** upload, a mapping change, an answered clarification,
or an explicit "process". Processing never runs per alert or per page view.
Runs are background jobs with a status; one run per country at a time.

## 2. Data model (SQLite, §5)

### 2.1 Entities and relationships

**Entity types:**
- `application`, `business_service`, `technical_service`;
- `ci`, with `ci_type` one of: server, vm, host, db_instance, middleware,
  network_device, load_balancer, storage, cluster, container_platform,
  virtualization;
- `external_system`;
- `location`, with `loc_type` one of: country, site, datacenter, environment
  (PROD/DR/...);
- `team`;
- `alias`;
- `monitoring_tool` (AP-1, decided 2026-12-25).
  - Keyed by the tool name, as in `Alert.source`.
  - It holds the attribute facts `severity_map`, `metric_unit` (per metric)
    and `recovery_terms`.
  - `ActiveKB.reference()` compiles them into the existing vocabulary used by
    `vocabulary_for`.
  - These attributes are kept off `technical_service`, so monitoring
    vocabulary never mixes with service topology.

**Relationship types:**
- `depends_on`, `hosted_on`, `runs_on`, `part_of`, `supports`;
- `communicates_with`, with attributes `{port, protocol, direction}`;
- `failover_of`, with attribute `{mode: active_standby|active_active}`;
- `shared_by` (a CI to each country or application it serves);
- `owned_by`;
- `located_in`;
- `monitored_as`: a monitoring alias, `{tool, resource_id}` → CI.

**Entity record:** `{entity_id, type, subtype, country, identifiers{}, name,
attributes{}, status, evidence_class}`.
- `entity_id` = sha256 of `type|country|primary identifier`, normalised as
  in §3, with the first 16 hex characters kept.
- A CI that spans countries has `country: null` and is linked through
  `shared_by`. That edge is APPROVED only, as in
  correlation-prediction-engine D-10. Alerts and groups stay per country.
- **Shared CIs are owned by one country** (Owner, 2026-12-25).
  - Every shared CI has a required `owning_country`. Centralised services
    are owned in JO, for example.
  - Only an approver scoped to the owning country may approve its facts,
    ~~with four-eyes~~ alone (SD-13).
  - Consuming countries can read it, and see it in their `ActiveKB`, but
    cannot edit or approve it. They raise clarifications instead.

### 2.2 Fact: the unit of review, approval and evidence

```json
{"fact_id": "sha256(kind|subject|predicate|object|document sha|locator)[:16]",
 "kind": "entity|relationship|attribute", "subject": "entity_id", "predicate": "hosted_on|name|port|…",
 "object": "entity_id|null", "value": "…|null", "country": "XA|null",
 "evidence_class": "DOCUMENTED|APPROVED_ALIAS|INFERRED|ADMIN_PROVIDED|CONFLICTING|UNKNOWN",
 "status": "PENDING_REVIEW|REQUIRES_CLARIFICATION|APPROVED|REJECTED",
 "confidence": "HIGH|MEDIUM|LOW", "method": "TABLE_MAPPING|TEXT_RULE|ADMIN|CLARIFICATION|ALIAS_CONFIRMED",
 "provenance": [{"document_id": "…", "document_version": "…", "sheet": "…", "table": "…", "row": 0, "col": "…",
                 "page": null, "section": null, "text": "supporting text ≤ 500 chars", "method": "…", "extracted_at": "…Z"}],
 "protected": false, "edited_by": [], "approved_by": null}
```

- A fact has one or more provenance items. A fact with none is invalid.
- `CONFLICTING` is set when two sources disagree on a single-valued
  predicate. Both values are kept, and the conflict raises a clarification.

### 2.3 Lifecycles

| Object | States |
|---|---|
| Document / run | `UPLOADED → PROCESSING → EXTRACTED`, or `FAILED` (with a reason) |
| Fact | `PENDING_REVIEW → APPROVED` or `REJECTED`; also `REQUIRES_CLARIFICATION` (back to pending once answered) |
| KB version | `DRAFT → PENDING_REVIEW → APPROVED → ACTIVE → SUPERSEDED`; `REJECTED` |

### 2.4 Clarifications

`{q_id, country, about: fact_ids|entity_ids, question, options[], asked_reason, answer, answered_by, answered_at}`
- Questions are generated by rule. Triggers include a conflict, an
  ambiguous identity, a mapping below a confidence floor, or a missing
  required field.
- An answer creates `ADMIN_PROVIDED` facts, which still need approval.

### 2.5 Versions

- **Version record:** `kb_version {version_id, country, number, status,
  created_from_run, parent_version, fact_ids (frozen set), diff_summary,
  approved_by, activated_at}`.
- **Diff:** `{added, changed, absent, retired}` facts and entities against
  the parent (AP-3, decided).
  - A fact that is missing from the new source is **`absent`**, shown as
    "absent from new version: review". It is carried forward with its
    earlier provenance, and is **never deleted or removed automatically**.
  - Only an explicit admin action, `retire` with a reason, moves a fact to
    `retired`, and that action ~~goes through four-eyes~~ is taken by an
    authorised administrator (SD-13).
- **Rollback:** reactivating an earlier approved version is audited and
  needs the approver role.
- **Protected manual corrections:** an admin edit is stored as a
  `correction {fact_id or match key, field, value, by, reason}`. It is
  re-applied to every later draft. If a new document contradicts it, a
  clarification is raised; the correction is never silently overwritten.

## 3. Identity rules

- **I-1 Identifiers are kept as written.** This covers hostnames, FQDNs,
  DB instance names, ports, paths and tool resource IDs.
  - For matching only, values are normalised: case-folded, trimmed, and for
    hostnames the FQDN's first label is also tried.
  - When the first label matches more than one entity, the result is
    `ASSET_AMBIGUOUS`. This is the same rule as the Sprint 1 ruling.
- **I-2 Exact identifier, same country.** Two documents with an exact
  identifier match in the same country refer to the same entity. The merge
  is automatic, recorded as DOCUMENTED, and both provenance items are kept.
- **I-2a An IP address is not an identity key** (AP-2, decided). IPs are
  reused, NATed and duplicated in DR.
  - An IP is an attribute.
  - It may support a proposal, but it never merges entities or proposes a
    merge on its own.
- **I-2b No merge proposals across countries** (AP-2). Cross-country
  sharing comes only from approved `shared_by` facts by the owning country.
- **I-2c No merge proposals between numbered siblings** (AP-2). Names that
  differ only in a numeric or index token (`api01`/`api02`, `db-a`/`db-b`)
  are never proposed for merging.
- **I-3 Similar names only propose.** Name similarity, or a token Jaccard
  score at or above a configurable threshold, only creates a
  `merge_proposal {a, b, score, basis}`. The admin confirms or rejects it,
  and **nothing merges by name alone**.
- **I-4 Same-name applications in different countries are distinct.**
  Only an approved fact (`shared_by`, or a confirmed merge) links them.
  This is HR-6.
- **I-5 Shared CIs.** One CI may serve several applications or countries,
  but only through APPROVED `shared_by` or `supports` facts.
- **I-6 Monitoring aliases** (`monitored_as`) are proposals until confirmed,
  as `INFERRED` facts. Confirmation turns them into `APPROVED_ALIAS`.
- **Determinism.** Inputs are processed in `(document sha256, locator)`
  order. The same documents, mappings and corrections give the same draft,
  IDs and diff, whatever the upload order.

## 4. Four domains and the single read interface

| Domain | Store | Linked by |
|---|---|---|
| KB (identity, topology, ownership) | KB SQLite | — |
| Defined Alerts | its own table or loader (today's Defined Alerts intake) | `ci entity_id` through `monitored_as` |
| Actual alerts | unchanged (`Alert`) | `(source, resource_id)` → `monitored_as` → CI |
| Metric readings | future (§7.3 telemetry, ADR-010) | `(source, resource_id)` → `monitored_as` → CI |

**The only way operational code reads knowledge:**

```python
cmon.kb.active(country: str) -> ActiveKB | None          # None = no ACTIVE version → today's no-KB behaviour
ActiveKB.version            -> str                        # "KB-XA-v7 (sha…)", echoed in every result
ActiveKB.reference()        -> ReferenceData              # compiled from the active facts; feeds analyse() unchanged
ActiveKB.resolve(tool, resource_id) -> entity_id | None   # monitored_as, APPROVED_ALIAS only
ActiveKB.entity(entity_id)  -> dict | None
ActiveKB.neighbours(entity_id, types: tuple[str, ...] = ()) -> list[dict]
```

- **What counts as active knowledge.** Only facts that are `APPROVED`, in
  the `ACTIVE` version, and of class `DOCUMENTED`, `APPROVED_ALIAS` or
  `ADMIN_PROVIDED`.
  - `INFERRED`, `CONFLICTING`, `UNKNOWN` and pending facts never reach
    analysis.
- **Effect on existing code:**
  - `analyse()` signatures are unchanged.
  - The server builds `reference={cc: active(cc).reference()}` when an
    active version exists, and otherwise behaves as today.
  - `kb_view` and `build_enrichment` become readers over `ActiveKB`.
  - The golden-hash scenarios use bundled reference files and no KB store,
    so they stay byte-identical.

## 5. Persistence

- **Store:** stdlib `sqlite3`, one database per deployment under `--kb-db
  PATH`, in WAL mode. Tables are scoped by country.
- **It survives restarts.** No path means an in-memory database, which is
  the default for tests.
- **Tables:**
  - `documents`, `blobs`, `runs`, `blocks`, `mappings`;
  - `facts`, `provenance`, `entities`, `merge_proposals`, `clarifications`;
  - `corrections`, `kb_versions`, `version_facts`;
  - `audit` (append-only).
- **Indexes:**
  - `facts(country, status)`, `facts(subject)`, `facts(object)`;
  - `entities(country, type)`;
  - `aliases(tool, resource_id)`;
  - `provenance(fact_id)`.
- **Cache:** `ActiveKB` is compiled once at activation and cached in memory.
  The cache is refreshed on activation or rollback, never per request.
- **Schema versioning:** `schema_version` table with forward-only
  migrations.

## 6. APIs (all under `/api/kb`, JSON, `?country=` required)

### 6.1 Routes

| Method and path | Purpose | Role |
|---|---|---|
| `POST /documents` (multipart, several files; parsed with stdlib `email.parser`) | upload; returns `document[]` and `batch_id` | editor |
| `GET /documents`, `GET /documents/{id}` | status, blocks summary | viewer |
| `GET /documents/{id}/mapping`, `PUT …/mapping` | suggestion; corrected mapping | editor |
| `POST /runs` `{document_ids}` | process; returns `run_id` | editor |
| `GET /runs/{id}`, `GET /runs/{id}/reconciliation` | progress; §1 reconciliation | viewer |
| `GET /entities?type=&application=&environment=&site=&status=&version=&q=` | paged, sorted by `entity_id` | viewer |
| `GET /relationships?…` (same filters plus `rel_type`) | paged | viewer |
| `GET /facts/{id}` and `GET /facts/{id}/evidence` | the fact; its provenance with block excerpts | viewer |
| `PATCH /facts/{id}`; `POST /facts/actions` `{action: confirm\|reject\|edit, fact_ids[], reason}` | single or bulk review | editor |
| `GET /merge-proposals`; `POST /merge-proposals/{id}` `{decision}` | identity review | editor |
| `GET /clarifications?status=`; `POST /clarifications/{id}/answer` | list and answer | editor |
| `GET /summary` | counts by type, status, evidence class and version | viewer |
| `GET /graph?root=&depth=&types=` | nodes and edges for the map. Edge `status` is shown, and INFERRED edges are drawn separately | viewer |
| `GET /understanding` | narrative (§6.3) | viewer |
| `GET /versions`; `GET /versions/{id}/diff?against=` | history and diff | viewer |
| `POST /versions` (draft from run); `POST /versions/{id}/submit` | create and submit | editor |
| `POST /versions/{id}/approve` \| `/reject` | four-eyes | approver |
| `POST /versions/{id}/activate`; `POST /versions/{id}/rollback` | activation and rollback | approver |
| `GET /audit?from=&to=&actor=&object=` | audit trail | approver, auditor |

### 6.2 Roles and scope

- **Roles:** `kb_viewer`, `kb_editor` (maker), `kb_approver` (checker) and
  `kb_auditor`. Every user is scoped to countries, and optionally to
  applications. A request outside that scope returns 404 and is logged, as
  `_foreign` does today.
- **Four-eyes (superseded by SD-13):** the approver of a version must not be the editor of any
  fact, correction or answer in that version's diff. This reuses the
  `workflow.py` rule.
- **AP-4 (superseded by SD-13; the rollback reason and audit entry remain):** whoever activates or rolls back to a version must not
  be the person who created it. A rollback also needs a reason and an audit
  entry.
- **Shared CIs:** approval follows `owning_country` (§2.1).
- **Audit:** every mutating call writes
  `{ts, actor, role, country, action, object_ids, before_hash, after_hash, reason}`.
- **OP-1 Identity is not authenticated today** (`server.py:6`–`15`; names
  are typed in). The Owner accepted the "prototype roles" label for now on
  2026-12-25. The role checks are enforced in code, but they are not
  access control until bank SSO or directory integration exists.
  - That integration is an Owner and security decision.
  - The UI must say "prototype roles", as `index.html` does today.

### 6.3 "What CMON understands"

- It is a list of `Statement {label, text, refs, code}` (`labels.py`),
  produced by **templates over ACTIVE facts only**. Every sentence carries
  the `fact_id`s it rests on.
- Example: "Application A-12 (XA, PROD) depends on DB instance db-07 [F-…],
  hosted on cluster c-2 in site S1 [F-…]".
- Gaps are stated as UNKNOWN, for example "no hosting documented for …".
- No generative text is used.

## 7. Document understanding (what we can and cannot do)

### 7.1 Formats

| Format | Approach | Status |
|---|---|---|
| CSV, TSV | stdlib `csv`; reuse `intake.read_rows` | Supported; deterministic |
| XLSX | stdlib `zipfile` plus `xml.etree`: sheets, shared strings, merged cells. Formulas use the **cached value**, flagged `formula` and never evaluated | Supported; deterministic |
| DOCX | stdlib `zipfile` plus `xml.etree`: paragraphs, heading styles as sections, tables as table blocks | Supported; deterministic |
| TXT, MD, JSON | stdlib | Supported |
| PDF (text) | **pypdf** (BSD-3-Clause; Owner approved 2026-12-25), installed as the optional extra `kb` (`pip install -e ".[kb]"`). Without it, PDFs give `UNSUPPORTED_FORMAT` with the reason "pypdf not installed" | Supported with the extra |
| PDF (tables) | pypdf gives text only. Tables come from text rules: `INFERRED`, LOW, flagged "layout not preserved" | Limited |
| Images (PNG/JPG, scanned pages, embedded images) | **Local Tesseract** (Apache-2.0; Owner approved 2026-12-25), run as a local binary with no network. Facts carry `method: OCR` and stay `INFERRED` until confirmed. If Tesseract is missing, the result is `IMAGE_NOT_READ` with that reason | Supported, as INFERRED |
| Diagrams (Visio, drawn topology) | OCR reads box labels only. **Connections, arrows and layout are never interpreted**; the result is `DIAGRAM_EDGES_NOT_READ` | Labels only |
| XLSM, DOCM, encrypted or password-protected files, XLS, DOC | Macros never run. XLSM and DOCM are read for data only, flagged `macro_present`. Encrypted files and the binary formats are rejected with a reason | Partial or rejected |

- **OP-2 and OP-3 are decided** (above).
  - The core stays stdlib-only: `dependencies = []` is unchanged.
  - pypdf and Tesseract are used only in `cmon.kb.readers`, behind
    availability checks.
  - Tesseract is called as a subprocess with a fixed argument list, a
    timeout, a per-page limit and temporary files in a private directory.
- **LLM/SLM:** an interface `kb.extractors.llm` exists as a stub, **disabled
  by default and not available today**.
  - Enabling it needs Owner approval and the on-prem AI zone
    (`sprint-2/onprem-ai-architecture.md`).
  - Its output would only ever be `INFERRED` facts that need review.
- **Extraction methods today:** rule-based and statistical only.
  - Tables: header vocabulary, value patterns and confirmed mappings.
  - Text: patterns such as "X depends on Y", "X runs on Y", "port 1521/tcp",
    and hostname or IP regexes. Text-rule facts are `INFERRED`, MEDIUM or
    LOW, until reviewed.
  - We claim no understanding beyond this. The capabilities panel says so.

### 7.2 Untrusted content

- **Size limits, configurable:** 20 MB per file, 100 MB per batch, 50 files
  per batch.
- **Zip limits:** at most 2,000 entries, 200 MB total uncompressed, and an
  entry compression ratio of at most 100. Paths are read in memory only and
  never extracted to disk.
- **XML:** any `DOCTYPE` or `ENTITY` is rejected (OOXML never needs them).
  External references are never resolved.
- **Output:** every extracted text is HTML-escaped on output (the existing
  `kb_xss` tests are extended) and guarded against CSV injection on export
  (contracts §7.4).
- **Personal data:** extracted personal data is flagged with the existing
  `no_personal_data` check (`reference.py:175`). Owner and team names are
  only allowed as `team` entities.
- **OP-4 (Owner approved, 2026-12-25): body cap.** The cap is 20 MB on
  `POST /api/kb/documents` only. The existing 64 KB cap (`server.py:56`)
  stays on every other route. Nour tests both caps.

## 8. Reuse

| Existing | Reused as |
|---|---|
| `intake.py`: `Mapping`, `parse_mapping`, `read_rows`, `normalise`, `dry_run`, `draft_catalogue` | The table field-mapping, validation and dry-run step. The mapping suggestion produces a `Mapping` the admin edits |
| `reference.py`: `ReferenceData`, the validators, `no_personal_data` | `ActiveKB.reference()` compiles to it, so `analyse()` is untouched |
| `kb.py`: `kb_view`, `build_enrichment`, `sample_enrichment` | Readers over `ActiveKB`; the P1/P4 lifecycle gate is kept, and EOL stays hidden |
| `workflow.py` four-eyes rule; the ledger's audit style | Version approval and audit |
| `labels.py` `Statement`; `cmon.finding/1` conventions (versions in refs, sorting, `automatic: false`) | Narrative, evidence and clarifications |
| `window.py`, noise and alert-gaps modules | Unchanged, paused. They read `ActiveKB` only when the work resumes |

## 9. Open points

| OP | Point | Who decides |
|---|---|---|
| OP-1 | Real authentication (SSO/directory) | Owner + security. "Prototype roles" accepted for now |
| OP-2 | PDF | **Decided:** pypdf, as the optional extra `kb` |
| OP-3 | OCR | **Decided:** local Tesseract. Results INFERRED; diagram edges never read |
| OP-4 | Upload cap | **Decided:** 20 MB, upload route only |
| OP-5 | Where Defined Alerts live: a KB table or a separate loader. Proposal: separate table, same DB, linked by `entity_id` | Adam, with Dev-2, this week |
| OP-6 | Whether one KB version covers one country or several. Proposal: one version per country; shared CIs referenced from each | Adam + Abd |

## 10. Rulings on 062443e (Adam, 2026-12-25)

- **R-1 (superseded by SD-13; see the note at the top).** The three-person rule is kept, and no person is faked.
  - Compiled reference data goes through the existing `approval` validator
    unchanged (`reference.py:181`).
  - It maps to `submitted_by = kb_version.created_by`,
    `validated_by = kb_version.validated_by` and
    `approved_by = kb_version.approved_by`. All three must be distinct real
    people.
  - `validated_by` is a person with role `kb_validator`, or any `kb_editor`
    other than the creator. That person signs `POST /versions/{id}/validate`
    after reviewing the reconciliation and conflicts.
  - Submit for approval is refused until the version has been validated.
  - Automated checks are recorded as
    `quality_checks {ruleset_version, passed, failed[]}` on the version.
    They are never put in a person field.
  - Reason: the catalogue's three-person rule is an existing control. A
    synthetic validator name would pass the check without meeting its
    intent.
- **R-2 Field names.**
  - `kb_version` fields: `created_by`, `editors[]` (everyone who edited,
    corrected or answered anything in the diff; sorted and de-duplicated),
    `validated_by`, `approved_by`, `activated_by`, and `reason` for
    activation and rollback.
  - (Superseded by SD-13. `validated_by` is optional.) Four-eyes: `approved_by` is not in `editors[]` and not `created_by`, and
    `activated_by` is not `created_by` (AP-4).
  - Entity field: `owning_country`, required when `country` is null.
  - Every mutating body carries `actor: {name, role}`. The audit record
    uses the same `actor`.
  - `POST /facts/actions` accepts `{action: "retire", fact_ids[], reason}`.
    It records a pending retirement, which takes effect only in an approved
    version (AP-3).
- **R-3 Edits from the map before a fact exists** use
  `POST /facts/actions {action: "propose", kind, subject, predicate, object,
  attributes, reason}`.
  - The proposal creates an `ADMIN_PROVIDED` fact with status
    `PENDING_REVIEW` and `method: ADMIN`.
  - Its provenance is `{source: "admin", actor, reason, ts}`.
  - It is stored as a protected correction, so later drafts keep it.
  - A subject or object that is not an existing entity is refused with 400.
    Propose the entity first.
- **R-4 Batches span requests.**
  - A single request is at most 20 MB (OP-4).
  - The first response returns `batch_id`. Later uploads pass `batch_id`.
  - The server enforces the batch limits of 100 MB and 50 files across
    requests.
  - A batch closes after `POST /runs`, or after 60 min of inactivity.

**Owners to start in parallel:**
- Dev-2: store, readers, pipeline, intake reuse.
- Omar: classification and mapping suggestion, text rules, entity resolution.
- Tala: the APIs in §6 and the UI.
- Lara: UX for review, clarification and the graph.
- Abd: field vocabularies, clarification rules, acceptance criteria.
- Nour: reconciliation invariant, identity rules, untrusted-file tests, four-eyes.

Adam (Lead AI Architect). *If it isn't in an ADR, it wasn't decided:* this
contract is ADR-014. OP-1 to OP-4 wait for the Owner.
