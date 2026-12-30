# Revised business inputs for the Owner's architecture review (SR-1 to SR-6)

Status: **ASSESSMENT ONLY.** This file asks for no code, model or infrastructure.
It is Abd's input to Adam's single document `revised-architecture.md`, which
merges or links it. The Owner's directions are recorded verbatim in
sponsor-decisions.md History, 2026-12-22 (commit 1585dd4).

Author: Abd (Business Analyst). Synthetic data only: countries XA and XB,
`xa-rv-*` / `xb-rv-*` hosts, and IP addresses from the documentation ranges
only (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24, 2001:db8::/32).

This file does not restate earlier documents. It names them and says what
changes:
- business-view.md (SR business view);
- assessment.md (Adam);
- kb-domains/business-fields.md and architecture-addendum.md (knowledge base);
- kb-domains/validation-scenarios.md (Lara).

## 0. What changes against earlier documents

| # | Earlier position | Revised position (Owner direction) | Documents affected |
|---|---|---|---|
| CH-1 | business-view §6 and assessment §9: SR-2 feedback is "the root dependency" and data capture comes first | Feedback capture **starts early but blocks nothing except SR-2 itself**. It also blocks the "confirmed" parts of SR-3 and SR-6 and any accuracy claim on real data. Everything else progresses on available and synthetic data (§3) | business-view §6; assessment §1 "Reading the table", §9 "Suggested order of value" |
| CH-2 | One knowledge-base release (K-1) with all four domains | Four knowledge-base phases: P1 system understanding, P2 operational history, P3 context, P4 technology risk (§2) | kb-domains/business-fields.md |
| CH-3 | business-fields.md: `<CC>/assets.json` (asset_id, resource_ids, stack) and `GLOBAL/lifecycles.json` in the same release | **Deferred to P4 as a whole**, with no asset_id in P1. The server-to-application mapping lives in the Application Dictionary: catalogue components, their `application_ids`, and `runs_on` / `hosted_on` edges. P1 adds only the **join keys** that P4 will need: hostname and IP addresses (§4) | business-fields.md §4 (Asset Inventory and EOL), worked examples E3–E4, KB-10 to KB-12, Q3; business-view DC-10 |
| CH-4 | Runbooks (B-10) in Phase A with K1 | Runbooks and SOPs move to knowledge-base P3, together with a **new** change calendar. K1 retrieval over the P1 dictionary text may start before P3 | business-view DC-8, SR-5 stories; assessment D-7, D-9 |
| CH-5 | P3 precursor rules need "confirmed situations" (roadmap P3, business-view SR-4) | Precursors may first be mined against an **observed** outcome (a later CRITICAL episode on a dependant). That needs no feedback. Confirmed situations refine them later | business-view SR-4; roadmap P3 (Adam to confirm) |
| CH-6 | Discovery and pattern results shown as "proposals" | They are also labelled for the operator as discovered by CMON and not in approved knowledge. The Owner wants insight that humans did not predefine (§5, OI criteria) | business-view SR-1, SR-3 |

Unchanged throughout:
- Rules own operational controls and escalation (ADR-001, SD-1, SD-10).
- Country separation, four-eyes, customer impact gated by evidence, on-premise only.
- No change to the approved workflow except B-11, which still needs the
  Owner's approval as a workflow addition.

## 1. Implemented, partial and missing: operator view, re-checked against the code

I re-checked by reading `src/cmon/` (reference.py, classify.py,
correlation.py, intelligence.py, followup.py, ledger.py, metrics.py,
synthetic.py) and `tests/eval/`. I did not run anything. Status key:
- **IMPLEMENTED**: an analyst can use it today.
- **PARTIAL**: the foundation exists, but the operator need is not met.
- **MISSING**: nothing in the code.

### 1.1 By knowledge-base phase

| KB phase / item | Status | What exists (code) | What the operator still lacks |
|---|---|---|---|
| P1 Alert Dictionary | PARTIAL | Per-application `DICT-*` files with `condition_id`, `condition_class`, `cause_hint` and `match_tokens`; deterministic classification; M7 for unclassified alerts | Meaning, possible causes, recovery scenarios, false-positive notes, recommended actions (business-fields §1); a shared `DICT-<CC>-COMMON` |
| P1 Application Dictionary: applications | PARTIAL | `applications` (criticality, customer_facing, owner_team, oncall_ref, dictionary_id, customer_impact_evidence_fields); `business_services` | Purpose, business functions, ownership verification at application level (business-fields §2) |
| P1 Application Dictionary: servers, IPs, components | PARTIAL | `components` (resource_id, name, category, role including `os_host` and `batch_host`, data_center, application_ids, owner, oncall, monitored_by, ownership_verification); optional per-source C2 aliases (`cmon.aliases/1`) | **No hostname and no IP field.** An alert reported by IP or FQDN is unmapped unless someone writes an alias per source. Components have no server/application-component distinction beyond `role` (§4) |
| P1 Application Architecture | PARTIAL | 10 dependency types including `runs_on` and `hosted_on`; paths up to 2 hops; transitive dependants; cycle detection; data centres; edge display classes (C1) | Transaction flows; redundancy groups (addendum §4); external integrations (role `external`); the five impact readings |
| P2 Historical alerts | PARTIAL | Input files per run; seeded planted-history generator; PI-2 uses `data_start` coverage | No retained history store; retention undecided (D14) |
| P2 Historical incidents and confirmed RCA | PARTIAL | Approved records in the per-country ledger: decision, `candidates_snapshot`, overrides, correlation accept/reject, calls, follow-ups, `external_ref` | Confirmed root cause; a searchable "past incidents" view |
| P2 Administrator feedback | MISSING | `feedback_submitted / _validated / _approved` reserved in `ledger.py`; metrics `NOT_AVAILABLE` | Capture, validation and approval (B-11) |
| P3 Change calendar | MISSING | No change or maintenance concept anywhere in `src/cmon` | "Was there a change on this server tonight?" |
| P3 Runbooks and SOPs | MISSING | None (B-10) | Runbook step for this alert |
| P4 Inventory, EOL, versions | MISSING (deferred) | None; proposed only in kb-domains | Lifecycle context (deferred by the Owner) |

### 1.2 By capability (changes against business-view §2 only)

The business-view §2 table still holds. Re-checked additions:
- **SR-1:** C2 alias resolution runs before grouping (`intelligence.py`). There
  is no co-occurrence or discovery code. **PARTIAL.**
- **SR-3:** PI-1 recurrence watch is built (`_recurrence_watch`). No
  multi-day or cross-resource patterns. **PARTIAL.**
- **SR-4:** PI-2 is built and hidden (`_recurrence_outlook`, SDN-11), with
  `tests/eval/forecast_check.py`. No precursors and no volume anomaly.
  **PARTIAL.**
- **SR-5:** deterministic matching only. **MISSING** as an NLU capability.
- **SR-6:** F1–F7, `why_not`, C13 and a developer harness
  (`tests/eval/harness.py` with developer ground truth) exist. No
  similar-case retrieval. **PARTIAL.**
- **SR-2:** **MISSING** apart from the ledger foundation.

## 2. Knowledge-base phases: business content and exit criteria

| Phase | Content (Owner) | Main capabilities served | Exit criterion (business) |
|---|---|---|---|
| P1 System understanding | Alert Dictionary; Application Dictionary including servers, IPs and components; Application Architecture including dependencies, integrations and flows | SR-1, SR-5, SR-6 (and the correlation the analyst sees today) | AC-KI-1 to AC-KI-7 pass (§6) |
| P2 Operational intelligence | Historical alerts; historical incidents and confirmed RCA; administrator feedback | SR-2, SR-3, SR-4, SR-6 | AC-LI-1 to AC-LI-6 pass; history retained per D14 |
| P3 Contextual intelligence | Change calendar; runbooks and SOPs | SR-5, SR-3 (change-related recurrences), SR-6 | AC-KI-8 to AC-KI-10 pass |
| P4 Technology risk | Inventory, EOL and versions as one source | Context only; later version-risk analysis | Lara's EL-01 to EL-13 pass; joins by hostname or IP only (§4.3) |

**Change calendar (new, P3): business rules.**
- **Context only.** A line such as "Change CHG-XA-0042 (synthetic) on
  xa-rv-app-01 scheduled 01:00–02:00 UTC: alerts in this window may be
  change-related (OBSERVED from the change calendar)".
- A change never suppresses an alert, never lowers severity, recommendation,
  tier or review limit, and never delays escalation. Any later wish to let
  maintenance windows change review effort is a new Owner decision, outside
  this scope.
- **Minimum fields:** `change_id`, `country`, `resource_ids[]` and/or
  `application_ids[]`, `planned_start`, `planned_end`, `status`
  (`planned | in_progress | completed | cancelled`), `external_ref`.
- **Source:** the bank's change system, as a versioned, approved per-country
  file in the prototype. Synthetic only.
- **Relation to Adam's D-7 (maintenance windows):** the same item. I propose
  one name, "change calendar", to avoid two sources.

## 3. Which capabilities can progress without validated outcomes (business view)

"Validated outcome" means approved B-11 feedback. "Available data" means data
CMON already has without B-11:
- alerts and heartbeats;
- recoveries;
- the knowledge base;
- approved decisions, overrides and correlation accept/reject in the ledger;
- follow-up triggers.

Those decision records are **weak labels**. They must always be shown as
"analyst decision", never as "confirmed cause".

| Capability part | Progress without validated outcomes? | What it learns from instead | What waits for feedback |
|---|---|---|---|
| SR-1 discovery of undefined relationships | **Yes** | Unlabelled alert co-occurrence and lag in history; planted hidden edges in synthetic data; owner approval or rejection of each proposal (a human check, not B-11) | Learned correlation weights (C4) |
| SR-3 recurring patterns | **Yes** for exact-signature, periodic and cross-resource patterns | Alert and episode history; planted patterns | "Confirmed cause in n of m" on the pattern line |
| SR-4 prediction | **Yes** for PI-2, volume anomaly (AH-3) and precursors with an observed outcome (CH-5) | The future alert stream itself, which is observed | Precursors refined by confirmed situations; claims of "incident avoided" (not observable anyway) |
| SR-5 knowledge and documentation | **Yes, entirely** | P1 dictionary text, catalogue, later P3 runbooks | Nothing |
| SR-6 similar incidents | **Yes** for retrieving similar past situations and their recorded decisions | Ledger approved records (weak labels) | The confirmed cause and effective fix on each similar case; real precision@1 |
| SR-6 root-cause ranking | **Yes** on synthetic truth (Lara) | Planted faults | Real-data precision@1 (n of m, m ≥ 30) |
| SR-2 continuous learning | **No**, by definition. Capture starts in the first wave | — | Everything in SR-2 |

## 4. Minimum data requirements

### 4.1 P1 Application Dictionary: servers, IPs and components (reuse the catalogue)

Nothing new is created: there is no new file and no asset_id. Two **optional**
fields are added to the existing catalogue `components` entry. Everything else
reuses existing fields.

| Need | Field | Status | Rule |
|---|---|---|---|
| Server or component identity | `resource_id`, `name`, `category`, `role` | EXISTS | Servers are components with role `os_host`, `batch_host` or a platform role. Application components are the others |
| Component to application | `application_ids` | EXISTS | — |
| Application component on a server | dependency `runs_on` / `hosted_on` | EXISTS | This is the asset-to-application mapping the Owner refers to |
| Location | `data_center` | EXISTS | — |
| Owner and call path | `owner_team`, `oncall_ref`, `ownership_verification` | EXISTS | — |
| **Hostname** | `hostname` (string, optional) | **NEW** | Short or fully qualified name as the bank's tools report it. Unique within a country |
| **IP addresses** | `ip_addresses[] {address, kind}`, where `kind` is `host`, `vip` or `management` | **NEW** | Valid IPv4 or IPv6. Each address belongs to exactly one component within a country. A load-balancer VIP goes on the load-balancer component. The same address may appear in XA and XB (separate networks) |
| Per-tool names | C2 aliases `(source, name) → resource_id` | EXISTS | Kept for tool-specific names only. An alias whose name equals a hostname or IP is refused at load as a duplicate |

**Resolution rule (deterministic).**
1. An alert's `resource_id` is looked up in this order: exact `resource_id`,
   then C2 alias, then `hostname`, then IP address.
2. Overlaps are refused at load, so at most one rule can match.
3. A resolved alert shows "Mapped by hostname" or "Mapped by IP address" with
   the matched value and the catalogue version (DERIVED).
4. No match leaves the alert unmapped (M-items), as today.

**Synthetic data rule.** Every IP in synthetic reference data, fixtures and
docs is in a documentation range (header). Lara's KB checks refuse any other
range in synthetic files. Real-data pilots follow the bank's classification
(PR-06).

**Worked example (XA, catalogue version v2, synthetic).**

| Component | role | hostname | ip_addresses | application_ids |
|---|---|---|---|---|
| `xa-rv-db-01` | database | — | — | APP-XA-RV |
| `xa-rv-host-01` | os_host | `xarvhost01.xa.example` | 192.0.2.11 (host), 192.0.2.211 (management) | APP-XA-RV |
| `xa-rv-lb-01` | load_balancer | `xarvlb01.xa.example` | 192.0.2.50 (vip) | APP-XA-RV |

Dependency: `xa-rv-db-01 runs_on xa-rv-host-01`.

| Input alert (resource_id as reported) | Expected |
|---|---|
| RV-001 `192.0.2.11`, CPU MAJOR, source infra-monitor | Resolved to `xa-rv-host-01`, "Mapped by IP address 192.0.2.11 (XA catalogue v2)" |
| RV-002 `xarvhost01.xa.example`, disk WARNING, source os-agent | Resolved to `xa-rv-host-01`, "Mapped by hostname". It joins the same situation as RV-001 |
| RV-003 `192.0.2.50`, pool member down MAJOR | Resolved to `xa-rv-lb-01` (vip) |
| RV-004 `192.0.2.99`, CRITICAL | Unmapped (M-item). Rule 1 CALL still applies. No guess |
| XB alert RV-005 `192.0.2.11` | Resolved only against the XB catalogue. Never to `xa-rv-host-01` |
| Load: `192.0.2.11` on two XA components | Refused, naming both components |

### 4.2 Minimum data per capability

| Capability | Minimum to start (synthetic) | Minimum for real-data evaluation | Minimum before showing to analysts |
|---|---|---|---|
| SR-1 discovery | Planted-edge history at least 12 weeks; P1 catalogue | 12 weeks of retained alerts per country; P1 coverage AC-KI-4 met | Proposal approved by three people; Lara's gate AC-OI-1 |
| SR-3 patterns | Planted patterns | 90 days of alerts per country (D14) | Exact-signature counts: hand-count gate. Mined patterns: AC-OI-3 |
| SR-4 PI-2 | Planted history, 20 seeds | 8–12 weeks of alerts | SDN-11 gate (built) |
| SR-4 precursors | Planted precursors | At least 20 observed occurrences per rule | AC-OI-4 |
| SR-5 retrieval and assistant | P1 dictionary text | Same (no history needed); P3 runbooks for full value | AC-KI-8 to AC-KI-10; SLM only after D7 |
| SR-6 similar cases | Synthetic ledger | At least 50 approved records per country to retrieve from (proposed) | AC-OI-5 |
| SR-6 confirmed-cause accuracy | — | At least 30 approved `root_cause` feedback records per country | AC-LI-5 |
| SR-2 learning | Synthetic feedback | 200 confirmed situations per country for C4 (assessment); 10 approved false positives per class | Lara's harness and three-person approval |

## 5. Business questions to settle the Knowledge Graph decision

Whether a Knowledge Graph is justified is Adam's call. The business test is
whether these operator questions can be answered from P1 to P3 data,
deterministically, with the cited version, per country:

| # | Operator question at 3 a.m. | Data needed | Answered today? |
|---|---|---|---|
| KG-Q1 | What depends on this server, two hops out? | Components plus dependencies | Yes (catalogue graph) |
| KG-Q2 | Which transaction flows and business services pass through it? | Flows (P1) | No (flows missing) |
| KG-Q3 | Is it redundant, and is the peer healthy? | Redundancy groups plus heartbeats | No |
| KG-Q4 | Was there a change on it, or on its providers, in the last 4 hours? | Change calendar (P3) joined by resource_id | No |
| KG-Q5 | Which past incidents involved it or the same condition? | Ledger records keyed by resource_id and condition_key | No (no retrieval) |
| KG-Q6 | What is the runbook for this condition on this application? | Dictionary plus runbooks (P3) | No |

Business acceptance for whatever is chosen:
- all six questions are answered with citations;
- 0 cross-country results;
- an answer in at most 2 seconds for a catalogue of 5,000 components per
  country (proposed sizing; Adam to confirm the realistic bank size).

If the existing in-memory catalogue graph plus keyed lookups meets this, the
business side does not need a separate graph database.

## 6. Measurable acceptance criteria per workstream and phase

These are new IDs. Where a criterion already exists, I cite it rather than
repeating it. Targets marked "proposed" need Lara to adopt or replace them.

### Knowledge Intelligence (KI)

**KB P1**
- AC-KI-1: Load refuses each of the following, naming the field (100%):
  - duplicate hostname or IP within a country;
  - an IP on two components;
  - an invalid IP;
  - a flow step or redundancy member not in the catalogue;
  - any cross-country reference;
  - an alias duplicating a hostname or IP.
- AC-KI-2: With the new optional fields absent, report, demo and mobile outputs
  are byte-identical to today (validation-scenarios §d).
- AC-KI-3: The §4.1 worked example produces exactly the expected mapping. Hand
  count on Lara's held-out set: 100% of hostname and IP resolutions correct;
  0 resolutions across countries.
- AC-KI-4: A coverage report per country, as counts:
  - alerting resources mapped;
  - alert volume classified by a dictionary condition;
  - server components with hostname or IP;
  - components with a verified owner.

  **Revised 2026-12-23 (Owner):** the pilot is not gated on this report alone.
  "At least 90% of alert volume classified" stays a **proposed** target until
  a baseline assessment is done, and it is not the sole pilot gate. The
  balanced pilot success criteria PS-1 to PS-7 and the baseline method are in
  `../monitoring-intelligence/business-reassessment.md` §11.1. That is the
  single home for these criteria; they are not repeated here.
- AC-KI-5: For an affected component, the report lists every declared flow
  and business service that passes through it. Hand check: 100%. Customer
  impact stays UNKNOWN unless a named field supports it (G-6).
- AC-KI-6: Redundancy readings match Lara's RD-01 to RD-20 exactly (100%),
  and RD-02, RD-05, RD-14 and RD-15 never read "no impact".
- AC-KI-7: The §5 questions KG-Q1 to KG-Q3 are answered with citations, as in
  §5.

**KB P3**
- AC-KI-8: Change-calendar lines appear for every change overlapping an
  affected resource or its providers within the window (hand check 100%).
  With the calendar present, recommendation, tier, review limit and
  escalation are identical (negative control 100%).
- AC-KI-9: Every runbook result cites an approved item, its version and
  country (100%). Cross-country results: 0. K1 recall@5 is at least 0.80 on
  Lara's labelled synthetic set (proposed).
- AC-KI-10: SR-5 criteria AC-SR5-1 to AC-SR5-7 (business-view) apply
  unchanged. Any SLM waits for D7.

**KB P4:** Lara's EL-01 to EL-13. Join keys are hostname or IP only; no
duplicated application mapping (CH-3).

### Operational Intelligence (OI): runs in parallel from now, on available and synthetic data

- AC-OI-1 (SR-1): on planted hidden edges, at least 0.90 of proposals are
  true edges, and at least 0.80 of planted edges with 20 or more
  co-occurrences are found (proposed; business-view AC-SR1-5).
  - Unapproved proposals change no output (AC-SR1-3).
  - Each discovered item reads "Discovered by CMON, not in approved
    knowledge: INFERRED", with counts, lag and example situations (CH-6).
- AC-OI-2 (SR-1, real data): the owner acceptance rate of proposals is
  reported per country as counts. It is a KPI with no pass mark until the
  pilot.
- AC-OI-3 (SR-3): exact-signature counts match a hand count (100%). Mined
  patterns reach precision of at least 0.90 against planted patterns
  (proposed). A pattern line never changes a decision.
- AC-OI-4 (SR-4): precursors with an observed outcome report precision,
  recall and median lead time per rule on at least 20 seeds. Proposed floor:
  precision at least 0.80 and median lead time at least 5 minutes, or the
  rule is not proposed. PI-2 keeps the SDN-11 gate.
- AC-OI-5 (SR-6): on a labelled synthetic set, the planted similar case is in
  the top 3 for at least 0.90 of cases (proposed). Each similar case shows
  "analyst decision" or "confirmed cause" explicitly. Weak labels are never
  shown as confirmed (100%).
- AC-OI-6 (SR-6 ranking): Lara's precision@1 is at least 0.85 and
  precision@3 at least 0.95 on synthetic data (validation-scenarios §c).
- AC-OI-7 (all OI): no OI output changes a recommendation, tier, trigger,
  review limit or customer impact, or delays escalation. Negative controls
  100%; shuffled input identical (100%).

### Learning Intelligence (LI): capture starts in the first wave

- AC-LI-1 to AC-LI-4: business-view AC-SR2-1 to AC-SR2-4, unchanged: five
  kinds, three different people, unapproved feedback unused, ledger entries
  unchanged.
- AC-LI-5: `candidate_precision` and `confirmed_false_positives` are reported
  as "n of m" from approved feedback. No accuracy claim is made with m below
  30 per country.
- AC-LI-6: Adoption KPI: the share of approved records with approved
  `confirmed_incident` feedback within 14 days, per country. It is reported
  from the pilot. The Owner sets the target (proposed 60%).
- AC-LI-7: Any learned change is a versioned proposal that passes Lara's
  harness and three-person approval (AC-SR2-6). There is no online learning.

## 7. Out of scope

- Implementation of anything above.
- Any knowledge-base P4 work before P1 to P3.
- A change calendar that affects review effort or decisions.
- Using weak labels as confirmed causes.
- CRITICAL grouping (FC-1).
- Real IPs, hostnames or data.

## 8. Open questions

| # | Question | For |
|---|---|---|
| RQ-1 | Are `hostname` and `ip_addresses` enough for P4 to join the bank's inventory and EOL source, or does that source use another key (for example a CMDB ID, D20)? | Adam, Owner |
| RQ-2 | May "change calendar" replace Adam's D-7 "maintenance windows" as one source (§2)? | Adam |
| RQ-3 | May precursors use an observed outcome before confirmed situations exist (CH-5)? | Adam, Lara |
| RQ-4 | P1 exit targets of 95% mapped and 90% classified (AC-KI-4): accept or adjust? | **Answered 2026-12-23**: 90% stays proposed pending a baseline and is not the sole gate. See business-reassessment §11.1 |
| RQ-5 | The realistic number of components per country for the AC-KI-7 / §5 sizing | Adam |
| RQ-6 | Lara to adopt or replace the proposed targets in AC-KI-9 and AC-OI-1, 3, 4 and 5 | Lara |

Abd (Business Analyst)
