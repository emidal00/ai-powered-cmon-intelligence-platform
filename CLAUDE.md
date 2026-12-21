# CMON intelligence platform: guidance for Claude

CMON is a centralized technology monitoring platform. It collects operational
alerts from applications, databases, middleware, networks, servers, and storage
across multiple countries. The first goal is to **reduce repeated alerts while
preserving the evidence an operator needs to investigate**.

## Hard rules

- **Synthetic data only.** No real customer, employee, or infrastructure data in
  code, tests, fixtures, or docs.
- **Country separation.** A group never contains alerts from more than one
  country.
- **No lost evidence.** Every input alert ID appears in exactly one group.
- **No LLM or network calls** in the core or briefing (bank DLP restrictions).
- **Customer impact stays UNKNOWN** unless a named evidence field supports it.
- **Deterministic output.** The same alerts in any order give the same groups,
  group IDs, and lead alerts.

## Layout

- `src/cmon/models.py`: `Alert`, `Category`, `Severity`, validation, JSON loading
- `src/cmon/grouping.py`: `GroupingConfig`, `AlertGroup`, `group_alerts`
- `src/cmon/similarity.py`: title normalisation and condition matching
- `src/cmon/briefing.py`: rule-based operator briefing (no LLM, no network)
- `src/cmon/synthetic.py`: seeded synthetic alert generator (also a CLI)
- `src/cmon/demo.py`: runnable demo (`python -m cmon.demo`)
- `tests/`: pytest suite

Commands: `pip install -e ".[test]"`, `pytest`, `python -m cmon.demo`.

## Project agents and handoffs

Agents live in `.claude/agents/`. Work flows in this order:

```
requirements-analyst ──► ai-architect ──► cmon-builder ──► qa-tester
        ▲                                       ▲              │
        └──────── unclear criteria ─────────────┴── failures ──┘
```

| From | To | Handoff contents |
|---|---|---|
| requirements-analyst | ai-architect | Operator need, worked examples with exact expected output, numbered testable acceptance criteria, out-of-scope list, open questions |
| ai-architect | cmon-builder | Alert model fields and validation, grouping key and rules, window semantics, country-separation invariant, determinism rules, configurable parameters with defaults, known limits |
| cmon-builder | qa-tester | What changed, how to run it, mapping of tests to acceptance criteria, actual `pytest` and demo output |
| qa-tester | cmon-builder | Expected-versus-actual table; reproducible failures (command, input, output) |
| qa-tester | requirements-analyst | Criteria that were ambiguous or untestable |

A feature is done only when qa-tester reports every acceptance criterion as
PASS from its own run.
