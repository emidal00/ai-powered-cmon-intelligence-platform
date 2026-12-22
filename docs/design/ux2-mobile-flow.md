# UX-2: the 3 a.m. mobile analyst flow (CALL → decision record → approval)

Author: Nour (Design). Date: 2026-12-22. Status: design only, for Owner's verdict.
Prototype: [`prototype/mobile-flow.html`](prototype/mobile-flow.html). On a phone it runs full
screen; on a desktop it shows a phone with a live tap counter and the step list.

**The approved workflow steps are unchanged:** open from a situation → review per tier (one
action per eligible class) → recommendation preselected → submit → independent approval or
return → "Decision approved". Recording the administrator call is allowed at any status and
never waits (SD-1). The design only removes scrolling, retyping and navigation between steps.

## 1. Constraints that shape the flow

- **CMON sends nothing** (SD-5, R15.6). There is no push notification or page. The analyst
  opens CMON because the monitoring desk saw the alert. The first screen must answer "is there a
  CALL?" with no tap.
- **The call happens outside CMON** (phone). CMON records it. Recording takes two taps (open
  the sheet, save) so a stray tap can't record a call.
- **Full review is the norm here.** The demonstration situation is tier C (CRITICAL, CALL,
  TIER1). Every class action is a required review, not friction. SD-10: CRITICAL is always
  reviewed individually; equivalent MAJOR alerts share one action only because profile
  RP-XA-MB allows it; WARNING by the global default.
- **Four-eyes**: the approver is a different person on their own device. In the prototype it is
  a typed name (TD-2); production uses SSO identities.
- **One hand, low light.** Primary actions sit in a fixed footer within thumb reach. Touch
  targets are at least 44 px (buttons 48 px). The design is dark by default.

## 2. The flow, screen by screen

| # | Screen | What the analyst sees first | Taps | Requirement |
|---|---|---|---|---|
| 1 | **Now** (home, country XA) | A CALL card: rule, alert, application and criticality; "Suggested first contact (INFERRED from ranking): XA Storage Team; ownership NOT VERIFIED (reason). CMON sends nothing." (R9.3 wording, Abd answer 3); customer impact UNKNOWN; "You may call now… CMON sends nothing" | 0 | SD-1, R9.3, R9.9, R15 |
| 2 | **Record call** (bottom sheet) | When (now, UTC), who, record, "CMON doesn't place the call" | 2 (open, Save) | R3.12; API route R10 (call) |
| 3 | **Decision record**, Full review | Record header with CALL preselected and the call time; the tier reasons line; 10 class cards, each with its reason (individual) or profile line (shared); a sticky footer with "n of 16 alerts covered" and the Submit button | 1 (Open decision record) | R4.9 (10 of 10 groups accepted, changeable), R3.1, R13.5, R16.5–R16.7 |
| 4 | Review | One tap per class: "Reviewed" or "n reviewed" (accessible name: "Mark these n alerts reviewed (same evidence; alerts stay visible and recorded)") | **10** (required) | R3.4, R13.4, R3.18, SD-10 |
| 5 | **Submit** (bottom sheet) | Decision, coverage, call | 2 (Submit, Submit) | R3.5; API route R8 (submit) |
| 6 | Submitted | "Waiting for an independent approver"; "You can't approve this record: Analyst A opened, prepared and submitted it (SD-9)" | 0 | R2.9, SD-9 |
| 7 | **Approvals** inbox (Analyst B's phone) | Card: record, country, CALL, tier, coverage, submitter, call time | 1 | R10.9 (own country only) |
| 8 | **Approve** | "You may approve" eligibility banner, then **all 15 R3.15 elements expanded** as a numbered list: none in a collapsed section, tab or drawer (Abd F-1). The approver scrolls; nothing needs opening | 0 | R3.15, R2.9 |
| 9 | Approve (bottom sheet) | Optional comment, "Approve decision" | 2 (Approve, Approve decision) | API route R9 (decision) |
| 10 | Decision approved | Approved by and when; the record ends here (SD-4); chain history; what happens if material new evidence arrives (a linked follow-up, "Lower than at approval" or "Changed since approval", always with "Follow-up review required: <codes>") | 0 | R3.16, R12, SD-4b, SD-8 |

**Return path.** On screen 8, "Return" opens a sheet with a **required** comment; an empty
comment shows "A comment is required to return the record." The record shows "Returned to
Analyst A" with the comment, and the analyst resubmits (earlier entries kept, R2.3).

## 3. Tap budget (synthetic demonstration, XA at T1)

| Who | Taps | Of which required evidence review |
|---|---|---|
| Analyst A: record the call | 2 | 0 |
| Analyst A: open the record, review, submit | 13 | 10 |
| Analyst B: open, approve with confirmation | 3 | 0 |
| **Total** | **18** | **10** |

Measured in the prototype with Playwright on iPhone 14. Clicks, not time, not value (BA-23).
The 10 review actions are an illustrative count for this prototype; QA's own run is
authoritative (R13.12).

Compared with the current portal on a phone, the redesign removes:
- the scroll of about 6,000 px to reach "Open decision record";
- the scroll to the fifth panel to find the call control;
- 16 individual ticks (6 fewer actions; every alert ID is still in the ledger);
- retyping a name in the header to switch to the approver, and finding out about the
  independence rule only after a refusal.

## 4. Rules for the mobile layout (for Omar, later)

1. **Footer actions.** Each step's primary action is in a fixed footer. Never more than two
   buttons side by side.
2. **Bottom sheets confirm** irreversible or recorded actions (record call, submit, approve,
   return). Escape or Cancel closes them, and focus moves to the first control in the sheet.
3. **The country chip is in every app bar.** One country per session (R10.9).
4. **Required content is never collapsed.** The 15 R3.15 approval elements are always expanded
   (Abd F-1). Only optional context (graph, timeline) may collapse, below them.
5. **The call is always one tap away.** "Record call" is on the home CALL card and in the record
   header at every status.
6. **Progress is explicit.** "n of 16 alerts covered · n of 10 actions", and the disabled Submit
   says how many alerts are left.
7. **No page-level horizontal scroll.** Verified at 390 px.

## 5. Questions for Abd (UX-2)

- **Q-M1** Is approving on a phone allowed under bank policy? Abd: open for Owner and bank
  security at the pre-pilot gate (tied to TD-2). The flow works either way: screens 7 to 10
  can be desktop-only.
- **Q-M2** Answered (Abd 3): yes, the CALL card names the contact in the exact R9.3 wording, as
  text, never a button that calls or pages.
- **Q-M3** Is the two-tap call recording (sheet and save) right, or should recording also ask
  for the administrator's name?

— Nour (Design)
