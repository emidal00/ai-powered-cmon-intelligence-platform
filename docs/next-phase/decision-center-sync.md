# CEO Decision Center: synchronization procedure

The CEO Decision Center lives in the private "Emira Works (preview: photo
characters)" page. Its decisions are stored in that page's own database
(collection `decisions`, one document per item, for example `decisions/SD-6`).
Only the page owner (Emi) can write there. Everyone else can only read it.

## Limits, accepted by Emi on 2026-12-22

- The page cannot write to this repository or message the team.
- A submission does not wake the coordinator. Emi can leave a comment for
  Claude on the page to reach Zain sooner.

## The three states

| State in the page | Meaning | Who sets it |
|---|---|---|
| Pending CEO Decision | Waiting for Emi | Zain, when an item is raised |
| Decision Submitted — Awaiting Coordinator Synchronization | Saved in the page only: not in the repository, not communicated | The page, when Emi submits |
| Recorded and Communicated to the Team | Committed here and relayed; shows commit, time and recipients | Zain, only after both have happened |

The notification counter counts **Pending CEO Decision** items only, read
live from the database. It shows no number while the store cannot be reached.

## Checkpoint procedure (Zain, at every coordination checkpoint)

1. Query `decisions` for `state == "submitted"`.
2. For each one:
   - copy Emi's action, text, rationale and comment verbatim into
     `sponsor-decisions.md` (the table and the history);
   - commit and push to `claude/gracious-ride-srn1fm`;
   - relay the decision to the relevant team members.
3. Only then write `state: "recorded"` and `sync: {commit, branch, at,
   relayed_to, note}`, and append a history entry. Use the document version
   (`ifVersion`) so a newer submission is never overwritten.
4. A **Request clarification** is relayed to the person who can answer it.
   The answer is added to the item, which goes back to Pending CEO Decision
   for Emi's final call.
5. New sponsor items raised by the team are added as Pending CEO Decision
   with the team recommendation, alternatives, business impact, risks and
   rationale.

Zain never sets **Recorded** for anything that has not been committed and
relayed.
