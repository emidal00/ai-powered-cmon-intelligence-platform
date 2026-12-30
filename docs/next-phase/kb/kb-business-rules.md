# Administrator-managed Knowledge Base: business rules

Abd (Business Analyst), 2026-12-25, v2. Aligned to `kb-contract.md` (ADR-014, 0b0f777). Synthetic data only.

Expected test outcomes are in `kb-expected-outcomes.md`.

Terms follow the contract:
- entity types and `ci_type` values (§2.1);
- relationship types (§2.1);
- the fact fields, statuses and evidence classes (§2.2);
- clarifications (§2.4) and versions (§2.5).

## 0. Principles

- **P-1:** Extract only what a document states. Never invent facts, flows, impact or ownership.
- **P-2:** Every fact has at least one `provenance` item (contract §2.2).
- **P-3:** No knowledge category is mandatory. Missing knowledge reduces capabilities and is shown as UNKNOWN. It is never an error.
- **P-4:** Only APPROVED facts in the ACTIVE version, of class DOCUMENTED, APPROVED_ALIAS or ADMIN_PROVIDED, feed analysis (contract §4).
- **P-5:** Each upload carries the admin's country scope, and optionally an application. The scope decides which country's draft a fact enters. It never decides identity by itself.
- **P-6:** Not extracted in this delivery:
  - EOL dates, software versions, patch levels and version risk;
  - personal names and contact details (`no_personal_data`).

  These are counted in the `reconciliation` as `skipped` with a reason, never silently dropped. Documented impact text never sets customer impact on alerts.
- **P-7:** No external calls. The Owner has approved two local tools: pypdf for PDF text, and Tesseract OCR for embedded images. Text read by OCR is extracted under the text rules, so it starts as INFERRED.
- **P-8 (Owner):** "Do not ask unnecessary questions where the information already exists in another uploaded document."

## 1. Extraction rules

**How each source is read**
- **Tables** (Excel, CSV, Word and PDF tables) are read through a confirmed mapping. Their facts are **DOCUMENTED**, with `method: TABLE_MAPPING`.
- **Sentences** (Word or PDF text, or OCR) are read through text rules. Their facts are **INFERRED** (MEDIUM or LOW) until an administrator confirms them. A confirmed text fact becomes **DOCUMENTED**; the document states it, and the review confirms the reading. Its provenance keeps `method: TEXT_RULE`.

| Category | May be extracted (contract terms) | Not extracted |
|---|---|---|
| Application dictionary | `application` (identifiers.application_id, name, country, attributes: criticality TIER1–3, customer_facing, environment); `business_service`, with `supports` from the application; member CIs (`part_of`); `owned_by` team; oncall_ref | Version, EOL, licence, cost |
| Architecture | **Flows:** `depends_on` (consumer → provider), or `communicates_with {port, protocol, direction}` when a port is stated. **Integration points:** an `external_system` plus a `depends_on` edge. **Failover:** `failover_of {mode: active_standby or active_active}`. **Shared services:** `shared_by` (§2, R-6). **Documented impact:** attribute `documented_impact`, holding the quoted sentence, on the CI and the application | Flows or impact that no document states |
| Infrastructure inventory | `ci` with `ci_type`; identifiers (hostname, FQDN, resource_id); IP as an attribute; `located_in` a location (datacenter or site), with environment; `owned_by` team; status (active, standby, retired) | OS or software version, EOL, patch level |
| CMON / monitoring dictionary | `monitored_as {tool, resource_id}` → CI; `alias` (name or abbreviation → entity, with a country scope); glossary abbreviations (not entities); metric units; severity maps (tool value → CMON severity); recovery terms (problem word paired with recovery word) | Thresholds, which belong to Defined Alerts |
| Location and organisation | `location` (country, site, datacenter, environment); `team` (name, country or region, oncall_ref) | Personal names, phone numbers, e-mail addresses |

**Alignment point AP-1 (for Adam):** metric units, severity maps and recovery terms have no entity type in contract §2.1. Proposal: store them as attribute facts on a `technical_service` that represents the monitoring tool.

## 2. Reconciliation (when two records are the same entity)

| Rule | Basis | Result |
|---|---|---|
| R-1 Identifier, same country | An exact identifier after contract I-1 normalisation (case, trim, FQDN first label) | Merged automatically (I-2). Both provenance items are kept |
| R-2 FQDN first label matches more than one entity | — | `ASSET_AMBIGUOUS`, which raises a question |
| R-3 Approved monitoring alias | `monitored_as` confirmed | Linked, as APPROVED_ALIAS (I-6) |
| R-4 Different names with corroborating attributes | For example, the same IP and country under a different name | **Not merged.** An IP is an attribute, not an identity key: IPs are reused across DR, NAT and time. It raises question type QT-4 |
| R-5 Similar names | Token similarity (I-3) | A `merge_proposal` **within the same country only**. Across countries, nothing is proposed: a country prefix is not a typo. Numbered siblings are not proposed either: names that differ only in an instance number, such as api01 and api02, or db01 and db02. Never merged automatically |
| R-6 Shared CI | `shared_by` is set only from an explicit statement ("shared", "used by XA and XB"), or from an admin answer. Until then, an identifier referenced from two countries' documents stays one entity per country, because the contract `entity_id` includes the country | The CI gets `country: null` and an `owning_country` (§5 A-1). A CI that merely appears in two applications' or two countries' documents raises **QT-2**. A backend reached only through another CI raises **QT-5** |
| R-7 Same-name applications in different countries | — | Distinct (I-4). They may be shown as "same product name", which implies no shared infrastructure or root cause |
| R-8 Hosting country is not usage | — | The country on an inventory row is where the CI runs. It does not limit which countries use it |

**Alignment point AP-2:** R-4 (IP is not identity) and R-5 (no proposals across countries) tighten contract I-2 and I-3. Adam to confirm.

## 3. Conflicts, missing information and clarification questions

**Conflicts**
- **C-1:** Equal values from several sources corroborate (§4). That is not a conflict.
- **C-2:** When sources disagree on a single-valued predicate, the fact is CONFLICTING. Both values are kept, a question is raised, and there is no automatic winner. An auto-activated value is withdrawn while the conflict is open (§5 AA-3).
- **C-3:** A newer version of the **same** document supersedes only its own older facts.
- **C-4:** A protected `correction` is never overwritten. A contradicting document raises a question (contract §2.5).

**When CMON asks: Owner question types QT-1 to QT-5, plus conflicts**

| Type | Owner example (verbatim) | Trigger |
|---|---|---|
| QT-1 | "I identified two database servers but could not determine their active and standby roles." | Two or more `db_instance` CIs grouped as one pair or cluster, with no `failover_of` mode in any document |
| QT-2 | "This server appears in two application documents. Is it shared infrastructure?" | The same CI identifier is referenced by documents of two or more applications or countries, with no explicit shared statement (R-6) |
| QT-3 | "The architecture document references a middleware component that is missing from the inventory." | An architecture document references a CI identifier that is absent from the **supplied** inventory for that country. If no inventory was supplied, a capability line appears instead |
| QT-4 | "The same resource has different names in the monitoring dictionary and infrastructure inventory. Are they the same component?" | A `monitored_as` entry, or an inventory row, has no identifier match but corroborating attributes (R-4); or R-2 applies |
| QT-5 | "I could not determine whether this backend is shared across countries." | A backend CI belongs to an application with several countries, or is reachable from another country only through another CI, and nothing states which countries use it |
| QC | (conflict) | C-2 or C-4 |

**Never asked (P-8)**
- **N-1:** The value exists in any other uploaded document, approved or pending. CMON uses that value as a fact (with its own class) instead of asking.
- **N-2:** The missing item is a field nobody needs, such as a blank business service. It is listed as UNKNOWN only.
- **N-3:** A whole category is missing for a country, such as no inventory. One capability line covers it, not one question per CI.
- **N-4:** A component has no owner of its own. Routing goes to its application's owner team, labelled "via application", never as its owner.

**Question rules**
- **Q-1 Specific:** one entity, and one relationship or attribute.
- **Q-2 Evidence-linked:** `about` holds the fact and entity IDs; the text cites each document and locator, with the quoted value.
- **Q-3 Answer options:** `options[]` gives the candidate values from the documents, plus "other" and "unknown". For QT-2 and QT-5 the options are "shared, owned by <country>" (one per country with documented ownership evidence), "not shared" and "unknown".
- **Q-4 Recorded:** `asked_reason` holds QT-n or QC.
- **Q-5 Answers:** an answer becomes an ADMIN_PROVIDED fact. It activates at once when the answering administrator is in scope, and for a shared item is in the owning country (§5 AA-1). Otherwise it is held for an administrator who is.
- **Q-6 Order:** shared questions first (QT-2, QT-5), then conflicts (QC), then the rest. Within each group the order is deterministic.

## 4. Evidence classes and confidence

| Class | Meaning | Reaches analysis when APPROVED and ACTIVE |
|---|---|---|
| DOCUMENTED | A table fact through a confirmed mapping, or a text fact an administrator confirmed | Yes |
| APPROVED_ALIAS | A confirmed `monitored_as` or alias link | Yes |
| INFERRED | A text-rule or OCR reading not yet confirmed; or a derivation by a stated rule (for example, reached through another CI) | **No** (contract §4) |
| ADMIN_PROVIDED | An admin entry, a correction or a clarification answer | Yes |
| CONFLICTING | Sources disagree | No |
| UNKNOWN | Referenced but not described | No |

**Confidence** is a level plus a basis text (contract `confidence`). It is never a percentage.

| Level | Basis |
|---|---|
| HIGH | ADMIN_PROVIDED; or DOCUMENTED by identifier in 2 or more documents that agree |
| MEDIUM | DOCUMENTED in one document; or an INFERRED text fact naming both identifiers with a relationship verb from the vocabulary |
| LOW | Any other INFERRED fact (a weak text pattern, OCR, a derivation). CONFLICTING and UNKNOWN are stored as LOW, but the class is what is shown |

Example basis line: "HIGH: rg-cbs-db01 located in XA-DC1, stated in D2 §3 (confirmed) and D4 row 7".

## 5. Approval and lifecycle (contract §2.3, §2.5, §6.2)

**Owner decisions SD-13 and SD-13a: an administrator's upload alone is enough.**
- CMON maps, validates, reconciles, approves and activates **clearly supported** facts automatically.
- There is no maker-checker step and no mandatory manual confirmation.
- The administrator is asked only about **held** facts.

**AA-1: what "clearly supported" means.** A fact is clearly supported only when **all** of these hold:
1. It is DOCUMENTED from a table, through a mapping suggestion of HIGH confidence.
2. Its identity rests on an exact identifier (R-1) or an approved alias (R-3). This includes a `monitored_as` whose tool resource_id exactly equals the CI identifier in the same country.
3. It is not in conflict, and no question is open about it.
4. Its country is within the uploader's scope, and it is either local or a shared item owned by the uploader's country.
5. *(gap closed)* Every entity it references is itself active or clearly supported. A relationship to a held entity is held too.

An ADMIN_PROVIDED answer or correction from an authorised administrator in scope is also clearly supported.

**AA-2: held cases.** A held fact stays out of analysis, and CMON asks about it:

| Held case | Asked as |
|---|---|
| A mapping column below HIGH confidence | A mapping question per column. The column's facts wait for the answer |
| A conflict (C-2, C-4) | QC |
| A similar-name merge (R-5) or `ASSET_AMBIGUOUS` (R-2) | A merge question; QT-4 for corroborating attributes |
| INFERRED facts (prose, OCR or derivations) | **One confirmation item per document section**, listing its statements ("confirm all, or pick"). Not one question per sentence (P-8) |
| An invalid value | A question about that value, with the locator |
| A shared item owned by another country, or with an unknown owner | Held for an administrator of the owning country, or QT-2 / QT-5 |
| An item absent from a new upload (V-2) | "Not in D4 v2: keep or retire?" The item stays active until answered |
| QT-1, QT-3, QT-5 | As in §3. These concern missing knowledge, so nothing active is held |

**AA-2a (coordinator ruling under SD-14, 2026-12-26):** an explicit single-sentence prose statement is clearly supported, not INFERRED, and auto-activates when it names two exact identifiers of entities that are themselves active or clearly supported (AA-1), uses a relationship verb from the vocabulary, has no negation, hedge or condition ("may", "probably", "usually", "if"), and conflicts with nothing. Its provenance is the sentence. Everything else from prose, all OCR text, and every derivation stays held as above. Reason: SD-14 asks only about ambiguous, uncertain or conflicting information; holding clear statements would be a restriction the Owner did not request. This supersedes kb-contract's "text-rule facts are INFERRED until reviewed" for these statements only.

**AA-3: order independence (gap closed).** An auto-activated fact that later becomes CONFLICTING is withdrawn from the active version. This is audited, and the conflict is asked. The final active set therefore does not depend on upload order. An ADMIN_PROVIDED value is never withdrawn; it stays active (C-4).

**AA-4: every auto-activation** creates a new ACTIVE version for that country. It is audited, echoed in analysis results, and can be rejected or rolled back like any other version.

**AP-5 (for Adam):** AA-1 item 2 auto-approves exact-identifier `monitored_as` links. This changes contract I-6, which says they are proposals until confirmed.

**Roles and scope**
- An authorised KB administrator is scoped to one or more countries, and optionally to applications.
- Viewers and auditors are read-only.
- A request outside the administrator's scope is refused and logged.

**Audit:** every action (upload, mapping change, review, answer, approve, reject, activate, rollback) writes an audit entry: actor, country, action, objects, before and after hashes, and reason.

**Approval scope**
- **A-1:** One KB version per country (OP-6 proposal, which I support).
  - A country-local fact is approved by an administrator of that country.
  - **Shared components (Owner ruling on O-2).** Shared services are centralised, and each has an owner in one country.
    - A shared CI has an **owning country**, held as the attribute `owning_country`. It comes from documented ownership, meaning the country of the approved owning team. Otherwise an admin sets it (ADMIN_PROVIDED).
    - The shared CI and its facts live in the owning country's version. Only an administrator of the owning country approves them.
    - Consuming countries are shown as users (`shared_by` edges). They see the CI read-only in their own view and do not approve it.
    - While `owning_country` is unknown or CONFLICTING, the `shared_by` facts cannot be approved. The QT-2 or QT-5 question asks for it.
  - **Generic.** `owning_country` is data. No country is hard-coded.
  - **Unchanged.** Country separation holds, and so does "same name is not the same infrastructure". A CI is shared only on evidence (R-6). Alerts and groups stay per country.

**Rejection and use**
- **A-2:** A rejection of a version or a fact needs a reason. A blank reason is refused. Rejected facts stay in history and never become active.
- **A-3:** Only APPROVED facts in the ACTIVE version feed analysis (P-4). Approval does not change that rule.

**Versioning**
- **V-1:** Every analysis result echoes `ActiveKB.version`.
- **V-2 No delete on absence:** a fact whose document row is missing from a new document version is **not** removed from the draft. It is shown in the diff as "not in D4 v2 (still active)". Only an explicit reject or retire action removes it.
  - **AP-3 (for Adam):** the contract's diff `removed` must not be filled automatically from absence.
- **V-3:** Protected corrections are re-applied to every draft (C-4).
- **V-4 Rollback:** an administrator of that country can reactivate an earlier approved version. A reason is required, and an audit entry is written. History is never erased.

## 6. Acceptance criteria

1. 100 % of facts have provenance. `read = accepted + rejected + skipped + unresolved` holds for every container.
2. 0 must-not-merge pairs are merged, and 0 merge proposals are made across countries.
3. The questions raised are exactly those listed in `kb-expected-outcomes.md`, each with its QT type, all cited sources and options. 0 questions from the "must not ask" list.
4. 0 version, EOL or personal-contact values are stored. All of them are counted as `skipped` with a reason.
5. Analysis with no ACTIVE version, or with only pending facts, is byte-identical to the no-KB run. INFERRED, CONFLICTING and UNKNOWN facts never reach `reference()`.
6. An upload alone auto-activates every clearly supported fact (AA-1), with no manual step, and holds every case in AA-2. The final active set is the same in any upload order (AA-3). An authorised administrator can approve and activate held items alone (SD-13). An administrator outside the country scope is refused. A rejection or rollback without a reason is refused. A shared CI is approved only by an administrator of its owning country; an administrator of a consuming country cannot approve it, and does not need to. Every action appears in the audit.
7. Re-uploading a document with a row removed does not deactivate that row's fact, and a protected correction survives the re-upload.
8. The same rules and code produce the second, unrelated application's results, with no application-specific configuration.

*Abd (Business Analyst)*
