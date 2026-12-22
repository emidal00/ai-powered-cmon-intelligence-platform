# Prioritised backlog: CMON intelligence layer

Status: **proposed. Nothing here starts until the sponsor approves the next
implementation scope.** Sizes are relative: S is a few days, M is about a
week, L is two weeks or more. Synthetic data only.

Priority logic:
1. Fix the defects against sponsor decisions (G1, G2).
2. Cut analyst workload safely.
3. Add context.
4. Add learning.
5. Add model-assisted features only after approval.

## P1: proposed next implementation scope

| ID | Item | Size | Criteria | Why now |
|---|---|---|---|---|
| B-01 | **Append-only decision ledger**, with the incident state computed from it, a hash chain, and a history section in the briefing | M | R2.1–R2.6 | Sponsor decision 2. Fixes G2. Every later feature writes to it. |
| B-02 | **Recovery classification** (state field plus dictionary), with recovery alerts excluded from duplicate counts | M | R1.1–R1.5, R1.10 | Sponsor decision 1. Fixes G1, today's over-counting. |
| B-03 | **Problem episode lifecycle**, quiet-period validation, flapping, and analyst closure with the `MONITORING` and `CLOSED` statuses | M | R1.6–R1.9 | Recovery must never close incidents by itself. |
| B-04 | **Statement labels** (OBSERVED / DERIVED / INFERRED / UNKNOWN) in the briefing, plus a template summary | S | R3.6, R3.7 | Basis for explainability and the risk tiers |
| B-05 | **Risk tiers and conflict signals**, group acknowledgement and highlighted review, replacing per-alert ticking | M | R3.1–R3.5, R3.8 | Sponsor decision 3: reduce manual work |
| B-06 | **Baseline metric capture** from the ledger, with environment tags | S | R6.1–R6.3 | Value must be measured from day one of any pilot. |

## P2: context

| ID | Item | Size | Criteria |
|---|---|---|---|
| B-07 | Synthetic application catalogue (applications, components, services, dependencies, criticality, owners), country-partitioned and versioned | M | R4.1, R4.2 |
| B-08 | Seven-question incident briefing, with customer impact evidence fields | M | R4.3, R4.4, R4.6 |
| B-09 | Per-application dictionaries (synonyms, noise words, recovery phrases, condition codes) | S | R1.2 |
| B-10 | K1 knowledge base: synthetic runbooks and known errors, deterministic retrieval with country scope | M | R4.5 |

## P3: learning

| ID | Item | Size | Criteria |
|---|---|---|---|
| B-11 | Feedback capture and four-eyes review, with effect via versioned reference data | M | R5.1–R5.4 |
| B-12 | Recommendation accuracy, confirmed false positives and unnecessary calls, from approved feedback | S | R6.1 |

## P4: alert intelligence

| ID | Item | Size | Criteria |
|---|---|---|---|
| B-13 | Dependency-based cross-resource correlation and probable root cause (INFERRED, with alternatives) | L | R4.7 |
| B-14 | Repeated patterns, false-positive context, blind-spot report, alert maturity score | L | architecture section 7 |

## P5: needs a separate sponsor approval (open decision D7)

| ID | Item | Size |
|---|---|---|
| B-15 | K2: evaluate a local embedding model for retrieval on bank-hosted infrastructure, against a fixed synthetic set | M |
| B-16 | K3: evaluate a local small language model for drafting summaries and investigation steps, with citation guardrails, and as a separate check, the false-claim rate on synthetic incidents | L |

## Production track

The production track is separate and is not part of this scope. See
[production-readiness.md](production-readiness.md), items PR-01 to PR-10.

## Suggested acceptance gate per item

Each item is done when:
- qa-tester reports each of its criteria as PASS from its own run;
- the regression set (the 135 tests, the 3/1/1 demo, the iPhone walkthrough
  and identical briefings from server and preview) still passes.
