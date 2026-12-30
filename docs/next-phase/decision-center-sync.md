# CEO Decision Center: synchronization procedure

The CEO Decision Center lives in the private "Emira Works (preview: photo
characters)" page. Its decisions are stored in that page's own database
(collection `decisions`, one document per item, for example `decisions/SD-6`).
Only the page owner (Owner) can write there. Everyone else can only read it.

## Limits, accepted by Owner on 2026-12-22

- The page cannot write to this repository or message the team.
- A submission does not wake the coordinator. Owner can leave a comment for
  Claude on the page to reach Zain sooner.

## The three states

| State in the page | Meaning | Who sets it |
|---|---|---|
| Pending CEO Decision | Waiting for Owner | Zain, when an item is raised |
| Decision Submitted — Awaiting Coordinator Synchronization | Saved in the page only: not in the repository, not communicated | The page, when Owner submits |
| Recorded and Communicated to the Team | Committed here and relayed; shows commit, time and recipients | Zain, only after both have happened |

The notification counter counts **Pending CEO Decision** items only, read
live from the database. It shows no number while the store cannot be reached.

## Checkpoint procedure (Zain, at every coordination checkpoint)

1. Query `decisions` for `state == "submitted"`.
2. For each one, **first check for conflicts (DC1R-04/DC1R-05):** read every
   entry in `submissions` and every "Decision submitted" entry in
   `page_events` written after Zain's latest `history` entry for that item.
   Do **not** rely on the singular `submission` field (after a race it holds
   only the last writer) or on `rev`. If there is more than one submission in
   this round, record nothing: list all of them to Owner in chat (time, label,
   action) and ask which one stands. Only with exactly one submission:
   - copy Owner's action, text, rationale and comment verbatim into
     `sponsor-decisions.md` (the table and the history);
   - commit and push to `claude/gracious-ride-srn1fm`;
   - relay the decision to the relevant team members.
3. Only then write `state: "recorded"` and `sync: {commit, branch, at,
   relayed_to, note}`, and append a history entry. The store has **no document versions and no
   transactions** (contract 0.2.111; `ifVersion` does not exist). So
   immediately before writing, re-read the document; if any new entry has
   appeared in `submissions` or `page_events` since step 2, write nothing and
   go back to step 2. Arrays are replaced on update, so write `history` as the
   full re-read array plus the new entry.
   After writing, re-read once more: any submission timed between the
   previous history entry and the new one that is not the decision just
   recorded is raised to Owner in chat (it would otherwise fall outside later
   round checks).
4. A **Request clarification** is relayed to the person who can answer it.
   The answer is added to the item, which goes back to Pending CEO Decision
   for Owner's final call.
5. New sponsor items raised by the team are added as Pending CEO Decision
   with the team recommendation, alternatives, business impact, risks and
   rationale.

Zain never sets **Recorded** for anything that has not been committed and
relayed.

## Additional checks (from Lara's DC-1 validation, DC1-08)

Before Zain records any submitted decision:

1. **Content check.** Read `submission.text`, `rationale` and `comment` in full. If any contains page text (for example "Submit decision", "Decision history", "How a decision reaches the team") or words split across lines, the submission is not recorded from the page. Zain records it in sponsor-decisions.md History as received-but-not-recorded and asks Owner in chat. Two cases so far: SD-6 and SD-10.
2. **Read-back failures** appear only in Owner's browser. If Owner reports a warning, or a document's `history` has a submission event without a matching `submission`, treat it as a failed submission and ask in chat.
3. **Concurrency.** There are no versions or transactions in the store. From page version v5 each submission is written under its own key in `submissions`, the page refuses a second submission in the same round, and a race shows a conflict on both sessions; both submissions are kept. Zain re-reads immediately before every write (step 3 above). Two sessions that both pass the page's pre-write check can still both write: that case is detected and shown, never silently overwritten.
4. **Clarification.** When Owner clarifies a submission in chat, the stored `submission` is replaced with the clarified text, and the original stays in `history`.
5. **Identity.** `submission.by` is a fixed label, not proof of who wrote it. The page is private to Owner's account, and this limit is accepted with the others above.
6. **Unrecognised state.** At each checkpoint Zain lists every document and checks that its state is one of `pending`, `submitted` or `recorded`, not only those with `state == submitted`.
7. **Verbatim** means the stored value exactly as typed, byte for byte, including any leading or trailing spaces (page v2). An all-whitespace Modified decision is refused by the page.
