# Sponsor decisions log

This file is the record of Emi's (CEO and sponsor) decisions on the open
sponsor items. Zain (Project Coordinator) records a decision here only when
Emi has made it herself, in her own words, and relays it to the team. Items
not listed as decided still run on the team default in `open-decisions.md`.

| Item | Status | Decision (Emi's words, summarised) | Date | Recorded by | Relayed to |
|---|---|---|---|---|---|
| SD-1 | Pending | Not decided. Team default in use: no gate on administrator calls. | | | |
| SD-2 | Pending | Not decided. Team default in use: no single review for repeats. | | | |
| SD-3 | Pending | Not decided. Team default in use: CRITICAL with confirmed recovery still recommends a call. | | | |
| SD-4 | Pending | Not decided. Team default in use: decision record only, no closure. | | | |
| SD-4b | **Decided** | Preserve the original approved decision; do not reopen it. Create a linked follow-up review whenever new material evidence changes the risk, impact or recommendation. | 2026-12-22 | Zain | Adam (to define "material evidence" and scope), Omar, Abd, Lara |
| SD-5 | Pending | Not decided. Team default in use: suggested contact labelled INFERRED. | | | |

## SD-4b: what was decided and what follows

Emi's instruction: "For SD-4b, preserve the original approved decision and
create a linked follow-up review whenever new material evidence changes the
risk, impact or recommendation."

- An approved record is never reopened or changed (this matches the default).
- New evidence after approval is shown as "N alerts after approval, not
  covered by this decision" (already built in W7).
- **Change from the default:** a linked follow-up review is required, not just
  allowed, when the new evidence is *material*: it changes the risk, the
  impact or the recommendation. Adam defines "material" precisely and decides
  whether the follow-up record ships in this delivery or in Increment 2; CMON
  never closes or approves anything automatically.
