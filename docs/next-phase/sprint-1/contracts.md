# Sprint 1 shared contracts (v1)

**Owner:** Adam (Lead AI Architect). Date: 2026-12-23.

**Changes to this file.** Additive changes only. Anything that breaks the
contract goes through Adam. Statement objects keep today's shape,
`{"label", "text", "refs", "code"}` (`src/cmon/labels.py:95`).

## 0. Rules for every contract

- **Nothing existing changes.** The output of `intelligence.analyse()`,
  `report_to_dict()` (`src/cmon/intelligence.py:1845`), `/api/state`, all
  `/api/incidents/...` routes, `/` and `index.html` behaviour are
  byte-identical. Each new view is a pure function over existing objects.
- **Country.** Every new route needs `?country=CC`.
  - A server started without `--country` answers 404, as R10.11 does today.
  - Another country's ID returns 404 and is logged, as `_foreign` does
    (`src/cmon/web/server.py:158`).
- **Determinism.** All lists are sorted by stated keys. The same input in any
  order gives identical JSON.
- **No network** and no new packages.
- **Synthetic data only.**
- **Labels on every item:**
  - `label`: one of OBSERVED, DERIVED, INFERRED, UNKNOWN;
  - `method`: one of `RULE-BASED`, `STATISTICAL`.
  - Sprint 1 has nothing ML or generative. PI-2 forecasts are STATISTICAL and
    stay hidden unless the SDN-11 gate is met.
- **No suppression and no decision change.** Views never alter groups,
  situations, recommendations, tiers or escalation.

### 0.1 Allowed exceptions to "byte-identical" (decision, 2026-12-23, after Nour's gate report)

Only the following changes are allowed in existing outputs:

| ID | Change | Where | Why allowed | Conditions |
|---|---|---|---|---|
| **EX-1 (ISO-1, S1-36)** | Browser state in static exports is keyed `cmon:<page>:<dataset>:<country>:<snapshot>:<variant>`, not by group IDs alone | `index.html` and `export_preview` | An Owner-reported defect. Scenarios share one ledger today. | Server-side ledger and all `/api` routes unchanged. Nour's ISO-1 test changes from xfail to pass. |
| **EX-2 (REC-1, S1-10)** | The header and legend reconcile: problem groups plus recovery groups equal the stated total, and recovery groups are named | `index.html` display text only | An Owner-reported defect | No change to the counts' source (`/api/state`) and no change to any recommendation. Nour's REC-1 test passes. |
| **EX-3 (P2-3)** | Raw-alert datasets analysed by `analyse()` without knowledge (Owner-approved progressive analysis) | `server.py` dataset loading | Owner approval ("full applicable analysis for raw alerts without a Knowledge Base") | Groups, group IDs, lead alerts and recommendations for those datasets stay identical. Only added fields may differ. |

**Additions to the exceptions (2026-12-23, Omar's hand-back):**
- **EX-1 also covers the live `/` boot gaining `snapshot` and `variant`.**
  The same shared-state defect exists on live servers.
  - Key scheme: `cmon:<page>:<dataset>:<country>:<snapshot>:<variant>[:ledger:<hash> | :drafts | :prefs]`.
  - `page` is `analyst` for `index.html` and `portal` for the portal.
- **EX-4 (VD-F1, a Low defect, rule by Abd):** wording of the M6 "not
  reporting since" line only. The blocker logic is unchanged.

**Incoming additions** (Omar's `correlation_graph`; Dev-2's asset, EOL and
location sources):
- additive fields only;
- every item carries `label` and `method`;
- graph edges are DOCUMENTED only, with INFERRED shown separately and never
  linked;
- inventory identity only; EOL columns are not read before P4 (MR-8);
- `--diff` must show 0 changed, or come to Adam for review.

**Not allowed:** new panels or features in `index.html`, including the
knowledge panel in the existing Situations view (Omar's WIP 4c487fa). That
content belongs in the portal, through `progressive_view` (§1).

**Golden hashes.** These are regenerated only after Adam reviews the exact
list of changed files and Nour shows that every other hash is unchanged.

## 1. Progressive analysis view (Omar: `src/cmon/progressive.py`)

**Signature:**

```python
def progressive_view(report: CountryReport, reference: ReferenceData) -> dict  # schema "cmon.progressive/1"
```

**Route:** `GET /api/progressive?country=CC`.

**Response:**

```json
{
 "schema": "cmon.progressive/1", "country": "XA", "as_of": "…Z",
 "knowledge": {"basis": "NONE|PARTIAL|FULL", "catalogue_ref": "…|null", "dictionaries": ["DICT-…"],
               "sources": true, "heartbeats": true, "mapped_problem_groups": 0, "unmapped_problem_groups": 0},
 "noise": {"alerts": 0, "problem_alerts": 0, "problem_groups": 0, "recovery_groups": 0, "episodes": 0,
           "situations": 0, "duplicates_collapsed": 0, "cross_source_groups": 0, "repetitive_episodes": 0,
           "flapping_episodes": 0, "multi_component_situations": 0, "method": "RULE-BASED"},
 "overview": [{
   "situation_id": "…", "situation_key": "…", "knowledge_basis": "TOPOLOGY|COMPONENT|NONE",
   "what_happened": {"text": "…", "label": "…", "refs": [], "code": "…", "method": "RULE-BASED"},
   "affected": [{"kind": "application|component", "id": "…", "name": "…", "criticality": "TIER1|…|UNKNOWN"}],
   "root_cause": {"resource_id": "…|null", "score": 0, "confidence": "STRONG|MODERATE|MODERATE_NO_ALTERNATIVE|TIE|SINGLE|NONE",
                  "statement": {…}, "method": "RULE-BASED"},
   "customer_impact": {"state": "OBSERVED|UNKNOWN", "statement": {…}},
   "recommendation": "CALL|MONITOR|NO ACTION", "rule": "Rule n",
   "monitoring_gaps": [{…statement, "method": "RULE-BASED"}],
   "missing_knowledge": [{…statement, "method": "RULE-BASED"}],
   "drill": {"situation_key": "…", "group_ids": ["…"]}
 }],
 "co_occurrence": [{"group_ids": ["…"], "resource_ids": ["…"], "first": "…Z", "last": "…Z",
                    "window_s": 600, "linked": false, "label": "OBSERVED", "method": "RULE-BASED",
                    "text": "Occurred within 10 min; no documented dependency; not linked"}],
 "recurrence": [{"key": "resource|condition", "episodes": 0, "statement": {…}, "method": "RULE-BASED"}],
 "missing_knowledge": [{…statement, "method": "RULE-BASED"}]
}
```

**Field rules:**

- **`knowledge.basis`:**
  - NONE when the country has no catalogue (`empty_reference`,
    `src/cmon/reference.py:1667`);
  - FULL when there is a catalogue and no unmapped problem groups;
  - PARTIAL otherwise.
- **`overview`:**
  - one entry per existing situation, in `report_to_dict` order;
  - every value is taken from `SituationAssessment` (`src/cmon/intelligence.py:113`);
  - `monitoring_gaps` = the M2 and M3 items; `missing_knowledge` = the other
    M-items;
  - `confidence` is mapped from the existing CONF statement constants
    (`src/cmon/correlation.py:31`–`34`, `:459`–`476`). Nothing is
    recomputed.
- **`co_occurrence`:**
  - covers problem groups at least WARNING that overlap within
    `correlation_window` and are **not** in the same situation;
  - they are display only, and **`linked` is always false**;
  - situations never change;
  - sorted by `(first, group_ids)`.
- **`recurrence`:** PI-1 data only (`src/cmon/intelligence.py:477`).

## 2. Knowledge Base view (Dev-2: `src/cmon/kb.py`)

**Signature:**

```python
def kb_view(reference: ReferenceData, proposals: dict | None = None) -> dict  # schema "cmon.kb/1"
```

**Route:** `GET /api/kb?country=CC`. It is read-only, and there are no write
routes in Sprint 1.

**Response:**

```json
{
 "schema": "cmon.kb/1", "country": "XA", "catalogue_ref": "…|null", "versions": ["…"],
 "applications": [{"application_id": "…", "name": "…", "criticality": "…", "customer_facing": true,
                   "owner_team": "…|null", "dictionary_id": "…|null", "services": ["BS-…"],
                   "provenance": {"source": "catalogue", "ref": "…"}}],
 "components": [{"resource_id": "…", "name": "…", "category": "…", "role": "…", "application_ids": ["…"],
                 "data_center": "…", "monitored_by": ["…"], "owner_team": "…|null", "oncall_ref": "…|null",
                 "provenance": {…}}],
 "edges": [{"from": "…", "to": "…|null", "type": "…|null", "status": "DOCUMENTED|INFERRED|MISSING",
            "provenance": {"source": "catalogue|proposals|check", "ref": "…", "document": "…|null", "section": "…|null"},
            "evidence": "…|null", "used_by_rules": true}],
 "gaps": [{"code": "…", "subject": "…", "label": "UNKNOWN", "text": "…"}],
 "counts": {"applications": 0, "components": 0, "documented": 0, "inferred": 0, "missing": 0, "gaps": 0}
}
```

**Edge status:**

| Status | Where it comes from | `used_by_rules` |
|---|---|---|
| **DOCUMENTED** | Every approved catalogue edge | true |
| **INFERRED** | Only from the optional `<CC>/proposals.json` (`cmon.proposals/1`). The `reference.py` loaders and every rule never read this file. | false |
| **MISSING** | A check result. Example: a component with no edges is shown as `{"from": rid, "to": null, "type": null}` with the reason in `evidence`. | false |

**`gaps`:** components with no owner or on-call, an application with no
dictionary, a component with empty `monitored_by`, and a catalogue absent for
the country.

**Sorting:**
- applications and components by ID;
- edges by `(status, from, to, type)`;
- gaps by `(code, subject)`.

## 3. Intake: mapping and dry run (Dev-2: `src/cmon/intake.py`)

### 3.1 Mapping format

A mapping is Abd's three tables (`vision-alignment/source-mapping-templates.md`
§2), held as one JSON document. A loader also reads the three CSV files into
the same structure.

```json
{"schema": "cmon.mapping/1",
 "header": {"mapping_id": "MAP-XA-APPDICT-1", "source_kind": "application_dictionary|application_architecture|cmon_dictionary|defined_alerts|inventory|location_mapping|actual_alerts",
            "country": "XA", "version": 1, "source_system": "…", "source_format": "csv|xlsx|json|document|other",
            "source_document": "…", "source_document_version": "…", "row_meaning": "…",
            "date_format": "…", "time_zone": "+03:00", "list_separator": ";",
            "submitted_by_role": "…", "validated_by_role": "…", "approved_by_role": "…", "status": "DRAFT|APPROVED|RETIRED"},
 "fields": [{"cmon_field": "…", "required": "MIN|OPT", "source_field": "…|null", "transform": "none",
             "args": [], "value_map_id": "…|null", "default": null, "if_absent": "REFUSE_ROW|VISIBLE|UNKNOWN|MISSING_KNOWLEDGE"}],
 "value_maps": {"SEV-1": {"field": "severity", "values": {"P1": "critical"}, "unlisted": "REFUSE|UNKNOWN|OTHER|MISSING"}}}
```

**Transforms:** exactly the list in templates §2.4. Nothing free-form.
`parse_threshold` uses only the patterns declared in `args`.

**Rejected by `load_mapping` with a file-and-field error:**
- MR-1: an unaddressed MIN field;
- MR-4: a default on `alert_id`, `timestamp`, `severity` or `resource_id`;
- a severity value map whose `unlisted` is not REFUSE.

### 3.2 Signatures

```python
def load_mapping(doc_or_path) -> Mapping                       # raises ReferenceDataError-style errors
def read_rows(path_or_text, source_format: str) -> list[dict]   # csv or json only (xlsx: export to csv)
def dry_run(mapping: Mapping, rows: list[dict], source_name: str) -> dict  # schema "cmon.intake-report/1"; writes nothing
```

### 3.3 Dry-run report

```json
{"schema": "cmon.intake-report/1", "mapping_id": "…", "mapping_version": 1, "source_kind": "…", "country": "XA",
 "source_name": "…", "source_sha256": "…", "rows_read": 0, "rows_loaded": 0,
 "rows_refused": [{"row_ref": "row 7", "reasons": ["severity 'Sev9' not in SEV-1"]}],
 "unlisted_values": [{"field": "…", "value": "…", "count": 0, "rule": "…"}],
 "absent_fields": [{"field": "…", "if_absent": "…", "count": 0}],
 "outcomes": {"REFUSE_ROW": 0, "VISIBLE": 0, "UNKNOWN": 0, "MISSING_KNOWLEDGE": 0},
 "defaults_used": [{"field": "…", "count": 0}],
 "records_preview": [{"record": {…}, "provenance": {"mapping_id": "…", "version": 1, "source_document": "…", "row_ref": "…"}}],
 "checks": {"rows_add_up": true, "cross_country_rows": 0, "personal_data_flags": 0}}
```

**Invariants:**
- `rows_read == rows_loaded + len(rows_refused)`.
- MR-6: a row whose own country differs from the mapping's country is
  refused.
- MR-7: shuffled rows give an identical report.
- `actual_alerts` records must pass `alert_from_dict` (`src/cmon/models.py`).
- `records_preview` holds at most 20 records, in row order.

### 3.4 Routes

- `POST /api/intake/dry-run?country=CC`
  - Body: `{"mapping": {…}, "rows": [...]}` or `{"mapping": {…}, "csv": "…"}`.
  - Limits: 2 MB and 10,000 rows. Over the limit returns 413.
  - Returns 200 with the report, or 400 with the mapping error.
  - Nothing is stored.
- `GET /api/intake/samples?country=CC`
  - Lists the bundled synthetic sample mappings (for the portal demo), with
    their contents.

### 3.5 Rulings on Dev-2's hand-back (ca7d991)

- **Ordering, MR-7.**
  - `records_preview` is sorted by record key, not by row order. This
    replaces the row-order wording in §3.3.
  - `rows_refused` is sorted by `(reasons, row_ref)`.
  - `source_sha256` is the hash of the row set, independent of order.
  - A shuffle gives an identical report except for `row_ref` values.
- **Additions accepted** (additive):
  - in the report: `draft`, `mapping_status`, per-row `codes`,
    `fallbacks_used`, `missing_edges`, `checks.cross_country_refused`;
  - in the KB view: `edge_class`, `read_only`, and the `alert_resources`
    keyword, which yields MISSING edges for unmapped resources.
- **Value maps:**
  - one field per map;
  - a `*` row declares the rule for unlisted values; with no `*` row,
    unlisted values are refused;
  - an unknown category is refused;
  - severity maps always refuse (MR-5).
- **Ownership gap.** An owner or on-call on the application suppresses the
  COMPONENT_NO_OWNER and COMPONENT_NO_ONCALL gaps for Sprint 1.
  Follow-up: add an informational `COMPONENT_CONTACT_FROM_APPLICATION` gap,
  so the KB and M9 stay consistent.
- **Draft catalogue.**
  - Applications with UNKNOWN criticality, customer-facing flag, owner or
    on-call stay out, and each is listed in the notes, until BQ-30 is
    decided.
  - Placeholder approver names are acceptable only with status DRAFT.
  - **A hard-coded `oncall-` prefix is not allowed,** because it silently
    changes a value. A prefix must be declared in the mapping
    (`prefix(oncall-)`). An undeclared value that fails the pattern is left
    out and listed in the notes.

### 3.6 Analysis window (Owner direction, 2026-12-24)

Owners: Omar (engine and API), Tala (selector), Lara (mockups).

**Parameter.** `analysis_window` takes one of two forms:
- a preset: `15m`, `30m`, `1h`, `2h` or `24h`;
- a custom range: `from` and `to`, ISO 8601 in UTC, with `from < to`.

It is always relative to an explicit `as_of`. A preset means
`[as_of − duration, as_of]`. For a custom range, `as_of = to`. The wall clock
is never read in the engine or in tests.

**API.** Read routes `/api/state`, `/api/progressive` and `/api/situations`
accept either `?window=2h` or `?from=…&to=…`.
- A malformed value, or both forms at once, returns 400.
- Every response echoes
  `"window": {"preset": "2h|null", "from": "…Z", "to": "…Z", "as_of": "…Z"}`.
- The server can be started with a window (`--window 2h`, or
  `--from/--to`). The store, and so the incident and approval screens, is
  then built over that window. **The workflow code is unchanged.**

**Default.** With no window, behaviour is exactly today's: the full input,
with today's `as_of`. All existing output and golden hashes stay
byte-identical.

**How it works.**
- Alerts with `from ≤ timestamp ≤ to` are kept before `analyse()` runs, and
  heartbeats likewise.
- Determinism is unchanged: the same input, window and `as_of` give the same
  groups, IDs, leads and situations, in any order.

**What a window boundary means:**
- Only alerts inside the window exist for that analysis. A repeat just
  outside the window is not counted, and does not join a group.
- A group that straddles the boundary is formed only from its in-window
  alerts. Its group ID can therefore differ from the full-input run, because
  IDs hash the member alert IDs.
- Episodes, flapping counts, recovery pairing and M-items see only the
  window. Consequences:
  - A recovery after `to` is absent, so an M5 "no recovery" line can appear.
  - A cause that started before `from` is not seen. The report states:
    "analysis window starts at …; earlier events are not included".
- Knowledge (catalogue, flows, Defined Alerts, inventory) is not windowed.
  It applies in full from day one.
- History-based items (PI-1, PI-2, multi-day patterns) use whatever history
  is supplied. With none, they read "no history in scope". **They are never
  a prerequisite** for analysis.

**Acceptance criteria.** Abd's S2-1 to S2-12
(`sprint-2/requirements-gap.md` §5) are the acceptance criteria. In
particular:
- only in-window alerts are counted (S2-2, S2-6);
- a recovery in the window whose problem is before `from` reads "problem
  outside window" and is never confirmed (S2-10);
- `from > to` is refused with a message (400; S2-12);
- `from == to` is also refused, because `from < to` is required;
- potential impact from knowledge is labelled "potential (from knowledge)",
  and customer impact stays evidence-gated (S2-8).

**No arbitrary limits.** Any window length is accepted. Only the existing
body and row limits apply.

**Default by mode (Owner approval, 2026-12-24). This replaces "Default" for
new routes only.**
- *Mode* is a field each dataset declares: `"mode": "operational" | "uploaded"`.
  It is never guessed from the file name or the data.
  - An `operational` dataset defaults to `window=2h`, measured back from the
    dataset's `as_of`. The wall clock is never used.
  - An `uploaded` (historical) dataset defaults to its full range. `from`/`to`
    are optional.
- *New routes*: `/api/noise`, `/api/alert-gaps`, their `.csv` exports and the
  portal. With no window parameter they apply the mode default and echo it,
  with `"defaulted": true`.
- *Existing routes*: `/api/state`, `/api/situations`, `/api/progressive` and
  the `index.html` incident screens. Their no-parameter behaviour is
  unchanged, so the golden hashes stay byte-identical. In operational mode the
  portal sends `window=2h` explicitly.
- *Bundled synthetic scenarios* (ruling):
  - Mobile Banking T1 and T2 are `operational`.
  - The shift, the demo, the customer-impact scenario and the generated
    synthetic files are `uploaded`, so the default is their full range.
  - The mode is set in the scenario registry, and Nour tests it.
- *No silent loss*: when a window excludes alerts, the response states it as
  `"excluded_outside_window": N`, and the UI shows it. The no-lost-evidence
  check then applies to the in-window alerts. Test: for a T1/T2 run, the 2h
  window gives N = 0. If it does not, the scenario's `as_of` is wrong.
  Raise it with Adam; do not widen the default.

## 4. Portal (Tala: `src/cmon/web/portal.html` plus routes in `src/cmon/web/server.py`)

| Route | Serves |
|---|---|
| `GET /portal` | The intelligence-first portal page. Boot data uses the same `<!--CMON_BOOT-->` pattern as `render_page` (`src/cmon/web/server.py:125`). |
| `GET /api/progressive`, `GET /api/kb`, `POST /api/intake/dry-run`, `GET /api/intake/samples` | Sections 1–3 |

- **Portal sections:**
  - Overview, from `overview` and `noise`;
  - Noise and patterns, from `noise`, `co_occurrence` and `recurrence`;
  - Knowledge Base, from `/api/kb`;
  - Intake, the dry run;
  - Incidents and approvals, through links only.
- **Reaching the existing screens unchanged.**
  - The portal links to `/#situations/<situation_key>` and
    `/#incidents/<INC-id>`.
  - The only change allowed in `index.html` is a hash handler that selects
    the existing view and item. No workflow rule, mirror code or API changes.
  - Opening an incident still uses the existing screen and
    `POST /api/situations/<key>/open`.
- **Static previews:** `export_portal(...)` embeds the three JSON payloads.
  - Browser storage keys are namespaced
    `cmon:<page>:<dataset>:<country>:<snapshot>:<variant>`, so previews never
    share state. This fixes the isolation issue Lara and the Owner found.
  - No external fonts by default.
- **Mobile first:** works from a 360 px width. Technical evidence (feature
  points, rule IDs, policies, refs) appears only on drill-down.

## 5. Ownership and tests

| Item | Owner | Nour's contract tests (minimum) |
|---|---|---|
| `progressive.py` | Omar | Schema keys; `linked` always false; existing `report_to_dict` byte-identical; basis NONE/PARTIAL/FULL on Tala's `noise-baseline` hand datasets; shuffle-identical; CRITICAL still CALL |
| `kb.py` | Dev-2 | Edge counts equal the catalogue; INFERRED never used by rules (the analyse output is identical with `proposals.json` present); MISSING for an edge-less component; sorting |
| `intake.py` | Dev-2 | MR-1, MR-4, MR-5, MR-6, MR-7; rows add up; unknown severity refused and named; no writes |
| `server.py` routes, `portal.html` | Tala | Country 404s; existing routes unchanged; storage-key isolation; no external requests (Playwright) |

**Branch handback:** each branch hands back its branch name, commit, the
files changed and the tests it added. Adam reviews from the diff paths; Nour
reports the test results; Zain merges onto `claude/gracious-ride-srn1fm` only
after both. **Nothing goes to `main`.**

## 7. Workstreams WS1 Noise and WS2 Alert Gaps (2026-12-24)

### 7.0 Rules carried over

- Additive only. Frozen outputs are unchanged (`--diff` shows 0 changed).
- Country-scoped routes: 404 without `--country`; another country gets a
  logged 404.
- **Recommendations only.** Nothing suppresses, acknowledges, closes or
  delays an alert. Nothing changes monitoring configuration, a
  recommendation, a tier or escalation.
- **CRITICAL and mandatory-escalation alerts are never a false-positive or
  non-actionable candidate.**
- No history prerequisite. Everything runs on the analysis window (§3.6) plus
  whatever knowledge and history are supplied.
- Abd's business rules and acceptance criteria define the calculations.
  This section fixes only the shapes and who owns what.

### 7.1 Shared finding schema (`cmon.finding/1`, helpers in `src/cmon/findings.py`)

```json
{"finding_key": "sha256(type|country|sorted scope refs|rule version)", "finding_id": "finding_key + window hash",
 "module": "noise|alert-gaps", "type": "…", "country": "XA",
 "scope": {"application_ids": [], "resource_ids": [], "sources": [], "rule_ids": [], "group_ids": []},
 "title": "one line", "evidence": [{"kind": "alert|group|episode|rule|kb", "ref": "…", "version": "…|null",
                                   "statement": {"label": "…", "text": "…", "refs": [], "code": "…"}}],
 "method": "RULE-BASED|STATISTICAL", "confidence": "HIGH|MEDIUM|LOW",
 "assessment_class": "CONFIRMED_GAP|POTENTIAL_GAP|INSUFFICIENT_EVIDENCE|MISSING_KNOWLEDGE|null",
 "affected": {"application": "id|UNMAPPED", "component": "resource id|UNMAPPED"},
 "potential_impact": {"label": "potential (from knowledge)|UNKNOWN", "text": "…", "refs": ["kb ref@version"]},
 "missing_information": ["statement …"],
 "recommendation": {"text": "…", "action_kind": "review|tune|add_monitoring|consolidate|investigate", "automatic": false},
 "estimate": {"…": "savings block, §7.4, or null"},
 "window": {"preset": "…|null", "from": "…Z", "to": "…Z", "as_of": "…Z"},
 "knowledge_basis": "NONE|PARTIAL|FULL"}
```

**Field rules:**
- **`finding_key`** is stable across windows, and is used for feedback.
  **`finding_id`** identifies one instance in one window.
- **`evidence`:** every finding has at least one item. Every KB or rule
  reference carries its version.
- **`assessment_class`** (Owner clarification, 2026-12-24): required for
  alert-gaps findings, null for noise findings. The first class that applies
  wins, in this order:
  - `MISSING_KNOWLEDGE`: the KB entry needed to judge the gap is absent;
  - `INSUFFICIENT_EVIDENCE`: the knowledge exists, but the window or data
    cannot decide;
  - `POTENTIAL_GAP`: the evidence points to a gap that nothing independent
    corroborates;
  - `CONFIRMED_GAP`: the gap rests on DOCUMENTED knowledge and corroborating
    evidence.
- **Required on every finding (both modules):**
  - `affected.application` and `affected.component`: `UNMAPPED` when the KB
    has no mapping, never blank;
  - `potential_impact`: only from KB DOCUMENTED relations, labelled
    "potential (from knowledge)", otherwise `UNKNOWN`. Customer impact stays
    evidence-gated;
  - `missing_information`: what would raise the confidence or the class.
    `[]` only when there is nothing missing.
- **`automatic`** is always false.
- **Sorting:** `(type, -confidence rank, finding_key)`.

### 7.2 Module responses

| Route | Module (owner) | Schema |
|---|---|---|
| `GET /api/noise?country=&window=…` (or `from`/`to`) | `src/cmon/noise.py` (Omar) | `cmon.noise/1` |
| `GET /api/alert-gaps?country=&window=…` | `src/cmon/alert_gaps.py` (Dev-2) | `cmon.alert-gaps/1` |
| `GET /api/noise.csv`, `GET /api/alert-gaps.csv` (same parameters) | `src/cmon/export.py` (Tala) | CSV, §7.4 |

Both module responses have this shape:

```json
{"schema": "cmon.noise/1 | cmon.alert-gaps/1", "country": "XA", "window": {…}, "knowledge_basis": "…",
 "summary": {"…": "KPI counts by type; every count reconciles with the findings list"},
 "breakdowns": {"…": "§7.4 output"}, "findings": ["cmon.finding/1 …"], "missing_knowledge": ["statement …"],
 "capabilities": [{"analysis": "STORM|RULE_SILENT|…", "status": "available|limited|unavailable", "reason": "…"}]}
```

`capabilities` lists every finding type of the module, one entry each. The
key is `analysis` in both modules (ruling, 2026-12-24); noise renames `name`.
- `limited` or `unavailable` must give a reason, for example "no Defined
  Alerts loaded" or "window shorter than the rule's expected interval";
- `available` uses `reason: ""`;
- the entries are sorted by `analysis`.

The UI shows these instead of silently empty panels.

**Finding types:**
- **noise:** `DUPLICATE`, `REPETITIVE`, `STORM`, `FLAPPING`,
  `SELF_RECOVERED`, `FALSE_POSITIVE_CANDIDATE`;
- **alert-gaps:** `COVERAGE_MISSING`, `COMPONENT_UNMONITORED`,
  `RULE_DUPLICATE`, `RULE_CONFLICT`, `THRESHOLD_SUSPECT`, `RULE_SILENT`,
  `BLIND_SPOT`, `ENHANCEMENT`.

These map to MC-1 to MC-15 (MI §2.2), and Abd's document holds each
calculation.

**Type-specific rules:**
- `SELF_RECOVERED`: "confirmed" only when recovery validation passes
  (V1–V5). Otherwise "recovery reported, not confirmed".
- `RULE_SILENT`: **silence alone is never "ineffective".**
  - The text says "no alerts observed in window", never "ineffective" or
    "broken".
  - With no corroboration, the class is at most `INSUFFICIENT_EVIDENCE`.
  - Supporting evidence can raise the class to `POTENTIAL_GAP` at most.
    Supporting evidence is any of: related alerts on the same component;
    another source alerting on the same condition; the KB's expected
    frequency being shorter than the window.
  - `CONFIRMED_GAP` (Owner, 2026-12-24) needs the rule's trigger condition
    (metric, threshold or operator, and duration) to be validated against
    in-window telemetry. That telemetry must show the condition held for the
    full duration on the rule's target. Otherwise the finding keeps the lower
    class, and `missing_information` lists what was missing.
  - A short window (2h by default) never by itself raises the class.

**Noise rulings on Abd's business validation (Adam, 2026-12-24; the Owner
may reverse them):**
- **BR-V1 adopted.** A flapping episode is reported as FLAPPING, never also
  as REPETITIVE. This prevents double counting in KPIs and savings. Its
  alerts stay in the FLAPPING evidence.
- **BR-V2 adopted.** A flapping episode is never a FALSE_POSITIVE_CANDIDATE.
  Flapping points to an unstable condition or a threshold to review, not a
  false alert.
- **BR-V5 adopted.** Without the KB, no FP label goes on a symptom within
  10 min (configurable, echoed) of a CRITICAL or CALL episode in the same
  country.
  - The label is withheld, with the reason "within 10 min of <episode>; no
    KB to rule out a link".
  - Nothing is linked, and no grouping or situation changes.
- **BR-V6 adopted.** While the FLAPPING capability is `limited`, no FP labels
  are given, and `FALSE_POSITIVE_CANDIDATE` shows `limited` with that reason.
- **B-1 adopted.** A DUPLICATE inside an active CALL situation is still
  listed, so no evidence is lost.
  - It carries `noise_candidate: false` and the label "duplicates of an
    active CALL incident; no notification change".
  - It is excluded from savings, as SELF_RECOVERED is.
  - The summary counts still reconcile with the findings list.
- **R1.20 window boundary.**
  - Both ends of `[as_of − 60 min, as_of]` are inclusive. A cycle is timed
    by its recovery, as in `lifecycle.py:307` (`window_start <= t <= as_of`).
  - Noise uses the engine's `episode.flapping` flag and never recomputes it.
  - A cycle whose recovery falls exactly at `as_of − 60 min` must count. If
    it does not, that is a defect: Nour reproduces it and Adam reviews any
    fix to the core, with `--diff`.

### 7.3 Shared services (one implementation each; reuse, never copy)

| Service | Function | Owner | Rule |
|---|---|---|---|
| Window filter | `cmon.window.apply(alerts, heartbeats, window, as_of)` → filtered inputs plus the window echo | Omar | §3.6; used by every route that takes a window |
| Detection reuse | Noise reads `report_to_dict` and `progressive_view`. It does not regroup. | Omar | Groups, episodes and situations come only from `analyse()` |
| Breakdown aggregator | `cmon.breakdown.aggregate(findings, groups, kb)` → counts by country, application, component, source, severity, category | Tala | Unmapped values go into `UNMAPPED`, never dropped. Each dimension sums to the total. |
| Savings estimator | `cmon.savings.estimate(counts, assumptions)` | Tala | §7.4 |
| CSV export | `cmon.export.csv(findings)` | Tala | §7.4 |
| KB lookups | `kb.kb_view(reference, enrichment=…)`, `kb.build_enrichment` (assets, locations, Defined Alerts) | Dev-2 | The single way both modules read knowledge. Nothing re-parses KB files. |
| Gap detection | `cmon.alert_gaps.assess(defined_alerts, report, kb, window, telemetry=None)` | Dev-2 | Defined Alerts matching follows the MI ladder (ML-1 to ML-0), with confidence per step. `telemetry` (amended 2026-12-24, matches Dev-2's `_telemetry`): `{source, version, interval_seconds, readings: [{resource_id, metric, timestamp (UTC), value}], reporting: [{source, resource_id, timestamp, interval_minutes}]}`, or a bare `readings` list. The engine keeps only in-window readings. A missing `interval_seconds` or `version` goes into `missing_information`. The old `{target_id: […]}` shape is withdrawn. With `None`, `CONFIRMED_GAP` is never given for `RULE_SILENT` or for a behaviour-based `THRESHOLD_SUSPECT` (rate, firing pattern). A definition-only `THRESHOLD_SUSPECT` needs no telemetry and may be `CONFIRMED_GAP` HIGH (ws2 spec §2 ruling (a)). Definition-only means the threshold or operator cannot be reached against the metric's documented range, for example > 150 on a 0–100 % metric. For the others, the finding lists "telemetry for <target>/<metric>" in `missing_information`. Field names are as in §7.1: `potential_impact`, `missing_information`. |

### 7.4 Savings and export rules

**Savings:**
- The estimate is an **arithmetic estimate**, labelled DERIVED with method
  RULE-BASED. It is never shown as measured.
- **Every assumption is explicit and appears in the output:**
  `{"minutes_per_alert_review": n, "cost_per_hour": n, "currency": "…", "source": "assumption|D10 baseline"}`.
- The defaults are placeholders, labelled "assumption — replace with the
  D10 baseline".
- Result: `{"alerts_avoided_review": n, "minutes_saved": n, "cost_saved": n, "assumptions": {…}, "tag": "synthetic test result"}`.
- Synthetic and operational figures are never mixed (ADR-009).

**CSV:**
- RFC 4180, UTF-8, with a fixed column order taken from the finding schema.
- Lists are joined with `;`.
- **Formula-injection guard:** a cell starting with `=`, `+`, `-`, `@`, a tab
  or a carriage return is prefixed with `'`.
- Country-scoped, with the window in the first comment row.

### 7.5 Tests (Nour)

- The schema validates every finding.
- Summary counts equal the findings, and breakdowns sum to the totals.
- 0 CRITICAL in `FALSE_POSITIVE_CANDIDATE`.
- Window boundaries follow S2-1 to S2-12.
- Shuffled input gives identical output.
- Output with no KB and with full KB.
- Frozen hashes unchanged.
- The CSV injection guard works.
- Savings assumptions are echoed.
- There are no write routes.

*Adam (Lead AI Architect). If it isn't in an ADR, it wasn't decided.*
