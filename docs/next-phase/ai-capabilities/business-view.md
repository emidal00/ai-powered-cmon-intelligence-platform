# CMON AI capabilities SR-1 to SR-6: business view

Status: **ASSESSMENT AND PLANNING ONLY.** This document asks for no code, no models
and no new infrastructure. Adam's `assessment.md` (technical lead document)
merges or links this file. The Owner registered SR-1 to SR-6 in
sponsor-decisions.md.

Author: Abd (Business Analyst). Synthetic data only: countries XA and XB, and
`xa-ai-*` / `xb-ai-*` hosts that are not in the demonstration scenario.

## 0. Ground rules that apply to every SR

These come from CLAUDE.md, ADR-001 ("rules decide, models assist"), ADR-007,
SD-4b, SD-10 and the Owner's SR text. No SR may weaken them.

| # | Rule | Operator-visible consequence |
|---|---|---|
| G-1 | On-premise only. No external AI data processing. No LLM or network calls in the core or briefing. | Nothing an analyst sees depends on a service outside the bank's environment |
| G-2 | Rules decide; AI output is always INFERRED ("Inferred, not confirmed") and sits **next to** the rule result | Recommendation, tier, review limit, escalation and customer impact are always computed by rules |
| G-3 | Human oversight: four-eyes on decisions; three people (submit, validate, approve) on feedback and on any learned reference-data proposal | No model output and no feedback record changes an approved record or a live decision |
| G-4 | Approved escalation never delayed. CRITICAL alerts reviewed individually (SD-10) | No SR may suppress, hide, auto-acknowledge, down-rank or delay an alert |
| G-5 | Country separation, no lost evidence, determinism | Every learned item, index and dataset is per country. Every statement cites alert IDs |
| G-6 | Customer impact stays UNKNOWN unless a named evidence field supports it | No SR may "estimate" customer impact into a statement |
| G-7 | Explainability | Every AI statement shows its evidence (alert IDs, reference version, record count) and the words "Inferred, not confirmed" |

## 1. Key names (agreed with Adam's documents)

I use Adam's names from `kb-domains/architecture-gaps.md` and
`kb-domains/architecture-addendum.md` §2 and §5. I introduce no new names
except the SR-local acceptance IDs (`AC-SRn-k`).

`resource_id`, `condition_key` (the `alert_index` form), `condition_id`,
`application_id`, `service_id`, `asset_id`, `lifecycle_id`, `situation_key`,
`incident_id`, `group_ids`, `alert_ids`, `baseline_seq`, `feedback_id`, feedback
`kind` (`confirmed_incident`, `root_cause`, `false_positive`,
`resolution_action`, `call_outcome`), `reference_versions`, `external_ref`.
Roadmap items keep Adam's IDs: C1–C5, P1–P3, PI-1, PI-2, K1, A1–A4, AS-0,
B-10, B-11, B-12, SDN-n, D-n. If `assessment.md` renames anything, Adam's
name wins and I will update this file.

## 2. Summary: implemented and missing, from the operator's view

"Implemented" means an analyst can see it today in the report or the web app,
or the code exists and is gated. I checked this against `src/cmon/` names
(correlation.py, intelligence.py, ledger.py, metrics.py, tests/eval/). I did
not run anything.

| SR | Implemented today (operator sees) | Missing (operator cannot yet) | Mostly rules or mostly AI |
|---|---|---|---|
| SR-1 Correlation and discovery | Topology correlation L1–L3 across sources, per country; C2 aliases; correlation accept/reject with a reason in the ledger; C13 "depends on alternative" warning; unmapped alerts listed as missing information | See relationships that are **not** in the catalogue proposed for approval (C3 lag profiles, C5 probabilistic linking) | Rules now; discovery needs history and mining (AI-assisted, offline) |
| SR-2 Continuous learning | Decisions, overrides, calls, system recommendations and candidate snapshots are recorded; ledger **reserves** `feedback_submitted / _validated / _approved` | Record a confirmed incident, the actual root cause, a false positive, the resolution action or whether a call was needed; validate and approve it; see accuracy figures (metrics.py shows NOT_AVAILABLE) | Capture and validation are rules and workflow; the learning step is AI-assisted, offline, approved |
| SR-3 Recurring patterns | Repeats grouped; flapping marked (R1.20); T8 recurrence after an approval (SD-8); PI-1 recurrence watch (DERIVED) | See a pattern that spans days or situations ("the third time this month, last two confirmed as cause X") | Counting is rules; multi-signal pattern mining is AI-assisted |
| SR-4 Predictive | PI-1 (rules). PI-2 recurrence outlook is built but **hidden** until Lara's synthetic gate passes (SDN-11) | Early warning from leading indicators (P3); capacity forecasts (P2, no metrics collected); accuracy on real data | AI (statistical first) |
| SR-5 Natural language understanding | Deterministic title normalisation and condition matching against approved dictionaries; rule-based briefing | Search runbooks and documentation (K1, B-10); ask a question and get a cited answer (AS-0 first, SLM A2 later) | K1 and AS-0 are rules; A2 is an on-premise SLM |
| SR-6 Historical similarity and probable root cause | F1–F7 ranked candidates with points, "why not", tie lines; synthetic evaluation harness (developer truth only) | See "similar past incidents" with their confirmed cause and fix; see real-world accuracy of the ranking | Ranking is rules; similarity is K1 rules first, A1 embeddings only if they beat K1 |

## 3. The operator feedback record (shared by SR-2, SR-3, SR-4, SR-6)

Structure: Adam's `cmon.feedback/1` (addendum §2). There is no new store: it
uses the three reserved ledger actions. From the operator's side:

| Owner's field | `kind` / existing entry | Who records | Who validates | Who approves | Earliest moment | Main SR use |
|---|---|---|---|---|---|---|
| Confirmed incident | `confirmed_incident {is_incident}` | Analyst on shift, from the ITSM outcome (`external_ref`) | Owner team of the application | A third person (shift lead) | After the record is approved, or once it has an external reference | SR-2, SR-4 (true and false warnings), SR-6 |
| Actual root cause | `root_cause {resource_id, condition_class?, candidate_rank}` | Analyst, from the administrator's post-incident statement | Owner team of the **cause** component (may differ from the application team) | Third person | After the fix is known; may come days later | SR-6 (precision), SR-1 (confirms a link), SR-3 |
| False positive | `false_positive {scope, reason}` | Analyst or administrator via the analyst | Owner team of the component | Third person | Any time after approval | SR-2, SR-3; context line only (FB-01, FB-02) |
| Resolution action | `resolution_action {action_ref?, text, effective}` | Analyst, from the administrator | Owner team | Third person | After the fix | SR-6 (what fixed it last time), SR-5 (runbook gaps) |
| Administrator decision | Already recorded: `administrator_called`, `submitted`, `approved`, `returned`, `correlation_accepted/rejected`. New: `call_outcome {needed}` | System records the existing entries; analyst records `call_outcome` | Administrator team that was called | Third person | After the call | SR-2, KPI VK-1 (unnecessary calls, once D9 defines it) |

Business rules (they match Lara's FB-01 to FB-14):
1. Only **approved** feedback is used anywhere outside the feedback queue.
2. Feedback never changes the approved record, its decision or its ledger
   entries (SD-4b, FB-10).
3. A false positive is never used to suppress, hide, auto-acknowledge or
   down-rank an alert. The most it adds is a context line (FB-01, FB-02).
4. Submitter, validator and approver are three different people. `cmon-system`
   may not validate or approve (FB-04, FB-05).
5. Feedback stays in its record's country (FB-06 to FB-08).
6. Free text: at most 4000 characters, with the personal-data check. My
   answer to Lara's FB-14 and question 6 is **refuse** with a named reason,
   the same as CV8. Flagging would store the personal data first.

## 4. Per-SR business view

### SR-1 Intelligent correlation and discovery of undefined relationships

**Operator need.** At 3 a.m. the NOC analyst sees alerts from storage,
database and application monitoring tools. Today they are linked only if the
catalogue already knows the dependency. When the catalogue misses an edge, the
analyst gets two situations and works out the link by hand.

**Story S1-a (implemented).** XA, 02:10–02:14: `xa-ai-stor-01` volume latency
MAJOR (storage tool), `xa-ai-db-01` slow query MAJOR (DB tool), `xa-ai-app-01`
response time WARNING (APM). The catalogue has app→db→storage. Result: one
situation, three source groups, leading candidate `xa-ai-stor-01`.

**Story S1-b (missing: discovery).** The catalogue has no edge from
`xa-ai-app-02` to `xa-ai-mq-01`. Over 12 synthetic weeks, an MQ queue-depth
episode is followed by an `xa-ai-app-02` timeout episode within 4 min, 23
times. Expected future behaviour: an **offline** proposal "candidate
dependency xa-ai-app-02 → xa-ai-mq-01, 23 co-occurrences, median lag 3 min,
INFERRED" goes to the catalogue owners. Only after three-person approval does
the edge enter the catalogue and affect correlation. Until then the two
situations stay separate, and the analyst may see at most a context line.

**Business value.** Fewer split situations, so fewer duplicate calls to two
teams for one fault. The catalogue improves from evidence instead of
interviews.

**Data needed (operator view).** Episode history per country with start and end
times (8–12 weeks or more); correlation accept/reject with reasons (exists);
`root_cause` feedback that confirms a link; the list of unmapped
`resource_id`s.

**Rules versus AI.** Linking at run time stays rules (L1–L3 plus approved
edges). Discovery is offline mining (C3 lag profiles, C5) that produces
reference-data proposals.

**Acceptance criteria**
- AC-SR1-1: On Lara's held-out set, link precision is at least 0.95 and
  recall at least 0.85 (her §c thresholds), reported as counts.
- AC-SR1-2: Cross-country links: 0. Situations mixing unrelated applications:
  0.
- AC-SR1-3: A proposed (unapproved) edge changes no group, situation,
  candidate, recommendation or tier. The report with the proposal present is
  byte-identical to the report without it, apart from the proposal list.
- AC-SR1-4: Every proposal shows its co-occurrence count, its lag, the country,
  at least 3 example `situation_key`s and the label INFERRED.
- AC-SR1-5 (proposed target; Lara to confirm): on synthetic history with
  planted hidden edges, at least 0.90 of proposals are true planted edges.
  At least 0.80 of planted edges that have 20 or more co-occurrences are
  proposed.
- AC-SR1-6: No proposal is made from fewer than the approved minimum support
  (proposed 20 co-occurrences, the same as P3).

### SR-2 Continuous learning from validated feedback and confirmed outcomes

**Operator need.** Shift leads see the same wrong leading candidate or the same
false alarm week after week. Nothing in CMON remembers what was confirmed
afterwards.

**Story S2-a.** XB, record `INC-XB-…` approved with leading candidate
`xb-ai-db-02`. Two days later the administrator confirms that the cause was
`xb-ai-net-03`, which was rank 2. The analyst submits `root_cause
{resource_id: xb-ai-net-03, candidate_rank: 2}`. The network owner team
validates it and the shift lead approves it. Effect now: the record shows
"Operator-confirmed cause: xb-ai-net-03 (validated by …)". The engine ranking
does not change (FB-11). Effect later: the approved label enters the
precision@1 count and the offline C4 weight review.

**Business value.** Measured accuracy instead of opinion (VK KPIs). It also
gives the only route to the labels that SR-1, SR-3, SR-4 and SR-6 need.

**Data needed.** The §3 record, joined to `baseline_seq`, so CMON can tell what
the system said at decision time.

**Rules versus AI.** Capture, validation, approval and metrics are rules and
workflow. Learning is periodic, offline, and produces an approved proposal
(ADR-008). There is no online learning.

**Acceptance criteria**
- AC-SR2-1: All five kinds can be recorded on an approved record. Each is
  refused on an unapproved record without `external_ref`.
- AC-SR2-2: The three people must differ, including look-alike names
  (W10b3-01). Validation or approval by `cmon-system` is refused and logged
  (FB-04, FB-05: 100%).
- AC-SR2-3: Unvalidated or unapproved feedback appears in no engine output
  (FB-03: 100%).
- AC-SR2-4: After feedback is appended, the record's existing ledger entries
  are byte-identical and the chain verifies (FB-10).
- AC-SR2-5: metrics.py reports `candidate_precision` and
  `confirmed_false_positives` as counts ("n of m") from approved feedback.
  They stay NOT_AVAILABLE when m is 0.
- AC-SR2-6: Any learned change is a versioned reference-data proposal. It
  must pass Lara's harness (precision@1 not lower, false-link rate not
  higher, FB-01, FB-02 and negative controls at 100%) before three-person
  approval.
- AC-SR2-7: Median time from record approval to approved `root_cause`
  feedback is reported per country. This is a KPI, not a pass/fail; the
  Owner sets a target after the pilot.

### SR-3 Automatic identification of recurring failure patterns

**Operator need.** The analyst cannot tell that tonight's alert is the fourth
occurrence this month, or that the last two times it was the same cause.

**Story S3-a (implemented).** `xa-ai-app-03` heap WARNING repeats 6 times in 60
min after an approval. T8 fires (more than 5 in the window), and PI-1 shows
"k more would exceed it" before that.

**Story S3-b (missing).** Over 30 days, situations with the same signature
`{xa-ai-stor-02 volume_latency, xa-ai-db-04 slow_query}` occur 4 times, and 3
of them have approved `root_cause = xa-ai-stor-02`. Expected: a context line
"Recurring pattern RP-XA-…: 4 situations in 30 days; confirmed cause
xa-ai-stor-02 in 3 of 3 confirmed. Inferred, not confirmed for tonight",
linked to the earlier `incident_id`s.

**Business value.** Problem management gets a list of chronic issues with
evidence. Analysts get the last known cause without a search.

**Data needed.** Situation history keyed by `(resource_id, condition_key)`
sets; approved `root_cause` and `resolution_action` feedback; retention of at
least 90 days (D14).

**Rules versus AI.** An exact-signature match and counts are rules (build
first). Fuzzy and partial-signature patterns are AI-assisted, offline.

**Acceptance criteria**
- AC-SR3-1: PI-1 and T8 counts equal a hand count (A-16, 100%).
- AC-SR3-2: Exact-signature recurrence counts equal a hand count on planted
  history (100%). Window edges are inclusive, as for T8.
- AC-SR3-3: A pattern line never changes the recommendation, tier, review limit
  or escalation (negative control 100%).
- AC-SR3-4: "Confirmed cause" in a pattern line counts approved feedback only,
  and shows "n of m confirmed".
- AC-SR3-5: Patterns never span countries (0 tolerated).
- AC-SR3-6 (proposed target; Lara to confirm): mined fuzzy patterns on planted
  history have precision at least 0.90 against planted patterns.

### SR-4 Predictive intelligence and proactive incident detection

**Operator need.** The shift lead wants to know before the 3 a.m. call that a
known weak point is likely to fail again, or that a warning usually comes
before an outage.

**Story S4-a (built, hidden).** `xb-ai-batch-01` job-overrun episodes occur 9
times in 21 days. PI-2 shows "Forecast, not observed: likely to recur within
24 h, band …, base rate …". It is hidden until Lara's gate passes (SDN-11), and
never shown on the executive view.

**Story S4-b (missing, P3).** Approved precursor rule PR-XA-…:
`xa-ai-stor-03` latency WARNING has been followed by pool-full CRITICAL within
15 min in 22 of 25 confirmed cases. When the WARNING arrives, a line appears:
"Early warning (INFERRED): pool exhaustion has followed within 15 min in 22 of
25 confirmed cases". The WARNING's recommendation stays MONITOR by Rule 3.

**Business value.** Time to act before the outage. The measurable claim is
lead time, not "prevented incidents" (that is not observable).

**Data needed.** 8–12 weeks of alerts per country (P1); confirmed situations
with ordered episodes, at least 20 per rule (P3); metric series for P2 (not
collected; SDN-7).

**Rules versus AI.** PI-1 is rules. PI-2 and P1 are statistical. P3 rules are
mined offline and then matched by rules at run time.

**Acceptance criteria**
- AC-SR4-1: PI-2 reads `insufficient_history` with under 7 days or under 3
  episodes (A-17).
- AC-SR4-2: Every forecast statement says "Forecast, not observed" and is
  INFERRED (A-18).
- AC-SR4-3: On planted history (at least 20 seeds), PI-2's Brier score is no
  worse than `naive_recent`, and calibration is within 0.10 in each bin with
  at least 20 cases (sprint-plan 9.10.7).
- AC-SR4-4: Removing `forecast` gives a byte-identical report (9.10.4).
- AC-SR4-5: For each P3 rule: precision, recall, median lead time and alerts per
  true warning are reported. A rule below its approved precision floor is
  retired (roadmap P3).
- AC-SR4-6: No forecast or early warning changes a recommendation, tier,
  trigger or customer impact, or delays an escalation (100%).

### SR-5 Natural language understanding of enterprise knowledge and documentation

**Operator need.** At 3 a.m. the analyst needs the runbook step and the owner
for this alert in seconds. Today that means searching wikis by hand.

**Story S5-a (missing, K1 then AS-0).** Alert "XA-AI-DB-05 tablespace usage
92%". K1 matches `condition_id` and returns runbook RB-XA-DB-007 v3 (approved),
cited `{corpus: R-KB, item_id, version, country: XA}`. AS-0 answers "Who owns
xa-ai-db-05?" from the catalogue, with the reference version.

**Story S5-b (later, A2 SLM on-premise).** The analyst asks "What changed since
the last similar incident?". The local model drafts an answer **only** from
cited R-KB items and report statements. Each sentence carries a citation, or
the answer says "Not found in approved knowledge".

**Business value.** Less time looking things up. Consistent actions across
shifts and countries.

**Data needed.** Approved, versioned runbooks and known errors (B-10);
dictionary free-text fields (description, possible causes, recommended
actions); catalogue ownership.

**Rules versus AI.** K1 keyword and condition match and AS-0 statement
selection are rules. A2 Q&A and narratives need an on-premise SLM (D7, SDN-3,
SDN-9).

**Acceptance criteria**
- AC-SR5-1: Every answer cites at least one approved item. Citation checks: 100%
  of cited items exist in that version and country.
- AC-SR5-2: An XA question never returns XB content (0 tolerated). A foreign ID
  gets the unknown-ID response.
- AC-SR5-3: K1 recall@5 is reported on a labelled synthetic set. A1 is adopted
  only if it beats K1 by the margin agreed in advance (roadmap).
- AC-SR5-4: A2 must be rated more useful than AS-0 by blind reviewers on
  synthetic cases before it is shown (roadmap).
- AC-SR5-5: No network call leaves the environment during any SR-5 test
  (network-deny test passes).
- AC-SR5-6: Assistant output never changes a recommendation, tier or customer
  impact, and never states customer impact without a named evidence field.
- AC-SR5-7: Text from documents is rendered as text (no markup execution, as
  FB-12).

### SR-6 Historical incident similarity and probable root cause recommendations

**Operator need.** The analyst must choose which team to call first. The ranked
candidates help, but the analyst also wants to know "have we seen this
before, and what was it?".

**Story S6-a (implemented).** Candidates `xa-ai-db-06` and `xa-ai-mq-02` are
tied at 6 points. The tie line names both owners and the evidence that would
separate them.

**Story S6-b (missing).** The same situation shows "Similar past incidents (K1):
INC-XA-… (signature match 3 of 3 keys, 12 days ago): confirmed cause
xa-ai-mq-02, fix 'restart listener' (effective: yes)". Ranking points are
unchanged. The analyst sees the history next to the rules.

**Business value.** The correct team is called first more often (VK-3 proxy:
the rank of the confirmed cause).

**Data needed.** Approved `root_cause` and `resolution_action` feedback with
`candidate_rank`; `candidates_snapshot` (exists); pseudonymised decision
history (SDN-4).

**Rules versus AI.** F1–F7 and K1 signature similarity are rules. Calibrated
ranking and A1 embedding similarity are AI, adopted only if they beat the
rules.

**Acceptance criteria**
- AC-SR6-1: On Lara's held-out set: precision@1 at least 0.85 overall and at
  least 0.80 in every case family; precision@3 at least 0.95 (her §c).
- AC-SR6-2: A ranking change (rule weights D18 or a model) is accepted only if
  precision@1 does not fall and the false-link rate does not rise.
- AC-SR6-3: Similar cases are from the same country only, and use approved
  feedback only. Names are pseudonymised (0 real names in output).
- AC-SR6-4 (proposed target; Lara to confirm): on a labelled synthetic set, the
  planted similar past incident is in the top 3 for at least 0.90 of cases.
- AC-SR6-5: Similar-case lines never change points, rank, recommendation or
  tier (negative control 100%).
- AC-SR6-6: On real pilot data, precision@1 is reported from approved
  `root_cause` feedback as "n of m" with m at least 30 before any claim is
  made.

## 5. Data we must start collecting now

None of these items needs a model. The aim is that later learning is not
blocked by history we never kept.

| # | Data | Status | Why now | Needs |
|---|---|---|---|---|
| DC-1 | Raw input alerts with original IDs, per country, with the `reference_versions` used | Inputs are kept; retention is undecided (D14) | Every SR trains and measures on history; P1 needs 8–12 weeks | Owner decision D14: proposed at least 13 months to cover seasonality |
| DC-2 | `system_recommended` with `candidates_snapshot` | Exists | Baseline for precision and "what the system said" | Keep |
| DC-3 | Correlation accept/reject with reason | Exists | SR-1 labels | Keep |
| DC-4 | `external_ref` to the bank ITSM incident | Exists at `follow_up_complete` | Join key for confirmed outcomes | Encourage use; no workflow change |
| DC-5 | Recovery/OK events and heartbeats | Partly (sources.json intervals, recovery policies) | Redundancy readings, flapping, episode end times | Confirm the sources send them |
| DC-6 | The five feedback kinds (§3) | **Not collected** | The only source of labels for SR-1 to SR-4 and SR-6 | Owner approval of B-11 (a workflow addition) |
| DC-7 | Who was actually reached on a call | **Not collected** (`record_call` has only time and note) | VK-3 time to correct contact | Part of B-11 or `call_outcome`; Owner decision |
| DC-8 | Approved runbooks and known errors, versioned | **Not collected** (B-10) | SR-5 corpus | Owner approval of B-10 |
| DC-9 | Unmapped `resource_id` list over time | Shown per report, not trended | Catalogue gaps; SR-1 discovery | Use the existing metric; no build |
| DC-10 | Asset versions and lifecycle dates (kb-domains) | Proposed | Future version-risk analysis | Knowledge-base approval |

## 6. Delivery order from the business side

This follows Adam's phases A–D and adds no scope.
1. **Phase A (rules, no models):** B-11 feedback capture (DC-6, DC-7), B-12
   metrics from feedback, B-10 runbooks plus K1, AS-0, the exact-signature
   pattern line (SR-3), and the SR-6 similar-cases line with K1.
2. **Phase B (synthetic AI evaluation):** PI-2 gate, A1 against K1, A2 on
   synthetic data, C4 harness.
3. **Phase C/D (pilot labels, Owner gates):** C3/C5 discovery proposals (SR-1),
   P1 real, P3 precursors, calibrated ranking.

Dependency: SR-2 (feedback) is the root dependency. Without approved labels,
SR-1 discovery, SR-3 confirmed causes, SR-4 P3 and SR-6 precision on real data
cannot be measured.

## 7. Out of scope (this assessment)

- Any code, model, index, training run or new infrastructure.
- Automatic suppression, acknowledgement, closure or severity change from any
  SR.
- CRITICAL alert grouping (FC-1).
- Customer impact estimation.
- Online (self-updating) learning.
- Real data before a pilot is approved.

## 8. Open questions

| # | Question | For |
|---|---|---|
| SRQ-1 | Administrators may not be CMON users. Is `root_cause` and `call_outcome` recorded by the analyst on their behalf (as proposed), or do administrators get a feedback-only role? | Owner, Adam |
| SRQ-2 | Retention for DC-1 and the feedback (D14): is 13 months acceptable to the bank? | Owner |
| SRQ-3 | The proposed targets AC-SR1-5, AC-SR3-6 and AC-SR6-4 (0.90) are mine. Can Lara adopt or replace them in validation-scenarios.md? | Lara |
| SRQ-4 | Is `call_outcome.needed` meaningful before D9 defines "unnecessary call"? | Owner, Adam |
| SRQ-5 | Minimum support for an SR-1 discovery proposal: 20 co-occurrences (as P3)? | Adam |
| SRQ-6 | Should a recurring-pattern line (SR-3) be visible to analysts at once, or held behind a gate like PI-2? | Owner |

Answers to Lara's validation-scenarios.md questions that touch this document:
- **Q6 / FB-14:** refuse, as in §3 rule 6.
- **Q3 / RD-17:** a healthy peer changes only the impact reading, never the
  recommendation (G-2, G-4).
- **Q2 (false positives at MAJOR):** proposed: the "possible false positive"
  mark may apply up to MAJOR. CRITICAL and mandatory-escalation alerts are
  never marked (Lara's 0 tolerated); at most they get the FB-02 history line.
  The mark never changes review limits, so the SD-10 limits are unaffected.
  Owner to confirm.

Abd (Business Analyst)
