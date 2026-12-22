# Unresolved decisions for the sponsor

Each decision has a proposed default so that design can continue. Nothing
moves into code until the sponsor decides.

| ID | Decision needed | Proposed default | Affects |
|---|---|---|---|
| D1 | Quiet period before a recovery counts as validated | 15 minutes; configurable per application | R1.7, B-03 |
| D2 | When recovery needs a confirming source | CRITICAL episodes and TIER1 applications | R1.7 |
| D3 | Whether WARNING groups can use group acknowledgement (tier A) | Yes, unless the application is TIER1 or a conflict signal is present | R3.2, workload |
| D4 | How unknown application criticality is treated in review tiers | Treated as TIER1 for groups at MAJOR or higher, so they get tier C | R3.4 |
| D5 | Who may close an incident, and whether that person may be the approver | Analyst or approver; closure without validated recovery needs a reason | R1.9 |
| D6 | Flapping threshold | 3 problem-recovery cycles within 60 minutes | R1.8 |
| D7 | Whether local models may be used at all (K2 embeddings, K3 SLM drafting), and where they would be hosted | Not yet. Keep K1 (no model). Run K2 and K3 as offline evaluations on synthetic data only after approval. | B-15, B-16, PR-09 |
| D8 | Who approves feedback and reference-data changes (knowledge owner role), per country or central | Per-country knowledge owner, distinct from the submitter | R5.2 |
| D9 | Definition of "unnecessary administrator call" | A call was made, and approved administrator feedback says no action was needed | R6.1 |
| D10 | Baseline study: teams, countries, duration, and how review and investigation time are measured before CMON | 4 weeks in one pilot country, timed from existing ticket timestamps plus a sample time study | R6.3 |
| D11 | One deployment with country segregation, or one deployment per country | Decide after data-residency review | PR-03, PR-08 |
| D12 | Which alert fields count as customer-impact evidence | Business-transaction failure rate, customer-journey probe failure, linked service-desk ticket count | R4.3 |
| D13 | Who owns application dictionaries and recovery phrases | Application owner team, with knowledge owner approval | B-09 |
| D14 | Retention of ledger, alerts and feedback | Follow bank records policy | PR-04 |
| D15 | Should the next scope include PR #1's merge, or stay on a new branch? | Sponsor merges PR #1 first, then the next scope goes on a new PR | process |

Carried over from earlier reviews:
- The country-prefix convention for resource IDs.
- Whether content-free titles should merge.
- Whether vague titles that differ only by a number should merge.
- The wording of the Rule 3 reason.
