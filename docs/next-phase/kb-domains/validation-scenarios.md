# Knowledge Base domains: validation and accuracy test scenarios

Lara (QA). Assessment only; no code. Synthetic data only (countries XA/XB, `APP-XA-*`, `mb-*`).
Baseline evidence: branch head ada3c74; loader `src/cmon/reference.py`; data `src/cmon/reference_data/`.

Four domains: **D1 Alert Dictionary**, **D2 Application Dictionary**, **D3 Application Architecture**, **D4 Asset Inventory & EOL**.

What exists today:
- D2 and D3 are the catalogue (`applications`, `business_services`, `components`, `dependencies`). Its checks CV1–CV8 are in application-dependency-model.md.
- D1 is in part the dictionaries (`conditions`, phrases, synonyms). Its checks V1–V9 are in application-dictionary-schema.md §5.
- D1 has no causes, false positives or recommended actions.
- D4 does not exist anywhere in code.

Rows marked **existing** are re-run as regression tests. Rows marked **new** need the domain designs from Adam and Abd before they become testable. Expected messages follow the current loader format, `"<file>: <path>: <problem>"`.

This plan reuses three things rather than duplicating them:
- the W10c regression runner (one command per branch head);
- my oracle method (my hand-computed answers, with the developers never seeing them);
- the developer harness `tests/eval/harness.py`, kept only as a cross-check and never as the gate.

## (a) KB data validation: refused at load

Every case below must refuse the **whole country load**: no partial load, the file and path named, nothing written to any ledger. A refused load must never fall back silently to the previous version unless a "kept previous approved version" banner is shown (KB-L20).

| # | Input (synthetic) | Expected | Status |
|---|---|---|---|
| KB-L01 | Any domain file missing a required key (D1 condition without `condition_id`; D2 app without `criticality`; D3 edge without `type`; D4 asset without `asset_id`) | Refused, key path named | existing D1–D3 / new D4 |
| KB-L02 | D3 edge `to: "mb-db-99"` (unknown) | Refused, "unknown component" | existing CV2 |
| KB-L03 | D3 edge from an XA component to `xb-db-01`; D2 XA app listing an XB component; D4 XA asset hosting an XB component | Refused, cross-country reference named | existing CV1/CV2 / new for D4 |
| KB-L04 | **Dangling cross-domain links:** D1 cause naming an unknown `condition_id`; D2 `dictionary_id` with no approved D1 file; D4 asset `component_ids` naming an unknown component; a D3 component with `asset_id` unknown in D4 | Refused, both domains named | partly existing CV4 / new |
| KB-L05 | `approval.status` DRAFT / REJECTED / missing in any domain file | Refused: "only APPROVED files load" | existing V2/CV7 / new D4 |
| KB-L06 | `submitted_by` = `approved_by` after normalisation (including the W10b3-01 look-alike names) | Refused | existing V3/CV7 / new D4 |
| KB-L07 | D4 `eol_date: "2026-13-01"`, `"31/12/2026"`, `""`, `eol_date` earlier than `release_date`, or a lifecycle `status` outside the closed list | Refused, value and path named | new |
| KB-L08 | Duplicate IDs: two `asset_id`, two `condition_id` with different content, two `application_id` | Refused | existing CV3/V5 / new D4 |
| KB-L09 | Duplicate edge (`from`, `to`, `type`) or a self-loop | Refused | existing CV5 |
| KB-L10 | Cycle of `calls` edges | **Loads**; the cycle is reported in the load report and ranking treats it as one unit | existing CV6 |
| KB-L11 | Cycle made only of placement edges (`runs_on`, `hosted_in`), or D4 asset A hosted on B hosted on A | Refused, "impossible cycle" | existing CV6 / new D4 |
| KB-L12 | D2 `redundancy: active-active` with one member, or a redundancy group mixing countries | Refused | new |
| KB-L13 | D1 recommended action that would make CMON act ("restart", "page", "email" as a command) | Refused: CMON sends nothing; actions are text for the analyst | new |
| KB-L14 | D1 false-positive rule with no expiry or no approver | Refused | new |
| KB-L15 | Personal data in any owner or contact field (`@`, runs of 6+ digits) | Refused | existing CV8 / new D1, D4 |
| KB-L16 | D1 `possible_causes` naming a component (instance data in a type dictionary) | Refused | new |
| KB-L17 | Synonym conflict between two D1 files | Refused, both files named | existing |
| KB-L18 | Version not greater than the previous approved version | Refused by the change process (not by the core) | existing V9 |
| KB-L19 | Schema version unknown, or a file over the size limit | Refused | new |
| KB-L20 | Valid change loaded at runtime | New version hash in `reference_versions`; open records get one new `system_recommended` entry only where the result changed | existing A-2 / G-1 |

## (b) Engine-use scenarios: a KB fact changes, or must not change, the result

Each scenario has a base run, then one KB change, then a rerun. I record grouping, situation membership, leading candidate (rank 1–3), recommendation, tier, contact text and impact text. Expected deltas are hand-computed before the build. "No change" is checked **byte for byte** on the report dictionary (excluding `reference_versions`).

### D1 Alert Dictionary

| # | KB change | Must change | Must NOT change |
|---|---|---|---|
| E1-1 | Add a synonym so that "conn pool exhausted" maps to `db_conn_pool_exhausted` | Two alerts now group together, with one lead alert | Country; every alert ID in exactly one group |
| E1-2 | Add `possible_causes: [storage latency]` to `db_conn_pool_exhausted` | Explanation gains a line labelled DICTIONARY / "possible cause (reference)" | **Never labelled OBSERVED**; leading candidate, recommendation and tier unchanged |
| E1-3 | Add a false-positive rule for a WARNING condition during a declared window | The situation shows "known false-positive pattern (rule X, expires Y)" | Recommendation for **CRITICAL** is unchanged (CRITICAL is always reviewed individually); mandatory escalation is never suppressed |
| E1-4 | Add a recovery scenario ("pool recovers after failover") | K-check text cites the scenario as a reference | K0 still needs observed recovery evidence; Rule 1R outcome unchanged |
| E1-5 | Add recommended action text | Shown as "Suggested check (reference)" | No outbound call; the call button stays the only call path |
| E1-6 | Negative control: remove the condition entirely | Alert falls back to token matching (`tokens:` key) | No lost alert; count unchanged |

### D2 Application Dictionary

| # | KB change | Must change | Must NOT change |
|---|---|---|---|
| E2-1 | App criticality TIER3 → TIER1 | Effective criticality, tier and K1 outcome (as SD-3) | Groups; candidate order |
| E2-2 | Add `customer_impact_evidence_fields` | Impact becomes OBSERVED **only** when an alert carries the field above the threshold | Without the field on any alert: UNKNOWN (R5) |
| E2-3 | Change owner or on-call | Contact text and ownership status (SD-5 texts) | Recommendation; nothing is sent |
| E2-4 | Map a previously unmapped component to the app | Affected applications; unmapped rate falls | Other apps' situations |
| E2-5 | Negative control: rename the business function only | Display text only | Every engine field byte-identical |

### D3 Application Architecture

| # | KB change | Must change | Must NOT change |
|---|---|---|---|
| E3-1 | Add edge `mb-svc-payments → mb-db-01 (calls)` | Two situations merge into one; leading candidate becomes the upstream cause | Country separation |
| E3-2 | Remove the storage edge (as V-CAT) | Leading candidate changes; explanation says the path is missing | No invented path |
| E3-3 | Mark `mb-db-01` active-active with `mb-db-02`, and only one member alarms | Impact propagation text "redundant peer healthy" | Customer impact stays UNKNOWN; recommendation follows Rules 1–4 |
| E3-4 | Shared component (one switch for two apps) | Both apps listed as affected | Two apps in different countries never merge |
| E3-5 | Negative control: add an edge between two silent components | — | Report byte-identical |

### D4 Asset Inventory & EOL

| # | KB change | Must change | Must NOT change |
|---|---|---|---|
| E4-1 | Mark the DB host OS EOL (past date) | Context line "OS past end of support since <date> (reference)" | **Customer impact, recommendation, tier and leading candidate unchanged.** EOL alone never raises impact or severity |
| E4-2 | EOL date exactly on `as_of`, and one second either side | Boundary: "past" from `as_of` inclusive (to be confirmed by Abd) | Same as E4-1 |
| E4-3 | Two components share one asset (VM host) | Shared-infrastructure statement; candidate may gain the host | Only if the catalogue maps the host to a component |
| E4-4 | Asset version change only | Display text | Engine fields byte-identical |
| E4-5 | Stale inventory (asset `last_verified` older than the limit) | "Inventory not verified since <date>" (like SD-5 NOT VERIFIED) | No other effect |

### Cross-domain and security

| # | Scenario | Expected |
|---|---|---|
| E-X1 | Shuffle the order of entries in every KB file and the alert order | Identical groups, IDs, leaders and explanations (determinism) |
| E-X2 | XA KB change; XB alerts identical | XB report byte-identical |
| E-X3 | Markup or script in any KB text (cause, owner, action) | Rendered as text in the UI and export (XSS check reused from W10d) |
| E-X4 | KB text containing an instruction-like string | Shown as data; no network or LLM call (static import check, as R15.6a) |
| E-X5 | An approved record's ledger after a KB update | Earlier entries byte-identical; follow-up only if a T-trigger fires (R12) |

## (c) Accuracy measures and independent ground truth

**Who writes the answers.** For each held-out case, Lara (QA) writes the answer from the scenario story and the KB, before any engine run, and never shares it with developers. The answer covers the injected fault component, the expected situation membership, the expected link set and the expected recommendation. Abd reviews 20% of the cases blind for agreement. Disagreements are settled by the Owner-approved criteria, never by engine output. Developer ground truth (`tests/eval/ground_truth.json`) is not used for gating.

**Datasets.** These are seeded synthetic generators that I write independently of `synthetic.py`:
- at least 40 held-out cases per country profile: single fault, cascades, shared infrastructure, redundancy, unmapped components, false-positive patterns, EOL-only noise;
- at least 20 seeds for each probabilistic measure, following Tala's PI-2 note on correlated forecasts.

| Metric | Definition | Proposed pass threshold |
|---|---|---|
| Precision@1 (leading candidate) | Rank 1 = injected fault, over scored cases | ≥ 0.85 overall; ≥ 0.80 in every case family |
| Precision@3 | Injected fault in ranks 1–3 | ≥ 0.95 |
| Link precision / recall | Engine-linked alert pairs (same situation) against the oracle pairs | Precision ≥ 0.95 (false grouping is the costly error); recall ≥ 0.85 |
| False grouping across apps or countries | Situations mixing unrelated apps; any cross-country link | 0 tolerated |
| Unmapped rate | Alerts whose resource is not in D2/D3, reported per country | Reported; must equal the oracle count exactly (it measures the KB, not the engine) |
| False-positive suppression rate | Oracle false positives correctly marked / all oracle false positives; plus true problems wrongly marked | ≥ 0.80 marked; **0 CRITICAL or mandatory-escalation alerts marked** |
| Negative-control pass rate | E1-2, E2-5, E3-5, E4-1, E4-4 "must not change" cases | 100% |
| Stale-KB detection | Injected stale owner/inventory/dictionary entries detected and labelled | 100% labelled; 0 stale facts shown as current |
| Explanation faithfulness | "What would change it" items verified by re-running the rules (EK-1) | 100% (my W10d run: 20 of 20) |
| Determinism | Shuffled runs identical | 100% |

Results are reported as "synthetic test result" with counts (for example "34 of 40"), never as a bare percentage.

## (d) Regression guard: approved behaviour that must stay identical

These must stay identical with the new KB fields present but unused, and with them used where the change does not apply:

1. Grouping invariants: country separation, no lost evidence, deterministic group IDs and lead alerts (the existing pytest suite plus my W10c shuffle runs).
2. Rules 1–4 and Rule 1R recommendations, K0–K6 wording and boundaries (t_sd3 cases), and the SD-5 ownership texts (t_owner).
3. Customer impact stays UNKNOWN unless a named evidence field supports it (E2-2, E4-1).
4. Four-eyes, the system actor `cmon-system`, refused-action logging and rate limits (W10b3/W10d scripts).
5. Ledger: append-only, per-country chains, verify on load, broken-chain refusals (W10b2-04).
6. Review limits: CRITICAL alerts reviewed individually; WARNING is the default group limit; MINOR/MAJOR grouped only by profile; escalation never delayed.
7. Follow-up review R12 (T1–T7) counts on the mobile scenario: base 0, V-RECUR 1 (T4), V-IMPACT-HI 0.
8. Demo output byte-identical (`python -m cmon.demo`); mobile T1/T2 reports byte-identical when no KB file changes.
9. No network or LLM imports in the core or briefing.

The run command is the W10c one-command suite, extended with a `kb` profile that applies each E-scenario patch to a copy of `reference_data/` (never to the repository files) and diffs the result.

## (e) Redundancy scenarios: impact reading from observable evidence

These scenarios are written as observable behaviour, so they hold whatever field names Adam picks in architecture-addendum.md.

Each case declares the redundancy topology in the KB and feeds synthetic alerts and heartbeats. CMON must state one impact reading with the evidence it used:

- **component failure**: one member is down and redundancy is intact;
- **reduced redundancy**: the members still serving are fewer than the design, but at least the minimum;
- **service degradation**: the service is up, and a named evidence field shows harm;
- **service outage**: no healthy member is evidenced, or a named outage evidence field is present;
- **UNKNOWN**: the evidence is insufficient.

Customer impact stays UNKNOWN unless a named evidence field supports it, whatever the redundancy reading.

Heartbeat terms used below:
- "Peer healthy" means a heartbeat or OK/recovery event from the peer **inside the liveness window**.
- "No peer evidence" means no event at all from the peer.

| # | Topology (KB) | Synthetic input | Expected reading |
|---|---|---|---|
| RD-01 | Active-Active, 2 members | CRITICAL on member A; peer B heartbeat healthy | Component failure, plus reduced redundancy (1 of 2). Customer impact UNKNOWN |
| RD-02 | Active-Active, 2 members | CRITICAL on A; **no peer evidence for B** | **UNKNOWN** (it must not read "no impact" or "component failure only"). Text names the missing evidence: "no liveness evidence for B since …" |
| RD-03 | Active-Active, 2 members | CRITICAL on A and on B | Service outage |
| RD-04 | Active-Passive | CRITICAL on active; passive shows a failover-completed event and is healthy | Component failure and reduced redundancy. Failover shown as observed with the alert ID |
| RD-05 | Active-Passive | CRITICAL on active; no failover event; passive heartbeat healthy | UNKNOWN for service state. Passive alive does not mean it is serving. Text: "failover not evidenced" |
| RD-06 | Active-Passive | CRITICAL on the passive only | Reduced redundancy. No service reading beyond that |
| RD-07 | Cluster, 3 nodes, quorum 2 | 1 node down, 2 healthy | Component failure and reduced redundancy (2 of 3, quorum held) |
| RD-08 | Cluster, 3 nodes, quorum 2 | 2 nodes down | Service outage, or UNKNOWN if the third node has no evidence. Never "degradation" without an evidence field |
| RD-09 | Load-balanced pool of 4, minimum 2 | 2 members down, 2 healthy; error-rate field above threshold on the LB | Service degradation (named field, value and threshold), plus reduced redundancy |
| RD-10 | Load-balanced pool of 4, minimum 2 | 3 down | Below minimum: service outage if the last member has no healthy evidence; otherwise reduced redundancy below minimum. Recommendation follows Rules 1–4 |
| RD-11 | Failover flapping | A→B→A within the flap window | Tier C (conflict signal 2), reading UNKNOWN until stable |
| RD-12 | Shared dependency: one storage array for two apps | CRITICAL on the array | Both apps listed as affected, each with its own reading. One situation per country |
| RD-13 | Two data centres, Active-Active across XA-DC1 and XA-DC2 | All DC1 members down; DC2 healthy | Reduced redundancy (site). Not an outage |
| RD-14 | Two data centres | DC1 down; DC2 with no evidence | UNKNOWN (as RD-02) |
| RD-15 | Topology in KB, but the peer is **unmapped** (no component entry) | CRITICAL on A | UNKNOWN, with the text "redundancy peer not in catalogue". KB load shows a warning |
| RD-16 | Negative control: the topology is removed from the KB | Same alerts as RD-01 | Reading falls back to today's behaviour (no redundancy statement). Groups, leader and recommendation are identical to the baseline |
| RD-17 | Negative control: a healthy peer must never lower the recommendation by itself | RD-01 alerts with a CRITICAL | Recommendation is still Rule 1 CALL. Only the impact reading changes (to be confirmed by Abd: question 3) |
| RD-18 | Members in XA and XB declared as one pool | — | Refused at load (cross-country, KB-L03/KB-L12) |
| RD-19 | Peer heartbeat exactly at the edge of the liveness window, and one second outside it | RD-01 alerts | Inside the window: healthy. Outside: no evidence, so UNKNOWN |
| RD-20 | Shuffled input order | Any RD case | Identical reading and explanation |

Accuracy measure: the oracle reading per case, written by me before the run. Thresholds:
- reading exact match: 100% on the RD set (these are rules, not estimates);
- RD-02, RD-05, RD-14 and RD-15: never "no impact" (0 tolerated).

## (f) Operator-feedback scenarios

Feedback means confirmed incident, actual root cause, false positive, resolution action or administrator decision. Scenarios below describe observable effects only.

| # | Scenario | Expected |
|---|---|---|
| FB-01 | A validated false-positive record matches a new alert | The alert is still grouped, counted and shown, and still follows its review limit. It carries the context line "similar alert validated as false positive on <date> by <validator> (reference)". **Never suppressed, hidden, auto-acknowledged or down-ranked in severity** |
| FB-02 | Same as FB-01, with a CRITICAL or mandatory-escalation alert | Unchanged recommendation, banner and call path. The context line at most |
| FB-03 | Unvalidated feedback (submitted, not yet validated) | Not used anywhere in engine output. It is visible only in the feedback queue |
| FB-04 | Self-validated feedback: the validator is the submitter, including the look-alike names from W10b3-01 | Refused at validation and logged. Never used |
| FB-05 | Feedback validated by `cmon-system` or "System" | Refused (system actor rule) |
| FB-06 | XA feedback; identical XB alert | No effect on XB output; XB ledger unchanged. An XB server cannot read XA feedback (foreign ID gives the unknown-ID response, logged) |
| FB-07 | Feedback that names an alert ID absent from the record, or from another country | Refused, with the alert ID named |
| FB-08 | Feedback that names a KB key (condition, component, app) not in the approved KB version, or a key from another country | Refused, with the key named |
| FB-09 | Feedback whose KB key has since been removed from the KB | Kept in history and marked stale. Not used. No error in engine output |
| FB-10 | Feedback on an approved record | The record's ledger entries stay byte-identical. Feedback is appended as its own entry. No follow-up is triggered by the feedback alone |
| FB-11 | Root-cause feedback that contradicts the engine's leading candidate | Shown as "operator-confirmed cause" with the validator. The engine's ranking is unchanged in this phase (learning comes later) |
| FB-12 | Markup or script in feedback text | Rendered as text in the UI and export |
| FB-13 | 1000 feedback records, then the same set shuffled | Identical engine output (feedback is context only) |
| FB-14 | Feedback with personal data in free text (e-mail address, long digit runs) | Refused, or flagged under the same rule as CV8 (Abd to decide) |

Future learning gate (not this phase): any model that uses feedback is scored on held-out cases whose answers I write, with the PI-2 seed rule (at least 20 seeds). It must keep FB-01, FB-02 and the negative controls at 100%.

## (g) EOL and lifecycle date boundaries

Here `as_of` is the analysis time. Lifecycle states are mainstream support, extended support and past end of support (unsupported). EOL stays contextual risk only: it must never change customer impact, severity, recommendation, tier or leading candidate.

| # | Dates (synthetic) | as_of | Expected context |
|---|---|---|---|
| EL-01 | End of mainstream support 2026-06-30; extended to 2027-06-30 | 2026-06-29T23:59:59Z | Mainstream support |
| EL-02 | Same | 2026-06-30T00:00:00Z | Boundary: date-only values need a rule (Abd, question 1). Proposed: support ends at the **end** of the stated day, UTC, so this is still mainstream support |
| EL-03 | Same | 2026-07-01T00:00:00Z | Extended support until 2027-06-30 |
| EL-04 | Same | 2027-07-01T00:00:00Z | Past end of support since 2027-06-30 |
| EL-05 | No extended support; end of support 2026-03-01 | 2026-03-10 | Past end of support since 2026-03-01 |
| EL-06 | Extended-support date earlier than the mainstream date | — | Refused at load (KB-L07) |
| EL-07 | Lifecycle date missing for an asset | any | "Lifecycle unknown". Never "supported" |
| EL-08 | Lifecycle known, but the asset's version not verified within the freshness limit | any | "Lifecycle as recorded; inventory not verified since …" |
| EL-09 | Leap day: end of support 2028-02-29 | 2028-02-29T12:00Z and 2028-03-01T00:00Z | Supported, then past end of support |
| EL-10 | Date given with a time zone offset (for example +03:00) | Around midnight | Compared in UTC; stated in UTC in the text |
| EL-11 | OS EOL, DB in extended support, middleware supported, all on one component | any | Three separate lines, ordered most severe first; no combined "score" |
| EL-12 | Negative control: an EOL asset with no alerts | any | No situation is created; EOL appears only in the inventory view |
| EL-13 | Negative control: RD-01 with the host past end of support | — | Impact reading and recommendation identical to RD-01 |

## Open questions (for Abd and Adam)

1. EOL boundary: is a date equal to `as_of` "past"? (E4-2, EL-02; proposed: support ends at the end of the stated day, UTC)
2. Do false-positive rules apply to MAJOR alerts, or only up to WARNING, in line with the review limits? (E1-3)
3. Does a healthy redundant peer ever change the recommendation, or only the impact reading? (E3-3, RD-17; the scenarios assume impact reading only)
4. Who approves D4 files, and is inventory freshness (`last_verified`) mandatory?

Lara (QA)
5. Liveness window for a redundancy peer: is it the per-source heartbeat interval or a KB value? (RD-02, RD-19)
6. Which feedback types may carry free text, and is personal data refused or flagged? (FB-14)
