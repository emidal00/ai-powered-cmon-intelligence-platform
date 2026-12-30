# Branch assessment: earlier CMON Intelligence implementation (read-only)

**Owner of this note:** Adam (Lead AI Architect). Date: 2026-12-23.

**Scope.** This is a read-only assessment of every branch and every commit
reachable in this repository clone:
- `main`;
- `claude/gracious-ride-srn1fm`;
- `claude/laughing-dirac-eb3zir`;
- the local-only branches found in the clone.

**What was done:**
- Nothing was merged, overwritten, deleted or restructured.
- No source files changed.

**Evidence used:**
- the coordinator's extracts in
  `/tmp/claude-0/s/147304120023/scratchpad/branches/` (logs, file lists, and
  the full laughing-dirac tree);
- direct reads of `.git/refs`, `.git/logs` and `.git/FETCH_HEAD`;
- a grep of the working tree, which is gracious-ride at 626b115 plus
  uncommitted docs.

---

## 1. Answer first

**The earlier Copilot-built implementation is NOT in this repository.** No
FastAPI backend, Streamlit dashboard, analytics module or Copilot-origin code
exists in any branch, any commit, any tag or the single pull request.

The only commit authored outside Claude is the initial commit `42506a2`
(2026-10-28), made by the Owner's GitHub account. It contains three files:
- **`.gitignore`**: the standard GitHub Python template. Its "Streamlit"
  section (`.gitignore:219`–`220`) is part of that template, so it is not
  evidence that Streamlit code existed.
- **`LICENSE`**.
- **`README.md`**: a two-line description promising a FastAPI backend, a
  Streamlit dashboard, analytics and synthetic data.

That description was never followed by code on `main`.

**Please check the local VS Code workspace.** Things to look at:
- the project folder itself;
- `git status`, `git branch -a`, `git stash list` and `git reflog` in that
  folder;
- any other GitHub repository or fork the workspace pushes to;
- VS Code's Local History.

Nothing that was never pushed, or was pushed only to a different repository,
can be seen from here.

---

## 2. Per-branch findings

| Branch | Commits | Authors | Content | Origin |
|---|---|---|---|---|
| `main` (42506a2) | **1** | The Owner's account | `.gitignore`, `LICENSE`, `README.md` only (main.files) | GitHub repository creation. No parent and no shallow boundary: `.git/shallow` is absent, so the history is complete. |
| `claude/laughing-dirac-eb3zir` (9287101) | **7**: the initial commit plus 6 on 2026-12-21/22 | Claude, plus the initial commit | `emira-works/index.html` (140 lines), `app.js` (234), `world.js` (545); `.gitignore` adds `emira-works/img/`. **No CMON code.** | A separate Claude session. It builds an Arabic, right-to-left virtual office: a 3D walkable office (three.js) with drawn characters, rooms including a "CMON Lab", and task cards assigned to role agents and stored in browser `localStorage` (`app.js:4`, `:38`–`41`). |
| `claude/gracious-ride-srn1fm` (626b115; team branch; PR #1 open into `main`, not merged) | **209**: the initial commit plus 208 from 2026-12-21 to 2026-12-23 | 208 Claude, 1 the Owner's account (gracious-authors.txt) | All CMON code, tests and docs (220 tracked files). The first CMON commit is `524c3da` (2026-12-21, "Add CMON alert ingestion and grouping core…"), whose parent is directly the 3-file initial commit. | Built from scratch by this team. Nothing was imported from earlier code. |
| Local only: `worktree-agent-a25ac5b95f482f85f` (fc41bae), `worktree-agent-ac3069db122d7f3a5` (806fe73) | 0 unique | Claude | Already merged into gracious-ride (both SHAs appear in its log) | Agent worktrees |
| **Local only: `worktree-agent-aa246e0e753b5ec8c` (c70ef48)** | **8 unique, not on any remote branch** | Claude | 3bd0212, b94b5cd, 8f740bb, d44d79f, c6f840a, 8b60f2d, 931ff2d, c70ef48. Their messages from the reflog: W7c class-coverage fix and tier C wording; 9.10.6 R16 `GET /api/situations`; W7c QA fixes; repeat class action refused; **Q7a successor side log** (c70ef48). | Developer worktree, unpushed. **Not Copilot.** |

**Commit count reconciliation:**
- remote branches: 1 + 6 (laughing only) + 208 (gracious only) = **215**;
- plus the **8 local-only commits** = **223**.

This matches the coordinator's figure of 223. No tags exist. PR #1 is the only
pull request ever.

**Side finding for the coordinator (not in the Owner's question).** The Q7a
rule I specified (sprint-plan §9.8 Q7a) is implemented only on the unpushed
local commit c70ef48. On the team branch, `src/cmon/ledger.py:189` still
names side logs `side-{first_bad_seq}` with no `-<k>` successor. Some of the
other 7 local commits may also be missing from the team branch.
- Lara's results on Q7a must be read against this.
- Omar or Tala should confirm whether these commits are to be integrated.

I have not merged anything.

---

## 3. The six areas: what exists where

"Not found" means not in any of the 223 reachable commits.

| Area | `main` | `laughing-dirac` | `gracious-ride` (file:line) |
|---|---|---|---|
| **Knowledge Base** | Not found | Not found. The office has role descriptions only (`app.js:6`–`16`). | **Implemented as read-only, versioned, approved reference data.** <br>- Catalogue: `src/cmon/reference.py:352`, `:545`. <br>- Condition dictionaries: `:706`, `:752`. <br>- Source registry: `:926`. <br>- Policies and review profiles: `:977`, `:1078`. <br>- Aliases: `:1507`, `:1522`. <br>- Loader: `:1650`. <br>- Data: `src/cmon/reference_data/{GLOBAL,XA,XB}/`. <br>No KB editor or portal (design only: `docs/next-phase/kb-domains/`, `application-dictionary-schema.md`). |
| **Local Assistant** | Not found | Not found. Tasks are "copied to send to the agent" by hand (`app.js:19`). That is a task hand-off, not an assistant. | **Not implemented in code.** <br>- Static design mock of a "CMON Assistant" panel: `docs/design/prototype/index.html:238`, `:320`–`329`. <br>- Designs: `docs/next-phase/local-slm-integration-alternatives.md`, `ai-capabilities/ai-implementation-roadmap.md`. <br>No LLM or network calls by rule (CLAUDE.md). |
| **Alert analysis** | Not found | Not found | **Implemented.** <br>- Classification: `src/cmon/classify.py:82`. <br>- Lifecycle and episodes: `lifecycle.py:195`. <br>- Recovery checks: `recovery_checks.py`. <br>- Topology correlation and ranking: `correlation.py:233`, `:386`. <br>- Full report: `intelligence.py:269`. <br>- Briefing Rules 1–4: `briefing.py:149`, `:241`. <br>- Analyst workflow and review: `workflow.py`, `review.py`. <br>- Ledger: `ledger.py`. |
| **Noise reduction** | Not found | Not found | **Implemented.** <br>- Duplicate grouping: `grouping.py:221`. <br>- Flapping: `lifecycle.py:73`–`74`. <br>- Equivalence-class acknowledgement: `acknowledgement.py`. <br>- Duplicate and calls metrics: `metrics.py:102`. <br>- Evaluation harness: `tests/eval/harness.py`. |
| **Dashboards** | Not found (README promises Streamlit) | A 3D office scene with a decorative "CMON · AE \| SA" tile texture (`world.js:70`). **Not a dashboard**: no data. | **Implemented as a standard-library web app, not Streamlit.** <br>- `src/cmon/web/server.py` (routes `:58`–`65`, `:214`, `:255`) and `src/cmon/web/index.html`. <br>- Static design prototypes: `docs/design/prototype/index.html`, `mobile-flow.html`. <br>- README records the decision: `README.md:22`–`24`. |
| **Data ingestion** | Not found (README promises FastAPI) | Not found | **Implemented for files and synthetic data.** <br>- Alert model and JSON loader: `models.py:227`. <br>- Alias and name resolution: `reference.py:1557`. <br>- Generator: `synthetic.py:83`, planted history `:202`. <br>- Web dataset loader: `web/server.py:72`. <br>- Mobile Banking scenario: `src/cmon/scenarios/mobile_banking/`. <br>**No FastAPI and no live connectors.** Connectors are PR-05, pending. |

**Analytics** (named in the README): `metrics.py`, `tests/eval/harness.py`,
`tests/eval/forecast_check.py` on gracious-ride. Not found elsewhere.

---

## 4. Reusable components

1. **gracious-ride is the only CMON code base, so it is the base for all
   further work.** All six areas above build on it. There is nothing to port
   from `main` or `laughing-dirac`.
2. **From laughing-dirac there is nothing reusable for CMON's core.** It is
   at most a presentation reference (right-to-left Arabic layout, task cards).
   It is **not deployable as is in the bank environment**: it loads Google
   Fonts and three.js from public CDNs (`emira-works/index.html:9`–`11`,
   `:136`), which conflicts with the on-premises and no-network rules.
3. **If the Owner finds the Copilot workspace,** treat it as a **reference
   source, not a merge candidate**. Compare it area by area against the
   table above and against the hard rules (country separation, no lost
   evidence, determinism, no network, synthetic data). Likely reusable:
   field mappings, connector or file parsers, and dashboard ideas. FastAPI or
   Streamlit code would add third-party dependencies. That conflicts with the
   current standard-library-only decision (`README.md:22`–`24`,
   `pyproject.toml:12`) and would need an ADR.

---

## 5. Duplication risks

| ID | Risk | Where | Recommendation |
|---|---|---|---|
| DR-1 | **Two team rosters.** The office's agent list (`app.js:6`–`16`) uses generic roles and IDs (`developer`, no `ux-designer`). It also gives the display name Abd to a *Travel Analyst*, while CLAUDE.md gives Abd the Technology Business Analyst role. | `emira-works/app.js` vs `CLAUDE.md` and `.claude/agents/` | If the office is used to hand tasks to the CMON team, align its IDs with `.claude/agents/` names. Otherwise keep it clearly separate. |
| DR-2 | **Duplicate QA task.** The office's seeded QA task (country separation in grouping, `app.js:34`) is already covered by tests. | `tests/test_grouping.py:62`, `:70`, `:214`, `:254` | Point the task at the existing tests rather than re-testing. |
| DR-3 | **README and `.gitignore` divergence across branches.** PR #1 replaces `main`'s README; laughing-dirac edits `.gitignore`. | PR #1; laughing `.gitignore:221` | No action now (no merges). Note it for whoever eventually merges. |
| DR-4 | **Local-only work.** 8 unpushed commits, including the Q7a implementation, may duplicate or conflict with later team-branch work, for example R2.8 in `12365a1` vs "refuse a repeat class action" in `8b60f2d`. | `worktree-agent-aa246e0e753b5ec8c` | Omar or Tala to compare and decide. Do not rebuild Q7a before checking c70ef48. |
| DR-5 | **The Copilot workspace, if found**, will overlap in ingestion, grouping and noise, dashboard and analytics. | Unknown | Do not start parallel implementations of those areas until the Owner confirms whether the workspace exists (the coordinator's instruction). |

---

## 6. Statement on the Copilot implementation

I examined all three remote branches, three local branches, every commit
reachable in this clone (223), the tags (none) and the pull requests (one).
- **I found no code from the Owner's earlier VS Code and GitHub Copilot
  implementation.** There is no FastAPI backend, Streamlit dashboard,
  analytics module, Knowledge Base, Local Assistant or ingestion code from
  before 2026-12-21.
- The only pre-team commit is the 3-file repository initialisation.
- **The original implementation is missing from this repository.** If it
  exists, it is in the Owner's local workspace or in another repository.

*Adam (Lead AI Architect). Read-only assessment; nothing merged, overwritten,
deleted or restructured. If it isn't in an ADR, it wasn't decided.*
