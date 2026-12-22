# Sponsor decisions log

This file is the record of Emi's (CEO and sponsor) decisions. Zain (Project
Coordinator) records a decision here only when Emi has made it herself, and
relays it to the team. Decisions submitted in the CEO Decision Center are
synchronized here at every coordination checkpoint (see
`decision-center-sync.md`).

| Item | Status | Emi's decision (verbatim) | Effect on the design | Date | Source | Recorded by | Relayed to |
|---|---|---|---|---|---|---|---|
| SD-1 | **Decided** | Administrator calls must never be delayed by CMON review or approval. | Matches the team default; no change to the design. | 2026-12-22 | Emi in the coordination chat | Zain | Adam (W5c), Omar, Lara; Abd and Tala with their next assignment |
| SD-2 | **Decided** | YES. Repeated alerts with equivalent evidence may be reviewed once as a group, while preserving all original alerts and audit records. Material differences require additional review. | **Changes the default** (it was No for tier C). Adam assesses design and scope; Abd writes criteria. | 2026-12-22 | Emi in the coordination chat | Zain | Adam (W5c), Omar, Lara; Abd and Tala with their next assignment |
| SD-3 | **Decided** | CONDITIONAL. Confirmed recovery of a CRITICAL alert requires evaluation of application criticality, duration, recurrence, customer impact, residual risk and mandatory escalation policies. If evidence is insufficient, retain the administrator-call recommendation. | **Refines the default** (the call always stayed). Adam assesses; CALL stays wherever evidence is insufficient. | 2026-12-22 | Emi in the coordination chat | Zain | Adam (W5c), Omar, Lara; Abd and Tala with their next assignment |
| SD-4 | **Decided** | CMON is a decision-support and intelligence platform. Incident closure remains within the bank's approved incident management system. | Matches the team default (no CLOSED status in CMON). | 2026-12-22 | Emi in the coordination chat | Zain | Adam (W5c), Omar, Lara; Abd and Tala with their next assignment |
| SD-4b | **Decided** | Preserve approved records. Require a linked follow-up review when material new evidence changes the risk, impact or recommendation. | Re-confirmed. Implemented as sprint-plan §9.5 (W7b). | 2026-12-22 | Emi in the coordination chat | Zain | Adam (W5c), Omar, Lara; Abd and Tala with their next assignment |
| SD-5 | **Decided** | CMON may recommend the appropriate technical contact, distinguishing verified ownership from inferred recommendations. No automatic calls or notifications to administrators. | **Refines the default**: verified ownership must be shown apart from INFERRED suggestions. Adam assesses. | 2026-12-22 | Emi in the coordination chat | Zain | Adam (W5c), Omar, Lara; Abd and Tala with their next assignment |
| SD-6 | Pending | Accept that the legacy multi-country demonstration views are not segregated at the API layer (a disclosed prototype limit; country-scoped servers are segregated)? | Raised by Abd (W6b) and Adam (§9.4 #1). | | Decision Center | | |
| SD-7 | Pending | Confirm the tier A (group acknowledgement) eligibility list in open-decisions D3. | BA has confirmed; sponsor confirmation outstanding. | | Decision Center | | |
| SD-8 | Pending | SD-4b wording: does evidence that "changes" the risk, impact or recommendation mean increases only (Adam's §9.5), or also decreases such as a lower recommendation or a recovery? | Raised by Abd (W6c-Q2, conflict C-1). | | Decision Center | | |
| SD-9 | Pending | May the person who approved the original record also approve its follow-up, provided the submitter and approver are different people? | Raised by Abd (W6c-Q4). BA recommends yes. | | Decision Center | | |

## History

- 2026-12-22 09:12 UTC: a Decision Center submission for SD-6 (action Modify) arrived with every text field filled with the page's own text, caused by a fault in the page's form, so Emi's words could not be read. **Not recorded.** SD-6 was returned to Pending CEO Decision and the page fault was fixed (DOM-built form fields). Emi has been asked to submit again.

- 2026-12-22: SD-4b decided by Emi (first wording), recorded and relayed.
- 2026-12-22: SD-1, SD-2, SD-3, SD-4, SD-5 decided and SD-4b re-confirmed by Emi in
  one message; recorded by Zain and relayed to Adam (design impact), Omar and Lara; Abd
  (criteria) and Tala receive them with their next assignment.
