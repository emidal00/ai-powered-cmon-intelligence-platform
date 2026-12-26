# UX review: current CMON portal and analyst journey (UX-1)

Author: Nour (Design). Date: 2026-12-22. Status: for Zain's review, then Owner's approval.
Nothing here changes `src/`; each fix is a design proposal to be built only after Owner approves.

## How I reviewed

- Ran the current portal, country-scoped:
  `python -m cmon.web --dataset mobile --snapshot T1 --country XA`, and unscoped:
  `python -m cmon.web` (legacy shift data). I drove both with Playwright at 1440x900 and on
  iPhone 14, opened a decision record from situation `XA:MB-001` and walked it to the review step.
  Screenshots (scratchpad, not committed):
  `/tmp/claude-0/s/147304120023/scratchpad/nour-shots/current-xa-home.png`,
  `current-xa-open.png`, `current-xa-record.png`, `current-xa-mobile.png`, `current-unscoped-home.png`.
- Read the analyst journey: `docs/next-phase/analyst-flow.md` (v2.1, Abd), `requirements.md`
  (R3, R9.11, R10.10–R10.15, R12–R16), `sprint-plan.md` §9 (Adam) and `sponsor-decisions.md`
  (SD-1 to SD-10; SD-10 decided (44a3cd7)).
- Measured page size, the controls on each view and the steps from "page loads" to "call
  recorded", "record submitted" and "record approved".

## What already works and must be kept

- **Every statement carries one evidence label** in operator wording ("Seen in alerts",
  "Calculated by rule", "Inferred, not confirmed", "Unknown: …"). This is CMON's strongest trust
  feature. The redesign keeps it and makes it scannable (colour plus shape, see design-system §4).
- **Customer impact stays UNKNOWN** with its reason, and the probable-cause heading always says
  "INFERRED, not a verified cause".
- **The country is visible** on each group card (`XA · database`), and the unscoped view shows the
  R10.10 banner.
- **The mobile layout has no horizontal overflow** (I measured 0 px).
- The decision history (ledger) is on the record page.

## Findings and proposed fixes

Severity: **H** slows or risks the 3 a.m. decision; **M** costs clicks, time or clarity;
**L** polish.

| # | Sev | Finding (observed) | Proposed fix (in the prototype) |
|---|---|---|---|
| UX-01 | H | **The CALL is buried.** The home page is about 6,500 px tall at 1440 px wide. Situation `XA:MB-001` expands into roughly 150 labelled lines under nine headings. The "Open decision record" button sits at the very end, so the analyst scrolls past the whole report to act. | Situation screen leads with a **CALL banner**: rule, alert ID, "You may call now: no review or approval is needed first (SD-1). CMON sends nothing." Next to it: "Record administrator call" and "Open decision record". The nine-heading report stays complete under one "Full situation report" disclosure (R9.11 order kept). |
| UX-02 | H | **The call control is below the fold on the record.** The "Administrator call" panel is the fifth panel, after evidence, briefing, recommend and approval. SD-1 says a call is never delayed. | The call banner is pinned at the top of the record at every status. It shows "Call already placed at HH:MM by <name>" once recorded (R3.12, R3.15 element 12). |
| UX-03 | H | **Full review shows 16 checkboxes plus "Mark all reviewed".** The text says "Full review (tier C): review every alert individually", yet a one-click "Mark all reviewed" sits beside it. That is per-alert ticking with a rubber-stamp shortcut. **Decided (Abd, answer 7): remove it; Omar is removing it from the current portal.** The SD-2 and SD-7 one-action-per-class review is not visible yet. | One action per **class of equivalent evidence**: "Mark these n alerts reviewed (same evidence; alerts stay visible and recorded)". Every alert that must be reviewed on its own carries its **reason** (CRITICAL, class of one, unlinked recovery, ineligible). Full review has **no "mark all"**. Highlighted alerts are flagged (R13.6). Question for Abd and Lara in design-handoff §5. |
| UX-04 | H | **Mixed vocabulary.** Tabs and buttons say "Incidents", "Open incident", `INC-917D19ED`, while R3.18 says the record is a "decision record". (The approved-record control was "Mark CMON follow-up complete" in the build I ran. The current source already reads "Record external follow-up reference", matching R3.16.) | Use "decision record" everywhere, with IDs like `DR-XA-0001` (display alias, see Adam Q2). Keep the approved-record control text exactly "Record external follow-up reference". |
| UX-05 | M | **Raw hashes in operator text.** `grp-0cc826cb49ec7fb0`, `SIT-175b8a3533ed` and reference hashes appear inline in sentences and toasts. | Short, stable display IDs (`G-XA-01`). The full hash goes in a tooltip and a copy button. Provenance (catalogue, dictionary and policy versions with hashes) moves to a "Provenance" disclosure. |
| UX-06 | M | **Two competing entry points on one page.** Alert-group cards, then the situation reports, both on the home view. The header counts **groups** ("1 alert group needs an administrator call"), while decisions are made per **situation**. | Navigation follows the analyst's question order: Overview → Alert intelligence (groups and classes) → Situation investigation → Recommendation → Decision records. Headline counts are by situation; groups are the drill-down. |
| UX-07 | M | **The identity field implies sign-in.** "Signed in as analyst [Analyst A]" is a free-text box in the header. To approve, a person retypes a different name there. Nothing explains in advance who may approve. | "Acting as (prototype: typed names, not authenticated, TD-2)". A **four-eyes panel** lists opener, preparers and submitters and says, before any click, whether the current person may approve and why not (SD-9, R2.9). Production uses SSO identities. |
| UX-08 | M | **A 350 px hero header on every view** (big headline, counts, status bar, name box) pushes the work below the fold at 1440x900. | A compact top bar: breadcrumb, country scope, `as_of`, theme, assistant. Summary numbers live on the overview and in screen KPIs. |
| UX-09 | M | **Toast dead end.** Opening a situation whose group is already in a record shows "group grp-… is already in incident INC-…" and stays on the page. | "Already in decision record DR-XA-0001", with an **Open** action that goes there (one click). |
| UX-10 | M | **No visual model of the dependency chain or of timing across sources.** The analyst rebuilds "storage → DB host → database → services → gateway → mobile" from text lines under "Related events" and "Probable root cause candidates". | **Dependency graph**: the leading candidate has a dashed halo, alternatives and probable symptoms are labelled, the unmonitored provider has a dashed ring (M2), and the unmapped resource is listed as "not linked" (M1). **Cross-source swimlane timeline**: one lane per source, CRITICAL as a diamond, recovery as a hollow square. Both are built from data CMON already computes. |
| UX-11 | M | **Probable-cause scores are dense inline text** ("F1 +3, F2 +3, F3 +2, F4 −1 …"), and the confidence sentence is far from the candidates. | A candidate card per leading or alternative candidate: score bar, each feature with its points, label and evidence. The confidence and sensitivity line sits above the cards. |
| UX-12 | M | **Follow-ups and the chain approval history are hard to find.** Abd needs "Lower than at approval" follow-ups and the whole chain's approval history to be obvious. | A follow-up card with a direction banner, **"Lower than at approval"** (D codes, teal) or "Higher than at approval" (T codes, red), each trigger as a coded chip. A table "Approval history of this chain" (R3.15 element 15) sits next to the decision history. |
| UX-13 | M | **Unscoped legacy view.** The banner is present (R10.10), but the hero still shows **cross-country totals** (16 alerts, "4 alert groups need an administrator call" across four countries). The legacy shift data uses real-looking country codes (JO, AE, IQ, SA). | Under SD-6, legacy views are synthetic-only and labelled. Recommend: per-country figures or no totals on unscoped views. Abd to decide whether the legacy dataset should move to invented codes (handoff §5, Q8). |
| UX-14 | L | **Duplicated wording.** "Customer impact: UNKNOWN – Customer impact UNKNOWN: no business_txn_failure_rate field …". | Value plus reason once: "UNKNOWN · no business_txn_failure_rate field on any problem alert". |
| UX-15 | L | **Read-only reference line.** Ten reference versions with hashes form a grey paragraph above the situations. | Move it into "Provenance" (see UX-05). Keep "synthetic test result for XA only". |
| UX-16 | L | **Keyboard and focus.** Tabs are buttons (good), but the long report has no skip links and no landmarks per section. | Skip link, landmarks, visible focus ring, keyboard-operable graph nodes and timeline markers (Enter or Space). |

## Repeated manual steps the redesign removes

| Repeated step today | In the prototype |
|---|---|
| Scroll the full report to find whether there is a CALL | The CALL banner is the first element on the overview and on the situation |
| Tick each of 16 alerts (or use "Mark all") | 10 class or individual actions on the demonstration record (illustrative), each writing every alert ID to the ledger |
| Rebuild the dependency chain and timing from text | Graph and swimlane timeline |
| Look up the on-call team | The suggested contact is shown, labelled INFERRED, with ownership VERIFIED or NOT VERIFIED (SD-5) |
| Retype a name in the header to approve, discover the refusal afterwards | The four-eyes panel shows eligibility in advance |
| Search for earlier submissions, return comments and follow-ups | Decision history, follow-up cards and chain approval history on the record |
| Compare countries by opening several scoped servers | Executive overview: countries side by side, no totals (R10.15, Increment 3) |

## Step counts (synthetic demonstration, XA at T1)

These count clicks or keystroke actions, not time or value (BA-23).

| Task | Current portal | Prototype |
|---|---|---|
| Page load → administrator call recorded | Scroll about 6,000 px → "Open decision record" → scroll to the fifth panel → "Record administrator call" (2 clicks plus 2 long scrolls) | Overview "Investigate" → "Record administrator call" (2 clicks, no scroll) |
| Review a Full-review record with 16 alerts | 16 checkbox clicks (or 1 "Mark all") | 10 actions, each with its reason (illustrative count; QA's run is authoritative, R13.12) |
| Approve as a second person | Retype the name in the header → Approvals tab → open record → Approve (4 actions; eligibility shown only after a refusal) | Select "Acting as" → Approve (2 actions; eligibility shown in advance) |

— Nour (Design)
