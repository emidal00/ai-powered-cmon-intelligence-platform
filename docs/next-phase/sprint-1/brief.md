# Sprint 1 brief (Owner direction, 2026-12-23)

**Goal:** an intelligence-first CMON portal preview, working on a phone, built on the existing engine:
1. Intelligence overview: what happened, what is affected, probable root cause (with confidence and method label), customer impact (evidence or UNKNOWN), monitoring gaps, recommended action. Technical evidence, rule IDs and policies only on drill-down.
2. Progressive analysis: works on raw alerts with no Knowledge Base (dedup, noise, episodes, flapping, recurrence, time-only co-occurrence, never linked); enriched when knowledge exists. Missing knowledge and confidence always visible.
3. Knowledge Base: intake of a source through a mapping (Abd's `vision-alignment/source-mapping-templates.md`) with a dry-run report; read-only browser of applications, components, dependencies with status DOCUMENTED / INFERRED / MISSING.
4. Incident review and approval stay exactly as built (supporting, reached from the overview).

## Roles (display names; Owner assignment)

| Person | Role | Agent id |
|---|---|---|
| Adam | Lead architect: contracts, technical decisions, code reviews, integration decisions, dependencies | af80a1483b31f966e |
| Abd | Business analyst: acceptance criteria, functional gaps, answers developers and QA | a80581f1b7a67a9ec |
| Tala | Lead developer: enterprise portal UI/UX, module integration | ac3069db122d7f3a5 |
| Dev-2 | Backend developer: KB, document/source ingestion, dictionaries, service mapping | a072cf3ff60ad6301 |
| Omar | AI and analytics engineer: noise intelligence, correlation, pattern discovery, explainable recommendations, with and without KB | aa246e0e753b5ec8c |
| Nour | QA engineer: automated tests alongside development; functional, integration, regression | ac7449e7ac9f719dd |
| Lara | Product and UX review: usability, navigation, dashboards, business value | ab5751c32dff35b51 |
| Zain | Coordinator: board, merges onto the team branch on Adam's approval, previews | main session |

## Rules
- Work in parallel on your own worktree branch; talk to each other directly (SendMessage to the agent id) to resolve issues; Adam settles technical disputes, Abd business ones.
- Shared contracts: `docs/next-phase/sprint-1/contracts.md` (Adam). Until it lands, build internals behind the existing interfaces (`reference.py` loaders, `intelligence.analyse()` report, `web/server.py` routes).
- Integration branch: `claude/gracious-ride-srn1fm`. Zain merges a branch only after Adam's review and Nour's tests pass. **Nothing merges into `main` without the Owner's approval.**
- Keep every approved sponsor decision and existing behaviour: country separation, no lost evidence, customer impact UNKNOWN without evidence, four-eyes, determinism, no LLM or network calls in core or briefing, no automatic suppression or configuration change. Existing tests must keep passing.
- Python stdlib web app only (no new frameworks, no external requests); synthetic data only (IPs 192.0.2.x, 198.51.100.x, 203.0.113.x); never write the Owner's name.
- Minimise tokens and documents: code, tests and short hand-backs; no new reports unless asked. The legacy implementation is not awaited.
- Hand back to Zain with: branch, commit, what works, tests run.

## Starting points
- Design: `docs/design/platform/prototype.html` (Nour's unfinished proposal, intelligence-first).
- Omar's paused WIP: branch `worktree-agent-aa246e0e753b5ec8c` (e6d8fe2), `src/cmon/progressive.py`.
- KB value and noise baseline: `docs/next-phase/noise-baseline/` (Tala's kb-value patch in `docs/next-phase/paused-work/`).
- Priorities and gaps: `docs/next-phase/platform-reassessment/`.
