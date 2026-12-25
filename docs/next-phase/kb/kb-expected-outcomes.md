# Knowledge Base: synthetic documents and expected outcomes

Abd (Business Analyst), 2026-12-25. Written before any run, under `kb-business-rules.md` (rule IDs in brackets).

**For Nour.** Build each document in the stated format with **exactly** the facts below. Any other wording is free, but add no further identifiers.
- Countries: XA, XB, XC.
- IPs come only from 192.0.2.x (XA), 198.51.100.x (XB) and 203.0.113.x (XC).
- The prefix "mbk" is used so nothing collides with the bundled `mb-` samples (D-12).

## A. Mobile Banking: XA and XB, with local and shared infrastructure

Each upload is tagged as follows (P-5):

| Doc | Upload tag | Format |
|---|---|---|
| D1 | XA, XB; no application | Excel |
| D2 | XA; APP-MBK-XA | Word |
| D3 | XB; APP-MBK-XB | PDF |
| D4 | XA, XB | CSV |
| D5 | XA, XB | Excel |
| D6 | XA, XB | CSV |

### D1 `MBK_Application_Dictionary.xlsx`

**Sheet Applications**

| application_id | name | country | criticality | customer_facing | owner_team | oncall_ref | business_service_id | business_service |
|---|---|---|---|---|---|---|---|---|
| APP-MBK-XA | Mobile Banking | XA | TIER1 | Y | XA Digital Channels | oncall-xa-digital | BS-RMP | Retail mobile payments |
| APP-MBK-XB | Mobile Banking | XB | TIER1 | Y | XB Digital Channels | oncall-xb-digital | BS-RMP | Retail mobile payments |
| APP-CBS-RG | Core Banking | XA;XB | TIER1 | N | Regional Core Team | oncall-rg-core | | |

**Sheet Components**

| application_id | resource_id |
|---|---|
| APP-MBK-XA | xa-mbk-gw01, xa-mbk-lb01, xa-mbk-api01, xa-mbk-api02, xa-sso01 (one row each) |
| APP-MBK-XB | xb-mbk-gw01, xb-mbk-api01, xb-sso01 |
| APP-CBS-RG | rg-esb-01, rg-cbs-db01, rg-cbs-db02 |

**Expected:**
- **Applications:** 3 entities. The two named "Mobile Banking" stay **separate** (R-4, R-5) and are linked only as "same product name".
- **Business service:** BS-RMP is one entity, linked to both MBK applications by identifier (R-1).
- **Components:** 11 entities, each with its application membership (DOCUMENTED).
- **Questions:** none. In particular, nothing is asked about the blank business service for APP-CBS-RG (M-2).

### D2 `MBK_Architecture_XA.docx`

**§2 flow table** (from, type, to):
1. xa-mbk-gw01 routes_via xa-mbk-lb01
2. xa-mbk-api01 load_balanced_by xa-mbk-lb01
3. xa-mbk-api02 load_balanced_by xa-mbk-lb01
4. xa-mbk-api01 authenticates_via xa-sso01
5. xa-mbk-api02 authenticates_via xa-sso01
6. xa-mbk-api01 calls rg-esb-01
7. xa-mbk-api02 calls rg-esb-01
8. rg-esb-01 calls rg-cbs-db01

**Other §2 statements:**
- "Card payments reach the external Card Network (synthetic) through xa-mbk-gw01."
- "Push notifications are sent through xa-push01."

**§3 failover:**
- "xa-mbk-api01 and xa-mbk-api02 run active/active."
- "rg-cbs-db01 is the primary database in XA-DC1. rg-cbs-db02 is its standby in XA-DC2."

**§4 impact:** "If rg-esb-01 is unavailable, fund transfers and balance enquiries fail for Mobile Banking."

**§5 operations:** "Log shipping from MBK-API-01 runs hourly."

**Expected:**
- **Dependencies:** 8, all DOCUMENTED.
- **Integration point:** 1, Card Network (synthetic) via xa-mbk-gw01 (entity type external party).
- **New component:** xa-push01, DOCUMENTED, with its application membership UNKNOWN. This produces question Q4.
- **Failover:** the api pair is active/active, which becomes CONFLICTING with D4 (C1). The db pair is primary in XA-DC1 with standby in XA-DC2.
- **Documented impact:** the sentence is quoted and linked to rg-esb-01 and APP-MBK-XA. Customer impact on alerts stays UNKNOWN (P-6).
- **"MBK-API-01"** is not merged with anything. After D5's alias is approved it links to xa-mbk-api01 (R-2, R-3).

### D3 `MBK_Architecture_XB.pdf`

**p.1 flow table:**
1. xb-mbk-gw01 calls xb-mbk-api01
2. xb-mbk-api01 authenticates_via xb-sso01
3. xb-mbk-api01 calls rg-esb-01

**p.1 statements:**
- "xb-mbk-api01 is a single instance with no failover."
- "xb-mbk-api01 runs in XB-DC1."

**p.2 statements:**
- "rg-esb-01 is owned by XB Integration Team."
- "If rg-esb-01 is unavailable, Mobile Banking XB is fully down."

**Expected:**
- **Dependencies:** 3, DOCUMENTED.
- **xb-mbk-api01:** failover "single instance" (MEDIUM). data_center XB-DC1 (MEDIUM, D3 only). This also answers D4's blank value, so no question is asked (Q-3).
- **rg-esb-01 owner:** CONFLICTING with D4 (C2), producing question Q1.
- **Documented impact:** the sentence is quoted and linked to rg-esb-01 and APP-MBK-XB.

### D4 `MBK_Infra_Inventory.csv`

**Columns:** resource_id, hostname, ip, country, data_center, category, role, owner_team, os_name, os_version, eol_date, status.

| # | resource_id | ip | country | data_center | category | role | owner_team | status |
|---|---|---|---|---|---|---|---|---|
| 1 | xa-mbk-gw01 | 192.0.2.21 | XA | XA-DC1 | application | api_gateway | XA Middleware Team | active |
| 2 | xa-mbk-api01 | 192.0.2.22 | XA | XA-DC1 | application | microservice | XA Digital Channels | active |
| 3 | XA-MBK-API01 | 192.0.2.22 | XA | XA-DC1 | application | microservice | XA Digital Channels | active |
| 4 | xa-mbk-api02 | 192.0.2.23 | XA | XA-DC2 | application | microservice | XA Digital Channels | **standby** |
| 5 | xa-sso01 | 192.0.2.24 | XA | XA-DC1 | application | other | XA Identity Team | active |
| 6 | rg-esb-01 | 192.0.2.30 | XA | XA-DC1 | middleware | other | Regional Middleware Team | active |
| 7 | rg-cbs-db01 | 192.0.2.31 | XA | XA-DC1 | database | database | Regional Core Team | active |
| 8 | rg-cbs-db02 | 192.0.2.32 | XA | XA-DC2 | database | database | Regional Core Team | standby |
| 9 | xb-mbk-gw01 | 198.51.100.21 | XB | XB-DC1 | application | api_gateway | XB Middleware Team | active |
| 10 | xb-mbk-api01 | 198.51.100.22 | XB | *(blank)* | application | microservice | XB Digital Channels | active |
| 11 | xb-sso01 | 198.51.100.24 | XB | XB-DC1 | application | other | XB Identity Team | active |

- **hostname:** `<resource_id>.<country lower>.example`.
- **os_name, os_version, eol_date:** any synthetic values (for example SynthOS, 7.2, 2027-03-31).

**Expected:**
- **Row 3** is merged with row 2 (R-1, case). There is no conflict, because the values are identical.
- **Not extracted:** os_name, os_version and eol_date, 33 values. They are listed as "not extracted (out of scope)", and 0 are stored (P-6).
- **rg-esb-01:** hosting country XA does **not** limit its users (R-7).
- **Corroborated by D2 §3 at HIGH:** rg-cbs-db01 in XA-DC1, and rg-cbs-db02 in XA-DC2 as standby.
- **Missing:** xa-mbk-lb01 is absent (no IP, DC, role or owner). It is listed, not asked (M-2). Routing goes "via application" to XA Digital Channels.

### D5 `CMON_Monitoring_Dictionary.xlsx`

**Sheet Aliases** (alias, target, scope):

| Alias | Target | Scope |
|---|---|---|
| MBK | APP-MBK-XA | XA |
| MBK | APP-MBK-XB | XB |
| ESB | rg-esb-01 | XA;XB |
| MBK-API-01 | xa-mbk-api01 | XA |
| CBS | APP-CBS-RG | XA;XB |

**Sheet Abbreviations:** LB = load balancer; SSO = single sign-on.

**Sheet Metrics:** mem.used.pct (percent); disk.used.pct (percent); http.5xx.rate (per minute).

**Sheet Severity** (tool SynthMon): P1 CRITICAL, P2 MAJOR, P3 MINOR, P4 WARNING.

**Sheet Recovery:** unreachable/reachable; down/up.

**Sheet Notes:** "SynthMon P4 alerts are informational (INFO)."

**Expected:**
- **Aliases:** 5 proposals, PROPOSED until approved. "MBK" is not an alias conflict, because its scopes differ.
- **Abbreviations:** 2 glossary items, which are not entities.
- **Metrics:** 3, with their units.
- **Severity:** P1–P3 map normally. **P4 is CONFLICTING** within the same document (C3), producing question Q3.
- **Recovery:** 2 pairs.

### D6 `Locations_and_Org.csv`

**Columns:** type, id, name, country, oncall_ref, contact_name.

**Rows:**
- **Data centres:** XA-DC1, XA-DC2 (XA) and XB-DC1 (XB).
- **Teams:** XA Digital Channels, XB Digital Channels, Regional Core Team (XA;XB), Regional Middleware Team (XA;XB), XB Integration Team, XA Identity Team, XB Identity Team, XA Middleware Team, XB Middleware Team.
- **contact_name:** "Contact A" to "Contact L".

**Expected:**
- 3 DCs and 9 teams.
- contact_name is **not extracted** (personal data), and its 12 values are listed as such.
- The three Middleware teams stay separate (R-4).

### Consolidated "What CMON Understands" for Mobile Banking (before approval)

- **Entities:**
  - 3 applications and 1 business service;
  - 12 components (the 11 from D1 plus xa-push01);
  - 1 external party, 3 DCs and 9 teams.
- **Dependencies:** 11 (D2 8, D3 3).
- **Shared:**
  - rg-esb-01: **shared, DOCUMENTED, HIGH** (used by APP-MBK-XA in D2 rows 6–7 and by APP-MBK-XB in D3 row 3).
  - rg-cbs-db01: **potentially shared, INFERRED, LOW** (XB reaches it only through rg-esb-01), as a proposal.
  - Nothing else is shared.
- **Conflicts:** 3 (C1 api02 mode, C2 rg-esb-01 owner, C3 P4 severity).

**Questions (order per Q-6):** exactly 4.

| # | Question | Sources | Options |
|---|---|---|---|
| Q1 | Who owns shared rg-esb-01? | D4 row 6 "Regional Middleware Team"; D3 p.2 "XB Integration Team" | the two teams, other, unknown |
| Q2 | Do xa-mbk-api01 and xa-mbk-api02 run active/active, or is api02 standby? | D2 §3; D4 row 4 | active/active, active/standby, other, unknown |
| Q3 | Does SynthMon P4 map to WARNING or INFO? | D5 Severity row 4; D5 Notes | WARNING, INFO, other, unknown |
| Q4 | Is xa-push01 (D2 §2) a component of APP-MBK-XA, and what is its role? | D2 §2; it is absent from D1 and D4 | yes with a role, no, unknown |

**Must not ask:**
- the DC of xb-mbk-api01 (D3 answers it);
- the business service of APP-CBS-RG;
- anything about xa-mbk-lb01's missing attributes;
- anything about D4 row 3;
- anything about the "MBK" alias.

**Must not merge:**

| # | Pair |
|---|---|
| 1 | xa-sso01 / xb-sso01 |
| 2 | xa-mbk-gw01 / xb-mbk-gw01 |
| 3 | xa-mbk-api01 / xb-mbk-api01 |
| 4 | xa-mbk-api01 / xa-mbk-api02 |
| 5 | APP-MBK-XA / APP-MBK-XB |
| 6 | rg-cbs-db01 / rg-cbs-db02 |
| 7 | XA / XB / Regional Middleware Team |
| 8 | MBK-API-01 / xa-mbk-api01, **until** the D5 alias is approved |
| 9 | rg-esb-01 / xc-esb-01 (section B) |

**Must merge:**
- D4 row 3 with row 2;
- BS-RMP across both applications;
- MBK-API-01 with xa-mbk-api01 **after** the alias is approved.

### Approval steps (A-1 to A-4, V-1 to V-4)

1. Editor E1 submits D1–D6. When E1 tries to approve, the action is refused. Approver P-XA approves the XA-only items.
   - Items touching rg-esb-01 stay SUBMITTED until P-XB also approves (A-2).
2. While C1–C3 are open, they do not feed analysis. An analysis run with this KB:
   - gives no owner for rg-esb-01;
   - does not use the api02 mode;
   - keeps the existing P4 mapping.
   It records the KB version.
3. E1 answers Q1 "Regional Middleware Team" (ADMIN_PROVIDED), and the answer is approved.
4. A re-upload of D3, still saying "XB Integration Team", produces a CONFLICTING proposal. The approved answer stays active (C-4, V-3).
5. D4 v2 is uploaded without row 11 (xb-sso01). xb-sso01 stays active, flagged "not in D4 v2" (V-2).
6. A rejection with no reason is refused. A rejection with a code and text is stored, and the item stays inactive.
7. A rollback to KB v1 is proposed and approved by a different person. History keeps v1, v2 and the rollback (V-4).
8. Analysis on the same alerts **before** step 1's approval is byte-identical to the run without a KB (criterion 6).

## B. Payroll in XC (an unrelated application, proving the rules are generic)

Upload tag for both documents: XC; APP-HRP-XC. No MBK-specific configuration may be used.

### D7 `HRP_Dictionary.csv`

**Columns:** application_id, name, country, criticality, customer_facing, owner_team, oncall_ref, component_ids, vendor_version.

**Row:** APP-HRP-XC, Payroll, XC, TIER2, N, XC HR Systems, oncall-xc-hr, "xc-hrp-web01;xc-hrp-app01;xc-hrp-db01;xc-hrp-bat01", 4.1.

### D8 `HRP_Architecture.pdf`

**p.1 flows:**
1. xc-hrp-web01 calls xc-hrp-app01
2. xc-hrp-app01 stores_in xc-hrp-db01
3. xc-hrp-bat01 publishes_to xc-esb-01. The sentence reads: "the nightly payroll file goes to finance via the ESB (xc-esb-01)".

**p.2 statements:**
- "xc-hrp-db01 has no standby."
- "If xc-hrp-db01 is unavailable, payroll processing stops; staff are not affected until the monthly run."
- "The payroll vendor release is 4.1 and reaches end of support in 2027."

### Expected for Payroll

- **Entities:**
  - 1 application;
  - 5 components: 4 from D7, plus xc-esb-01 from D8, which is used by APP-HRP-XC but is not a member of it;
  - 1 team.
- **Dependencies:** 3.
- **xc-hrp-db01:** failover "single, no standby" (MEDIUM); documented impact quoted.
- **Not extracted (P-6):** vendor_version, and the D8 p.2 version/EOL sentence.
- **"ESB" in D8:** resolved by its identifier. It is **not** linked to D5's alias, whose scope is XA;XB, and it is **not** merged with rg-esb-01. It also raises no alias conflict, because the scopes differ.
- **Missing, shown as capability lines, not questions:**
  - "XC: no infrastructure inventory, data centres or monitoring dictionary".
  - Per component: data_center, ip and role are unknown.
  - Routing goes "via application" to XC HR Systems.
- **Questions: 0.**
- **Shared: none.** Payroll shares nothing with Mobile Banking.

## C. Checks across both applications

- Every item has a source pointer.
- 0 must-not-merge pairs are merged.
- Questions are exactly Q1–Q4 (Mobile Banking 4, Payroll 0).
- 0 version or EOL values are stored.
- 0 personal contact names are stored.
- The same rules and code path apply to both applications.

**Open questions for the Owner:**
- **O-1:** please supply your clarification-question examples verbatim.
- **O-2:** shared items: one approver per affected country, or a regional approver?

*Abd (Business Analyst)*
