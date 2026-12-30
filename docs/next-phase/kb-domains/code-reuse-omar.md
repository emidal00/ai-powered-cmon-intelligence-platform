## 10. Workflow, portal and ledger (Omar)

Assessment only; no code changed. Written by Omar (Dev-1). Line references are at `4abb426`, the
same commit as sections 1–9. Between ada3c74 and 4abb426 only `intelligence.py` changed, so the workflow, ledger, follow-up, server and `index.html` lines are the same at both.
Paths are under `src/cmon/`. Sizes follow section 1. This section adds only what the workflow,
ledger and portal side needs; the engine and loader points are in sections 2–7 and are not
repeated here.

**Principle: the workflow does not read reference files.** It stores and shows what the engine
already put into `SituationAssessment` and `situations_view`. When Tala adds a KB field as a
DERIVED statement or a snapshot key (sections 3–6), most of it reaches the record and the portal
with no workflow change. The workflow needs code only where a KB fact must be **kept as
approval-time evidence** (ledger), **compared after approval** (follow-up), or **shown on the
decision record** (portal and its JavaScript mirror).

### What already carries KB-derived facts

| Fact | Where it is recorded or shown |
|---|---|
| Reference versions (file IDs with content hashes) | Added to every situation snapshot in the ledger: `workflow.py:1225`–`1235` `_snap`, and `:1353` for rebuilt baselines. Shown as a Situations view header: `web/index.html:186`. |
| Reference change since approval (follow-up) | `followup.py:416` `reference_changes`, `:426` `reference_note`; used at `workflow.py:1382`; B′ re-assessment at `workflow.py:1338` `_reassessed` |
| Criticality (catalogue) | `effective_criticality` in the snapshot (`workflow.py:1933`–`1945` `_snapshot`); follow-up T6 and D rows at `followup.py:236` and `:318` |
| Customer impact (named evidence fields from the catalogue) | `workflow.py:744` `customer_impact`; briefing line at `workflow.py:1897`; mirror `web/index.html:585` `customerImpact`; record view at `web/index.html:1058` |
| Mandatory call (policy per condition) | `workflow.py:1441` `escalation_banner` (reads `mandatory_call` from the snapshot at `:1450`) |
| Situation statements (ownership, contacts, impact paths, causes, recovery checks K0–K6) | Shown read-only as Dev-2's headings and statements with refs: `web/server.py:117` `situations_boot`, rendered at `web/index.html:187`–`195`. The workflow stores the whole assessment snapshot (`intelligence.py:1762` `assessment_snapshot`) in `system_recommended` and `candidates_snapshot`. |
| Snapshot for the browser preview | `workflow.py:1740`–`1747` `to_state` puts each situation's `snapshot` in the state; the mirror copies it as is (`web/index.html:498` `situationSnapshot`). The mirror never recomputes KB facts. |

Contacts, ownership status and impact paths are therefore already visible on the Situations
view, and frozen in the ledger at approval, but **not on the decision record** (incident view and
operator briefing). The record shows only customer impact, criticality-derived tier and the
escalation banner.

### What would need extending

| Item | Workflow / ledger / portal change | Mirror cost | Size |
|---|---|---|---|
| D1 condition text (meaning, causes, actions) on the Situations view | None if Tala emits DERIVED statements; they render through the existing heading loop | None | XS (check only) |
| D1–D4 text on the **decision record** | One "Reference context" panel in `viewIncident` (`web/index.html:1020`) and one block in `render_incident_briefing` (`workflow.py:1819`), reading the stored snapshot statements, not the reference files | Low: the mirror reads the same snapshot; one render function shared by both modes | S |
| D4 asset/EOL panel | Same panel as above; EOL status arrives already computed in the snapshot (section 6). No date arithmetic in the workflow or mirror. | Low (render only) | S |
| Versions of new files in the ledger | None: `_snap` copies `report.reference_versions`, so an `assets.json` versions line is frozen automatically | None | XS |
| Follow-up on KB change (for example EOL newly reached, owner changed) | The reference-change note already fires on any new file version (`workflow.py:1382`). A **material** EOL or redundancy trigger would be a new comparator row in `followup.py` plus a `direction`, which is an SD-8 materiality decision (configurable per application) | Medium: every comparator row is mirrored and checked by `tests/e2e/mirror_parity.js` | M, only by decision |
| Redundancy in impact or tier (D3) | No workflow change; tier and recommendation arrive from the engine. Ledger and mirror pick it up through the snapshot | None | — (engine M) |
| `/api/situations` (§9.10 R16) carrying the KB statements | Already planned; return Dev-2's statements unchanged | Not mirrored (server route) | inside R16 |

### Duplication risks

- **The workflow or mirror reading reference files or recomputing EOL, ownership age or impact.**
  This would give two answers for one fact and break mirror parity. The workflow and portal show
  what the snapshot says; computation stays in `reference.py` and `intelligence.py`.
- **A second copy of KB facts in ledger payloads** (for example an `asset_snapshot` action). The
  assessment snapshot already freezes them with their versions. No new ledger action is needed
  (`ledger.py:42` `ACTIONS` stays closed).
- **A separate KB screen in the portal.** It would duplicate the Situations view. Add a panel to
  the existing record and situation cards. Nour's redesign should place it; no new route is
  needed before that.
- **Contacts on the record copied from the catalogue** instead of from the snapshot. That would
  show today's contact on a record approved last week. Show the approval-time value, and the
  current value only through the follow-up reference note.

### Summary for this side

Showing the four domains on the decision record is **S** (one panel in the server briefing and
one shared render in `index.html`). Freezing their versions in the ledger is already done. Only
new follow-up triggers on KB changes are **M**, and they need an SD-8 materiality decision
first. None needs a new dependency, a network call or a new ledger action.
