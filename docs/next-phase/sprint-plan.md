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
- *Amended by §9.7.5 (Lara's A-4): when the serving process does not hold
  the target chain (a single-country server), the refusal is written in the
  serving country's chain with a hashed requested ID.*
- The rate limit is as in R2.8.
- Production adds a SIEM copy, so the actor's home-country security team also
  sees the attempt (production-readiness section 3).

**W5b-4: new evidence after approval.** *Superseded by §9.5 and §9.6.6
(Owner decided SD-4b): the system creates a DRAFT follow-up when new evidence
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
| O-1 | `?country=` is enforced only on country-scoped servers (`--country`, or the mobile dataset). The legacy multi-country shift, demo and synthetic views behave as in PR #1. | **Confirmed as a disclosed prototype exception**, with three conditions:<br>(a) Situations, intelligence reports, ledger reads and workflow on intelligence records are served **only** by country-scoped servers.<br>(b) Unscoped legacy views show the banner "Multi-country demonstration view: not country-segregated (prototype only)".<br>(c) Abd rewords R10.3 to state this scope, and the PR description lists it as a known gap against the sponsor's API-layer segregation correction. Production scopes every endpoint (production-readiness section 3).<br>*Amended by §9.7.4 (Owner decided SD-6): accepted for synthetic demonstrations only. The exception is technical debt TD-1, with a remediation design and a pre-pilot gate.* |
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

Owner's decision (sponsor-decisions.md): "preserve the original approved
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

*Superseded in part by §9.7.2 (Owner decided SD-8).* "More repeats" is not
material only while it stays below the application's recurrence threshold
(T8). Recovery progress is not material per episode, but a situation whose
problem episodes are all RECOVERY_VALIDATED fires D5. A lower recommendation,
severity, customer impact, affected-application set or criticality now fires
D1, D7, D2 or D6. A lower tier, on its own, is still not material. T7 now
uses the application's `severity_step`. The table above stays as the
increase half of the §9.7.2 trigger table.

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
   *Superseded by §9.7.3 (Owner decided SD-9): the exclusion set is everyone who
   initiated, prepared or submitted the follow-up. The original approver is
   still allowed.*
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
    T1–T7 (in `review.py` or a new `followup.py`, Omar's files).
    *Amended by §9.7.2: the function gains a `thresholds` parameter and the
    codes D1, D2, D5, D6, D7 and T8;*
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

Owner's words are recorded verbatim in sponsor-decisions.md. SD-1 and SD-4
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

*Amended by §9.7.1 (W6d-Q1, M-1): the signature gains (8) the normalised
`description` and (9) the `location`, plus any attribute named in the
application's `signature_attributes`. The class screen lists every member
field that differs from the representative.*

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

*Superseded in part by §9.7.1 (Owner decided SD-7): rows A and B below no
longer read "unchanged". In every tier, one action covers one **eligible**
equivalence class. A tier A group with one class still needs exactly one
action.*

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

*Superseded in part by §9.7.1: `equivalence_classes` moves to Tala's new
module `acknowledgement.py`, gains a `profile` argument and an eligibility
flag on each class, and is re-exported from `review.py`. The JS mirror does
not recompute signatures. It enforces coverage using the classes in the
export.*

**Demonstration re-estimate.** Hand-computed by Adam, labelled "synthetic
test result"; QA verifies.

| Snapshot | Before SD-2 (actions / alerts) | With SD-2 | Saving |
|---|---|---|---|
| XA, T1 | 19 / 19 | **13** | 6 (32 %) |
| XA, T2 | 26 / 26 | **20** | 6 (23 %) |

*Wording amended by §9.7.1: read "Saving" as "reduction in review actions
(synthetic test result)". Under R6.4 no figure is called a saving until a
D10 baseline exists. The numbers are unchanged under §9.7.1.*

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

*Amended by §9.7.5 (W6d-Q7, Q9, M-3, M-5):*
- *K0 can be UNKNOWN;*
- *K3 is UNKNOWN when the supplied data does not cover `[as_of − 24 h, as_of]`;*
- *K5 is widened.*

*On the demonstration at T2, K3 becomes UNKNOWN. CALL is retained as before.*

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
- K3 PASS (*superseded by §9.7.5: UNKNOWN, because the data starts at 09:00:00 UTC and the 24 h window is not covered; corrected by §9.9: 08:50:00*);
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
- **NOT VERIFIED** otherwise. The report states one of **four** reasons:
  missing, incomplete, too old, or a verification date after `as_of`
  (`future`, added by §9.7.5 Q13; G-9 closed in W5g).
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
| SD-2 classes, `review_class`, ledger payload, JS mirror *(re-scoped by §9.7.1 and §9.7.7: Tala builds the class logic in W8d, and Omar's W7c keeps the store, ledger, UI and JS-mirror integration)* | Omar, W7c (after W7b) | M (about 3 days) | `review.py`, `workflow.py`, `index.html` workflow part, tests |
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
- SD-5: VERIFIED, NOT VERIFIED (four reasons: missing, incomplete, too_old,
  future) and UNKNOWN; INFERRED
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
| Q3 | Reference-data change plus one trivial repeat | *Superseded by §9.7.2 (W6d-Q4, M-7): the any-version gate is replaced by comparison against the baseline alerts re-assessed under the current reference data. The case in this row still gives no follow-up.* **No follow-up.** If any reference version differs from the baseline, only T1 computed from Rules 1–4 and T7 can create a follow-up. T2, T3, T4, T5, T6, and a T1 caused by Rule 1R, are shown as "changed since approval; possibly due to the reference-data change <old> → <new>", and they create nothing. |
| Q5 | Groups in a system-opened follow-up (C-4) | **Pulled in:** the current groups of A's groups that hold new alerts, plus groups that joined the situation after approval.<br>**Not pulled in** (shown as "related, not in this record", W5b-2): a group the analyst rejected at A's opening, and a group already in another open record.<br>**Removal (additive, W7b):** `remove_groups(incident_id, group_ids, analyst, reason)` in DRAFT or RETURNED, logged as `correlation_rejected`, reason mandatory, and listed in the approval view. `add_groups` (W5b-2) also applies. |
| Q6 | Carried alerts under a higher tier (C-2) | **Apply R3.8 (re-review).** A carried alert counts as reviewed only when its review in A meets the follow-up's tier:<br>- tier A or B: any review;<br>- tier C: an individual review, or an SD-2 class review.<br>Otherwise it is re-reviewed under the follow-up's rules. SD-2 keeps this cheap. This supersedes §9.5.2 (2) "count as reviewed". |
| Q7 | `follow_up_trigger` dedup, and blocking (C-5) | **Confirmed:** written only for a trigger reason not yet recorded. The reason key is (code, situation_key, new value). **Yes, it blocks approval** of a PENDING_APPROVAL follow-up, as R3.17 does: the approver sees the new reason, and the analyst must return and resubmit. Dedup bounds the blocking. |
| Q8 | A human typing `cmon-system` | **Refused and logged** as `access_denied`: impersonating the system actor is governance-relevant (R2.8). It goes in the record's country chain and is rate-limited. |
| Q9 | Name the triggers that are not comparable | **Yes:** "Not comparable with this approval: T2, T4, T5 (snapshot has no customer_impact, conflict_signals, episode_states)". |
| Q10 | Confusable wording | **Rename the R3.16 operator text** to "Record external follow-up reference". The internal ledger action `follow_up_complete` keeps its name, to avoid breaking built code. "Follow-up review required" stays. |

**Sponsor items SD-8 and SD-9.** Both are designed for either answer; each
option is a one-line config.

*Superseded by §9.7.2 and §9.7.3. Owner decided both. SD-8 counts changes in
both directions, so there is no `follow_up_on_decrease` switch: decreases are
always evaluated, and only the thresholds are configurable. SD-9 keeps
`exclude_prior_approvers = False` (the original approver is allowed) and
widens the exclusion to anyone who initiated, prepared or submitted the
follow-up. The table below is kept as history.*

| Item | Default (built) | If Owner picks the other answer |
|---|---|---|
| SD-8: does "changes" mean increases only? | **Increases only** (§9.5 T1–T7). Decreases show only "N alerts after approval, not covered". | Config `follow_up_on_decrease = True` adds decrease triggers:<br>- D1: lower recommendation;<br>- D3: lower tier;<br>- D7: lower maximum severity;<br>- D5: every episode of the record is now RECOVERY_VALIDATED.<br>Each creates a "de-escalation follow-up" that records the new state and never undoes a call already made. Same E precondition and dedup. Expect a follow-up for most approved records once they recover. Size +S (Omar). |
| SD-9: may the original approver approve the follow-up? | **Yes** (§9.5.2 (4); Abd agrees) | Config `exclude_prior_approvers = True`: the R2.9 exclusion set gains the approvers of every record in the `follow_up_of` chain. Approval is refused with "approved an earlier record in this chain". It is logged like a four-eyes violation (R2.8), because it extends the four-eyes rule. Size XS (Omar), plus one JS-mirror line. |

### 9.7 Sponsor decisions SD-6, SD-7, SD-8, SD-9 and the W6d answers (W5d, binding)

Owner's words are verbatim in sponsor-decisions.md: SD-7, SD-8 and SD-9 at
commit cc9b793, SD-6 at commit ace0ccc. Each was approved with modifications
or conditions. This section:
- validates them against §9.5 and §9.6 (superseded text there is marked, not
  deleted);
- answers Abd's W6d questions (ba-w6-notes §8.2 and §8.4) and Lara's A-2 and
  A-4.

**Invariants unchanged.**
- No group, situation, equivalence class, record, follow-up or ledger chain
  ever holds data from two countries. Every rule below runs **inside** one
  country's partition.
- Every alert ID is in exactly one group and, at review level, in exactly one
  class.
- The same input in any order gives the same output.

**Effect on the base demonstration:**
- no group, situation, ranking, lifecycle state, recommendation or
  review-action count changes;
- one checklist line changes: K3 at T2 becomes UNKNOWN (§9.7.5, Q7), and CALL
  is still retained.

#### 9.7.1 SD-7: group acknowledgement with application-specific eligibility

> "Allow group acknowledgement for repeated alerts with equivalent evidence,
> including eligible WARNING alerts. Any material difference in severity,
> affected component, customer impact or evidence requires additional
> review. Preserve all original alerts and audit records. Abd and Adam must
> define application-specific eligibility criteria. Tala must implement the
> logic, and Lara must independently validate false-grouping risks and
> measurable workload reduction."

**One mechanism, not two.** SD-7 decides D3, the question of whether WARNING
groups may use group acknowledgement: yes, subject to eligibility. It also
states SD-2's equivalence test as the condition. Tier A group acknowledgement
and the SD-2 class review therefore become **one mechanism with two
independent inputs**:

| Input | Decides |
|---|---|
| **Tier** (A, B, C; R3.14, R3.3, R3.4; rules unchanged) | what must be shown or reviewed individually |
| **Eligible equivalence class** (signature plus application review profile) | what one acknowledgement action may cover |

| Tier | Review (replaces the §9.6.1 tier table) |
|---|---|
| A | One action per eligible class. A group with one class, the usual case and the R3.14 example, needs exactly **one** action. |
| B | Highlighted alerts (R3.3) individually. The remaining alerts take one action per eligible class. |
| C | One action per eligible class, with the representative shown in full (§9.6.1). |
| all | An alert in an ineligible class, and every UNCLASSIFIED alert, is reviewed individually. |

This resolves **M-9 / W6d-Q12**. Tier A's one-level severity spread, and tier
B's single "rest" review, no longer fall under one action, because a
different severity is a different class. R16.2's test (INFO plus WARNING
gives two actions) holds.

**The signature: nine parts, plus attributes per application (M-1 / Q1).**
Owner's "evidence" means that nothing the analyst would read differently may
be hidden behind a representative. So the §9.6.1 signature gains:
- (8) the `description`, normalised exactly like the title (lower-cased,
  whitespace collapsed, digits kept);
- (9) the `location`;
- (10) the value of each attribute named in the application's
  `signature_attributes` (for example `error_code` or `tablespace`).

Other attributes are not in the signature, because counters and timestamps
would split every class. Instead, the class screen shows, for every member,
**each field whose value differs from the representative** ("XT-303:
attribute `retry_count` 4, representative 2"). Differences in non-signature
fields are therefore never invisible.

**M-2 (impact buckets).** Noted, with no change. A value above threshold
already makes the record tier C with impact OBSERVED, and the per-member
difference list shows the value.

How Owner's four terms map onto the signature:

| Owner's term | How it forces additional review |
|---|---|
| severity | signature part 3; every severity difference is material, with no tolerance band |
| affected component | the grouping key includes `resource_id`, and classes never span groups (R13.3) |
| customer impact | signature part 6 |
| evidence | parts 1, 2, 4, 5, 7, 8, 9 and 10. UNCLASSIFIED is never equivalent. A new alert after a class was reviewed follows §9.6.1. |

**Application review profile (new versioned reference data).** The profile
is a **separate file**, not part of `policies.json`. That keeps the
recovery-policy versions, which reports and the oracle cite, unchanged
(ADR-006).
- `GLOBAL/review_profiles.json` holds exactly one profile, `RP-GLOBAL`, with
  `"application": "*"`, and no country data. This replaces R16.3's "R3.14
  global list" as the fallback. R3.14's tier A list is unchanged.
- `<country>/review_profiles.json` holds application profiles and is
  optional.
- Both files carry `file`, `version`, `country` (absent in GLOBAL) and
  `approved_by_role`, and follow R7.2 and R7.4.
- The file is part of the reference-version set, so §9.7.2 applies to it.

```json
{
  "file": "review_profiles", "country": "XA", "version": 1,
  "profiles": [
    {
      "profile_id": "RP-XA-MB",
      "application": "APP-XA-MB",
      "acknowledgement": {
        "enabled": true,
        "max_severity": "MAJOR",
        "never_class_conditions": ["db_conn_pool_exhausted"],
        "max_class_size": 20,
        "max_class_span_minutes": 60,
        "require_impact_evidence": false,
        "signature_attributes": []
      },
      "follow_up": {
        "severity_step": 1,
        "recurrence": {"count": 3, "window_minutes": 30},
        "impact_step": {"business_txn_failure_rate": "5"}
      }
    }
  ]
}
```

| Field | Type, default | Validation (R7.8: a load error naming file and field unless stated) | Meaning |
|---|---|---|---|
| `profile_id` | string, required | unique within the file; GLOBAL's is `RP-GLOBAL` | cited in every reason |
| `application` | string, required | an application ID in the same country's catalogue (`*` only in GLOBAL); at most one profile per application | scope |
| `acknowledgement.enabled` | bool, required | — | `false`: every alert is reviewed individually, and the application's groups are never tier A |
| `acknowledgement.max_severity` | Severity, required | INFO, WARNING, MINOR or MAJOR. **CRITICAL is a load error.** | ceiling for an eligible class |
| `acknowledgement.never_class_conditions` | list, `[]` | IDs in a dictionary linked to the application; an unknown ID gives a lint warning | these conditions are always individual |
| `acknowledgement.max_class_size` | int, 20 | 2–20 | a larger class is cut into consecutive chunks by `(timestamp, alert_id)`, each needing its own action |
| `acknowledgement.max_class_span_minutes` | int, 60 | 1–60 | a chunk is anchored on its first member, and a member later than anchor + span starts a new chunk (the same anchoring as grouping) |
| `acknowledgement.require_impact_evidence` | bool, `false` | — | `true`: a class is eligible only if every member carries each configured impact field at or below threshold |
| `acknowledgement.signature_attributes` | list, `[]` | attribute names, at most 10 | signature part 10 |
| `follow_up.severity_step` | int, 1 | 1 or 2 | §9.7.2 T7/D7 |
| `follow_up.recurrence.count` / `window_minutes` | int, 5 / 60 | 2–100 / 5–1440 | §9.7.2 T8 |
| `follow_up.impact_step` | map field → decimal string, `{}` | keys must be the application's impact fields; values are positive `Decimal` | §9.7.2 T2 |
| any other key | — | load error | an author must never believe a setting is in force when it is not |

**Abd's proposed fields (Q12): adopted or not, and why.**
- Adopted:
  - "allowed severities" becomes the `max_severity` ceiling, because a set
    that allows MAJOR but not WARNING has no operator meaning;
  - "maximum alerts" becomes `max_class_size`;
  - "maximum span" becomes `max_class_span_minutes`;
  - "impact fields present and below threshold" becomes
    `require_impact_evidence`.
- Not adopted:
  - an allowlist of condition IDs. It would have to change with every
    dictionary release, which couples two approval paths. The denylist plus
    the CRITICAL floor covers the risk.
  - a "criticality ceiling" and "exclude customer-facing". Both are redundant
    with `enabled`, because the profile already belongs to one application
    and its owner decides.

**Resolution (the sentence shown to operators):** "The application's own
profile applies, otherwise the global profile. If a component serves several
applications, the strictest setting of each field applies."
- *Applications of a group:* the set used for `effective_criticality` (I-4):
  the component's application plus its transitive dependants' applications.
  An unmapped component uses RP-GLOBAL.
- *Strictest, per field:*

  | Field | Strictest value |
  |---|---|
  | `enabled` | AND |
  | `max_severity`, `max_class_size`, `max_class_span_minutes`, `severity_step`, `recurrence.count`, `impact_step` (per field) | lowest |
  | `never_class_conditions`, `signature_attributes` | union |
  | `require_impact_evidence` | OR |
  | `window_minutes` | highest |

- This deliberately differs from K6 `mandatory_call` (any `true` wins). K6 is
  a safety obligation. Profiles are owner tuning, bounded by hard floors: no
  CRITICAL class, at most 20 alerts per action, a step of at most 2, and a
  recurrence count of at least 2.

**Eligibility of a class.** Each failed check is a reason shown to the
analyst:
1. no UNCLASSIFIED member;
2. `enabled`;
3. severity ≤ `max_severity`;
4. condition not in `never_class_conditions`;
5. `require_impact_evidence` satisfied.

An ineligible class becomes classes of one, each flagged with its reasons,
for example "reviewed individually: severity CRITICAL above MAJOR (RP-XA-MB
v1)". R3.14 gains "the application's review profile has acknowledgement
enabled".

**Demonstration profiles (synthetic).**

| Profile | Application | enabled | max_severity | never_class | size / span | severity_step | recurrence | impact_step |
|---|---|---|---|---|---|---|---|---|
| RP-GLOBAL v1 | `*` (unmapped, and every application without a profile; also APP-XB-CS) | true | **WARNING** (unknown criticality, D4) | — | 20 / 60 | 1 | 5 in 60 min | — |
| RP-XA-MB v1 | APP-XA-MB (TIER1, customer-facing) | true | MAJOR | `db_conn_pool_exhausted` | 20 / 60 | 1 | **3 in 30 min** | `business_txn_failure_rate`: 5 |
| RP-XA-RPT v1 | APP-XA-RPT (TIER3) | true | MAJOR | — | 20 / 60 | **2** | 10 in 60 min | — |
| RP-XA-BKP v1 | APP-XA-BKP (TIER3) | **false** (synthetic example) | MAJOR | — | 20 / 60 | 1 | 5 in 60 min | — |

**Counts on the demonstration are unchanged.**
- Every rule that could change a count lands on an alert that was already a
  class of one:
  - MB-009 (CRITICAL; excluded condition);
  - MB-018 (MINOR above WARNING, unmapped);
  - MB-019 (BKP disabled);
  - MB-101 and MB-102 (MAJOR above WARNING, RP-GLOBAL).
- `description` and `location` are empty on every demonstration alert.
- No class exceeds 3 alerts or 3 minutes.
- The figures are XA 13 of 19 at T1 and 20 of 26 at T2, and XB 2 of 2 and
  3 of 3. They are reported as "reduction in review actions (synthetic test
  result)", never as a saving (R6.4).

**Interfaces.** Tala builds the logic, as Owner decided. Omar keeps the store.

| Item | Owner, file | Contract |
|---|---|---|
| `ReviewProfile`, `load_review_profiles(...)` | Tala, `reference.py` | validation above; frozen, hashable |
| `resolve_profile(profiles, application_ids) -> ResolvedProfile` | Tala, new `acknowledgement.py` | pure; strictest-wins; carries `(profile_id, version)` for citation |
| `EvidenceClass` (frozen) | Tala, `acknowledgement.py` | fields: `group_id`, `class_key`, `chunk_index`, `representative_alert_id`, `member_alert_ids` (sorted by `(timestamp, alert_id)`), `eligible`, `ineligible_reasons`, `member_differences` |
| `equivalence_classes(group, profile, impact_config) -> tuple[EvidenceClass, ...]` | Tala, `acknowledgement.py`; **re-exported from `review.py`** under the §9.6.1 name | pure, order-independent, sorted by the representative's `(timestamp, alert_id)` |
| `classes_to_dict(classes)` | Tala | used by the report, the snapshot and the export |
| `review_class` in every tier, ledger payload (`basis: "equivalent_evidence"` in every tier, plus `chunk_index`), per-class R3.11 staleness, UI text, approval-view element 6 | Omar, `workflow.py`, `review.py` (W7c) | Omar never edits `acknowledgement.py`, and Tala never edits `review.py` or `workflow.py`. Omar codes against a stub until W8d lands. |
| JS mirror | Omar, `index.html` | **does not recompute signatures.** The export carries `classes_to_dict` output, and the mirror enforces coverage only. This replaces "the JS mirror implements the same rule" (§9.6.1) and R13.11's "computes the same classes". It removes an NFKC and normalisation drift risk and matches R12.20. |

UI wording (R3.18):
- one eligible class: "Mark group reviewed (alerts stay visible and
  recorded)";
- several classes: "Mark these n alerts reviewed (same evidence; alerts stay
  visible and recorded)";
- an ineligible alert shows its reasons.

A PR #1 `group_reviewed` entry without `basis` reads as `"whole_group"`
(legacy), so nothing is rewritten. "(pending D3 confirmation)" is removed.

**Lara's independent validation (R16.4).**
1. *False grouping:* Lara builds the held-out set **V-ACK** from this text,
   never from code. It has one alert pair per material dimension: each of the
   ten signature parts, a different component, arrival after review, a
   CRITICAL repeat, an excluded condition, a disabled application, size and
   span overflow, and a shared component with a stricter neighbour. Each pair
   must be in different classes or reviewed individually. **Target 0, and no
   tolerance.**
2. *Over-splitting:* pairs Lara judges truly equivalent but that are split.
   Reported, with no threshold.
3. *Workload:* actions against alerts per country and snapshot, against one
   action per alert, labelled per R6.2.
4. *Evidence:* every alert is in exactly one class, and is covered exactly
   once at submit.

#### 9.7.2 SD-8: material change in either direction, per-application thresholds

> "Require a linked follow-up review whenever new evidence materially changes
> severity, customer impact, affected services, probable root cause, recovery
> status, recurrence risk or recommended action. Identical duplicate alerts
> alone do not require a new review unless recurrence thresholds are
> exceeded. Preserve the original approved decision. Materiality thresholds
> must be configurable by application. Required administrator escalation must
> never wait for approval."

**Trigger table.** Every §9.5 code keeps its meaning, so R12.3–R12.9 stand.
**D** codes are decreases, with the operator text "Lower than at approval".
**T8** is the only new increase code.

| Owner's factor | Increase | Decrease | Per-application threshold |
|---|---|---|---|
| recommended action | **T1** higher (NO ACTION < MONITOR < CALL) | **D1** lower, including CALL → MONITOR by Rule 1R | none |
| severity | **T7** max severity higher by ≥ `severity_step` | **D7** lower by ≥ `severity_step` | `severity_step`. **Floor:** a change to or from CRITICAL always fires. |
| customer impact | **T2** as R12.4, plus an OBSERVED field whose maximum rose by ≥ `impact_step[field]` | **D2** a field or application OBSERVED in the baseline is no longer OBSERVED | `impact_step` (off by default, so R12.4's test holds) |
| affected services (catalogue applications) | **T6** new affected application, or higher `effective_criticality` | **D6** a baseline application no longer affected, or lower criticality | none |
| probable root cause | **T6** rank-1 candidate differs (a change has no direction) | covered by T6 | none |
| recovery status | **T5** regression (R12.7) | **D5** every problem episode of a situation is now RECOVERY_VALIDATED, and was not in the baseline | none. Per-episode progress alone stays not material. |
| recurrence risk | **T8** for one recurrence key `(resource_id, condition_id or state-stripped token set)`, the problem alerts after the baseline reach `recurrence.count` within `window_minutes`. The window is anchored on the first post-baseline alert of that key, and a later alert outside it anchors a new window. New flapping is T4 (signal 2), and recurrence after recovery is T5. | none (an absence of alerts is not evidence) | `recurrence` |
| risk (SD-4b, kept) | **T3** tier higher; **T4** new conflict signal | none: tier and signals are review-effort measures whose causes have D codes | none |

**Rules carried over:**
- precondition E (§9.6.6 Q1). **T5 and D5** need no new alert, because
  validation and blockers are time-driven;
- R12.21 "not comparable": D5 needs `episode_states`, D2 needs
  `customer_impact`, and T8 needs `alert_index`;
- dedup by (code, `situation_key`, new value), and blocking while
  PENDING_APPROVAL (Q7);
- one open follow-up per approved record, and chaining.

**Reference-data changes: the gate is narrowed (M-7 / W6d-Q4; resolved, not
escalated).** Abd is right that the §9.6.6 Q3 gate is a material conflict: a
routine catalogue release would switch off impact and candidate follow-ups
for every older approved record. The replacement:
- **B′ (re-assessed baseline).** When any reference version, including
  `review_profiles`, differs from the baseline's, the store re-assesses the
  **baseline's own alerts** (snapshot `alert_ids`), with the heartbeats up to
  the baseline's `as_of`, under the **current** reference data. It uses the
  same pure `analyse` call at the baseline's `as_of`. The result is B′.
- **Triggers = compare(B′, current).** Every code is evaluated, T2–T6 and D
  codes included. What changed because of new evidence fires. What changed
  only because of the reference data cancels out, since it is in both B′ and
  current.
- **Explained changes = compare(B, B′).** They are shown as "Changed since
  approval, explained by the reference-data change <file> <old> → <new>:
  <code> <reason>". They create nothing. When a follow-up is created anyway,
  they are listed in its `follow_up_required` payload under the separate key
  `reference_explained`. This answers **Q5**: yes, listed, under a separate
  key, with the code prefix as Abd wrote.
- R12.11 (a) (no new alert) falls out naturally. With no new alert and no
  time-driven change, B′ equals current, so nothing fires (case A9 is
  unchanged).
- The Rule 1R question in Q5 disappears. A T1 caused by Rule 1R under new
  reference data is in compare(B, B′). A T1 caused by new evidence is in
  compare(B′, current). Nothing has to tell them apart by rule ID.
- *Fallback:* a baseline without `alert_ids` cannot be re-assessed. It keeps
  the old §9.6.6 Q3 gate, and the record says "re-assessment not possible
  (older snapshot); reference-change gate applied".
- Cost: one extra analysis per approved record per update, only while
  versions differ. Determinism: B′ is a pure function of (alerts, heartbeats,
  reference, `as_of`).
- Abd re-derives cases A11 and A12. A11, a new leading candidate caused by
  a new alert, now **creates** a T6 follow-up.
  *Corrected by §9.8: A11 as written (a repeat plus a catalogue release)
  still creates nothing. The scenario meant here is Abd's new case A13.*

**Thresholds.**
- They are resolved from the review profiles of every application of every
  component in the record's situations, using the current versions.
- They are stored in the snapshot as `follow_up_thresholds`, with each
  `(profile_id, version)`.
- Every reason names its threshold and source (R12.23 c), for example: "T8
  Calculated by rule: 3 problem alerts of interface_errors on mb-net-sw01
  within 30 min after approval (threshold 3 in 30 min, RP-XA-MB v1): …".
  *Superseded by §9.8 (W6e-M2): T8 fires when the count **exceeds** the
  threshold. The corrected example has 4 alerts and reads "(more than 3 in
  30 min, RP-XA-MB v1)".*

**Not material (replaces R12.10 (a), (b), (g)):**
- (a) repeats below the recurrence threshold;
- (b) recovery alerts and per-episode recovery progress, unless D5 fires;
- (g) a lower tier, or a conflict signal disappearing, on its own.

(c)–(f) are unchanged.

**Escalation never waits (SD-1, R3.12; tests required):**
- `record_call` is accepted on any record in any status, including while a
  follow-up is open, blocked or pending.
- No trigger, follow-up or block gates it.
- When T1 reaches CALL, or K6 `mandatory_call` is `true`, the approved record
  and the follow-up both show "Administrator call recommended now; no approval
  is needed to call. CMON sends nothing."
- A D1 or D5 follow-up never removes, rewords or questions a call that was
  already recorded.

**Comparator (amends §9.5.3):**
`material_changes(baseline_snapshot, current_snapshot, new_alert_ids, thresholds, reassessed_baseline=None) -> tuple[Statement, ...]`
- table-driven, with one row per code (direction, factor, threshold);
- Tala adds two snapshot keys:
  - `alert_index`: `{alert_id, timestamp, resource_id, condition_key, event_type}` per alert;
  - `follow_up_thresholds`.

**Effect on W7b.**
- Omar starts W7b now as §9.5 plus §9.6.6. Only two structural requirements
  apply: the table-driven comparator, and the `thresholds` parameter, which
  defaults to an RP-GLOBAL constant until Tala's resolver lands.
- The old Q3 gate is **not** built, except as the fallback.
- Nothing already designed is discarded. R12.10 (a), (b) and (g) are simply
  not coded as "not material".
- Then **W7b-2** (S–M, about 3 days): D1, D2, D5, D6 and D7, T8, the step and
  floor, `impact_step`, B′ re-assessment, the escalation banner, and tests.

**Expected follow-up volume** (Adam's hand estimate, synthetic, for Lara to
verify):
- **Base demonstration and oracle: 0.** There are no approved records.
- **Hypothetical: approve at T1, re-evaluate at T2: 0.**
  - E holds (MB-020 to MB-026; MB-103 in XB).
  - The recommendation stays CALL, max severity stays CRITICAL, and impact
    stays UNKNOWN.
  - No episode regresses.
  - D5 does not fire: the net episode (MB-026) and the CRITICAL pool episode
    are not validated, and in XB MB-102 has no recovery.
  - T8: there is 1 post-approval interface_errors alert, against a threshold
    of 3.
  - XA's 7 new alerts and XB's 1 are listed as "not covered by this
    decision".
  - The leading candidate is assumed unchanged. Lara confirms it from the
    oracle.
- **V-RECUR**, approved at T1: **1** (T5). **V-IMPACT-HI** applied after a
  T1 approval: **1** (T2).
  *Corrected by §9.9: V-RECUR gives 1 through T4 (signal 2), and V-IMPACT-HI
  gives 0 (impact already OBSERVED at T1).*
- **Steady state:** about **one follow-up per approved situation that later
  fully recovers** (D5), plus one per regression or threshold crossing. One
  open follow-up per record bounds it. This is the main cost of SD-8, and
  Lara measures it next to the SD-7 reduction (C-5 below).

#### 9.7.3 SD-9: independence for follow-up approval (M-10 / W6d-Q11)

> "Any authorized approver within the relevant country and service scope may
> approve a follow-up review, provided they did not initiate, prepare or
> submit that review. The original approver may approve again if
> independence requirements are satisfied. Enforce authenticated identities,
> role-based access and country segregation before any real-data pilot or
> production deployment. Preserve the complete approval history."

| Term | Definition (compared after R2.9 normalisation) |
|---|---|
| initiated | The human actor of the record's `opened` entry. **When `cmon-system` opened the follow-up, no human initiated it.** The system can never approve, and the first human to act on it is caught by "prepared". There is no manual follow-up creation in this delivery. |
| prepared | Defined **by exclusion**, so a future action cannot slip through. It is every human-actor entry on the record **except** `returned`, `approved`, `administrator_called`, `follow_up_complete` and `access_denied`. Today that means `reviewed`, `group_reviewed` (including class reviews), `correlation_accepted` and `correlation_rejected` (including `add_groups` and `remove_groups`), and any note or edit entry. This **confirms and generalises Abd's reading.** |
| submitted | The actor of any `submitted` entry. |

Why the exceptions:
- a returner acts as an approver;
- **recording an administrator call never disqualifies anyone**, because
  otherwise people would hesitate to call (SD-1);
- `follow_up_complete` comes after approval.

The original approver and the original submitter are allowed unless they are
in the follow-up's own exclusion set. `exclude_prior_approvers` stays
`False`.

**Ordinary records (Q11, second part): the same rule (resolved).** One
independence rule is easier to explain than two. It only tightens four-eyes.
The cost: a reviewer who did not submit can no longer approve. R2.9 gains
"prepared". Lara flags any PR #1 test that relied on the old behaviour. Size
XS.

**Complete approval history.** Every `submitted`, `returned` and `approved`
entry is kept, as today. The approval view gains element 15, "Approval
history of this chain". It lists every record in the `follow_up_of` chain,
oldest first, with submitters, returners (with comments), approver and times.
It is read from the ledger and never stored separately (S, Omar, W7b-1).

**Pre-pilot gate; disclosed limit TD-2.**
- In the prototype:
  - typed names with R2.9 normalisation;
  - the synthetic **country** scope of R10.9;
  - **no service scope**;
  - no proof of identity.
  It prevents accidental self-approval only, and the PR description says so.
- Production, at the gate:
  - an SSO identity;
  - a role grant `(role, country, application set)`, where the application
    set from the catalogue is the "service scope";
  - approval needs the approver role in the record's country, over every
    application of its situations;
  - the same exclusion rule, comparing identity IDs instead of names.

#### 9.7.4 SD-6: legacy views, TD-1 remediation and centralized management visibility (M-12 / W6d-Q14)

> "Accept the legacy multi-country views limitation for synthetic-data
> demonstrations only. Clearly label non-segregated legacy views. Maintain
> API-level country segregation for all new intelligence features. Record
> the limitation as technical debt. Implement and independently validate
> API-level country segregation before any real-data pilot or production
> deployment. Support authorized centralized management visibility across
> countries."

**In this delivery (Omar, XS–S):**
- the R10.10 label, as built;
- the **R10.12 tagging rule**:
  - built-in datasets (shift, demo, synthetic generator) are synthetic by
    construction;
  - a file is accepted unscoped only if **every** alert carries the R6.2
    environment tag `synthetic`. Otherwise start-up is refused with the R10.12
    message. A file-level tag is not enough, because a mixed file must not
    pass;
- R10.13: every new route is country-scoped. This covers class reviews,
  follow-ups, the K0–K6 checklist, contacts and chain history.

**TD-1 remediation design (pre-pilot, Increment 3; Omar M, about 3 days;
Lara validates):**
1. Remove the unscoped mode. Every start resolves a **country scope set**:
   `--country XA`, or `--countries XA,XB` for the management mode. Legacy
   datasets are partitioned by `country` at load, as the mobile dataset is.
2. Every route, legacy included, requires `?country=` within the scope set
   and meets R10.3 (a)–(c) with no exception. Every response holds one
   country.
3. R10.10 and R10.12 are then deleted (R10.14 b).
4. Exit: Lara's route audit, all PASS from her own run. TD-1 then closes.

**Centralized management visibility: no conflict with the hard rule.** The
hard rule governs groups and the other evidence containers. Showing several
countries **side by side** puts no two countries into one container. Design:
- **Composition, not mixing.** The page is assembled in the browser from
  per-country responses (`GET /api/management/summary?country=XA`, then the
  same for XB). Each response comes from that country's own pipeline. **No
  endpoint returns two countries' data**, so R10.3, R10.7 and R10.13 hold.
- **Read-only.** The mode registers GET routes only. POST returns 404. There
  are no workflow, review or call controls.
- **Panel content, per country:**
  - open records by status;
  - situations by recommendation and tier;
  - open follow-ups with their codes;
  - review actions against alerts (labelled synthetic);
  - TD and gate status.

  Every figure carries its country. Drill-down goes to that country's scoped
  view.
- **Totals (Q14): none in this delivery, and R10.7 stands.**
  - Abd's position: totals need Owner.
  - My position: a total over figures the role can already see breaks no
    segregation rule. Whether to show a bank-wide row is a presentation and
    regulatory choice that depends on PR-11 (regulatory validation of
    centralised deployment).
  - Both positions lead to the same build now: side by side only. Owner is
    asked only if management wants a bank-wide total row (see 9.7.6).
- **Logging.** Each panel load writes one `management_viewed` entry in
  **that** country's chain, under the pseudo-record `"management-view"`. The
  payload holds the actor, the role and the panel, and never another
  country's code or data. It is rate-limited as R2.8 (b). R2.7 gains the
  action.
- **Authorization** is TD-2. In production, the role `management_viewer` is
  granted per country, and the scope set equals the granted countries. In the
  prototype the mode is synthetic-only (R10.12 applies), shows the banner
  "Management view (prototype): role not authenticated (TD-2)", and is built
  in **Increment 3** with TD-1. Until then R10.15 is "not built".

#### 9.7.5 Answers to Abd's W6d questions and Lara's A-2 and A-4

| # | Ruling |
|---|---|
| Q1 (M-1) | Signature parts 8–10, plus a per-member difference list (§9.7.1). |
| Q2 | `review_class` is offered in **every** tier (§9.7.1). Refusals are shown and **not logged**: an ineligible or stale class key, and "Mark group reviewed" on a group with several classes. This is the same category as the R2.8 no-entry list. R13.9 is replaced: tier A and B counts are unchanged on the R3.14 example and the demonstration, **not** in general. |
| Q3 | With Rule 2 also holding: "CALL retained: Rule 2 also applies (<Rule 2 reason, alert IDs>); recovery checks cannot change this recommendation." The checklist is still shown. No K line is printed as "CALL retained". |
| Q4 (M-7) | **Narrowed** by B′ re-assessment (§9.7.2). Not escalated. |
| Q5 | Listed under `reference_explained`, with the code prefix as Abd wrote. The Rule 1R distinction is no longer needed (§9.7.2). |
| Q6 | `carried_reviewed_ids` lists **every** alert reviewed in the approved record, for audit. Whether each one counts is **derived** at submit under the current tier, never stored, so a later tier change needs no rewrite. The view shows "review again" for those that do not count. |
| Q7 (M-5) | **Yes.** K3 is UNKNOWN when the supplied data for that country starts after `as_of − 24 h`. The data start is the dataset's optional `coverage_start`, otherwise the earliest alert or heartbeat of that country. Text: "K3 UNKNOWN: no data before <time> UTC; 24 h window not covered". **Demonstration T2: K3 UNKNOWN** (data starts 09:00:00; *corrected by §9.9: 08:50:00, the first heartbeat*); CALL is retained anyway. V-SD3 gains `coverage_start` 24 h before `as_of`, so it can still PASS. |
| Q8 | Confirmed: FAIL, then UNKNOWN, then PASS. K6 with one application `false` and another without the field is **UNKNOWN**. |
| Q9 | **Yes.** K0 is UNKNOWN when every non-validated CRITICAL episode is RECOVERY_DETECTED and its only blockers are "monitoring availability UNKNOWN". A running quiet period, missing required confirmation, flapping, DETECTED or ONGOING are FAIL. The demonstration's K0 stays FAIL (confirmation missing). |
| Q10 (M-3, M-4, M-6) | **K5 widened (safe direction, resolved):** FAIL when any other problem episode above INFO in the situation is DETECTED, ONGOING or RECOVERY_DETECTED, when **any** conflict signal 1–5 is present, or when M2 or M3 is raised on a CRITICAL component. UNKNOWN when any other M-item that means missing evidence (M1, M1s, M5, M11) concerns a CRITICAL component. Anything outside the situation is out of scope and is a stated limit. **K6** stays one CMON flag: absent means UNKNOWN, which keeps CALL, so Rule 1R stays inactive until policy owners set `mandatory_call: false` under R7.2. Bank escalation policies held outside CMON are a stated limit. **10 min and 24 h** are configurable defaults, confirmed by policy owners through D8, not by the sponsor. Every change I made here keeps CALL more often, so none weakens SD-3. See 9.7.6 for Owner. |
| Q11 (M-10) | §9.7.3. Confirmed and generalised. It also applies to ordinary records. |
| Q12 (M-9) | §9.7.1. |
| Q13 | `verified_on` after `as_of` gives **NOT VERIFIED**. Texts: VERIFIED "ownership VERIFIED (source <s>, verified <date> by <role>, <n> days before as_of; <catalogue>)", with "by <role>" left out when absent; incomplete "ownership NOT VERIFIED (verification record incomplete: <field> missing; <catalogue>)"; too old "ownership NOT VERIFIED (verified <date>, <n> days before as_of; maximum <max> days; <catalogue>)"; future "ownership NOT VERIFIED (verification date <date> is after as_of; <catalogue>)". |
| Q14 (M-12) | §9.7.4: side by side only. |
| Q15 | **Yes.** The group line reads "Group: CALL ADMINISTRATOR (Rule 1). Situation: MONITOR under Rule 1R (all recovery checks passed; see checklist)." |
| Q16 (A-2) | At **submit and approve only**, the O-2 recompute compares the **whole assessment snapshot** (by hash), not only recommendation, rule and evidence. If anything differs, a new `system_recommended` entry is written first, so the SD-8 baseline is exactly what the approver saw. Between those moments, R2.4 (b) is unchanged, which avoids ledger noise. R3.15 element 3 adds one informational line, "Assessment details changed since submission: <keys>". |
| Q17 (A-4) | The rule depends on whether the serving process holds the target chain. If it does (a future centralised deployment), the refusal is written in the **target** chain (W5b-3, O-6). If it does not (a prototype single-country server), it is written in the **serving** country's chain under the pseudo-record `"out-of-scope"`, with the actor, the actor's scope, the route, the target country code, and the requested ID **only as a truncated SHA-256 of (country, ID)**. That is one documented piece of foreign-related content, and it never holds a raw foreign ID. The refusal is never dropped. QA reads it through the documented ledger read with `?country=<serving>`. Production adds the SIEM copy to the target's security team. |

#### 9.7.6 Conflicts with the design, and what needs Owner

| # | Conflict | Resolution |
|---|---|---|
| C-1 (M-9) | SD-7 against tier A severity spread and tier B "rest" review | One action per eligible class in every tier. Counts unchanged. |
| C-2 (M-1) | "Equivalent evidence" against a signature that omits description and attributes | Parts 8–10, plus a difference list. |
| C-3 | SD-7 names Tala; §9.6.4 gave the classes to Omar | Logic to Tala, store to Omar, with a file-ownership rule and a stub. |
| C-4 (M-8) | SD-8 "either direction" against R12.10 (g) and the increases-only default | D codes, always on. No switch, because her words leave none. |
| C-5 | SD-8's D5 adds about one follow-up per recovered approved situation, which works against SD-7's workload aim | Her words are followed. The volume is disclosed and measured. *Inform Owner.* |
| C-6 (M-7) | The any-version reference gate switches off impact and candidate follow-ups | **Material; resolved** by B′ re-assessment, so the gate no longer suppresses new evidence. |
| C-7 | Per-application thresholds, but a situation spans several applications | Strictest, with hard floors. |
| C-8 (M-11) | SD-9 and SD-6 "authorized" cannot be enforced without identities. CMON has no service scope. | TD-2, the pre-pilot gate Owner set. Service scope is the catalogue application set. |
| C-9 (M-10) | SD-9 covers follow-ups only; R2.9 is narrower | One rule for all records. |
| C-10 (M-12) | Central view against R10.7 and R10.13 | Composed, read-only, logged per country, no totals now. |
| C-11 | "Measurable workload reduction" against R6.4 | Reported as a reduction in review actions (synthetic), not a saving. |
| C-12 | §9.6.1 let CRITICAL repeats share a class | CRITICAL is never class-eligible. This falls within the criteria Owner delegated. No demonstration change. |
| C-13 (M-3, M-5) | SD-3 "insufficient evidence keeps CALL" against a narrow K5 and a K3 that passes on short data | K5 widened, and K3 UNKNOWN. Safe direction. |

**ESCALATE TO EMI: none.** Every conflict above is resolved within the
decisions she made or delegated. Abd proposed two items for her, and here is
my view of each so the coordinator can decide:
- **Q10.** After C-13, nothing in SD-3 needs her decision. Abd's position is
  that she should accept K5 and K6 as written. I recommend sending it as
  **information**: "Rule 1R stays inactive until policy owners set
  `mandatory_call: false`; escalation policies held outside CMON are not
  checked; the 10 min and 24 h values are confirmed by policy owners."
- **Q14.** No decision is needed for this delivery. Ask her **only** if
  management wants a bank-wide total row. That is a yes or no, subject to
  PR-11.
- **C-5:** information only.

#### 9.7.7 Sizes and order of work

| Order | Person | Item | Size | Depends on |
|---|---|---|---|---|
| 1 | Omar | W7a-fix2 (in flight) | — | — |
| 1 | Tala | Snapshot keys (§9.5.1, `alert_ids`, `alert_index`, `follow_up_thresholds`) | S (1 day) | — |
| 2 | Omar | **W7b-1:** §9.5 plus §9.6.6 with a table-driven comparator and the `thresholds` parameter; SD-9 exclusion for all records; element 15; the A-2 snapshot-hash rule; the A-4 logging rule | M+S (about 5 days) | Tala's keys, before integration |
| 2 | Tala | **W8d:** `review_profiles` loader; `resolve_profile`; `FollowUpThresholds`; `equivalence_classes` with parts 8–10, chunks, eligibility and difference list; `classes_to_dict`; four demonstration profile files | M (about 3 days) | — |
| 3 | Omar | **W7b-2:** D1, D2, D5, D6 and D7, T8, the step and floor, `impact_step`, B′ re-assessment, the escalation banner | S–M (about 3 days) | W8d, W7b-1 |
| 3 | Tala | W8c (SD-3, SD-5), plus the K0, K3 and K5 changes, `coverage_start`, the Q13 texts, the Q3 and Q15 wording | M+S (about 3–4 days) | — |
| 4 | Omar | **W7c (re-scoped):** `review_class` in every tier; refusals; `basis` and `chunk_index`; per-class staleness; UI; class export; JS-mirror coverage; SD-3 override direction; R10.12 start-up rule | M (about 3 days) | W8d |
| 4 | Lara | W10 as queued, then **W10d:** V-ACK and false-grouping metrics; workload table; one V-FU sequence per new code and per B′ case; D5 volume; SD-9 exclusion matrix (including "a call does not disqualify"); R10.12; R10.13 route audit | M+S (about 4 days) | W7b-2, W7c |
| 5 (Increment 3, pre-pilot) | Omar | TD-1 remediation; management mode | M + S–M | TD-2 for authorization |
| 5 | Lara | TD-1 exit validation | S | TD-1 |

Tala's keys and W8d are on the critical path for W7b-2 and W7c, so W8d goes
before W8c. The coordinator may swap them. Then only W7b-2 and W7c wait.

**QA oracle: changes flagged only, not edited.**
- Section 8, review effort: the numbers are unchanged (XA 13 of 19 and 20 of
  26; XB 2 of 2 and 3 of 3). "Saving" is relabelled.
- Section 8, explanation at T2: **K3 UNKNOWN** (it was PASS), with "no data
  before 09:00:00 UTC". CALL is retained.
- New "reviewed individually" reasons, if the oracle lists class
  composition, for MB-009, MB-018, MB-019, MB-101 and MB-102 (wording in
  §9.7.1).
- Tier A output loses "(pending D3 confirmation)".
- The reference versions gain `review_profiles` (GLOBAL v1, XA v1).
- V-SD3 gains `coverage_start`, and its expected K5 must hold under the
  widened rule.
- New variants V-ACK and V-FU. Lara derives their values from §9.7, and Adam
  computes them on request.
- Nothing else changes in groups, situations, ranking, lifecycle,
  recommendations or follow-up counts.

**For Abd:** reword the following rows.

| Area | Rows |
|---|---|
| SD-7 | R3.2, R3.3, R3.14, R13.1, R13.9, R13.11, R16.2–R16.4 |
| SD-9 | R2.9 ("prepared"), R12.17 |
| SD-8 | R12.10, R12.11 (B′; re-derive A11 and A12), R12.23 (table), R2.7 (`management_viewed`, `reference_explained`) |
| SD-3 | R14.4, R14.7, R14.9 |
| SD-5 | R15.2, R15.3 |
| SD-6 | R10.12, R10.15 |
| A-2 | R2.4 |
| A-4 | R2.8 (b) |

Also add one worked case per new code: D1, D2, D5, D6, D7, T8 and the
CRITICAL floor.

*Adam (Lead AI Architect), W5d, 2026-12-22.*

### 9.8 Answers to Abd's W6e (W5e, binding)

Input: ba-w6-notes §9. Everything here amends §9.7. The QA oracle is
affected only where flagged at the end.

**A11 and A12: confirmed.**
- Abd is right. A11 as written (a repeat plus a catalogue release) gives
  compare(B′, current) = empty and creates **nothing**. My §9.7.2 sentence
  described a different scenario, which is now case **A13** (a new alert
  makes a new leading candidate, giving T6). §9.7.2 is marked accordingly.
- A12 gives T1 and T7, with **T3 and T6** under `reference_explained`.
- A11's inputs stay as they are.

**W6e-M1 (now SD-10 with Owner).** Abd's position: a global CRITICAL floor and
a WARNING ceiling in RP-GLOBAL take back part of SD-2's explicit YES, and
worked example C goes from 6 actions to 8. Mine: it is the safe direction,
and it changes no demonstration count. It is right that Owner decides. Until
she does, the rows follow §9.7. Either answer is a configuration change of
size XS:
- If she allows CRITICAL repeats to share a class, `max_severity` accepts
  CRITICAL (the load error is removed). RP-GLOBAL's ceiling is then set to
  whatever she states, and the 20-alert floor stays.
- If she keeps them individual, nothing changes.

| # | Ruling |
|---|---|
| W6e-M2 / Q1 | **Follow Owner's word "exceeded".** T8 fires when the number of post-baseline problem alerts of one key in one window is **greater than** `recurrence.count`. Exactly `count` alerts do not fire. The field keeps its name, and its meaning is "repeats allowed". Operator text: "more than <count> in <window> min". Effect on the demonstration profiles: RP-XA-MB fires on the 4th repeat, RP-GLOBAL on the 6th (Abd's R12.28 example of 6 against 5 already fits), and RP-XA-RPT on the 11th. The hypothetical T1→T2 estimate is unchanged at 0 (1 repeat). The validation range stays 2–100. |
| Q2 | **Inclusive.** An alert belongs to the window when `alert.timestamp − anchor.timestamp ≤ window_minutes`. This matches grouping (`grouping.py`), the class span and K3. An alert at exactly anchor + window counts. The first alert later than that anchors a new window. |
| Q3 | **Yes.** D5 satisfies precondition E, as T5 does, and for every code. Both are time-driven: a quiet period ending or a source going silent is new evidence even with no new alert. So D1 together with D5 and no new alert fires both, for example when validation enables Rule 1R. Under a reference change, B′ still separates what the reference data explains. |
| Q4 | **One reason per recurrence key per baseline.** The dedup "new value" for T8 is the recurrence key `(resource_id, condition_key)`. A later window crossing on the same key, while the same follow-up is open, writes **no** further `follow_up_trigger`. The follow-up view shows the current count as information. This bounds the R12.15 approval blocking for a noisy source: the approver already knows the condition recurs. Once that follow-up is approved it becomes the baseline, and a new crossing fires again. A crossing on a **different** key is a new reason. |
| Q5 | The tag is an alert **attribute** named `environment`, in `Alert.attributes`, so the model is unchanged. It is accepted only when the value, trimmed, equals `synthetic` exactly (case-sensitive). An absent attribute, or any other value, refuses unscoped start-up (R10.12). Built-in datasets are synthetic by construction and need no tag. Omar's loaders add it to the built-in files only if they are ever exported as files. |
| Q6 | **16 hex characters** (64 bits) of SHA-256 over the UTF-8 bytes of `<country>` + U+001F + `<requested ID>`. This is pseudonymisation against casual reading, **not** secrecy: alert IDs have little entropy, so the hash could be brute-forced. Production replaces it with a keyed HMAC whose key is held by Security (production track), and the SIEM copy is the real control. Stated as a limit. |
| Q7 | Broken-chain recovery: see below. |
| Q8 | **Confirmed.** R9.13 is a display rule for the record view only. The `assessment_snapshot` (including `customer_impact`), the tier, and T2/D2 remain **per situation**, unchanged. Nothing in R9.13 writes a ledger entry or changes a trigger. |
| Q9 | Exact texts: below. |

**Q7: broken-chain recovery and where (f) refusals go.**

*While the chain is broken:*
- Nothing is appended to the broken chain. Extending untrusted history would
  make it look continuous.
- The **(f) refusals** and the **calls accepted under R2.10** are written to a
  separate per-country **side log**, `ledger/<country>/side-<first bad seq>.jsonl`.
  - The side log is its own hash chain.
  - Its genesis entry records the first bad seq, the broken head hash and the
    detection time.
  - It follows R2.8's rate limit and count rule.
- A call is never lost.

*A side log that itself fails verification* (Q7a, W5h, answering Lara's
Q7-11, binding). The same rule applies: never extend untrusted history.
1. **Verify before appending.** The active side log is verified before every
   append, and on load. These logs are small, so the cost is negligible.
2. **Never append to a broken side log.** If it fails, the next entry opens a
   **successor side log** `ledger/<country>/side-<first bad main seq>-<k>.jsonl`.
   - `k` starts at 2. The first side log keeps its name
     `side-<first bad main seq>.jsonl`.
   - Its genesis entry `side_log_opened` records:
     - everything the first genesis records (main chain first bad seq,
       broken head hash, detection time);
     - the predecessor side log's name;
     - its first bad seq;
     - the SHA-256 of its file;
     - the predecessor's last verified seq.
   - The call or refusal that triggered the check is written to the
     successor, so **a call is never lost**.
3. **Keep the broken side log as evidence.** It is left unchanged, never
   deleted, and its file is quarantined with the main chain at restoration
   step 1. Only the newest side log that verifies is ever appended to. R2.8
   rate limits and counts apply to that active side log.
4. **Display.** The record's call line names the side log the call is in.
   Calls in a broken side log stay visible, with the suffix "(side log
   side-<n> failed verification at seq <m>; not verifiable)". The read-only
   banner is unchanged.
5. **Restoration (step 4, Carry calls) refined.**
   - Calls are carried from every side log, in name order. Only entries
     **before** that log's first bad seq are carried.
   - Entries at or after it are **not** re-appended. They are listed in the
     `chain_restored` payload as unverifiable side-log entries, and, as in
     step 6, the people who made those calls re-record them.
   - The `chain_restored` payload lists every side log with its name, head
     hash, count and verification result.
6. **Production.** A side-log failure is a security event. It is raised with
   the main-chain failure under the bank's security-incident procedure. There
   is no cap on `k`, because refusing to record a call would break R2.10.

*Q7-11 retest (for Lara).* After tampering with side seq 4:
- The next call goes to `side-3-2.jsonl`, whose genesis cites `side-3` (first
  bad seq 4, its file hash and last verified seq 3).
- `side-3` keeps its 35 entries.
- The record shows all 36 calls, with the suffix on the side-3 calls.
- `side-3-2` verifies.

*Restoration:* a two-person action, recorded, and never an in-place edit.
1. **Quarantine.** The broken chain file is copied unchanged to
   `ledger/<country>/quarantine/<UTC time>-broken.jsonl`, and its SHA-256 is
   recorded. It is evidence and is never deleted.
2. **Restore** from the last verified copy:
   - in production, write-once storage, checked against the latest external
     anchor (D22);
   - in the prototype, an operator-supplied backup file.

   The restored chain must verify (R2.5). In production its head must also
   match the anchor. Entries after the last good seq that cannot be verified
   are **not** re-inserted; they stay in quarantine.
3. **Record.** The restorer (a platform administrator) and an approver who is
   a different person under R2.9 append one `chain_restored` entry to the
   restored chain. Its payload holds:
   - the first bad seq;
   - the quarantine file name and hash;
   - the restored head seq and hash;
   - the restoration source;
   - the quarantined seqs that were lost;
   - the side-log name, head hash and count;
   - a reason.
4. **Carry calls.** Each `administrator_called` from the side log is
   re-appended with its original actor and time, plus
   `recorded_during_broken_chain: true` and its side-log seq. The side log is
   kept, not merged. Refusals are not re-appended.
5. **Unlock** happens only after the chain, including `chain_restored`,
   verifies.
6. **Lost human actions** (quarantined reviews, submissions, approvals) are
   **not replayed**, because replay would launder unverifiable entries. Each
   affected record shows "entries after seq <n> quarantined on <date>; repeat
   these actions", and the humans redo them.
7. **No good copy exists.** The country's existing records stay read-only
   permanently, as evidence. The same two people may start a **successor
   chain**. Its genesis entry `chain_successor` cites the quarantine hash and
   the last good seq, and new records open on it.

*Delivery:*
- Prototype: an offline command for steps 1–5 and 7. Omar, size S, in
  Increment 3. It is not needed for the demonstration.
- Until it exists, restoring the original entry stays the only unlock (R2.10
  as written).
- Production wraps this in the bank's security-incident procedure.

**Q9: exact texts.**
- **Explained change:** "Changed since approval, explained by the
  reference-data change <file> v<old> → v<new>: <code> <one-line reason>".
  With several files, list them in file-name order, separated by ", ".
- **Ineligibility reasons**, in check order, joined by "; ", each after the
  prefix "reviewed individually: ":
  - "UNCLASSIFIED alert";
  - "acknowledgement disabled (<profile> v<n>)";
  - "severity <S> above <MAX> (<profile> v<n>)";
  - "condition <id> excluded (<profile> v<n>)";
  - "impact evidence required: <field> absent (<profile> v<n>)", or
    "impact evidence required: <field> <value> above threshold <t>
    (<profile> v<n>)".
- **Chunking is not ineligibility.** "part <k> of <m>: split at <size>
  alerts (<profile> v<n>)", or "split at <span> min (<profile> v<n>)".
- **Cited profile:** when several applications apply, cite the profile that
  set the strictest value. On a tie, cite the lowest `profile_id`.

**Items for Owner.** Abd's list is SD-10 / W6e-M1 (a decision), plus Q10,
C-5 / W6e-M3, W6e-M4, W6e-M5 and W6e-M6 (information). I agree with that
list and add nothing. W6e-M2 is resolved here by following her word.

**QA oracle: flagged only.** There is no base-demonstration change. T8
boundary cases are expected to fire at count + 1. Lara's V-FU T8 sequences
use the "exceeded" rule and the inclusive window edge.

*Adam (Lead AI Architect), W5e, 2026-12-22.*

### 9.9 Corrections after the W7b-1 and W8c merges (W5f, binding)

Input: Zain's runs after W7b-1 and W8c were merged. All three findings are
mine. They are errors in the text or the estimate, not in the code. No rule
changes, no Owner item.

| # | Finding | Ruling | Effect |
|---|---|---|---|
| 9.9-1 | §9.7.5 Q7 and §9.6.2 say the T2 data starts at **09:00:00**. The Q7 rule (`coverage_start`, otherwise the earliest alert **or heartbeat** of the country) gives **08:50:00**, because the heartbeats start then. | **Keep the rule and correct the text.** The rule is the right one, because a heartbeat is evidence that the data covers that time. The text was computed from the alerts only. Read every "09:00:00" in §9.6.2 and §9.7.5 as **08:50:00**. | K3 is still **UNKNOWN** at T2 (as_of − 24 h is far earlier than 08:50), and CALL is still retained. Only the K3 reason text changes: "K3 UNKNOWN: no data before 08:50:00 UTC; 24 h window not covered". |
| 9.9-2 | §9.7.2 estimated V-RECUR (approved at T1) at 1 follow-up through **T5**. The build gives 1 follow-up through **T4** (conflict signal 2, flapping). | **The build is right.** T5 is a regression from a recovery state *recorded in the baseline*. At the T1 baseline the storage episode had no recovery yet (the recovery groups arrive at T2), so there is nothing to regress from. The MBR-1 repeat after the T2 recovery makes a new problem–recovery cycle, which raises flapping, signal 2, so **T4** fires. My estimate assumed the recovery was already in the T1 baseline. | Count unchanged (**1**). Code: **T4** instead of T5. |
| 9.9-3 | §9.7.2 estimated V-IMPACT-HI "applied after a T1 approval" at 1 follow-up through **T2**. The build gives **0** for approve at T1 and re-check at T2. | **The build is right.** The variant sets `business_txn_failure_rate = 12` on MB-014, a T1 alert, with `evaluate_at: null`, so impact is already **OBSERVED in the T1 baseline**. At T2 the field and value are unchanged: no new observation, no rise ≥ `impact_step` (5), so neither T2 nor D2 fires. My estimate treated the variant as if the value arrived after approval, which this variant file does not do. | Count **0** for V-IMPACT-HI (T1 → T2). Testing a T2 trigger needs a different sequence (below). |

**Corrected expected follow-up volume** (replaces the V-RECUR and V-IMPACT-HI
line in §9.7.2; synthetic test results for Lara to confirm from her own run):
- base demonstration and oracle: 0 (unchanged);
- hypothetical approve at T1, re-evaluate at T2: 0 (unchanged);
- **V-RECUR**, approved at T1: **1, through T4** (signal 2);
- **V-IMPACT-HI**, approved at T1 and re-checked at T2: **0** (impact already
  OBSERVED at baseline).

**Covering T2 is still needed.** Lara adds one V-FU sequence where the impact
field above threshold first appears **after** the baseline: a
`business_txn_failure_rate` above 5 on an alert that exists only at T2, on a
component of APP-XA-MB. Expected result: **1 follow-up, T2**. She builds it
from this text, not from code (R16.4 practice). A second step with the value
rising by ≥ 5 within the same open follow-up adds **no** second record, but
writes one `follow_up_trigger` if the reason key (code, situation_key, new
value) is new (§9.6.6 Q7).

**For Lara's oracle (flagged only, not edited):**
- Section 8, explanation at T2: K3 reason text "no data before **08:50:00**
  UTC" (was 09:00:00). Outcome unchanged (K3 UNKNOWN, CALL retained).
- V-RECUR follow-up: trigger code **T4** (signal 2), not T5. Count 1.
- V-IMPACT-HI follow-up count for T1 → T2: **0**, not 1.
- New V-FU T2 sequence as above: 1 follow-up, T2.
- Nothing else changes in groups, situations, ranking, lifecycle,
  recommendations or the base follow-up counts.

**SD-10 (decided by Owner, 44a3cd7).** Owner accepted the recommended global
limits:
- CRITICAL alerts are always reviewed individually;
- RP-GLOBAL keeps WARNING as its `max_severity`;
- an application profile may allow MINOR and MAJOR classes;
- mandatory escalation is never delayed.

This is §9.7.1 and §9.8 exactly as written. No design, code, oracle or count
changes, and W6e-M1 is closed. Worked example C stays at 8 actions.

**For Abd:** if any R12 worked case or R14 row cites 09:00:00 as the T2 data
start, or V-RECUR as a T5 example, re-word it to 08:50:00 and T4.

*Adam (Lead AI Architect), W5f, 2026-12-22.*

### 9.10 Core intelligence, next increment (W5g, binding for Tala's next item)

Input:
- Owner's direction of 2026-12-22 (sponsor-decisions.md, History): prioritise
  cross-source correlation, application dependency mapping, probable root
  cause and predictive intelligence; continue the approved sprint without
  unnecessary complexity; do not start the CRITICAL grouping study (FC-1).
- intelligence-roadmap.md: C1–C3, AH-2, P1.
- api-contracts.md, and Tala's merged W8f `dependency_graph` (894 passed).
  Merged names win.

Omar's part is one route and one key (9.10.6).

**Fixed for everything in 9.10:**
- **No decision changes.** These stay as they are: grouping rules, Rules 1–4
  and 1R, tiers, conflict signals, classes, follow-up triggers, customer
  impact, and the F1–F7 weights. One item changes situation membership, and
  only when an approved alias file exists (C2, 9.10.1).
- **No heading-text changes in the base demonstration.** New output goes into
  new JSON keys or new keys inside existing objects (the ADR-014 additive
  rule). There are two exceptions, and each appears only when its condition
  holds: C13 (9.10.3) and the alias note (9.10.1).
- **Same constraints as the rest of the engine:**
  - deterministic, with one country at a time;
  - synthetic data only, with no model and no network;
  - one label on every new statement;
  - every new key added to the key-set tests in the same PR.
- **Scope.** I read the Owner's direction as covering a synthetic-only build
  of these items. The recurrence outlook is now explicitly approved (SDN-11,
  9.10.8). C2 is outside the roadmap's proposed Phase A list (SDN-2 is still
  open). Zain reads the Owner's priority on cross-source correlation as
  covering a synthetic-only C2 build, so no further question is needed
  (recorded in the ADR-010 amendment v3).

#### 9.10.1 Cross-source correlation: build C2 and the C1 label now; defer C3

| Stage | Decision | Why |
|---|---|---|
| **C2 cross-tool resource aliases** | **Build now** | This is the real cross-source gap. In the base data every tool uses the catalogue name. In practice a second tool naming `mb-db-01` as `MBDB01` produces an unmapped alert (M1/M1s) that never correlates. |
| **C1 typed edges** | Build **only the label** (`edge_class`). Do not build per-class hop limits, per-class windows or maintenance windows. | The dependency `type` already exists in `cmon.catalogue/1`, so the label is free and the graph uses it. Per-class parameters wait until a labelled false merge shows they are needed. Maintenance windows need D20 CMDB data. |
| **C3 time-lag profiles, F8** | **Deferred** | Profiles need confirmed root causes, at least 30 per edge class, from B-11 feedback, which CMON does not collect yet. A hand-set lag table would be `lead_tolerance` under another name. |

**C2 rules.**

1. **File.**
   - Path and schema: `<COUNTRY>/aliases.json`, `cmon.aliases/1`, with the
     shape `{schema, country, version, approval, aliases: [{source, name, resource_id, note?}]}`.
   - `approval` follows the catalogue's three-person rule (`_Checker.approval`).
     Only APPROVED files load.
   - When the file is absent there are no aliases and nothing changes.
   - The `reference_versions` line is `aliases <CC>-ALIAS-<v> (sha256:…)`. It
     appears only when the file exists.
2. **Validation.** Each failure is a load error naming the file and the field.
   - `country` must match the directory.
   - `resource_id` must be a component of **this country's** catalogue, never
     another country's.
   - `(source, name)` must be unique.
   - `name` must not equal any catalogue `resource_id`; the catalogue name
     always wins.
   - `name` is 1–120 characters and must pass the personal-data check.
   - `source` is required, with no wildcard, because the same name from two
     tools can mean two different things.
3. **Resolution.** `resolve_resource(reference, source, name) -> (resource_id, alias_ref | None)`:
   - a catalogue component resolves to itself;
   - otherwise, an exact `(source, name)` entry resolves to its component;
   - otherwise the name stays unmapped.

   Matching is exact: no case folding, no fuzzy matching, never a guess.
4. **Where it applies.** Once, in `intelligence._analyse_country`, after the
   country partition and before grouping, over alerts **and** heartbeats.
   - A resolved alert is
     `replace(a, resource_id=<component>, attributes=a.attributes + (("cmon_observed_resource_id", <name>), ("cmon_alias_ref", <ref>)))`.
     `alert_id`, `timestamp` and every other field are unchanged.
     The key names use underscores because `models.py` allows only
     `[a-z0-9_]` in attribute names; W5g step 3 was merged with them.
   - Everything downstream then sees one name by construction: grouping,
     lifecycle, M-codes, applications, impact, profiles, ranking and the graph.
     There is no second lookup path to drift out of step.
   - An input alert that already carries any `cmon_`-prefixed attribute is
     refused.
   - The helper goes in `reference.py` as
     `resolve_aliases(alerts, heartbeats, reference)`, so the workflow can call
     the same function if it needs to (check O-1).
5. **Effects on existing rules.**
   - Grouping is unchanged: country, resource_id and category. It can now merge
     the same condition reported by two tools under two names, which is the
     intended benefit.
   - Every input alert ID is still in exactly one group.
   - Group IDs of aliased groups use the canonical resource ID, so they change
     if the alias version changes. `situation_key` does not change.
   - An alias version change is a reference-data change. The follow-up
     comparator already explains it through §9.6.6 (B′, `reference_changes`),
     so no new trigger is needed.
6. **Operator text.** The `GROUP` line of an aliased group gains
   `; reported as <name> by <source> (alias <ref>)`. Each distinct
   `(source, name)` appears once, sorted.

**C1 label.** A constant `EDGE_CLASS` in `reference.py`, with the rule text
"edge classes v1":

| `type` | `edge_class` |
|---|---|
| calls, publishes_to, consumes_from | runtime |
| stores_in | data |
| hosted_on, runs_on | hosting |
| uses_storage | storage |
| routes_via, load_balanced_by | network |
| authenticates_via | auth |

**Parameters.** None are new. `correlation_window` (10 min), `max_hops` (2)
and `lead_tolerance` (60 s) are unchanged.

**Effect on the demonstration.**
- **Base:** byte-identical except for the new keys, because XA has no
  `aliases.json`.
- **New variant V-ALIAS (Tala, scenario data).**
  - Add a second database tool, `db-perf`, to the variant source registry
    (interval 5 min).
  - Add two `db-perf` alerts on the name `MBDB01`, "Connection wait time high",
    MAJOR, at 09:03:50 and 09:04:50.
  - Add a variant `aliases.json` mapping `(db-perf, MBDB01)` to `mb-db-01`.
- **Expected for V-ALIAS** (Lara confirms from her own run):

  | | Without the alias file | With it |
  |---|---|---|
  | Where `MBDB01` goes | Its own unmapped situation (M1s), plus an M1 line on the main situation | Joins the main situation |
  | Situation count | — | 1 lower |
  | F5 for `mb-db-01` | 0 | +1, "Reported by db-mon and db-perf" |
  | Leading candidate | `mb-stor-01` | Expected unchanged (the base margin is at least 2), with the margin 1 lower |
  | GROUP line | No alias note | Carries the alias note |
  | Recommendation | CALL (MB-009) | Unchanged |

#### 9.10.2 Application dependency mapping: extend the built `dependency_graph`

The base is Tala's merged W8f key, `report_to_dict.situations[].dependency_graph`,
which `situations_view` also carries. Built:
- `{leading, nodes[], edges[], affected_applications[]}`;
- component nodes `{id, kind:"component", name, country, category, mapped, in_situation, status, criticality, effective_criticality, candidate_role, candidate_rank}`,
  where `status` is the episode state, or `RECOVERY_ONLY` or `NO_ALERT`;
- application nodes `{id, kind:"application", name, country, criticality, customer_facing, relation}`;
- edges `{kind:"dependency"|"membership", from, to, type, on_leading_path}`;
- scope: the situation's components plus their one-hop providers and
  dependants, and their applications.

**Nour's graph view uses this key and nothing else. The browser computes no
topology.**

The additions below are **all additive**. Built keys keep their names and
meanings.

| # | Addition | Rule |
|---|---|---|
| G1 | `graph_version: "1"`, `catalogue_ref`, `edge_classes: "edge classes v1"` (top level) | Constants and the catalogue `ref`; `catalogue_ref` is null with no catalogue |
| G2 | `edges[].edge_class` | From `EDGE_CLASS` for `dependency` edges; null for `membership` and `serves` |
| G3 | Component `monitored` (bool, or null when unmapped) and `heard` (bool) | `monitored` means `monitored_by` is non-empty. `heard` means any alert or heartbeat in [first problem of the situation − `correlation_window`, `as_of`], the M2 rule. |
| G4 | Component `status_reason` (a Statement, code `GSTATUS`) | See the table below. It never says "healthy". |
| G5 | Component `context`: `"in_situation"` \| `"neighbour"` \| `"impact_path"` \| `"concurrent_unmapped"` | Present on every component node. `in_situation` matches the built `in_situation: true`. `concurrent_unmapped` nodes are the M1 resources (`mapped: false`, no edges). Their `status` is their own episode's state, from the country's episodes, and never `NO_ALERT`. |
| G6 | Component `observed_names: [{source, name, alias_ref}]` | From C2; empty when not aliased |
| G7 | Component `layer` (int, or null when unmapped), and application `layer: 1` | Services are 0 and applications 1. A component is 2 plus the longest chain of included dependency edges from any included component with no included dependant, computed on the graph with cycles (SCCs) condensed, so members of a cycle share a layer. Nour's Q3: the browser only places nodes within a layer, in node order. |
| G8 | Service nodes `{id, kind:"service", name, country, customer_facing, layer: 0}` and edges `{kind:"serves", from: application, to: service, type:"serves", on_leading_path:false, edge_class:null}` | Business services of the applications in `affected_applications`. `kind` gains the value `service`, an enum addition, so announce it. |
| G9 | `impact_paths: [{from, to, nodes:[ids], statement}]` (top level) | From `leading` (null means no paths), one path per affected service, or per affected application without a service. The chain is the shortest consumer path from the leader up to a component of the application: BFS over `dependants` with no hop limit, ties to the lexicographically smallest ID sequence as in `Catalogue.path`. It then continues to the application and service. Components on the path that are not already nodes are added with `context: "impact_path"`. The statement is INFERRED, code `GPATH`, "Possible impact path (INFERRED, not observed): a → b → … This never changes customer impact." |
| G10 | `omitted: {nodes, reason}` (top level). As merged, `nodes` is the **sorted list of omitted IDs**; the UI shows how many there are. | Cap `IntelligenceConfig.graph_max_nodes = 60`. Above it, drop `neighbour` components with `NO_ALERT` in descending ID order. Never drop `in_situation`, `impact_path`, application or service nodes. |

**`status_reason` (G4) for each built `status`:**

| `status` | Label | Text and refs |
|---|---|---|
| `DETECTED`, `ONGOING` | OBSERVED | "Problem open since hh:mm:ss"; refs: the first problem alert |
| `RECOVERY_DETECTED` | OBSERVED | "Recovery reported, not yet confirmed: <first blocker>"; refs: the recovery alert |
| `RECOVERY_VALIDATED` | DERIVED | **Corrected in W5g (Nour's UX3-1, R1.21):** "Recovery confirmed by evidence: <ids>". `<ids>` is the episode's `recovery_alert_ids` followed by its `evidence_refs` (the heartbeat or check references used in validation), deduplicated, in that order. The refs are the same IDs followed by the policy refs. As first merged, only the policy refs were cited; Tala fixes it (XS). |
| `RECOVERY_ONLY` | UNKNOWN | "Recovery with no matching problem (M11)" |
| `NO_ALERT` when `monitored` and `heard` | DERIVED | "No problem evidence (not a health statement)" |
| `NO_ALERT` otherwise | UNKNOWN | The M2 wording: "not monitored", or "no alert or heartbeat since hh:mm:ss" |

- Application and service status stays the built `relation`, INFERRED for
  `dependant`. Nothing in the graph changes customer impact (R9.9).
- Application health (AH-1) is **not** in this increment. Showing it on the
  executive view is SDN-10.
- **Order.** The built order of nodes and edges stays. New service nodes
  follow the applications, by ID. `serves` edges sort with the others by
  `(kind, from, to, type)`.
- **Country.** The graph is built only from the one country's `ReferenceData`.
  A test asserts that every node ID is in that country's catalogue or is an
  unmapped resource of that country's alerts. XB has no catalogue, so its
  graph has only unmapped component nodes and no edges.

#### 9.10.3 Probable root cause: better explanation, no score change

The weights are unchanged (D18 pending), and there is **no F8**:
- there are no labelled cases to set its weight;
- every added point moves leaders and oracle values;
- the only principled candidate, lag consistency, needs C3 profiles.

1. **`candidates[].why_not`** (JSON only; empty for the leader). A list of
   DERIVED Statements, code `RCWHY`.
   - When the scores differ: "Not leading: <n> point(s) below <leader>".
     Then come **every** feature whose points differ from the leader's, in
     either direction, in F order, as
     `F<k> <cand> vs <leader>: <this candidate's feature text>`. The refs are
     the feature refs. Because every difference is listed, the differences add
     up to the gap (A-13). This is what was merged in W5g step 2.
   - When the scores are equal: the line names the deciding tie-break. That is
     the first of these that differs, using the same key as `order()` in
     `correlation._rank`:
     - "explains fewer affected components (a vs b)";
     - "first problem later (t vs t)";
     - "resource ID order".
   - For `probable_symptom` and `unexplained`, the existing ROLE statement
     follows.
   - The code `RCWHY` is distinct from the built `WHYNOT`, which explains the
     recommendation.
2. **C13 conflict (backlog B-21).** It applies to a leading or alternative
   candidate c with a provider p whose role is `alternative` and whose first
   problem is earlier than c's by more than `lead_tolerance`.
   - Text: "<c> depends on alternative <p>, whose problem started <dur>
     earlier". INFERRED. Refs: the catalogue and p's first alert.
   - No score change. It counts as a conflict like C1–C12, so the STRONG
     wording cannot appear when it is on the leader. That is the V-CAT
     pattern, and the stricter wording is intended.
   - It is expected not to fire in the base demonstration.
3. **`features[].name`** (JSON only). These are the operator names Nour
   proposed in design-handoff §5 Q9, with Abd's two changes from his answers in
   the same file.

   | Feature | Name |
   |---|---|
   | F1 | "Deepest affected component" |
   | F2 | "Explains other affected components" |
   | F3 | "Earliest problem" |
   | F4 | "Condition type hint (inferred)" |
   | F5 | "Two or more sources" |
   | F6 | "Highest severity" |
   | F7 | "A dependant started earlier (more than 60 s)" |

   - The "60 s" in F7 is built from `lead_tolerance` and is not hard-coded.
   - The UI always shows the points next to the name (R8.3).
   - W6f may still re-word these. Abd's wording wins.
4. **Evaluation harness.** Not built yet: `metrics.py` reports
   `candidate_precision` as not available.
   - It runs the base demonstration and every variant against a truth file.
     Per scenario, the truth file gives the expected leading component and the
     true situation membership.
   - It prints precision@1, precision@3, pairwise link precision and recall,
     and the unmapped-alert rate, all labelled "synthetic test result".
   - **Tala's harness reads Tala's truth file. Lara writes her own,
     independently.**
   - The roadmap §1 gate applies to any later ranking change: precision@1
     does not fall, and the false-link rate does not rise.

#### 9.10.4 Predictive intelligence: the smallest safe step

There is a new key, `situations[].forecast: {recurrence_watch: [...], recurrence_outlook: [...]}`.
- It never changes a recommendation, tier, trigger, class, the ledger, or
  customer impact.
- A test asserts that the report with `forecast` removed is byte-identical to
  the report built without it.

**PI-1 Recurrence watch (build now; DERIVED, not a forecast).** This is early
warning against the threshold Owner already approved (SD-8, T8), using only data
CMON has.
- **Keys:** `(resource_id, condition_key)` from the situation's `alert_index`,
  problem alerts only.
- **Threshold:** the situation's `follow_up_thresholds.recurrence`
  `{count, window_minutes}` and its profiles.
- **Windows:** as for T8. Each window is anchored on the key's first alert and
  is inclusive; the next alert outside it starts a new one. The latest window
  is reported.
- **Item:** `{resource_id, condition_key, count, anchor_at, window_end, threshold_count, window_minutes, profiles, status, statement}`.
  - `status` is one of: `below`, `next_exceeds` (count equals the threshold),
    `exceeded` (count above it), or `window_closed` (`as_of` after
    `window_end`).
  - **Precedence** (as merged in W5g step 4, and confirmed):
    1. `exceeded`. If the window is closed but went over the threshold, that
       still matters.
    2. `window_closed`. A closed window at the threshold is **not**
       `next_exceeds`, because the next alert would start a new window.
    3. `next_exceeds`.
    4. `below`.
  - The statement is DERIVED, code `RWATCH`: "<rid> <key>: <n> alerts since
    <anchor> (window to <end>); more than <count> in <window> min is a material
    recurrence after an approval (<profile>); <k> more would exceed it. This
    counts toward T8 only after an approval baseline."
- This is the data behind Nour's N4.

**PI-2 Recurrence outlook (build after PI-1; INFERRED, "forecast, not observed").**
- **Events:** the country's episodes of the key that start in [`data_start`,
  `as_of`]. Episodes are counted, not alerts, so duplicates don't inflate the
  rate.
- **Gate:** coverage `as_of − data_start` must be at least
  `forecast_min_history` (7 d), **and** there must be at least
  `forecast_min_events` (3) episodes.
  - Otherwise the status is `insufficient_history`, labelled UNKNOWN: "needs 7
    days of history; have 0 h 35 min".
  - When both conditions fail, the statement lists both needs, history first
    and then episodes. Example: "needs 7 days of history (have 0 h 35 min) and
    3 episodes (have 1)".
  - When the gate passes, the status is `forecast` and the label is INFERRED.
- **Method `P1-poisson v1`:**
  - λ = episodes / coverage hours;
  - p = 1 − exp(−λ · `forecast_horizon`), with a 24 h horizon;
  - p is formatted to two decimals;
  - there is no seasonality, because that needs weeks of data.
- **Item:** `{resource_id, condition_key, status, probability, horizon_hours, base_rate:{episodes, coverage_hours}, naive_recent, method, statement}`.
  - `status` is `forecast` (computed, INFERRED) or `insufficient_history`
    (UNKNOWN).
  - `naive_recent` means the key **recurred** in the last 7 days. It is true
    only when **2 or more** episodes of the key started in
    (`as_of` − 7 d, `as_of`], because one episode on its own is not a
    recurrence. It is the baseline to beat.
  - The statement has code `FCAST` for both statuses. It always begins
    "Forecast, not observed:". A computed item ends "It changes no
    recommendation, tier or trigger."
  - **Configuration text.** `IntelligenceConfig.describe()` leaves out the
    forecast parameters while they hold their defaults, so the base report's
    configuration line stays byte-identical (A-1). Replay stays possible,
    because every item carries `method`, `horizon_hours` and `base_rate`, and
    the gate values appear in the UNKNOWN text. **Correction (XS, Tala):** when
    any forecast parameter differs from its default, `describe()` appends all
    three, so a report never hides a non-default setting.
  - These choices were made by Tala and merged in c741c8c. I confirmed them in
    W5g, with the one correction above.
- **In the mobile banking demonstration** every outlook reads
  `insufficient_history`, because the data covers under an hour. This is the
  honest result.
- **Synthetic accuracy needs planted history.** `synthetic.py` gains a seeded
  option that plants recurrence keys at known rates over N days (S, Tala).
- **New `IntelligenceConfig` parameters:** `forecast_min_history` 7 d,
  `forecast_min_events` 3, `forecast_horizon` 24 h, and `graph_max_nodes` 60
  from 9.10.2.

**Harness finding (W5g step 5, c741c8c): known limit, no change now.**
- Every false link in the synthetic harness comes from the coincident switch
  WARNINGs (MB-012, MB-016, MB-026). They join the main situation through
  `mb-dbhost-01 -[routes_via]-> mb-net-sw01`: one hop, inside the window.
- Topology and timing alone cannot tell a coincident fault on a real provider
  from a contributing one. This is a limit already accepted in ADR-010 and
  roadmap §1.
- It does no harm to the decision: the switch is ranked and shown with its
  own conflicts, the recommendation comes from the strongest group, and no
  tier or trigger changes.
- It is **not a design change now.** The only evidence is our own planted
  truth on one scenario, and changing a rule to fit that would be
  overfitting.
- It becomes a **design question later**, under C1 per-class parameters (for
  example a shorter window or a severity floor on `network` edges). That
  question opens only once labelled false merges from a pilot show the
  pattern. The roadmap §1 gate then applies: precision@1 does not fall, and
  the false-link rate falls.

**Needs data CMON does not collect (not in this increment):**

| Item | Data needed |
|---|---|
| P2 capacity | Metric series (SDN-7) |
| P3 precursor rules and C3 lag profiles | Confirmed situations with ordered episodes: at least 20 per rule and 30 per edge class (B-11) |
| AH-3 baselines | At least 8 weeks of history per application |
| Real PI-2 accuracy | 8–12 weeks of real alerts in a pilot (SDN-8, D10) |

#### 9.10.5 Acceptance hooks for Abd (W6f writes the criteria)

**C2 aliases**

| # | Hook |
|---|---|
| A-1 | Without `aliases.json`, the base output equals today's apart from the new keys. |
| A-2 | V-ALIAS gives the effects in 9.10.1. |
| A-3 | Each of these fails at load, naming the file and the field: an alias to another country's component, a duplicate `(source, name)`, a name equal to a catalogue ID, or a non-APPROVED file. |
| A-4 | An unaliased foreign-tool name stays unmapped (M1s). Nothing is guessed. |
| A-5 | Every alert ID is in exactly one group, with and without aliases. |

**Dependency graph**

| # | Hook |
|---|---|
| A-6 | Built keys are unchanged, and G1–G10 are present on every situation. |
| A-7 | Every node belongs to the report's country. |
| A-8 | No status text reads "healthy". |
| A-9 | Every `status_reason` and path statement has one label, and paths are INFERRED. |
| A-10 | The leading candidate is the first node of every impact path. |
| A-11 | Shuffled input gives the same graph. |
| A-12 | Above `graph_max_nodes`, `omitted` is correct and no protected node is dropped. |

**Root cause**

| # | Hook |
|---|---|
| A-13 | Each non-leading candidate's `why_not` adds up to the score gap. |
| A-14 | A tie names the deciding tie-break. |
| A-15 | C13 fires exactly under its rule and changes no score. |

**Predictive**

| # | Hook |
|---|---|
| A-16 | PI-1 counts and statuses equal a hand count from the T8 window rules. |
| A-17 | PI-2 reads `insufficient_history` under 7 days or under 3 episodes. |
| A-18 | PI-2 statements say "Forecast, not observed" and are INFERRED. |
| A-19 | Removing `forecast` leaves the report byte-identical. |

**Everything**

| # | Hook |
|---|---|
| A-20 | Nothing new changes a recommendation, tier, trigger, class or customer impact. Check: compare the reports with the new keys stripped. |

#### 9.10.6 Work split, sizes and order

| Step | Owner | Item | Size |
|---|---|---|---|
| 1 | Tala | `EDGE_CLASS` and graph additions G1–G10. This finishes Nour's N1 data. | S–M (about 1.5 days) |
| 2 | Tala | `why_not`, C13 and `features[].name` | S (1 day) |
| 3 | Tala | C2: loader, validation, `resolve_aliases`, the GROUP note, and V-ALIAS with its sources | S–M (1.5 days) |
| 4 | Tala | PI-1 recurrence watch | S (0.5–1 day) |
| 5 | Tala | Evaluation harness and its truth file | S–M (1 day) |
| 6 | Tala | Planted-history option, then PI-2 | S + S (1.5 days) |
| — | Omar | **R16** `GET /api/situations?country=XX` (G-7, now scheduled). It returns `situations_view`, to which Tala adds `candidates` (the full report shape), `affected_application_details` and `forecast`; `dependency_graph` is already there. Route rules as for R2. | XS–S (0.5–1 day) |
| — | Omar | Add `direction` (`increase` or `decrease`, from `TriggerRule.direction`) to each `follow_up_review.triggers[]` item. This answers Nour's Q6. | XS |
| — | Omar | **O-1:** confirm that report-backed servers take groups from `report.groups`. If any workflow path regroups raw alerts, it must call `resolve_aliases` first. | check |

- **Effort:** about 7–8 developer-days for Tala and about 1 for Omar. W7b-2 and
  W7c keep priority for Omar.
- DC-1 validation and Increment 2 QA are not affected.

#### 9.10.7 For Lara's oracle (flagged only, not edited)

- **Base demonstration.** No change to groups, situations, ranking, roles,
  confidence wording, recommendations, tiers, classes, follow-up counts or
  heading text.
- **New keys.**
  - In `dependency_graph`: G1–G10.
  - In each situation: `candidates[].why_not`, `features[].name` and
    `forecast`.
  - In `situations_view`: `candidates`, `affected_application_details` and
    `forecast`.
- **Enum additions to announce (rule 1.2.2).**
  - Statement codes `GSTATUS`, `GPATH`, `RCWHY`, `C13`, `RWATCH` and `FCAST`.
  - Graph node kind `service` and edge kind `serves`.
  - Node `context` values.
- **C13** is expected not to fire in the base demonstration. If it does in her
  run, she tells me. On V-CAT she checks whether the confidence line changes.
- **V-ALIAS** is new; the expected values are in 9.10.1. She builds her
  expected results from this text.
- **PI-2:** `insufficient_history` in every mobile banking snapshot.
- **Accuracy** (synthetic test result, ADR-009). No value claim is made before
  D10.

  | Item | Measure |
  |---|---|
  | PI-1 | Exact match with her hand count |
  | PI-2, on planted history | Brier score no worse than the `naive_recent` baseline, and calibration within 0.10 in each of 5 bins that has at least 20 cases |
  | Ranking | precision@1, precision@3, and link precision and recall, from her own truth file |

#### 9.10.8 Sponsor decision (SDN-11, decided)

| # | Decision | Outcome |
|---|---|---|
| **SDN-11** | May the recurrence outlook (PI-2, "forecast, not observed") be shown to analysts? | **Approved by the Owner as recommended** (sponsor-decisions.md). Tala builds PI-2 now. The UI keeps it hidden until it passes Lara's synthetic accuracy gate (9.10.7). After that it is shown in its own panel with the base rate, and **never** on the executive view. PI-1 was already within T8 and N4. |

Nothing else in 9.10 needs the Owner:
- C2 aliases are reference data under ADR-006 and decision 7.
- The graph additions, `why_not`, C13 and PI-1 are read-only views of existing
  rules.
- N1 and N4 are already on Owner's list in the design handoff.

**ADR-010 amendment v3 (written, W5g):** C2 alias resolution at the entry of
the country analysis, and edge classes as labels only. See
`adr/ADR-010-topology-correlation-transparent-scoring.md`.

*Adam (Lead AI Architect), W5g, 2026-12-22. If it isn't in an ADR, it wasn't decided.*
