# Updated analyst flow: risk-based review (sponsor section 3)

Status: **proposed**. This replaces "tick every alert before submitting" (gap
G3) with review effort scaled to risk. The risk tier is computed
deterministically, shown with its reason, and recorded in the ledger.

**Package v2 note (Architect, pending BA review).** Sponsor decision 5
approved risk-based review and allows WARNING-level groups to use group
acknowledgement only when the eligibility rules hold. The v1 table said
"MINOR or lower (WARNING allowed)". That is inconsistent, because MINOR ranks
above WARNING in `Severity`. The tier A rule below is corrected to ≤ WARNING,
and situation-based rules (R3.9, R3.10) are added. The Business Analyst
should confirm or challenge these corrections independently.

**(v2.1, Architect, pending BA)** After the BA's review (BA-10, 13, 14–20, 22)
and the QA review (QA-D-01, 12, 16, 17), the binding tier and workflow rules
are sprint-plan I-10 and I-13, and requirements R3.11–R3.16. Where they differ
from the text below, they apply. The differences:
- Tier A also needs a matched condition, a single episode, known non-TIER1
  criticality including transitive dependants, no M1, M2 or M3, and ≤ 20
  alerts.
- Any CRITICAL alert (of any type) gives tier C.
- Only downgrade overrides force tier C.
- A group review carries the alert IDs shown, and is rejected if the group
  changed.
- An administrator call can be recorded at any status. CMON never gates a
  call (pending sponsor decision SD-1).
- There is no CLOSED status. The operator text is "decision record", "Mark
  group reviewed", and "Quick / Key-evidence / Full review".

The JO action counts in section 6 are withdrawn. The XA/XB scenario count is
in the QA oracle. It shows no saving on that scenario, which is why
distinct-evidence review for tier C is a sponsor decision (SD-2). Abd owns
the final wording in W6.

## 1. Why change

Today an analyst ticks each original alert. On the synthetic shift that is 16
ticks for 16 alerts. Most of the workload reduction should come from grouping
and explanation. Per-alert ticking adds manual work on exactly the low-risk,
highly repetitive groups that CMON exists to absorb.

## 2. Review tiers

| Tier | Review required | Eligible when **all** of these hold |
|---|---|---|
| **A: group acknowledgement** | One action acknowledges the whole group. The ledger records every alert ID it covered. | Max problem severity ≤ WARNING (sponsor decision 5) · system recommendation MONITOR or NO ACTION · the group is alone in its situation (v2) · one canonical condition · severity spread ≤ 1 level · no conflict signal (section 3) · component mapped, criticality known and not TIER1 · no UNCLASSIFIED events · not a recovery-only group |
| **B: highlighted review** | The analyst reviews only the **highlighted evidence**: the lead alert, the highest-severity alert, one alert per distinct source, and every recovery alert. A group acknowledgement covers the rest. | Not tier A and not tier C |
| **C: mandatory individual review** | Every alert is reviewed individually, as today. | Any CRITICAL alert · system recommendation CALL ADMINISTRATOR · any conflict signal · application TIER1 or criticality UNKNOWN for a MAJOR-or-higher group · the analyst intends to override the system recommendation · flapping · customer-impact evidence present (v2) · long-running situation (v2) |

The incident's tier is the highest tier among its groups. The tier and the
reasons that put the incident there are shown at the top of the incident page,
for example: "Tier C because jo-amm-db01 has a CRITICAL alert (JO-1002)".

## 3. Conflict signals (always tier C)

1. Sources disagree by 2 or more severity levels on the same condition.
2. A recovery and a problem alert are interleaved on one episode, or the
   episode is flapping.
3. Related groups in one incident have different system recommendations.
4. A recovery is reported by one source while another source still reports
   the problem.
5. A component maps to more than one application with different criticality.
6. Approved feedback marks the condition as a frequent false positive, while
   the current rule says CALL ADMINISTRATOR.

## 4. The flow

```mermaid
flowchart TD
  G[Alert groups, with tier and recommendation] --> O[Open an incident<br/>same country only; related groups suggested]
  O --> S[Incident summary<br/>labelled OBSERVED / DERIVED / INFERRED / UNKNOWN]
  S --> T{Risk tier}
  T -->|A| A1[Acknowledge group: one tap]
  T -->|B| B1[Review highlighted evidence<br/>then acknowledge the rest]
  T -->|C| C1[Review every alert]
  A1 --> R[Recommendation<br/>system choice pre-selected, with explanation]
  B1 --> R
  C1 --> R
  R -->|override| J[Reason required<br/>incident becomes tier C]
  R --> SUB[Submit: ledger entry]
  J --> SUB
  SUB --> AP{Approver ≠ opener / submitter}
  AP -->|return with comment| O2[Analyst revises: earlier entries kept] --> SUB
  AP -->|approve| MON[MONITORING: lifecycle tracked]
  MON -->|recovery validated| CL[Analyst closes: ledger entry]
  MON -->|problem recurs| AP2[System recommendation re-evaluated<br/>analyst alerted]
```

## 5. What the analyst sees (synthetic shift example)

The JO incident (jo-amm-db01 + jo-amm-db02), with the proposed labels:

```
INC-BC886EEC   JO   Tier C: CRITICAL alert JO-1002 on jo-amm-db01
What happened
  OBSERVED  4 problem alerts, 0 recovery alerts, 08:00:00-08:03:00 UTC
  OBSERVED  "connection pool exhausted" on jo-amm-db01 (3 sources) and jo-amm-db02 (1 source)
  DERIVED   Same condition on 2 database components within 1 minute
Which application may be affected
  INFERRED  jo-amm-db01, db02 -> "Retail payments (synthetic)" TIER1  [catalogue v12]
Customer impact
  UNKNOWN   No business-transaction or customer-journey evidence in these alerts
Why call the administrator
  DERIVED   Rule 1: max severity CRITICAL (JO-1002, apm-agent) >= CRITICAL threshold
Investigation steps
  INFERRED  Approved runbook RB-JO-DB-004 v3, steps 1-4  [knowledge base]
Evidence to review (tier C: all 4)
  [ ] JO-1001 ... [ ] JO-1004 ... [ ] JO-1002 ... [ ] JO-1003
```

Catalogue and runbook names are placeholders for synthetic fixtures that do
not exist yet.

## 6. Effect on the synthetic shift (synthetic test result)

| Group | Alerts | Proposed tier | Actions today | Actions proposed |
|---|---|---|---|---|
| JO jo-amm-db01 | 3 | C (CRITICAL) | 3 | 3 |
| JO jo-amm-app01 | 2 | C (call) | 2 | 2 |
| AE ae-dxb-sw01 | 1 | C (CRITICAL) | 1 | 1 |
| AE ae-dxb-app03 | 2 | C (call) | 2 | 2 |
| IQ (demo resource) | 1 | B | 1 | 1 |
| JO jo-amm-db02 | 1 | B | 1 | 1 |
| SA sa-ruh-srv02 | 4 | A (WARNING, if D3 allows) | 4 | 1 |
| SA sa-ruh-stor01 | 1 | B (MINOR is above WARNING; v2 correction) | 1 | 1 |
| IQ iq-bgw-mq01 | 1 | B (no catalogue in the shift data, so criticality UNKNOWN; v2) | 1 | 1 |
| **Total** | **16** | | **16** | **13** |

v2 note: under the v2 rule, tier A needs a mapped component. The shift data
has no catalogue yet, so the sa-ruh-srv02 row is tier A only once a non-TIER1
catalogue entry exists for it. Until then it is tier B. The action counts in
this table were not recomputed. The BA should recompute them once the shift
has catalogue data.

This curated shift is deliberately rich in serious incidents, so the saving is
small: 3 of 16 actions. The saving grows with the share of repetitive low-risk
alerts, which is typical of real monitoring noise. The real figure must come
from the pilot baseline (architecture section 10), not from this table.

## 7. Safeguards

- Group acknowledgement is never offered for tier C. An override moves the
  incident to tier C before submission.
- If new alerts arrive after acknowledgement and raise the tier, the incident
  returns to "review needed" and the ledger records why.
- The approver sees which alerts were reviewed individually and which were
  covered by group acknowledgement.
