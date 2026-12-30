# Prioritised backlog: CMON intelligence layer

Package v2, after sponsor decision. The sponsor approved the next sprint
scope and brought five items forward. The sprint assignment and dependency
graph are in [sprint-plan.md](sprint-plan.md). Sizes are relative: S is a few
days, M is about a week, L is two weeks or more. Synthetic data only.

> **v2.1:** the sprint column below is historical. The binding delivery
> split (Increments 1 and 2, packages Dev-1 and Dev-2) is
> [sprint-plan.md](sprint-plan.md) section 1.

## Accepted for the backlog after the review round (W5b; not in this delivery)

| ID | Item | Size | From |
|---|---|---|---|
| B-21 | Conflicting item on any candidate: "depends on alternative X, whose problem started earlier (by N s)". Display only, with no score change. Addresses the V-CAT pattern, where a downstream CRITICAL leads its earlier upstream host. | S | Abd D-2 compromise |
| B-22 | When the shared-infrastructure observation fires, list the highest-ranked component of each affected application with its owner, so the analyst can contact both teams | S | Abd D-4 safeguard; Lara CE-8 |
| B-23 | "Near miss" note: two episodes 3 hops apart, within the window, not linked (limit 2) | S | Abd D-1 |
| B-24 | Health signals on providers of affected components shown as context (for example "storage reported healthy during the network fault") | S | Abd D-6; architect-response D-6 |

## Approved for development (sponsor "Next Sprint Scope")

| ID | Item | Size | Criteria | Sprint |
|---|---|---|---|---|
| B-02 | **Recovery classification** (state field, prefix, dictionary phrases) and recovery placement; recoveries excluded from counts (fixes G1) | M | R1.1–R1.5, R1.10, R1.13, R1.14 | 1 |
| B-03 | **Episode lifecycle** with recovery evidence (quiet period, liveness, confirmation), flapping | M | R1.6–R1.8, R1.11, R1.12, R1.15 | 1 (computed); 2 (ledger, `MONITORING`/`CLOSED`, R1.9) |
| B-04 | **Evidence labels** OBSERVED / DERIVED / INFERRED / UNKNOWN in situation briefings | S | R3.6, R3.7 | 1 (situations); 2 (incident briefing) |
| B-05 | **Risk-based review**: tiers and conflict signals; group acknowledgement and highlighted review | M | R3.1–R3.5, R3.8–R3.10 | 1 (computed, displayed); 2 (enforced) |
| B-01 | **Append-only decision ledger**, per-country hash chains, state computed from the ledger, history in the briefing (fixes G2) | M | R2.1–R2.6, R10.4 | 2 |
| B-06 | **Baseline measurement**, environment tags | S | R6.1–R6.3 | 3 |

## Brought forward (design and minimum viable implementation)

| ID | Item | Size | Criteria | Sprint |
|---|---|---|---|---|
| B-07 | **Application catalogue** (synthetic, per country, versioned, approved) | M | R4.1, R4.2, R7.1–R7.4 | 1 |
| B-09 | **Application-specific dictionaries** | S | R1.2, R7.5–R7.7 | 1 |
| B-17 | **Application dependency mapping** (catalogue graph API, cycles) | S | R8.8 | 1 |
| B-13 | **Cross-source correlation** and probable root-cause ranking (INFERRED, with alternatives) | L | R4.7, R8.1–R8.7 | 1 |
| B-18 | **Explainable operational recommendations**: situation recommendation, explanation, suggested contacts, missing information | M | R9.1–R9.6 | 1 |
| B-19 | **Mobile banking demonstration** and read-only Situations panel in the web app and preview | M | R9.7 | 1 |

## Later

| ID | Item | Size | Criteria | Sprint |
|---|---|---|---|---|
| B-08 | Full incident briefing with all questions, using the ledger | M | R4.3, R4.4, R4.6 | 2–3 |
| B-10 | K1 knowledge base: synthetic runbooks and known errors, deterministic retrieval with country scope | M | R4.5 | 3 |
| B-11 | Feedback capture: owner validation, then independent approval, effect only through versioned reference data | M | R5.1–R5.4 | 3 |
| B-12 | Recommendation accuracy, confirmed false positives, unnecessary calls, root-cause candidate precision | S | R6.1 | 3–4 |
| B-14 | Repeated patterns, false-positive context, blind-spot report, alert maturity, maintenance windows | L | architecture section 7 | 4+ |
| B-20 | Extended synthetic generator: catalogue-aware situations with planted propagation, for scale tests | M | — | 4 |

## Needs further sponsor approval to go beyond synthetic evaluation (D7)

| ID | Item | Size |
|---|---|---|
| B-15 | A4/A1: offline dictionary authoring and local embeddings, evaluated on synthetic data | M |
| B-16 | A2: local SLM drafting with citation checks, evaluated on synthetic data | L |

## Production track

Separate, and not part of this scope. See [production-readiness.md](production-readiness.md),
PR-01 to PR-12.

## Acceptance gate per item

Each item is done when:
- qa-tester reports each of its criteria as PASS from its own run;
- the regression set still passes: the existing tests, the 3/1/1 demo, the
  iPhone walkthrough, and identical briefings from server and preview.
