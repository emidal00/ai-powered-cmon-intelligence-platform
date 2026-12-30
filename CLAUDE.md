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
- **Four-eyes approval.** The approver must differ from the submitting analyst. This applies to the
  incident workflow and to governance settings (escalation and recommendation policies, review
  profiles, operational thresholds), which keep sponsor decision 7. It does **not** apply to the
  Knowledge Base (SD-13a, SD-14).
- **Deterministic output.** The same alerts in any order give the same groups,
  group IDs, and lead alerts.

## Knowledge Base (SD-13a, SD-14)

- **Single source.** The Knowledge Base is the one authoritative source of application,
  infrastructure and architecture knowledge: application catalogue, application and CMON
  dictionaries, architecture, monitoring names and aliases, infrastructure inventory, components,
  dependencies, hosting, and country/environment/location mappings. One KB screen, inside the
  approved UX-1 design. Active KB knowledge wins over legacy `reference_data` files, which are kept
  until migration and equivalence are independently verified.
- **Upload alone is enough.** CMON reads, classifies, maps, extracts, reconciles, validates and
  activates clearly supported knowledge automatically, with no mandatory manual confirmation,
  validation, approval or activation. Ask the administrator only for ambiguous or conflicting
  information, uncertain relationships, unclear mappings, potential duplicate identities and other
  genuine exceptions. The administrator can review and correct at any time.
- **Never** auto-activate an uncertain relationship, delete knowledge because a newer document
  omits it, merge on similar names, or treat the same name in another country as the same thing.
- **Keep** provenance on every fact, audit history, versions, rollback and country access controls.
  Contact names are excluded. No additional approval layers.
- **Four distinct, linkable domains:** Knowledge Base; Defined Alerts (rules, thresholds,
  conditions, durations); Actual Alerts; Metric Readings. Do not mix their purposes.
- Everything must still work with no Knowledge Base.

## Execution rules (Owner)

- Do not add any feature, workflow, restriction, approval process or business requirement the
  Owner has not explicitly requested. Ask first if an enhancement seems necessary.
- Do not drop, replace or change approved features, designs or decisions without Owner approval.
  UX-1 (`docs/design/prototype/index.html`) is the master design.
- Developers make routine technical decisions themselves within the approved scope.
- Prefer working functionality, simplicity and speed; avoid overengineering and excess documents.
- Nothing merges into `main` without the Owner's explicit approval. Decisions are logged in
  `docs/next-phase/sponsor-decisions.md`.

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
