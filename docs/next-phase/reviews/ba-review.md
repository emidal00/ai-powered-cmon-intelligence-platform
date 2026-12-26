# Business Analyst review of the next-phase design package

| | |
|---|---|
| Reviewer | Abd, Business Analyst (separate reviewing role) |
| Date | 2026-12-22 |
| Reviewed | `docs/next-phase/` as found on branch `claude/gracious-ride-srn1fm`: README.md, requirements.md, analyst-flow.md, architecture.md, open-decisions.md, backlog.md, qa-validation-scenarios.md, ADR-004, ADR-005; current behaviour in `src/cmon/briefing.py`, `workflow.py`, `grouping.py`, `models.py` |
| Measured against | Sponsor Decision "Next Phase Authorization" (approved decisions 1-10, required design corrections, next sprint scope, required intelligence demonstration) and the operator's job: deciding quickly and defensibly whether ABNET should **call an administrator, monitor, or take no action** |
| Independence | Written without coordinating with the Architect or QA. I have not seen any edits the Architect is making in parallel. Findings may already be addressed in newer versions of those files. |

Severity: **blocker** means the sprint cannot be accepted or verified without the change. **Major** means
operational risk or a conflict with a sponsor decision. **Minor** means clarity or testability.

Proposed criteria use new prefixes (REC, REV, CAT, DIC, COR, RCA, EXP, MIS, SEG, MEA). That way
they do not clash with R-numbers the Architect may be renumbering. All examples use synthetic
country codes `XA` and `XB` (ISO user-assigned codes, not real countries) and invented hosts.

---

## Summary

| Severity | Count | Findings |
|---|---|---|
| Blocker | 6 | BA-05, BA-13, BA-24, BA-26, BA-28, BA-32 |
| Major | 18 | BA-01, BA-02, BA-06, BA-07, BA-08, BA-10, BA-14, BA-15, BA-16, BA-17, BA-18, BA-19, BA-20, BA-25, BA-27, BA-29, BA-30, BA-33 |
| Minor | 9 | BA-03, BA-04, BA-09, BA-11, BA-12, BA-21, BA-22, BA-23, BA-31 |
| **Total** | **33** | |

Overall view: the package correctly protects the evidence, and its rules decide while models only
assist. But it is strongest where the sponsor asked for the least (workflow states, closure,
ticking) and thinnest where the sponsor asked for the most (catalogue, dependencies, correlation,
symptom versus cause, explanation, missing information). The five newly approved intelligence items
have almost no testable criteria. The risk-based review also saves little: 3 of 16 actions on the
synthetic shift, and none on the urgent incidents, which is where the operator's time matters most.

---

## A. Governance and package-level findings

### BA-01: Owner roles look like independent review, but one author wrote the package
- **Document / section:** README.md document table ("Owner role"); requirements.md line 3 ("Status: proposed (Business Analyst)"); qa-validation-scenarios.md title ("QA Engineer").
- **Finding:** The package was written by the main session, but the documents are labelled as Business Analyst and QA Engineer work. The sponsor's rule is: "Do not present a single agent's work as independently reviewed by multiple roles."
- **Why it matters:** The sponsor may believe the criteria have already had BA and QA scrutiny. They have not. This review is the first independent BA review.
- **Severity:** major
- **Proposed change:** Replace "Owner role" with two columns, "Drafted by" (main session) and "Independently reviewed by" (filled in only when a separate role has actually reviewed it, with a link to the review file). Change requirements.md status to "proposed (drafted by main session; BA review: reviews/ba-review.md)".

### BA-02: Scope is not marked against the approved sprint, and decided items are still shown as open
- **Document / section:** requirements.md (all sections); backlog.md P1-P5; open-decisions.md D1, D3, D7, D11.
- **Finding:** (a) requirements.md mixes items in the approved sprint scope with items that are not approved for this sprint: R4.5 knowledge retrieval, R5 feedback capture, and B-14 alert maturity and blind spots. It also does not say which of these are deferred. (b) The newly approved MVP items are in P2/P4 of the backlog, behind feedback: B-07 catalogue, B-09 dictionaries, B-13 dependency correlation and root cause. (c) The sponsor has decided D1 (15 minutes, app- and alert-specific), D3 (WARNING group acknowledgement under eligibility rules), D7 (local models for architecture evaluation and synthetic PoC only) and D11 (centralised with segregation preferred), but these are still listed as open.
- **Why it matters:** Developers may build unapproved features while the sponsor's priorities wait. QA cannot tell which criteria must PASS in this sprint.
- **Severity:** major
- **Proposed change:** Add a "Scope" column to every criterion table: `Sprint (approved)`, `MVP (brought forward)` or `Deferred (needs approval)`. Mark R4.5 and R5.x `Deferred`. In open-decisions.md, add a "Status" column and record D1, D3, D7 and D11 as "Decided by sponsor, <date>", with the decided wording.

### BA-03: Several criteria depend on sections of another document
- **Document / section:** requirements.md R1.6 ("follow architecture section 3.2"), R2.1 ("every action in architecture section 4"), R4.6 ("seven questions in architecture section 8"), R6.1 ("each metric in architecture section 10").
- **Finding:** These criteria are not self-contained. A concurrent edit to architecture.md silently changes what QA must test.
- **Why it matters:** QA may test against a version nobody approved as requirements.
- **Severity:** minor
- **Proposed change:** Write the list of states, actions, questions and metrics into the criterion itself, or cite a fixed version of the architecture section (for example "architecture.md section 4 as of commit <sha>").

### BA-04: Examples use real-world country codes and city abbreviations
- **Document / section:** analyst-flow.md section 5-6; qa-validation-scenarios.md (JO, IQ, AE, SA; `amm`, `dxb`, `ruh`, `bgw`).
- **Finding:** The host names are invented, but the country codes and city codes are real. They may resemble the bank's actual footprint and naming.
- **Why it matters:** The hard rule is synthetic data only. Host names close to a real naming convention make it harder to show that no real infrastructure data is used.
- **Severity:** minor
- **Proposed change:** Ask the sponsor whether real ISO country codes are acceptable in synthetic fixtures. Until then, new fixtures (including the mobile banking scenario) use user-assigned codes `XA` and `XB`.

---

## B. Recovery and lifecycle (R1, architecture section 3)

### BA-05: Recovery is still validated by quiet period alone (design correction not applied)
- **Document / section:** requirements.md R1.7; architecture.md section 3.2 diagram ("quiet period passed with no PROBLEM"); qa-validation-scenarios.md QA-REC-05.
- **Finding:** R1.7 reaches `RECOVERY_VALIDATED` "after the quiet period with no recurrence". The sponsor requires the design to consider monitoring availability, expected reporting intervals and explicit recovery evidence. None of these appears in any criterion. If a source goes silent, its silence currently looks the same as recovery.
- **Why it matters:** This is the most dangerous kind of false comfort for an operator. A collector outage looks exactly like a healthy service. An episode would show "validated" when nobody can see the service at all.
- **Severity:** blocker
- **Proposed change:** Replace R1.7 with:
  - **REC-1** An episode can be shown as "Recovery confirmed" only when **all** of these hold at evaluation time T: (a) at least one explicit RECOVERY event is linked to it (an observed state field or a dictionary match; silence never counts); (b) no PROBLEM event for the episode arrived after that recovery; (c) the applicable quiet period has elapsed since the recovery; (d) every source that reported the problem has reported something (alert or heartbeat) during the quiet period, within 2× its expected reporting interval (the factor is configurable); (e) any extra confirmation the policy requires is present.
  - **REC-2** Example: on `mb-db-01` (XA), problem at 09:02 and recovery at 09:22 from `db-mon`, quiet period 15 minutes. `db-mon` reports every 1 minute and its last report is at 09:44. At T=09:45 the episode is "Recovery confirmed". Same input, but `db-mon` reported nothing after 09:23: the episode shows "Recovery reported, not confirmed: db-mon not reporting since 09:23 (expected every 1 min)".
  - **REC-3** Problem alerts with no recovery event, followed by 60 minutes of silence: the episode is never "Recovery confirmed". It shows "No recovery reported" and appears under missing information.
  - **REC-4** If a source has no expected reporting interval configured, condition (d) cannot be checked. The briefing then reports "monitoring availability UNKNOWN for <source>" and does not confirm recovery.

### BA-06: The quiet-period policy is per application only; the sponsor also approved per-alert policies
- **Document / section:** open-decisions.md D1 ("configurable per application"); architecture.md section 3.2; requirements.md R1.7.
- **Finding:** The sponsor approved "a configurable 15-minute recovery quiet period as the initial default. Allow application-specific and alert-specific policies." Nothing says which policy wins, or how the operator sees which one applied.
- **Why it matters:** An approver cannot challenge a "confirmed" status without knowing whether 15 minutes or a 2-minute override was used.
- **Severity:** major
- **Proposed change:**
  - **REC-5** Policy resolution order: alert-specific (application + canonical condition) > application-specific > global default (15 minutes). Example: Mobile Banking (synthetic) has an application policy of 20 minutes, and its condition "HTTP 5xx rate high" has an alert policy of 10 minutes. A gateway 5xx recovery uses 10 minutes, and a database recovery in the same application uses 20 minutes.
  - **REC-6** The episode shows the policy ID, the level it came from (alert, application or default), the quiet-period value and the policy version. All of these are recorded in the ledger entry for the lifecycle transition.
  - **REC-7** A policy change takes effect only as a new approved version. Episodes evaluated under the old version can be re-evaluated and give the same result.

### BA-07: Recovery-group membership outside the grouping window is undefined, and so is a recovery with no problem
- **Document / section:** requirements.md R1.4, R1.5, R1.10; grouping window semantics (5 minutes, anchored on the first alert); qa-validation-scenarios.md QA-REC-04.
- **Finding:** R1.5's example puts the recovery in the same group because it falls within the window. A real recovery usually arrives after the 5-minute window has closed. R1.4 says it attaches to the "episode", and R1.10 says it must be in exactly one group, but nothing says which group. QA-REC-04 expects a "recovery without problem" display that no requirement asks for.
- **Why it matters:** The evidence rule (each alert ID in exactly one group) and the recovery link must both hold in the common case, not only in the convenient one.
- **Severity:** major
- **Proposed change:**
  - **REC-8** A RECOVERY event that arrives after its episode's last problem group window becomes a recovery-only group (exactly one group) and is linked to the episode. The briefing shows the link on the problem group as "Recovery: MB-022 at 09:22 (db-mon)".
  - **REC-9** A RECOVERY event with no open episode in the same country, resource, category and condition key is listed as "Recovery with no matching problem". It is never attached elsewhere, and it appears under missing information ("problem alert not received or condition not recognised").

### BA-08: A recovered transient CRITICAL still recommends calling the administrator, which works against the sponsor's main value metric
- **Document / section:** requirements.md R1.5 ("the recommendation is unchanged by the recovery").
- **Finding:** Keeping the recommendation unchanged is safe, but it means a CRITICAL that cleared and was confirmed within minutes still says CALL ADMINISTRATOR. The sponsor measures success by "reduced unnecessary administrator intervention".
- **Why it matters:** This is exactly the call ABNET most often wants to avoid. The design gives the analyst no structured way to see that, and no data to measure it.
- **Severity:** major
- **Proposed change:** Do not decide this on the sponsor's behalf (see sponsor question Q4). Until it is decided, add:
  - **EXP-6** Whenever an incident's recommendation is CALL and any episode in it is "Recovery reported" or "Recovery confirmed", the explanation shows the recovery status, time and evidence IDs next to the recommendation.
  - **REC-10** The system never changes the recommendation because of a recovery. A recovery never closes an incident or suppresses an alert.

### BA-09: Lifecycle evaluation depends on "now", so determinism is undefined
- **Document / section:** requirements.md R1.7; CLAUDE.md determinism rule.
- **Finding:** Quiet-period outcomes depend on the evaluation time, but no criterion makes that time an explicit input.
- **Why it matters:** Without it, tests and replays cannot be repeated, and a server and a preview could show different states.
- **Severity:** minor
- **Proposed change:** **REC-11** Lifecycle evaluation takes an explicit evaluation time T. The same alerts, the same reference-data versions and the same T give identical episode states. The briefing prints "Lifecycle evaluated at T (UTC)".

### BA-10: The design is drifting into a standalone incident-management system
- **Document / section:** architecture.md section 3.2 (statuses `MONITORING`, `CLOSED`); requirements.md R1.9; open-decisions.md D5; architecture.md section 10 ("from approved to closed"); analyst-flow.md section 4 (MON → CL).
- **Finding:** Closure, closure reasons, who may close, and approved-to-closed time are incident-management features. The sponsor said the objective is CMON Intelligence, not a standalone incident-management system. What the sponsor actually requires is that recovery confirmation must not close anything automatically.
- **Why it matters:** Every incident-management feature competes with the intelligence features for the same sprint. It also creates a second system of record next to whatever tool the bank already uses for incidents.
- **Severity:** major
- **Proposed change:** Rename CMON's object to a **decision record**. Its lifecycle ends at "Decision approved", and recovery evidence keeps being linked afterwards. Replace "Close" with "Mark CMON follow-up complete" (an analyst action, logged, with an optional external ticket reference). Remove D5. Add to Out of scope: assignment, prioritisation, SLA timers, notifications, escalation chains and ticket closure. Keep **REC-10** (no automatic closure).

---

## C. Decision history (R2, architecture section 4)

### BA-11: Recording the recommendation "each time it is computed" floods the history
- **Document / section:** requirements.md R2.4.
- **Finding:** If the recommendation is computed on every page view or refresh, the ledger fills with identical entries. The approver then cannot find the one change that matters.
- **Severity:** minor
- **Proposed change:** **R2.4 (rewritten)** A `system_recommended` entry is added (a) when the incident is opened, (b) whenever the computed recommendation, rule or evidence set differs from the last recorded entry, and (c) as a snapshot attached to every submit and approve entry. Identical recomputations add no entry.

### BA-12: Decisions the sponsor wants preserved are missing from the ledger action list
- **Document / section:** architecture.md section 4 `action` list; requirements.md R2.1, R2.5.
- **Finding:** Several decision-relevant events have no ledger action: a risk tier being assigned or changed, a correlation suggestion being accepted or rejected by the analyst, the cause-candidate ranking shown at submit time, the recovery policy version used, and the time the administrator was actually called (see BA-13). R2.5 describes the hash chain correctly as tamper evidence, but no criterion stops documents or the user interface from calling it "tamper-proof".
- **Severity:** minor
- **Proposed change:** Add the actions `tier_assigned`, `correlation_accepted`, `correlation_rejected`, `candidates_snapshot` and `administrator_called` (if BA-13 is accepted). Add **R2.7**: no document or screen describes the ledger as "tamper-proof". The wording used is "tamper-evident", and QA checks this with a text search.

---

## D. Analyst experience and risk-based review (R3, analyst-flow.md)

### BA-13: The most urgent incidents get the slowest path, and it is unclear whether approval gates the call
- **Document / section:** analyst-flow.md section 2 (tier C: "any CRITICAL alert · system recommendation CALL ADMINISTRATOR"), section 4 flow (review → submit → approve → MONITORING), section 6 (tier C groups save 0 actions).
- **Finding:** Every CALL incident is tier C, so every alert must be reviewed individually, then submitted, then approved by a second person. The flow never says when ABNET actually calls the administrator. Read literally, the call happens after four-eyes approval of a fully reviewed incident.
- **Why it matters:** For a CRITICAL outage, a review-then-approve gate in front of the call adds minutes. Those minutes come straight out of the response time. If ABNET calls before approval in practice, the record will not match reality, and the measurement will be wrong.
- **Severity:** blocker
- **Proposed change:** The sponsor must decide (Q1). Proposed wording for the analyst flow:
  - **REV-1** A CALL ADMINISTRATOR recommendation, its rule and its evidence IDs appear on the incident list as soon as the groups are formed, before any review action.
  - **REV-2** CMON never blocks or delays a call. An analyst can record "Administrator called at HH:MM" at any status, and it is added to the ledger as `administrator_called`.
  - **REV-3** Four-eyes approval applies to the recorded decision and its justification. If the call was made before approval, the approver sees "Call already placed at HH:MM by <analyst>".

### BA-14: Tier A eligibility goes beyond what the sponsor approved
- **Document / section:** analyst-flow.md section 2, tier A ("Max severity MINOR or lower (WARNING allowed, open decision D3)"); open-decisions.md D3.
- **Finding:** The severity order is INFO < WARNING < MINOR < MAJOR < CRITICAL (`models.py`). "MINOR or lower" therefore covers MINOR groups. The sponsor approved group acknowledgement for **WARNING-level** groups only. The parenthesis "WARNING allowed" suggests the author thought WARNING sat above MINOR.
- **Why it matters:** MINOR groups would get group acknowledgement without sponsor approval.
- **Severity:** major
- **Proposed change:** **REV-4** Tier A requires a maximum severity of WARNING or lower. A group whose maximum severity is MINOR is never tier A. Test: an otherwise eligible group with alerts WARNING, WARNING, MINOR is tier B. Whether INFO-only (NO ACTION) groups qualify is put to the sponsor (Q3); until then they follow the same eligibility rules as WARNING groups.

### BA-15: Tier A eligibility can hide a correlated or unmapped problem
- **Document / section:** analyst-flow.md section 2, tier A conditions, and section 3, conflict signals.
- **Finding:** The listed conditions look only inside the group. Four cases are missing. (a) An unmapped component at WARNING: D4 covers only MAJOR and above. (b) A WARNING group linked through the dependency graph to a tier B or C group that is not in the same incident; conflict signal 3 applies only within one incident. A WARNING disk-latency alert on the storage under a CRITICAL database is exactly the evidence that must not be acknowledged alone. (c) A recovery with no matching problem. (d) A sudden burst of repeats (for example 200 WARNING alerts in 5 minutes where the usual rate is 2).
- **Why it matters:** Group acknowledgement saves time only if the analyst can trust that nothing important is inside the group or connected to it.
- **Severity:** major
- **Proposed change:** **REV-5** Tier A requires **all** of the following:
  1. maximum severity WARNING or lower;
  2. system recommendation MONITOR or NO ACTION;
  3. one canonical condition and one source state, with no UNCLASSIFIED event;
  4. application mapped, and application criticality known and not TIER1;
  5. no conflict signal;
  6. no dependency-graph link to a group or incident that is tier B or C, or that recommends CALL, in the same country, within the correlation window;
  7. no "recovery with no matching problem" in the group;
  8. alert count no higher than the configured burst threshold (proposed default 20 per window; open question).

  Test: in XA, a WARNING latency group on `mb-stor-01` that is linked to a CRITICAL `mb-db-01` group is tier B, and the reason shown names the linked group ID.

### BA-16: Acknowledgement can be stale, and new alerts after an acknowledgement are not covered
- **Document / section:** requirements.md R3.2, R3.8; analyst-flow.md section 7.
- **Finding:** R3.8 handles new alerts that **raise** the tier. Two cases are not handled: (a) a new alert of the same tier arriving after acknowledgement, and (b) an alert arriving between the moment the analyst opens the group and the moment they press acknowledge.
- **Why it matters:** An acknowledgement must cover exactly what the analyst saw. Otherwise "every alert ID traceable" is true on paper while nobody has actually looked at the alerts.
- **Severity:** major
- **Proposed change:**
  - **REV-6** A group acknowledgement carries the list of alert IDs shown to the analyst. If the group's current members differ when the acknowledgement is submitted, the acknowledgement is rejected with "Group changed: N new alerts since you opened it", and nothing is recorded as acknowledged.
  - **REV-7** Alerts that join a group after its acknowledgement are shown as "N not yet reviewed" and are not covered by the earlier acknowledgement. The ledger lists exactly which IDs each acknowledgement covered.

### BA-17: Tier C reviews every repeat one by one, so the workload saving misses where the volume is
- **Document / section:** analyst-flow.md section 2 tier C and section 6 (13 of 16 actions remain; every CALL group saves 0).
- **Finding:** A CRITICAL group of 40 identical repeats from one source still needs 40 individual reviews. The risk-based review saves effort only on low-risk groups, which the operator could already read quickly.
- **Why it matters:** The sponsor approved risk-based review to cut manual work without hiding critical or conflicting evidence. Reviewing exact repeats one at a time adds no scrutiny.
- **Severity:** major (needs a sponsor decision, Q2)
- **Proposed change:** Offer a sponsor option, "distinct-evidence review" for tier C. Every **distinct** evidence item must be reviewed individually: each distinct (source, severity, canonical condition) combination, every CRITICAL alert, every alert named in a conflict signal and every recovery. Exact repeats are listed (expandable) and covered by one acknowledgement, which records their IDs. Example: a group of 1 CRITICAL and 39 identical MAJOR repeats from `gw-mon`, plus 1 MAJOR from `apm-agent`, needs 3 individual reviews, not 41. Until the sponsor decides, keep "every alert".

### BA-18: Escalating overrides are slowed down
- **Document / section:** requirements.md R3.5; analyst-flow.md section 2 (tier C when "the analyst intends to override").
- **Finding:** Any override forces tier C, including an analyst choosing CALL when the system says MONITOR.
- **Why it matters:** Extra review before escalating discourages caution. Downgrades are the risky overrides, and they are also the ones that reduce unnecessary calls, so they deserve the scrutiny.
- **Severity:** major
- **Proposed change:** **R3.5 (rewritten)** Choosing a less cautious recommendation than the system's (CALL → MONITOR or NO ACTION, MONITOR → NO ACTION) makes the incident tier C and requires a reason. Choosing a more cautious one requires a reason but adds no review steps. Both are recorded in the ledger with their direction (`override_down` or `override_up`).

### BA-19: Nothing says what the approver must see before deciding
- **Document / section:** analyst-flow.md section 7 (one bullet); requirements.md R3.
- **Finding:** The four-eyes approver decides call, monitor or no action on a summary, but no criterion defines that summary.
- **Why it matters:** An approver who cannot see conflicts, overrides and gaps on one screen will approve whatever is in front of them, and four-eyes becomes a formality.
- **Severity:** major
- **Proposed change:** **REV-8** The approval view shows, without extra navigation:
  1. the system recommendation, the rule and its inputs, and the analyst's choice and reason;
  2. any recommendation change since submission (old and new values, the triggering alert IDs);
  3. the risk tier and its reasons;
  4. the conflicting evidence;
  5. the missing information (MIS list);
  6. the top cause candidates with their labels;
  7. which alert IDs were reviewed individually and which were covered by each group acknowledgement;
  8. the recovery status of each episode and the policy that applied;
  9. customer impact with its basis;
  10. whether and when the administrator was called.

  Test: each element is present in the approval view of the mobile banking scenario.

### BA-20: Operator-facing wording can mislead
- **Document / section:** analyst-flow.md (tier letters, "Acknowledge group"); architecture.md section 3.2 (`RECOVERY_VALIDATED`); ADR-005 labels; briefing labels.
- **Finding:** In most monitoring tools, "acknowledge" means silencing an alert. Operators may read "Acknowledge group" as suppression, which the sponsor forbids. "Tier A/B/C" says nothing about the action needed. "RECOVERY_VALIDATED" suggests the service itself has been checked. "DERIVED" and "INFERRED" are not everyday operator words. "NO ACTION" can be read as "ignore and discard".
- **Severity:** major
- **Proposed change:** Keep the internal codes, and show this wording on screen:

  | Internal | Shown to the operator |
  |---|---|
  | group_acknowledged | "Mark group reviewed (alerts stay visible and recorded)" |
  | Tier A / B / C | "Quick review" / "Key-evidence review" / "Full review" |
  | RECOVERY_DETECTED | "Recovery reported, not yet confirmed" |
  | RECOVERY_VALIDATED | "Recovery confirmed by evidence" (with the evidence IDs) |
  | OBSERVED | "Seen in alerts" |
  | DERIVED | "Calculated by rule" |
  | INFERRED | "Inferred, not confirmed" |
  | UNKNOWN | "Unknown: <what evidence is missing>" |
  | NO ACTION | "No administrator action needed now (alerts kept)" |
  | Probable root cause | "Probable cause (candidate)" |

  Test: none of the words "acknowledge", "suppress", "validated" or "root cause confirmed" appears on screen without its qualifier.

### BA-21: Label assignment is inconsistent between documents
- **Document / section:** architecture.md section 3.1 (a dictionary-matched recovery is `DERIVED`) and section 5 (a catalogue mapping is `INFERRED`); requirements.md R3.6 ("INFERRED cite a catalogue or knowledge version").
- **Finding:** A lookup in approved reference data (catalogue, dictionary) is labelled DERIVED in one place and INFERRED in another. If every catalogue fact is INFERRED, the label stops warning the operator about real guesses.
- **Severity:** minor
- **Proposed change:** **R3.6a** A deterministic lookup in approved, versioned reference data is DERIVED and cites the reference-data ID and version (for example "mb-db-01 belongs to Mobile Banking (synthetic), catalogue XA v3"). A statement that goes beyond the data is INFERRED and cites its basis. Examples: "this application may be affected", or a cause candidate.

### BA-22: "Statement" and "one alert per source" are not defined, so the criteria cannot be tested
- **Document / section:** requirements.md R3.6, R3.3.
- **Finding:** R3.6 requires a label on every "statement" but never says what a statement is. R3.3 highlights "one alert per distinct source" but never says which alert.
- **Severity:** minor
- **Proposed change:** **R3.6b** A statement is each line of the briefing's question sections, and each such line starts with exactly one label. **R3.3a** The highlighted alert per source is the highest-severity alert from that source, then the earliest, then the lowest alert ID.

### BA-23: The effect table counts clicks, which can be mistaken for value
- **Document / section:** analyst-flow.md section 6.
- **Finding:** "Actions today 16 → proposed 13" counts ticks. The sponsor said value is not measured by screens, workflows or test counts.
- **Severity:** minor
- **Proposed change:** Retitle the column "Review clicks (synthetic test result; not time, not value)". Point readers to MEA-1 to MEA-6 for value.

---

## E. Application and knowledge intelligence (newly approved MVP items)

### BA-24: The catalogue and dependency model has almost no acceptance criteria
- **Document / section:** requirements.md R4.1-R4.2 (the only catalogue criteria); architecture.md section 5.
- **Finding:** The sponsor brought forward the application catalogue and dependency mapping. No criteria cover dependency edges, component-level support teams, versioning or validation of the catalogue.
- **Why it matters:** Correlation, cause candidates, "who to call" and missing information all depend on this data. Without criteria, QA cannot accept any of them.
- **Severity:** blocker
- **Proposed change:**
  - **CAT-1** The catalogue is loaded per country, and every entry carries its country, ID and version. Loading fails with a clear error if any entry lacks a country, refers to a component in another country, or has a dependency edge whose ends are in different countries.
  - **CAT-2** Lookups are keyed by (country, resource_id). Test: `mb-db-01` exists in both XA and XB catalogues, mapped to different applications. An XA alert resolves only to the XA application, and an XB alert only to the XB application.
  - **CAT-3** Dependency edges have a direction and a type (calls, stores-in, routes-via, runs-on). "Components that depend on X" and "components X depends on" give the exact expected sets for the scenario fixture.
  - **CAT-4** Each component has a support team reference (synthetic). If it is missing, "who to contact" is UNKNOWN for that component and appears under missing information.
  - **CAT-5** Every briefing cites the catalogue version used, and re-running with the old version gives the old output.
  - **CAT-6** An alert on a resource that is not in its country's catalogue shows application UNKNOWN and criticality UNKNOWN, appears in missing information, and is never correlated through the dependency graph.

### BA-25: Application-specific dictionaries have no criteria
- **Document / section:** requirements.md R1.2 (recovery phrases only); architecture.md section 5 `Dictionary`.
- **Finding:** Synonyms, condition codes and noise words are untested. So are precedence between application and global dictionaries, country scope and approval.
- **Severity:** major
- **Proposed change:**
  - **DIC-1** Precedence: application dictionary > global dictionary. Example: "DB-0042" maps to canonical condition "connection pool exhausted" in Mobile Banking (synthetic) and to "replication lag" in Reporting (synthetic). The same title on components of each application gives the matching canonical condition.
  - **DIC-2** A dictionary match is shown as DERIVED, citing the dictionary ID, entry and version.
  - **DIC-3** A dictionary entry never changes severity, recommendation or customer impact.
  - **DIC-4** Dictionaries are country-scoped. An XA entry is never applied to XB alerts.
  - **DIC-5** Dictionary changes take effect only as a new version approved by someone other than the submitter (sponsor decision 7).
  - **DIC-6** A condition with no dictionary entry for its application is listed under missing information as "condition not in <application> dictionary".

### BA-26: Cross-source correlation has no criteria
- **Document / section:** architecture.md section 7 (one table row); backlog B-13 (P4, size L).
- **Finding:** Today's "same condition on another resource" observation is matched on title only. The approved correlation has no criteria for linking across categories through dependencies, for excluding coincidences that are only close in time, or for its effect on evidence.
- **Why it matters:** Correlation is the main lever for reducing the number of administrator calls. One correlated incident needs one call, not one per symptom. Wrong links are equally harmful, because they hide unrelated problems.
- **Severity:** blocker
- **Proposed change:**
  - **COR-1** Two groups are linked only if they are in the same country, a dependency path of at most N hops connects their components (proposed N=4), and their active periods overlap or fall within the correlation window (proposed 10 minutes).
  - **COR-2** Groups that are close in time, with no dependency path, are never linked, even in the same category. Test: a storage alert on `bk-stor-02` (Backup) during an `mb-stor-01` (Mobile Banking) episode is not linked.
  - **COR-3** Correlation never changes group membership, so every alert ID stays in exactly one group.
  - **COR-4** Each link shows the dependency path (component → edge type → component), the time offset and the catalogue version. It is labelled DERIVED for the link and INFERRED for its meaning.
  - **COR-5** Correlation is a suggestion. The analyst accepts or rejects each linked group when opening the incident, and the ledger records it.
  - **COR-6** The result is the same for any input order and does not depend on resource names. Renaming all components consistently gives the same links.

### BA-27: Symptom versus probable cause is underspecified
- **Document / section:** requirements.md R4.7; architecture.md section 7, "Probable root cause" row.
- **Finding:** R4.7 requires INFERRED labels and alternatives, but not how symptoms are told apart from causes. It also does not say the ranking must explain itself, or how conflicting evidence lowers a candidate's rank. "Highest severity" is listed as a ranking factor, which would rank a downstream CRITICAL symptom above its quieter upstream cause.
- **Severity:** major
- **Proposed change:**
  - **RCA-1** Each linked component is marked "probable cause candidate" or "probable symptom". A component is a symptom candidate when it depends (directly or transitively) on another component with an earlier problem in the same correlated set.
  - **RCA-2** Candidates (components not marked as symptoms under RCA-1) are ranked by documented, generic factors in a fixed order:
    1. first problem time, earliest first;
    2. number of alerting dependents in the correlated set, more first;
    3. supporting minus conflicting evidence count, higher first;
    4. severity, used only to break remaining ties.

    An upstream component whose problem started **after** its dependent's problem is not ranked above that dependent, because dependency position alone does not imply cause. The tolerance for clock skew between sources is a configurable parameter (proposed 30 s).
  - **RCA-3** Each candidate lists its supporting and its conflicting evidence, with alert IDs and labels. An empty list is shown as "none found".
  - **RCA-4** At least one alternative is shown whenever more than one candidate exists. Wording is always "probable"; the system never states a cause as confirmed.
  - **RCA-5** No component name, alert ID or title from a fixture appears in ranking code (see the scenario's anti-hardcoding criteria).

### BA-28: The explainable recommendation does not answer the operator's real questions
- **Document / section:** requirements.md R4.6; architecture.md section 8; briefing.py (one recommendation per group).
- **Finding:** Recommendations are made per group. A correlated outage therefore produces several "call administrator" lines, possibly one per symptom team, and none for the probable cause if that group is only MAJOR from one source. The explanation names the rule that fired. It does not say what would change the recommendation, or whom to call.
- **Why it matters:** ABNET's job is one decision: call, and whom, or monitor, or do nothing. Without an incident-level recommendation, CMON multiplies calls instead of reducing them.
- **Severity:** blocker
- **Proposed change:**
  - **EXP-1** Each correlated incident has one incident-level recommendation: the strongest per-group recommendation, which keeps rules 1-4 unchanged. The groups that produced it are listed.
  - **EXP-2** The explanation states the rule ID and version, its inputs with alert IDs, and the nearest unmet threshold. Example: "Would be MONITOR if no CRITICAL alert were present" or "Would become CALL if a second source reports MAJOR".
  - **EXP-3** For CALL, the explanation names the support team of the top cause candidate as INFERRED "first contact", with the teams of the alternative candidates. If unknown, it shows UNKNOWN (CAT-4). This is subject to sponsor question Q5.
  - **EXP-4** For MONITOR and NO ACTION, the explanation states what is being watched and which evidence would escalate it.
  - **EXP-5** Every explanation sentence carries one label (R3.6), and the explanation is generated without network or model calls (R3.7).

### BA-29: Missing information is not reported anywhere
- **Document / section:** requirements.md (no criterion); architecture.md section 8 (no question for it).
- **Finding:** The sponsor's demonstration requires the system to identify missing information. Today, gaps appear only implicitly, as UNKNOWN values.
- **Severity:** major
- **Proposed change:** **MIS-1** Every incident briefing has a "Missing information" section. It lists, as UNKNOWN statements, each of the following that applies:
  1. no configured customer-impact field;
  2. a source that reported a problem but has not reported within 2× its expected interval;
  3. an episode with no recovery event;
  4. a recovery that lacks the confirmation its policy requires;
  5. an unmapped component;
  6. a component with no support team;
  7. a condition missing from the application dictionary;
  8. a recovery with no matching problem;
  9. a dependency of a linked component with no monitoring data.

  An empty section reads "No gaps detected against the configured checks", never just blank. Each item names the evidence that would resolve it.

### BA-30: Customer impact is set by the presence of a field, not by its value
- **Document / section:** requirements.md R4.3 ("unless a configured impact field is present").
- **Finding:** A business-transaction failure rate of 0.1 % is "present" but shows no impact. A missing field and a healthy field are different facts.
- **Severity:** major
- **Proposed change:** **R4.3 (rewritten)** Customer impact is OBSERVED only when a configured impact field on an alert in the incident exceeds its configured threshold. The briefing cites the alert ID, the field, the value and the threshold. A configured field below its threshold gives "No impact observed in <field> (value, threshold); overall customer impact UNKNOWN". No configured field gives "UNKNOWN: no customer-impact evidence". Severity, response time or a customer-facing dependency never sets customer impact.

### BA-31: The seven briefing questions do not cover the sponsor's demonstration points
- **Document / section:** requirements.md R4.6; architecture.md section 8.
- **Finding:** Three sponsor demonstration points are not covered: symptoms versus probable causes (point 4), supporting and conflicting evidence (point 5), and missing information (point 8).
- **Severity:** minor
- **Proposed change:** Extend the list to ten questions: add "Which alerts are symptoms and which are probable causes?", "What evidence conflicts with this conclusion?" and "What information is missing?". Each answer follows R3.6.

---

## F. Country segregation

### BA-32: Segregation is specified only for grouping, lookups and the user interface
- **Document / section:** requirements.md R4.1, R4.5; qa-validation-scenarios.md section D (CTY-06 tests the API and the UI only); architecture.md principle 5.
- **Finding:** The sponsor's correction requires enforcement at the data, API, retrieval, authorization and audit layers. No criterion covers access by a user scoped to one country, API responses, filtering before ranking in retrieval, audit or ledger partitioning, or exports and metrics.
- **Why it matters:** A data or API leak of another country's alerts is a regulatory breach even if the screen never shows them.
- **Severity:** blocker
- **Proposed change:**
  - **SEG-1 (data)** Every stored record (alert, group, episode, decision record, ledger entry, catalogue, dictionary, policy, metric) carries exactly one country. A record without a country is rejected at load.
  - **SEG-2 (API)** A caller scoped to XA who requests an XB record by ID gets the same "not found" response as for an ID that does not exist, and the attempt is logged. List endpoints return only XA records.
  - **SEG-3 (retrieval)** Catalogue, dictionary, policy and knowledge retrieval filter by country **before** matching or ranking. Test: an XB item that matches better is never returned, and never counted, for an XA query.
  - **SEG-4 (authorization)** Approving, acknowledging, overriding and recording a call each require the actor's country scope to include the incident's country. Until SSO exists, the scope is a configured synthetic role list.
  - **SEG-5 (audit)** Ledger verification runs per country. Exporting XA's ledger contains no XB entry or ID.
  - **SEG-6 (correlation and metrics)** No correlation link, cause candidate, recovery attachment or metric aggregate combines two countries. This holds even when resource names and titles are identical.

---

## G. Measurement

### BA-33: Baseline measurement is not defined well enough to prove value
- **Document / section:** requirements.md R6.1-R6.3; architecture.md section 10; open-decisions.md D9, D10.
- **Finding:** (a) "Administrator intervention" is not defined. (b) "Alert review time" runs from the first alert to the acknowledgement, which mixes queue waiting with handling effort. (c) The sponsor names "improved investigation quality", but there is no metric for it. (d) It is not stated what this sprint delivers for "baseline measurement". On synthetic data, it can only deliver the measuring instrument and definitions, not a baseline.
- **Why it matters:** The sponsor will judge the project on these numbers. Definitions fixed after the fact cannot be trusted.
- **Severity:** major
- **Proposed change:**
  - **MEA-1** Administrator intervention = an `administrator_called` ledger entry (BA-13). Unnecessary intervention follows D9, and is computed only from approved feedback.
  - **MEA-2** These times are recorded separately from ledger timestamps: time to first look (first alert → first `opened` or view), handling time (opened → submitted) and decision time (submitted → approved).
  - **MEA-3** Investigation-quality indicators, computed from approved feedback only:
    - the share of incidents whose confirmed cause was among the shown candidates, and the share where it ranked first;
    - the return rate at approval;
    - the share of briefings with no UNKNOWN that was later found knowable.
  - **MEA-4** Calls per correlated incident (target: no more than 1 for single-cause incidents).
  - **MEA-5** In this sprint, the deliverable is the instrument: the metrics above are computed on the synthetic scenario, tagged "synthetic test result", and a baseline-capture template is defined for D10. No benefit figure is reported.
  - **MEA-6** A report that mixes environments, or that computes "verified hours saved" without a recorded baseline for the same team and country, is refused with a message.

---

## Questions for the sponsor

1. **Call timing (BA-13):** Does four-eyes approval have to happen before ABNET calls the administrator, or does it record and approve the decision after an urgent call has been placed?
2. **Tier C effort (BA-17):** May full review cover exact repeats with one recorded acknowledgement, while every distinct, critical, conflicting and recovery alert is still reviewed individually?
3. **Group-review eligibility (BA-14):** Is group review approved for WARNING only, or also for INFO (NO ACTION) groups? We have assumed that MINOR is excluded.
4. **Recovered transients (BA-08):** When recovery is confirmed by evidence, may the analyst choose MONITOR instead of CALL with a reason, the system still never changing it automatically? Or must CALL always stand?
5. **Whom to call (BA-28):** Should CMON name the support team of the probable cause as the INFERRED first contact? This requires component-level support teams in the catalogue.
6. **System of record (BA-10):** Is there an existing incident or ticket tool that CMON should reference, so that CMON stops at "decision approved" and does not manage closure?
7. **Value definitions (BA-33):** Do you accept the proposed definitions of administrator intervention and investigation quality, and is a 4-week, one-country baseline (D10) acceptable?
8. **Synthetic codes (BA-04):** Are real ISO country codes acceptable in synthetic fixtures, or should all fixtures use user-assigned codes such as XA and XB?
9. **Single-source CRITICAL recovery (BA-05):** When only one source monitors a CRITICAL component, what counts as confirming evidence: a later healthy heartbeat from that source, a downstream healthy probe, or a human check?
