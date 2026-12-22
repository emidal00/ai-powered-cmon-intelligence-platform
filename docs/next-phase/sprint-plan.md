# Sprint plan and Sprint 1 builder handoff

Package v2, after sponsor decision. Owner: Architect. Status: **proposed
plan**. Section 5 is the handoff to cmon-builder for this PR.

## 1. Assumptions

| Assumption | Value |
|---|---|
| Sprint length | 2 weeks |
| Team | 2 developers, 1 business analyst, 1 QA engineer, architect part-time. In this repository the roles are the project agents. Their reviews are separate runs, and none of them is presented as a human review. |
| Stack | Python 3.13 standard library, pytest. The existing local web app and exported preview. No database, SSO or network integration (production track only). |
| Data | Synthetic only, in all sprints |
| Definition of done | qa-tester reports every acceptance criterion of the item PASS from its own run. The PR #1 regression set still passes: the existing tests, the 3/1/1 demo, the iPhone walkthrough, and identical briefings from server and preview. |
| PR #1 | Stays open and unmerged (sponsor). Work continues on the current branch. |

## 2. Dependency graph of the approved scope

```mermaid
flowchart TD
  M[Alert model extension<br/>state, attributes, Heartbeat] --> C[Event classification<br/>PROBLEM / RECOVERY / UNCLASSIFIED]
  RD[Reference-data loader<br/>catalogue + dictionaries, validation] --> DIC[Application dictionaries]
  RD --> CAT[Application catalogue]
  CAT --> DEP[Dependency mapping]
  DIC --> C
  C --> G[Grouping with recovery placement<br/>fixes G1]
  G --> LC[Episode lifecycle +<br/>recovery evidence]
  M --> LC
  G --> COR[Cross-source correlation<br/>situations]
  DEP --> COR
  COR --> RC[Root-cause ranking]
  LC --> EX[Explainable recommendation<br/>evidence labels, missing info]
  RC --> EX
  EX --> RT[Risk tier computation]
  RT --> WF[Workflow: tier enforcement,<br/>group acknowledgement]
  LED[Append-only decision ledger<br/>fixes G2] --> WF
  LED --> BM[Baseline measurement]
  WF --> BM
  LED --> FB[Feedback capture,<br/>owner validation + independent approval]
  RD --> FB
  EX --> DEMO[Mobile banking demonstration<br/>+ portal preview]
```

Critical path for the demonstration: M → C → G → LC/COR → RC → EX → DEMO.
The ledger is independent of the intelligence path and can run in parallel.

## 3. Sprint breakdown

| Sprint | Goal | Items | Exit evidence |
|---|---|---|---|
| **1 (this PR)** | Intelligence pipeline MVI and the demonstration | Model extension · reference loader · dictionaries · catalogue and dependencies · event classification and recovery placement · episode lifecycle with recovery evidence · correlation and ranking · labelled explanation, missing information · review tier **computed and displayed** (not enforced) · mobile banking scenario · `python -m cmon.mobile_demo` · read-only Situations panel in the web app and preview | Section 5 criteria PASS from QA's run. Variants V1–V5 behave as stated in [correlation-strategy.md, section 8](correlation-strategy.md#8-worked-example-the-synthetic-mobile-banking-scenario). |
| 2 | Decision history and risk-based review in the workflow | Append-only ledger (B-01), with incident state computed from it and per-country hash chains · `system_recommended` entries · review-tier enforcement and group acknowledgement (B-05) · `MONITORING` and `CLOSED` statuses with closure rules (B-03 rest) · browser mirror of the new workflow rules in `index.html` | R2.1–R2.6, R3.1–R3.5, R3.8, R1.9 |
| 3 | Measurement and controlled learning | Baseline metrics with environment tags (B-06) · feedback capture with owner validation and independent approval (B-11) · reference-data change workflow · K1 deterministic knowledge retrieval (B-10) | R5.1–R5.4, R6.1–R6.3, R4.5 |
| 4 | Hardening and evaluation | Larger synthetic catalogue (3 countries, about 200 components) and generator support for situations · performance check (10,000 alerts in under 10 s on a laptop) · local SLM evaluation harness on synthetic data, outside the core ([local-slm-integration-alternatives.md](local-slm-integration-alternatives.md)) · production-readiness design reviews (no build) | QA report, evaluation report labelled "synthetic test result" |

Risk to the plan: Sprint 1 is the largest, because the correlation work was
brought forward. If it slips, the web panel moves to Sprint 2 and Sprint 1
ends with the text demonstration. The sponsor's portal preview then follows in
Sprint 2.

## 4. What Sprint 1 deliberately does not do

- It does not change the analyst workflow rules (per-alert review, four-eyes
  by name) or the browser mirror of them. Recovery alerts in a group are
  reviewed like any other alert until Sprint 2.
- It does not write a ledger. Lifecycle transitions are computed and shown,
  not persisted.
- It does not change Rules 1–4 except for counting problem alerts only (the G1
  fix). There is no de-escalation on recovery (D16) and no topology-based
  escalation (D17).
- No model of any kind, and no network calls.

## 5. Sprint 1 handoff to cmon-builder

### 5.1 Modules and signatures

Names are binding unless the builder finds a conflict. In that case, record
the deviation in the PR description.

**`models.py` (extend)**
```python
class SourceState(str, Enum):   # parsed case-insensitively; anything else -> ValueError
    PROBLEM = "PROBLEM"; OK = "OK"; RESOLVED = "RESOLVED"; CLEARED = "CLEARED"; RECOVERED = "RECOVERED"

@dataclass(frozen=True)
class Alert:  # existing fields unchanged, plus:
    state: SourceState | None = None
    attributes: tuple[tuple[str, str], ...] = ()   # sorted by key; keys ^[a-z][a-z0-9_]{0,63}$, unique;
                                                    # values str (numbers converted with str()); max 32 pairs
    def attribute(self, name: str) -> str | None

@dataclass(frozen=True)
class Heartbeat:          # "the source is alive and polled this resource"; NOT an alert, never grouped
    country: str          # same validation as Alert
    resource_id: str
    source: str
    timestamp: datetime   # timezone-aware, stored UTC
    healthy: bool | None = None   # True = an explicit healthy check result (can confirm a recovery)

def heartbeat_from_dict(data: dict) -> Heartbeat
def load_heartbeats_json(path) -> list[Heartbeat]
```
- `Alert.to_dict()` and `alert_from_dict()` include `state` and `attributes`
  (as a JSON object) **only when set**. This keeps PR #1 output identical.
- `attributes` is a tuple so `Alert` stays hashable.

**`similarity.py` (extend, backward compatible)**
```python
@dataclass(frozen=True)
class Vocabulary:
    synonyms: Mapping[str, str]; noise_words: frozenset[str]
    recovery_phrases: tuple[Phrase, ...]; problem_phrases: tuple[Phrase, ...]
    conditions: tuple[ConditionDef, ...]; default_recovery_policy: RecoveryPolicy | None
    provenance: tuple[str, ...]          # e.g. ("BASE v1", "DICT-JO-MB v3 sha256:1a2b3c4d")
BASE_VOCABULARY: Vocabulary              # today's SYNONYMS / NOISE_WORDS + base phrases, no conditions
def condition_tokens(title, resource_id="", vocab: Vocabulary | None = None) -> frozenset[str]  # vocab None == BASE
def state_stripped_tokens(title, resource_id, vocab) -> frozenset[str]
```

**`reference.py` (new)**: the loader and validation for
[application-dictionary-schema.md](application-dictionary-schema.md) and
[application-dependency-model.md](application-dependency-model.md).
```python
class ReferenceError(ValueError): ...
CONDITION_CLASSES: Mapping[str, str]     # class -> default hint
@dataclass(frozen=True) class Phrase: text: str; match: str; sources: tuple[str, ...] = ()
@dataclass(frozen=True) class RecoveryPolicy: quiet_period: timedelta | None = None; expected_reporting_interval: timedelta | None = None
                                              confirmation_required: bool | None = None; require_source_liveness: bool | None = None
@dataclass(frozen=True) class ConditionDef: condition_id: str; name: str; condition_class: str; cause_hint: str
                                            match_tokens: tuple[frozenset[str], ...]; codes: tuple[str, ...]
                                            categories: tuple[Category, ...]; recovery_policy: RecoveryPolicy | None; hint_overridden: bool
@dataclass(frozen=True) class Dictionary: ...      # per schema, plus version, content_hash
@dataclass(frozen=True) class Application / BusinessService / Component / Dependency: ...
class Catalogue: ...                                # API in application-dependency-model.md section 6
@dataclass(frozen=True)
class ReferenceData:
    country: str
    catalogue: Catalogue | None
    dictionaries: Mapping[str, Dictionary]
    def vocabulary_for(self, resource_id: str) -> Vocabulary   # BASE + app dictionaries (sorted app id); cached
    def versions(self) -> tuple[str, ...]                      # sorted, for the report header
def load_reference(root: Path, country: str, *, allow_draft: bool = False) -> ReferenceData
def load_reference_dir(root: Path, *, allow_draft: bool = False) -> dict[str, ReferenceData]   # one per country directory
EMPTY_REFERENCE(country) -> ReferenceData   # no catalogue, BASE vocabulary only
```
Synthetic files go in `src/cmon/reference_data/JO/catalogue.json` and
`src/cmon/reference_data/JO/dictionaries/DICT-JO-MB.json`, with the content
in the two schema documents. Add them to `[tool.setuptools.package-data]`.

**`classify.py` (new)**
```python
class EventType(str, Enum): PROBLEM = "problem"; RECOVERY = "recovery"; UNCLASSIFIED = "unclassified"
@dataclass(frozen=True)
class Classification:
    alert_id: str
    event_type: EventType
    basis: str                 # "source_state" | "recovery_prefix" | "recovery_phrase" | "both_phrases" | "default"
    matched: str | None        # phrase or state value that decided it
    label: str                 # "OBSERVED" for source_state, else "DERIVED"
    condition_id: str | None
    condition_class: str       # "unknown" when no condition matched
    cause_hint: str            # "cause" | "symptom" | "neutral"
    condition_basis: str | None    # "code" | "tokens" | None
    pairing_tokens: frozenset[str]
    vocabulary: tuple[str, ...]    # provenance of the vocabulary used
def classify(alert: Alert, vocab: Vocabulary) -> Classification
def same_condition(a: Classification, b: Classification, threshold: float) -> tuple[bool, float]
    # condition_id equal when both set (score 1.0); else Jaccard(pairing_tokens) >= threshold
```

**`grouping.py` (extend)**
```python
@dataclass(frozen=True)
class GroupingConfig:
    window: timedelta = timedelta(minutes=5)
    similarity_threshold: float = 0.6
    recovery_link_horizon: timedelta = timedelta(hours=24)

@dataclass(frozen=True)
class AlertGroup:  # existing fields, plus:
    classifications: tuple[Classification, ...] = ()   # one per member, same order as `alerts`
    # existing: alerts (ALL members, problem + recovery), alert_ids, count (= all members)
    # new properties: problem_alerts, recovery_alerts, problem_count, recovery_count,
    #   duplicate_count (= max(problem_count - 1, 0)), is_recovery_only, condition_id, condition_class,
    #   problem_first_seen, problem_last_seen, has_unclassified
    # changed: max_severity, sources and lead_alert use problem alerts (all members if recovery-only)

def group_alerts(alerts, config=None, reference: Mapping[str, ReferenceData] | None = None) -> list[AlertGroup]
```

Recovery placement algorithm. This is the binding rule for R1.4, R1.13 and
R1.14:
1. Sort by `(timestamp, alert_id)`, as today. Classify each alert with
   `reference[country].vocabulary_for(resource_id)`, or BASE if there is no
   reference for that country.
2. `PROBLEM` and `UNCLASSIFIED` alerts use today's algorithm unchanged, against
   problem groups only, with tokens from the alert's vocabulary.
3. A `RECOVERY` alert R attaches to a problem group P with the same
   `(country, resource_id, category)` when all of these hold:
   - `P.problem_first_seen ≤ R.timestamp`;
   - `R.timestamp − P.problem_last_seen ≤ recovery_link_horizon`;
   - `same_condition(R, P's anchor)` holds.

   Among the matching groups, pick the one with the latest
   `problem_last_seen`, then the highest score, then the lowest anchor
   alert ID. Because processing is in time order, "latest" is the most
   recent problem window of that condition.
4. With no match, R goes to a **recovery-only group** for that key. It joins
   an existing recovery-only group whose first recovery is within `window` and
   matches the condition; otherwise it starts one. Problem alerts never join
   recovery-only groups.
5. `group_id`: `_group_id(key, problem alert IDs)` when the group has a problem
   alert. This is **unchanged from PR #1** and does not move when a recovery is
   attached. For a recovery-only group: `_group_id(key, ["recovery", *recovery IDs])`.
6. The invariant holds: every input alert ID is in exactly one group's
   `alert_ids`.

**`briefing.py` (minimal change)**
- `_decide` uses problem alerts only, for severity and corroborating sources.
- A recovery-only group gives `NO_ACTION`, rule 4, with the reason "Rule 4 -
  no problem alerts in this group (recovery only)."
- A group with recoveries adds the observation "N problem alerts, M recovery
  alerts; recoveries are not counted as duplicates."
- A recovery-only group adds "Recovery without a matching problem in this input."
- Concurrency observations use `problem_first_seen` and `problem_last_seen`.
- `render_text` prints `Count: 3 (2 problem, 1 recovery)` when there are
  recoveries.

**`lifecycle.py` (new)**
```python
class EpisodeState(str, Enum): DETECTED = "detected"; ONGOING = "ongoing"
                               RECOVERY_DETECTED = "recovery_detected"; RECOVERY_VALIDATED = "recovery_validated"
@dataclass(frozen=True)
class LifecycleConfig:
    quiet_period: timedelta = timedelta(minutes=15)            # sponsor decision 2
    expected_reporting_interval: timedelta = timedelta(minutes=5)
    silence_tolerance_factor: int = 2
    require_source_liveness: bool = True                       # sponsor correction (b)
    confirm_min_severity: Severity = Severity.CRITICAL         # D2 default
    confirm_criticalities: tuple[str, ...] = ("TIER1",)        # D2 default
    episode_gap: timedelta = timedelta(minutes=30)
    flap_threshold: int = 3                                    # D6 default
    flap_window: timedelta = timedelta(minutes=60)
@dataclass(frozen=True) class Transition: at: datetime; to_state: EpisodeState; cause: str; alert_id: str | None
@dataclass(frozen=True)
class EffectivePolicy: quiet_period: timedelta; expected_reporting_interval: timedelta
                       confirmation_required: bool; require_source_liveness: bool
                       provenance: tuple[tuple[str, str], ...]   # (field, "condition db_conn_pool_exhausted in DICT-JO-MB v3" | ... | "global")
@dataclass(frozen=True)
class Episode:
    episode_id: str            # "EP-" + sha256(country, resource_id, category, sorted group_ids)[:12]
    country: str; resource_id: str; category: Category; condition_id: str | None
    group_ids: tuple[str, ...]
    state: EpisodeState
    transitions: tuple[Transition, ...]       # includes "severity_changed" causes; flap recurrences
    flap_count: int; flapping: bool
    recovery_alert_ids: tuple[str, ...]; recovery_at: datetime | None; recovery_label: str | None
    policy: EffectivePolicy
    validated_at: datetime | None
    blockers: tuple[str, ...]                 # why not validated, plain text, each also an M5/M6/M3 item
def build_episodes(groups, heartbeats, reference, as_of: datetime, config=None) -> list[Episode]
```
Rules:
- Episodes chain the problem groups of one key with the same condition (by
  `same_condition` on the anchors), in `(problem_first_seen, group_id)`
  order. A group joins the latest episode of its condition if its
  `problem_first_seen − episode.last_event_at ≤ episode_gap`. Otherwise it
  starts a new episode. Every problem group is in exactly one episode.
  Recovery-only groups have no episode.
- Replay the episode's alerts in `(timestamp, alert_id)` order with the state
  machine in [architecture.md, section 3.3](architecture.md#33-problem-episode-lifecycle).
  `recovery_at` is the first recovery after the last problem.
- Validation is evaluated at `as_of` only, for state `RECOVERY_DETECTED`. All
  of these must hold, otherwise each failing one becomes a blocker:
  1. `as_of ≥ recovery_at + quiet_period`.
  2. Liveness, if required. For **every source that reported a problem in the
     episode**, there is a heartbeat or alert from that source on the same
     country and resource with timestamp in
     `[max(recovery_at, quiet_end − factor × expected_interval), as_of]`.
     Blocker text: "apm-agent last reported on jo-mb-pay-svc at 09:10".
  3. Confirmation, if required (`confirmation_required` true, or null with
     severity ≥ `confirm_min_severity`, or any application criticality in
     `confirm_criticalities`). Either a recovery alert in the episode from a
     source other than the first recovery's source, or a `Heartbeat(healthy=True)`
     on the same resource from another source, in `[recovery_at, as_of]`.

  `validated_at` = the latest of: quiet_end; for each required source, its
  earliest qualifying report; and the earliest confirmation time. All window
  bounds are inclusive.
- `as_of` defaults to the latest timestamp among alerts and heartbeats. A
  given `as_of` earlier than any alert raises `ValueError`, so no evidence is
  ignored. Heartbeats after `as_of` are ignored.
- Nothing is closed. `CLOSED` does not exist in Sprint 1 (R1.9, sponsor
  decision 3).

**`correlation.py` (new)**: implements
[correlation-strategy.md](correlation-strategy.md) sections 2–5 exactly.
```python
@dataclass(frozen=True) class ScoreWeights: deepest: int = 3; earliest: int = 2; cause_hint: int = 1
                                            symptom_hint: int = -1; corroboration: int = 1; top_severity: int = 1
@dataclass(frozen=True)
class CorrelationConfig: correlation_window: timedelta = timedelta(minutes=10); max_hops: int = 2
                         min_severity: Severity = Severity.WARNING; lead_tolerance: timedelta = timedelta(seconds=60)
                         weights: ScoreWeights = ScoreWeights(); explains_cap: int = 3
                         alternative_margin: int = 2; strong_margin: int = 3
                         max_situation_span: timedelta = timedelta(minutes=60)
@dataclass(frozen=True) class Link: group_a: str; group_b: str; path: tuple[Dependency, ...]   # empty path = same component
@dataclass(frozen=True) class Feature: code: str; points: int; text: str; label: str; refs: tuple[str, ...]
@dataclass(frozen=True)
class Candidate: resource_id: str; rank: int; score: int; features: tuple[Feature, ...]
                 explained: tuple[str, ...]; affected_providers: tuple[str, ...]; role: str
                 supporting: tuple[Statement, ...]; conflicting: tuple[Statement, ...]
@dataclass(frozen=True)
class Situation: situation_id: str; country: str; group_ids: tuple[str, ...]; links: tuple[Link, ...]
                 candidates: tuple[Candidate, ...]; confidence: str; mapped: bool; long_running: bool
def build_situations(groups, episodes, reference: ReferenceData, config=None) -> list[Situation]  # one country
```

**`intelligence.py` (new)**: assembly, explanation, missing information
and the report.
```python
class Label(str, Enum): OBSERVED = "OBSERVED"; DERIVED = "DERIVED"; INFERRED = "INFERRED"; UNKNOWN = "UNKNOWN"
@dataclass(frozen=True) class Statement: label: Label; text: str; refs: tuple[str, ...]   # refs: alert IDs, "Rule 1", "catalogue JO v3", ...
@dataclass(frozen=True)
class SituationAssessment:
    situation: Situation
    recommendation: Recommendation             # strongest member group recommendation (Rules 1-4)
    what_happened: tuple[Statement, ...]
    affected_applications: tuple[Statement, ...]
    root_cause: tuple[Statement, ...]          # heading + confidence + one per candidate
    supporting: tuple[Statement, ...]; conflicting: tuple[Statement, ...]
    recovery: tuple[Statement, ...]            # one per episode: state, basis, policy, blockers
    customer_impact: Statement                 # UNKNOWN unless evidence field present
    recommendation_explanation: tuple[Statement, ...]   # rule(s) fired, why not lower, suggested contacts
    missing_information: tuple[Statement, ...] # M1..M8
    review_tier: ReviewTier; tier_reasons: tuple[Statement, ...]
@dataclass(frozen=True)
class IntelligenceReport:
    as_of: datetime; environment: str          # always "synthetic" in this repository
    reference_versions: tuple[str, ...]; configs: Mapping[str, str]
    groups: tuple[AlertGroup, ...]; briefing: Briefing; episodes: tuple[Episode, ...]
    assessments: tuple[SituationAssessment, ...]
    totals: Mapping[str, int]  # alerts, problem_alerts, recovery_alerts, groups, duplicate_problem_alerts,
                               # situations, call_groups, call_situations
def analyse(alerts, heartbeats=(), reference: Mapping[str, ReferenceData] | None = None, as_of=None, *,
            grouping=None, briefing=None, lifecycle=None, correlation=None) -> IntelligenceReport
def render_report_text(report) -> str
def report_to_dict(report) -> dict              # JSON-safe, used by the web app and preview
```
- `analyse` partitions alerts and heartbeats by country first (sorted country
  codes), runs every stage per country with that country's `ReferenceData`,
  then concatenates the results. Every stage asserts that its inputs are in a
  single country (R10.1).
- Situation recommendation: the strongest member group recommendation. The
  explanation names the rule, the group and the alert IDs that drove it.
- Suggested contacts (INFERRED), only when the recommendation is CALL: the
  `owner_team` and `oncall_ref` of the leading candidate, then of each
  alternative, de-duplicated by `oncall_ref`. The text always says "suggested;
  CMON sends nothing". For an unmapped situation: "no owner in catalogue".
- The totals header always carries "synthetic test result".

**`review.py` (new)**: tiers computed and displayed in Sprint 1, enforced in
Sprint 2.
```python
class ReviewTier(str, Enum): A = "A"; B = "B"; C = "C"
def conflict_signals(groups, episodes, situation, reference) -> tuple[Statement, ...]   # signals 1-5; 6 needs feedback (Sprint 3)
def group_tier(item: GroupBriefing, episode, situation, reference, lifecycle_cfg) -> tuple[ReviewTier, tuple[Statement, ...]]
def situation_tier(...) -> tuple[ReviewTier, tuple[Statement, ...]]   # max over groups, plus situation-level reasons
```

| Tier | Rule (first match: C, then A, else B) |
|---|---|
| C | Any of: a CRITICAL problem alert · recommendation CALL · any conflict signal 1–5 · criticality TIER1 or UNKNOWN with max problem severity ≥ MAJOR · flapping · customer-impact evidence present · long-running situation |
| A | All of: max problem severity ≤ WARNING (sponsor decision 5) · recommendation MONITOR or NO ACTION · single-group situation · one condition and severity spread ≤ 1 · component mapped, criticality known and not TIER1 · no UNCLASSIFIED alert · no recovery-only group · no conflict signal |
| B | Everything else |

The tier reasons list every rule that matched, with alert IDs, for example
"Tier C: CRITICAL alert MB-005 on jo-mb-db01".

**`mobile_scenario.py` (new)** and **`mobile_demo.py` (new)**
```python
MOBILE_AS_OF: datetime                       # 2026-01-15 09:40:00 UTC
def mobile_alerts(variant: str = "base") -> list[Alert]          # "base" | "V1" | "V2"  (section 6)
def mobile_heartbeats() -> list[Heartbeat]
def mobile_reference() -> dict[str, ReferenceData]               # loads package data
# python -m cmon.mobile_demo [--variant base|V1|V2] [--json]
```
The scenario module contains inputs only. **No expected root cause, score or
role may appear anywhere in `src/`.** QA greps for this (R8.6).

**Web app (`server.py`, `index.html`)**
- Add `--dataset mobile`. `make_store` passes the reference to `group_alerts`.
  For `mobile`, `to_state()` gains `"intelligence": report_to_dict(report)`.
- `index.html` adds a **read-only** "Situations" panel: recommendation, tier
  and reasons, candidates table with feature points, supporting and conflicting
  evidence, recovery states, missing information and customer impact. Each
  statement has a coloured label badge. The panel only renders precomputed
  data, so no logic is duplicated in JavaScript, and the server and preview
  show identical content.
- Existing datasets render exactly as before.

### 5.2 Invariants the builder must keep, with tests

| Invariant | How it is preserved | Test |
|---|---|---|
| Every input alert ID in exactly one group | Recovery placement step 6 | Property test over the mobile scenario, shift and 20 synthetic seeds |
| Every group in exactly one situation; every problem group in exactly one episode | Union-find over all groups; episode chaining | Same property test |
| No group, episode, link or situation spans two countries | Country partition first; stage assertions; catalogue per country | V5, and the existing JO/IQ demo |
| Deterministic | Time-ordered processing; explicit `as_of`; every collection sorted before output; SHA-256 IDs; no wall-clock reads in the core | V4: 20 shuffles, byte-identical `render_report_text` and `report_to_dict` |
| PR #1 behaviour without recoveries or reference data | BASE vocabulary equals today's constants; group IDs exclude recoveries | Existing test suite unchanged. Any test that encoded G1 (recovery counted as duplicate) is updated, and the PR description says so. |
| No network, no LLM | Standard library only; no socket use | QA-FAC-05 extended to `analyse` and `render_report_text` |
| Customer impact UNKNOWN unless an evidence field is present | Only `customer_impact_evidence_fields` on problem alerts of the application's components count | QA-FAC-02 and QA-FAC-03 on the mobile scenario |

### 5.3 Acceptance criteria per module

The criteria are in [requirements.md](requirements.md). R1.11 onward and R7–R10
were added in v2 and are pending BA review.

| Module | Criteria |
|---|---|
| models | R1.1, R4.3 (attributes), R1.11 (heartbeats) |
| reference | R7.1–R7.5, R4.1, R4.2, R10.2 |
| classify, similarity | R1.1–R1.3, R7.6, R7.7 |
| grouping | R1.4, R1.5, R1.10, R1.13, R1.14 |
| briefing | R1.5, R9.1 |
| lifecycle | R1.6 (computed, not persisted), R1.7, R1.8, R1.11, R1.12, R1.15 |
| correlation | R4.7, R8.1–R8.8 |
| intelligence | R3.6, R3.7, R4.3, R4.4, R4.6, R9.2–R9.7, R10.1 |
| review | R3.1, R3.4 (signals 1–5), R3.9, R3.10 (computed only) |
| mobile scenario, demo, web | R9.7 (the nine demonstration points) |

## 6. Demonstration scenario: synthetic mobile banking

Date 2026-01-15, times UTC. All names are invented. The catalogue and
dictionary are in the two schema documents.

### 6.1 Alerts (24)

| ID | Time | Country | Resource | Category | Source | Severity | Title | Extra |
|---|---|---|---|---|---|---|---|---|
| MB-001 | 09:00:00 | JO | jo-dc1-san02 | storage | storage-mon | MAJOR | Volume latency high | |
| MB-021 | 09:00:30 | IQ | iq-dc1-san02 | storage | storage-mon | MAJOR | Volume latency high | |
| MB-020 | 09:01:00 | JO | jo-mb-gw01 | middleware | gw-monitor | INFO | TLS certificate expiring | |
| MB-002 | 09:01:30 | JO | jo-mb-dbhost01 | server | os-agent | WARNING | CPU iowait high | |
| MB-003 | 09:02:00 | JO | jo-dc1-san02 | storage | storage-mon | MAJOR | Storage volume latency above 40 ms | |
| MB-004 | 09:02:00 | JO | jo-batch-srv07 | server | os-agent | WARNING | High CPU usage | |
| MB-005 | 09:03:00 | JO | jo-mb-db01 | database | db-monitor | CRITICAL | Database connection pool exhausted | |
| MB-006 | 09:03:00 | JO | jo-dc1-sw03 | network | snmp-poller | MINOR | Packet loss high | |
| MB-007 | 09:03:00 | JO | jo-batch-srv07 | server | os-agent | WARNING | CPU utilization above 92% | |
| MB-008 | 09:03:30 | JO | jo-mb-db01 | database | apm-agent | MAJOR | DB connection pool exhausted | |
| MB-009 | 09:03:30 | JO | jo-mb-dbhost01 | server | os-agent | WARNING | High CPU iowait | |
| MB-010 | 09:04:00 | JO | jo-mb-db01 | database | db-monitor | CRITICAL | DB conn pool full | |
| MB-011 | 09:04:00 | JO | jo-mb-pay-svc | application | service-mesh | MAJOR | HTTP 5xx error rate high | |
| MB-012 | 09:04:00 | JO | jo-mb-lb09 | network | lb-monitor | WARNING | Pool member down | (not in catalogue) |
| MB-013 | 09:04:30 | JO | jo-mb-pay-svc | application | apm-agent | MAJOR | High HTTP 5xx errors | |
| MB-014 | 09:04:30 | JO | jo-mb-auth-svc | application | apm-agent | MAJOR | Login response time high | |
| MB-015 | 09:05:00 | JO | jo-mb-pay-svc | application | service-mesh | MAJOR | HTTP 5xx error rate high | |
| MB-016 | 09:05:00 | JO | jo-mb-gw01 | middleware | gw-monitor | MAJOR | Upstream 5xx errors high | |
| MB-017 | 09:05:30 | JO | jo-dc1-sw03 | network | snmp-poller | MINOR | High packet loss | |
| MB-018 | 09:06:00 | JO | jo-mb-auth-svc | application | apm-agent | MAJOR | Login response time above 3000 ms | |
| MB-019 | 09:06:30 | JO | jo-mb-gw01 | middleware | gw-monitor | MAJOR | High upstream 5xx errors | |
| MB-022 | 09:18:00 | JO | jo-dc1-san02 | storage | storage-mon | INFO | Volume latency back to normal | state `OK` |
| MB-023 | 09:21:00 | JO | jo-mb-db01 | database | db-monitor | INFO | Connection pool usage normal | |
| MB-024 | 09:22:00 | JO | jo-mb-pay-svc | application | service-mesh | INFO | HTTP 5xx error rate recovered | |

Variants: V1 removes MB-001, MB-003 and MB-022. V2 moves MB-001 to 09:08:00
and MB-003 to 09:10:00.

### 6.2 Heartbeats

Every 5 minutes from 09:05 to 09:40 inclusive, unless stated:

| Source | Resource (JO) | Notes |
|---|---|---|
| storage-mon | jo-dc1-san02 | |
| os-agent | jo-mb-dbhost01, jo-batch-srv07 | |
| db-monitor | jo-mb-db01 | |
| apm-agent | jo-mb-db01 | **one** heartbeat only, 09:32, `healthy: true` |
| service-mesh | jo-mb-pay-svc, jo-mb-auth-svc | |
| apm-agent | jo-mb-pay-svc | 09:05 and 09:10 only (the source then goes silent) |
| apm-agent | jo-mb-auth-svc | |
| gw-monitor | jo-mb-gw01 | |
| snmp-poller | jo-dc1-sw03 | |

There are none for jo-mb-cache01, jo-mb-lb09 or IQ. `as_of` = 09:40:00.

### 6.3 Expected results (to be confirmed by QA from its own run)

| Demonstration point | Expected |
|---|---|
| 1 Groups repeats | 24 alerts → 11 groups (21 problem alerts, 3 recovery). 10 duplicate problem alerts. Example: MB-005, MB-008 and MB-010 form one group from 2 sources. |
| 2 Correlates across sources | 5 situations. S1 (JO) links 7 groups from storage, OS, database, microservices, APM, gateway and network sources. Batch CPU, the INFO certificate notice, the unmapped jo-mb-lb09 and the IQ alert are each separate situations. |
| 3 Maps to the application | S1 → APP-JO-MB "Mobile Banking (synthetic)", TIER1, customer-facing, BS-JO-MOBILE. jo-dc1-san02 also maps to APP-JO-HR (TIER3). That is conflict signal 5. All INFERRED, citing catalogue JO v3. |
| 4 Symptoms and probable cause | Ranking table in [correlation-strategy.md, section 8](correlation-strategy.md#8-worked-example-the-synthetic-mobile-banking-scenario): san02 leading (7), db01 and sw03 alternatives, dbhost01, pay-svc, auth-svc and gw01 probable symptoms. Wording: moderate rule support. |
| 5 Supporting and conflicting evidence | As listed in correlation-strategy section 8 |
| 6 Recommends | S1 CALL ADMINISTRATOR (Rule 1 on the db01 group, MB-005; Rule 2 on the pay-svc group). Batch MONITOR. Certificate NO ACTION. lb09 MONITOR. IQ MONITOR. Per-group view: 2 CALL groups. Situation view: 1 call (synthetic test result). |
| 7 Explains | The rule and alert IDs; why not MONITOR (CRITICAL ≥ threshold); suggested first contact oncall-jo-storage (Storage Team), then oncall-jo-dba, then oncall-jo-network, all INFERRED; "CMON sends nothing" |
| 8 Missing information | M1 jo-mb-lb09 unmapped and concurrent · M2 jo-mb-cache01 has no monitoring data · M3 apm-agent silent on jo-mb-pay-svc since 09:10 · M4 customer impact UNKNOWN (no business_txn_failure_rate or journey_probe_failed) · M5 no recovery event for dbhost01, auth-svc, gw01 and sw03 · M6 san02 and pay-svc recoveries need confirmation. Batch situation: M7 (no dictionary). |
| 9 Links recovery to problem | MB-022 → san02 group, RECOVERY_DETECTED (OBSERVED, state OK), blocked: confirmation needed (TIER1). MB-023 → db01 group (DERIVED via condition db_conn_pool_exhausted), **RECOVERY_VALIDATED at 09:32** (10-min condition policy, quiet end 09:31; db-monitor alive from 09:25; apm-agent healthy at 09:32 gives both liveness and confirmation). MB-024 → pay-svc group, RECOVERY_DETECTED, blocked: apm-agent silent, and no confirmation. Nothing is closed. |
| Review tiers | S1 tier C (CRITICAL MB-005; CALL; TIER1 at MAJOR+; conflict signals 3 and 5). Batch tier A. Certificate tier B (TIER1 application). lb09 tier B (criticality UNKNOWN below MAJOR). IQ tier C (criticality UNKNOWN at MAJOR, D4 default). |
