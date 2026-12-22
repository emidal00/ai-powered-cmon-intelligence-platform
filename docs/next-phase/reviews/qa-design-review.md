# QA design review of package v2 (task W4)

Reviewer role: QA Engineer (qa-tester), independent run. Date: 2026-12-22.
Branch `claude/gracious-ride-srn1fm`, HEAD `423171c`.

Independence: this review did not read `reviews/ba-review.md` or
`reviews/mobile-banking-scenario-requirements.md`, and did not coordinate with
the Architect. It is a design review. **No implementation exists yet**, so no
acceptance criterion is reported PASS or FAIL here. Every result below comes
either from reading the documents or from a throwaway re-implementation of
the specified rules that QA wrote from the spec text only.

## 1. Summary

**Method.** QA re-implemented the Sprint 1 rules (classification,
state-stripped tokens, canonical condition, grouping and recovery placement,
episode lifecycle and validation, situations, F1–F6 scoring, roles, wording,
C1–C7, M1–M8, Rules 1–4 and review tiers) in
`/tmp/claude-0/s/147304120023/scratchpad/qa-w4/spec_model.py`. The script
reads the catalogue and the DICT-JO-MB JSON straight out of the design
markdown, so the reference data is exactly what is documented. It imports only
`SYNONYMS`, `NOISE_WORDS` and `EXACT_PREFIX` from today's `similarity.py`
(the BASE vocabulary). Baseline before review: `pip install -e ".[test]"`, then
`pytest -q` gave `135 passed in 4.73s`, and `python -m cmon.demo` gave
`5 alerts -> 3 groups`, `Counts: [3, 1, 1]`.

**Headline results.**
- The Architect's core numbers for the demonstration **reproduce**: 24 alerts
  → 11 groups (21 problem, 3 recovery, 10 duplicate problem alerts), 5
  situations, S1 with 7 groups, the full F1–F6 table (san02 7, db01 6,
  dbhost01 4, sw03 4, pay-svc 1, auth-svc 0, gw01 −1), all roles, "moderate"
  wording, the recommendations (2 CALL groups, 1 CALL situation), recovery
  links, and db01 RECOVERY_VALIDATED at 09:32. Variants V1, V2 and V3 also
  reproduce.
- The **expected results cannot be used as a test oracle as written**. The
  missing-information list (point 8) leaves out 14 items that the stated
  generators produce. One conflicting-evidence item and one supporting note
  are missing, and one liveness time is wrong under the stated rule
  (QA-D-11, QA-D-22). Two tier and feature results depend on wording that two
  builders would read differently (QA-D-12, QA-D-23).
- **Two blockers in the recovery design.** (1) Any title containing a
  recovery word is classified RECOVERY even when it is negated, so a CRITICAL
  "Database NOT restored after failover" becomes a recovery-only group with
  NO ACTION. Attached to a WARNING group, it produces **tier A** with a
  CRITICAL alert inside and a VALIDATED recovery (QA-D-01). (2) The liveness
  window is anchored at the end of the quiet period, not at `as_of`. An
  episode therefore validates while every source has been silent for hours,
  which is the failure that sponsor correction (b) asked the design to
  prevent (QA-D-02).
- The scoring **structurally favours deep shared components**, and the
  wording guard can be bypassed. Chronic noise on a host reported by two
  sources earns "Leading candidate with strong rule support" against a real
  application fault (QA-D-13). A SAN warning merges an HR fault and a mobile
  banking fault into one situation (QA-D-14). 151 s of clock skew on one tool
  changes the leading candidate and the first suggested contact (QA-D-15).
- **Tier C dominates.** On the demonstration, review tiers save 1 action out
  of 24 (QA-D-16). A dangerous case can still reach tier A (QA-D-01,
  QA-D-17).
- **Segregation.** The core design partitions correctly. QA checked this: adding an IQ copy of every JO alert
  leaves the JO output identical. Two leaks remain. The default `as_of` is
  global across countries, so one IQ alert at 11:00 turns 1 JO M3 item into
  12 (QA-D-10). And the API, the exported preview and the report totals carry
  every country (QA-D-19).
- **Scope.** Two sponsor-approved items, the append-only decision history and
  risk-based review enforcement, are deferred to Sprint 2. In Sprint 1 the
  brought-forward correlation work runs first. Suggested contacts are shown
  while D17 is still open (QA-D-21). Several criteria assigned to Sprint 1
  cannot PASS as written (QA-D-20, routed to requirements-analyst).
- **Invariants.** The design keeps them on paper. QA expects **none of the
  existing 135 tests to break**, because no fixture, default title or
  generator template contains a BASE recovery phrase (QA-D-34).

**Counts: 34 findings: 2 blocker, 19 major, 13 minor.**

## 2. Findings

Severity: **blocker** = must change before implementation starts; **major**
= must be resolved or explicitly accepted by a named decision before Sprint 1
QA sign-off; **minor** = fix or document.

CE-n refers to counter-examples run in
`/tmp/claude-0/s/147304120023/scratchpad/qa-w4/counter.py` (output in
`out_counter.txt`). All times are 2026-01-15 UTC. `jo-hr-db01` is the
documented TIER3 HR database with no dictionary (BASE vocabulary), so on it
confirmation is not required by default.

| ID | Area | Finding | Evidence / counter-example | Severity | Suggested fix |
|---|---|---|---|---|---|
| QA-D-01 | Classification, tiers | A token recovery phrase gives RECOVERY regardless of negation or severity. A problem can be silently excluded from severity, duplicates and corroboration. The tier C rule only looks at CRITICAL **problem** alerts. | CE-1a: `Database NOT restored after failover`, CRITICAL, alone → `probs=[] recs=['N-1'] max=CRITICAL rule=('NO ACTION', 4)`. CE-1b: `Replication lag high` WARNING 10:00 + `Replication lag not back to normal` CRITICAL 10:02 on jo-hr-db01 → `tier=('A', ...)`, `state=RECOVERY_VALIDATED ... validated_at=10:17:00`. Classifier output: `'Response time not back to normal' -> recovery basis=recovery_phrase`. | blocker | (a) Negation tokens (`not`, `no`, `never`, `unable`, `failed to`) next to a recovery phrase → UNCLASSIFIED. (b) A phrase-derived (not source-state) RECOVERY with severity above a configurable ceiling (default INFO) → UNCLASSIFIED and flagged. (c) Tier C: "any CRITICAL alert, problem or recovery". (d) A recovery-only group with severity ≥ MAJOR is never NO ACTION silently: flag it and put it in tier C. |
| QA-D-02 | Recovery validation (R1.11) | The liveness window `[max(recovery_at, quiet_end − 2×interval), as_of]` accepts a report made shortly after the quiet period ends, however long ago that was. It never asks whether the source is alive **at `as_of`**. Validation and M3 then contradict each other. | CE-4: db-monitor and apm-agent report MAJOR at 10:00; db-monitor recovery at 10:05; heartbeats only at 10:12 (apm) and 10:15 (db). `as_of` 13:00 → `state=RECOVERY_VALIDATED validated_at=10:20:00`. Both sources have been silent for over 2 h 40 min, which is exactly the M3 condition. | blocker | Require both checks: (i) a report in `[quiet_end − k×interval, quiet_end + k×interval]`, and (ii) a report in `[as_of − k×interval, as_of]`. Otherwise show "validated at T, source silent since S; validation stale" and do not show RECOVERY_VALIDATED as current. Add QA-LIV-03. |
| QA-D-03 | Recovery validation | When `quiet_period ≤ factor × expected_interval`, the window starts at `recovery_at`. The recovery alert itself then counts as the source's liveness, so there is no evidence after the recovery at all. This already happens in the demonstration: db-monitor's earliest qualifying report for db01 is MB-023 at 09:21, not a heartbeat. | CE-3: quiet period set to 10 min (allowed, "configurable"), single source db-monitor, recovery 10:05, no heartbeats, `as_of` 12:00 → `RECOVERY_VALIDATED validated_at=10:15:00`. | major | Count only reports strictly **after** `recovery_at` (heartbeats, or non-recovery alerts) as liveness. Validate that `quiet_period > factor × interval` at load, or define the window from `quiet_end` only. |
| QA-D-04 | Recovery validation, heartbeat model | `Heartbeat.healthy = False`, an explicit unhealthy check, is treated as plain liveness. It never blocks validation and raises no conflict signal. | CE-5: apm-agent problem 10:00, db-monitor recovery 10:05, apm-agent heartbeats `healthy=False` at 10:15 and 10:20 → `RECOVERY_VALIDATED validated_at=10:20:00`. | major | `healthy=False` in `[recovery_at, as_of]` blocks validation ("unhealthy check from apm-agent at 10:15"), adds conflict signal 4, and goes back to ONGOING if the design wants it to count as recurrence. |
| QA-D-05 | Recovery validation | Liveness proves that a tool polls, not that its alert cleared. A source that reported the problem and never sent a recovery can still be "satisfied" by heartbeats. Many tools keep an alert open without re-notifying. Conflict signal 4 does not cover this unless "still reports" is read as "has not cleared" (QA-D-24). | CE-5 with `healthy=None` behaves the same way: apm-agent (the only problem reporter) never clears, a recovery from db-monitor plus apm heartbeats → VALIDATED when confirmation is not required. In the demonstration, apm-agent reported on db01 and pay-svc and never sent a recovery for either. | major | For each source that reported the problem, require a recovery, a `healthy=True` heartbeat, or a documented "stateless source" flag in the dictionary. Otherwise add a blocker "apm-agent has not cleared its alert". |
| QA-D-06 | Recovery pairing | State-stripped tokens can be empty for short titles. `jaccard` of empty sets is 0, so the recovery never pairs and the problem shows "no recovery" (M5) forever. | CE-2: `Node down` MAJOR 10:00 and `Node recovered` INFO 10:04 on the same key → 2 groups, `probs=[] recs=['D-2']` and `EP ... state=DETECTED`. Classifier: `'Service down' -> pairing_tokens=[]`, `'Node recovered' -> pairing_tokens=[]`. | major | When both state-stripped token sets are empty, treat them as the same condition on the same key, or fall back to the EXACT-style normalised wording with state words removed. Add QA-REC-17. |
| QA-D-07 | Recovery placement, clock skew | Placement requires `P.problem_first_seen ≤ R.timestamp` and processes in `(timestamp, alert_id)` order. A recovery from a tool whose clock is a few seconds behind, or one at the same second with a lower ID, becomes recovery-only. There is no tolerance, unlike F3's 60 s. | CE-6: problem K-2 at 10:00:20 (db-monitor), recovery K-1 at 10:00:00 (apm-agent) → recovery-only group + episode `DETECTED`. | major | Either a second placement pass with `lead_tolerance` (attach R to a P that starts within the tolerance after R, then replay the lifecycle), or define and document that this is accepted, with an observation "recovery before any problem on this key". |
| QA-D-08 | Lifecycle, flapping (R1.8, D6) | "3 problem-recovery cycles" is not defined against `flap_count`, which counts recurrences: 3 cycles give `flap_count = 2`. `episode.last_event_at` is undefined: does it include recoveries? Flapping with a period above 30 min never chains into one episode. An episode can be flapping and RECOVERY_VALIDATED at the same time. | CE-10: three P/R cycles at 10:00, 10:15 and 10:30 → `flap=2 ... state=RECOVERY_VALIDATED`. Flapping only under the reading "cycles = flap_count + 1". A builder using `flap_count ≥ 3` reports not flapping, and QA-REC-07 fails. | major | Define `cycles = flap_count + 1` (or change the threshold to 2). Define `last_event_at` as the last alert of any type. Count flapping over `flap_window` across episodes of the same key and condition. A flapping episode is never shown as validated without "flapping" next to it. |
| QA-D-09 | Policy resolution (R1.12) | The per-field order (condition → dictionary → application → global) conflicts with "strictest wins across applications". For shared san02, DICT-JO-MB's default 15 min wins at the dictionary level, so a stricter HR application policy (for example 30 min) is never reached. Two builders will differ: strictest per level, or strictest over the final values. | Reading of application-dictionary-schema.md section 7. No HR policy exists in the synthetic catalogue, so the demonstration does not exercise it. | major | State that strictest is taken over the resolved value of **each application** (each app's own condition → dictionary → app chain), then the strictest across apps. Add QA-POL-02. |
| QA-D-10 | Segregation E0, determinism | `as_of` defaults to the latest timestamp among **all** alerts and heartbeats, across countries. One country's data then changes another country's lifecycle and missing information. The ValueError rule ("earlier than any alert") is also global. | `missing_info_asof.py`: base scenario plus one IQ alert at 11:00 with default `as_of` → JO goes from 1 M3 item (apm-agent on pay-svc) to 12 JO M3 items (`grep -c M3` = 12; 11 distinct source/resource pairs, gw-monitor on gw01 appears in two situations): `M3 storage-mon silent on jo-dc1-san02`, `M3 os-agent silent on jo-mb-dbhost01`, … | major | Default `as_of` per country partition (and print it per country), or require an explicit `as_of` in `analyse`. Add QA-AOF-02. |
| QA-D-11 | Spec oracle (6.3 point 8) | The expected missing information lists only part of what the stated generators produce. The builder cannot both follow section 5 of correlation-strategy and match 6.3. | `missing_info.py` (all situations): S1 also gets `M8 jo-dc1-san02 maps to APP-JO-HR with no dictionary`. Batch also gets `M1 jo-mb-lb09`, `M2 jo-batch-srv07 depends on jo-dc1-sw05 (no monitoring data)`, `M5`, `M8 APP-JO-BATCH`. lb09 gets `M3 lb-monitor silent`, `M5`, `M7`. IQ gets `M3 storage-mon silent on iq-dc1-san02`, `M5`, `M7`. Certificate gets `M1 jo-mb-lb09`, `M4 APP-JO-MB`, `M5 cert_expiry`. | major | Publish the complete expected M-list per situation (section 3 below), or narrow the generators (for example M1 only for situations with mapped eligible groups, M5 not for INFO groups). |
| QA-D-12 | Tier A (D3) | "One canonical condition" is undefined when no condition matched (`condition_id` None, class `unknown`). The expected "Batch tier A" holds only if None counts as one condition. Under a strict reading it is tier B. | Batch group MB-004 and MB-007, APP-JO-BATCH, no dictionary → `cond=None/unknown`. QA's run gives A only under the lenient reading. | major | Decide explicitly. QA recommends that tier A requires a matched dictionary condition, because M7 on the group means the meaning is unknown. That makes batch tier B and changes the expected result. |
| QA-D-13 | Ranking | Nothing measures how chronic or noisy a component is. A host that always shows iowait, reported by 2 sources, outranks a real application fault with "strong rule support", because no conflicting evidence fires. | CE-7: dbhost01 MAJOR iowait from os-agent 10:00 and infra-monitor 10:00:20; pay-svc MAJOR 5xx from service-mesh 10:03 and apm-agent 10:03:30 → `jo-mb-dbhost01 F=(3, 1, 2, 1, 1, 1) score=9 role=leading`, `jo-mb-pay-svc ... score=1`, `margin=8 wording=strong conflicting_vs_leader=[]`. | major | Until feedback exists, never use "strong" when the leading candidate's F2 ≤ 1, or when the condition is not specific to this situation. Add a conflicting item "this condition was active on c before the situation" when c's episode started more than W before the others. Track this under D18. |
| QA-D-14 | Correlation, shared infrastructure | Union-find through a shared provider merges independent faults of different applications. The deepest shared component leads by construction. The design accepts this in section 9, but the demonstration rewards it, because its expected answer is exactly the shared SAN. | CE-8: HR `Replication lag high` MAJOR 10:00, san02 `Controller cache battery low` WARNING 10:01, MB db01 pool exhausted CRITICAL 10:02 → one situation of 3 groups, `jo-dc1-san02 F=(3, 2, 2, 0, 0, 0) score=7 role=leading`, HR db and MB db both `probable_symptom`. | major | For links through a component with more than N dependant applications (`shared` flag or computed fan-out), require that both linked groups share an application, or show "linked only through shared infrastructure X". Add a held-out variant where the SAN is noise (QA-RNK-05). |
| QA-D-15 | Ranking, clock skew | F3 is worth 2 points, and the margin in the demonstration is 1. Skew between tools above `lead_tolerance` flips the leading candidate and the first suggested contact. Section 9 says "low weight", but 2 points decides this scenario. | CE-9 (shift only storage-mon): `+150s: jo-dc1-san02 7 … wording=moderate`. `+151s: jo-mb-dbhost01 6 / jo-mb-db01 6 / jo-dc1-san02 5 … wording=tie`. | major | Print a sensitivity line: "without F3 the leading candidate would be X". Use ingest time in addition to source time when both exist. Add QA-RNK-06 at the boundary. |
| QA-D-16 | Review tiers, value | Tier C is reached by static or near-universal conditions. Conflict signal 5 fires on every shared component with mixed-tier applications, at any severity. Signal 3 fires on almost every multi-group situation, and D4 treats UNKNOWN as TIER1. On the demonstration, tiers save 1 action out of 24. | QA count from the base run: S1 tier C (19 alerts), IQ tier C (1), batch tier A (2 alerts → 1 action), certificate B (1), lb09 B (1) → **23 actions instead of 24** (synthetic test result). | major | Apply signal 5 only when the component's group itself is ≥ MAJOR, or when the higher-criticality application is the one affected. Apply signal 3 only when the related groups' recommendations differ **and** the lower one is the lead group's. Recompute analyst-flow section 6. |
| QA-D-17 | Tier A safety | Tier A criticality uses only the component's own `application_ids`. If shared infrastructure's list is incomplete (maintained by hand, section 8 of the dependency model), a WARNING on a provider of TIER1 consumers can be tier A. Tier A also ignores missing information: batch is tier A while its only provider, sw05, has no monitoring data (M2). This contradicts "Applications possibly affected = … plus applications of transitive dependants". | Base run: batch `tier=('A', ...)` with `M2 jo-batch-srv07 depends on jo-dc1-sw05 (no monitoring data)`. Design reading for the criticality case. | major | Tier A criticality = max over the component's applications **and** its transitive dependants' applications. Any M1, M2 or M3 on the group's situation blocks tier A. |
| QA-D-18 | Labels (R3.6) | Label definitions contradict each other. architecture.md says INFERRED = "depends on catalogue or dictionary data". Yet a catalogue link is DERIVED, a dictionary phrase classification is DERIVED, a dictionary token condition is DERIVED, and the recovery-order and propagation-order notes (which need the catalogue) are DERIVED. QA-FAC-01 cannot be judged. | correlation-strategy section 2.2 ("A link is DERIVED (computed from catalogue edges …)"); dictionary schema section 6 step 2; intelligence-data-flow step 4. | major | Choose one rule. QA proposes: anything that uses a dictionary or catalogue entry is INFERRED and cites its version. Arithmetic on observed fields is DERIVED. Publish a label table per statement type. |
| QA-D-19 | Segregation E2, E3, E5 (design) | (a) `/api/state` and the exported preview (`index.html` boot JSON) carry every country's groups and, for `mobile`, every country's intelligence. Sprint 2 adds only an **optional** `?country=` filter, which contradicts E2 ("queries without a scope are rejected"). (b) `IntelligenceReport.totals` and the briefing header add up all countries. That conflicts with QA-CTY-05 (a JO report contains no IQ counts). (c) `vocabulary_for` is "cached". A module-level cache keyed by resource ID only would leak a JO vocabulary to an IQ alert with the same resource ID. | sprint-plan 5.1 (web, totals), enterprise doc E2 row, `server.py export_preview` embeds `store.to_state()`. | major | Per-country totals with no cross-country sum, or a sum labelled as multi-country and admin-only. Mandatory country scope once Sprint 2 adds the filter; a preview export takes `--country`. Cache key `(country, resource_id)`, plus QA-CTY-10. |
| QA-D-20 | Criteria testability, routed to requirements-analyst | Some criteria are assigned to Sprint 1 but cannot PASS as written. **R1.6** says every transition is a ledger entry, but there is no ledger in Sprint 1. **R3.1** says incidents show a tier, but the workflow is unchanged. **R3.4** says tier C *requires* individual review, but enforcement is in Sprint 2. **R4.2** needs a "blind-spot report", which is B-14, Sprint 4+. **R4.6** says "seven questions", but architecture section 8 lists ten, including K1 steps from Sprint 3. **R8.6** has no defined grep. The definition of done needs every criterion PASS. | sprint-plan 5.3 against requirements.md. | major | Split each into "computed and shown (Sprint 1)" and "enforced or persisted (Sprint 2+)". Define the R8.6 check: no scenario resource ID, score literal or role literal next to a resource ID in any `src/` module except `mobile_scenario.py` inputs. |
| QA-D-21 | Scope | **Approved but deferred:** the append-only decision history (approved; B-01 in Sprint 2, so G2, the overwritten justification, persists through Sprint 1); risk-based review enforcement (Sprint 2); baseline measurement (Sprint 3); feedback with owner validation and independent approval (Sprint 3). **Included before a decision:** suggested contacts routed to the owner of the leading candidate (D17 open); scoring weights (D18 open); exclusion of INFO groups (D19 open); confirmation default (D2 open); D3 tier A list ("still need to confirm"). B-19 (demonstration and web panel) is listed as a sixth "brought forward" item, but the README says five. | backlog.md, sprint-plan section 3, open-decisions.md. | major | Ask the sponsor to confirm that brought-forward correlation can run before the approved ledger. Otherwise move B-01 into Sprint 1 (it is independent of the critical path, as the plan itself says). Label contacts, weights and tier A rules "pending D17/D18/D3" in the output. |
| QA-D-22 | Spec oracle | Smaller differences between the expected text and the stated rules. (a) C4 against san02 should name **db01** (it explains pay-svc, auth-svc and gw01) as well as sw03. (b) The "propagation order" supporting note holds for san02 and for db01, but is not listed. (c) "db-monitor alive from 09:25" should be **09:21**, because MB-023 is an alert from db-monitor inside the window (see QA-D-03). validated_at 09:32 is unchanged. | Base run: `conflicting_vs_leader=['C1', 'C2 single source storage-mon', "C4 jo-mb-db01 also explains ['jo-mb-auth-svc', 'jo-mb-gw01', 'jo-mb-pay-svc']", "C4 jo-dc1-sw03 also explains ['jo-mb-gw01']", 'C7']`. | minor | Correct sections 6.3 and 8. |
| QA-D-23 | Ranking (F4) | "c's conditions" is ambiguous: the groups in this situation, or all groups on the component? gw01 also has an INFO cert_expiry group (hint `cause`) in another situation. Counting it gives gw01 F4 = +1 and score 1, not −1. The order is unchanged by tie-break, but the R8.3 table differs. | gw01 groups `grp-6b72ad7214e8f2a3` (http_5xx) and `grp-707ccd3de48bb690` (cert_expiry). | minor | "Conditions of c's groups **in this situation**." |
| QA-D-24 | Conflict signal 4 | "while another source still reports the problem" can mean "sent a problem after the recovery" or "has not cleared". Under the second reading, signal 4 fires for db01 and pay-svc (apm-agent never cleared), and S1's tier reasons change. | S1 expected reasons list signals 3 and 5 only. | minor | Define it as "has an open problem (no recovery and no healthy check) after `recovery_at`". This also closes part of QA-D-05. |
| QA-D-25 | Confirmation policy | The confirmation default (CRITICAL or TIER1) treats UNKNOWN criticality as not TIER1, while D4 treats UNKNOWN as TIER1 for tiers. The IQ episode (MAJOR, UNKNOWN) and lb09 need no confirmation. | Base run: `EP iq-dc1-san02 ... conf=False`, `EP jo-mb-lb09 ... conf=False`. | minor | Apply D4 consistently: UNKNOWN criticality requires confirmation. |
| QA-D-26 | `as_of` (R1.15) | "An `as_of` earlier than any alert raises ValueError, so no evidence is ignored" (earlier than the latest alert?) conflicts with "uses only data at or before `as_of`" (earlier than the first alert?). Heartbeats after `as_of` are ignored, but alerts after `as_of` raise an error. | sprint-plan 5.1 lifecycle rules; R1.15. | minor | Choose one. QA suggests: reject `as_of` earlier than the latest alert in that country, and ignore later heartbeats, with a note in the report. |
| QA-D-27 | Identity stability | Situation ID is a hash of member group IDs, and group IDs already change when an alert joins. Any new alert in a linked group changes the situation ID, which is a problem for Sprint 2 ledger references. One component (gw01) appears in two situations (the INFO certificate notice is separate), so its owner can be suggested twice. | Design reading; base run shows gw01 in S1 and in the certificate situation. | minor | Before Sprint 2, add a stable situation key (for example the earliest group's anchor alert ID plus country) and record the merge history. |
| QA-D-28 | Recovery pairing | (a) Canonical matching is resource-level. "Connection pool B normal" pairs with "connection pool A exhausted" on the same DB, and broad conditions (such as `["latency"]`) pair anything. (b) `same_condition`: when both conditions are set but differ, does it fall back to Jaccard? The docstring "else Jaccard" can be read either way. | sprint-plan 5.1 classify signature. | minor | When both have a condition and they differ, return False and never fall back. Add a dictionary lint for single-token match patterns. |
| QA-D-29 | Confirmation | Confirmation does not depend on the condition. Any `healthy=True` heartbeat from another source, such as a ping check, confirms a pool-exhaustion recovery. | Design reading (Heartbeat has no condition or scope field). | minor | Optional `condition_id` or `check` on Heartbeat. Without it, label the confirmation "generic health check". |
| QA-D-30 | Correlation, unmapped | The most plausible local cause for pay-svc's 5xx in the demonstration, `jo-mb-lb09 Pool member down` at 09:04:00 (the same second as MB-011), is never ranked. It appears only as M1. The leading candidate's conflicting evidence does not mention it. | Base run: lb09 is its own situation; S1 M1 only. | minor | Add a conflicting item "a concurrent unmapped alert could also explain X" on the leading candidate when M1 fires. |
| QA-D-31 | Variant V5 | Underspecified: alert IDs (duplicates if reused), whether it replaces or is added to the JO data, and expected counts. Under BASE vocabulary, the IQ copy of MB-023 does not pair (Jaccard 0.5) and becomes a recovery-only group. | `out_v5.txt`: `alerts=23 groups=11 problem=20 recovery=3`, IQ `jo-mb-db01 ... probs=[] recs=['IQMB-023'] rule=('NO ACTION', 4)`. | minor | Use the definition in section 4 (QA-CTY-07). |
| QA-D-32 | Not hardcoding the root cause | No answer is hardcoded in `src/`, but the reference data (hints, edges, `storage_latency` as symptom, `connectivity` as neutral) was written together with the expected answer. V1–V3 show the mechanism works. They do not show that the reference data was not tuned. | Design reading; D23 open. | minor | Freeze the reference data and its hash before the builder starts. QA keeps held-out variants (V6–V9 in section 4) that the builder does not see in advance. |
| QA-D-33 | Cycles | A mixed-type cycle (`calls` plus `stores_in`) inflates F2 and triggers C6 by itself. With db01 → pay-svc `calls` added, pay-svc F2 becomes 3 (it "explains" db01, auth-svc and gw01), and C6 fires on pay-svc because db01, a member of the same cycle, recovered first. | `extra.py` V9: `jo-mb-pay-svc F=(0, 3, 0, -1, 1, 0) score=3`, `C6_on=['jo-mb-dbhost01', 'jo-mb-pay-svc']`. | minor | Exclude members of the same strongly connected component from each other's `explained` set and from C6, as is already done for F1. |
| QA-D-34 | Invariants, regression | The invariants are kept by design. Residual risks: (a) R1.14 says "without recovery alerts, group IDs equal PR #1's". That is false once reference data is supplied (DICT noise words change grouping). R7.7 has the right condition. (b) The recovery-only ID `_group_id(key, ["recovery", *ids])` passes through `sorted()`, so "recovery" is not a prefix, and an alert whose ID is literally `recovery` could collide. (c) The web layer only says "make_store passes the reference". Heartbeats and `as_of` for `analyse` have no defined path into `make_store` or `load_alerts`. | `grouping._group_id` sorts its IDs; `server.load_alerts` returns `list[Alert]` only. | minor | Correct the R1.14 wording. Use a distinct hash domain such as `"recovery-only\x1f"` before the IDs. Specify the web dataset loader for alerts, heartbeats, reference and `as_of`. |

### Existing tests likely to break (point 5)

QA expects **0 of 135** to break if the builder follows section 5.1. The
basis for that:
- No test title, default `make_alert` title (`Database connection pool
  exhausted`), shift or demo title, or synthetic generator template contains
  a BASE recovery phrase or prefix (searched `src/cmon/*.py`, `tests/*.py`).
  Classification therefore leaves every existing input PROBLEM.
- BASE vocabulary equals today's `SYNONYMS` and `NOISE_WORDS`, so tokens and
  group IDs are unchanged. The demonstration IDs `grp-9f42c5782c3cc2d0`,
  `grp-0cc4895e9eca0880` and `grp-4bbe7337f2841973` must stay.

The tests at risk if the builder deviates:
- `tests/test_grouping.py` lines 174–178 (exact `to_dict` keys and values).
- `tests/test_briefing.py` line 219 (counts `Count:` and other labels per
  group; a new `Count:` line format must only appear when there are
  recoveries).
- `tests/test_briefing.py` line 247 and `tests/test_grouping.py` line 146
  (byte equality of `to_dict`).
- `tests/test_web.py::test_export_preview_embeds_state_safely` (`total_alerts
  == 16`).
- `tests/test_demo.py` (demo text).
- The `GroupingConfig` validation tests at `tests/test_grouping.py` lines
  109–118 (they must also reject a non-positive `recovery_link_horizon` if
  that is added).

## 3. Recomputation (sprint-plan section 6.3 and correlation-strategy section 8)

QA computed these values with `run_demo.py base|V1|V2|V3|V5`, `missing_info.py`
and `extra.py`. "Match" means the spec value equals QA's value under the
stated rules.

| # | Item | Spec expected | QA computed | Result |
|---|---|---|---|---|
| 1 | Groups | 24 → 11 groups, 21 problem, 3 recovery, 10 duplicates. MB-005, MB-008 and MB-010 in one group from 2 sources | `alerts=24 groups=11 problem=21 recovery=3 duplicates=10`; `jo-mb-db01 grp-3497df2e59316960 probs=['MB-005', 'MB-008', 'MB-010'] recs=['MB-023']`, sources db-monitor and apm-agent | match |
| 2 | Situations | 5. S1 has 7 groups. Batch, certificate, lb09 and IQ are separate | 5. S1 has the 7 listed components. Batch has no path (batch → sw05 only). The certificate group is INFO (D19). lb09 is unmapped. IQ has no catalogue | match |
| 3 | Mapping | APP-JO-MB TIER1 customer-facing, BS-JO-MOBILE; san02 also maps to APP-JO-HR TIER3 (signal 5) | Same; `signal5` among the S1 tier reasons | match |
| 4 | Ranking | san02 7 (3, 3, 2, −1, 0, 0); db01 6 (0, 3, 0, 1, 1, 1); dbhost01 4 (0, 3, 0, 1, 0, 0); sw03 4 (3, 1, 0, 0, 0, 0); pay-svc 1; auth-svc 0; gw01 −1; dbhost01 before sw03 by explained count (4 against 1); moderate | Identical feature vectors, scores, order and roles. `margin=1 wording=moderate` | match |
| 5a | Conflicting vs san02 | C1, C2, C4 (sw03 explains gw01), C7 | C1, C2, **C4 db01 (auth-svc, gw01, pay-svc)**, C4 sw03 (gw01), C7 | **discrepancy** (QA-D-22a) |
| 5b | Supporting for san02 | F1, F2, F3, recovery-order note | F1, F2, F3, recovery-order note (if read as "of those that recovered"), **plus the propagation-order note** (dbhost01 09:01:30 < db01 09:03 < pay-svc 09:04, auth-svc 09:04:30 < gw01 09:05) | **discrepancy** (QA-D-22b); recovery-order note ambiguous |
| 5c | C6 | dbhost01 | `C6_on=['jo-mb-dbhost01']` | match |
| 6 | Recommendations | S1 CALL (Rule 1 db01 MB-005; Rule 2 pay-svc). Batch MONITOR, certificate NO ACTION, lb09 MONITOR, IQ MONITOR. 2 CALL groups, 1 CALL situation | Same: db01 `('CALL', 1)`, pay-svc `('CALL', 2)` (service-mesh and apm-agent at MAJOR); all others as listed | match |
| 7 | Contacts | oncall-jo-storage, then oncall-jo-dba, then oncall-jo-network | Leading san02 → oncall-jo-storage; alternatives in rank order db01 → oncall-jo-dba, sw03 → oncall-jo-network | match (component-level owner; "owner_team of the candidate" could also be read as the application's owner, a minor ambiguity) |
| 8 | Missing information | S1: M1 lb09, M2 cache01, M3 apm-agent on pay-svc, M4, M5 for dbhost01, auth-svc, gw01, sw03, M6 for san02 and pay-svc. Batch: M7 | S1: all of those **plus M8 (san02 → APP-JO-HR, no dictionary)**. Batch: M7 **plus M1 lb09, M2 sw05, M5, M8**. lb09: **M3 lb-monitor, M5, M7**. IQ: **M3 storage-mon, M5, M7**. Certificate: **M1 lb09, M4, M5** | **discrepancy**, 14 extra items (QA-D-11) |
| 9a | MB-022 | → san02 group, RECOVERY_DETECTED, OBSERVED (state OK), blocked: confirmation (TIER1) | `state=RECOVERY_DETECTED ... blockers=['confirmation needed']`, basis source_state | match |
| 9b | MB-023 | → db01 via db_conn_pool_exhausted, VALIDATED 09:32, quiet end 09:31, db-monitor alive from 09:25, apm healthy 09:32 | VALIDATED, `validated_at=09:32:00`, policy `0:10:00,0:05:00,conf=True`. db-monitor's earliest qualifying report is **09:21 (MB-023 itself)** | validated_at matches; **"alive from 09:25" wrong** (QA-D-22c, QA-D-03) |
| 9c | MB-024 | → pay-svc, RECOVERY_DETECTED, blocked: apm-agent silent, no confirmation | `blockers=['apm-agent last reported on jo-mb-pay-svc at 09:10:00', 'confirmation needed']` | match |
| 9d | Token fallback | MB-023 vs MB-005 state-stripped Jaccard 0.5 | {connection, pool, usage} against {database, connection, pool} = 2/4 = 0.5 | match |
| T | Tiers | S1 C (CRITICAL MB-005; CALL; TIER1 at MAJOR+; signals 3 and 5). Batch A. Certificate B. lb09 B. IQ C | S1 C with the same reasons. Batch A **only if a missing condition counts as "one condition"**. Certificate B, lb09 B, IQ C | match, with an interpretation dependency (QA-D-12) |
| V1 | Remove san02 alerts | dbhost01 leads, score 9 (3, 3, 2, 1) | `jo-mb-dbhost01 F=(3, 3, 2, 1, 0, 0) score=9 role=leading`. db01 6 is now **probable_symptom** (6 < 9 − 2); sw03 4 alternative; margin 3, but the wording stays **moderate** (C2, C4, C6, C7) | match (roles and wording not stated in the spec) |
| V2 | san02 at 09:08 and 09:10 | Tie at 6, dbhost01 then db01, "No single leading candidate", C3 on san02 | dbhost01 (0, 3, 2, 1, 0, 0) 6; db01 6; san02 (3, 3, 0, −1, 0, 0) 5 alternative; sw03 4 alternative; `wording=tie`; san02 started 6.5 min after its dependant dbhost01 → C3 | match |
| V3 | Remove gw01 → sw03 | sw03 a separate situation | S1 has 6 groups; sw03 is a single situation, tier B; san02 7, db01 6 | match |
| V4 | 20 shuffles | Byte-identical | Not runnable without an implementation. The rules are order-independent apart from QA-D-07 (same-second ordering by ID, deterministic but semantically arbitrary) | NOT TESTED (no implementation) |
| V5 | IQ copy, no IQ catalogue | All IQ groups unmapped, no links, no IQ data in JO | IQ: 11 groups (10 problem + **1 recovery-only for the copy of MB-023**), 11 single-group situations. JO block identical when added to the base (`v7.py`: `JO block identical with IQ copy added: True`) | match on segregation; counts not specified in the spec (QA-D-31) |

Where two builders would differ (ambiguity register): F4 scope (QA-D-23);
"one condition" for unknown conditions (QA-D-12); flap counting (QA-D-08);
conflict signal 4 (QA-D-24); policy strictest-wins (QA-D-09); `as_of`
default and rejection (QA-D-10, QA-D-26); `same_condition` fallthrough
(QA-D-28b); whether the recovery-order note needs every dependant to have
recovered (row 5b); whether M-items apply to unmapped, INFO and
single-group situations (QA-D-11); which labels apply (QA-D-18); owner at
component or application level (row 7).

## 4. Proposed v2 validation scenarios

These add to `qa-validation-scenarios.md` (QA will merge them there once the
Architect and BA have responded; this task allows one new file only). The
base data is sprint-plan section 6 with `as_of` 09:40:00 unless stated.
`hr-db01` = `jo-hr-db01` (TIER3, BASE vocabulary). Expected values marked
**(after fix)** describe behaviour after the linked finding is fixed. Under
the current design, QA expects them to FAIL.

### A. Recovery classification and placement (R1.1–R1.5, R1.10, R1.13, R1.14)

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-REC-11 | Base | MB-022 is in `grp-f672c1363587d3dc` with MB-001 and MB-003. MB-023 is in `grp-3497df2e59316960`. MB-024 is in `grp-b81178d6cc2e1679`. Each ID equals `_group_id(key, problem IDs)`. All 24 IDs appear exactly once | R1.10, R1.13, R1.14 |
| QA-REC-12 | hr-db01 database: `Replication lag back to normal` INFO 10:00 only | 1 recovery-only group, NO ACTION, reason "Rule 4 - no problem alerts in this group (recovery only).", observation "Recovery without a matching problem in this input", no episode, tier B | R1.13, R9.1 |
| QA-REC-13 | hr-db01: `Replication lag high` MAJOR 2026-01-15 08:00:00; recovery `Replication lag back to normal` at 2026-01-16 08:00:00, and in a second run at 08:00:01 | Attached at exactly 24 h (inclusive); recovery-only at 24 h + 1 s | R1.13 |
| QA-REC-14 | QA-REC-01 with and without its recovery | The problem group ID is identical in both runs | R1.14 |
| QA-REC-15 | jo-mb-db01: `DB conn pool full` CRITICAL 10:00 (db-monitor); `Connection pool usage normal` INFO 10:05 (db-monitor). Run with the reference data, then with `reference=None` | With reference: attached via db_conn_pool_exhausted (score 1.0). Without: recovery-only group (Jaccard 0.5 < 0.6) | R7.6, R1.13 (dictionary schema "required test") |
| QA-REC-16 | hr-db01: `Database NOT restored after failover` CRITICAL 10:00 | **(after fix, QA-D-01)** UNCLASSIFIED, treated as PROBLEM, CALL Rule 1, tier C. The current design gives a recovery-only group with NO ACTION | R1.3, R9.1 |
| QA-REC-17 | hr-db01: `Node down` MAJOR 10:00, `Node recovered` INFO 10:04 | **(after fix, QA-D-06)** 1 group, 1 problem and 1 recovery, episode RECOVERY_DETECTED. The current design gives 2 groups | R1.4, R1.13 |
| QA-REC-18 | hr-db01: problem K-2 10:00:20 (db-monitor), recovery K-1 10:00:00 (apm-agent) | Decision needed (QA-D-07). Under the current design: recovery-only group + M5 on the problem episode, with an observation that the recovery came before any problem | R1.13 |
| QA-REC-19 | hr-db01, db-monitor: P 10:00, R 10:05, P 10:15, R 10:20, P 10:30, R 10:35 (WARNING / INFO), heartbeats every 5 min to 10:55, `as_of` 10:55 | 3 groups, 1 episode, `flap_count` 2, **flapping** (3 cycles ≥ D6), tier C on all three groups, "flapping" shown next to any validated state | R1.8, R3.4 |

### B. Lifecycle, liveness and policy (R1.6–R1.8, R1.11, R1.12, R1.15)

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-LIV-01 | Base | pay-svc episode RECOVERY_DETECTED, blockers exactly "apm-agent last reported on jo-mb-pay-svc at 09:10" and confirmation needed. san02 blocked only by confirmation. db01 RECOVERY_VALIDATED, `validated_at` 09:32:00 | R1.7, R1.11 |
| QA-LIV-02 | Base + apm-agent heartbeat on jo-mb-pay-svc at 09:26:59, and in a second run at 09:27:00 | 09:26:59: apm-agent blocker still present (last report 09:26:59). 09:27:00: only "confirmation needed" remains (lower bound `quiet_end − 10 min` inclusive) | R1.11 |
| QA-LIV-03 | CE-4 (section 2) at `as_of` 13:00 | **(after fix, QA-D-02)** RECOVERY_DETECTED, or "validated at 10:20, stale", with blockers naming db-monitor (last 10:15) and apm-agent (last 10:12). The current design gives RECOVERY_VALIDATED | R1.11 |
| QA-LIV-04 | CE-3 (quiet 10, interval 5, db-monitor only, no heartbeats), `as_of` 12:00 | **(after fix, QA-D-03)** blocked: no report from db-monitor after the recovery | R1.11 |
| QA-LIV-05 | CE-5 (apm-agent `healthy=False` at 10:15 and 10:20) | **(after fix, QA-D-04)** not validated; blocker "unhealthy check from apm-agent at 10:15"; conflict signal 4 | R1.7, R3.4 |
| QA-LIV-06 | Base with `as_of` 09:30:59, then 09:31:59 (heartbeats after `as_of` removed) | 09:30:59: db01 blockers are quiet period (ends 09:31:00), apm-agent (last 09:03:30) and confirmation. 09:31:59: apm-agent and confirmation only | R1.7, R1.15 |
| QA-POL-01 | Base | db01 policy: quiet 10 and interval 5 from "condition db_conn_pool_exhausted in DICT-JO-MB v3"; confirmation true from global (TIER1/CRITICAL; dictionary null); liveness true from DICT-JO-MB default. san02: 15 and 5 from DICT-JO-MB default; confirmation global (TIER1) | R1.12 |
| QA-POL-02 | Catalogue variant: APP-JO-HR gets `recovery_policy.quiet_period_minutes = 30` | Decision needed (QA-D-09). QA expects quiet 30 for san02, provenance "application APP-JO-HR (strictest)" | R1.12 |
| QA-AOF-01 | Base: (a) `as_of` 08:59:59; (b) run twice with 09:40; (c) add apm-agent `healthy=True` on pay-svc at 09:41 | (a) ValueError. (b) Identical output. (c) Output identical to the base (heartbeat after `as_of` ignored) | R1.15 |
| QA-AOF-02 | Base + one IQ alert at 11:00, default `as_of` | **(after fix, QA-D-10)** JO episodes, blockers and M-items identical to the base at 09:40. The current design gives 12 JO M3 items | R10.1, R1.15 |

### C. Reference data (R7, R4.1, R4.2, R10.2)

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-REF-01 | Catalogue with an extra edge `jo-mb-db01 → iq-dc1-san02` | Load fails; the error names the file and `dependencies[10].to` | R7.1, R7.3 |
| QA-REF-02 | DICT-JO-MB with (a) `status` DRAFT; (b) `approved_by` "analyst  rana (synthetic) " | (a) Rejected unless `allow_draft=True`. (b) Rejected (same person as submitter under `same_person`) | R7.2 |
| QA-REF-03 | Catalogue JO containing `APP-IQ-X` | Rejected (CV1) | R7.3 |
| QA-REF-04 | Base report | The header lists `catalogue JO v3 (sha256:…)` and `DICT-JO-MB v3 (sha256:…)`. Each hash equals SHA-256 of the canonical JSON (sorted keys, `separators=(",", ":")`) | R7.4 |
| QA-REF-05 | Add DICT-JO-HR (approved, `synonyms: {"latencies": "delay"}`) to APP-JO-HR | Load fails, naming DICT-JO-HR and DICT-JO-MB (both apply to san02) | R7.5 |
| QA-REF-06 | (a) db01 alert `Pool alarm` with attribute `condition_code=DBPOOL-001`; (b) gw01 `Upstream 5xx errors high`; (c) batch `High CPU usage` | (a) db_conn_pool_exhausted, basis code, OBSERVED. (b) http_5xx via the `[xx, error]` pattern. (c) Class unknown, M7 | R7.6 |
| QA-REF-07 | Demonstration and shift datasets with `reference=None` | Group IDs, lead alerts and `to_dict` identical to PR #1 (for example `grp-9f42c5782c3cc2d0`, `grp-0cc4895e9eca0880`, `grp-4bbe7337f2841973`) | R7.7 |
| QA-REF-08 | Dictionary condition with `match_tokens [["db", "pool"]]` | Load fails: "token 'db' is a synonym of 'database'" | R7.1 (V4) |
| QA-REF-09 | (a) Edges `jo-mb-db01 hosted_on jo-mb-dbhost01` plus `jo-mb-dbhost01 hosted_on jo-mb-db01`; (b) V9: add `jo-mb-db01 calls jo-mb-pay-svc` | (a) Rejected. (b) Loads; cycle {db01, pay-svc} reported; M8 and C8 in S1; neither member gets F1 from the other | R8.8 |
| QA-REF-10 | IQ alert on `jo-mb-gw01` (same ID as a JO component) | Application and criticality UNKNOWN; BASE vocabulary; no JO statement or version cited | R4.1, R4.2, R10.2 |

### D. Correlation and ranking (R8)

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-COR-01 | Base | S1 = {san02, dbhost01, db01, sw03, pay-svc, auth-svc, gw01 5xx} groups; 4 other single-group situations; every group in exactly one situation | R8.1 |
| QA-COR-02 | dbhost01 `CPU iowait high` WARNING 09:00:00 + db01 pool exhausted MAJOR at 09:10:00, and in a second run at 09:10:01 | 09:10:00: one situation, dbhost01 (3, 1, 2, 1, 0, 0) 7 leading, db01 (0, 0, 0, 1, 0, 1) 2. 09:10:01: two situations | R8.1 (window inclusive) |
| QA-COR-03 | pay-svc + san02 only (3 hops); pay-svc + dbhost01 only (2 hops) | First pair not linked; second pair linked | R8.1 |
| QA-RNK-01 | Base | Table in section 3 row 4, exactly; heading "Probable root cause candidates (INFERRED, not a verified cause)"; "moderate" wording | R8.3, R8.4 |
| QA-RNK-02 | V1 | dbhost01 9 (3, 3, 2, 1, 0, 0) leading; db01 6 probable_symptom; sw03 4 alternative; pay-svc 1; auth-svc 0; gw01 −1; moderate | R8.3, R8.6 |
| QA-RNK-03 | V2 | dbhost01 6, db01 6, san02 5 (alternative, C3), sw03 4; "No single leading candidate: tie between jo-mb-dbhost01 and jo-mb-db01" | R8.3, R8.5 |
| QA-RNK-04 | V3 | S1 with 6 groups; sw03 a separate situation, tier B | R8.1 |
| QA-RNK-05 | **V6 (held out)**: base without MB-001, MB-002, MB-003, MB-004, MB-006, MB-007, MB-009, MB-012, MB-014, MB-017, MB-018, MB-020, MB-021, MB-022 (keeps the db01, pay-svc and gw01 5xx groups and MB-023, MB-024) | db01 (3, 2, 2, 1, 1, 1) 10 leading; pay-svc (0, 1, 2, −1, 1, 0) 3; gw01 −1; margin 7; "strong rule support" (no conflicting evidence) | R8.3, R8.6 |
| QA-RNK-06 | **V8 (held out)**: base with storage-mon alert times shifted +150 s, then +151 s | +150 s: san02 7 leads. +151 s: tie dbhost01 6 / db01 6, san02 5 | R8.3 (lead_tolerance inclusive) |
| QA-RNK-07 | **V9**: QA-REF-09(b) | pay-svc (0, 3, 0, −1, 1, 0) 3; C8 and M8 present; **(after fix, QA-D-33)** pay-svc F2 excludes db01 and C6 does not fire on pay-svc | R8.8 |
| QA-RNK-08 | CE-7 | **(after fix, QA-D-13)** not "strong"; the current design gives "strong" with margin 8 | R8.4 |
| QA-RNK-09 | Every rendered output of all scenarios | No "root cause is", "caused by", "confirmed cause" or "customer impact confirmed" | R8.4 |
| QA-RNK-10 | grep `src/` for `jo-dc1-san02`, `jo-mb-` and score or role literals outside `mobile_scenario.py` and `reference_data/` | No hit | R8.6 |

### E. Recommendation, explanation, missing information, customer impact (R9, R4.3, R4.4)

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-EXP-01 | Base | S1 CALL; explanation names Rule 1 (db01 group, MB-005, MB-010) and Rule 2 (pay-svc group, MB-011, MB-013, MB-015); contacts oncall-jo-storage, oncall-jo-dba, oncall-jo-network, labelled INFERRED, "suggested; CMON sends nothing" | R9.2, R9.3 |
| QA-EXP-02 | Base | Totals: alerts 24, problem 21, recovery 3, groups 11, duplicate problem alerts 10, situations 5, call groups 2, call situations 1, "synthetic test result"; environment `synthetic` | R9.6 |
| QA-MIS-01 | Base | Per situation, exactly the M-list in section 3 row 8 (QA column), or the narrowed list once QA-D-11 is decided | R9.4 |
| QA-FAC-06 | Base + attribute `business_txn_failure_rate=12` on (a) MB-013, (b) MB-024 (recovery), (c) MB-012 (unmapped lb09) | (a) Customer impact OBSERVED citing MB-013, field and value; S1 tier reason "customer-impact evidence present". (b) and (c): UNKNOWN | R9.5, R3.10, R4.3 |
| QA-FAC-07 | Base | Every statement has exactly one label per the label table agreed under QA-D-18 | R3.6 |

### F. Review tiers (R3.1, R3.4, R3.9, R3.10)

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-TIER-01 | Base | S1 C (CRITICAL MB-005; CALL; TIER1 at MAJOR+; signals 3 and 5); batch A or B per QA-D-12; certificate B; lb09 B; IQ C | R3.1, R3.4 |
| QA-TIER-02 | Base + MB-025 `Packet loss high` WARNING 09:02:30 on jo-dc1-sw05 (snmp-poller) | Batch situation now has 2 groups (sw05 7 leading, batch 3), MONITOR, tier B, never A | R3.9 |
| QA-TIER-03 | CE-1b | **(after fix, QA-D-01)** tier C; the current design gives tier A | R3.4 |
| QA-TIER-04 | hr-db01 `Replication lag high` MAJOR (db-monitor) + WARNING (apm-agent), same minute | MONITOR; conflict signal 1 (2 levels); tier C naming both alert IDs | R3.4 |
| QA-TIER-05 | Chain of linked groups spanning 61 min | DERIVED "long-running situation…", tier C | R3.10 |
| QA-TIER-06 | Base | Review actions 23 of 24 (synthetic test result), recomputed after QA-D-16 | analyst-flow section 6 |

### G. Country segregation (R10, ADR-013)

| ID | Input | Expected | Criteria |
|---|---|---|---|
| QA-CTY-07 | V5 defined as: the base plus an IQ copy of every JO alert, with IDs prefixed `IQ` | JO output byte-identical to the base. IQ: 11 groups (incl. recovery-only for IQMB-023), 11 single-group situations, no catalogue or dictionary citation | R10.1, R10.2, R8.1 |
| QA-CTY-08 | Base + IQ heartbeat apm-agent `healthy=True` on resource `jo-mb-pay-svc` at 09:35 | JO pay-svc episode unchanged (still blocked) | R1.11, R10.1 |
| QA-CTY-09 | Call `build_situations`, `build_episodes` and `group_tier` with JO and IQ groups mixed | ValueError at each stage | R10.1 |
| QA-CTY-10 | JO then IQ alert on `jo-mb-auth-svc` titled `Login response time high` | The IQ tokens keep `login` (BASE); the JO tokens drop it | R10.2 |
| QA-CTY-11 | V5 IQ db01 CALL situation | Contacts "no owner in catalogue"; no JO `oncall_ref` | R9.3, R10.2 |
| QA-CTY-12 | `/api/state?country=JO` and preview export (Sprint 2) | Only JO data; a request without a scope is rejected **(after fix, QA-D-19)** | R10.3 |

### H. Decision history and overrides (Sprint 2: R1.6, R2, R3.5, R10.4)

| ID | Steps | Expected | Criteria |
|---|---|---|---|
| QA-HIS-07 | Tier A group (WARNING, MONITOR); the analyst submits CALL with reason "R1" | Tier becomes C before submit; ledger keeps `system_recommended` (MONITOR), `tier_computed` (A then C) and `submitted` (CALL, R1) | R3.5, R2.4 |
| QA-HIS-08 | Base lifecycle replayed into the ledger | One `lifecycle_changed` entry per transition (for example db01: detected 09:03, ongoing 09:03:30, ongoing 09:04, recovery_detected 09:21, recovery_validated 09:32), each with cause and alert ID | R1.6 |
| QA-HIS-09 | Corrupt one byte of IQ entry 2 | IQ verification fails at seq 2; JO verification passes without reading IQ data | R2.5, R10.4 |
| QA-HIS-10 | A new MB alert changes the situation membership after the incident was opened | The incident still resolves (stable key, QA-D-27); the ledger records the old and new situation IDs | R2.6 |

## 5. Open questions

For **requirements-analyst** (unclear or untestable criteria):
1. R1.6, R3.1, R3.4, R4.2, R4.6 and R8.6 as assigned to Sprint 1 (QA-D-20):
   split them, or move them to Sprint 2?
2. Tier A when no dictionary condition matched (QA-D-12): A or B?
3. "3 cycles" in D6 and R1.8 (QA-D-08): is that `flap_count ≥ 2` or `≥ 3`?
4. Conflict signal 4 (QA-D-24): "sends a problem after" or "has not cleared"?
5. Should M-items be generated for unmapped, INFO and single-group
   situations (QA-D-11)?

For the **Architect** (design decisions):
6. Liveness at `as_of` (QA-D-02), post-recovery evidence only (QA-D-03),
   `healthy=False` (QA-D-04) and per-source clearing (QA-D-05).
7. Negation and severity guard on phrase-derived recovery (QA-D-01).
8. Per-country `as_of` (QA-D-10), and how strictest-wins and field order
   combine (QA-D-09).
9. Labels: one rule for catalogue- and dictionary-based statements (QA-D-18).
10. Shared-infrastructure linking and chronic-noise handling (QA-D-13,
    QA-D-14), and a timing-sensitivity line (QA-D-15).

For the **sponsor** (via the coordinator, because they change approved
scope or are open decisions):
11. Is it acceptable that the approved append-only decision history (B-01)
    and tier enforcement come after the brought-forward correlation work, so
    that G2 persists through Sprint 1 (QA-D-21)?
12. May suggested contacts (D17) and hand-set weights (D18) appear in the
    Sprint 1 demonstration before those decisions are made?

## 6. Files used

- QA scripts (throwaway, not part of the repository):
  `/tmp/claude-0/s/147304120023/scratchpad/qa-w4/spec_model.py`,
  `run_demo.py`, `missing_info.py`, `missing_info_asof.py`, `counter.py`,
  `heldout.py`, `v7.py`, `extra.py`, with outputs `out_*.txt` in the same
  directory.
- Reviewed: every document listed in the task, and `src/cmon/*.py`,
  `src/cmon/web/server.py` and `tests/*.py` at `423171c`.
