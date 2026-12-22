# Sponsor decisions: status after the sponsor decision (package v2)

Status values:
- **Resolved**: the sponsor decided.
- **Partly resolved**: the sponsor set the principle, and a detail remains open.
- **Open**: the recommended default is used for design and synthetic
  implementation only.

The decision numbers in brackets refer to the sponsor's "Approved Decisions"
list.

## D1–D15 (complete list)

| ID | Decision | Status | Sponsor decision or recommended default | Risks | Dependencies |
|---|---|---|---|---|---|
| D1 | Quiet period before a recovery counts as validated | **Resolved** [2] | 15 minutes by default, configurable, with application-specific and alert-specific policies. Per sponsor correction (b), the quiet period is **necessary but not sufficient**: source liveness and, where required, confirmation are also needed (ADR-012). | Too short gives a false recovery; too long delays validation. Liveness depends on heartbeat data (D21). | R1.7, R1.11, R1.12; dictionary `recovery_policy` |
| D2 | When recovery needs a confirming source | Open | Default: CRITICAL episodes, or any TIER1 application. Confirmation = a recovery from a second source, or an explicit healthy check from another source. | Many TIER1 recoveries stay unvalidated where only one tool monitors a component. That is visible as M6, not hidden. | R1.7; D21 |
| D3 | Whether WARNING groups can use group acknowledgement (tier A) | **Resolved in principle** [5] | Yes, only when the eligibility rules hold. Proposed rules ([analyst-flow.md, section 2](analyst-flow.md#2-review-tiers)): max severity ≤ WARNING; recommendation MONITOR or NO ACTION; single-group situation; one condition; mapped, not TIER1; no conflict, flapping, UNCLASSIFIED or recovery-only group. **The BA and sponsor still need to confirm the list.** | Rules that are too loose hide real problems; rules that are too strict save nothing | R3.2, R3.9; Sprint 2 enforcement |
| D4 | How unknown application criticality is treated in review tiers | Open | UNKNOWN is treated as TIER1 at MAJOR or higher (tier C), and never as tier A | More tier C work until the catalogue is complete. The upside is a push to complete it. | R3.4; catalogue coverage |
| D5 | Who may close an incident, and whether that person may be the approver | Partly resolved [3, 10] | Never automatic. Default: the analyst or the approver may close. Closing without validated recovery for every episode needs a written reason. Closure is a ledger entry. | Approvers closing their own approvals weakens separation | R1.9; ledger (Sprint 2) |
| D6 | Flapping threshold | Open | 3 problem-recovery cycles within 60 minutes. Configurable per condition later. | Noisy conditions get tier C often | R1.8 |
| D7 | Whether local models may be used, and where | **Partly resolved** [6] | Approved for architecture evaluation and synthetic-data proof of concept only. **Still open:** any use with real data, even inside the bank. Recommended next step: evaluate A4, then A2 ([local-slm-integration-alternatives.md](local-slm-integration-alternatives.md)). | False claims; data handling; cost | B-15, B-16, PR-09 |
| D8 | Who approves feedback and reference-data changes | **Partly resolved** [7] | Validation by the relevant technical or application owner, **and** independent approval, before any effect. Still open: who the independent approver is. Default: a per-country knowledge owner who is neither the submitter nor the validator. | Bottleneck if one person per country. Needs deputies. | R5.2, R7.2 |
| D9 | Definition of "unnecessary administrator call" | Open | A call was made, and approved administrator feedback says no administrator action was needed | Depends on honest feedback; definitional disputes | R6.1; feedback (Sprint 3) |
| D10 | Baseline study design | Open (baseline measurement is in scope) | 4 weeks in one pilot country, from existing ticket timestamps plus a sampled time study, before CMON is used by that team | Without it no value claim is possible (by design, R6.3) | R6.3; pilot approval |
| D11 | One deployment with country segregation, or one per country | **Resolved as preference** [8] | Centralised, with strict country segregation at the data, API, retrieval, authorization and audit layers. Subject to regulatory and security validation, which is still to be done. | A residency rule in any country could force a per-country deployment. The design keeps that possible (one country per partition everywhere). | PR-03, PR-08, ADR-013 |
| D12 | Which alert fields count as customer-impact evidence | Open (principle confirmed [9]) | Configured per application: `business_txn_failure_rate`, `journey_probe_failed`, linked service-desk ticket count (later). Impact stays UNKNOWN without one. | Fields missing from real tools means impact is always UNKNOWN. That is honest but less useful. | R4.3; catalogue `customer_impact_evidence_fields` |
| D13 | Who owns application dictionaries and recovery phrases | Partly resolved [7] | The application owner team maintains them; the technical or application owner validates; an independent approver approves (D8) | Owners without time leave dictionaries thin (M7 shows it) | R7.2; dictionary schema |
| D14 | Retention of ledger, alerts and feedback | Open | Follow the bank records policy. The ledger is kept at least as long as the incident records it supports. | Legal hold, storage cost | PR-04 |
| D15 | PR #1 merge and branch strategy | **Resolved** (sponsor) | Keep PR #1 open and unmerged, and continue with synthetic data only | Long-lived branch; review size grows. Mitigation: per-sprint review checkpoints. | process |

## New decisions raised by v2 (D16 onward)

| ID | Decision (new) | Status | Recommended default | Risks | Dependencies |
|---|---|---|---|---|---|
| **D16 (new)** | Should validated recovery change the recommendation? | Open | **No change in Sprint 1.** Later option: when every episode that drove a CALL is RECOVERY_VALIDATED and none is flapping, recommend MONITOR with "validated recovery; follow-up review", never NO ACTION. Only after pilot evidence. | De-escalating too early versus calling administrators for problems that have already cleared | R1.7, ADR-012; feedback data |
| **D17 (new)** | One call per situation, routed to the owner of the leading candidate | Open | Show it as a suggestion (INFERRED) with the alternatives' owners next. The analyst chooses who to call. Never automatic. | Wrong candidate means the wrong team is called first. The list of alternatives limits the cost. | R9.3; catalogue owners |
| **D18 (new)** | Approve the root-cause scoring weights and correlation window | Open | The weights and window in [correlation-strategy.md, section 7](correlation-strategy.md#7-configuration-defaults). Review after approved feedback with confirmed root causes exists. | Hand-set weights may rank poorly on real topologies | R8.3; feedback (Sprint 3) |
| **D19 (new)** | Exclude INFO groups from correlation | Open | Yes (`min_severity = WARNING`) | An INFO precursor (such as a certificate expiring) is not linked | R8.1 |
| **D20 (new)** | Source of truth and freshness of the production catalogue | Open | An approved CMDB export, at least daily, versioned and approved like the synthetic file | A stale CMDB gives wrong links | PR track; ADR-006 |
| **D21 (new)** | Availability of heartbeat or "last poll" data from monitoring tools | Open | Use each tool's heartbeat or last-poll API through the approved connector. Without it, recovery validation stays blocked (M3), never assumed. | Some tools do not expose liveness, so validation is never reached for them | R1.11; connectors (PR-05) |
| **D22 (new)** | External anchoring target and interval for the ledger | Open | Hourly per-country chain-head hash to the SIEM **and** to write-once storage owned by Security; optional bank timestamp authority | The interval bounds the undetected-tampering window | PR-04, ADR-002 |
| **D23 (new)** | Who may approve changes to cause/symptom hint overrides | Open | Same path as dictionary changes, plus Architect review, because overrides influence ranking | Overrides tuned to "get the expected answer" | R7.6, ADR-011 |

## Carried over from earlier reviews (still open, low impact)

- The country-prefix convention for resource IDs.
- Whether content-free titles should merge.
- Whether vague titles that differ only by a number should merge.
- The wording of the Rule 3 reason.
