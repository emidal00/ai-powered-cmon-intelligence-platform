# CMON Intelligence vision alignment: architecture assessment and demonstration design

**Owner of this note:** Adam (Lead AI Architect). It is the companion to Abd's
[business-alignment.md](business-alignment.md), which this note abbreviates
**BA**.

**Status: ASSESSMENT AND DEMONSTRATION DESIGN ONLY.**
- No `src/` or `tests/` changes.
- Synthetic data only. IP addresses come from 192.0.2.0/24, 198.51.100.0/24
  and 203.0.113.0/24 only.
- No new mandatory dataset.
- The approved workflow is unchanged.

**Driver:** the Owner's restated vision (three use cases: cross-layer
correlation, Monitoring Intelligence, noise reduction), 2026-12-23.

**Related documents:**
- [../ai-capabilities/revised-architecture.md](../ai-capabilities/revised-architecture.md),
  abbreviated **RA**;
- [../monitoring-intelligence/architecture-reassessment.md](../monitoring-intelligence/architecture-reassessment.md),
  abbreviated **MI**;
- [../ai-capabilities/ai-implementation-roadmap.md](../ai-capabilities/ai-implementation-roadmap.md),
  abbreviated **AIR**. Its tiers are T1 rules, T2 statistics, T3 traditional
  ML, T4 SLM and T5 LLM (none planned).

**Delivery labels follow BA §5:**
- **IMPLEMENTED:** produced by the code at the branch head.
- **NEEDS DEVELOPMENT:** rules or statistics that need no trained model
  (T1, T2).
- **FUTURE AI:** needs a trained model, an SLM, labelled history or D7
  (T3, T4).

**Alignment with Abd** (one vocabulary, no parallel terms):

| Topic | Agreed term or decision | Where |
|---|---|---|
| Relationship status | **DOCUMENTED / INFERRED / MISSING** (BA §1.4). RA K-3's "asserted" = DOCUMENTED and "discovered" = INFERRED. | §2.3 |
| Monitoring Intelligence finding class | BA §3 `assessment_class`: **MISSING KNOWLEDGE / INSUFFICIENT EVIDENCE / CONFIRMED GAP**, with first-match precedence in that order. My draft field `basis` is withdrawn. | §3B |
| Next checks | BA IS-1 (a deterministic list from existing statements) is the first step. Dictionary actions and runbooks come later. | §3A |
| Inventory phase | K-7 split: **K-7a identity in P1 (M-P1b), K-7b EOL in P4**, per Owner decision 3. RA §9.1, §8.4, §3 and §7 are corrected. | §2.1 |
| Hostname and IP home (BQ-29) | Agreed, with conditions | §2.4 |
| Longer links along flows (BQ-33) | Assessed: possible, gated, default off | §2.5 |
| Demonstration criteria | §4 expected outputs are keyed to **DM-1 to DM-9 and DM-G** | §4.4 |

---

## 0. Summary

1. **Today's engine already reasons over a dependency graph.** It correlates
   across layers, ranks probable causes with printed points, gates customer
   impact on evidence, groups duplicates, marks flapping, and reports what it
   cannot know.
   **But traversal is function-agnostic**, as confirmed from the code in §1.
2. **No graph database.** The existing catalogue graph is extended into the
   logical knowledge graph of RA §4 with:
   - transaction **flows**, which scope traversal to the affected function;
   - **DOCUMENTED / INFERRED / MISSING** relationship status;
   - **hosting** (Power, HCI) as ordinary components and edges.

   The CMON Dictionary is an optional enrichment.
3. **BQ-33 premise corrected.** One silent middle layer does **not** split an
   incident today, because paths run over the catalogue, not over alerting
   components. A split happens only when two or more consecutive layers are
   silent. Longer links along a documented flow are feasible as **VA-13**,
   behind the same gate as flow scoping.
4. **Demonstration** (§4): 15 components, 26 alerts, one funds-transfer
   incident.
   - Fully IMPLEMENTED today: DM-3 and DM-5.
   - Partly IMPLEMENTED: DM-1, DM-2, DM-4, DM-6, DM-7, DM-8 and DM-9. The
     remainder is NEEDS DEVELOPMENT. Only the learned non-actionable model
     and SLM extraction of relationships from documents are FUTURE AI.

---

## 1. How the existing code supports contextual reasoning and dependency traversal

| Capability | What it does today | Where |
|---|---|---|
| Knowledge graph (catalogue) | Applications, services, components (category, role, data centre, owner, `monitored_by`) and 10 typed edges, consumer → provider; per country; three-person approval | `src/cmon/reference.py:252`–`282`, `:337`, `:352`, `:545` |
| Traversal | 1-hop `providers` / `dependants`; unbounded `transitive_*` (BFS); `path(a, b, max_hops)`, the shortest **directed** path over **all** catalogue components with a deterministic tie-break; cycles | `src/cmon/reference.py:414`–`481` (`path` at `:444`–`475`) |
| Grouping (duplicates) | Key `(country, resource_id, category)`; 5 min window anchored on the first alert; same condition by condition ID, else title tokens (Jaccard 0.6). Source is not in the key, so tools merge. | `src/cmon/grouping.py:60`–`61`, `:221`, `:251`; `src/cmon/classify.py:121`–`136` |
| Episodes | Groups become episodes per resource; recovery pairing; flapping at 3 or more cycles in 60 min | `src/cmon/lifecycle.py:70`–`74`, `:195` |
| Correlation (situations) | Two episodes link if both are mapped, both are at least WARNING, they overlap within 10 min, and `cat.path` finds 2 hops or fewer **in either direction**. Links are merged by union-find. | `src/cmon/correlation.py:49`–`51`, `:254`–`275` |
| Probable cause | F1–F7 with transitive providers and dependants inside the situation; roles; why-not; shared infrastructure; timing sensitivity | `src/cmon/correlation.py:386`–`486`, `:489`–`563`, `:730` |
| Impact and context | Affected applications, possible impact path (INFERRED), dependency graph with monitored and heard flags, customer impact only from a named evidence field | `src/cmon/intelligence.py:604`, `:661`–`676`, `:721`, `:1151`, `:1205` |
| Missing knowledge | M1 (unmapped concurrent alert: "can be neither linked nor ruled out"), M2 (direct provider unmonitored or silent), M3, M5, M7, M8, M10, M11 | `src/cmon/intelligence.py:1468`–`1580` |
| Recommendation | Rules 1–4; situation Rule 1R | `src/cmon/briefing.py:6`–`12`, `:149`; `src/cmon/intelligence.py:1017` |

**Confirmed: the path is function-agnostic.** Any edge type, any business
function. Four precise properties matter for the design:
- **Both directions.** Linking tries `path(e, f)` and `path(f, e)`
  (`src/cmon/correlation.py:268`–`271`). So a gateway links to every affected
  service it calls, whichever function is failing.
- **Silent intermediates are traversed.** `path` walks catalogue components
  whatever their alert state. A → B → C links A and C even when B is silent,
  as long as the distance is 2 hops or fewer. *This corrects the BQ-33
  premise (§2.5).*
- **Siblings never link directly.** A → X and B → X have no directed path
  between A and B. They join only if X has its own episode. **A silent shared
  host does not merge two applications.**
- **Union-find chains.** A–B and B–C put A and C together at any distance. The
  situation becomes "long-running" above 60 min, but nothing measures
  functional distance.

---

## 2. Knowledge graph vs dependency graph: recommendation

**A logical knowledge graph on the existing catalogue; no graph database.**
This keeps RA §4, with KG-1 to KG-4 as the revisit triggers. Traversal in
memory is sufficient at the planned size (RA §10 RQ-5).

### 2.1 Where the Owner's knowledge sources fit

| Owner's source | Maps to | Mandatory? |
|---|---|---|
| Application Dictionary | Catalogue applications, services, components (exist); business functions (RA K-1) | Yes. It already is. |
| Application Architecture | Catalogue dependencies (exist); **flows**, integrations, redundancy (RA K-2), imported as proposals with provenance (BA §1.4) | Dependencies: yes, they exist. Flows: optional, with fallback "function scope unknown; dependency topology used". |
| **CMON Dictionary** | It splits into existing homes: | **Optional** (BA BQ-27) |
| | - field definitions, alert structure and severity scales → connector mapping to the alert model (`src/cmon/models.py`) and tool-severity mapping (PR-05); | |
| | - thresholds and monitoring logic → Defined Alerts semantics (MI §1.3); | |
| | - terminology → dictionary synonyms (`src/cmon/reference.py:752`) and the retrieval corpus. | |
| Defined Alerts | Monitoring Intelligence only (MI §1.2) | Optional for Alert Intelligence |
| Infrastructure Assets, Versions, EOL | **K-7a: identity view in P1** (M-P1b; MI §4.1). **K-7b: EOL in P4.** RA has been corrected to match. | Optional |
| **Infrastructure Location Mapping** (planned) | Ordinary components plus existing `runs_on` / `hosted_on` edges. Two optional role values, `hci_cluster` and `power_host`, are an announced enum addition (ADR-014). Until then, role `other`. | Optional. Absent means "hosting not in supplied knowledge". |
| Service Mapping (unavailable) | Not required. Relationships come from the architecture documents; MISSING ones are reported; INFERRED ones are proposed. | — |

### 2.2 Flows scope traversal to the affected function

**Flow record (RA K-2):**

```json
{"flow_id": "FL-XA-VMB-TRANSFER", "name": "Funds transfer", "application_id": "APP-XA-VMB",
 "service_id": "BS-XA-VTRANSFER",
 "entry": {"resource_id": "xa-vd-gw01", "operations": ["POST /v1/transfers"]},
 "steps": [["xa-vd-gw01", "xa-vd-auth01"], ["xa-vd-gw01", "xa-vd-xfer01"],
           ["xa-vd-xfer01", "xa-vd-db01"], ["xa-vd-xfer01", "xa-vd-mq01"]],
 "provenance": {"document": "ARCH-XA-VMB", "version": "1.2", "section": "4.1"}}
```

**Validation at load.** Every step must be an existing DOCUMENTED edge, and
the entry must be a step component. A failure names the file and the field.

**Flow scope** = the step components, plus the infrastructure beneath them.
Infrastructure means providers reached through `runs_on`, `hosted_on`,
`uses_storage`, `stores_in` and `routes_via`.

**Affected function of an episode**, decided in this order:
1. An alert attribute `operation` matches `entry.operations`. This is
   OBSERVED.
2. Otherwise, the component is a step in exactly one flow. This is DERIVED.
3. Otherwise the function is **unknown**.

**Flow-consistent link (VA-2).**
- When the affected flows `F` are known, a link also requires every edge of
  its path to be a step of `F`, or infrastructure beneath a step of `F`.
- **Unknown or ambiguous `F` never excludes anything.** Today's rule applies,
  with the label "function scope unknown; dependency topology used" (BA
  DM-2 wording).
- **Guard:** if the off-flow link runs through a component that is the leading
  candidate, or within `alternative_margin` of it, nothing is excluded. A
  failing shared gateway can break every flow.

| Stage | Change | Gate |
|---|---|---|
| **VA-1, display only** | Each situation member is annotated "on flow FL-…", "off-flow (linked by topology only)" or "function scope unknown". Linking is unchanged. | K-2 |
| **VA-2, decision change** | Off-flow members leave the situation. They are listed under "Excluded, with reason" and remain their own situation, so no evidence is lost. | ADR-010 amendment; harness pair precision not lower and recall not lower; Lara's independent cases; Owner approval |

### 2.3 Relationship status (one vocabulary with BA §1.4)

| Status | Source | Used by correlation? | Shown as |
|---|---|---|---|
| **DOCUMENTED** | A supplied source, approved: catalogue, architecture import, flows, location mapping | **Yes. The only status rules read.** | Statement label DERIVED, citing catalogue version and document section |
| **INFERRED (for validation)** | Proposals from:<br>- alert co-occurrence (RA O-1, T2);<br>- Defined Alert targets;<br>- the Location Mapping before approval;<br>- shared hostname or IP;<br>- later, SLM extraction from free-text architecture documents (T4, D7). | **Never** until approved into the catalogue | INFERRED: "suggested relationship P-…, for validation, not used" |
| **MISSING** | Completeness checks:<br>- a component with no edges;<br>- a flow step with no hosting edge;<br>- an unmapped alerting resource (M1);<br>- an inventory asset or definition target not in the catalogue (MC-14). | No | UNKNOWN with the M-code |

INFERRED proposals live in the proposals store (RA §4), which rules never
read. This is the same structural separation as Defined Alerts (MI §1.3).

### 2.4 One home for hostname and IP (BQ-29): my view

**I agree with Abd.** The inventory is the home when a component has a
`cmdb_id`. Catalogue `hostname` / `ip_addresses` are used only for items the
inventory lacks, such as VIPs and application endpoints. This is already
MI §4.1 ("one place per value"). Three conditions keep it safe and
deterministic:
1. **Conflicts.** The same value in both places is a lint warning. A
   *different* value is an MC-15 finding.
   - Resolution then uses the **catalogue** value, because it is approved
     data, while the inventory is supplied data.
   - The conflict is shown and never silently corrected. This matches BA
     DUP-1 ("never silently resolved").
2. **Gating for Alert Intelligence.** In Alert Intelligence, resolution backed
   by the inventory changes `resource_id`, and so changes groups and group
   IDs. It is therefore a separate, gated step:
   - existing output must be byte-identical with the inventory absent
     (AC-MI-1);
   - the inventory snapshot hash is cited on every resolution it drives;
   - one IP mapping to two components in a country is ambiguous, so it stays
     unmapped (UNKNOWN), never guessed.
3. **No CI ID in the dataset (MQ-8).** The inventory only proposes catalogue
   values, and the catalogue holds them (RBI §4.1).

### 2.5 Longer links along a documented flow (BQ-33): assessment

**What actually splits today.** Alerting endpoints more than 2 catalogue hops
apart with **no alerting component between them**. That means two or more
consecutive silent layers. Example: gateway and storage alert, while the
transfer service and the database are silent, which is 3 hops. One silent
layer is already bridged (§1).

**Option VA-13: a flow link.** Two eligible episodes inside the window that
have no link today may link if all of these hold:
- **(a)** both are in the scope of one flow `F` that is the known affected
  function of at least one of them (§2.2 order 1 or 2);
- **(b)** a directed path of at most `flow_max_hops` exists (default 4,
  configurable), and every edge is DOCUMENTED and flow-consistent with `F`;
- **(c)** **no silent intermediate has positive evidence of health in the
  window.** A healthy heartbeat or a recovery breaks the chain.

The link is labelled: "flow link via silent xa-vd-xfer01, xa-vd-db01 (state
UNKNOWN), FL-XA-VMB-TRANSFER". Each silent intermediate gets an M2-style
line. 2 hops stay the limit everywhere else.

| For | Against |
|---|---|
| One incident stays one situation when middle layers have no monitoring. These are often exactly the blind spots use case B looks for. | A long flow can tie together two unrelated, coincidental problems. The 10 min window and condition (c) limit this, but do not remove it. |
| It uses only DOCUMENTED knowledge; nothing is invented (DM-9 holds). | It is a decision change: situations, the recommendation scope and review tiers can change. |
| It is deterministic, and easy to explain ("same documented transfer flow"). | It depends on flow quality; a wrong flow document creates wrong links. |

**Recommendation:**
- Accept VA-13 as a candidate, **default off**, bundled with VA-2. Both need
  flows, and both pass the same gate: ADR-010 amendment, harness precision no
  worse, Lara's unseen cases including the §4.5 variant, and Owner approval.
- Until then, the split case shows a NEEDS DEVELOPMENT display line in the
  second situation: "same documented flow as situation S-…, linked only
  through silent components; not merged".
- BA DM-3's "at most 2 hops" stays true until the Owner approves VA-13.

---

## 3. Gaps per use case

The IDs VA-n are local to this note. The smallest additions are listed.

### A. Cross-layer correlation

| Output | Status | Tier | Smallest addition |
|---|---|---|---|
| Related alerts across layers | IMPLEMENTED | T1 | — |
| Dependency paths, function-relevant | Paths IMPLEMENTED; function scope NEEDS DEVELOPMENT | T1 | K-2 flows; VA-1, then VA-2; VA-13 for silent layers |
| Ranked causes with evidence | IMPLEMENTED | T1 | — |
| Upstream and downstream impact | IMPLEMENTED (impact path, INFERRED; customer impact evidence-gated) | T1 | Flow and service names (K-2) |
| Shared infrastructure | PARTLY: only within one situation | T1 | **VA-4:** a note when concurrent situations share a provider, display only |
| Exclusion reasons for concurrent alerts | NEEDS DEVELOPMENT | T1 | **VA-5:** list each concurrent situation and unmapped alert in the window, with the reason "no dependency path within 2 hops (catalogue vN)", "unmapped" or "off the affected flow" (VA-2) |
| Investigation steps | NEEDS DEVELOPMENT | T1, then T2/T4 | **BA IS-1** first; then dictionary `recommended_actions` (KB P1); then runbooks with retrieval (KB P3); SLM wording later (T4) |
| Missing evidence, confidence | IMPLEMENTED | T1 | **VA-3:** proposed M12, a mapped component with no relationships (MISSING) |
| Application profile | NEEDS DEVELOPMENT | T1 | **VA-12:** a view of catalogue facts for one application, each citing source and version; gaps read "Not in supplied knowledge" (DM-1) |
| Discovering relationships | NEEDS DEVELOPMENT (T2), then FUTURE AI (T4) | T2, T4 | **VA-6:** INFERRED proposals only (§2.3) |

### B. Monitoring Intelligence

| Need | Status | Tier | Addition |
|---|---|---|---|
| Checks MC-1 to MC-15 | NEEDS DEVELOPMENT (M-P1, M-P1b, M-P2) | T1/T2 | MI §2 |
| Confirmed gap vs missing knowledge vs insufficient evidence | NEEDS DEVELOPMENT | T1 | BA §3 `assessment_class`, adopted. CONFIRMED GAP additionally requires the component to have DOCUMENTED relationships; otherwise it is MISSING KNOWLEDGE. |
| At incident time | IMPLEMENTED (M2 unmonitored or silent provider; M3 source not reporting) | T1 | — |
| AI discovery | FUTURE AI | T2/T3 | MI AD-1 to AD-8 |

### C. Noise reduction

| Category (BA §4) | Status | Tier | Addition |
|---|---|---|---|
| Duplicate, including across sources | IMPLEMENTED | T1 | — |
| Repetitive | IMPLEMENTED within the shift (episodes, PI-1); multi-day NEEDS DEVELOPMENT (O-2) | T1/T2 | — |
| Flapping | IMPLEMENTED | T1 | — |
| Cascading | IMPLEMENTED (situations; "probable symptom" role) | T1 | Function scope (VA-2) |
| Summary line | NEEDS DEVELOPMENT | T1 | **VA-7** = BA C8: "n problem alerts → g groups → s situations" plus category counts, from `metrics.py` |
| Potentially non-actionable | Counts: NEEDS DEVELOPMENT (T2, over archive and approved feedback). Learned model: FUTURE AI (T3) | T2, T3 | **VA-10:** an INFERRED context line only. Never on CRITICAL. Byte-identical decisions (BA AC-C2). |

Noise reduction never hides, suppresses or delays an alert. It never changes
Rules 1–4 or the SD-10 limits.

---

## 4. Demonstration: synthetic Mobile Banking funds-transfer incident

### 4.0 Build note

- **Location.** Scratch fixture only, outside `src/`, for example
  `/tmp/claude-0/s/147304120023/scratchpad/vd/`. Do not commit it.
- **Formats.** Same as `src/cmon/scenarios/mobile_banking/` and
  `variants/XA-catalogue-v2.json`. Country XA; prefix `xa-vd-`;
  `as_of` = 2026-11-17T09:20:00Z.
- **The catalogue parser rejects unknown keys** (`src/cmon/reference.py:117`–`128`).
  The files the engine reads therefore contain **only today's fields**.
- **Files for the engine today:**
  - `catalogue.json`;
  - `dictionaries/DICT-XA-VMB.json`;
  - `sources.json`;
  - `alerts.json`;
  - `heartbeats.json`.
- **Files for proposed features** (NEEDS DEVELOPMENT; not read by today's
  engine):
  - `flows.json`;
  - `defined_alerts.json`;
  - `inventory.json`;
  - `location_mapping.json` (its two edges are *also* in `catalogue.json` as
    DOCUMENTED `runs_on`);
  - `history.json`;
  - `cmon_dictionary.json`.

### 4.1 Knowledge sources

**Applications.**

| ID | Name | Criticality | Customer-facing | Dictionary | Impact field |
|---|---|---|---|---|---|
| APP-XA-VMB | Mobile Banking (synthetic) | TIER1 | true | DICT-XA-VMB | `business_txn_failure_rate` gt 5 |
| APP-XA-VCRM | CRM (synthetic) | TIER3 | false | null | none |

**Services:** BS-XA-VTRANSFER "Funds transfer" and BS-XA-VSTMT "View
statement" (both VMB); BS-XA-VCRM "Customer records".

**Components (15).** All are in XA-DC1. `owner_team` and `oncall_ref` are set
on every component. Storage components belong to the "XA Storage Team". The
`name` field carries the dictionary description.

| resource_id | Category | Role | Applications | `monitored_by` | Name |
|---|---|---|---|---|---|
| xa-vd-gw01 | application | api_gateway | VMB | apm | Mobile API gateway |
| xa-vd-auth01 | application | microservice | VMB | apm | Authentication service |
| xa-vd-xfer01 | application | microservice | VMB | apm | Funds transfer service |
| xa-vd-stmt01 | application | microservice | VMB | apm | Statement service |
| xa-vd-fraud01 | application | microservice | VMB | apm | Fraud screening for transfers |
| xa-vd-mq01 | middleware | message_queue | VMB | mq-mon | Transfer outbound queue |
| xa-vd-db01 | database | database | VMB | db-mon, apm | Transfers database |
| xa-vd-db02 | database | database | VMB | db-mon | Statements database |
| xa-vd-vm01 | server | os_host | VMB | infra-mon | Application VM |
| xa-vd-hci01 | server | other (`hci_cluster` later) | VMB, VCRM | *(empty)* | HCI cluster XA-HCI-A |
| xa-vd-stor01 | storage | storage_array | VMB | stor-mon | Array for transfers |
| xa-vd-stor02 | storage | storage_array | VMB | stor-mon | Array for statements |
| xa-vd-sw01 | network | network_switch | VMB | net-mon | Top-of-rack switch |
| xa-vd-crm01 | application | microservice | VCRM | apm | CRM service |
| xa-vd-crmvm01 | server | os_host | VCRM | infra-mon | CRM VM |

**Dependencies (15, DOCUMENTED, consumer → provider).**
- gw01 calls auth01, xfer01 and stmt01.
- xfer01 stores_in db01; xfer01 publishes_to mq01.
- stmt01 stores_in db02.
- db01 uses_storage stor01; db02 uses_storage stor02.
- auth01, xfer01 and stmt01 each runs_on vm01.
- vm01 routes_via sw01; vm01 runs_on hci01 (location mapping).
- crm01 runs_on crmvm01; crmvm01 runs_on hci01 (location mapping; **the
  shared HCI**).

**Deliberate knowledge gap.** `xa-vd-fraud01` has **no edges**. It is listed
in the Application Dictionary but absent from the architecture document.

**Flows** (`flows.json`):
- `FL-XA-VMB-TRANSFER` as in §2.2.
- `FL-XA-VMB-STATEMENT`: entry gw01, operation "GET /v1/statements"; steps
  gw01→auth01, gw01→stmt01, stmt01→db02.

**Condition dictionary DICT-XA-VMB:**

| Condition | Match tokens | Class | Cause hint |
|---|---|---|---|
| COND-VMB-STOR-LAT | volume write latency | performance | cause |
| COND-VMB-DB-SLOW | slow queries | performance | neutral |
| COND-VMB-TIMEOUT | timeout | availability | symptom |
| COND-VMB-5XX | 5xx error rate | availability | symptom |

**Sources** (`sources.json`): apm, db-mon, mq-mon, infra-mon, stor-mon and
net-mon, each with `expected_reporting_interval` 15 min. With these values no
M3 line is expected.

**Heartbeats.**
- Healthy at 09:10:00 for `xa-vd-auth01` (apm) and `xa-vd-db02` (db-mon).
- **None** for `xa-vd-vm01`, which is deliberate (M2).

**Defined Alerts XA-DA-V1** (Monitoring Intelligence only; every tool export
is approved as complete):

| ID | Source | Target | Check | Threshold | Severity |
|---|---|---|---|---|---|
| DA-V01 | stor-mon | stor01 | write latency | > 40 ms for 2 min | MAJOR |
| DA-V02 | db-mon | db01 | slow queries | > 50 per min | MAJOR |
| DA-V03 | apm | gw01 | 5xx rate per operation | > 5 % for 1 min | CRITICAL |
| DA-V04 | apm | xfer01 | timeout | ≥ 3 per min | CRITICAL |
| DA-V05 | mq-mon | mq01 | queue depth | > 500 | WARNING |
| DA-V06 | infra-mon | crmvm01 | CPU | > 85 % for **1 min** | WARNING |
| DA-V07 | infra-mon | vm01 | CPU | > 90 % for 5 min | MAJOR |
| DA-V08 to DA-V13 | | | One availability check each on stmt01, db02, stor02, sw01, auth01 and crm01 | | |

**No definition** targets `hci01` (the blind spot) or `fraud01` (the
knowledge gap).

**Inventory identity view** (`inventory.json`; EOL columns are not read):

| Record | Hostname | IP | Type | Environment | Status | Referenced by |
|---|---|---|---|---|---|---|
| CI-0101 | xavdvm01.xa.example | 192.0.2.11 | VM | production | in service | vm01 |
| CI-0102 | xavdcrmvm01.xa.example | 192.0.2.12 | VM | production | in service | crmvm01 |
| CI-0201 | xahcia.xa.example | 198.51.100.20 | HCI cluster | production | in service | hci01 |
| CI-0301 | xavdstor01.xa.example | 203.0.113.31 | storage | production | in service | stor01 |
| CI-0302 | xavdstor02.xa.example | 203.0.113.32 | storage | production | in service | stor02 |
| CI-0401 | xavdsw01.xa.example | 198.51.100.41 | network | production | in service | sw01 |
| CI-0107 | xavdcache07.xa.example | 192.0.2.17 | VM | production | in service | **none** |

**History** (`history.json`; archive input for VA-10, **not** fed to the shift
run).
- 24 alerts, VH-01 to VH-24, from 2026-11-03 to 2026-11-14, one day each.
- Each day: at 14:00:00 a `mq01` / mq-mon / middleware / warning PROBLEM,
  "Queue depth high XFER.OUT"; at 14:08:00 an OK, "Queue depth normal
  XFER.OUT".
- The empty ledger means no CALL was ever recorded.

**CMON Dictionary excerpt** (optional): tool P1–P4 → CRITICAL, MAJOR,
WARNING, INFO; `node` → `resource_id`; "XFER" = funds transfer.

### 4.2 Alert timeline (26 alerts, 2026-11-17, UTC)

Severities are lowercase. Recoveries have state `OK` and severity `info`.
Attribute values are strings. VD-08 to VD-12 copy VD-07's title and
`operation` exactly.

| ID | Time | resource_id | Source | Category | Severity | Title | State / attributes |
|---|---|---|---|---|---|---|---|
| VD-01 | 09:00:00 | xa-vd-stor01 | stor-mon | storage | major | Volume write latency high vol-vd-01 48 ms | PROBLEM |
| VD-02 | 09:01:30 | xa-vd-db01 | db-mon | database | major | Slow queries on transfers database | PROBLEM |
| VD-03 | 09:01:50 | xa-vd-db01 | apm | database | major | Slow queries on transfers database | PROBLEM |
| VD-04 | 09:02:00 | xa-vd-xfer01 | apm | application | critical | Transfer service timeout calling database | PROBLEM |
| VD-05 | 09:02:30 | xa-vd-crm01 | apm | application | warning | CRM login latency high | PROBLEM |
| VD-06 | 09:02:45 | **192.0.2.17** | infra-mon | server | major | Host memory high | PROBLEM |
| VD-07 | 09:03:00 | xa-vd-gw01 | apm | application | critical | POST /v1/transfers 5xx error rate high | PROBLEM; `operation`="POST /v1/transfers", `business_txn_failure_rate`="14" |
| VD-08 to VD-12 | 09:04:00 to 09:08:00, one per minute | xa-vd-gw01 | apm | application | critical | (as VD-07) | rates "15", "16", "15", "14", "13" |
| VD-13 | 09:03:30 | xa-vd-fraud01 | apm | application | major | Fraud screening response time high | PROBLEM |
| VD-14 | 09:04:00 | xa-vd-mq01 | mq-mon | middleware | warning | Queue depth high XFER.OUT | PROBLEM |
| VD-15 | 09:05:00 | xa-vd-stmt01 | apm | application | warning | Statement generation slow | PROBLEM; `operation`="GET /v1/statements" |
| VD-16 | 09:06:00 | xa-vd-stor01 | stor-mon | storage | major | Volume write latency high vol-vd-01 52 ms | PROBLEM |
| VD-17, VD-19, VD-21, VD-23 | 08:40, 08:50, 09:00, 09:10 | xa-vd-crmvm01 | infra-mon | server | warning | CPU utilisation high | PROBLEM |
| VD-18, VD-20, VD-22, VD-24 | 08:45, 08:55, 09:05, 09:15 | xa-vd-crmvm01 | infra-mon | server | info | CPU utilisation normal | OK |
| VD-25 | 09:12:00 | xa-vd-mq01 | mq-mon | middleware | info | Queue depth normal XFER.OUT | OK |
| VD-26 | 09:14:00 | xa-vd-stor01 | stor-mon | storage | info | Volume write latency normal vol-vd-01 | OK |

### 4.3 Hand-worked result of today's engine (for Lara's key; confirm by run)

**Counts:**
- **20 problem alerts** form **14 problem groups**:
  - stor01: 2 groups, because VD-16 is 6 min after its anchor;
  - gw01: 1 group of 6, because VD-12 is exactly 5 min after VD-07 and the
    window check is "≤ 5 min";
  - db01: 1 group from 2 sources;
  - crmvm01: 4 groups;
  - one group each for xfer01, crm01, 192.0.2.17, fraud01, mq01 and stmt01.
- **6 recovery alerts** form 6 recovery groups, each linked.
- **10 episodes.**

**Situations:**

| Situation | Members | Why |
|---|---|---|
| **S1** | stor01, db01, xfer01, gw01, mq01, **stmt01** | DOCUMENTED paths of 2 hops or fewer. stmt01 joins via gw01 → stmt01: **function-agnostic** |
| S2 | crm01, crmvm01 | crm01 → crmvm01. hci01 is silent, so not merged with S1 (sibling rule) |
| S3 | fraud01 alone | No edges |
| S4 | 192.0.2.17 alone | Unmapped (ineligible) |

**S1 ranking**, from `src/cmon/correlation.py:410`–`414` and `:489`–`563`:

| Rank | Candidate | F1 | F2 | F3 | F4 | F5 | F6 | F7 | Score | Role |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **xa-vd-stor01** | +3 | +3 (db01, xfer01, gw01) | +2 | +1 | 0 | 0 | 0 | **9** | Leading |
| 2 | xa-vd-db01 | 0 | +2 | 0 | 0 | +1 | 0 | 0 | 3 | Probable symptom |
| 3 | xa-vd-mq01 | +3 | +2 | 0 | 0 (M7) | 0 | 0 | −2 (xfer01 is 2 min earlier) | 3 | Alternative (F1 > 0) |
| 4 | xa-vd-stmt01 | +3 | +1 | 0 | 0 (M7) | 0 | 0 | −2 | 2 | Alternative (F1 > 0) |
| 5 | xa-vd-xfer01 | 0 | +1 | 0 | −1 | 0 | +1 | 0 | 1 | Probable symptom |
| 6 | xa-vd-gw01 | 0 | 0 | 0 | −1 | 0 | +1 | 0 | 0 | Probable symptom |

- db01 ranks above mq01 because its first problem is earlier.
- **Confidence: moderate, "check the alternatives".** The margin is 6, but
  the concurrent unmapped VD-06 adds conflict C12 to the leading candidate
  (`src/cmon/correlation.py:693`–`697`), so the "strong" wording does not
  apply. This is a useful honest outcome to show.

**M-items:**
- S1:
  - M1 for VD-06;
  - M2 "xa-vd-vm01, a direct provider of xa-vd-xfer01, has no alert or
    heartbeat…";
  - M7 for mq01 and stmt01;
  - M5 as the policy dictates.
- S2:
  - **M2 "xa-vd-hci01, a direct provider of xa-vd-crmvm01, is not monitored
    (monitored_by is empty…)"**;
  - M8 (CRM has no dictionary);
  - M1 for VD-06.

**Recommendations:**
- S1: **CALL** (Rule 1). Customer impact OBSERVED: 14 > 5 (VD-07).
- S2, S3 and S4: MONITOR (Rule 3).

### 4.4 Expected output per BA demonstration criterion

| DM | Expected output line(s) | Delivery label | Needed |
|---|---|---|---|
| **DM-1** | "Mobile Banking (APP-XA-VMB), TIER1, customer-facing, XA Mobile App Support [catalogue vN]". Functions: Funds transfer, View statement [catalogue vN]. Components by layer (API, microservice, middleware, database, server, hosting, storage, network) [catalogue vN; location mapping vN]. "Purpose: Not in supplied knowledge". | Affected applications and criticality: IMPLEMENTED. Profile by layer: NEEDS DEVELOPMENT | VA-12 |
| **DM-2** | "Affected function: Funds transfer (operation POST /v1/transfers on VD-07, OBSERVED)". Path: gw01 -[calls]-> xfer01 -[stores_in]-> db01 -[uses_storage]-> stor01; xfer01 -[publishes_to]-> mq01; every edge DOCUMENTED. Without `flows.json`: "function scope unknown; dependency topology used". | Link paths with catalogue version: IMPLEMENTED. Function and status marks: NEEDS DEVELOPMENT | K-2, K-3, VA-1 |
| **DM-3** | S1 spans 4 layers (storage, database, application, middleware) and 4 sources (stor-mon, db-mon, apm, mq-mon). Each link shows path and timing. **Membership today:** stor01, db01, xfer01, gw01, mq01, stmt01. **Under VA-2:** stmt01 removed. | IMPLEMENTED (today's set); NEEDS DEVELOPMENT (VA-2 set) | Lara's key carries both sets |
| **DM-4** | Separate situations with reasons:<br>- CRM S2: "no dependency path within 2 hops; shares xa-vd-hci01, which is unmonitored, state UNKNOWN; not linked on an unobserved component";<br>- 192.0.2.17: "unmapped";<br>- fraud01: "no DOCUMENTED relationships" (see DM-9);<br>- under VA-2, stmt01: "Mobile Banking, flow FL-XA-VMB-STATEMENT, off the affected transfer flow". | Separation: IMPLEMENTED. Reasons and shared-HCI note: NEEDS DEVELOPMENT. stmt01 exclusion: NEEDS DEVELOPMENT | VA-5, VA-4, VA-2. **Note for Lara:** today S1 contains stmt01, so "0 unrelated alerts in the situation" holds only for the VA-2 key. |
| **DM-5** | Headed "INFERRED, not a verified cause". stor01 is rank 1 with 9 points and its F1–F7 evidence. Alternatives mq01 and stmt01 come with why-not lines and "what would change it". | IMPLEMENTED | — |
| **DM-6** | **CONFIRMED GAP**, confidence HIGH, MC-2 on **xa-vd-hci01**:<br>- *Evidence:* inventory CI-0201 in service and production; all tool exports in XA-DA-V1 approved complete; no enabled definition targets it; `monitored_by` empty.<br>- *Business impact:* hosts vm01 on the TIER1 transfer flow and is shared with CRM.<br>- *Missing information:* none for this check.<br>- *Recommended enhancement:* "consider cluster and node health checks; no configuration changed".<br>**MISSING KNOWLEDGE** on **xa-vd-fraud01**: "no DOCUMENTED relationships; importance cannot be assessed". Routed to the knowledge owner.<br>**INSUFFICIENT EVIDENCE** on DA-V06: "4 cycles in one shift; MC-6 needs its minimum window; re-assess on first-alert date plus that window". | At incident time, M2 on hci01 (S2) and vm01 (S1): IMPLEMENTED. Findings with `assessment_class`: NEEDS DEVELOPMENT | M-P1, M-P1b, M-P2; BA §3 |
| **DM-7** | "20 problem alerts → 14 groups → 4 situations".<br>- Duplicate: 6 alerts absorbed (5 gw01, 1 db01 cross-source).<br>- Repetitive: 1 (stor01, second group in the same episode).<br>- Flapping: 1 episode (crmvm01, 4 cycles).<br>- Cascading: 3 components (db01, xfer01, gw01; 9 problem alerts) explained by stor01.<br>Non-actionable: "mq01 queue depth WARNING: 12 of 12 earlier episodes recovered within 8 min with no CALL (VH-01 to VH-24); context only". S1 is still Rule 1 CALL. | Grouping, flapping, cascade, CALL: IMPLEMENTED. Summary line: NEEDS DEVELOPMENT. Non-actionable counts: NEEDS DEVELOPMENT (T2). Learned version: FUTURE AI | VA-7; VA-10; BA AC-C2 byte-identity |
| **DM-8** | R9.11 headings; one label per statement. **Next checks (IS-1):**<br>1. Contact the XA Storage Team (owner of stor01) with VD-01 and VD-16.<br>2. Separate stor01 from mq01 and stmt01: check whether mq01 depth follows the transfer timeouts.<br>3. Resolve the M-items: vm01 silent, VD-06 unmapped, fraud01 unrelated by documents.<br>Monitoring recommendations ordered by class. Nothing is applied. | Report, labels, contacts, impact: IMPLEMENTED. IS-1 list and MI recommendations: NEEDS DEVELOPMENT | IS-1; MI |
| **DM-9** | **Unmapped IP:** "VD-06 on 192.0.2.17 (not in the catalogue) could be relevant; it can be neither linked nor ruled out" (M1). With inventory: "known asset CI-0107, mapped to no application (MC-14, MISSING KNOWLEDGE)".<br>**Component missing from the architecture:** "xa-vd-fraud01 alerted at 09:03:30 but has no DOCUMENTED relationships; cannot be linked or ruled out" (M12, MISSING).<br>**Undocumented co-occurring pair:** "Suggested relationship P-0001 xa-vd-xfer01 → xa-vd-fraud01, **for validation, not used**. Evidence: co-occurred within 90 s (VD-04, VD-13); the name mentions transfers." **0 invented edges:** every link edge in S1 is DOCUMENTED. | M1: IMPLEMENTED. MC-14 and M12: NEEDS DEVELOPMENT. Proposal from co-occurrence and name: NEEDS DEVELOPMENT (T2). From architecture text: FUTURE AI (T4) | MC-14; VA-3; VA-6 |
| **DM-G** | Shuffled `alerts.json` gives identical groups, IDs, situations and ranking. No network. Every line carries a delivery label. | Determinism and no network: IMPLEMENTED. Labels: NEEDS DEVELOPMENT (demonstration rendering) | — |

### 4.5 Variant VD-V1, for BQ-33

Remove VD-02, VD-03 and VD-04, so the database and transfer service are
silent.

| | Today | With VA-13 (if approved) |
|---|---|---|
| Situations | {gw01, mq01, stmt01} and {stor01}. gw01 → stor01 is 3 hops. | {gw01, mq01, stmt01, stor01}, joined by the labelled flow link via silent xfer01 and db01. stmt01 then leaves under VA-2. |
| Lines | M2 lines for silent providers | "flow link via silent xa-vd-xfer01, xa-vd-db01 (state UNKNOWN), FL-XA-VMB-TRANSFER" |
| Negative control | — | Add a healthy heartbeat for db01 at 09:05: **no flow link** (condition c) |

---

## 5. Questions for the Owner

1. **Flow scoping (VA-2) and flow links (VA-13).** Approve display first
   (VA-1), with both decision changes considered together after the harness
   and Lara's gate, through an ADR-010 amendment, and VA-13 default off?
   *Recommended: yes.*
2. **Function identification.** Can the gateway or APM tools send the
   operation or endpoint on each alert? Without it, CMON falls back to the
   single-flow rule or to topology, and excludes nothing. *Recommended: ask
   in connector scoping (PR-05).*
3. **Hostname and IP home (BQ-29).** Approve the inventory as home with the
   three conditions in §2.4, with resolution backed by the inventory in
   Alert Intelligence as a separate gated step? *Recommended: yes.*
4. **Location mapping roles (BQ-31).** Add `hci_cluster` and `power_host` as
   optional role values, with hosting as DOCUMENTED edges? *Recommended:
   yes.*
5. **Demonstration.** Approve §4 as the pre-approval demonstration:
   IMPLEMENTED lines from Lara's run on the scratch fixture, and the rest
   shown as design mocks labelled NEEDS DEVELOPMENT or FUTURE AI?
   *Recommended: yes.*

*Adam (Lead AI Architect), 2026-12-23. Assessment and demonstration design
only. If it isn't in an ADR, it wasn't decided.*
