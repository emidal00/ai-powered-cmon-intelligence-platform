# Data readiness: history, feedback and future model training

Status: **DESIGN ONLY, for the Owner's review.** This changes no product code. Author: Dev-2. Date: 2026-12-23.
All examples are synthetic. Revised 2026-12-24 after the Owner's direction on history.

**History is never a prerequisite.** Operational analysis works from day one. It needs the knowledge (application
architecture, infrastructure, dependencies and alert definitions) plus whatever alerts fall in the chosen window,
for example the last 15 or 30 minutes, the last 1, 2 or 24 hours, or a custom range. Root-cause inference,
cross-layer correlation, noise reduction, dependency analysis, business impact and recommended actions all run
on that window: `intelligence.analyse()` takes any alert set and an `as_of`. History only **adds** pattern
discovery, learning and prediction. The archive and feedback store below are enablers for those, not gates.

## 1. What CMON stores today

| Data | Where it lives | Kept? | Queryable? | Shape |
|---|---|---|---|---|
| Alerts | JSON files: the scenario (`scenarios/mobile_banking/alerts.json`) or `synthetic.py` output, loaded with `models.load_alerts_json` | **No.** Held in memory for one run | Only within that run | `Alert` (12 fields: ID, UTC time, country, resource, source, category, severity, title, state, attributes) |
| Groups, situations, recommendations | `intelligence.analyse()` builds them in memory; `report_to_dict` turns them into JSON | **No** | No | Deterministic IDs (`grp-…`, situation keys). Every report carries `reference_versions` |
| Decision ledger | `ledger.Ledger`: one hash chain per country, kept in memory | **No.** It is lost when the server restarts | Only through the API, by incident (`/api/incidents/<id>/ledger`) | Canonical JSON entries: `seq, at, country, incident_id, actor, actor_role, action, payload, prev_hash, hash`. A side log can be exported as `.jsonl` (Q7) |
| Administrator decisions | Ledger actions `reviewed`, `submitted`, `approved`, `returned`, `group_reviewed`, `correlation_rejected`, `administrator_called`, `tier_assigned`, `lifecycle_changed` | Same as the ledger | Same as the ledger | The payload holds `overrides_system`, `system_recommendation` and `override_direction` |
| KB and reference data | Versioned, approved JSON files in `reference_data/<CC>/`, each with a content hash (`ReferenceData.versions()`) | **Yes**, through git | Read through the loaders | `cmon.catalogue/1`, `cmon.dictionary/1`, `cmon.sources/1` and policies. Intake reports (`cmon.intake-report/1`) are dry runs and are never stored |

**Verdict.** CMON has good *shapes* (stable IDs, hash-chained decisions, versioned KB) but **no persistence**.
None of today's data can be used as history: it is lost when the process ends.

## 2. What is missing

1. **An alert archive per country.** Raw alerts are stored append-only, partitioned by country and day.
   **Retention is a separate governance decision** for the Owner, per country. The design takes any value,
   including none, and the deletion of a partition past retention is recorded. A longer retention helps
   seasonal prediction, but no analysis waits for it.
2. **A feedback schema.** Decisions exist only as ledger payloads, which are not linked to what the model saw.
   A feedback record needs:
   - the group and situation IDs;
   - the KB version line;
   - the rule-set or engine version;
   - what the system proposed and what the person decided.

   Three kinds of feedback are not captured today at all:
   - "wrong probable cause" (naming the cause the person believes);
   - "these groups belong together / do not belong together";
   - "noise / not noise".
3. **Labelling rules.** Only an **approved** decision becomes a label. That means a four-eyes approved record, or
   a KB change with three-role approval. Other rules:
   - a returned or draft decision is never a label;
   - a later approved decision replaces an earlier label, and both stay in the log;
   - each label records who, in which role, when, and from which ledger entry (`seq` and `hash`).

   There is no fixed volume or history gate. Every learned output states its own evidence (for example "based
   on 12 approved decisions since 2026-11-02") and is shown as a suggestion next to the rule-based result,
   which it never replaces without human approval.
4. **Personal-data handling.**
   - Actor names in the ledger are typed in. In the feedback and training stores they are replaced with a
     per-country **pseudonym** (a keyed hash; the key stays in the country). The role is kept.
   - Free text, such as notes and override reasons, goes through the MR-9 check, and is excluded from training
     sets by default.
   - The archive holds alert text exactly as received, so it falls under the same bank DLP classification as
     the source tools.
5. **Lineage.** Every derived row (group, situation, label, training example) names its inputs:
   - the archive partition and the SHA-256 of its file;
   - the reference version lines;
   - the engine version;
   - the configuration hash.

   A trained model lists the hashes of its training-set manifest. Nothing is trained from data whose lineage
   is missing.

## 3. Proposed minimal schema (stdlib: JSONL files; SQLite optional for queries)

Layout, append-only, one tree per country (no file mixes countries):
```
store/<CC>/alerts/YYYY-MM-DD.jsonl        # one Alert.to_dict() per line + "ingested_at", "intake_ref"
store/<CC>/runs/YYYY-MM-DD.jsonl          # one line per analyse() run: run_id, as_of, engine, config_hash,
                                          #   reference_versions, input partitions + sha256, group/situation IDs
store/<CC>/feedback/YYYY-MM-DD.jsonl      # one feedback record per line (below)
store/<CC>/MANIFEST.jsonl                 # closed partitions: file, rows, sha256, closed_at; retention deletions
```
Feedback record (`cmon.feedback/1`):
```json
{"feedback_id": "FB-XA-000123", "at": "2026-12-23T10:00:00Z", "country": "XA",
 "kind": "decision|override|wrong_cause|link|unlink|noise|not_noise",
 "run_id": "RUN-XA-…", "situation_key": "…", "group_ids": ["grp-…"], "incident_id": "INC-…",
 "system": {"recommendation": "CALL", "root_cause": "mb-db-01", "confidence": "MODERATE", "rule": "Rule 2"},
 "human": {"recommendation": "MONITOR", "root_cause": "mb-stor-01", "reason_code": "WRONG_LAYER"},
 "actor_pseudonym": "p-3f9a…", "actor_role": "approver",
 "status": "PROPOSED|APPROVED|RETURNED", "ledger_ref": {"seq": 41, "hash": "…"},
 "kb_versions": ["catalogue XA-CAT-1 (sha256:8f1c3b94d56f)"], "engine": "cmon 0.1.0"}
```

Rules for the store:
- Writes are append-only. A correction is a new record that points to the old one; nothing is updated in
  place.
- The `MANIFEST` hash of a closed partition makes a later change detectable.
- SQLite (`sqlite3` is in the standard library) is only a query index rebuilt from the JSONL files. It is
  never the source of truth.
- The store is written by the server and readable by offline jobs, with no network calls.

## 4. Synthetic history for Omar's experiments

**Volume for the offline experiments.** These are working estimates for Omar's synthetic experiments, to
confirm with him. They size the test data only; they are not product prerequisites.

| Experiment | Volume |
|---|---|
| Anomaly detection and recurrence or forecasting | 180 days per country, at least 2 countries, 20 to 50 resources, about 2k to 10k alerts per day. That is roughly 0.5 to 2 million alerts per country |
| Clustering and pattern discovery | 30 to 60 days, with planted patterns plus background noise |
| Learning from decisions | at least 300 approved feedback records per country, with a planted share of overrides and wrong-cause marks |

**What `synthetic.py` can generate today:**
- `generate_dataset`: independent incidents with duplicates;
- `generate_planted_history`: recurrence keys at known daily rates (PI-2);
- `generate_noise_dataset`: noise cases with ground truth.

All three are seeded and reproducible.

**What is missing:**
- (a) a background load that changes by day of week and hour;
- (b) multi-country runs of 180 days or more, streamed to day partitions instead of a single JSON list;
- (c) planted cross-layer cascades over a catalogue, which `generate_noise_dataset` has only in small form;
- (d) synthetic feedback generated from ground truth with a declared error rate. For example, "an analyst
  corrects 15% of wrong causes" lets learning be measured against a known answer.

All four are small, additive functions with a seed, and need no new package. They would write the §3 layout,
so Omar's experiments and the future product read the same format.

## 5. Order of work (for approval)

1. Feedback schema and labelling rules. This is the main source of learning, and has the smallest volume.
2. Alert archive and run log in JSONL, per country, with a manifest.
3. Synthetic history generator writing the §3 layout, items (a) to (d).
4. Owner governance decisions, separate from development: retention per country, and pseudonymisation key
   custody.

*Dev-2 (Backend). The history format still needs Omar's confirmation; Zain to relay.*
