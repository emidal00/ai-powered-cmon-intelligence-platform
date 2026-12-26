# ai-powered-cmon-intelligence-platform

AI-powered CMON intelligence platform prototype. CMON is a centralized
technology monitoring platform that brings together operational alerts from
applications, databases, middleware, networks, servers, and storage across
multiple countries.

**First goal:** reduce repeated alerts while preserving the evidence an operator
needs to investigate.

This repository currently delivers:
- the **ingestion and grouping core**: a typed alert model, a duplicate-grouping
  engine with strict country separation, a seeded synthetic data generator, a
  runnable demo, and tests;
- a **rule-based operator briefing** that recommends, for each group, whether
  ABNET should call an administrator. It needs no LLM and makes no network
  calls;
- an **analyst workflow and local web app**: open an incident from related
  alert groups, review every original alert, submit a recommendation, and have
  a second person approve or return it. Standard library only.

The README originally planned a FastAPI backend and a Streamlit dashboard. The
web app here uses Python's built-in `http.server` instead, so it needs no extra
packages in a restricted environment.

All data in this repository is **synthetic**.

## Install

Requires Python 3.11+. The core uses only the standard library.

```bash
pip install -e ".[test]"
pip install -e ".[kb]"     # optional: pypdf, for Knowledge Base PDF reading (Owner-approved)
```

## Run the demo

```bash
python -m cmon.demo
```

The demo feeds five alerts into the grouping engine:

| Alert | Country | Resource | Source | Title |
|---|---|---|---|---|
| JO-1001 | JO | jo-amm-db01 | infra-monitor | Database connection pool exhausted |
| JO-1002 | JO | jo-amm-db01 | apm-agent | DB connection pool exhausted on jo-amm-db01 |
| JO-1003 | JO | jo-amm-db01 | log-analytics | High: database connection pool full |
| IQ-2001 | IQ | jo-amm-db01 | infra-monitor | Database connection pool exhausted |
| JO-1004 | JO | jo-amm-db02 | infra-monitor | Database connection pool exhausted |

IQ-2001 deliberately repeats the text *and* the resource ID of the Jordan
alerts, to show that country alone keeps it apart.

Expected and actual output: three groups with counts 3, 1 and 1, accounting for
all five IDs, followed by the operator briefing (shown in
[Operator briefing](#operator-briefing)).

```
CMON demo: 5 alerts -> 3 groups

grp-9f42c5782c3cc2d0  country=JO  resource=jo-amm-db01  category=database  count=3
  lead:     JO-1002 [CRITICAL] DB connection pool exhausted on jo-amm-db01
  window:   2026-01-15 08:00:00 -> 08:03:00 UTC
  sources:  apm-agent, infra-monitor, log-analytics
  alerts:   JO-1001, JO-1002, JO-1003

grp-0cc4895e9eca0880  country=IQ  resource=jo-amm-db01  category=database  count=1
  lead:     IQ-2001 [MAJOR] Database connection pool exhausted
  window:   2026-01-15 08:00:30 -> 08:00:30 UTC
  sources:  infra-monitor
  alerts:   IQ-2001

grp-4bbe7337f2841973  country=JO  resource=jo-amm-db02  category=database  count=1
  lead:     JO-1004 [MAJOR] Database connection pool exhausted
  window:   2026-01-15 08:01:00 -> 08:01:00 UTC
  sources:  infra-monitor
  alerts:   JO-1004

Counts: [3, 1, 1]
All alert IDs accounted for (5/5): IQ-2001, JO-1001, JO-1002, JO-1003, JO-1004
```

## Generate synthetic alerts

```bash
python -m cmon.synthetic --incidents 10 --seed 7 > alerts.json
python -m cmon.synthetic --incidents 10 --seed 7 --related-ratio 0.3   # add overlapping incidents
python -m cmon.synthetic --planted-days 14 --seed 7   # recurrence keys planted at known rates (PI-2 checks)
python -m cmon.synthetic --noise-cases 2 --seed 7   # one case per noise kind, with ground truth (noise baseline)
```

`generate_noise_dataset(cases_per_kind, seed, countries, kinds)` plants cases of four
noise kinds, each on its own resources and in its own 3-hour slot:

- duplicate: reworded alerts from several sources, then an OK alert;
- flapping: 3 to 5 problem and recovery cycles, 5 minutes apart;
- repetitive: 2 to 4 repeats 40 to 60 minutes apart, beyond the 30-minute episode gap;
- cascade: storage, then database, then application.

The ground truth comes back as `cases` (problem groups and episode count per case).
`catalogue_document(country, topology=...)` builds a matching synthetic catalogue, with
or without the cascade edges, so the same alerts can be analysed at each knowledge
level. The existing generators' output is unchanged: a test pins its digest.

`generate_planted_history(days, seed, keys)` plants each key's episodes as a seeded
Poisson process (default rates 0.1, 0.25, 0.5, 1 and 2 episodes a day). Each episode
is one to three PROBLEM alerts and one OK alert. The true episode starts come back
with the alerts, and `recurs_within(key, at, horizon)` gives the observed outcome.

Each incident is one condition on one resource in one country. The generator
emits one to four reworded alerts per incident, from different monitoring
sources and within five minutes. It covers JO, IQ, AE and SA and all six
categories, and shuffles the arrival order. Duplicates of one condition mostly
share a severity. With `--related-ratio`, some incidents also hit a second
resource in the same country at the same time. The same seed always gives the same
output. From Python, `generate_dataset()` also returns the ground-truth
grouping, which the tests use.

## Use the library

```python
from datetime import timedelta
from cmon import GroupingConfig, group_alerts, load_alerts_json

alerts = load_alerts_json("alerts.json")
groups = group_alerts(alerts, GroupingConfig(window=timedelta(minutes=5)))
for g in groups:
    print(g.country, g.resource_id, g.count, g.lead_alert.title, g.alert_ids)
```

## Alert model

| Field | Type | Notes |
|---|---|---|
| `alert_id` | str | Required, unique within one grouping run |
| `timestamp` | datetime | Must be timezone-aware; stored in UTC |
| `country` | str | ISO-3166 alpha-2, normalised to upper case |
| `resource_id` | str | Affected host, database instance, or service |
| `source` | str | Monitoring source that raised the alert |
| `category` | enum | application, database, middleware, network, server, storage |
| `severity` | enum | info < warning < minor < major < critical |
| `title` | str | Required |
| `description` | str | Optional |
| `location` | str | Optional |

## Grouping rules

1. **Grouping key.** Alerts can share a group only when `country`,
   `resource_id` and `category` are all identical. Alerts from different
   countries are never even compared, so a group can never span countries.
2. **Same condition.** Within a key, an alert joins a group when its title
   describes the same condition as the group's first alert, whichever source
   reported it. Titles are lower-cased, numbers and the resource ID are
   removed, synonyms are unified (`db` → `database`, `utilization` → `usage`,
   `full` → `exhausted`), and severity or threshold words (`high`, `critical`,
   `exceeded`) are dropped. The remaining word sets are compared with Jaccard
   similarity. The default threshold is **0.6**, set by
   `GroupingConfig(similarity_threshold=...)`. Two safeguards keep unrelated
   alerts apart:
   - The resource ID is removed only where it appears as a whole word, so a
     short ID such as `web` does not turn `Webhook` into `hook`.
   - A vague title with no meaningful words left (for example
     `CRITICAL ALERT 95%`) matches only a title that is identical apart from
     letter case, punctuation, spacing and the resource ID. Two different vague
     titles on the same resource stay in separate groups.
3. **Window anchored on the first alert.** An alert joins a group only if it
   arrives within the window measured from the group's first alert
   (inclusive). The default window is **5 minutes**, set by
   `GroupingConfig(window=...)`. Later repeats open a new group, so a steady
   stream of alerts cannot extend one group indefinitely.
4. **No lost evidence.** Every input alert ends up in exactly one group. The
   group keeps the full original alerts and their IDs. Input with a repeated
   `alert_id` is rejected.
5. **Deterministic.** Alerts are processed in `(timestamp, alert_id)` order,
   so arrival order does not matter:
   - The **group ID** is a SHA-256 hash of the grouping key and the sorted
     member IDs.
   - The **lead alert** is the most severe member, then the earliest, then the
     lowest ID.

   Each group also reports `count`, `first_seen`, `last_seen`, `max_severity`
   and `sources`.

**Known limits.** Title matching relies on a small vocabulary of synonyms and
noise words. Wording outside that vocabulary may stay ungrouped (safe: no
evidence is merged away), and an unusual phrasing could rarely merge two
conditions that share most of their words. Grouping runs on a batch of alerts,
not as a live stream.

### Recovery alerts, episodes and recovery evidence (next phase, `cmon.classify`, `cmon.lifecycle`)

- **Classification.** A source `state` field decides (OK, RESOLVED, CLEARED,
  RECOVERED give RECOVERY; PROBLEM gives PROBLEM). Without one, a recovery
  prefix ("Recovered:") or phrase ("back to normal") gives RECOVERY, unless the
  title also has a negation ("not back to normal"), the severity is above INFO,
  or a token recovery phrase comes with a problem phrase: those are
  UNCLASSIFIED, decided as problems and flagged. Everything else is PROBLEM.
  With no reference data, every existing alert is a problem, so PR #1 groups,
  IDs and the demo are unchanged.
- **Recovery groups.** A recovery is never counted, never raises a severity
  and never changes a recommendation. It goes into a recovery group linked to
  the problem group with the same country, resource, category and condition
  (at most 24 h after its last problem), or into an unlinked recovery group.
- **Episodes at `as_of`.** Problem groups of one condition chain into an
  episode (30 min gap). A reported recovery is "Recovery reported, not yet
  confirmed" until, at the country's `as_of`, the quiet period (15 min) is over,
  every problem source is still reporting (silence never counts; the recovery
  alert itself is not a sign of life), every problem source has cleared, no
  check is unhealthy, and a second source confirms when the policy says so.
  Then it is "Recovery confirmed by evidence", with the alerts and heartbeats
  that showed it. Each failed check is an UNKNOWN blocker naming the source and
  its last report. Three completed problem-recovery cycles within 60 minutes
  make the episode "flapping".

## Operator briefing

`build_briefing(groups)` gives one recommendation per group, and
`render_text(briefing)` prints it for the operator. Everything is
standard-library code: no LLM and no network calls.

**Decision rule** (per group; the first match wins; thresholds are set in
`BriefingConfig`):

| Rule | Condition | Recommendation |
|---|---|---|
| 1 | Max severity ≥ CRITICAL (`call_min_severity`) | CALL ADMINISTRATOR |
| 2 | At least 2 different monitoring sources (`corroboration_min_sources`) **each** reported MAJOR or higher (`corroborated_min_severity`) | CALL ADMINISTRATOR |
| 3 | Max severity ≥ WARNING (`monitor_min_severity`) | MONITOR |
| 4 | Anything else | NO ACTION |

- **Alert count is not used.** One noisy source repeating an alert does not
  escalate; independent sources do. A source that reported only a lower
  severity does not count towards corroboration.
- **Customer impact is always UNKNOWN.** Alerts carry no customer, service or
  business-impact data, and impact is never guessed from severity.
- **Observations** are notes for the operator. A group is flagged when another
  group in the **same country and category**, on a different resource, has the
  same condition within 5 minutes (`concurrency_window`). Observations never
  change a recommendation and never link countries.
- **Country-prefix check (off by default).**
  `BriefingConfig(check_resource_country_prefix=True)` notes resource IDs that
  do not start with `<country>-`. It is off until that naming convention is
  confirmed for CMON.
- **Deterministic.** Items are ordered by recommendation, then first-seen time,
  then group ID, so the same alerts always give the same briefing.

**Not covered yet:** who owns a resource or who is on call, maintenance
windows, service or customer mapping, and alert state across batches. The
briefing can't say who to call or whether an outage was planned.

Demo briefing (actual output):

```
CMON OPERATOR BRIEFING
Input: 5 alerts -> 3 groups   (5 of 5 alert IDs accounted for)
Times in UTC. Recommendations are rule-based; customer impact is not in the data.

[1] CALL ADMINISTRATOR  -  grp-9f42c5782c3cc2d0
    Country:    JO
    Resource:   jo-amm-db01   Category: database
    Condition:  DB connection pool exhausted on jo-amm-db01  (lead JO-1002)
    Severity:   CRITICAL  (members: JO-1001 MAJOR, JO-1002 CRITICAL, JO-1003 MAJOR)
    Window:     2026-01-15 08:00:00 -> 08:03:00 (3 min)
    Count:      3
    Sources:    apm-agent, infra-monitor, log-analytics  (3 independent)
    Alert IDs:  JO-1001, JO-1002, JO-1003
    Reason:     Rule 1 - max severity CRITICAL >= CRITICAL threshold.
    Customer impact: UNKNOWN - no customer, service or business-impact data in alerts.
    Observation: Same condition on another JO database resource, jo-amm-db02
                 (grp-4bbe7337f2841973), at 08:01:00, within 5 min of this group. Not
                 established whether related.

[2] MONITOR  -  grp-0cc4895e9eca0880
    Country:    IQ
    Resource:   jo-amm-db01   Category: database
    Condition:  Database connection pool exhausted  (lead IQ-2001)
    Severity:   MAJOR
    Window:     2026-01-15 08:00:30 -> 08:00:30 (single alert)
    Count:      1
    Sources:    infra-monitor  (1 source)
    Alert IDs:  IQ-2001
    Reason:     Rule 3 - max severity MAJOR, MAJOR or higher reported by 1 source only (2+ needed to escalate at MAJOR).
    Customer impact: UNKNOWN - no customer, service or business-impact data in alerts.

[3] MONITOR  -  grp-4bbe7337f2841973
    Country:    JO
    Resource:   jo-amm-db02   Category: database
    Condition:  Database connection pool exhausted  (lead JO-1004)
    Severity:   MAJOR
    Window:     2026-01-15 08:01:00 -> 08:01:00 (single alert)
    Count:      1
    Sources:    infra-monitor  (1 source)
    Alert IDs:  JO-1004
    Reason:     Rule 3 - max severity MAJOR, MAJOR or higher reported by 1 source only (2+ needed to escalate at MAJOR).
    Customer impact: UNKNOWN - no customer, service or business-impact data in alerts.
    Observation: Same condition on another JO database resource, jo-amm-db01
                 (grp-9f42c5782c3cc2d0), 08:00:00-08:03:00, within 5 min of this group.
                 Not established whether related.

Summary: 1 call administrator, 2 monitor, 0 no action. Customer impact UNKNOWN for all groups.
```

## Next phase (proposed, awaiting sponsor approval)

The design for the CMON intelligence layer (architecture, ADRs, risk-based analyst flow,
requirements, QA scenarios, backlog, production readiness and open decisions) is in
[docs/next-phase/](docs/next-phase/README.md). Implemented so far: the
append-only decision ledger (backlog B-01, see "Decision history" below);
evidence labels and the alert, state and heartbeat model; event
classification, recovery groups and episodes with recovery evidence (above);
review tiers and their enforcement in the workflow and the preview
(`cmon.review`, `cmon.workflow`); and the per-country measurement instrument
(`cmon.metrics`, every figure tagged "synthetic test result"; no saving is
reported without a D10 baseline). The catalogue, dictionaries, correlation,
situation reports and the mobile-banking scenario are built in parallel
(`cmon.reference`, `cmon.correlation`, `cmon.intelligence`,
`cmon.mobile_scenario`).

## Intelligence layer and the mobile banking demonstration (Dev-2 package)

Rule-based, no model and no network. All data is synthetic (countries `XA` and `XB` are
ISO user-assigned codes).

| Module | What it does |
|---|---|
| `cmon/vocabulary.py`, `cmon/similarity.py` | `Vocabulary`, `BASE_VOCABULARY` (BASE v1), state-stripped tokens, canonical conditions |
| `cmon/reference.py` | Loads and validates the catalogue, dictionaries, source registry and policies per country (`reference_data/`); policy resolution; effective criticality; versions with SHA-256 |
| `cmon/correlation.py` | Situations (links L1-L3), probable-cause candidates (F1-F7), roles, confidence, sensitivity line, evidence C1-C12 |
| `cmon/intelligence.py` | `analyse()` gives one `CountryReport` per country, with the nine headings, labelled lines, customer impact by threshold, missing information M1-M11, tier input |
| `cmon/recovery_checks.py` | SD-3: the K0-K6 checklist for a recovered CRITICAL and Rule 1R (MONITOR only when every check passes; any FAIL or UNKNOWN keeps CALL) |
| `cmon/mobile_scenario.py` | `load_bundle(snapshot, variant)`: alerts, heartbeats, reference data, per-country `as_of` and optional `coverage_start` |
| `cmon/mobile_demo.py` | The demonstration CLI |

```bash
python -m cmon.mobile_demo --snapshot T1 --country XA            # text report, one country
python -m cmon.mobile_demo --snapshot T2 --country XB --json     # JSON
python -m cmon.mobile_demo --snapshot T1 --country XA --variant V-NET
```

The report starts with a header (as_of, configuration, reference versions and hashes,
environment `synthetic`, ignored heartbeats, totals tagged "synthetic test result").
Each situation then has these nine headings, in order: What happened; Related events;
Affected applications; Probable root cause candidates (INFERRED, not a verified cause);
Supporting and conflicting evidence; Recommendation; Why this recommendation; Missing
information; Recovery. Every line starts with one label: `[OBSERVED]`, `[DERIVED]`,
`[INFERRED]` or `[UNKNOWN]`.

**Recovered CRITICAL (SD-3).** When a CRITICAL problem episode in a situation has a
recovery, "Why this recommendation" shows seven DERIVED check lines (K0 confirmed
recovery, K1 criticality, K2 duration against `transient_max`, K3 recurrence over
`recurrence_window`, K4 customer impact, K5 residual risk, K6 the `mandatory_call`
policy flag). The situation becomes MONITOR under Rule 1R only when all seven pass and
no group meets Rule 2; otherwise one "CALL retained: K<n> ..." line per check that did
not pass. Every missing input is UNKNOWN, so CALL is kept. Pass `coverage_start` to
`analyse()` when the supplied data starts earlier than its first alert or heartbeat.
`IntelligenceConfig(ownership_max_age, transient_max, recurrence_window)` sets the
defaults (180 days, 10 min, 24 h). Variant `V-SD3` (evaluate at T2) shows a Rule 1R
situation.

**Contacts (SD-5).** For a CALL, each ranked candidate gets a DERIVED owner line with its
ownership status (VERIFIED, NOT VERIFIED with a reason, or UNKNOWN), then an INFERRED
contact line that ends "CMON sends nothing." Variant `V-OWNER` adds verification
records to a catalogue copy.

**Dependency graph and evaluation (W8f).** Each situation in `report_to_dict` (and the
Situations view payload) has `dependency_graph`: component and application nodes
(status, criticality, country, candidate role), catalogue dependency edges plus
`part_of` membership edges, `on_leading_path` on the edges from the explained
components to the leading candidate, and the affected applications. A development
harness, `PYTHONPATH=src python tests/eval/harness.py`, scores the leading candidate
against the injected fault declared in `tests/eval/ground_truth.json` and checks
rank and grouping stability under shuffles (synthetic test result; not the QA oracle).
It also prints precision@1 and precision@3, pairwise link precision and recall
against the true situations declared in the same file, and the unmapped-alert rate.
It ends with the roadmap gate against `tests/eval/baseline.json` (precision@1 must not
fall and link precision must not drop) and exits 1 if the gate fails. Current result:
precision@1 1.00, precision@3 1.00, link precision 0.78, link recall 0.97,
unmapped-alert rate 0.05. The false links are the coincident switch warnings, which
CMON places in the main situation.

**Forecast block (W5g, 9.10.4).** Each situation in `report_to_dict` has
`forecast.recurrence_watch` (PI-1, DERIVED `RWATCH`). For each recurrence key it gives
the latest T8 window, its count against the approved threshold, and a status:
`below`, `next_exceeds`, `exceeded` or `window_closed`.
It also has `forecast.recurrence_outlook` (PI-2, method `P1-poisson v1`):

- The probability is p = 1 − exp(−episodes / coverage hours × 24 h).
- The base rate and the `naive_recent` baseline are given alongside. `naive_recent`
  is true when two or more episodes started in the last 7 days.
- Each statement is code `FCAST` and begins "Forecast, not observed:". It is
  INFERRED, or UNKNOWN when the status is `insufficient_history`.
- The status is `insufficient_history` with less than `forecast_min_history`
  (7 days) of data or fewer than `forecast_min_events` (3) episodes. This is the
  case for every mobile banking snapshot.

Under SDN-11 the outlook is computed but hidden. It is not in the Situations view,
the text report or the ledger snapshot until Lara's accuracy gate passes, and it
never goes on the executive view. It changes no recommendation, tier or trigger.

`PYTHONPATH=src python tests/eval/forecast_check.py` scores the outlook on planted
history (20 seeds, 28 days, every 12 h after day 8). This is a synthetic test result,
not the gate. Current result: Brier score 0.194 for the outlook against 0.413 for
`naive_recent`, and calibration within 0.03 in every bin.

The expected values for the demonstration are kept in the QA-only oracle, not here.
The code holds no scenario names. The tests prove that the conclusions come from the
data: they rename, shuffle, re-identify, time-shift and country-swap the inputs, and
check that the variants that change the facts change the leading candidate.

Until Dev-1's `classify`, `lifecycle`, `review` and the extended `grouping`/`briefing`
are on the branch, run the demonstration with the test-only stand-ins:
`PYTHONPATH=src python tests/standin_demo.py --snapshot T1 --country XA`.

The read-only **Situations** view in `web/index.html` (between the `SITUATIONS` markers)
renders `intelligence.situations_view(report)` from the page's boot data. It holds no
decision logic.

## Knowledge Base intake and view (Sprint 1, Dev-2)

- `src/cmon/intake.py`: a mapping (`cmon.mapping/1`, one JSON, or Abd's three template CSVs) is applied to a CSV
  or JSON source; `dry_run()` returns a `cmon.intake-report/1` draft report (rows read = loaded + refused, refused
  rows with reasons, unlisted values, absent fields, MISSING edges). It writes nothing and never guesses.
  `draft_catalogue()` builds a DRAFT `cmon.catalogue/1`, which loads only with `allow_draft=True`.
- `src/cmon/kb/__init__.py` (was `kb.py`; same module, now a package): `kb_view(reference, proposals)` returns `cmon.kb/1` (applications, components, edges
  DOCUMENTED / INFERRED / MISSING with provenance, gaps). INFERRED edges come only from an optional
  `proposals.json` that no loader or rule reads.
- Samples (synthetic, documentation IPs only): `src/cmon/fixtures/intake/XA/`, `src/cmon/fixtures/kb/XA/`.
- More sources: Defined Alerts, Infrastructure Assets (version and EOL fields are P4: ignored unless
  `phase="P4"`, MR-8) and Location Mapping. `kb.build_enrichment()` / `kb.sample_enrichment(country, as_of)` (inventory at P1, so lifecycle is UNKNOWN;
  `lifecycle_preview=True` only for an explicit P4 preview) feed
  `kb_view(..., enrichment=...)`, which then adds asset, lifecycle, location and defined-alert fields per component
  (each with draft provenance) and gaps such as `COMPONENT_NO_ASSET`, `LIFECYCLE_EOL_PASSED`, `LIFECYCLE_EOL_NEAR`,
  `ALERTING_RESOURCE_NO_DEFINED_ALERT` and `DEFINED_ALERT_ORPHAN`. Without `enrichment` the view is unchanged.

```bash
python -m cmon.intake src/cmon/fixtures/intake/XA/mappings/MAP-XA-ARCH-1.json \
    src/cmon/fixtures/intake/XA/sources/MB_Architecture.Interactions.csv
```

Expected: a JSON report with `rows_read` 7, `rows_loaded` 5, two refused rows, and the MISSING edge
"unmapped interaction type 'SAML redirect' (document v3.2 §4.3)".

## Knowledge Base document ingestion (`cmon.kb.ingest`, next phase)

Uploaded documents are untrusted data. They are read into a neutral `cmon.kb.extract/1` structure
(kb-contract §1, §7) and never executed or evaluated. Nothing is stored here; the KB store keeps documents
and blocks.

| Format | Reader | Notes |
|---|---|---|
| .xlsx, .xlsm | stdlib `zipfile` + `xml.etree` | Every sheet; shared and inline strings; dates (1900 and 1904 systems); formulas use the cached value and are flagged; merged ranges repeat the top-left value (`merged_from`); hidden sheets, macros (`macro_present`, never run) and external links are flagged; images go to OCR |
| .csv, .tsv | stdlib `csv` | Encoding from the BOM, then UTF-8, then Windows-1252; Latin-1 as a flagged last resort. Delimiter sniffed (`,` `;` tab `\|`). Values that look like formulas are kept as text and flagged |
| .docx, .docm | stdlib `zipfile` + `xml.etree` | Title, headings as section paths, paragraphs, tables (gridSpan and vMerge), tracked changes (inserted text read, deleted not), embedded images to OCR; charts, objects, comments, headers and footers flagged as not read |
| .txt, .md, .json | stdlib | Markdown headings as sections and pipe tables as tables; a JSON list of objects is a table |
| .pdf | pypdf (optional extra `kb`) | Text per page (layout mode). Column-aligned lines become a table: `LOW`, `INFERRED`, flagged `LAYOUT_NOT_PRESERVED`. Image-only pages are flagged `scanned_page` and go to OCR. Encrypted PDFs are rejected and never decrypted. Without pypdf: `UNSUPPORTED_FORMAT`, "pypdf not installed" |
| .png, .jpg | local Tesseract binary | `method: OCR`, `INFERRED`, `LOW` and review-needed. Box labels only; connections are never read (`DIAGRAM_EDGES_NOT_READ`). If Tesseract is missing: `IMAGE_NOT_READ`, "image not read (OCR unavailable)" |

- **Blocks:** `{block_id, document_id, kind: table|text|image|unsupported, locator, content, method,
  confidence}`. Every cell has `{sheet|page|section, table, row, col}` and an `A1` ref; every paragraph has
  `{page|section, paragraph}`. `document_id` is `D-` plus the first 16 hex characters of the sha256.
- **Reconciliation:** each document, sheet, page, table, section, paragraph, image and row is counted as read,
  then as accepted, rejected, skipped or unresolved (`read = accepted + rejected + skipped + unresolved`). Each
  item not accepted is listed with its locator, reason code and reason.
- **Safety:** 20 MB per file, 100 MB and 50 files per batch; ZIP limits of 2,000 entries, 200 MB in total and a
  ratio of 100:1, enforced while reading. Member paths cannot leave the container. XML with any DOCTYPE or
  ENTITY is refused (UTF-16 parts included). Images over 40 Mpixel are refused before OCR. The extension,
  declared MIME type and magic bytes must agree. Logs carry only document ids, formats, counts and reason
  codes.
- **OCR:** Tesseract runs as a subprocess with a fixed argument list, the image on stdin, a 30 s timeout, one
  thread, a minimal environment and a private temporary directory that is removed afterwards. At most 20
  images per PDF page and 200 per file are read.
- **OCR identifiers (QA ruling):** OCR misreads identifiers (`api01` as `api0l`). Every OCR label is an
  INFERRED, review-needed candidate with `may_create_entity`, `may_merge` and `may_raise_question` set to false.
  Identifier-like tokens are listed and flagged `OCR_IDENTIFIER_REVIEW`.
- **Change detection:** with `registry=UploadRegistry()`, a byte-identical re-upload returns `status:
  "ALREADY_UPLOADED"` with the existing `document_id` and is not extracted again. The registry also reports
  same-name-but-changed files (`supersedes`). `ExtractionCache` serves the same bytes without re-parsing.
- **Mapping suggestion:** `suggestion` gives a document class (application dictionary, inventory, dependency
  list, monitoring dictionary, location/organisation, architecture, mixed, unknown). Per column it gives the
  field, a confidence, and the basis: the header synonym and the value pattern (IPv4, hostname, port, country
  code, PROD/DR...). Values alone never give HIGH or decide the class. Versions, EOL and personal contact
  columns are `not_extracted` (P-6). `header_signature` lets a confirmed mapping be reused. `rows_as_dicts()`
  turns a table block into the `intake.read_rows` shape.
  - Shared-CI and placement columns are suggested too: `owning_country` ("Owning Country", "Owner Country"),
    `shared_by` ("Shared By", "Used By", "Consumers", with country-list values such as `XA;XB`),
    `environment` ("Environment (PROD/DR)", "Env"), `site` ("Site/DC", "Data Centre") and `ha_role`
    ("HA Role", "Active/Standby", or "Role" when its values read active/standby). Headers are matched as
    written, with "/" as a word break, and without a bracketed qualifier; `header_signature` is unchanged.
    `owning_country` and `shared_by` never sway the document class.
  - Text blocks are classified with the KB text rules (`cmon.kb.model.sentences`), so there is one set of rules.
  - Mapping proposals (`cmon.kb.model.pipeline.propose_mapping`): a column rated HIGH or MEDIUM is never `skip`
    without a reason. It is mapped, kept as `attr:<field>` (listed for review), or used inside another field.
    Components of an application are `part_of` it; `business_service_id` gives `supports`. A monitoring-IDs
    table (Tool, monitored name, maps-to) proposes `monitored_as:<tool>` when the Tool column has one value.
    A type or role column is a `subtype` only when every value is a CI type in the store vocabulary,
    otherwise `attr:ci_type`. A table whose type column holds several entity types gets `split_by_type`,
    one mapping per type. Ownership stays the `owner_team` attribute, which the store reads.

```bash
printf 'Source,Target,Port\nweb-01,db-01,1521/tcp\napi-01,mq-01,5672/tcp\n' > /tmp/flows.csv
python -m cmon.kb.ingest /tmp/flows.csv
```

Expected (abridged): `"status": "EXTRACTED"`, `"rows": 2`, `"document_class": "dependency_list"`, and the
columns `"Source": "source (HIGH)"`, `"Target": "target (HIGH)"`, `"Port": "port (HIGH)"`. `--full` prints
every block; `--no-ocr` skips OCR.

## Knowledge Base consolidation (SD-14, `cmon.kb.consolidate`)

The Knowledge Base is the single source of application, infrastructure and architecture knowledge. The legacy
`reference_data` files stay in place until migration is independently verified, and they never override
active KB knowledge.

- **Legacy import.** `python -m cmon.kb.consolidate --store kb.sqlite --country XA --actor "Ada Admin"` brings
  `catalogue.json`, `dictionaries/*.json`, `aliases.json` and the monitoring-tool names of `sources.json`
  into the store through the normal upload path, followed by the automatic run.
  - Facts are DOCUMENTED. Their provenance gives the file and the JSON path, for example
    `XA/catalogue.json $.components[3]`.
  - Repeating the import adds nothing.
  - Policies, review profiles and reporting intervals are not read: they stay file-based under sponsor
    decision 7.
  - The same JSON files can be uploaded on the KB screen. They are classified as `legacy_catalogue`,
    `legacy_dictionary` and so on, and need no mapping.
- **Precedence.** `load_country_reference` (and the web app's analysis of uploaded alerts) uses the country's
  active KB first. Legacy entries fill only fields the KB does not hold. With no KB configured
  (`cmon.kb.configure(None)`, the default) or no active version, the output is unchanged.
- **Acceptance scenario.** `python -m cmon.kb.acceptance` uploads an unseen application (CSV), its components
  (XLSX) and its dependencies (CSV) from `src/cmon/kb/samples/consolidation/`. It then analyses an alert, applies
  an update and rolls it back. Expected output:

```
1 before: no Knowledge Base
  ph-db-01: []
2 upload: automatic run
  documents: ['uploaded', 'uploaded', 'uploaded']
  activated: True
  version: KB-XA-v1
  held: 0
  facts: 31
3 analysis uses the new knowledge
  ph-db-01: ['APP-XA-PAYHUB']
  legacy applications kept: ['APP-XA-BKP', 'APP-XA-MB', 'APP-XA-RPT']
  legacy files unchanged: True
4 update: new version
  activated: True
  version: KB-XA-v2
  ph-mq-01: ['APP-XA-PAYHUB']
5 rollback
  active: KB-XA-v1
  ph-mq-01: []
  ph-db-01: ['APP-XA-PAYHUB']
  legacy files unchanged: True
```

## Analyst web app

```bash
python -m cmon.web                       # http://127.0.0.1:8765/ with the synthetic shift (16 alerts)
python -m cmon.web --dataset synthetic --incidents 60 --seed 7
python -m cmon.web --host 0.0.0.0        # reachable from a phone on the same trusted network
python -m cmon.web --country JO --export preview.html  # self-contained preview of one country, no server needed
python -m cmon.web --country JO          # one country only: /api/state then needs ?country=JO
python -m cmon.web --dataset mobile --snapshot T2 --country XA   # mobile-banking scenario (one country)
python -m cmon.web --alerts xa.jsonl --country XA                # your synthetic alert file, uploaded mode (whole file)
python -m cmon.buffer store/ xa.jsonl && python -m cmon.web --store store/ --country XA   # operational mode (O5)
```

**Operational buffer (O5).** `python -m cmon.buffer DIR FILE...` ingests JSON Lines alert files
into a history store: one directory per country, one file per UTC day, plus small indexes. It can be
run again to add more alerts. `--store DIR --country CC` serves that country in operational mode.
Start-up loads only the buffer, which is the last 24 h (`--horizon-hours`, default 24) plus the 24 h
recovery-link horizon and the 60 min flap window, counted back from the latest alert. Start-up time and
memory therefore depend on the buffer, not on how much history is stored. Operational windows (15m to
24h) never read the history. A window that starts before the buffer is historical: it reads only the
day files it needs, in a separate lower-priority process, so it does not slow operational requests.
Answers are the same as from a store holding everything. Totals, the S2-10 "problem outside window"
note and the gap analysis's "which tools alerted on this resource" also cover the history, through the
indexes. Each window echo adds `source` (`buffer`, or `buffer and history`) and `buffer`. Uploaded
mode (`--alerts FILE`, or `--alerts FILE --mode operational` for a file scan) is unchanged. A
raw-alert server also serves `/api/noise.csv` with the same filters as the portal (L-2).

**Country scope.** `--country` limits a server or an export to one country;
`--dataset mobile` always needs it. A scoped server answers `/api/state` only
with `?country=` (400 without). Another country's state, group, situation or
record ID gets the same response as an unknown ID. A single-country server
does not hold the other country's chain, so the attempt is logged as
`access_denied` in its own chain under the pseudo-record `out-of-scope`, with
the target country code and the requested ID only as a 16-hex truncated
SHA-256 of (country, ID) (A-4). Read them with
`GET /api/ledger/out-of-scope?country=<served country>`. A mobile server also
answers `GET /api/situations?country=<served country>` (R16) with the Situations
view data plus every group as in `/api/state`, alerts included, under the same
rules. Any country-scoped server answers `GET /api/progressive?country=<served country>`
with the progressive analysis view (`cmon.progressive/1`, `src/cmon/progressive.py`): the
knowledge basis (NONE, PARTIAL or FULL), the noise counts, one overview card per situation,
alerts occurring at the same time (always `"linked": false`), PI-1 recurrence and the
"Knowledge missing" list, every item labelled RULE-BASED or STATISTICAL. Raw-alert datasets
(shift, demo, synthetic) are analysed with `analyse()` and no reference data; their groups,
group IDs, lead alerts, recommendations and `/api/state` are unchanged. Preview browser state
is stored per scenario under `cmon:analyst:<dataset>:<country>:<snapshot>:<variant>`.
`--roles FILE` (JSON
`{"name": ["XA"]}`) sets synthetic per-person country scopes; every workflow
action checks them. Every preview export needs `--country` and contains only
that country.

**Without `--country`** (shift, demo or synthetic data) the multi-country view
works as in PR #1, with the banner "Multi-country demonstration view: not
country-segregated (prototype only)" above every view. It is a known gap: it
does not enforce `?country=`, and it is removed in production. Such a server
serves no intelligence data: ledger routes and situation routes return 404 and
write nothing, and a situation-assessment dataset cannot be served without
`--country`. The incident page still shows the decision history from the record
state.

**Review tiers.** Each record has a tier: "Quick review" (A: "Mark group
reviewed (alerts stay visible and recorded)" covers the group), "Key-evidence
review" (B: review the highlighted alerts, then mark the group reviewed) or
"Full review" (C: every alert individually). Tiers come from the situation
assessment; a briefing-only dataset such as the shift is always a full review,
as before. A group review is refused if the group changed since it was shown
("Group changed: N new alerts"). Recommending something weaker than the system
(a downgrade) makes the record a full review; a stronger one needs only a
reason. "Record administrator call" works in every status and never waits for
review or approval; "Mark CMON follow-up complete" (after approval) records an
external reference. Approval is refused, and logged, while alerts that joined
after submission are unreviewed; the record then shows them, and after approval
it shows "N alerts after approval, not covered by this decision".

The app uses only the standard library. It loads no external fonts or scripts
and calls nothing outside the machine. The exported preview is the same: it
makes no requests unless you add `--web-fonts`, which loads the typeface from
Google Fonts. Incidents are kept in memory until the server stops.

**There is no login.** Names are typed in, and the four-eyes rule compares
names only, ignoring case, extra spaces, invisible characters (every Unicode
default-ignorable code point, such as a zero-width space, a variation selector
or a Hangul filler, and the braille blank; a static table, no network) and
compatibility look-alikes (full-width "Ａｎａ" is "Ana", by NFKC normalisation).
ZWNJ and ZWJ stay inside a displayed name, where some scripts need them, but are
ignored in the comparison. **Known limit:** letters from another script that look
the same (Cyrillic "А", Greek "Α", Turkish "İ") are different names to this rule.
Repeated four-eyes refusals on one record are logged at most once a minute and
counted into the next entry. The approver must differ from the analyst who opened
the incident and from every analyst who submitted any version of it. That makes it
a workflow aid, not an access control. Real use needs sign-in, for example
through the bank's single sign-on. Only use `--host 0.0.0.0` on a trusted
network, and only with synthetic data.

**The flow:**
1. **Alert groups.** The shift's groups appear in briefing order with their
   rule-based recommendation. Groups with the same condition on another
   resource are marked.
2. **Open an incident.** From a group, tick other groups *in the same country*
   that belong to the same problem; related groups are suggested and ticked.
   Groups from other countries are never offered, and a group can belong to
   only one incident.
3. **Review the evidence.** Tick each original alert as reviewed. On a Full
   review (tier C) there is no "Mark all reviewed": the service refuses one
   action that marks several alerts (R3.4, R16.7). Tiers A and B offer "Mark
   group reviewed". Submitting is blocked until every alert is covered.
   On a report-backed server (`--dataset mobile`), alerts with equivalent
   evidence form classes (SD-2/SD-7). In every tier, one action covers one
   eligible class: "Mark group reviewed" for a group with one class, or "Mark
   these n alerts reviewed (same evidence)" for each class of a group with
   several (`POST /api/incidents/{id}/review-class`). The ledger entry lists
   every covered alert. CRITICAL alerts, excluded conditions and disabled
   applications are never reviewed as a class; their reasons are shown. These
   refusals, a changed class and "Mark group reviewed" on a group with several
   classes are shown to the user and not logged.
4. **Recommend.** The system recommendation is pre-selected. It is the
   strongest one among the incident's groups. Choosing anything else needs a
   justification. A note for the approver is optional.
5. **Approve or return.** An independent person approves it, or returns it
   with a comment. Independence (R2.9 as decided in SD-9) excludes everyone who
   **initiated** the record (opened it), **prepared** it (any review, group
   review, accepted or rejected correlation, or group removal) or **submitted**
   any version. Returning a record and recording an administrator call never
   disqualify anyone. A name with no visible characters (for example only
   U+3164 or U+2800) is refused and logged at every action, and so is a person
   typing the reserved name `cmon-system`. A returned incident can be edited
   and submitted again.
6. **Incident briefing.** A plain-text briefing, with every alert, the
   reviewed marks, both recommendations, customer impact UNKNOWN, the decision
   and the full decision history, can be copied.

**Decision history (append-only ledger, `cmon.ledger`).** Every action adds one
ledger entry: `system_recommended` (rule ID, rule-set version, evidence alert
IDs; recorded at opening and again whenever it changes), `opened`, `reviewed`,
`tier_assigned` (every record, at opening; a briefing-only dataset records tier
C, "briefing-only dataset; no tier computed"), `review_needed` (one per update,
listing the alerts that joined), `submitted` (recommendation, justification,
note, whether it overrides the system), `returned` and `approved` (comment;
both reference the system recommendation the person saw, recomputed just
before), and `access_denied` (a refused
four-eyes approval, or any attempt to change the ledger). Entries are never
changed or deleted, so a resubmission keeps the first justification, the return
comment, the second justification and the approval. The incident state shown in
the app and the API is computed from these entries. Each country has its own
SHA-256 hash chain, and the incident page and briefing show "Chain verified
(tamper-evident)". `GET /api/incidents/<id>/ledger` returns the entries and the
verification result; `PUT`, `PATCH` and `DELETE` on incident routes, and `POST`
to a ledger route, get 405 and are logged as `access_denied` by
"unauthenticated request" (at most one per incident per minute; repeats are
counted into the next logged entry). Every write route requires
`Content-Type: application/json`; anything else gets 415 and is not logged.
Justifications, notes and comments are limited to 4000 characters and names to
100. In the plain-text briefing every free-text field stays on one line: line
breaks show as "⏎" and control or bidirectional-override characters as
`\uXXXX`, so a note cannot add lines that look like history entries. The
ledger keeps the original text. If a stored entry cannot be read, the app keeps
working: it shows the last readable state, reports the chain verification
failure, and blocks further actions on that incident. While a country's chain
fails verification, every record in that country is **read-only**: review,
group review, submit, approve, return and follow-up are refused with the first
bad sequence number, and the refusal is logged (at most once a minute per
record). Recording an administrator call still works and is marked "recorded on
a broken chain (first bad seq N) in side log side-N". Nothing is appended to a
broken chain: refusals and calls go to that country's side log `side-<first bad
seq>`, which has its own hash chain. Its first entry (`side_log_opened`) records
the first bad sequence number, the last good and stored head hashes and the time
it was detected. A side log is verified before every append; if it fails, it is
left unchanged and the next entry opens `side-<n>-<k>` (k from 2), whose first
entry names the broken log, its first bad sequence number, its SHA-256 and its
last verified sequence number. Calls in a broken side log stay visible, marked
"not verifiable". Restoring a chain is a later procedure.

The chain is **tamper-evident, not tamper-proof**: it shows that a stored entry
was changed and names the first bad sequence number, but anyone who can rewrite
the whole store can recompute every hash. This prototype keeps the ledger in
memory (the preview keeps it in browser storage). Production protection
(insert-only write access, independent copies, externally anchored chain heads
and an independent verification job) is out of scope here; see
[production-readiness.md, section 2](docs/next-phase/production-readiness.md).

The same rules are in `cmon.workflow` (Python) and, for the exported preview,
in the page itself. `tests/e2e/analyst_flow.js` runs the whole flow at iPhone
size against either one. It checks the decision history and chain line, and
writes `<prefix>-briefing.txt`; the server and preview briefings are identical
once timestamps are masked. `tests/e2e/mirror_parity.js` runs the preview's
engine in Node with a fixed clock, and `tests/test_web.py` checks it writes the
same ledger entries and hashes, and the same briefing, as the Python workflow
for review tiers A, B and C, a broken chain, the name rules and the
mobile customer-impact cases:

**Linked follow-up review (SD-4b, SD-8; `cmon.followup`, W7b-1).** An approved
record is never changed or reopened: after approval nothing is added to it except
`follow_up_required`. Whenever a report store is updated, `cmon.followup`
compares each approved record's baseline (the `system_recommended` entry its
`approved` entry references) with the current assessment of the same situations.
The comparator is table-driven (one row per trigger code; W7b-1 builds the
increase rows T1 to T8 and the decrease rows D1, D2, D5, D6 and D7, shown as "Lower
than at approval"). T8 fires when more than `recurrence.count` post-approval
problem alerts of one recurrence key fall in one window (anchored on the first,
inclusive end), once per key per baseline. T7 and D7 use `severity_step` with a
CRITICAL floor; T2 also fires when an OBSERVED field's maximum rises by
`impact_step`. Precondition E holds when an alert ID not in the baseline's
`alert_ids` has arrived, or a time-driven code (T5 regression, D5 recovery
complete) fires. When a T1 reaches CALL, the approved record and its follow-up
show "Administrator call recommended now; no approval is needed to call. CMON
sends nothing."; a D1 or D5 follow-up never changes a recorded call. When reference data changed, the baseline's own
alerts are re-assessed under the current reference data (B', the store's
`reassess` hook) so only new evidence fires; without B' the narrow fallback gate
applies and says so. Thresholds come from each snapshot's `follow_up_thresholds`
(Tala's resolver). When a trigger fires, `cmon-system` opens a **DRAFT**
follow-up with `follow_up_of` and `carried_reviewed_ids`; a carried alert counts
as reviewed only if its earlier review meets the follow-up's tier (tier C needs
an individual or class review). One open follow-up per approved record: later
new reasons are added to it as `follow_up_trigger` entries (deduplicated), and
one written while it waits for approval blocks approval until it is returned and
resubmitted. Once approved, the follow-up is the next baseline (a chain). Nothing
is approved automatically, and recording a call is never blocked. The record
view shows "Follow-up review required: <codes>", the carried reviews, related
groups not pulled in, and element 15, the approval history of the whole chain.
`POST /api/incidents/<id>/remove-groups` (`remove_groups`) removes groups from a
DRAFT or RETURNED record with a mandatory reason, logged as
`correlation_rejected`. The browser preview shows follow-up entries but never
creates them. The demonstration has no approved records, so it has no
follow-ups; approving every T1 record and updating to T2 gives none either.

`tests/e2e/situation_flow.js` opens a decision record from the Situations
view of a mobile server or export and checks the record's customer impact.

```bash
node tests/e2e/analyst_flow.js http://127.0.0.1:8765/ /tmp/cmon   # needs Node + Playwright
python -m cmon.web --country JO --export /tmp/jo.html && node tests/e2e/analyst_flow.js file:///tmp/jo.html /tmp/cmon-exp
python -m cmon.web --dataset mobile --snapshot T1 --country XA --variant V-IMPACT-HI --port 8913 &
node tests/e2e/situation_flow.js http://127.0.0.1:8913/ /tmp/sit OBSERVED
```

## Tests

```bash
pytest -v
```

The 594 tests cover:
- model validation
- regression tests for vague titles and short resource IDs
- exact and near-duplicate merging, including different monitoring sources
- separation by category, resource and condition
- country separation, including a randomised check
- the window boundary (5:00 joins, 5:01 does not) and a repeating stream
- configurable window and threshold
- preservation of every alert ID and rejection of duplicate IDs
- identical output under 25 shuffled input orders
- lead-alert and group-ID rules
- generator reproducibility, and recovery of the generator's ground truth
  across 10 seeds
- the demo's 3/1/1 result
- the analyst workflow (country separation, one incident per group, review
  before submit, justified overrides, four-eyes approval, return and resubmit)
  and the web API
- the decision ledger (`tests/test_ledger.py`, R2.1-R2.6, R10.4, QA-HIS-01..06):
  one entry per action, no change or delete through any API, the
  X1/Y1/Z1/W1 resubmission scenario, recorded system recommendations,
  tamper detection at the first bad sequence number, state rebuilt from the
  ledger equal to the API, per-country chains, and identical hashes in the
  browser preview (needs Node)
- fixes for the QA findings on the ledger (`tests/test_ledger_qa_fixes.py`):
  forged briefing lines, long text, look-alike approver names, unreadable
  entries, refused-attempt targets, cross-site and repeated refusals, and bidi
  controls
- generator realism (shared severities, overlapping sibling incidents)
- the briefing's decision rules, thresholds, customer impact, observations,
  country separation, deterministic output, and the absence of
  network/LLM imports
- next phase: classification with negation and severity guards
  (`test_classify.py`), recovery groups and the hard rules with recoveries
  (`test_grouping.py`), problem-only rules (`test_briefing.py`), episodes and
  recovery evidence V1-V5, flapping and `as_of` (`test_lifecycle.py`), review
  tiers and conflict signals (`test_review.py`), tier enforcement, group
  review, calls, situations, country scope and new-evidence rules
  (`test_workflow.py`), metrics (`test_metrics.py`), the country-scoped server
  and the browser mirror parity (`test_web.py`). `tests/dev1_stubs.py` stands
  in for the reference data and situation reports until those modules land.

## Project agents

`.claude/agents/` defines four project agents: `requirements-analyst`,
`ai-architect`, `cmon-builder` and `qa-tester`. `CLAUDE.md` documents how work
passes between them.

## License

MIT

## Alert Gap Analysis (WS2, v1 preview)

`cmon.alert_gaps.assess(defined_alerts, report, kb, window, *, telemetry=None)` returns `cmon.alert-gaps/1`: Defined
Alerts compared with the Knowledge Base and the alerts observed in the window. It produces recommendations only and
changes nothing. Each finding has one class (MISSING_KNOWLEDGE, INSUFFICIENT_EVIDENCE, POTENTIAL_GAP, CONFIRMED_GAP),
plus evidence with versions, confidence, the affected application and component, potential impact, a recommended
action and the missing information. When the response says a silent rule had no alert in the window, that does not
mean the rule is ineffective. A silent rule is CONFIRMED only when all four conditions in spec section 1 are cited:
the telemetry (from a named, versioned source) meets the condition for the duration plus one sample interval (2 x the
duration when no interval is stated); the rule is enabled, unsuppressed and static; its tool reported on the resource
during the breach; and no alert matched the rule until the breach end + 5 min. A coverage finding is CONFIRMED only
when every relevant tool was exported and nothing in the data alerted on the component.

    python -m cmon.web --dataset mobile --country XA --snapshot T2   # open http://127.0.0.1:8765/gaps
    GET /api/alert-gaps?country=XA[&window=15m|30m|1h|2h|24h | &from=…Z&to=…Z]   (default: last 2 h)
    GET /api/alert-gaps.csv?country=XA…

On the XA mobile T2 data with the bundled samples (`SynthMon_monitors.csv`, `SynthMetrics_readings.json`), the
default window gives 28 findings: 3 CONFIRMED, 1 POTENTIAL, 6 INSUFFICIENT_EVIDENCE, 18 MISSING_KNOWLEDGE (alerts with no Defined Alert are grouped per source and condition).
