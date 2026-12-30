# ADR-004: Risk-based review tiers replace per-alert acknowledgement

**Status:** accepted by the sponsor (decision 5). The tier A eligibility list is pending BA confirmation (D3). *W6 status: the BA confirmed the list (requirements R3.14, ba-w6-notes.md); sponsor confirmation of D3 is still pending.* This is subject to independent BA and QA review.  
*v3 status (W5d): **D3 is decided** by Owner's SD-7 ("approved with modifications"). SD-2 and SD-7 amend this ADR; see "Amendment v3" below and sprint-plan §9.7.1. The "(pending D3 confirmation)" label is withdrawn.*  
**Date:** 2026-12-22 (v1); updated 2026-12-22 (v2); amended 2026-12-22 (v3, W5d)

## Context
Ticking every alert adds manual work, contrary to CMON's purpose. Critical or conflicting evidence must still be reviewed individually. The sponsor approved risk-based review. WARNING-level groups may use group acknowledgement only when eligibility rules are satisfied.

## Decision
Three deterministic tiers:
- **A**, group acknowledgement: max severity ≤ WARNING, plus every other eligibility rule.
- **B**, highlighted evidence.
- **C**, every alert.

*Superseded in part by Amendment v3: tier C is no longer "every alert one by one", and in no tier does one action cover a whole group regardless of differences.*

Conflict signals, CRITICAL alerts, CALL recommendations, overrides, flapping, TIER1 or UNKNOWN criticality at MAJOR or higher, customer-impact evidence and long-running situations force tier C. A group that shares a situation with other groups is never tier A. Sprint 1 computes and displays tiers. Sprint 2 enforces them in the workflow and records them in the ledger.

## Consequences
Less work on low-risk repetitive groups, with no less scrutiny on risky ones. The tier rules themselves must be validated (D3, D4).

## Amendment v3 (W5d): one acknowledgement mechanism (SD-2, SD-7)

**Sponsor basis.** SD-2: "Repeated alerts with equivalent evidence may be reviewed once as a group, while preserving all original alerts and audit records. Material differences require additional review." SD-7: group acknowledgement is allowed "for repeated alerts with equivalent evidence, including eligible WARNING alerts"; "any material difference in severity, affected component, customer impact or evidence requires additional review"; eligibility is application-specific. Owner's words are recorded verbatim in sponsor-decisions.md.

**Decision.** Tier A group acknowledgement and the SD-2 class review are **one mechanism**. Two independent inputs drive it:

| Input | Decides |
|---|---|
| **Tier** (A, B, C; the rules in R3.14, R3.3 and R3.4 are unchanged) | What must be shown or reviewed individually |
| **Eligible equivalence class** | What one acknowledgement action may cover |

- The unit of acknowledgement in **every** tier is one eligible equivalence class: the alerts of one group whose evidence signature is identical.
  - The signature has ten parts: event type, source, severity, condition, normalised title with digits kept, customer-impact status, source state, normalised description, location, and the attributes the application names.
  - A class never spans groups. The group key includes country and resource, so a class never spans countries or components.
- The review effort in each tier:
  - Tier A: one action per class. The usual single-class group still needs one action.
  - Tier B: the highlighted alerts individually, then one action per class.
  - Tier C: one action per class, with the representative shown in full.
- Some alerts are always reviewed individually:
  - every UNCLASSIFIED alert;
  - every CRITICAL alert, because CRITICAL is never class-eligible;
  - every alert the application's review profile excludes.
- **Eligibility is application-specific.** It is set in versioned, approved reference data, `review_profiles.json` (a global profile plus per-country application profiles, ADR-006).
  - The application's own profile applies, otherwise the global profile.
  - Across several applications, the strictest value applies, within hard floors: no CRITICAL class, at most 20 alerts per action.
- **Evidence is preserved.**
  - No alert is removed, merged or rewritten.
  - Each action writes one `group_reviewed` entry. It lists every covered alert ID individually, with `basis: "equivalent_evidence"`, the class key and the representative.
  - Fields outside the signature that differ from the representative are listed on screen.

**Consequences.**
- Fewer actions on repeated evidence in every tier.
- A severity, title or description difference now needs its own action, including in tiers A and B. This is the price of "any material difference requires additional review".
- On the demonstration the review-action counts are unchanged: XA 13 of 19 at T1 and 20 of 26 at T2. They are reported as a reduction in review actions (synthetic test result), not as a saving (ADR-009, R6.4).
- The rules must be validated independently. Tala implements the logic. Lara measures false grouping against a held-out set, with a target of 0, and measures workload.
- **Known limit:** attributes outside the signature never split a class. They are shown, not compared.

**Rejected alternative.** Two separate mechanisms: a whole-group tier A acknowledgement plus tier C classes. It was rejected because tier A would then let alerts with different severities share one action, which contradicts SD-7, and because two rules are harder to explain to an operator.

Details: sprint-plan §9.7.1, with §9.6.1 as amended.
