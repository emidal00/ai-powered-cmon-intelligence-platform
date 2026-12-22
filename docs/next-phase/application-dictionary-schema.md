# Application dictionary schema

Package v2, after sponsor decision. Owner: Architect. Status: **design for
Sprint 1**. Decision record: [ADR-011](adr/ADR-011-catalogue-and-dictionaries-as-reference-data.md).

> **v2.1 amendments (after the BA and QA reviews).**
> - **Recovery policies** move out of dictionaries into separate versioned
>   `policies.json` files (global, per application, per application and
>   condition). Resolution is per application, and the strictest value is
>   taken across applications (BA-06, QA-D-09; sprint-plan I-4). The
>   `recovery_policy` block in section 7 is superseded.
> - **New `sources.json` per country:** source registry with
>   `expected_reporting_interval` and `stateless` (QA-D-05).
> - **New `negation_phrases`** (BASE: not, no, never, unable, cannot,
>   failed to, still not). A recovery phrase together with a negation gives
>   UNCLASSIFIED (QA-D-01).
> - **Lint warning** for single-token match patterns (QA-D-28).
> - **`same_condition`** never falls back to tokens when both conditions are
>   set.
> - **Labels:** phrase classification and canonical condition are DERIVED,
>   citing the dictionary version. `cause_hint` use (F4) is INFERRED.
> - **Examples:** the JO examples below are illustrative. The demonstration
>   uses `DICT-XA-MB v1` and `DICT-XA-RPT v1` ([demonstration-scenario.md](demonstration-scenario.md)).

The sponsor calls these "application-specific AI dictionaries". In this
design they are **deterministic, versioned vocabularies**: synonyms, phrases
and condition definitions that an application owner maintains and an
independent person approves. A local model may later *propose* entries
offline (see [local-slm-integration-alternatives.md](local-slm-integration-alternatives.md),
alternative A4), but only approved entries are ever loaded by the core.

## 1. What a dictionary is used for

| Use | Pipeline step ([intelligence-data-flow.md](intelligence-data-flow.md)) |
|---|---|
| Synonyms and noise words, so different tools' wording groups together | 4, 5 |
| Recovery and problem phrases, to classify the event type | 3 |
| Condition definitions: title tokens or source codes → canonical condition and condition class | 4 |
| Cause/symptom weighting hint per condition class | 9 (F4 in [correlation-strategy.md](correlation-strategy.md)) |
| Recovery policy per condition: quiet period, expected reporting interval, confirmation | 6 |

## 2. Scope and resolution

- **Base dictionary** (`BASE`, built into the code). It contains today's
  `SYNONYMS` and `NOISE_WORDS` from `similarity.py`, plus the base recovery and
  problem phrases in section 5. It has no conditions. Without any reference
  data, grouping of problem alerts is identical to PR #1.
- **Application dictionaries.** At most one per application, referenced from
  the catalogue (`Application.dictionary_id`). Each file has one country.
- **Vocabulary for an alert** = BASE, then the dictionaries of every
  application its component belongs to, applied in ascending
  `application_id` order. An unmapped resource gets BASE only.
- An application dictionary **may override** a BASE synonym (for example
  `volume → volume` for storage teams). It may **not** remove BASE noise
  words in this version.
- **Conflicts are load errors, not runtime choices.** If two dictionaries that
  apply to the same component map the same synonym key to different values, or
  define the same `condition_id` differently, loading fails and names both
  files. This keeps resolution simple and explainable.
- Every report lists the dictionaries used as `DICT-JO-MB v3 (sha256:1a2b…)`.

## 3. Condition classes (fixed list in this version)

| `condition_class` | Examples | Default `cause_hint` |
|---|---|---|
| `resource_exhaustion` | connection pool exhausted, thread pool full, out of memory | cause |
| `resource_saturation` | CPU iowait high, CPU saturated | cause |
| `capacity` | filesystem nearly full, tablespace usage | cause |
| `availability` | process down, node down, link down | cause |
| `hardware_fault` | disk failed, PSU fault, controller error | cause |
| `configuration` | certificate expiring or expired, configuration drift | cause |
| `connectivity` | packet loss, connection timeouts to a peer | neutral |
| `replication` | replication lag, sync broken | neutral |
| `job_failure` | backup failed, batch job failed | neutral |
| `latency` | response time high, storage latency, slow queries | symptom |
| `error_rate` | HTTP 5xx rate, failed transactions | symptom |
| `throughput_backlog` | queue backlog, consumer lag | symptom |
| `other` | anything else | neutral |

`cause_hint` is a **weighting hint, not a verdict**. It changes a candidate's
score by at most ±1. A condition may override its class's default hint, but
the override is shown in the briefing ("hint overridden to neutral in
DICT-JO-STOR v2") and needs the same approval as any other change. Open
decision D23 covers who may approve hint overrides.

## 4. JSON schema (draft 2020-12)

File location in the prototype:
`src/cmon/reference_data/<COUNTRY>/dictionaries/<dictionary_id>.json`.
The core validates the files with hand-written checks (standard library only).
This schema is the specification, and the tests check that the checks agree
with it.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "cmon.dictionary/1",
  "type": "object",
  "additionalProperties": false,
  "required": ["schema", "dictionary_id", "country", "version", "owner", "approval",
               "synonyms", "noise_words", "problem_phrases", "recovery_phrases", "conditions"],
  "properties": {
    "schema":        {"const": "cmon.dictionary/1"},
    "dictionary_id": {"type": "string", "pattern": "^DICT-[A-Z]{2}-[A-Z0-9-]{1,40}$"},
    "country":       {"type": "string", "pattern": "^[A-Z]{2}$"},
    "version":       {"type": "integer", "minimum": 1},
    "owner": {
      "type": "object", "additionalProperties": false,
      "required": ["team", "contact_ref"],
      "properties": {
        "team":        {"type": "string", "minLength": 1, "maxLength": 120},
        "contact_ref": {"type": "string", "pattern": "^[a-z0-9-]{3,64}$"}
      }
    },
    "approval": {"$ref": "#/$defs/approval"},
    "synonyms": {
      "type": "object",
      "propertyNames": {"pattern": "^[a-z]{1,40}$"},
      "additionalProperties": {"type": "string", "pattern": "^[a-z]{1,40}$"}
    },
    "noise_words":      {"type": "array", "uniqueItems": true, "items": {"type": "string", "pattern": "^[a-z]{1,40}$"}},
    "problem_phrases":  {"type": "array", "items": {"$ref": "#/$defs/phrase"}},
    "recovery_phrases": {"type": "array", "items": {"$ref": "#/$defs/phrase"}},
    "default_recovery_policy": {"$ref": "#/$defs/recovery_policy"},
    "conditions": {"type": "array", "items": {"$ref": "#/$defs/condition"}}
  },
  "$defs": {
    "approval": {
      "type": "object", "additionalProperties": false,
      "required": ["status", "submitted_by", "validated_by", "approved_by", "approved_at", "change_reason"],
      "properties": {
        "status":        {"enum": ["DRAFT", "APPROVED", "RETIRED"]},
        "submitted_by":  {"type": "string", "minLength": 1},
        "validated_by":  {"type": "string", "minLength": 1, "description": "technical or application owner (sponsor decision 7)"},
        "approved_by":   {"type": "string", "minLength": 1, "description": "independent approver, differs from submitter and validator"},
        "approved_at":   {"type": "string", "format": "date-time"},
        "change_reason": {"type": "string", "minLength": 1, "maxLength": 500}
      }
    },
    "phrase": {
      "type": "object", "additionalProperties": false,
      "required": ["text", "match"],
      "properties": {
        "text":    {"type": "string", "minLength": 1, "maxLength": 60},
        "match":   {"enum": ["tokens", "prefix"]},
        "sources": {"type": "array", "uniqueItems": true, "items": {"type": "string", "minLength": 1}}
      }
    },
    "recovery_policy": {
      "type": "object", "additionalProperties": false,
      "properties": {
        "quiet_period_minutes":               {"type": "integer", "minimum": 1, "maximum": 1440},
        "expected_reporting_interval_minutes":{"type": "integer", "minimum": 1, "maximum": 1440},
        "confirmation_required":              {"type": ["boolean", "null"]},
        "require_source_liveness":            {"type": "boolean"},
        "liveness_exemption_reason":          {"type": "string", "minLength": 10, "maxLength": 300}
      }
    },
    "condition": {
      "type": "object", "additionalProperties": false,
      "required": ["condition_id", "name", "condition_class", "match_tokens"],
      "properties": {
        "condition_id":    {"type": "string", "pattern": "^[a-z][a-z0-9_]{2,60}$"},
        "name":            {"type": "string", "minLength": 1, "maxLength": 120},
        "condition_class": {"enum": ["resource_exhaustion", "resource_saturation", "capacity", "availability",
                                     "hardware_fault", "configuration", "connectivity", "replication",
                                     "job_failure", "latency", "error_rate", "throughput_backlog", "other"]},
        "cause_hint":      {"enum": ["cause", "symptom", "neutral"]},
        "match_tokens":    {"type": "array", "minItems": 1,
                            "items": {"type": "array", "minItems": 1, "uniqueItems": true,
                                      "items": {"type": "string", "pattern": "^[a-z]{1,40}$"}}},
        "codes":           {"type": "array", "uniqueItems": true, "items": {"type": "string", "pattern": "^[A-Za-z0-9._-]{1,40}$"}},
        "categories":      {"type": "array", "uniqueItems": true,
                            "items": {"enum": ["application", "database", "middleware", "network", "server", "storage"]}},
        "recovery_policy": {"$ref": "#/$defs/recovery_policy"}
      }
    }
  }
}
```

## 5. Validation rules beyond the schema

| # | Rule | Error example |
|---|---|---|
| V1 | `country` equals the directory's country, and the referencing application's country. | `DICT-JO-MB: country IQ does not match JO` |
| V2 | `approval.status` must be `APPROVED` to load, unless the loader is called with `allow_draft=True` (tests only). | |
| V3 | `submitted_by`, `validated_by` and `approved_by` are pairwise different. Names are compared with the existing `same_person` rule. In production these are identity subject IDs. | |
| V4 | Every `match_tokens` token is in canonical form: not a key in the merged synonyms, and not a noise word. Otherwise it could never match. | `token 'db' is a synonym of 'database'; use 'database'` |
| V5 | `condition_id` is unique within the file and across all dictionaries applying to one component (or identical in content). | |
| V6 | Token phrases contain only `[a-z]+` words separated by single spaces. Prefix phrases are lower-case and end in `:` or `]`. | |
| V7 | `require_source_liveness: false` requires `liveness_exemption_reason`. | |
| V8 | A recovery phrase must not also be a problem phrase in the same merged vocabulary. | |
| V9 | `version` is greater than the previous approved version of the same `dictionary_id`. This is checked by the change process, not by the core. | |

## 6. How the core applies a dictionary

1. **Tokens.** Lower-case the title, take `[a-z]+` tokens, map synonyms, drop
   noise words and the whole-word resource ID. This is the existing
   `condition_tokens`, called with the merged vocabulary.
2. **Event type** ([architecture.md, section 3.1](architecture.md#31-event-type)):
   - A source `state` field wins: `OK`, `RESOLVED`, `CLEARED` or `RECOVERED`
     gives RECOVERY, labelled OBSERVED; `PROBLEM` gives PROBLEM.
   - A `prefix` recovery phrase at the start of the title gives RECOVERY
     (DERIVED), even if problem words follow. The source wrapped the original
     title, as in "Recovered: response time high".
   - A `tokens` recovery phrase (a contiguous token run in the raw tokens,
     before synonyms and noise) gives RECOVERY (DERIVED). If a problem phrase
     is also present, the result is UNCLASSIFIED instead, treated as PROBLEM and
     flagged.
   - A phrase with `sources` applies only to alerts from those sources.
   - Otherwise PROBLEM.
3. **State-stripped tokens.** Work on the raw token list:
   - remove every matched phrase occurrence (the contiguous run of tokens for
     multi-word phrases, longest first, then single words) and any matched
     prefix;
   - then apply synonyms and noise as in step 1;
   - finally, drop any token whose canonical form equals the canonical form of
     a single-word problem phrase. So `offline` (→ `down`) is dropped because
     `down` is a problem phrase.

   A recovery is paired with a problem by these tokens.
4. **Canonical condition**, first match wins:
   - the alert attribute `condition_code` equals a condition's `codes` entry
     (OBSERVED);
   - otherwise, the condition whose `match_tokens` alternative is a subset of
     the state-stripped tokens, picking the largest alternative, then the lowest
     `condition_id` (DERIVED);
   - `categories`, if given, restrict a condition to those categories;
   - no match gives class `unknown`, hint neutral, and missing-information
     item M7.
5. **Recovery pairing** uses the canonical condition when both alerts have
   one, and otherwise Jaccard similarity of the state-stripped tokens ≥ the
   grouping threshold (0.6).

### Base phrases (in code, version `BASE v1`)

| Kind | Phrases |
|---|---|
| Recovery, `prefix` | `recovered:`, `resolved:`, `ok:`, `cleared:`, `recovery:`, `[ok]` |
| Recovery, `tokens` | `normal`, `back to normal`, `recovered`, `resolved`, `cleared`, `restored` |
| Problem, `tokens` | `high`, `down`, `exhausted`, `full`, `saturated`, `depleted`, `failed`, `failure`, `critical`, `exceeded`, `above`, `unreachable`, `unavailable`, `lost` |

Problem phrases are deliberately **polarity words, not condition nouns**.
"HTTP 5xx error rate recovered" is RECOVERY, because "error" is not a problem
phrase. "Disk error cleared, error rate high" is UNCLASSIFIED, because it
contains both "cleared" and "high". `up` is not a base recovery word, because
"disk usage up 20%" would be misread. Network dictionaries may add `link up`.

## 7. Recovery policy resolution

The effective policy for an episode is resolved field by field, first
defined wins:

1. the condition's `recovery_policy`;
2. the dictionary's `default_recovery_policy`;
3. the application's `recovery_policy` in the catalogue;
4. the global `LifecycleConfig`: quiet period 15 min (sponsor decision 2),
   expected interval 5 min, liveness required, and confirmation required when
   the episode is CRITICAL or any application is TIER1 (D2 default).

When the component belongs to several applications with different policies,
the **strictest** value wins: the longest quiet period, the shortest expected
interval, confirmation required if any requires it, and liveness required if
any requires it. The briefing prints the effective policy and where each value
came from.

## 8. Synthetic example

This dictionary is used by the demonstration. All names are invented.

```json
{
  "schema": "cmon.dictionary/1",
  "dictionary_id": "DICT-JO-MB",
  "country": "JO",
  "version": 3,
  "owner": {"team": "Mobile Banking Operations (synthetic)", "contact_ref": "team-jo-mb-ops"},
  "approval": {
    "status": "APPROVED",
    "submitted_by": "Analyst Rana (synthetic)",
    "validated_by": "App Owner Sami (synthetic)",
    "approved_by": "Knowledge Owner Lina (synthetic)",
    "approved_at": "2026-01-10T09:00:00Z",
    "change_reason": "Add iowait and pool recovery wording seen in synthetic tests"
  },
  "synonyms": {"txn": "transaction", "upstreams": "upstream", "latencies": "latency"},
  "noise_words": ["mobile", "login"],
  "problem_phrases": [{"text": "spiking", "match": "tokens"}],
  "recovery_phrases": [{"text": "back online", "match": "tokens"}],
  "default_recovery_policy": {
    "quiet_period_minutes": 15,
    "expected_reporting_interval_minutes": 5,
    "confirmation_required": null,
    "require_source_liveness": true
  },
  "conditions": [
    {"condition_id": "storage_latency", "name": "Storage volume latency",
     "condition_class": "latency", "match_tokens": [["filesystem", "latency"], ["storage", "latency"]],
     "categories": ["storage"]},
    {"condition_id": "cpu_iowait", "name": "Host CPU I/O wait",
     "condition_class": "resource_saturation", "match_tokens": [["cpu", "iowait"], ["iowait"]],
     "categories": ["server"]},
    {"condition_id": "db_conn_pool_exhausted", "name": "Database connection pool exhausted",
     "condition_class": "resource_exhaustion", "match_tokens": [["connection", "pool"]],
     "codes": ["DBPOOL-001"], "categories": ["database"],
     "recovery_policy": {"quiet_period_minutes": 10, "expected_reporting_interval_minutes": 5}},
    {"condition_id": "http_5xx", "name": "HTTP 5xx error rate",
     "condition_class": "error_rate", "match_tokens": [["http", "xx"], ["xx", "error"]]},
    {"condition_id": "response_time", "name": "Response time",
     "condition_class": "latency", "match_tokens": [["response", "time"]]},
    {"condition_id": "packet_loss", "name": "Packet loss",
     "condition_class": "connectivity", "match_tokens": [["packet", "loss"]], "categories": ["network"]},
    {"condition_id": "cert_expiry", "name": "Certificate expiry",
     "condition_class": "configuration", "match_tokens": [["certificate", "expiry"]]}
  ]
}
```

Notes on the example:
- `"5xx"` tokenises to `xx`, because the tokenizer keeps letters only. The
  patterns use `xx` on purpose. This is a known quirk of the PR #1 tokenizer
  and is kept for compatibility.
- `login` and `mobile` are noise words for this application. So
  "Login response time high" and "Response time high" group together on the
  same service.
- The `db_conn_pool_exhausted` condition shows an **alert-specific policy**: a
  10-minute quiet period instead of 15 (sponsor decision 2).
- "Connection pool usage normal" pairs with "Database connection pool
  exhausted" through the canonical condition. The token fallback would not
  pair them, because the Jaccard similarity is 0.5. This shows what the
  dictionary adds, and it is a required test.
