# Delivery plan and builder handoff (v2.1)

Package v2.1, after the sponsor decision and the independent BA and QA
reviews. Owner: Architect. This file is the **binding handoff** for Dev-1 and
Dev-2. Where it differs from architecture.md, this file wins. Report any
conflict to the Architect.

## 1. Scope of this delivery (coordinator decision, recorded on the project board)

Everything below is in the **current delivery**. It is split into two
increments within it. Nothing is deferred to later sprints except the items in
section 1.2.

| Item | Sponsor basis | Increment | Package |
|---|---|---|---|
| Append-only decision history (ledger; fixes G2) | approved scope, decision 4 | 1 (in progress) | Dev-1 |
| Recovery classification and episode lifecycle with recovery evidence (fixes G1) | decisions 1–3, correction (b) | 1 | Dev-1 |
| Evidence labels: labels infrastructure, label rule | approved scope | 1 | Dev-1 (infrastructure), both (use) |
| Application catalogue, dictionaries, source registry, policies: loaders and validation | brought forward | 1 | Dev-2 |
| Dependency mapping (graph API, cycles) | brought forward | 1 | Dev-2 |
| Cross-source correlation and root-cause ranking | brought forward | 1 | Dev-2 |
| Risk-based review: tiers **and enforcement** (group review for eligible cases) | decision 5 | 2 | Dev-1 |
| Explainable situation recommendation and missing information | brought forward | 2 | Dev-2 |
| Baseline measurement (the instrument, environment-tagged) | approved scope | 2 | Dev-1 |
| Demonstration scenario, demo CLI, read-only Situations view, updated mobile preview | required demonstration | 2 | Dev-2 |

### 1.2 Out of this delivery
Knowledge retrieval (K1), feedback capture, SLM evaluation and the production
track. Closure as an incident-management feature is also out (BA-10): the CMON
record ends at "Decision approved", plus an optional, logged "follow-up
complete" with an external ticket reference.

Display defaults that are pending a decision are labelled in the output:
suggested contacts "(pending D17)", scoring weights "(pending D18)", and tier A
rules "(pending D3 confirmation)".

## 2. Team, sequencing and parallelism

```mermaid
flowchart LR
  subgraph D1[Dev-1]
    L0[Ledger B-01<br/>in progress] --> A1[I-1 labels, I-3 models]
    A1 --> A2[classify, grouping<br/>recovery groups]
    A2 --> A3[lifecycle + recovery evidence]
    A3 --> A4[review tiers + enforcement<br/>workflow, JS mirror]
    A4 --> A5[metrics / baseline]
  end
  subgraph D2[Dev-2]
    B1[I-2 vocabulary + similarity] --> B2[reference loaders + data<br/>catalogue, dicts, sources, policies]
    B2 --> B3[correlation + ranking]
    B3 --> B4[intelligence report,<br/>explanation, missing info]
    B4 --> B5[scenario files, demo CLI,<br/>Situations view]
  end
  B1 -. vocabulary interface .-> A2
  B2 -. ReferenceData interface .-> A3
  A3 -. Episode interface .-> B3
  A4 -. compute_tier .-> B4
  B4 -. CountryReport .-> A4
  QA[QA: tests from inputs + oracle] -.-> B5
  BA[Abd W6: final criteria wording] -.-> A4
```

Day-1 deliverables unblock the other developer:
- **Dev-1** delivers `labels.py`, and the `models.py` extension (`state`,
  `attributes`, `Heartbeat`).
- **Dev-2** delivers `vocabulary.py`, and `similarity.condition_tokens(..., vocab)`
  with `BASE_VOCABULARY`.

Each developer then codes against the interfaces in section 3, with stubs,
until the real module lands. Integration is daily on the branch.

## 3. Interfaces between the packages (binding)

All dataclasses are `frozen=True`. All collections are tuples, sorted as
stated. Times are UTC-aware `datetime`.

**I-1 `cmon/labels.py` (Dev-1)**
```python
class Label(str, Enum): OBSERVED = "OBSERVED"; DERIVED = "DERIVED"; INFERRED = "INFERRED"; UNKNOWN = "UNKNOWN"
OPERATOR_TEXT: Mapping[Label, str]   # "Seen in alerts", "Calculated by rule", "Inferred, not confirmed", "Unknown" (BA-20)
@dataclass(frozen=True)
class Statement:
    label: Label
    text: str
    refs: tuple[str, ...] = ()       # alert IDs, "Rule 1", "XA-CAT-1", "DICT-XA-MB v1", "POL-GLOBAL v1", heartbeat refs
    code: str = ""                    # e.g. "F1", "C4", "M3", "RULE1", "TIER", "SENS"
```
The label rule is correlation-strategy.md section 8.

**I-2 `cmon/vocabulary.py` and `cmon/similarity.py` (Dev-2)**
```python
@dataclass(frozen=True) class Phrase: text: str; match: str; sources: tuple[str, ...] = ()   # match "tokens" | "prefix"
@dataclass(frozen=True) class ConditionDef: condition_id: str; name: str; condition_class: str; cause_hint: str
                                            match_tokens: tuple[frozenset[str], ...]; codes: tuple[str, ...]
                                            categories: tuple[Category, ...]; hint_overridden: bool; source_ref: str   # "DICT-XA-MB v1"
@dataclass(frozen=True)
class Vocabulary:
    synonyms: Mapping[str, str]; noise_words: frozenset[str]
    recovery_phrases: tuple[Phrase, ...]; problem_phrases: tuple[Phrase, ...]; negation_phrases: tuple[Phrase, ...]
    conditions: tuple[ConditionDef, ...]
    has_application_dictionary: bool
    provenance: tuple[str, ...]                    # ("BASE v1", "DICT-XA-MB v1 sha256:…")
    def match_condition(self, stripped: frozenset[str], category: Category, code: str | None) -> tuple[ConditionDef | None, str | None]
        # basis "code" | "tokens" | None; code first, then largest matching pattern, then lowest condition_id
BASE_VOCABULARY: Vocabulary   # today's SYNONYMS / NOISE_WORDS; base phrases (dictionary schema section 6); negation: not, no, never, unable, cannot, failed to, still not
# similarity.py
def raw_tokens(title: str, resource_id: str = "") -> tuple[str, ...]     # [a-z]+ in order, whole-word resource ID removed
def condition_tokens(title: str, resource_id: str = "", vocab: Vocabulary | None = None) -> frozenset[str]   # None == BASE; PR #1 identical
def state_stripped_tokens(title: str, resource_id: str, vocab: Vocabulary) -> frozenset[str]   # dictionary schema section 6 step 3
```

**I-3 `cmon/models.py` (Dev-1)**
```python
class SourceState(str, Enum): PROBLEM; OK; RESOLVED; CLEARED; RECOVERED   # parsed case-insensitively; others -> ValueError
@dataclass(frozen=True)
class Alert:          # existing fields, plus
    state: SourceState | None = None
    attributes: tuple[tuple[str, str], ...] = ()    # sorted, unique keys ^[a-z][a-z0-9_]{0,63}$, ≤ 32 pairs
    def attribute(self, name: str) -> str | None
@dataclass(frozen=True)
class Heartbeat: country: str; resource_id: str; source: str; timestamp: datetime
                 healthy: bool | None = None; condition_id: str | None = None   # condition_id: scope of a health check (QA-D-29)
def load_heartbeats_json(path) -> list[Heartbeat]
```
`to_dict` emits `state` and `attributes` only when they are set, so PR #1
output is unchanged.

**I-4 `cmon/reference.py` (Dev-2)**
```python
@dataclass(frozen=True) class SourceInfo: source_id: str; expected_reporting_interval: timedelta | None; stateless: bool
@dataclass(frozen=True)
class EffectivePolicy:
    quiet_period: timedelta
    confirmation_required: bool
    generic_check_confirms: bool
    policy_refs: tuple[str, ...]                     # ("POL-XA-MB v1", "POL-GLOBAL v1")
    provenance: tuple[tuple[str, str], ...]         # (field, "POL-XA-MB-5XX v1 (condition)" | "... (application)" | "... (global)")
class ReferenceData:                                 # one country, immutable; caches keyed (country, resource_id)
    country: str
    catalogue: Catalogue | None                      # API in application-dependency-model.md section 6
    def vocabulary_for(self, resource_id: str) -> Vocabulary
    def source(self, source_id: str) -> SourceInfo | None
    def resolve_policy(self, resource_id: str, condition_id: str | None, max_severity: Severity) -> EffectivePolicy
    def effective_criticality(self, resource_id: str) -> str   # max over own apps AND transitive dependants' apps; "UNKNOWN" if unmapped
    def versions(self) -> tuple[str, ...]
def load_reference_dir(root: Path, *, allow_draft: bool = False) -> dict[str, ReferenceData]
def empty_reference(country: str) -> ReferenceData   # BASE vocabulary, global policy only
```
Policy resolution (QA-D-9, BA-06):
1. For **each** application of the component, resolve field by field:
   condition policy (application + condition), then application policy, then
   the global policy.
2. Take the strictest value across applications: the longest quiet period,
   and confirmation required if any requires it.
3. An unmapped component uses the global policy.

`confirmation_required` is true when any of these holds:
- the resolved policy's flag is set;
- `max_severity ≥` the policy's `confirmation_min_severity` (POL-GLOBAL:
  CRITICAL);
- the component is unmapped (criticality UNKNOWN) and `max_severity ≥ MAJOR`.
  This applies D4 consistently (QA-D-25).

TIER1 no longer requires confirmation by default. An application policy may
require it (open decision D2, default changed in v2.1).

**I-5 `cmon/classify.py` (Dev-1)**
```python
class EventType(str, Enum): PROBLEM = "problem"; RECOVERY = "recovery"; UNCLASSIFIED = "unclassified"
@dataclass(frozen=True) class ClassifyConfig: recovery_severity_ceiling: Severity = Severity.INFO
@dataclass(frozen=True)
class Classification:
    alert_id: str; event_type: EventType
    basis: str          # "source_state" | "recovery_prefix" | "recovery_phrase" | "both_phrases" | "negated" | "severity_guard" | "default"
    matched: str | None; label: Label
    condition_id: str | None; condition_class: str; cause_hint: str; condition_basis: str | None
    pairing_tokens: frozenset[str]; vocabulary: tuple[str, ...]
def classify(alert: Alert, vocab: Vocabulary, config: ClassifyConfig | None = None) -> Classification
def same_condition(a: Classification, b: Classification, threshold: float) -> tuple[bool, float, str]
    # both condition_ids set: equal -> (True, 1.0, "condition"), else (False, 0, "condition") with no fallback
    # otherwise Jaccard(pairing_tokens) >= threshold -> "tokens"; both token sets empty -> (True, 0.0, "key_only")
```
Classification order:
1. A source `state` field decides: OK, RESOLVED, CLEARED or RECOVERED gives
   RECOVERY; PROBLEM gives PROBLEM. Label OBSERVED.
2. Otherwise, if a recovery prefix or token phrase matches:
   - with a negation phrase anywhere in the title → UNCLASSIFIED, basis
     `negated` (QA-D-01a);
   - with severity above `recovery_severity_ceiling` → UNCLASSIFIED, basis
     `severity_guard` (QA-D-01b);
   - with a token recovery phrase and a problem phrase → UNCLASSIFIED;
   - otherwise RECOVERY (DERIVED).
3. Otherwise PROBLEM. UNCLASSIFIED alerts are grouped and decided as PROBLEM,
   and flagged.

**I-6 `cmon/grouping.py` (Dev-1)**
```python
@dataclass(frozen=True)
class GroupingConfig: window: timedelta = timedelta(minutes=5); similarity_threshold: float = 0.6
                      recovery_link_horizon: timedelta = timedelta(hours=24)       # > 0, validated
@dataclass(frozen=True)
class AlertGroup:  # existing fields, plus:
    kind: str = "problem"                            # "problem" | "recovery"
    classifications: tuple[Classification, ...] = () # aligned with `alerts`
    linked_group_id: str | None = None               # recovery groups: the problem group they recover
    link_basis: str | None = None                    # "condition" | "tokens" | "key_only" | None
    # properties: condition_id, condition_class, has_unclassified, problem_first_seen, problem_last_seen
def group_alerts(alerts, config=None, reference: Mapping[str, ReferenceData] | None = None) -> list[AlertGroup]
```
Binding algorithm (BA-07 REC-8 adopted: recoveries **never** join problem
groups):
1. Sort by `(timestamp, alert_id)`. Classify with that country's vocabulary,
   or BASE.
2. PROBLEM and UNCLASSIFIED alerts use PR #1's algorithm unchanged, so problem
   groups and their IDs are unchanged.
3. A RECOVERY alert R links to the problem group P on the same key with
   `P.problem_first_seen ≤ R.ts`, `R.ts − P.problem_last_seen ≤ horizon`
   (inclusive) and `same_condition(R, anchor(P))`. Pick the latest
   `problem_last_seen`, then the higher score, then the lower anchor ID.
4. R joins an existing recovery group with the same `linked_group_id`. For
   unlinked recoveries: the same key, the same condition, and the first
   recovery within `window`. Otherwise R starts a recovery group.
5. Recovery group ID = `"grp-" + sha256("recovery-group\x1f" + country + "\x1f" + resource + "\x1f" + category + "\x1f" + "\x1f".join(sorted(ids)))[:16]`.
   It uses a distinct hash domain (QA-D-34b).
6. Invariant: every input alert ID is in exactly one group.

`group.count` keeps meaning "all members". The briefing and the report show
problem and recovery counts separately.

**I-7 `cmon/lifecycle.py` (Dev-1)**
```python
class EpisodeState(str, Enum): DETECTED; ONGOING; RECOVERY_DETECTED; RECOVERY_VALIDATED
@dataclass(frozen=True)
class LifecycleConfig: episode_gap: timedelta = timedelta(minutes=30); silence_factor: int = 2
                       flap_threshold_cycles: int = 3; flap_window: timedelta = timedelta(minutes=60)
@dataclass(frozen=True) class Transition: at: datetime; to_state: EpisodeState; cause: str; alert_id: str | None
@dataclass(frozen=True)
class Episode:
    episode_id: str                       # "EP-" + sha256(country, resource, category, sorted problem group_ids)[:12]
    country: str; resource_id: str; category: Category; condition_id: str | None
    problem_group_ids: tuple[str, ...]; recovery_group_ids: tuple[str, ...]
    problem_sources: tuple[str, ...]; first_problem_at: datetime; last_problem_at: datetime; last_event_at: datetime
    max_severity: Severity
    state: EpisodeState; transitions: tuple[Transition, ...]
    recovery_at: datetime | None; recovery_alert_ids: tuple[str, ...]
    flap_count: int; flapping: bool
    policy: EffectivePolicy
    validated_at: datetime | None
    blockers: tuple[Statement, ...]       # UNKNOWN statements (become M6)
    unhealthy_checks: tuple[Statement, ...]   # feed conflict signal 4
    uncleared_sources: tuple[str, ...]        # feed conflict signal 4
def build_episodes(groups, heartbeats, reference: ReferenceData, as_of: datetime, config=None) -> list[Episode]  # one country
```
Binding rules (BA-05, QA-D-02 to QA-D-05, QA-D-08):
- **Chaining.** Problem groups of one key with `same_condition` anchors, in
  `(problem_first_seen, group_id)` order, chain while
  `group.problem_first_seen − episode.last_event_at ≤ episode_gap`.
  `last_event_at` is the latest problem or linked recovery alert.
- **Replay.** Replay problem and linked recovery alerts in
  `(timestamp, alert_id)` order with the architecture section 3.3 state
  machine. `recovery_at` is the first recovery after the last problem.
  A problem after a recovery adds 1 to `flap_count`; the field keeps that
  meaning. **Flapping (W5b, aligned with R1.20):**
  - a *cycle* is a completed problem run followed by a linked recovery,
    counted once, at its first recovery alert;
  - a run that has not recovered is not a cycle;
  - `flapping` is true when the cycles whose recovery time falls in
    `[as_of − flap_window, as_of]` (inclusive) number at least
    `flap_threshold_cycles` (3), counted over all episodes of the same key and
    condition.

  Example: P-R-P-R-P has 2 cycles, so it is not flapping (it is tier C
  anyway, through conflict signal 2). The earlier wording "(recurrences + 1)"
  is withdrawn.
- **Reports of source s on resource r** = heartbeats `(country, r, s)` with
  `healthy ≠ False` and `ts ≤ as_of`, plus alerts from s on r with
  `ts ≤ as_of` that are **not members of this episode**. The recovery alert
  itself never counts as liveness.
- **Validation at `as_of`, for RECOVERY_DETECTED.** Each failure becomes a
  blocker:
  - **V1 quiet:** `as_of ≥ recovery_at + quiet_period`.
  - **V2 monitoring availability.** For every s in `problem_sources`: s has an
    expected interval in the registry (else "monitoring availability UNKNOWN
    for s"); with `g = silence_factor × interval`:
    - (a) coverage: the gaps between consecutive points of
      `[recovery_at] + reports in (recovery_at, quiet_end] + [quiet_end]` are
      all ≤ g;
    - (b) at least one report in `(recovery_at, as_of]`;
    - (c) current: the latest report ≥ `as_of − g`. This is anchored at
      `as_of` (QA-D-02).

    Failure text: "s not reporting since S (expected every I)".
  - **V3 clearing.** Every s in `problem_sources` has a linked recovery alert
    after the last problem, or a `healthy=True` heartbeat on r in
    `(recovery_at, as_of]`, or is registered `stateless` (QA-D-05).
  - **V4 no unhealthy check.** There is no heartbeat with `healthy=False` on r
    from any source in `(recovery_at, as_of]`. If there is one, it is also
    recorded in `unhealthy_checks` (QA-D-04). It does not count as a
    recurrence.
  - **V5 confirmation, if required.** Either a linked recovery alert from a
    source other than the first recovery's source, at or after `recovery_at`;
    or a `healthy=True` heartbeat on r from another source in
    `[recovery_at, as_of]`, whose `condition_id` equals the episode's, or is
    null when the policy has `generic_check_confirms`.

  `validated_at = max(quiet_end, the earliest confirmation time if required)`.
- A **flapping** episode is never shown as validated without the word
  "flapping" next to it.
- `as_of` is **per country** (QA-D-10). `analyse` rejects an `as_of` earlier
  than the latest alert of that country. Heartbeats after `as_of` are ignored,
  and the report notes how many (QA-D-26).

**I-8 `cmon/briefing.py` (Dev-1)**
```python
def decide_alerts(alerts: Sequence[Alert], cfg: BriefingConfig, severity_cap: Severity | None = None) -> tuple[Recommendation, int, str]
    # Rules 1-4 on the given (problem) alerts; severity_cap lets Dev-2 compute counterfactuals ("without a CRITICAL alert")
def build_briefing(groups, config=None) -> Briefing   # problem groups use problem alerts; recovery groups -> NO_ACTION, rule 4,
                                                       # reason "no problem alerts in this group (recovery only)", excluded from counts
```

**I-9 `cmon/correlation.py` (Dev-2)**
```python
@dataclass(frozen=True) class Link: episode_a: str; episode_b: str; path: tuple[Dependency, ...]; catalogue_ref: str
@dataclass(frozen=True) class Feature: code: str; points: int; statement: Statement
@dataclass(frozen=True)
class Candidate: resource_id: str; rank: int; score: int; features: tuple[Feature, ...]
                 explained: tuple[str, ...]; affected_providers: tuple[str, ...]; role: str
                 supporting: tuple[Statement, ...]; conflicting: tuple[Statement, ...]
@dataclass(frozen=True)
class Situation: situation_id: str; situation_key: str; country: str
                 group_ids: tuple[str, ...]; episode_ids: tuple[str, ...]; links: tuple[Link, ...]
                 candidates: tuple[Candidate, ...]; confidence: Statement; sensitivity: Statement | None
                 mapped: bool; long_running: bool; shared_infrastructure: Statement | None
def build_situations(groups, episodes, reference: ReferenceData, as_of: datetime, config=None) -> list[Situation]
```

**I-10 `cmon/review.py` (Dev-1)**
```python
class ReviewTier(str, Enum): A = "A"; B = "B"; C = "C"   # operator text: "Quick review" / "Key-evidence review" / "Full review"
@dataclass(frozen=True)
class TierInput:                       # built by Dev-2 (intelligence.py)
    country: str; situation_key: str
    groups: tuple[AlertGroup, ...]; episodes: tuple[Episode, ...]
    recommendation: Recommendation; group_recommendations: Mapping[str, Recommendation]
    effective_criticality: str          # max over components of the situation; "UNKNOWN" if any unmapped
    mapped: bool; single_episode: bool; all_conditions_matched: bool
    mixed_criticality_components: tuple[str, ...]   # components whose own group >= MAJOR and apps differ (QA-D-16)
    missing_codes: frozenset[str]       # M-codes present in the situation
    customer_impact_observed: bool; long_running: bool; shared_infrastructure: bool
@dataclass(frozen=True) class ReviewConfig: tier_a_max_severity: Severity = Severity.WARNING; burst_threshold: int = 20
def conflict_signals(ti: TierInput) -> tuple[Statement, ...]
def compute_tier(ti: TierInput, config=None) -> tuple[ReviewTier, tuple[Statement, ...]]
def highlighted_alert_ids(groups: Sequence[AlertGroup]) -> tuple[str, ...]
    # lead; highest severity; per source its highest-severity, then earliest, then lowest-ID alert (BA-22); all recovery alerts
```
Tier rules (BA-14, BA-15, QA-D-01c/d, QA-D-12, QA-D-16, QA-D-17):
- **C** if any of:
  - any CRITICAL alert of any event type;
  - recommendation CALL;
  - conflict signal 1 (≥ 2 levels on one condition), 2 (recovery and problem
    interleaved, or flapping), 3 (the leading candidate's groups have a lower recommendation than another
    group in the situation; QA-D-16), 4
    (unhealthy check, or a problem source not cleared after `recovery_at`) or
    5 (`mixed_criticality_components` non-empty);
  - criticality TIER1 or UNKNOWN at ≥ MAJOR;
  - customer impact observed;
  - long-running;
  - shared infrastructure;
  - a recovery-only group ≥ MAJOR.
- **A** if all of:
  - max severity ≤ WARNING;
  - MONITOR or NO ACTION;
  - a single episode;
  - all conditions matched;
  - one condition, with a severity spread ≤ 1;
  - mapped, with criticality known and not TIER1 (including transitive
    dependants);
  - no UNCLASSIFIED alert and no unlinked recovery;
  - no conflict signal;
  - no M1, M2 or M3;
  - problem alerts ≤ `burst_threshold`.
- **B** otherwise.
- An analyst **downgrade** override (CALL → MONITOR or NO ACTION, MONITOR → NO
  ACTION) makes the tier C and needs a reason. An **upgrade** needs a reason
  only (BA-18).

**I-11 `cmon/intelligence.py` (Dev-2)**
```python
@dataclass(frozen=True)
class SituationAssessment:
    situation: Situation; recommendation: Recommendation
    what_happened: tuple[Statement, ...]; affected_applications: tuple[Statement, ...]
    root_cause: tuple[Statement, ...]; supporting: tuple[Statement, ...]; conflicting: tuple[Statement, ...]
    recovery: tuple[Statement, ...]; customer_impact: Statement
    recommendation_explanation: tuple[Statement, ...]   # rule + inputs + counterfactual (EXP-2) + watch/escalate (EXP-4) + contacts
    missing_information: tuple[Statement, ...]
    review_tier: ReviewTier; tier_reasons: tuple[Statement, ...]; highlighted_alert_ids: tuple[str, ...]
@dataclass(frozen=True)
class CountryReport:
    country: str; as_of: datetime; environment: str      # "synthetic"
    reference_versions: tuple[str, ...]; configs: Mapping[str, str]; ignored_heartbeats: int
    groups: tuple[AlertGroup, ...]; briefing: Briefing; episodes: tuple[Episode, ...]
    assessments: tuple[SituationAssessment, ...]; totals: Mapping[str, int]   # per country only
def analyse(alerts, heartbeats=(), reference: Mapping[str, ReferenceData] | None = None,
            as_of: Mapping[str, datetime] | None = None, **configs) -> dict[str, CountryReport]
def render_report_text(report: CountryReport) -> str
def report_to_dict(report: CountryReport) -> dict
def assessment_snapshot(a: SituationAssessment) -> dict   # JSON payload for ledger system_recommended / candidates_snapshot
```

**I-12 Ledger (Dev-1, already in progress; not redesigned here).** What the
other work needs from it:
- Per-country chains, with the entry fields as in architecture section 4.
- Additional actions: `tier_assigned`, `correlation_accepted`,
  `correlation_rejected`, `candidates_snapshot`, `group_reviewed`
  (internally group acknowledgement; payload `covered_alert_ids`),
  `administrator_called` (payload `at`, `note`), `follow_up_complete`
  (optional external reference) and `access_denied`.
- `submitted` carries `override_direction` ∈ {none, up, down}.
- `system_recommended` uses `assessment_snapshot` as its payload:
  `situation_key`, `situation_id`, `as_of`, recommendation, the per-group
  rule ID, reason and evidence alert IDs, the rule-set version, reference
  versions, tier and reasons, candidates (resource, rank, score, role) and
  M-codes.
- Recording rule (BA-11): on open; whenever the recommendation, rule or
  evidence set differs from the last entry; and as a snapshot on every submit
  and approve. Identical recomputations add nothing.
- `lifecycle_changed` entries come from diffs between successive `Episode`
  transitions.

**I-13 Workflow (Dev-1)**
```python
class IncidentStore:   # existing behaviour kept for briefing-only datasets
    @classmethod
    def from_report(cls, report: CountryReport, ledger, roles: Mapping[str, frozenset[str]], clock=None) -> "IncidentStore"
    def open_from_situation(self, situation_key: str, accepted_group_ids: list[str], analyst: str) -> Incident   # rejected = the rest, both logged
    def review(...)                          # per-alert, as today
    def review_group(self, incident_id, group_id, shown_alert_ids: list[str], analyst) -> Incident
        # tier A groups: all alerts; tier B: the non-highlighted alerts after the highlighted ones are reviewed;
        # rejected if shown_alert_ids != current members ("Group changed: N new alerts") (BA-16)
    def record_call(self, incident_id, analyst, at: datetime, note="") -> Incident   # any status; never blocks (BA-13 default)
    def submit(...); def decide(...)       # four-eyes as today; downgrade override -> tier C
```
Statuses: DRAFT, PENDING_APPROVAL, RETURNED and APPROVED. There is no CLOSED
status (BA-10). Every action checks that the actor's synthetic country scope
(`roles`) includes the incident's country (SEG-4). The browser preview
mirrors these rules in `index.html` (the workflow section).

**I-14 `cmon/metrics.py` (Dev-1)**
```python
def compute_metrics(report: CountryReport, ledger_entries, environment: str = "synthetic") -> MetricsReport
def baseline_template() -> dict   # baseline-capture template for D10
```
It computes the BA-33 instrument (MEA-1 to MEA-6):
- totals;
- CALL per group against per situation;
- individual and group review actions;
- time to first look, handling time and decision time;
- `administrator_called` count and calls per situation.

Every figure is tagged "synthetic test result". It refuses to mix
environments, and refuses "verified hours saved" without a baseline.

**I-15 Web (shared; see section 6 for the file rules)**
`cmon.mobile_scenario.load_bundle(snapshot: str, variant: str = "base") -> Bundle(alerts, heartbeats, reference, as_of)`
is provided by Dev-2. `server.py` (Dev-1) passes the bundle to `analyse`, and
builds `IncidentStore.from_report` for **one country**:
- `--country` is mandatory for `mobile`.
- `/api/state` requires `?country=` and returns 400 without it.
- An ID from another country returns the same 404 as an unknown ID, and the
  attempt is logged (SEG-2, QA-D-19).
- `--export` requires `--country`.

## 4. Dev-1 work package

**Files Dev-1 may touch:**
- `src/cmon/models.py`, `labels.py`, `classify.py`, `grouping.py`,
  `lifecycle.py`, `briefing.py`, `review.py`, `workflow.py`, `ledger.py`
  (own), `metrics.py`
- `src/cmon/web/server.py` (routes, scope, store construction)
- `src/cmon/web/index.html` (everything **except** the `<!-- SITUATIONS -->`
  block and `<script id="situations-js">`)
- tests: `test_models.py`, `test_classify.py`, `test_grouping.py`,
  `test_lifecycle.py`, `test_briefing.py`, `test_review.py`,
  `test_workflow.py`, `test_ledger.py`, `test_metrics.py`, `test_web.py`
  (workflow parts), `tests/e2e/`

| Step | Deliverable | Criteria (requirements.md) |
|---|---|---|
| 0 | Ledger (in progress) | R2.1–R2.7, R10.4 |
| 1 | `labels.py`; models extension | R3.6, R1.1 (R4.3 is withdrawn; customer impact is R9.9, Dev-2 step 5) |
| 2 | `classify.py` with negation and severity guards | R1.1–R1.3, R1.16 |
| 3 | Grouping with recovery groups | R1.4, R1.5, R1.10, R1.13, R1.14 |
| 4 | Lifecycle with recovery evidence | R1.6–R1.8, R1.15, R1.17, R1.19, R1.20 (R1.11 and R1.12 are withdrawn) |
| 5 | `briefing.decide_alerts`, problem-only rules | R9.1 |
| 6 | `review.py` and workflow enforcement: group review, staleness, override direction, `record_call`, situation open with accept/reject, country scope; approval refused on unreviewed new alerts; the same-person rule against every earlier submitter; refused-action logging; JS mirror | R3.1–R3.5, R3.8–R3.18, R2.8, R2.9, R10.3, R10.9; section 9 items W5b-2 to W5b-4 |
| 7 | `metrics.py` | R6.1–R6.4 |

## 5. Dev-2 work package

**Files Dev-2 may touch:**
- `src/cmon/vocabulary.py`, `similarity.py`, `reference.py`,
  `correlation.py`, `intelligence.py`, `mobile_scenario.py`, `mobile_demo.py`
- `src/cmon/reference_data/**`, `src/cmon/scenarios/mobile_banking/**`
  (alerts, heartbeats, the generator script)
- `src/cmon/web/index.html` (**only** the Situations block and its script)
- `pyproject.toml` (package data)
- tests: `test_similarity.py`, `test_vocabulary.py`, `test_reference.py`,
  `test_correlation.py`, `test_intelligence.py`, `test_mobile_demo.py`

| Step | Deliverable | Criteria |
|---|---|---|
| 1 | `vocabulary.py`, `similarity.py` extensions (BASE identical to PR #1) | R7.7 |
| 2 | `reference.py`: loaders and validation for the catalogue, dictionaries, `sources.json` and `policies.json`; policy resolution; `effective_criticality` | R7.1–R7.6, R7.8, R4.1, R4.2, R10.2 |
| 3 | Frozen reference data and scenario files (demonstration-scenario.md); hashes recorded | R8.6 |
| 4 | `correlation.py` (correlation-strategy.md sections 2–5) | R4.7, R8.1–R8.9 |
| 5 | `intelligence.py`: assembly, labels, explanation (rule, counterfactual, watch and escalate, contacts), customer impact with thresholds, missing information, TierInput, per-country reports | R9.1–R9.12 (R9.5 withdrawn), R4.4, R4.6, R10.1 |
| 6 | `mobile_scenario.py`, `mobile_demo.py`, the Situations view, preview export per country | R9.7, MB-1 to MB-9 |

## 6. Shared-file rules

- `index.html`: Dev-2 edits only between `<!-- SITUATIONS:BEGIN -->` and
  `<!-- SITUATIONS:END -->`, and in `<script id="situations-js">`, which only
  renders precomputed data. Dev-1 owns the rest, including the workflow mirror.
- `server.py`: Dev-1 only. Dev-2 provides `load_bundle`, and Dev-1 wires it.
- `pyproject.toml`: Dev-2 only.
- Merge order when both packages touch an area: interfaces first (labels,
  models, vocabulary), then the modules, then the web.

## 7. Invariants (both packages; tests required)

| Invariant | Test |
|---|---|
| Every alert ID in exactly one group; every group in exactly one situation; every problem group in exactly one episode | A property test over the demonstration, the shift and 20 synthetic seeds |
| No group, episode, link, situation, report, total, ledger chain or API response spans two countries | V-SWAP; QA-CTY-07 to QA-CTY-12 |
| Determinism | V-SHUFFLE (5 seeds) and 20 shuffles: byte-identical `render_report_text` and `report_to_dict` per country |
| PR #1 unchanged without reference data and without recovery phrases | The existing 135 tests; QA-REF-07 |
| No network, no model | Sockets patched to fail around `analyse`, the render and the demo |
| Customer impact UNKNOWN unless a configured field exceeds its threshold | V-IMPACT-HI and V-IMPACT-LO |
| No scenario literal in `src/**/*.py` | The R8.6 grep (demonstration-scenario.md section 7) |
| No "tamper-proof" or forbidden root-cause phrases in output or docs shown to users | A text search |

## 8. Demonstration

The single scenario is [demonstration-scenario.md](demonstration-scenario.md).
The expected results are only in the QA oracle
([qa-oracle/mobile-banking-oracle.md](qa-oracle/mobile-banking-oracle.md)).
**Developers must not read the oracle.** QA builds the expected-value tests
from it, in its own test files.

## 9. W5b clarifications (Adam, after Abd's W6 and the phase-1 handoffs)

These are clarifications. No signature in section 3 changes. The additive
items are marked as such. The oracle is unchanged: no expected value depends
on any of them. The base scenario has at most one completed cycle per
episode, and V-RECUR and V-NEGATION already give 1 and "not flapping".

### 9.1 Answers to the open questions

| # | Question | Ruling |
|---|---|---|
| W5b-1 | Flap counting | Completed cycles only, as in R1.20; I-7 text corrected above. **No oracle change.** |
| W5b-2 | A new group joins the situation after a record was opened | See below |
| W5b-3 | Which chain records a cross-country `access_denied` | See below |
| W5b-4 | New evidence after approval | **Superseded by §9.5 and §9.6.6** (see below) |
| W5b-5 | D-2 compromise and D-4 safeguard | Both accepted for the **backlog** (B-21, B-22 in backlog.md). They are not in this delivery, and nothing changes for Tala now. |

**W5b-2: a group joins the situation after the record was opened.**
- It is **shown, never added automatically**. Adding it silently would change
  the evidence the analyst reviewed.
- The record view and the approval view (R3.15) show "New related group, not
  in this record". The line gives the group ID, its recommendation and its
  first alert time.
- If that group's recommendation is higher than the record's, the line is
  highlighted.
- *Additive, Increment 2:* `IncidentStore.add_groups(incident_id, group_ids,
  analyst, reason)`.
  - Allowed in DRAFT and RETURNED. In PENDING_APPROVAL the record must be
    returned first (consistent with R3.17).
  - Logged as `correlation_accepted` with `"added_after_open": true`.
  - The added alerts need review under the current tier.
- Detection: compare the record's group set with the current situation
  (looked up by `situation_key`).

**W5b-3: which chain records a cross-country `access_denied`.**
- It is recorded in the **target country's chain**, that is, the country
  that owns the requested data. The data owner's country-scoped auditors are
  the ones who must see attempts on their data (E5). Writing it there puts no
  foreign identifier into the actor's chain.
- Payload: the actor name, the actor's country scope, the action or route,
  and the requested ID.
- An ID that exists in no country is **not** logged as `access_denied`,
  because it is not a scope violation (R2.8). The HTTP response is identical
  in both cases (R10.3).
- `/api/state?country=XB` by an actor scoped only to XA is recorded in XB's
  chain.
- The rate limit is as in R2.8.
- Production adds a SIEM copy, so the actor's home-country security team also
  sees the attempt (production-readiness section 3).

**W5b-4: new evidence after approval.** *Superseded by §9.5 and §9.6.6
(Emi decided SD-4b): the system creates a DRAFT follow-up when new evidence
is material. It is not an analyst option, and it ships in this delivery. The
text below is kept as history only (conflict C-6).*
- It **never reopens** an approved record. The approved decision and its
  ledger entries stay as they are.
- The record shows "N alerts after approval, not covered by this decision",
  with their IDs.
- *Additive, Increment 2:* the analyst may open a **follow-up record** for the
  new groups. Its `opened` ledger payload carries `follow_up_of: <approved
  record ID>`.
- This follows the SD-4 default. It is listed for the sponsor as SD-4b in
  open-decisions.md.

### 9.2 Phase-1 implementation choices: confirmed or corrected

| Owner | Choice | Ruling |
|---|---|---|
| Omar | A blank or absent `state` means no state (`None`) | **Confirmed.** It matches the scenario tables, where a blank state means no state field. |
| Omar | The label citation rule is checked by `label_rule_problems`, not when a `Statement` is built | **Confirmed**, on one condition: report tests (Dev-2) and QA assert that `label_rule_problems` returns nothing for every statement in every `CountryReport` of the demonstration and its variants. |
| Omar | Numeric attributes are stored as strings | **Confirmed.** The impact comparison (Dev-2) parses with `Decimal` at comparison time. A value that is not a number is never "above threshold" and is reported as "value not numeric" (customer impact UNKNOWN). |
| Tala | Optional `source` keyword on `state_stripped_tokens` | **Confirmed.** A phrase with `sources` applies only when `source` is given and listed. With `source=None`, source-restricted phrases are not applied. |
| Tala | Longest-first stripping "with gaps" | **Confirmed, if "gaps" means a removed run acts as a separator.** Phrases match only contiguous tokens of the original title, never across a removed run, and never non-contiguous tokens. |
| Tala | An empty set after stripping stays empty | **Confirmed.** There is no EXACT fallback for state-stripped tokens. Two empty sets on the same key give `same_condition = (True, 0.0, "key_only")` (I-5, QA-D-06). |
| Tala | Prefix matching is lower-cased, longest first, then alphabetical | **Confirmed.** |
| Tala | Categories restrict both code and token matching; the lowest `condition_id` wins on shared codes | **Confirmed.** A shared code within one dictionary also raises a load-time lint warning (R7.8). |
| Tala | `SYNONYMS` and `NOISE_WORDS` move to `vocabulary.py` and are re-exported from `similarity.py` | **Confirmed.** Existing imports and the 135 tests must keep working unchanged. |
| Tala | `Vocabulary` is hashable | **Confirmed.** Caches are still keyed by `(country, resource_id)` (R10.8), never by the `Vocabulary` object alone. |

### 9.3 Tala W8 phase 2: answers (binding)

None of these changes an interface signature, and none changes an expected
value in the QA oracle.

| # | Topic | Ruling |
|---|---|---|
| W8-1 | Physical edge types | **Confirmed:** `PHYSICAL_TYPES = {hosted_on, runs_on, uses_storage, stores_in}`.<br>- R8.8 supersedes the CV6 example in the dependency model.<br>- `runs_on` is a valid edge type, with the same meaning as `hosted_on`. The demonstration uses it, and the dependency-model enum gains it.<br>- A cycle made only of physical edges is a load error. A cycle containing at least one other edge type (for example `calls`) loads and is reported (M10, C8).<br>- The demonstration has no cycles, so the oracle is unaffected. |
| W8-2 | "Related events" lists every linked pair (23 lines at T1) | **Change in this delivery; display only.** See below. |

**W8-2: the "Related events" display.**
- `report_to_dict` keeps **every** link (unchanged), for audit and for QA.
- The text report and the Situations view show a **spanning set**: one line
  per episode after the first, giving the link that joined it.
- The set is chosen by Kruskal over the links, sorted by:
  1. hop count;
  2. the later first-problem time of the pair;
  3. the earlier first-problem time;
  4. the two episode IDs, as the final tie-break.

  Only links with identical times can be reordered by renaming, which is the
  same principle as the candidate tie-break (R4.10).
- Then the line "N further links between these events (full list in the
  JSON report)".
- The main XA situation has 9 problem episodes at T1, so it shows 8 link
  lines instead of 23.
- The oracle does not specify link lines, so no oracle change.
- If this endangers Increment 2, ship the full list and record the change as
  backlog item B-25. Do not reduce the JSON.

**Tala's recorded readings: confirmed or corrected.**

| Reading | Ruling |
|---|---|
| C5 "unexplained" attached to the leading candidate only | **Confirmed** for the unexplained part. The shared-infrastructure part of C5 is attached to the shared component X, whatever its rank (correlation-strategy section 2.3). |
| All seven features printed, even at +0 | **Confirmed.** The feature table shows F1–F7 with their points. "Supporting evidence" still lists only features with positive points. |
| `long_running` measured on problem activity | **Confirmed.** The span runs from the first to the last problem alert in the situation. Recoveries do not extend it. |
| Dictionary `recovery_policy` blocks accepted but ignored | **Corrected:** accepted, ignored, **and** a load-time lint warning is emitted: "recovery_policy in <dictionary> is ignored; policies come from policies.json". An author must never believe a policy is in force when it is not. |
| Impact fields need both threshold and comparison | **Confirmed.** A field missing either is a load error naming the file and the field (R7.8). |
| A single-episode situation shows only the SINGLE confidence line | **Confirmed, keyed on candidates rather than episodes.** One candidate (even with several episodes on the same component) gives only "Single affected component; ranking not informative", with no sensitivity line. Zero candidates (unmapped) gives no ranking section; M1s explains why. |

### 9.4 Omar phase 2: design choices confirmed or corrected (binding)

No interface signature changes. Two items are corrected (O-4 and O-6) and
the rest are confirmed. None affects the QA oracle.

| # | Omar's choice | Ruling |
|---|---|---|
| O-1 | `?country=` is enforced only on country-scoped servers (`--country`, or the mobile dataset). The legacy multi-country shift, demo and synthetic views behave as in PR #1. | **Confirmed as a disclosed prototype exception**, with three conditions:<br>(a) Situations, intelligence reports, ledger reads and workflow on intelligence records are served **only** by country-scoped servers.<br>(b) Unscoped legacy views show the banner "Multi-country demonstration view: not country-segregated (prototype only)".<br>(c) Abd rewords R10.3 to state this scope, and the PR description lists it as a known gap against the sponsor's API-layer segregation correction. Production scopes every endpoint (production-readiness section 3). |
| O-2 | The snapshot at submit and approve is a reference (`system_recommended_seq`, `system_recommended_hash` in the `submitted` and `approved` payloads), not a new entry | **Confirmed**, on one condition: immediately before writing `submitted` or `approved`, the store recomputes. If the result differs from the last `system_recommended` entry, it writes a new one first, so the reference always points to the recommendation the human actually saw. |
| O-3 | The `system_recommended` payload keeps the PR #1 keys and adds `situations: [assessment_snapshot…]`. A record may hold only some of a situation's groups. | **Confirmed.** The record view shows "k of n groups of this situation are in this record", consistent with W5b-2. The accepted and rejected groups remain in the `correlation_accepted` and `correlation_rejected` entries. |
| O-4 | Briefing-only datasets are always tier C, with no `tier_assigned` entries | **Corrected:** tier C is confirmed, but write **one** `tier_assigned` entry at open: tier C, reason "briefing-only dataset; no tier computed". The ledger must always show which tier governed the review effort. |
| O-5 | A new alert on a pending record never moves it back to DRAFT. It records `review_needed`, and R3.17 then blocks approval. | **Confirmed.** `review_needed` is an accepted additional ledger action. Write one entry per update, listing the new alert IDs, not one per alert. Return stays possible, and a call is never blocked. |
| O-6 | An out-of-scope attempt to open a record is logged under the record ID it would have had, in the target chain. A refused `/api/state` is logged as record `"state"` by `"unauthenticated request"`. | **Corrected for the first part:** do not use a would-be record ID. A later real record could receive that ID, and its history would then begin with someone else's denied attempt. Log it under the pseudo-record `"open-attempt"`, with `situation_key` and the requested group IDs in the payload, in the target country's chain. **The `"state"` / `"unauthenticated request"` part is confirmed**: it is honest, because there is no identity yet (G4). |
| O-7 | POST action routes keep 400 "unknown incident" for unknown and foreign IDs; GET routes give 404 | **Confirmed.** R10.3 requires that foreign and unknown IDs get identical responses per route, not one status code everywhere. PR #1 behaviour is kept. |
| O-8 | Recoveries link to the final problem groups formed from the whole input. "Recovered: response time high" is a recovery. | **Confirmed.** This is the I-6 order: problem groups first, then recovery linking, so the result is independent of input order. A problem alert after the recovery inside the same group is allowed. The prefix rule is the basis (`recovery_prefix`, not a token phrase), and the R1.16 guards still apply: with a negation, or above INFO, the alert is UNCLASSIFIED. |
| O-9 | Tier A's one-condition rule checks every problem alert's condition, not only `all_conditions_matched` | **Confirmed.** It matches R3.14 as worded by Abd: every problem alert matches the same condition ID. |
| O-10 | Blocker times leave out the date when it is the `as_of` date ("not reporting since 09:21:00 UTC") | **Confirmed.** On any other date, the full ISO date and time are shown. Always UTC. |

### 9.5 SD-4b: material new evidence and the linked follow-up review (binding)

Emi's decision (sponsor-decisions.md): "preserve the original approved
decision and create a linked follow-up review whenever new material evidence
changes the risk, impact or recommendation."

An approved record and its ledger entries are **never** changed, reopened,
re-approved or closed. CMON approves nothing automatically.

#### 9.5.1 Material new evidence

**Baseline.** The baseline is the `system_recommended` entry that the
`approved` entry references (`system_recommended_seq` and `_hash`, O-2).

**Comparison.** The comparison is computed every time the store updates. It
compares the baseline with the current assessment of the same situations
(matched by `situation_key`), including:
- new alerts mapped into the record's groups;
- groups that joined those situations after approval (W5b-2).

**Precondition E (new evidence exists).** At least one of these holds:
- at least one alert in those situations has a timestamp later than the
  baseline's `as_of`;
- trigger T5 below applies.

A change caused only by different reference-data versions, with no new alert,
is **not** material. It is shown as the informational line "Reference data
changed since approval (<old> → <new>)".

**Triggers.** Evidence is material when E holds and at least one trigger
fires. Each trigger is computed from values the system already produces:

| Trigger | Fires when (current compared with the baseline) | Sponsor term |
|---|---|---|
| T1 | The recommendation of any situation of the record is higher. The order is NO ACTION < MONITOR < CALL. | recommendation |
| T2 | Customer impact moves from UNKNOWN, or "not observed", to OBSERVED, or OBSERVED is newly present for another field or application | impact |
| T3 | The review tier is higher (A < B < C) | risk |
| T4 | A conflict signal (1–5) is present that was not in the baseline | risk |
| T5 | Lifecycle regression. An episode, matched by `(resource_id, condition_id)` because episode IDs change when groups change, that was RECOVERY_DETECTED or RECOVERY_VALIDATED in the baseline is now ONGOING or DETECTED. Or it was RECOVERY_VALIDATED and now has a blocker. | risk |
| T6 | The leading candidate (rank 1, by `resource_id`) differs, or an affected application or a higher `effective_criticality` appears | risk |
| T7 | The maximum severity in the record's situations is higher | risk |

**Not material.** On its own, none of the following is material:
- more repeats of an existing condition that leave T1–T7 unchanged;
- recovery alerts, or progress from RECOVERY_DETECTED to RECOVERY_VALIDATED;
- new heartbeats, or quiet periods ending;
- score or wording changes that keep the same leading candidate;
- new or removed missing-information items, other than through T5;
- reference-data changes alone;
- a lower recommendation, tier or severity.

Such changes still show as "N alerts after approval, not covered by this
decision" (W7).

**Snapshot keys (additive; Tala).** `assessment_snapshot` gains three keys:
`customer_impact` (label, field, alert ID), `episode_states` (a list of
`{resource_id, condition_id, state, blockers}`) and `conflict_signals`
(codes). Older snapshots without a key make only the triggers that need it
"not comparable". Those triggers do not fire, and the record shows "some
checks not comparable with this approval".

#### 9.5.2 The linked follow-up review

**Chosen:** the system **creates a DRAFT follow-up record automatically**.
This is not approval, closure or suppression. It is a work item that needs a
human analyst, a submission and a four-eyes approval like any other record.

1. **The approved record stays unchanged.** In its country's chain:
   - `follow_up_required` with payload: triggers fired (codes and one-line
     reasons), baseline seq and hash, current snapshot reference, follow-up
     record ID;
   - the record view shows "Follow-up review required: <triggers>" with a
     link.
2. **The new record** is DRAFT, opened by the reserved actor `cmon-system`,
   with `follow_up_of: <approved record ID>`.
   - It contains the current groups of the record's situations that hold
     post-approval alerts, plus the groups that joined after approval.
   - Alerts already reviewed in the approved record are shown as "reviewed in
     <record>". They count as reviewed and are listed in the `opened` payload
     as `carried_reviewed_ids`. Only new alerts need review, under the
     follow-up's own recomputed tier.
3. **One open follow-up per approved record.**
   - While a follow-up is not yet approved, further triggers are appended to
     it as `follow_up_trigger` entries, and no second record is created.
   - Once it is approved, it becomes the baseline for the next comparison,
     which gives a chain of linked records.
4. **Four-eyes.** `cmon-system` is not a person. The R2.9 identity rules apply
   to the human analysts: the approver must differ from the opener and from
   every analyst who submitted any version of the follow-up. The original
   approver may approve the follow-up.
5. **Country.** The follow-up is created in the same country as the approved
   record, on country-scoped servers only (R10.11).
6. **Export.** The exported preview shows a follow-up flag only if it was
   present when exported. The JS mirror **does not simulate** follow-up
   creation, because intelligence is not recomputed in the browser.
7. **Determinism.** The same alerts and the same update sequence give the
   same triggers and the same record IDs.

#### 9.5.3 Scope and size
- **This delivery**, as **W7b for Omar** after W7a-fix2.
- Size **M** (about 3–4 developer days):
  - the comparator, a pure function `material_changes(baseline_snapshot,
    current_snapshot, new_alert_ids) -> tuple[Statement, ...]` with codes
    T1–T7 (in `review.py` or a new `followup.py`, Omar's files);
  - store integration and ledger entries;
  - carried-over reviews;
  - record-view flag;
  - tests.
- Tala adds the three snapshot keys, size **S**, before W7b integrates.
- No oracle change: the demonstration has no approved records.

#### 9.5.4 Status codes (Abd's questions)
- **R10.11:** **404 is confirmed.** Without `--country`, the intelligence
  routes do not exist on that server, and 404 discloses nothing. The body is a
  generic "not found", and nothing is logged.
- **R10.3(a):** a missing `?country=` gives **400 and is correctly not
  logged.** It is a malformed request, not an attempt on another country's
  data, and it has no target country whose chain could hold an entry.

### 9.6 Sponsor decisions SD-2, SD-3, SD-5, and the W6c answers (binding)

Emi's words are recorded verbatim in sponsor-decisions.md. SD-1 and SD-4
equal the defaults already built. SD-4b is §9.5, amended by §9.6.6. Every
"pending SD-n" or "pending D17" label in the output is replaced by the rule
below.

#### 9.6.1 SD-2: one review for repeats with equivalent evidence

> "Repeated alerts with equivalent evidence may be reviewed once as a group,
> while preserving all original alerts and audit records. Material
> differences require additional review."

**Equivalent evidence.** Two alerts in the **same group** are equivalent when
their *evidence signature* is identical. The signature has seven parts:
1. `event_type`. **UNCLASSIFIED is never equivalent to anything**: each such
   alert is reviewed individually.
2. `source`.
3. `severity`.
4. `condition_id`. If there is none, the state-stripped token set.
5. The normalised title: lower-cased, whitespace collapsed, **digits kept**.
   "port 12" and "port 13" differ, and "85%" and "87%" differ.
6. Customer-impact status per configured field: absent, at or below
   threshold, or above threshold.
7. The source `state`.

Country, resource and category are already equal inside a group. An
*equivalence class* is a maximal set of alerts in one group with one
signature. Its class key (the seven values) is shown verbatim to the analyst.

**Material differences (any one forces separate review).** This is the alert
level of §9.5:
- a different signature, which is a new class. This covers a severity rise
  (T7), a new impact observation (T2), and a new source (a possible new rule
  outcome, T1);
- any UNCLASSIFIED alert;
- a new alert after a class was reviewed. If it has the same signature, the
  class action is repeated once to cover it. If not, it forms its own class.

**Review effort by tier.**

| Tier | Review |
|---|---|
| A | Unchanged: one group review |
| B | Unchanged: highlighted alerts individually, then one group review of the rest |
| C (new) | **One action per equivalence class.** The action shows the representative (earliest, then lowest ID) in full, with the full member list, and covers every member. UNCLASSIFIED alerts are classes of one. Every highlighted alert (I-10) is a class representative or a class of one, so each is still shown in full. |

**Ledger and evidence preservation.**
- No alert is removed, merged or rewritten.
- Each class action writes one `group_reviewed` entry. The payload holds:
  - `basis: "equivalent_evidence"`;
  - `class_key`;
  - `representative_alert_id`;
  - `covered_alert_ids`, listing **every** original alert ID individually;
  - `tier`;
  - `shown_alert_ids`.
- The R3.11 staleness rule applies per class.

**Interfaces (Omar, additive).**
- `review.equivalence_classes(group) -> tuple[EvidenceClass, ...]`, a pure
  function, sorted by the representative's `(timestamp, alert_id)`.
- `IncidentStore.review_class(incident_id, group_id, class_key, shown_alert_ids, analyst)`.
- The JS mirror implements the same rule.

**Demonstration re-estimate.** Hand-computed by Adam, labelled "synthetic
test result"; QA verifies.

| Snapshot | Before SD-2 (actions / alerts) | With SD-2 | Saving |
|---|---|---|---|
| XA, T1 | 19 / 19 | **13** | 6 (32 %) |
| XA, T2 | 26 / 26 | **20** | 6 (23 %) |

How the T1 figure is made up:
- S-MB (tier C) needs 10 actions:
  - classes of two or more: stor {001, 002}; dbhost {003, 005}; db slow
    {004, 007}; gw {011, 013, 015}; net {012, 016};
  - classes of one: {009}, {008}, {010}, {014}, recovery {006}.
- batch (A): 1. lab and bk (B): 1 each.

At T2, S-MB adds net-2 {026} and six single-alert recovery groups. XB is
unchanged (2 actions at T1, 3 at T2).

#### 9.6.2 SD-3: conditional handling of a recovered CRITICAL

> "Confirmed recovery of a CRITICAL alert requires evaluation of application
> criticality, duration, recurrence, customer impact, residual risk and
> mandatory escalation policies. If evidence is insufficient, retain the
> administrator-call recommendation."

**Scope.** The rule applies to the **situation** recommendation, only when
CALL comes from Rule 1 alone and not from Rule 2. Per-group Rules 1–4 are
unchanged (PR #1).

**When the checklist is shown.** Whenever any CRITICAL problem episode in the
situation has a recovery event.

**Checks.** Each check gives PASS, FAIL or UNKNOWN.

| Check | Factor | PASS only when | Evidence |
|---|---|---|---|
| K0 | confirmed recovery | Every CRITICAL episode in the situation is RECOVERY_VALIDATED at `as_of` and not flapping | I-7 |
| K1 | application criticality | The `effective_criticality` of each CRITICAL component is TIER2 or TIER3. TIER1 → FAIL. UNKNOWN → UNKNOWN. | I-4 |
| K2 | duration | `recovery_at − first_problem_at` ≤ `transient_max` (default 10 min) for each CRITICAL episode | episode times |
| K3 | recurrence | `flap_count = 0`, and no other episode of the same key and condition had a problem in `[as_of − 24 h, as_of]`, within the supplied data | episodes |
| K4 | customer impact | "No impact observed" (R9.9): a configured impact field is present and no value is above its threshold. UNKNOWN → UNKNOWN. Observed → FAIL. | R9.9 |
| K5 | residual risk | No other problem episode ≥ MAJOR in the situation is DETECTED, ONGOING or RECOVERY_DETECTED. No conflict signal 4. No M2 or M3 on a CRITICAL component. | episodes, signals, M-items |
| K6 | mandatory escalation policy | The resolved policy states `mandatory_call: false` explicitly. `true` → FAIL. Field absent → UNKNOWN. | new `policies.json` field; strictest wins (any `true` gives `true`) |

**Outcomes.**
- **All PASS:** the situation recommendation becomes **MONITOR**, never NO
  ACTION. The rule ID is `Rule 1R`. The wording is "MONITOR: recovered
  CRITICAL, all recovery checks passed (K0–K6). Without these checks this
  would be CALL ADMINISTRATOR under Rule 1 (MB-…)."
- **Any FAIL or UNKNOWN:** CALL is retained, with one line per failing check,
  "CALL retained: K<n> <FAIL/UNKNOWN>: <reason>".
- The full checklist is always shown.

**What does not change.**
- The tier stays C, every alert stays visible, and an upward override needs a
  reason only. `record_call` stays available.
- A Rule 1R MONITOR that later becomes CALL fires §9.5 T1.
- For records opened from a situation, override direction is measured against
  the situation recommendation, including Rule 1R (Omar, one line).

**Shipping.** The full rule ships now. Every missing input gives UNKNOWN, so
CALL is retained, and deferring the downgrade would add no safety.

On the demonstration at T2, CALL is retained, and the checklist reads:
- K0 FAIL (db pool not confirmed);
- K1 FAIL (TIER1);
- K2 FAIL (18.5 min);
- K3 PASS;
- K4 UNKNOWN;
- K5 FAIL;
- K6 UNKNOWN.

New variant **V-SD3** exercises PASS: a TIER2 component; a CRITICAL lasting
4 min; a second-source confirmation; an impact field below threshold;
`mandatory_call: false`; no other open episode.

#### 9.6.3 SD-5: verified ownership against inferred recommendation

> "CMON may recommend the appropriate technical contact, distinguishing
> verified ownership from inferred recommendations. No automatic calls or
> notifications to administrators."

**Catalogue field (new, optional).** Components get
`ownership_verification: {source, verified_on, verified_by_role}`.

**Ownership status of a component.**
- **VERIFIED** when `source` and `verified_on` are present, and
  `verified_on` is no more than `ownership_max_age` (default 180 days) before
  the country's `as_of` date.
- **NOT VERIFIED** otherwise. The report states why: missing, incomplete or
  too old.
- No `owner_team` → M9, UNKNOWN, and no contact for that component.

**Labels.**
- The ownership fact is DERIVED and cites the catalogue version, with the
  verification status next to it.
- The contact **recommendation** is always INFERRED, because it comes from the
  ranking.

Wording: "Suggested first contact (INFERRED from ranking): XA Storage Team
(oncall-xa-storage); ownership NOT VERIFIED (no verification record in
XA-CAT-1). CMON sends nothing."

**Nothing is ever sent.**
- There is no network, notification or paging code. The no-network test
  covers this.
- `record_call` only records a human's call.
- There is no "call" or "notify" control.

The base catalogue has no verification records, so every contact is NOT
VERIFIED. Variant **V-OWNER** adds a current verification to mb-stor-01 and
a 400-day-old one to mb-db-01. The frozen XA-CAT-1 is unchanged.

#### 9.6.4 Scope, owner and queue

All of this is in **this delivery (Increment 2)**, queued behind Omar's
W7a-fix2 and W7b, Tala's current item, and Lara's W10.

| Item | Developer | Size | Files |
|---|---|---|---|
| SD-2 classes, `review_class`, ledger payload, JS mirror | Omar, W7c (after W7b) | M (about 3 days) | `review.py`, `workflow.py`, `index.html` workflow part, tests |
| §9.6.6 amendments to W7b (E by IDs, reference-change gate, carried-review rule, group removal, trigger dedup and approval block, `cmon-system` guard) | Omar, folded into W7b | S (about +1 day) | `workflow.py`, `review.py` or `followup.py` |
| SD-3 checklist and Rule 1R; `mandatory_call`; `transient_max`; V-SD3 | Tala, W8c | M (about 2–3 days) | `intelligence.py`, `reference.py`, variant files, tests |
| SD-3 override direction against the situation recommendation | Omar, in W7c | XS | `workflow.py` |
| SD-5 verification status and wording; V-OWNER | Tala, W8c | S (about 1 day) | `reference.py`, `intelligence.py`, variant files |
| Snapshot keys (§9.5.1, plus `alert_ids` from §9.6.6 Q1) | Tala, before W7b integrates | S | `intelligence.py` |

#### 9.6.5 For Abd (criteria) and Lara (oracle)

**Abd: criteria to write.**
- SD-2: the seven signature parts; UNCLASSIFIED never grouped; one action per
  class in tier C; `covered_alert_ids` complete; class staleness; repeat and
  new-class cases; counts 13 and 20 as synthetic test results.
- SD-3: K0–K6 with PASS, FAIL and UNKNOWN each; Rule 1R wording; never NO
  ACTION; Rule 1 only; T1 interplay.
- SD-5: VERIFIED, NOT VERIFIED (three reasons) and UNKNOWN; INFERRED
  recommendation; "CMON sends nothing"; no notify control.
- Rows that said "depends on SD-n" become decided: R3.4, R3.12, R1.5, R9.3,
  R9.8, R1.9, R3.16.
- The §9.6.6 answers: R12.2 (b), R12.11, R12.13, R12.14, R12.15, R12.18,
  R12.21, and the R3.16 operator text.

**Lara: oracle impact.** Flagged only, not edited.
- Section 8 review effort: 19 → 13 (XA T1), and 20 of 26 at T2.
- Section 8 contacts: add "ownership NOT VERIFIED", and remove "pending D17".
- Section 8 explanation at T2: the SD-3 checklist above, with CALL retained.
  There is none at T1.
- V-SD3 and V-OWNER need expected values. Adam computes them on request.
- No group, situation, ranking, lifecycle or count changes otherwise.

#### 9.6.6 Answers to Abd's W6c questions (they amend §9.5)

| # | Question | Ruling |
|---|---|---|
| Q1 | Precondition E by IDs (C-3) | **Yes.** E holds when `new_alert_ids` (alert IDs in the record's situations that are not in the baseline) is non-empty, or T5 applies. Late-delivered alerts count. The snapshot gains the key `alert_ids` (all alert IDs of the record's situations at baseline; Tala). Older snapshots without it fall back to the timestamp rule and say so. |
| Q3 | Reference-data change plus one trivial repeat | **No follow-up.** If any reference version differs from the baseline, only T1 computed from Rules 1–4 and T7 can create a follow-up. T2, T3, T4, T5, T6, and a T1 caused by Rule 1R, are shown as "changed since approval; possibly due to the reference-data change <old> → <new>", and they create nothing. |
| Q5 | Groups in a system-opened follow-up (C-4) | **Pulled in:** the current groups of A's groups that hold new alerts, plus groups that joined the situation after approval.<br>**Not pulled in** (shown as "related, not in this record", W5b-2): a group the analyst rejected at A's opening, and a group already in another open record.<br>**Removal (additive, W7b):** `remove_groups(incident_id, group_ids, analyst, reason)` in DRAFT or RETURNED, logged as `correlation_rejected`, reason mandatory, and listed in the approval view. `add_groups` (W5b-2) also applies. |
| Q6 | Carried alerts under a higher tier (C-2) | **Apply R3.8 (re-review).** A carried alert counts as reviewed only when its review in A meets the follow-up's tier:<br>- tier A or B: any review;<br>- tier C: an individual review, or an SD-2 class review.<br>Otherwise it is re-reviewed under the follow-up's rules. SD-2 keeps this cheap. This supersedes §9.5.2 (2) "count as reviewed". |
| Q7 | `follow_up_trigger` dedup, and blocking (C-5) | **Confirmed:** written only for a trigger reason not yet recorded. The reason key is (code, situation_key, new value). **Yes, it blocks approval** of a PENDING_APPROVAL follow-up, as R3.17 does: the approver sees the new reason, and the analyst must return and resubmit. Dedup bounds the blocking. |
| Q8 | A human typing `cmon-system` | **Refused and logged** as `access_denied`: impersonating the system actor is governance-relevant (R2.8). It goes in the record's country chain and is rate-limited. |
| Q9 | Name the triggers that are not comparable | **Yes:** "Not comparable with this approval: T2, T4, T5 (snapshot has no customer_impact, conflict_signals, episode_states)". |
| Q10 | Confusable wording | **Rename the R3.16 operator text** to "Record external follow-up reference". The internal ledger action `follow_up_complete` keeps its name, to avoid breaking built code. "Follow-up review required" stays. |

**Sponsor items SD-8 and SD-9.** Both are designed for either answer; each
option is a one-line config.

| Item | Default (built) | If Emi picks the other answer |
|---|---|---|
| SD-8: does "changes" mean increases only? | **Increases only** (§9.5 T1–T7). Decreases show only "N alerts after approval, not covered". | Config `follow_up_on_decrease = True` adds decrease triggers:<br>- D1: lower recommendation;<br>- D3: lower tier;<br>- D7: lower maximum severity;<br>- D5: every episode of the record is now RECOVERY_VALIDATED.<br>Each creates a "de-escalation follow-up" that records the new state and never undoes a call already made. Same E precondition and dedup. Expect a follow-up for most approved records once they recover. Size +S (Omar). |
| SD-9: may the original approver approve the follow-up? | **Yes** (§9.5.2 (4); Abd agrees) | Config `exclude_prior_approvers = True`: the R2.9 exclusion set gains the approvers of every record in the `follow_up_of` chain. Approval is refused with "approved an earlier record in this chain". It is logged like a four-eyes violation (R2.8), because it extends the four-eyes rule. Size XS (Omar), plus one JS-mirror line. |
