# Correlation & Prediction Engine (future): architecture, backlog, data-model check

**Owner:** Adam (Lead AI Architect). **Date:** 2026-12-24.

**Status: FUTURE, design only.** Nothing here is started. It does not
interrupt the Noise Reduction and Alert Gap Analysis delivery.

This design builds on the operational/historical split
(`operational-vs-historical-architecture.md`, ADR-010 draft).

## 1. Purpose and hard rules (Owner)

**Purpose.** Find service degradation and likely failures from performance
readings, **before** a threshold is breached and even when no alert has
fired. Then name the services that may be affected and recommend preventive
action, with evidence.

**Hard rules:**
- **HR-1 Known bugs are never matched on version alone.** A bug or advisory
  match must validate four things:
  - the affected version or patch range;
  - the required configuration;
  - the prerequisites;
  - the observed symptoms in the readings or alerts.
  A version match alone is at most `POTENTIAL`, labelled "version in
  affected range; not validated". It never establishes a root cause.
- **HR-2 Every prediction states:**
  - its confidence;
  - its evidence, with versioned refs;
  - its assumptions;
  - `time_to_impact` where it can be supported, otherwise `null` with the
    reason;
  - the missing information.
- **HR-3 Day one.** The engine works on the readings in the window plus the
  KB. History only improves baselines and forecasts, and never gates
  operational output (§3.6, R-4).
- **HR-4 EOL is separate.** EOL lifecycle (MR-8, P4, hidden in the UI) is a
  different assessment from version-specific operational risk and known
  defects. They use different fields, gates and finding types.
- **HR-5 Standing rules apply:**
  - on-premises only, with no external AI or external calls;
  - human oversight and the approved escalation rules;
  - no automatic configuration change;
  - customer impact stays UNKNOWN without an evidence field;
  - country separation and determinism;
  - any ML beyond the approved scope needs the Owner's review (SDN-11 gate).
- **HR-6 Same name is not the same infrastructure** (Owner, 2026-12-25).
  - Applications that share a name (for example "Mobile Banking" in JO and
    in another country) are never assumed to share infrastructure or a
    cause.
  - Sharing is established only by DOCUMENTED KB dependency edges to the
    same component ID.
  - A name match alone is not evidence of anything.
- **HR-7 Country-aware fault isolation** (Owner, 2026-12-25).
  - The engine classifies a degradation as `LOCAL`, `MULTI_COUNTRY` or
    `GLOBAL`. It separates local failures from shared infrastructure or
    backend failures by traversing shared and country-specific DOCUMENTED
    dependencies, using alerts and readings.
  - Unaffected countries that use the same shared component are shown as
    **comparative evidence**, for example "XB uses the same shared DB with
    no degradation: points away from the shared DB". They never suppress,
    close or down-rank anything.

## 2. Where it sits

```
 telemetry ingestion (per country) ──► operational reading buffer (window + lookback)
   readings, version/patch inventory,          │
   change records, advisories (approved repo)  ▼
                                  PREDICTION (operational path, per country process)
                                   1 rule-based : threshold proximity, rate-of-change, saturation
                                   2 statistical: trend fit, robust z / seasonal baseline (if history),
                                                  time-lag cross-correlation over DOCUMENTED edges
                                   3 ML (gated) : anomaly / forecasting models, offline-trained,
                                                  version-pinned, local inference only
                                   + dependency traversal (DOCUMENTED edges only) → potentially affected
                                   + bug/advisory checklist (HR-1) + change correlation (time + scope)
                                          │
                                          ▼  cmon.finding/1, module "prediction"
                               portal (labelled PREDICTED / POTENTIAL) → human review → existing workflow
 history store ──► historical analytics: baselines, seasonality, model training (offline, governed)
```

**Placement and data:**
- **Operational path.** The engine reads the window, plus a `readings_lookback`
  of 2 h by default, up to 24 h. That is enough for trend and saturation.
  Cost is bounded as in R-1.
- **Historical path.** Seasonal baselines and model training run offline on
  the local history store. The operational path only reads their output, as
  versioned artefacts.
- **Time-series store.** Readings go in the same per-country SQLite store
  (ADR-010 O6), in a `readings` table with daily partitions and the index
  `(resource_id, metric, ts)`. Downsampled aggregates (5 min, 1 h) feed
  historical analytics.
- **Knowledge sources**, each versioned and approved:
  - the version and patch inventory;
  - the approved bug/advisory repository, a local copy curated by the bank
    with no online feeds;
  - change records;
  - the existing catalogue, flows and Defined Alerts.
- **Methods and explainability:**
  - every item carries `method` RULE-BASED, STATISTICAL or ML;
  - an ML item also carries the model ID, version, training data window and
    the validation metric;
  - an ML item that cannot give feature-level evidence is shown as
    "anomaly score only", at most MEDIUM confidence, and never named as a
    root cause.

## 3. Backlog (FUTURE, not started)

| ID | Item | Depends on | Acceptance criteria (summary) |
|---|---|---|---|
| CP-1 | Telemetry ingestion and the `reading` entity (validation, UTC, units, country from the record) | ADR-010 O3, O6 | Malformed readings are rejected with a reason. No foreign-country reading is accepted. Determinism holds |
| CP-2 | Local readings store, plus downsampled aggregates | CP-1, O6 | A 2 h read costs O(k) at 1 year stored (PA-1 style) |
| CP-3 | Rule-based early warning: threshold proximity, rate of change, saturation | CP-1, Defined Alerts | Fires before the Defined Alert's threshold on the synthetic ramps. Zero firing on flat series |
| CP-4 | Exhaustion forecast (linear/robust trend) with `time_to_impact` and an interval | CP-3 | The forecast states its assumptions (constant rate, ceiling). It is `null` when the fit is too poor or there are too few points |
| CP-5 | Statistical anomaly detection; uses a seasonal baseline only if history exists | CP-2, historical aggregates | With no history it reads "no baseline in scope" and only CP-3 and CP-4 run. The false-positive rate is reported on synthetic data |
| CP-6 | Time-lag cross-layer correlation over **DOCUMENTED** edges | `correlation_graph`, CP-2 | Lags found on the synthetic planted lags. INFERRED pairs are proposals only, never used |
| CP-7 | Dependency traversal to potentially affected services | CP-6, KB flows | Output is labelled "potential (from knowledge)". Customer impact stays UNKNOWN without an evidence field |
| CP-8 | Version and patch inventory fields, separate from EOL | K-7a, a new phase gate (§4 D-2) | Version risk is shown while EOL stays hidden. Neither reads the other's fields |
| CP-9 | Approved advisory repository and the bug-match checklist (HR-1) | CP-8 | Version-only matches never reach CONFIRMED. Each checklist step is shown as met, not met or unknown |
| CP-10 | Change and configuration correlation (time plus scope) | change-record entity | A change is a "candidate contributor" only. It is never a cause without the HR-1-style corroboration |
| CP-11 | `prediction` module response and portal panel | CP-3 to CP-10, §4 | Every finding satisfies HR-2. Recommendations only, with `automatic: false` |
| CP-13 | **Country-aware fault isolation** (HR-6, HR-7) | CP-6, CP-7, KB flows with shared/country-specific edges (D-10), ADR-013 | See the CP-13 acceptance criteria below the table |
| CP-12 | ML models: offline training and local inference (gated) | CP-5, SDN-11, Owner review, onprem-ai-architecture §3 | Model card, PSI drift, release blocked on a drop > 0.05, rollback to rules |

**CP-13 acceptance criteria:**
- (a) **Scope** is `LOCAL`, `MULTI_COUNTRY` or `GLOBAL`, derived from the
  set of countries with in-window degradation (alerts or readings) on
  components linked by DOCUMENTED edges. A country with no data is
  `UNKNOWN`, never "unaffected".
- (b) **Traversal** uses DOCUMENTED edges only, and separates shared
  components (one ID, several countries) from country-specific ones.
  Same-name applications with no shared component ID are never linked
  (HR-6 test: two same-name apps, both degraded, no shared edge, so the
  result is two `LOCAL` findings).
- (c) **Unaffected countries** that use the shared component appear in
  `evidence` as `comparative`, labelled OBSERVED, with their window. Nour
  checks that they never change any group, situation, tier or
  recommendation.
- (d) **Probable root cause** is a *candidate*, with confidence, evidence,
  `missing_information` and alternative candidates. It is never CONFIRMED by
  scope alone.
- (e) **Output** lists:
  - affected services and countries (observed);
  - potentially affected services and countries (from knowledge, labelled
    "potential (from knowledge)");
  - `blast_radius` `{countries, services, components}`.
  Customer impact stays UNKNOWN without an evidence field.
- (f) **Deterministic.** The same per-country results in any order give the
  same output.

## 4. Data-model check

**Verdict:** the current model accommodates the engine without a major
redesign. Two items (D-2, D-6) touch existing gating or semantics and need a
decision.

| # | Element today | Fits? | Additive extension needed |
|---|---|---|---|
| D-1 | `Alert` (`models.py:141`): id, ts, country, resource_id, source, category, severity, title, `attributes` | Yes | None. Readings are a separate entity; alerts stay unchanged |
| D-2 | KB inventory: `version` and `eol_date` are both gated at **P4**, and `version` is read only for lifecycle (`kb.py:216`, `:264`) | **Not additive as gated** | Split the gate. `version` and `patch_level` get their own phase (proposed **P5 "version awareness"**), and EOL stays at P4 and hidden. That changes the meaning of an existing gate, so it **needs an ADR and Owner approval**. Fields to add: `version`, `patch_level`, `config_profile` (refs) |
| D-3 | Telemetry document (§7.3): `{source, version, interval_seconds, readings[{resource_id, metric, timestamp, value}], reporting[]}` | Yes | Add optional `unit`, `layer`, `country` per reading. Add a `metrics` catalogue: metric ID, unit, documented range, direction, layer. The range also serves the definition-only THRESHOLD_SUSPECT |
| D-4 | Enrichment, `kb_view` | Yes | Add the new sources `advisories` and `changes`, each versioned with provenance, read only through `kb_view` / `build_enrichment` |
| D-5 | New entities | Additive | **`advisory`:** id, vendor, product, affected version ranges, required config, prerequisites, symptom signatures (metric or alert patterns), fixed-in version, repository version. **`change_record`:** id, country, resource IDs, start and end, type, approved_by, ref |
| D-6 | `cmon.finding/1`: `module` is `noise\|alert-gaps`; `method` is RULE-BASED\|STATISTICAL; `assessment_class` holds gap classes | **Mostly additive** | Add `module: "prediction"`, plus finding types: EARLY_WARNING, EXHAUSTION_FORECAST, ANOMALY, LAGGED_CORRELATION, POTENTIALLY_AFFECTED, KNOWN_DEFECT_CANDIDATE, CHANGE_CONTRIBUTOR. New optional fields: `time_to_impact` `{estimate_s, interval_s, null_reason}`, `assumptions[]`, `bug_match` checklist `{version, config, prerequisites, symptoms: met\|not_met\|unknown}`, `model` `{id, version}`. Adding `ML` to `method` is a new enum value; strict consumers must accept it, so **bump to `cmon.finding/1.1` with a compatibility test** |
| D-7 | Statement labels OBSERVED / DERIVED / INFERRED / UNKNOWN | Yes | Forecasts are DERIVED (statistical) or INFERRED (ML), never OBSERVED |
| D-8 | Window (§3.6): alerts only in `[from, to]` | Yes | Add an optional `readings_lookback` for trend fitting. It is echoed and does not change the alert window semantics |
| D-9 | Situations are built from alert groups only | Yes, kept separate | A prediction is **not** a situation. It can link to one, but it never creates, merges or alters one. An analyst opens an incident from a prediction only through the existing workflow, under four-eyes |

### D-10 Shared components across countries, under the country-separation invariant

- **Representation.**
  - A shared component is one KB entity with `scope: "shared"`,
    `hosted_in: CC` and `serves: [CC, …]`. A country-specific component has
    `scope: "country"`.
  - Each country's flows hold DOCUMENTED edges to the shared component ID.
  - The `scope`, `hosted_in` and `serves` fields are additive.
- **Alerts and readings keep their record's country.** Grouping, episodes
  and situations stay per country, unchanged. **No group ever holds alerts
  from more than one country.** There is no pseudo-country such as
  "GLOBAL" in the core.
- **Cross-country isolation is a read-only layer over per-country
  results.**
  - It reads each country's finished output: report, findings and reading
    summaries.
  - It joins them only through shared component IDs.
  - It writes only its own `fault_isolation` finding, which references
    per-country group and finding IDs. It never regroups or alters them.
- **Needs an ADR: yes, ADR-013.**
  - Today one process serves one `--country` (ADR-010 R-2), and access is
    scoped per country.
  - A multi-country view is a new trust boundary: who may see several
    countries, and how per-country results are exported to the reader. It
    must stay local and read-only.
  - It does not weaken the grouping invariant, but it is a new decision
    about access scope, so the Owner must approve it before CP-13 starts.

Adam (Lead AI Architect). *If it isn't in an ADR, it wasn't decided:* D-2
(gate split), D-6 (schema 1.1) and D-10 (multi-country read scope) need
ADR-011, ADR-012 and ADR-013 before CP-8, CP-11 and CP-13 start.
