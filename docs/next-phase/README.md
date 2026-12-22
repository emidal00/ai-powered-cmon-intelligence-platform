# CMON next phase: design package

**Package v2, after sponsor decision.** The sponsor accepted the v1 package
directionally, subject to independent architecture, business analysis and QA
review. The sponsor approved the next sprint scope, brought five items
forward, and required three design corrections. Only synthetic data is used.
PR #1 stays open and unmerged.

The strategic objective is **CMON Intelligence**: operational decision
support that explains what happened, what evidence supports and conflicts
with that, what is missing, and what to do next. It is **not** a standalone
incident-management system.

## Index

| Document | Owner role | Contents |
|---|---|---|
| [architecture.md](architecture.md) | Architect | Principles, layers, recovery lifecycle with evidence, ledger (tamper-evident), application, knowledge and alert intelligence, decision support, feedback, measurement |
| [enterprise-and-logical-architecture.md](enterprise-and-logical-architecture.md) | Architect | **New.** Enterprise context with the approved-environment boundary and where local models may run; CMON logical architecture with segregation enforcement points E0–E5 |
| [intelligence-data-flow.md](intelligence-data-flow.md) | Architect | **New.** Processing steps from ingest to metrics, with inputs, outputs, labels and determinism notes |
| [application-dictionary-schema.md](application-dictionary-schema.md) | Architect | **New.** Dictionary JSON schema, condition classes and hints, recovery policies, synthetic example |
| [application-dependency-model.md](application-dependency-model.md) | Architect | **New.** Catalogue entities, JSON schema, validation (no cross-country edges, cycles), versioning, synthetic mobile banking example |
| [correlation-strategy.md](correlation-strategy.md) | Architect | **New.** Situations, root-cause scoring, alternatives, conflicting evidence, missing information, worked example and variants, failure modes |
| [local-slm-integration-alternatives.md](local-slm-integration-alternatives.md) | Architect | **New.** Alternatives A0–A4, deployment options, synthetic evaluation plan, guardrails |
| [sprint-plan.md](sprint-plan.md) | Architect | **New.** Dependency graph, sprint breakdown, the **Sprint 1 handoff to cmon-builder**, and the demonstration scenario with expected results |
| [adr/](adr/) | Architect | ADR-001 to ADR-009 updated to accepted where the sponsor approved; new ADR-010 to ADR-013 proposed |
| [open-decisions.md](open-decisions.md) | All | All 15 decisions with status, default, risks and dependencies; new D16–D23 |
| [production-readiness.md](production-readiness.md) | Architect | Production architecture; tamper-evident audit design; segregation per layer; production backlog |
| [requirements.md](requirements.md) | Business Analyst | Acceptance criteria. v2 additions by the Architect are marked and **pending BA review**. |
| [analyst-flow.md](analyst-flow.md) | Business Analyst | Risk-based review. The tier A correction is marked and **pending BA review**. |
| [qa-validation-scenarios.md](qa-validation-scenarios.md) | QA Engineer | v1 scenarios. **Not yet updated for v2.** QA needs to add scenarios for R1.11–R1.15 and R7–R10, and variants V1–V5. |
| [backlog.md](backlog.md) | All | Backlog mapped to the approved and brought-forward scope and to sprints |

## How the sponsor's corrections were applied

| Correction | Where |
|---|---|
| (a) The hash chain is tamper-evident, not tamper-proof; independent protection, restricted write access and external anchoring | architecture.md section 4; production-readiness.md section 2; ADR-002 |
| (b) A quiet period alone does not prove recovery; monitoring availability, expected intervals and explicit evidence are needed | architecture.md section 3.3; ADR-012; dictionary `recovery_policy`; R1.11 |
| (c) Segregation at the data, API, retrieval, authorization and audit layers | enterprise-and-logical-architecture.md section 2; production-readiness.md section 3; ADR-013; R10 |

## Independence of review

The v1 package and this v2 update were written by the main session and by the
Architect role respectively. The v2 additions to requirements.md and
analyst-flow.md were made by the Architect and are marked as such. **They have
not been independently reviewed by the Business Analyst or QA Engineer roles**,
and this package does not claim they have. The Architect's responses to BA and
QA findings, and any unresolved disagreements, are to be recorded here once
those reviews exist.

## Current baseline (PR #1)

- Grouping, the rule-based briefing, the analyst workflow and the local web app
  work on synthetic data. These results are **synthetic test results**, not
  operational benefits.

## Gaps in the baseline

| # | Gap | Addressed by |
|---|---|---|
| G1 | Recovery alerts are merged into the failure group and counted as duplicates | Sprint 1 (B-02) |
| G2 | Resubmission overwrites the earlier justification and decision comment | Sprint 2 (B-01) |
| G3 | Every alert must be ticked individually | Tiers computed in Sprint 1, enforced in Sprint 2 (B-05) |
| G4 | The four-eyes check compares typed names; there is no identity | Production track (PR-01) |
| G5 | Incidents are held in memory only | Production track (PR-03) |
