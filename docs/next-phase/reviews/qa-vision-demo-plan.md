# QA plan: the Owner's end-to-end Mobile Banking demonstration (DM-1 to DM-9, DM-G)

**Author:** Lara (QA). **Date:** 2026-12-23.

**Status:** preparation only. Nothing in this file has been run against a
demonstration scenario, because none exists yet. Every DM criterion is
**NOT TESTED**.

**Criteria source:** `docs/next-phase/vision-alignment/business-alignment.md` §5
(Abd, commit 626b115).

**Scenario:** Adam is designing it, and Tala will build it later as a scratch
fixture.

**Related:**
- `qa-ai-validation-design.md`: why this demonstration is a *planted* case
  and not discovery evidence.
- `qa-suite/run_all.sh`: the regression baseline.

---

## 0. Ground rules for the demonstration run

1. **Pinned input.**
   - I run against one commit and one fixture, identified by the commit hash
     plus the SHA-256 of every fixture file.
   - The fixture is a scratch fixture and may not be committed. If it is
     not, I record its hashes in the result and keep a copy beside the
     answer key.
   - A line produced from an unpinned input cannot be labelled IMPLEMENTED.
2. **Clean run.**
   - Fresh clone and venv.
   - `run_all.sh <commit>` first, which must show no new failures, so the
     demonstration does not hide a regression.
   - Then the demonstration commands.
3. **The answer key is sealed before the first run (§3).**
4. **No network.**
   - The run happens with `socket.socket`, `socket.create_connection` and
     `urllib.request.urlopen` replaced by functions that raise.
   - Any attempt fails the run (DM-G).
5. **Reproduce, don't read.**
   - IMPLEMENTED means I produced the line myself from today's code with the
     pinned input.
   - A screenshot, a developer transcript, or a line from a design mock is
     never IMPLEMENTED.

## 1. How each line gets its delivery label

Abd's rule says every output line carries exactly one delivery label. This is
how I will decide which one.

| Label | QA decision rule | Evidence I keep |
|---|---|---|
| **IMPLEMENTED** | The line appears in output that I produced at the pinned commit, through a public entry point (`cmon.intelligence.analyse` + `render_report_text` / `report_to_dict`, `cmon.metrics.compute_metrics`, the web app `GET /api/state?country=XA`, the record view), with no edits to source and no test-only patches. A line counts only if the text matches, or the structured field matches when the demonstration shows a formatted version of it | The command, the output file and its SHA-256, and the line number |
| **NEEDS DEVELOPMENT** | The line is shown from a design mock, and the behaviour is specified somewhere I can cite (REQ, RA, AR or BR ID) without a trained model. I check that the mock line cites that ID and is visibly marked. I do **not** check that the mock is "right", because there is nothing to execute. If no spec ID can be cited, the line is reported as **UNSPECIFIED** to Abd | The mock file, the line, and the cited spec ID |
| **FUTURE AI** | The line needs a trained model, an SLM, labelled history or D7, per Adam's AI roadmap (T3/T4). I check only that it is marked "illustration" and that no IMPLEMENTED line depends on it | The line and its roadmap reference |

**Downgrade rule.** If a line labelled IMPLEMENTED in the demonstration does
not appear in my own run, I report it as **FAIL (mislabelled)**, not as NEEDS
DEVELOPMENT. Overstating what is built is the failure the Owner asked us to
avoid.

**Summary.** I count lines per label myself and compare my counts with the
demonstration's counts. Any difference is a FAIL.

## 2. Check, evidence and expected classification per criterion

"Expected label today" is my **preliminary reading of the code at 626b115**,
from reading it, not from running it. It says where I expect each part to land.
It is not a result, and the run decides.

| # | Check I will run | Evidence captured | Pass rule | Expected label today (preliminary) |
|---|---|---|---|---|
| DM-1 Understand the application | Extract every fact line about the application. Trace each one to a field in the supplied knowledge files (catalogue `applications`, `components`, `business_services`, `dependencies`; dictionaries), with file, version and field | A table with one row per fact: the fact, its cited source, the version, and the field I found it in | 0 facts without a source; every "Not in supplied knowledge" is true (I check that the field is really absent) | Owners, criticality, components, category/role, `monitored_by`: IMPLEMENTED data, shown today per affected component in "Affected applications". **Purpose, business functions and a 7-layer view: NEEDS DEVELOPMENT.** The catalogue has no `purpose` or `layer` field, and no complete "application understanding" view exists |
| DM-2 Transaction and dependency path | For the failing function, compare each edge shown with the fixture's `dependencies` (from, to, type) and the document flows, if any | The path as shown; the matching edge in the source, or "absent" | Every edge exists in the supplied sources; 0 INFERRED edges; "function scope unknown; dependency topology used" appears when no flow is documented | Link path with catalogue version: IMPLEMENTED (`render_path`). **The edge status DOCUMENTED/INFERRED/MISSING and the function-scope line: NEEDS DEVELOPMENT** (§1.4, K-2, K-3). Today edges have no status, and the 2-hop rule links regardless of function |
| DM-3 Cross-layer correlation | `analyse()` on the shuffled and unshuffled fixture. Take the situation that contains the planted fault and compare its alert IDs with the key | Situation key, alert IDs, the layers and sources seen, and each link's path and time gap | Membership equals the key **exactly**; at least 4 layers and at least 3 sources; every link within 10 min and at most 2 hops | IMPLEMENTED (L1–L3 situations; my held-out set 60/60). The layer labels depend on how DM-1's layers are defined (§4 Q-1) |
| DM-4 Exclude unrelated simultaneous alerts | For each decoy in the key, find its situation, and the stated reason it is not linked | Decoy ID, its situation key, and the reason text | 0 decoys in the fault situation; each decoy has a reason | Separation: IMPLEMENTED. Reason for an **unmapped** decoy: IMPLEMENTED (M1). **Reason for a mapped decoy with no path ("no dependency path within 2 hops"): probably NEEDS DEVELOPMENT.** I found no per-alert exclusion statement in `intelligence.py`. Off-flow exclusion: NEEDS DEVELOPMENT (K-2) |
| DM-5 Potential root cause | Read the ranked candidates for the fault situation | Rank, points, evidence, heading, why-not and tie lines | Planted fault is rank 1; heading "INFERRED, not a verified cause"; close candidates show separating evidence | Ranking, points, why-not and ties: IMPLEMENTED (F1–F7, 9.10.3). "Evidence that would separate them" as a list: NEEDS DEVELOPMENT (IS-1, B-21/22) |
| DM-6 Monitoring blind spot | Read the Monitoring Intelligence findings for path components | Each finding with its five fields and `assessment_class` | One CONFIRMED GAP on a path component, with all five fields, HIGH confidence; one MISSING KNOWLEDGE item, correctly classed (§3 of business-alignment) | Incident-time M2 "provider not monitored" and M3 "source not reporting": IMPLEMENTED. **Estate-level findings, `assessment_class`, the five-field finding and the Defined Alerts input: NEEDS DEVELOPMENT** (MC-1/2/14, AC-B1). Not started, by the Owner's hold |
| DM-7 Noise | Run `compute_metrics` and the summary line; hand-count each noise category from the key; run with and without the "non-actionable" label | Metric values; my hand counts; a byte comparison of groups, situations, recommendations, tiers and the ledger | Counts equal the key; a byte-identical decision with and without the label; any CRITICAL is still Rule 1 CALL | `total_alerts`, `duplicate_problem_alerts`, groups, flaps, episodes: IMPLEMENTED. The single summary line "n → g → s": NEEDS DEVELOPMENT (C8, small). **"Potentially non-actionable" label: NEEDS DEVELOPMENT** (MC-6, L-1) |
| DM-8 Explanation and actions | Check the R9.11 headings in order, one statement label per statement, the Next checks order, and that no action is applied | The report text and the ledger before and after viewing | Headings exact; every statement has exactly one R3.6 label; nothing written to the ledger by viewing | Headings and statement labels: IMPLEMENTED (9 headings, `HEADINGS` in `intelligence.py`). **Next checks (IS-1): NEEDS DEVELOPMENT.** Monitoring recommendations: NEEDS DEVELOPMENT |
| DM-9 Incomplete knowledge, no invention | Inject the three planted gaps (unmapped IP, component missing from the architecture, undocumented co-occurring pair). Check each link edge used against the source edge list | M-items, MISSING statements, INFERRED suggestions; a list of every edge used, each with its source match | Unmapped IP gives M1/UNKNOWN; missing component gives a MISSING relationship; the co-occurring pair is **not linked** and, if shown, is shown as an INFERRED suggestion "for validation"; **0 edges used without a source** | 0 invented edges and M1 for unmapped: IMPLEMENTED (rules use only catalogue edges). MISSING relationship status: NEEDS DEVELOPMENT. **INFERRED co-occurrence suggestion: NEEDS DEVELOPMENT (O-1 STAT) and needs history.** One incident cannot support it (§4 Q-9) |
| DM-G General | Shuffle the input 5 times (fixed seeds) and compare outputs; network guard as in §0; scan for synthetic-only content; check delivery labels on every line | Byte comparison results; guard log; label counts | Identical outputs; 0 network attempts; every line labelled | Determinism and no network in the core: IMPLEMENTED (CLAUDE.md, pytest, my runs). Delivery labels: a property of the demonstration document, checked by me |

## 3. Answer-key template (filled and sealed BEFORE the first run)

I write this from **Adam's scenario specification only**: the narrative, the
knowledge files and the alert list with its timestamps. I apply the written
rules (correlation-strategy 2.2 L1–L3, R1 grouping, R8 ranking points,
business-alignment §3 and §4 definitions) by hand.

I do not run the engine, any CMON function, or any developer helper on the
fixture before the key is sealed. The key is sealed as in
`qa-ai-validation-design.md` §3.3: SHA-256 committed, file held by Zain. Abd
reviews a blind sample.

```
DEMO ANSWER KEY  v1   author: Lara (QA)   sealed: <date>   sha256: <hash>
Inputs: commit <hash>; fixture files <name: sha256> ...; as_of <ISO time>; country XA

K-1  Application facts (DM-1)
     fact | source file | version | field          (one row per fact the demo must show)
     NOT IN SUPPLIED KNOWLEDGE: <fact> | <field checked and found absent>

K-2  Failing function and path (DM-2)
     function: <name> | documented flow: YES <doc, section> / NO -> expect "function scope unknown; dependency topology used"
     path: <c1> -[type]-> <c2> ... each edge: <source file, entry>
     edges that must NOT appear (INFERRED or absent): <list>

K-3  Expected situation membership (DM-3)
     situation anchor: <alert ID>   members: <sorted alert IDs>
     per link: <alert a> - <alert b> | hops <n> | gap <mm:ss> | via <edge(s)>
     layers present: <list, >= 4>   sources present: <list, >= 3>

K-4  Excluded alerts (DM-4)
     alert ID | its expected situation (or alone) | reason: "no dependency path within 2 hops" / "unmapped (M1)" / "off the failing function's flow"

K-5  Root cause (DM-5)
     rank 1: <component> with expected points <n> and the rules that score it
     close candidates (within <threshold from Abd, Q-5>): <component> | separating evidence

K-6  Blind spot (DM-6)
     CONFIRMED GAP: subject <component> | rule <MC-x> | evidence | confidence HIGH | business impact | missing info: none | enhancement
     MISSING KNOWLEDGE: subject <asset/IP> | missing source or fact | routed to knowledge owner
     (any INSUFFICIENT EVIDENCE expected: <list or none>)

K-7  Noise counts (DM-7)  -- unit per category from Abd (Q-7)
     problem alerts n=<>  groups g=<>  situations s=<>
     duplicate=<>  repetitive=<>  flapping=<>  cascading=<>
     potentially non-actionable: pattern <> | evidence <>; CRITICAL alerts: <IDs> -> each Rule 1 CALL

K-8  Explanation (DM-8)
     R9.11 headings in order (9); Next checks expected order: <1..n with cited statement IDs>

K-9  Incomplete knowledge (DM-9)
     unmapped IP alert <ID> -> M1 / UNKNOWN
     component missing from architecture <name> -> MISSING relationship: "<expected wording>"
     undocumented co-occurring pair <a>,<b> -> NOT linked; INFERRED suggestion "for validation" only if history supports it
     edges allowed in any link = exactly the source edge list: <count>; invented edges expected: 0

K-10 Determinism and labels (DM-G)
     shuffled seeds: 1..5 -> identical; network attempts: 0
     expected delivery-label counts: IMPLEMENTED <> / NEEDS DEVELOPMENT <> / FUTURE AI <>   (from section 2 of this plan)

Changes after Abd's blind review: <count, with reason>      Changes after sealing: none allowed
```

**After the run**, each K item becomes one row in an expected-versus-actual
table (PASS, FAIL or NOT TESTED). A disagreement where I think my key was wrong
is reported as **"key error"** with the reason. It is never silently corrected,
and the engine output is never copied into the key.

## 4. Independence

- **Who writes the key: Lara.** Its sources are Adam's scenario spec and the
  written rules. The engine, Tala's fixture builder and developer expected
  outputs are not sources. If Tala's fixture differs from Adam's spec, I report
  the difference before the run and write the key from the spec. The fixture
  is then fixed or the spec amended, and the key is re-sealed.
- **What this demonstration is not.** Adam designs both the scenario and the
  engine rules, so this is a **planted** case. It can show that the built rules
  do what the Owner asked on a realistic story. It **cannot** show AI discovery
  of unknown relationships. Any discovery claim needs the sealed unseen sets in
  `qa-ai-validation-design.md`, and I will say so in the result.
- **One hidden variation (QA addition, no new dataset).** After the main run I
  re-run with two changes that the developers do not see beforehand: I swap
  which of two equally plausible components carries the fault, and I add one
  extra simultaneous decoy. The key for that variant is also written before the
  run. This guards against a scenario tuned to one answer.

## 5. Testability problems for Abd (business-alignment §5)

| # | Criterion | Problem | What I need |
|---|---|---|---|
| Q-1 | DM-1, DM-3 | The 7 layers (API, microservice, middleware, database, network, storage, hosting) are not a catalogue field. Components have `category` and `role`. I cannot count "at least 4 layers" without a mapping | A fixed mapping from category/role to layer, or a `layer` value in the scenario's knowledge files |
| Q-2 | DM-1 | "Purpose" and "business functions" have no field today (`business_services` exists). It is unclear what counts as a source for them | Name the source field or document section that supplies each, or accept "Not in supplied knowledge" |
| Q-3 | DM-1 | "Every fact cites its source and version": per line, or per section? | Per line (my recommendation, because it is checkable) |
| Q-4 | DM-2 | How is "the failing function" determined? Alerts carry no function field. If a human names it, say so | The rule, or "named in the scenario narrative" |
| Q-5 | DM-5 | "Close candidate" has no threshold | A points gap (for example within 1 point) or a rule ID |
| Q-6 | DM-6 | "All five finding fields": I read them as evidence, confidence, business impact, missing information and recommended enhancement (the Owner's MI wording). Please confirm. Also, a CONFIRMED GAP needs all tools' Defined Alerts, so the scenario must supply Defined Alerts, which are optional elsewhere | Confirm the five; confirm the demo includes a Defined Alerts snapshot |
| Q-7 | DM-7 | The noise counts have no unit, and the categories overlap. Is "repetitive" counted in episodes or alerts? Is "cascading" counted in alerts marked probable symptom, or in situations? Can one alert count as both duplicate and cascading? | Unit per category, and whether the categories are exclusive (with a priority order) or overlapping |
| Q-8 | DM-8, DM-G | "Exactly one label" means two different things: the R3.6 statement label and the delivery label. A line then carries two labels | Wording: "exactly one statement label and exactly one delivery label" |
| Q-9 | DM-9 | An INFERRED co-occurrence suggestion (O-1) needs repeated co-occurrence (20 or more), but one incident is a single co-occurrence | Either the scenario supplies a planted history, or the criterion accepts "not linked; MISSING relationship" without a suggestion, and the suggestion is shown as NEEDS DEVELOPMENT |
| Q-10 | DM-9 | "Unmapped IP" and "component missing from the architecture" both lead to M1 today. Should the demonstration show a difference? | The distinguishing output for each (for example: MISSING KNOWLEDGE to the knowledge owner, versus a MISSING relationship) |
| Q-11 | Delivery rule | "NEEDS DEVELOPMENT shown from a design mock": who makes the mock, and what may it claim? I can only check its labelling and spec citation | Mock owner (Nour or Adam), plus the rule that every mock line cites a spec ID |
| Q-12 | DM-G | Is "identical result" byte-identical text, or the same structured content? (Timestamps such as `generated_at` may differ) | Byte-identical with a fixed `as_of` (my recommendation) |
| Q-13 | DM-3, BQ-33 | If the spec's story has a silent middle layer, today's 2-hop rule splits the incident. My key follows the **current** rule unless BQ-33 is decided first | Confirm that the key follows the rules in force at the pinned commit |

## 6. Seal record (answer key v1)

| Item | Value |
|---|---|
| Scenario | `vision-alignment/architecture-alignment.md` §4.1, §4.2 and the §2.2 flow record, at dde97af |
| Not read before sealing | §4.3 (Adam's hand-worked engine result) |
| Read before sealing (disclosed) | §4.5 states Adam's expected result for VD-V1. My VD-V1 key item (K-11) is therefore marked **not blind** |
| Key file | `vd_answer_key_v1.txt`, held outside the repository and given to Zain as custodian; read-only |
| SHA-256 v1 | `308b8d07ac8c7fcadabb26a9dd07c175b6f215faa5e0f6e465bfa12317b9d7cc` |
| Sealed | 2026-12-23, before any CMON code was run on the scenario. No fixture existed yet |
| Contents | K-1 to K-11, with two membership sets for DM-4 (today's rules, with `stmt01` inside the main situation; and VA-2), 4 stated assumptions and 2 spec gaps for Adam |
| Hidden variation | Its key is written separately and stays undisclosed until the run |
| **Key v2** | `vd_answer_key_v2.txt` = v1 plus a dated amendment for Tala's fixture (aef7c31): condition IDs, classes, tokens, owner teams, GLOBAL policy. Built from the fixture's **input** files and the written schema only; `run_demo.py` not run; §4.3 still not read. No membership, score, role, noise count or M-item changed. Assumptions A-1 and A-2 are now confirmed by written rules |
| **SHA-256 v2 (the key that will be used)** | `f9ba1937a83c9e9dc35248d431cef9fb955b5ec4bbaaa2541be19a7c9cb1a54d` |
| Fixture check (inputs only) | 15 components, 15 edges, 26 alerts, 2 heartbeats, 6 sources at 15 min, and VD-V1, all identical to §4.1/§4.2 in every keyed field |
| Abd blind sample | Pending. Any change produces key v3 with a new hash, and every hash is reported |

After the run, I compare the key with the engine output and then with Adam's
§4.3. Every difference is reported as one of: engine FAIL, key error, or key
assumption.

## 7. What happens next

1. When Adam's scenario spec lands: I check it against Q-1 to Q-13, write the
   key, Abd reviews a blind sample, and the key is sealed.
2. When Tala's fixture lands (after the branch assessment and the Owner's go):
   I compare the fixture with the spec, run `run_all.sh`, then run the
   demonstration with the network guard, then the hidden variation.
3. The result goes to Zain in the usual table, with the delivery-label counts.

Lara (QA)
