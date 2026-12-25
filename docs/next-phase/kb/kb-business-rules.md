# Administrator-managed Knowledge Base: business rules

Abd (Business Analyst), 2026-12-25. Synthetic data only.

**Field names.** Field names follow `cmon.catalogue/1`:
- `application_id`, `resource_id`, `category`, `role`;
- `data_center`, `owner_team`, `oncall_ref`, `monitored_by`;
- `dependencies` with `from`, `to` and `type`.

They will be aligned to Adam's `docs/next-phase/kb/kb-contract.md` when it lands. Any rename there wins.

Expected test outcomes are in `kb-expected-outcomes.md`.

## 0. Principles

- **P-1:** Extract only what a document states. Never invent facts, flows, impact or ownership.
- **P-2:** Every extracted item carries its source: document ID, document version, and the sheet and row, or the page and section.
- **P-3:** No knowledge category is mandatory. Missing knowledge reduces the capabilities on offer, as the modules already show. It is never an error.
- **P-4:** Only **APPROVED and ACTIVE** items feed Noise, Gaps or correlation. Everything else is shown in "What CMON Understands" as a proposal.
- **P-5:** Every upload is tagged by the admin with a country (or several) and, optionally, an application. This tag is ADMIN_PROVIDED context. It scopes what the document is about. It never decides identity by itself.
- **P-6:** Out of scope:
  - EOL dates, software versions, patch levels and version risk. Such columns or passages are listed as "not extracted (out of scope)" in the document report.
  - Documented impact text never sets customer impact on alerts. Customer impact stays UNKNOWN unless a named evidence field supports it.
- **P-7:** No external calls. Documents never leave the platform.

## 1. Extraction rules (what may be extracted)

| Category | May be extracted | Not extracted |
|---|---|---|
| Application dictionary | `application_id`, name, country, criticality (TIER1–3), customer_facing, owner_team, oncall_ref, business services, member components | Version, EOL, licence, cost |
| Architecture | **Flows and dependencies:** `from` → `to` with a type (calls, stores_in, hosted_on, uses_storage, routes_via, load_balanced_by, publishes_to, consumes_from, authenticates_via, runs_on). **Integration points:** an external party plus the component that touches it. **Shared services:** see R-6. **Failover:** active/active, active/standby, single instance, with the stated DC. **Documented impact:** the quoted sentence, linked to the component and application | Inferred flows that no document states; impact "estimates" |
| Infrastructure inventory | `resource_id`, hostname or FQDN, IP, country, `data_center`, `category`, `role`, owner_team, status (active, standby, retired) | OS version, EOL date, patch level, hardware lifecycle |
| CMON / monitoring dictionary | **Aliases** (alias, target, country scope). **Abbreviations** (a glossary, never entities). **Metrics** with their units. **Severity maps** (tool, value, CMON severity). **Recovery terms** (problem word paired with recovery word) | Thresholds, which belong to Defined Alerts, not here |
| Location and organisation | Data centres (ID, name, country), teams (name, country or region, oncall_ref), the country list | Personal names, phone numbers, e-mail addresses. Only role, team and on-call references are kept |

**Format rules**
- **Excel and CSV:** a column is extracted only through a header mapping that the admin confirms once per document type. This reuses the `cmon.mapping/1` idea.
- **Word and PDF:** extract from tables, and from sentences that name an identifier together with a relationship or attribute. The sentence is quoted as evidence.
- **Anything else:** a sentence that cannot be parsed into an item is not guessed. It is listed in the document report as "statement not extracted", with its location.

## 2. Reconciliation (when two records are the same entity)

| Rule | Basis | Result |
|---|---|---|
| R-1 Identifier match | The same `resource_id` or `application_id` after documented normalisation only: case, surrounding spaces, and a registered domain suffix (`xa-x01.xa.example` → `xa-x01`) | Merged automatically. The sources are listed, and attributes are compared under §3 |
| R-2 Approved alias | The alias is APPROVED in the monitoring dictionary, within its country scope | Merged, with the evidence class APPROVED_ALIAS |
| R-3 Alias in an uploaded document, not yet approved | — | **Proposal only:** "MBK-API-01 may be xa-mbk-api01 (alias in D5, pending approval)". Not merged |
| R-4 Similar names | Names or identifiers that differ by a country prefix, a number or a word (`xa-sso01` and `xb-sso01`; two applications called "Mobile Banking") | **Never merged.** No proposal is made from similarity alone |
| R-5 Same name, different country | — | Different entities unless the same identifier (R-1) or an approved alias (R-2) links them. The relationship "same product name" may be shown; it implies no shared infrastructure or root cause |
| R-6 Shared component | A component counts as **shared** only when DOCUMENTED or ADMIN_PROVIDED evidence, by identifier or approved alias, shows it used by two or more countries or applications | **Direct use** gives `shared: DOCUMENTED`. **Reachable only through another shared component** gives `potentially shared: INFERRED`, a proposal |
| R-7 Hosting country is not usage | — | `country` on an inventory row is where the component runs. It does not limit which countries use it |

## 3. Conflicts, missing information and clarification questions

**Conflict types**
- **Attribute:** two sources give different values for one field.
- **Relationship or failover mode:** for example, active/active against standby.
- **Ownership.**
- **Identity:** the same identifier with a different country or category.
- **Alias:** one alias with two targets in the same scope.
- **Correction against new document:** a document contradicts an approved admin correction.

**Conflict rules**
- **C-1:** Identical values from several sources are not a conflict; they corroborate (§4).
- **C-2:** There is no automatic winner between different documents. The item becomes CONFLICTING and does not feed analysis. Exception: an earlier approved value stays active, marked "under conflict", until the question is answered.
- **C-3:** A newer version of the **same** document supersedes its older version. It does not supersede other documents.
- **C-4:** An approved admin correction (ADMIN_PROVIDED) is never overwritten by a document. A differing document creates a CONFLICTING proposal and a question.

**Missing information**
- **M-1:** Missing items are listed per entity ("not supplied: data_center"). Missing categories are listed per country as capability lines.
- **M-2:** Missing information becomes a **question** only when one of these applies:
  - a document reference cannot be resolved to any entity, and no alias candidate exists;
  - a component used by two or more applications or countries has no owner_team;
  - a missing value blocks a stated failover pair, for example a standby with no DC.

  Otherwise it is listed, not asked. A component without its own owner is routed to its application's owner_team, shown as "via application", never as its owner.

**Clarification question rules**
- **Q-1 Specific:** one entity and one attribute or relationship per question.
- **Q-2 Evidence-linked:** cites each source (document, location, quoted value).
- **Q-3 Never already answered:** before asking, CMON searches all approved and pending documents and answers. If one answers it, CMON proposes that answer instead of asking.
- **Q-4 Answer options:** gives the candidate values from the documents, plus "other" and "unknown".
- **Q-5 Recorded:** an answer is ADMIN_PROVIDED, and it goes through approval like any change.
- **Q-6 Order:** questions on shared and TIER1 items come first, then conflicts, then unresolved references.

**Examples** (synthetic; the full set is in `kb-expected-outcomes.md`)
- "D2 §3 says xa-mbk-api01 and xa-mbk-api02 run active/active, but D4 row 4 gives xa-mbk-api02 status 'standby'. Which is correct? [active/active | active/standby | other | unknown]"
- "rg-esb-01's owner team is 'Regional Middleware Team' in D4 row 6 and 'XB Integration Team' in D3 p.2. Which team owns it? [...]"
- "D2 §2 says push notifications go through 'xa-push01', which is in neither D1 nor D4. Is it a component of APP-MBK-XA, and what is its role?"

**Open question O-1:** the Owner's own question examples were not passed to me. Please supply them verbatim, and I will add them here and to the tests.

## 4. Evidence classes and confidence

| Class | Meaning | Feeds analysis when approved and active |
|---|---|---|
| DOCUMENTED | Stated in an uploaded document, with a source pointer | Yes |
| APPROVED_ALIAS | Linked through an approved alias | Yes |
| INFERRED | Derived by a stated rule: a transitive path, or a role suggested by a name or column. Always a proposal | Only after explicit approval of that item. The class stays INFERRED |
| ADMIN_PROVIDED | Entered or corrected by an admin, or an answer to a question | Yes |
| CONFLICTING | Two or more sources disagree | **No**, until resolved |
| UNKNOWN | Referenced but not described, or the value is absent | **No** (the attribute shows as unknown) |

**Confidence: a level and a stated basis, never a percentage**

| Level | Basis (shown as text) |
|---|---|
| HIGH | ADMIN_PROVIDED; or DOCUMENTED by identifier in 2 or more documents that agree; or APPROVED_ALIAS backed by DOCUMENTED facts in 2 or more documents |
| MEDIUM | DOCUMENTED by identifier in one document; or APPROVED_ALIAS backed by one document |
| LOW | INFERRED |
| none | CONFLICTING or UNKNOWN |

Example of a basis line: "HIGH: rg-cbs-db01 in XA-DC1, stated in D2 §3 and D4 row 7".

## 5. Approval and lifecycle

**Roles** (per country, from the existing access control; nothing new outside the platform)
- **KB Editor (maker):** uploads documents, confirms header mappings, corrects items, answers questions, and submits a change set.
- **KB Approver (checker):** approves, rejects or returns a change set. Cannot approve a change set they submitted or edited (four-eyes). The hard rule applies.

**Single versus group approval**
- **A-1 Single:** items scoped to one country need one approver for that country.
- **A-2 Group:** a shared item (R-6) needs one approver from **each** country that uses it. **Open question O-2:** would the Owner accept a regional approver instead?
- **A-3 Rejection:** a rejection needs a reason code (incorrect, incomplete, duplicate, out of scope, other) and a free-text reason. Rejected items stay in history and never become active.
- **A-4 Return:** a return for correction keeps the change set with the maker, together with the approver's comments.

**Item states:** EXTRACTED → PROPOSED → SUBMITTED → APPROVED (ACTIVE) or REJECTED or RETURNED. Later an item can become SUPERSEDED or RETIRED.

**Versioning**
- **V-1:** Each approval creates a new KB version per country. Each analysis run records the KB version it used.
- **V-2 No delete on absence:** an active item missing from a newer document is flagged "not in D4 v2", and it stays active. Only an approved change retires it.
- **V-3 Corrections protected:** see C-4. A re-upload never resets an ADMIN_PROVIDED value.
- **V-4 Rollback:** an approver can propose returning to an earlier KB version. The rollback is itself a maker-checker change. History is never erased.
- **V-5 Document replacement:** a new version of a document is re-extracted, and the difference against the old version is shown before submission.

## 6. Acceptance criteria (summary; details in kb-expected-outcomes.md)

1. Every extracted item has a source pointer: 100 % of items.
2. 0 merges on similar names: every must-not-merge pair stays separate.
3. Identifier and approved-alias merges happen exactly as listed. The pending alias is shown, not merged.
4. Each listed conflict produces exactly one question with all cited sources. No question is asked that another document answers.
5. Version and EOL columns are reported as "not extracted"; 0 such values are stored.
6. Before approval, analysis output is identical to the run without the KB. After approval, it changes only through approved items.
7. The submitter cannot approve. A rejection without a reason is refused.
8. Re-uploading a document without a row does not deactivate that row's item. An admin correction survives a re-upload.

*Abd (Business Analyst)*
