# Updated analyst flow: risk-based review (sponsor section 3)

Status: **proposed**. This replaces "tick every alert before submitting" (gap
G3) with review effort scaled to risk. The risk tier is computed
deterministically, shown with its reason, and recorded in the ledger.

## 1. Why change

Today an analyst ticks each original alert. On the synthetic shift that is 16
ticks for 16 alerts. Most of the workload reduction should come from grouping
and explanation. Per-alert ticking adds manual work on exactly the low-risk,
highly repetitive groups that CMON exists to absorb.

## 2. Review tiers

| Tier | Review required | Eligible when **all** of these hold |
|---|---|---|
| **A: group acknowledgement** | One action acknowledges the whole group. The ledger records every alert ID it covered. | Max severity MINOR or lower (WARNING allowed, open decision D3) · system recommendation MONITOR or NO ACTION · one canonical condition · severity spread ≤ 1 level · no conflict signal (section 3) · application criticality is not TIER1 · no UNCLASSIFIED events |
| **B: highlighted review** | The analyst reviews only the **highlighted evidence**: the lead alert, the highest-severity alert, one alert per distinct source, and every recovery alert. A group acknowledgement covers the rest. | Not tier A and not tier C |
| **C: mandatory individual review** | Every alert is reviewed individually, as today. | Any CRITICAL alert · system recommendation CALL ADMINISTRATOR · any conflict signal · application TIER1 or criticality UNKNOWN for a MAJOR-or-higher group · the analyst intends to override the system recommendation · flapping |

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
| SA sa-ruh-stor01 | 1 | A | 1 | 1 |
| IQ iq-bgw-mq01 | 1 | A | 1 | 1 |
| **Total** | **16** | | **16** | **13** |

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
