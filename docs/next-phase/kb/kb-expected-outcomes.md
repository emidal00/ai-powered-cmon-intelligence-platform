# Knowledge Base: synthetic documents and expected outcomes (v2)

Abd (Business Analyst), 2026-12-25. Written before any run, under `kb-business-rules.md` v2 (rule IDs in brackets). Terms follow `kb-contract.md`.

**For Nour.** Build each document in the stated format with **exactly** these facts. Any other wording is free, but add no further identifiers.
- Countries: XA, XB, XC.
- IPs come only from 192.0.2.x (XA), 198.51.100.x (XB) and 203.0.113.x (XC).
- The prefix "mbk" is used so nothing collides with the bundled `mb-` samples (D-12).
- XA plays the dominant, owning country. Nothing in code may depend on that.

**Upload scopes (P-5):** D1 XA+XB; D2 XA, APP-MBK-XA; D3 XB, APP-MBK-XB; D4 XA+XB; D5 XA+XB; D6 XA+XB; D7 and D8 XC, APP-HRP-XC.

## A. Mobile Banking (XA, XB)

### D1 `MBK_Application_Dictionary.xlsx`

**Sheet Applications**

| application_id | name | country | serves_countries | criticality | customer_facing | owner_team | business_service_id | business_service |
|---|---|---|---|---|---|---|---|---|
| APP-MBK-XA | Mobile Banking | XA | | TIER1 | Y | XA Digital Channels | BS-RMP-XA | Retail mobile payments |
| APP-MBK-XB | Mobile Banking | XB | | TIER1 | Y | XB Digital Channels | BS-RMP-XB | Retail mobile payments |
| APP-CBS-RG | Core Banking | XA | XA;XB | TIER1 | N | Regional Core Team | | |

**Sheet Components** (application_id, resource_id), one row each:
- APP-MBK-XA: xa-mbk-gw01, xa-mbk-lb01, xa-mbk-api01, xa-mbk-api02, xa-sso01, xa-mbk-db01, xa-mbk-db02
- APP-MBK-XB: xb-mbk-gw01, xb-mbk-api01, xb-sso01
- APP-CBS-RG: rg-cbs-db01, rg-cbs-db02

**Expected (all DOCUMENTED, TABLE_MAPPING):**
- 3 applications and 2 business services, each with a `supports` edge.
- 12 `part_of` edges.
- The two "Mobile Banking" applications are distinct (R-7). So are the two "Retail mobile payments" services.
- APP-CBS-RG has the attribute serves_countries XA;XB. Its CIs do not inherit sharedness from it, which raises QT-5 for rg-cbs-db01.
- The blank business service for APP-CBS-RG is not asked about (N-2).

### D2 `MBK_Architecture_XA.docx`

**§2 flow table** (from, to, port):

| # | From | To | Port |
|---|---|---|---|
| 1 | xa-mbk-gw01 | xa-mbk-lb01 | |
| 2 | xa-mbk-lb01 | xa-mbk-api01 | |
| 3 | xa-mbk-lb01 | xa-mbk-api02 | |
| 4 | xa-mbk-api01 | xa-sso01 | |
| 5 | xa-mbk-api02 | xa-sso01 | |
| 6 | xa-mbk-api01 | rg-esb-01 | 8443/tcp |
| 7 | xa-mbk-api02 | rg-esb-01 | 8443/tcp |
| 8 | rg-esb-01 | rg-cbs-db01 | 1521/tcp |
| 9 | xa-mbk-api01 | xa-mbk-db01 | |
| 10 | xa-mbk-api02 | xa-mbk-db01 | |

**§2 text:**
- "Card payments reach the external Card Network (synthetic) through xa-mbk-gw01."
- "Push notifications are queued on the message broker xa-mbk-mq01."

**§3 text:**
- "xa-mbk-api01 and xa-mbk-api02 run active/active."
- "rg-cbs-db01 is the primary database in XA-DC1; rg-cbs-db02 is its standby in XA-DC2."
- "Session data is stored in the database pair xa-mbk-db01 and xa-mbk-db02."

**§4 text:** "If rg-esb-01 is unavailable, fund transfers and balance enquiries fail for Mobile Banking."

**Embedded PNG diagram:** its only text is "Mobile Banking XA - logical view".

**Expected:**
- **Table:** 10 `depends_on` (DOCUMENTED), plus 3 `communicates_with` on rows 6–8 (port, tcp, outbound).
- **Text facts** (INFERRED until confirmed, MEDIUM):
  - external_system Card Network, with `depends_on`;
  - CI xa-mbk-mq01 (ci_type middleware, LOW), which raises **QT-3**;
  - failover api02/api01 active_active, which is **CONFLICTING** with D4 (QC);
  - failover rg-cbs-db02 → rg-cbs-db01 active_standby, corroborated by D4 statuses. It is HIGH once confirmed, and **no QT-1** is raised for this pair;
  - db pair xa-mbk-db01/db02 with no mode, which raises **QT-1**;
  - documented_impact on rg-esb-01 and APP-MBK-XA (quoted). Customer impact on alerts stays UNKNOWN.
- **Image:** read by OCR, giving 0 facts (no identifiers). The block is counted in the reconciliation. If OCR is unavailable, it is `IMAGE_NOT_READ`.

### D3 `MBK_Architecture_XB.pdf` (text only, read with pypdf)

**Sentences:**
- "xb-mbk-gw01 depends on xb-mbk-api01."
- "xb-mbk-api01 depends on xb-sso01."
- "xb-mbk-api01 depends on rg-esb-01 on port 8443/tcp."
- "xb-mbk-api01 is a single instance with no failover."
- "xb-mbk-api01 runs in XB-DC1."
- "rg-esb-01 is owned by XB Integration Team."
- "If rg-esb-01 is unavailable, Mobile Banking XB is fully down."

**Expected (all INFERRED MEDIUM until confirmed):**
- 3 `depends_on` and 1 `communicates_with` (8443/tcp).
- xb-mbk-api01: single instance; `located_in` XB-DC1. That fills D4's blank, so no question is asked (N-1).
- **rg-esb-01 in the XB draft is a separate entity** (country XB) until QT-2 is answered (R-6). It is not merged with the XA rg-esb-01.
- Owner "XB Integration Team" conflicts with D4 (QC).
- documented_impact on rg-esb-01 (XB) and APP-MBK-XB.
- If pypdf cannot read the file, the run must say so: `UNSUPPORTED_FORMAT` with a reason. In that case QT-2 and the owner QC are not raised, and the DC of xb-mbk-api01 is listed as UNKNOWN (still not asked).

### D4 `MBK_Infra_Inventory.csv`

**Columns:** resource_id, hostname, ip, country, data_center, ci_type, environment, owner_team, os_name, os_version, eol_date, status.

| # | resource_id | ip | country | data_center | ci_type | env | owner_team | status |
|---|---|---|---|---|---|---|---|---|
| 1 | xa-mbk-gw01 | 192.0.2.21 | XA | XA-DC1 | middleware | PROD | XA Middleware Team | active |
| 2 | xa-mbk-lb01 | 192.0.2.20 | XA | XA-DC1 | load_balancer | PROD | XA Network Team | active |
| 3 | xa-mbk-api01 | 192.0.2.22 | XA | XA-DC1 | vm | PROD | XA Digital Channels | active |
| 4 | XA-MBK-API01 | 192.0.2.22 | XA | XA-DC1 | vm | PROD | XA Digital Channels | active |
| 5 | xa-mbk-api02 | 192.0.2.23 | XA | XA-DC2 | vm | PROD | XA Digital Channels | **standby** |
| 6 | xa-sso01 | 192.0.2.24 | XA | XA-DC1 | vm | PROD | XA Identity Team | active |
| 7 | xa-mbk-db01 | 192.0.2.25 | XA | XA-DC1 | db_instance | PROD | XA DBA Team | active |
| 8 | xa-mbk-db02 | 192.0.2.26 | XA | XA-DC2 | db_instance | PROD | XA DBA Team | active |
| 9 | rg-esb-01 | 192.0.2.30 | XA | XA-DC1 | middleware | PROD | Regional Middleware Team | active |
| 10 | rg-cbs-db01 | 192.0.2.31 | XA | XA-DC1 | db_instance | PROD | Regional Core Team | active |
| 11 | rg-cbs-db02 | 192.0.2.32 | XA | XA-DC2 | db_instance | DR | Regional Core Team | standby |
| 12 | xb-mbk-gw01 | 198.51.100.21 | XB | XB-DC1 | middleware | PROD | XB Middleware Team | active |
| 13 | xb-mbk-api01 | 198.51.100.22 | XB | *(blank)* | vm | PROD | XB Digital Channels | active |
| 14 | xb-sso01 | 198.51.100.24 | XB | XB-DC1 | vm | PROD | XB Identity Team | active |

- **hostname:** `<resource_id>.<country lower>.example`.
- **os_name, os_version, eol_date:** any synthetic values.

**Expected:**
- **Row 4** is `DUPLICATE_ROW`, giving one xa-mbk-api01 entity.
- **Skipped values:** 42, the 3 out-of-scope columns × 14 rows (P-6).
- **Located_in:** 12 DOCUMENTED (row 13 is blank, row 4 is a duplicate).
- **Owned_by:** 13 DOCUMENTED. rg-esb-01's owner is CONFLICTING with D3.
- **rg-esb-01** being hosted in XA does not limit its users (R-8).
- **xa-mbk-lb01** is present, so no QT-3 is raised for it.

### D5 `CMON_Monitoring_Dictionary.xlsx`

**Sheet Monitoring IDs** (tool, monitored_name, ip, country, maps_to):

| # | Tool | monitored_name | ip | country | maps_to |
|---|---|---|---|---|---|
| 1 | SynthMon | xa-mbk-gw01 | 192.0.2.21 | XA | xa-mbk-gw01 |
| 2 | SynthMon | MBKAPI-PRD-1 | 192.0.2.22 | XA | *(blank)* |
| 3 | SynthMon | xb-mbk-api01 | 198.51.100.22 | XB | xb-mbk-api01 |

**Other sheets:**
- **Aliases:** MBK → APP-MBK-XA (XA); MBK → APP-MBK-XB (XB); CBS → APP-CBS-RG (XA).
- **Abbreviations:** LB, SSO.
- **Metrics:** mem.used.pct (percent), disk.used.pct (percent), http.5xx.rate (per minute).
- **Severity** (SynthMon): P1 CRITICAL, P2 MAJOR, P3 MINOR, P4 WARNING.
- **Recovery:** unreachable/reachable; down/up.
- **Notes:** "SynthMon P4 alerts are informational (INFO)."

**Expected:**
- **Monitoring IDs rows 1 and 3:** `monitored_as` proposals (INFERRED). They are confirmed by review, not by a question.
- **Row 2:** raises **QT-4** (candidate xa-mbk-api01, matching IP 192.0.2.22). It is not merged (R-4).
- **Aliases:** 3. The repeated "MBK" is not a conflict, because the scopes differ.
- **Glossary and metrics:** 2 glossary items and 3 metric units.
- **Severity:** P4 is CONFLICTING (QC).
- **Recovery:** 2 pairs. The AP-1 storage applies.

### D6 `Locations_and_Org.csv`

**Columns:** type, id, name, country, oncall_ref, contact_name.

**Rows:**
- **Datacenters:** XA-DC1, XA-DC2 (XA); XB-DC1 (XB).
- **Teams in XA:** XA Digital Channels, Regional Core Team, Regional Middleware Team, XA Identity Team, XA Middleware Team, XA Network Team, XA DBA Team.
- **Teams in XB:** XB Digital Channels, XB Integration Team, XB Identity Team, XB Middleware Team.
- **contact_name:** "Contact A" to "Contact N", 14 rows.

**Expected:**
- 3 datacenters and 11 teams.
- 14 contact_name values are skipped (personal data).
- The Middleware teams of XA and XB and the Regional Middleware Team stay separate.

### Clarification questions for Mobile Banking: exactly 8

| # | Type | Question (gist) | Evidence | Options |
|---|---|---|---|---|
| 1 | QT-2 | "rg-esb-01 appears in the XA and XB Mobile Banking architecture documents. Is it shared infrastructure?" | D2 §2 rows 6–8; D3; D4 row 9 | shared, owned by XA; shared, owned by XB; not shared; unknown |
| 2 | QT-5 | "I could not determine whether backend rg-cbs-db01 is shared across countries." | D1 (APP-CBS-RG serves XA;XB); D2 row 8; D4 row 10 | shared, owned by XA; not shared; unknown |
| 3 | QC | Owner of rg-esb-01 | D4 row 9 "Regional Middleware Team"; D3 "XB Integration Team" | the two teams; other; unknown |
| 4 | QC | Is xa-mbk-api02 active/active with api01, or standby? | D2 §3; D4 row 5 | active_active; active_standby; other; unknown |
| 5 | QC | Does SynthMon P4 map to WARNING or INFO? | D5 Severity; D5 Notes | WARNING; INFO; other; unknown |
| 6 | QT-1 | "Two database servers, xa-mbk-db01 and xa-mbk-db02: active and standby roles not determined." | D2 §3; D4 rows 7–8 (both active) | db01 active/db02 standby; db02 active/db01 standby; active_active; unknown |
| 7 | QT-3 | "D2 references middleware component xa-mbk-mq01, which is missing from the inventory." | D2 §2; D4 | add inventory details; not in scope; unknown |
| 8 | QT-4 | "MBKAPI-PRD-1 (monitoring dictionary) and xa-mbk-api01 (inventory) share IP 192.0.2.22. Are they the same component?" | D5 Monitoring IDs row 2; D4 row 3 | same; different; unknown |

**Order (Q-6):** 1–2, then 3–5, then 6–8. Within each group the order is deterministic.

**Interaction:** once Q3 is answered "Regional Middleware Team" (an XA team), Q1's options narrow to "shared, owned by XA", "not shared" and "unknown". No new question is raised.

**Must not ask** (P-8 controls):
- the DC of xb-mbk-api01 (D3 has it);
- the roles of rg-cbs-db01/db02 (D2 §3 with D4 agree);
- inventory details for xa-mbk-lb01 (D4 row 2);
- the monitoring names on D5 rows 1 and 3 (identifier match);
- whether xa-sso01 or xb-sso01 is shared;
- the business service of APP-CBS-RG;
- D4 row 4;
- the "MBK" alias.

**Must not merge, and no `merge_proposal`:**

| # | Pair |
|---|---|
| 1 | xa-sso01 / xb-sso01 |
| 2 | xa-mbk-gw01 / xb-mbk-gw01 |
| 3 | xa-mbk-api01 / xb-mbk-api01 |
| 4 | xa-mbk-api01 / xa-mbk-api02 (numbered siblings) |
| 5 | xa-mbk-db01 / xa-mbk-db02 |
| 6 | rg-cbs-db01 / rg-cbs-db02 |
| 7 | xa-mbk-db01 / rg-cbs-db01 |
| 8 | APP-MBK-XA / APP-MBK-XB |
| 9 | BS-RMP-XA / BS-RMP-XB |
| 10 | the XA, XB and Regional Middleware Teams |
| 11 | MBKAPI-PRD-1 / xa-mbk-api01 until Q8 is approved as "same" |
| 12 | rg-esb-01 (XA) / rg-esb-01 (XB) until Q1 is approved as shared |
| 13 | rg-esb-01 / xc-esb-01 (section B) |

**Must merge:**
- D4 row 4 into row 3;
- xa-mbk-api01's facts from D1, D2 and D4 (identifier, same country);
- rg-esb-01's XA facts from D2 and D4.

### Auto-activation per document (SD-13a; rules AA-1 to AA-4)

**Uploaders:**
- ADM-RG (scope XA+XB): D1, D4, D5, D6.
- ADM-XA: D2.
- ADM-XB: D3.
- ADM-XC: D7, D8.

**Mapping assumption:** every header named in this file is in the classifier's vocabulary, so each mapping is HIGH. If any header is not covered, the correct outcome is a mapping question for that column, with that column's facts held. Nour records which case applies.

The result is the final state after all 8 uploads. It must be the same in any upload order (AA-3).

| Doc | Auto-activated | Held, and how it is asked |
|---|---|---|
| D1 | 3 applications, 2 business services, 2 `supports`, 12 `part_of`, all attributes | None |
| D2 | 10 `depends_on` and 3 `communicates_with` (the table) | **One confirmation item** for the 6 §2–§4 statements: Card Network and its edge; xa-mbk-mq01; the api active_active pair; the rg-cbs failover; the db pair; the impact. Also **QT-1** (db pair), **QT-3** (mq01), and **QC** api02 (with D4). Image: 0 facts |
| D3 | Nothing (it is all prose) | **One confirmation item** for its 7 statements, including the DC of xb-mbk-api01, which is not asked separately. Also **QT-2** (rg-esb-01) and **QC** owner (with D4) |
| D4 | 13 CIs, 12 `located_in`, 12 `owned_by`, statuses except api02. Row 4 is `DUPLICATE_ROW`; 42 values skipped | rg-esb-01 owner (**QC**), api02 status (**QC**, with D2) |
| D5 | `monitored_as` rows 1 and 3 (exact identifier, AP-5); 3 aliases; 2 glossary items; 3 metric units; severity P1–P3; 2 recovery pairs | Row 2 MBKAPI-PRD-1 (**QT-4**); P4 (**QC**) |
| D6 | 3 datacenters, 11 teams; 14 contacts skipped | None |
| Cross-document | — | **QT-5** rg-cbs-db01 (D1 + D2 + D4). This is missing knowledge, so nothing active is held |
| D7 | 1 application, 4 CIs, 4 `part_of`, `owned_by` XC HR Systems, 1 team; vendor_version skipped | None |
| D8 | Nothing (it is all prose) | **One confirmation item** for its 5 statements (3 `depends_on`, xc-esb-01, single instance with impact). The version sentence is skipped. Capability line for XC |

**Asks in total:**
- Mobile Banking: 8 clarification questions (Q1–Q8 above) plus 2 confirmation items (D2, D3).
- Payroll: 0 clarification questions plus 1 confirmation item (D8).

**No manual activation step exists anywhere.**

### Approval walkthrough (SD-13a, AA-1 to AA-4, V-1 to V-4)

1. The uploads happen as listed above. Each upload auto-activates its clearly supported facts.
   - Each auto-activation creates a new ACTIVE version for the affected country, audited and echoed in results.
   - Doing the same uploads in reverse order gives the same final active set.
2. Analysis runs at once on the auto-active facts. Held facts are not used:
   - no `shared_by`;
   - no owner for rg-esb-01;
   - no api02 mode or status;
   - P4 stays as the current mapping;
   - xa-mbk-mq01 and MBKAPI-PRD-1 are not used.
3. ADM-XA answers Q3 "Regional Middleware Team", then Q1 "shared, owned by XA". Both activate at once, because ADM-XA is in the owning country.
   - rg-esb-01 becomes one CI with `country: null` and `owning_country: XA`, plus `shared_by` edges to XA/APP-MBK-XA and XB/APP-MBK-XB. Its D3 references attach to it once the D3 confirmation item is confirmed.
   - **Variant:** ADM-XB answers Q1 instead. The answer is held for an XA administrator. ADM-XB cannot activate it.
   - The XB view shows rg-esb-01 read-only, as "used by XB, owned by XA".
4. A re-upload of D3, still saying "XB Integration Team", raises QC again. The ADMIN_PROVIDED answer stays active (C-4).
5. D4 v2 is uploaded without row 14 (xb-sso01). xb-sso01 stays active, and the question "not in D4 v2: keep or retire?" is raised (V-2, AA-2).
6. The administrator rejects an auto-activated fact. A blank reason is refused. With a reason, the fact is withdrawn and audited.
7. ADM-XA rolls back to an earlier version. A blank reason is refused. With a reason, the rollback is done and audited, and history keeps every version.
8. With no upload, the analysis is byte-identical to the no-KB run.

## B. Payroll (XC): the unrelated application, proving the rules are generic

### D7 `HRP_Dictionary.csv`

**Columns:** application_id, name, country, criticality, customer_facing, owner_team, component_ids, vendor_version.

**Row:** APP-HRP-XC, Payroll, XC, TIER2, N, XC HR Systems, "xc-hrp-web01;xc-hrp-app01;xc-hrp-db01;xc-hrp-bat01", 4.1.

### D8 `HRP_Architecture.pdf` (text only)

**Sentences:**
- "xc-hrp-web01 depends on xc-hrp-app01."
- "xc-hrp-app01 depends on xc-hrp-db01."
- "The nightly payroll file goes from xc-hrp-bat01 to finance via the ESB (xc-esb-01)."
- "xc-hrp-db01 has no standby."
- "If xc-hrp-db01 is unavailable, payroll processing stops; staff are not affected until the monthly run."
- "The payroll vendor release is 4.1 and reaches end of support in 2027."

### Expected for Payroll

- **Entities:**
  - 1 application;
  - 5 CIs: 4 that are `part_of` the application (DOCUMENTED), plus xc-esb-01 from D8 (INFERRED; ci_type middleware, LOW), which is not part_of the application;
  - 1 team.
- **Relationships:** 3 `depends_on` (INFERRED MEDIUM). xc-hrp-db01 is a single instance; its documented_impact is quoted.
- **Skipped (P-6):** the vendor_version value, and the version/EOL sentence.
- **"ESB":** resolved by its identifier. It is not linked to anything in XA or XB, and there is no merge proposal with rg-esb-01 (R-5, across countries).
- **Clarification questions: 0.** There is 1 confirmation item, for D8's prose statements (SD-13a).
  - QT-3 does not apply: no XC inventory was supplied.
  - QT-2 does not apply: only one application's documents mention xc-esb-01.
  - Instead there is one capability line: "XC: no infrastructure inventory, locations or monitoring dictionary supplied" (N-3).
- **No owning_country or shared facts.** Routing goes "via application" to XC HR Systems (N-4).

## C. Checks across both applications

- Every fact has provenance, and the reconciliation invariant holds.
- 0 merges and 0 proposals on any must-not-merge pair.
- Questions are exactly Q1–Q8 for Mobile Banking and 0 for Payroll.
- Confirmation items are exactly D2, D3 and D8.
- Everything else listed as auto-activated is ACTIVE with no manual step. Every Owner question type QT-1 to QT-5 appears at least once.
- 0 version, EOL or contact values are stored.
- The same code path serves both applications, with no application-specific configuration.

*Abd (Business Analyst)*
