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
- **Four-eyes approval.** The approver must differ from the submitting analyst.
- **Deterministic output.** The same alerts in any order give the same groups,
  group IDs, and lead alerts.

## Layout

- `src/cmon/models.py`: `Alert`, `Category`, `Severity`, validation, JSON loading
- `src/cmon/grouping.py`: `GroupingConfig`, `AlertGroup`, `group_alerts`
- `src/cmon/similarity.py`: title normalisation and condition matching
- `src/cmon/briefing.py`: rule-based operator briefing (no LLM, no network)
- `src/cmon/workflow.py`: analyst incident workflow (open, review, submit, approve/return)
- `src/cmon/scenario.py`: curated synthetic shift used by the web app
- `src/cmon/web/`: local web app (`python -m cmon.web`, stdlib `http.server`) and `index.html`,
  which also contains a browser copy of the workflow rules for `--export` previews; keep both in step
- `src/cmon/synthetic.py`: seeded synthetic alert generator (also a CLI)
- `src/cmon/demo.py`: runnable demo (`python -m cmon.demo`)
- `tests/`: pytest suite; `tests/e2e/analyst_flow.js`: Playwright walkthrough of the web app

Commands: `pip install -e ".[test]"`, `pytest`, `python -m cmon.demo`, `python -m cmon.web`.

## Project agents and handoffs

Agents live in `.claude/agents/`. The team uses these names:

| Person | Role | Agent |
|---|---|---|
| Owner | CEO & Founder (the sponsor, makes decisions) | — |
| Abd | Technology Business Analyst (CMON and AIOps) | `requirements-analyst` |
| Adam | Lead AI Architect | `ai-architect` |
| Omar | Software Developer (Dev-1) | `cmon-builder` |
| Tala | AI Developer (Dev-2) | `cmon-builder` |
| Lara | QA Engineer | `qa-tester` |
| Nour | Senior UI/UX & Product Designer | `ux-designer` |
| Zain | Project Coordinator (the main Claude Code session) | — |

The names are display names; agents are still invoked by their agent names.
Work flows in this order:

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
