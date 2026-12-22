# CMON next phase: review package for the sponsor

**Status:** proposed, for sponsor review. Nothing here is implemented, and
development waits for approval of the next implementation scope (sponsor
review, section 9). Only synthetic data is used.

The goal is to make CMON an **operational decision-support platform**: one
that explains what happened, what evidence supports that, and what to do next,
rather than one that digitises the current manual workflow.

| Document | Owner role | Answers sponsor section |
|---|---|---|
| [architecture.md](architecture.md) | Architect | 1, 2, 4, 5, 6: intelligence layers, event lifecycle, decision ledger, feedback, measurement |
| [adr/](adr/) | Architect | Architecture decision records ADR-001 to ADR-009 |
| [analyst-flow.md](analyst-flow.md) | Business Analyst | 3: risk-based review that replaces per-alert ticking |
| [requirements.md](requirements.md) | Business Analyst | Refined workflows and numbered acceptance criteria |
| [qa-validation-scenarios.md](qa-validation-scenarios.md) | QA Engineer | Independent validation scenarios: recovery, conflicting evidence, override history, country segregation |
| [backlog.md](backlog.md) | All | Prioritised backlog for the intelligence layer |
| [production-readiness.md](production-readiness.md) | Architect | 7: separate production architecture and backlog |
| [open-decisions.md](open-decisions.md) | All | Decisions the sponsor must make |

## Current baseline (PR #1, commit 8d703bc)

- Grouping, the rule-based briefing, the analyst workflow and the local web app
  work on synthetic data. 135 tests pass, and the iPhone walkthrough passes on
  both the server and the preview.
- These results are **synthetic test results**, not operational benefits.

## Gaps in the current baseline that the sponsor decisions expose

| # | Gap | Evidence | Sponsor section |
|---|---|---|---|
| G1 | Recovery alerts are merged into the failure group and counted as duplicates. | On one resource, "Response time high" ×2 followed by "Response time normal", "Response time recovered" or "Recovered: response time high" gives one group of **3** alerts. Only "Response time back to normal" stays separate. | 1 |
| G2 | The decision history is not complete. On resubmit, the earlier justification and decision comment are overwritten in the incident record. They survive only as one-line event details, and the first justification text is lost. | QA re-verification of 8d703bc, concern 3 | 2 |
| G3 | Every alert must be ticked individually before submitting. | `workflow.submit` rejects any unreviewed alert. On the synthetic shift that means 16 ticks for 16 alerts. | 3 |
| G4 | The four-eyes check compares typed names; there is no identity. | README, "There is no login" | 7 |
| G5 | Incidents are held in memory only. | `IncidentStore` | 7 |

G1 and G2 are defects against the sponsor decisions. They come first in the
backlog.
