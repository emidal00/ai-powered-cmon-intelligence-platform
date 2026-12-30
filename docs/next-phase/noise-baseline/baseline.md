# Noise-reduction baseline by knowledge level (Phase 1)

Written by Tala (Dev-2). This is an assessment and a measurement only: nothing in `src/` or
`tests/` was changed. Line references are to `src/cmon/` at `aef7c31`. Every figure is a
synthetic test result.

Noise categories follow Abd's definitions (`vision-alignment/business-alignment.md` §4).

To rerun (deterministic; about 5 s):

```
PYTHONPATH=src python docs/next-phase/noise-baseline/build_datasets.py   # rebuild the datasets
PYTHONPATH=src python docs/next-phase/noise-baseline/run_baseline.py     # table; add --json for every figure
```

`run_baseline.py` asserts nothing. It exits 1 only if a safety invariant fails.

## 1. Summary

Basic noise reduction already runs on raw alerts with **no reference data**. It works out
duplicates, cross-source duplicates, groups, episodes, repetition, flapping and a
recommendation per group and per situation. With no reference data,
`analyse()` substitutes the BASE vocabulary and the global policy (`intelligence.py:329`,
`reference.py:1667`).

On the hand cases at level none, every duplicate, cross-source, repetitive and flapping
case comes out as constructed. All safety invariants hold on every dataset at every
level.

Knowledge **does not change grouping or episodes** on these datasets. The group and
episode counts are identical at none, partial and full. Knowledge adds three things:

- **Cascades.** Topology links need a catalogue path, and the catalogue must include
  every component on that path.
- **Same-component situations.** These need the component to be mapped.
- **Validated recovery.** This needs a source registry and heartbeats.

What does not work without knowledge, by design:

- cross-resource cascades;
- impact and criticality, which stay UNKNOWN;
- recovery validation.

What does not work at all today:

- flapping as a historical count, because R1.20 counts only cycles in the 60 min before
  `as_of`;
- a "potentially non-actionable" label (proposed, not approved);
- multi-day patterns (O-2, proposed).

## 2. What works at each knowledge level

**Levels:**
- **(a) None:** raw alerts only, as `cmon.demo` runs them.
- **(b) Partial:** a catalogue with some resources unmapped.
- **(c) Full:** catalogue, dictionaries, sources and heartbeats.

**Stages:**

| Stage | (a) None | (b) Partial | (c) Full | Where |
|---|---|---|---|---|
| Country partition | yes | yes | yes | `intelligence.py:269`–`306` (partition first); grouping key `grouping.py:250` |
| Classification (problem / recovery / unclassified) | yes: source state, then BASE phrases | yes | plus dictionary phrases | `classify.py:82`–`94`; `grouping.py:214`–`218` (country vocabulary, else BASE) |
| **Duplicate** grouping (same resource, category, country; title similarity ≥ 0.6; 5 min window anchored on the first alert) | yes | yes | yes. The dictionary changes tokens only through synonyms and noise words. | `grouping.py:221`–`291`; `similarity.py:57` |
| **Cross-source** duplicates | yes: source is not part of the key | yes | yes | `grouping.py:250`–`270` |
| Recovery linking to its problem | yes, by tokens | yes | by `condition_id` when both match a dictionary condition | `grouping.py:294`; `classify.py:121`–`136` |
| Episodes (groups chained within 30 min) | yes | yes | yes | `lifecycle.py:195`–`241` |
| **Repetitive**, within an episode (several groups) | yes | yes | yes | `lifecycle.py:221`–`233` |
| **Repetitive**, across episodes (same key) | counted by the T8 key; shown only after an approval (T8) or in PI-1 | same | same | `intelligence.py:561` (PI-1); `followup.py` T8 |
| **Flapping** (3 or more cycles in `[as_of − 60 min, as_of]`, R1.20) | yes | yes | yes | `lifecycle.py:285`–`308` |
| Recovery **validated** (V1–V5) | **never**: no source report on record (V2) | never | yes, when heartbeats exist | `lifecycle.py:345`–`357` |
| Related-condition hint ("same condition on another resource … not established") | yes, catalogue-free | yes | yes | `briefing.py:199`–`216` |
| **Cascading** (situation across components, probable-symptom role) | **no**: unmapped resources are never linked (R7.11, R8.7) | only along paths whose components are all catalogued | yes | `correlation.py:254`–`276` (`eligible` needs `is_mapped`, `reference.py:1400`) |
| Same component, two conditions in one situation | no: unmapped | for mapped resources only | yes | `correlation.py:265`–`266` (path `()`) |
| Recommendation per group (Rules 1–4) | yes | yes | yes | `briefing.py:241`; Rule 1 at `briefing.py:167` |
| **Potentially non-actionable** | Rule 4 NO ACTION only; no label | same | Rule 1R also needs K0–K6 data | `briefing.py`; `intelligence.py:986` |
| Equivalence classes (one review per class) | yes, global profile (WARNING) | yes | plus application profiles | `acknowledgement.py:252`; `reference.py:1105`, `:1256` |
| Impact, criticality, contacts | UNKNOWN | UNKNOWN for unmapped resources | yes | `intelligence.py:1151`, `:1205` |
| Totals line "n alerts … → g groups … → s situations" | yes | yes | yes | `intelligence.py:1704` (text report) |

**Where the code needs reference data or degrades without it:**

- **`analyse()`** never needs it. A country without reference data gets
  `empty_reference` (`reference.py:1667`): BASE vocabulary, global policy and global review
  profile. Every resource is then unmapped. Each episode becomes its own situation, with M1s
  and UNKNOWN impact.
- **Recovery** is never validated without a registered source and heartbeats. This is the
  safe outcome: "silence is never recovery".
- **The web app** analyses only the `mobile` dataset (`web/server.py:89`–`95`). The raw-alert
  datasets (`shift`, `demo`, `synthetic`) go through `group_alerts` and `build_briefing`
  only (`web/server.py:72`–`86`), so they have no episodes, flapping or Situations view. The
  engine already supports this with no reference data, so the gap is in `server.py`
  (Omar's file).
- **Aliases** (C2) are validated against the catalogue. They only take effect once a
  catalogue exists.

**What progressive enrichment changes at each level:**

| Added knowledge | Effect measured on the hand cases | What else it would change |
|---|---|---|
| Aliases | — (not in these datasets) | Cross-tool names fold into one resource, so more cross-source duplicates and fewer unmapped alerts (V-ALIAS: 5 situations become 4) |
| Catalogue, partial | Unmapped problem groups 27 → 9. Cascade still 3 situations, because xc-pay-db01 is missing. | Criticality, impact fields, contacts for mapped resources |
| Catalogue, full | Cascade becomes 1 situation with 2 probable symptoms. Same-component conditions join (H-02 with H-03). Situations 21 → 18. | Impact paths, dependency graph |
| Dictionaries | Groups and episodes unchanged. Recovery links by `condition_id`. The generator's repeated-key count rises (18 → 20, 17 → 18, 13 → 14), because reworded titles map to one condition. | F4 cause hints in ranking; per-condition policy |
| Sources and heartbeats | Validated recoveries 0 → 2 | M2 and M3 monitoring lines; V2 evidence |
| Flows (proposed, K-2) | not available | Scope cascades to the affected function (VA-1/VA-2) |

## 3. Datasets (`datasets/`)

All data is synthetic. Every dataset has a `truth.json` declared from how it is built,
never from the engine's output.

| Dataset | Content | Countries | Knowledge levels |
|---|---|---|---|
| `gen-s1`, `gen-s2`, `gen-s3` | `generate_dataset(60, seed=1..3, related_ratio=0.3)`, 183–202 alerts each. Truth = the generator's `expected_groups`. | AE, IQ, JO, SA | Partial: every other resource catalogued. Full: all resources plus one dictionary per country. No topology, because the generator has none. |
| `hand` | 40 alerts, 13 cases, at least one per noise type: NOTDUP-RES, NOTDUP-COND, DUP-SAME, DUP-XSRC, TWIN-XD, REP-GROUPS, REP-EPISODES, FLAP, CASCADE, UNRELATED, UNMAPPED, NONACT, CRITICAL. `as_of` 12:00. | XC, XD | Partial: no xc-pay-db01, xc-hr-app01 or xc-pay-app02, no dictionary, no sources. Full: catalogue with edges, dictionary, sources, and heartbeats every 5 min. |
| `hand-t1040` | The same cases cut at `as_of` 10:40, while FLAP is inside the R1.20 window | XC, XD | as `hand` |

The XD twin reuses the resource name `xc-hr-app01` on purpose. Country separation must hold
even with identical resource IDs (R10.2), and the briefing's country-prefix note fires.

## 4. Baseline (current engine)

Output of `run_baseline.py` at `aef7c31`.

**Column key:**
- **Volume:** prob = problem alerts; grp = problem groups; eps = episodes; sit = situations;
  a/grp and a/sit = problem alerts per group and per situation.
- **Noise:** dup = duplicates collapsed; xsrc = cross-source groups; rep = episodes with
  more than one group; rkey = keys in more than one episode; flap = flapping at `as_of`;
  fc2+ = episodes ever at 3 or more cycles; casc = multi-component situations;
  symp = probable symptoms; rel = groups with the related-condition hint.
- **Knowledge and accuracy:** unmap = unmapped problem groups; pairP and pairR = grouping
  pair precision and recall against the truth.

```
dataset    level     alerts  prob  grp  eps  sit  a/grp  a/sit  dup xsrc  rep rkey flap fc2+ casc symp  rel unmap  pairP  pairR  CALL/MON/NO  safety
gen-s1     none         202   202   82   82   82   2.46   2.46  120   61    0   18    0    0    0    0   44    82    1.0    1.0  25/51/6      PASS (crit 26, shuffle 5/5, demo-path equal)
gen-s1     partial      202   202   82   82   82   2.46   2.46  120   61    0   18    0    0    0    0   44    36    1.0    1.0  25/51/6      PASS (crit 26, shuffle 5/5)
gen-s1     full         202   202   82   82   82   2.46   2.46  120   61    0   20    0    0    0    0   44     0    1.0    1.0  25/51/6      PASS (crit 26, shuffle 5/5)
gen-s2     none         201   201   76   76   76   2.64   2.64  125   59    0   17    0    0    0    0   32    76    1.0    1.0  22/42/12      PASS (crit 27, shuffle 5/5, demo-path equal)
gen-s2     partial      201   201   76   76   76   2.64   2.64  125   59    0   17    0    0    0    0   32    37    1.0    1.0  22/42/12      PASS (crit 27, shuffle 5/5)
gen-s2     full         201   201   76   76   76   2.64   2.64  125   59    0   18    0    0    0    0   32     0    1.0    1.0  22/42/12      PASS (crit 27, shuffle 5/5)
gen-s3     none         183   183   76   76   76   2.41   2.41  107   53    0   13    0    0    0    0   32    76    1.0    1.0  14/59/3      PASS (crit 14, shuffle 5/5, demo-path equal)
gen-s3     partial      183   183   76   76   76   2.41   2.41  107   53    0   13    0    0    0    0   32    39    1.0    1.0  14/59/3      PASS (crit 14, shuffle 5/5)
gen-s3     full         183   183   76   76   76   2.41   2.41  107   53    0   14    0    0    0    0   32     0    1.0    1.0  14/59/3      PASS (crit 14, shuffle 5/5)
hand       none          40    35   27   21   21    1.3   1.67    8    2    2    2    0    1    0    0    2    27    1.0    1.0  3/17/1      PASS (crit 1, shuffle 5/5, demo-path equal)
hand       partial       40    35   27   21   21    1.3   1.67    8    2    2    2    0    1    0    0    2     9    1.0    1.0  3/17/1      PASS (crit 1, shuffle 5/5)
hand       full          40    35   27   21   18    1.3   1.94    8    2    2    2    0    1    1    2    2     2    1.0    1.0  3/14/1      PASS (crit 1, shuffle 5/5)
hand-t1040 none          28    24   17   11   11   1.41   2.18    7    2    2    1    1    1    0    0    2    17    1.0    1.0  2/9/0      PASS (crit 0, shuffle 5/5, demo-path equal)
hand-t1040 partial       28    24   17   11   11   1.41   2.18    7    2    2    1    1    1    0    0    2     4    1.0    1.0  2/9/0      PASS (crit 0, shuffle 5/5)
hand-t1040 full          28    24   17   11   10   1.41    2.4    7    2    2    1    1    1    0    0    2     0    1.0    1.0  2/8/0      PASS (crit 0, shuffle 5/5)
```

**Hand cases** (problem groups, then the true count in brackets, then situations):

| Case | Level none | Level partial | Level full |
|---|---|---|---|
| NOTDUP-RES, NOTDUP-COND | 2 (2) / 2; 1 (1) / 1 | same | same, but H-03 joins H-02's situation (same component) |
| DUP-SAME, DUP-XSRC, TWIN-XD | 1 (1) / 1 each | same | same |
| REP-GROUPS | 4 (4) / 1 | same | same |
| REP-EPISODES | 4 (4) / 4 | same | same |
| FLAP | 4 (4) / 1. Flap count 3; **not flapping at 12:00**, flapping at 10:40. | same | same |
| CASCADE | 3 (3) / **3** | 3 (3) / **3** | 3 (3) / **1** |
| UNRELATED, UNMAPPED, NONACT, CRITICAL | as constructed, each separate | same | same |

**Safety invariants**, on all 15 runs:
- 0 lost and 0 doubled alert IDs;
- 0 cross-country groups or situations;
- every CRITICAL alert is in a CALL group and a CALL situation (68 distinct CRITICAL alerts, 204 checks over the
  15 runs);
- the output is identical under 5 seeded shuffles;
- at level none, the problem groups equal those from `group_alerts` alone, the `cmon.demo`
  path.

**Findings:**

1. **Grouping is exact on all datasets.** Pair precision and recall are 1.0 against the
   declared truth at every level. Reduction is 2.4–2.6 problem alerts per group on the
   generator shifts, and 1.3 on the hand set, which is built for variety rather than
   volume.
2. **Situations add reduction only with topology.** On the generator shifts there are as
   many situations as groups, because the generator has no topology. On the hand set
   situations fall 21 → 18 only at full.
3. **Partial knowledge gives no partial cascade.** One missing component on the path
   (xc-pay-db01) keeps the cascade as 3 situations. Nothing is guessed (R8.7). This is
   correct, but a reason to make catalogue gaps visible.
4. **Flapping is a recent-window rule.** FLAP has 4 cycles but reads "flapping" only while
   the cycles fall in the 60 min before `as_of` (R1.20). A shift report at 12:00 shows flap
   count 3 and "not flapping". Abd's §4 definition says "within the flap window" without
   anchoring it to `as_of`.
5. **Recovery validation needs heartbeats.** Validated recoveries stay 0 until sources and
   heartbeats are supplied (0 → 2 at full). This is safe, but it means "recovered quickly"
   cannot be confirmed from raw alerts.
6. **Repetition across episodes is counted but not surfaced.** On the generator shifts,
   13–20 keys recur as separate episodes. Today this appears only through PI-1 (per
   situation) and T8 (after an approval).
7. **The web app's raw-alert datasets do not use `analyse()`.** Without reference data they
   show groups and recommendations only, with no episodes, flapping or situations, even
   though the engine supports all three.

## 5. Phase 2 candidates (P2-1 and P2-2 done; the rest not started)

| # | Change | Requirement it satisfies | Owner | New rule? |
|---|---|---|---|---|
| P2-1 | Synthetic generator gains seeded noise options: recoveries and flapping cycles, repetitive episodes beyond the episode gap, and an optional topology with cascades plus a matching catalogue. This lets the baseline run at volume. | CLAUDE.md conventions (seeded synthetic generator); business-alignment AC-C1 | Tala (`synthetic.py`) | No |
| P2-2 | Move the baseline invariants into `tests/` as regression tests over these datasets: groups and episodes identical across knowledge levels, safety invariants, hand-case counts. | R1.10, R10.2, CLAUDE.md determinism; Rule 1 (CRITICAL never hidden) | Tala (`tests/`) | No |
| P2-3 | Raw-alert web datasets analysed with `analyse()` (no reference data), so episodes, flapping and the Situations view appear | R10.x scoping unchanged; uses the existing engine | **Omar** (`server.py`) | No; Omar's file |
| P2-4 | Same-resource episodes of an **unmapped** resource joined into one situation (path `()` needs no catalogue) | Conflicts with R7.11 and R8.7 ("takes part in no link") | Adam and Abd | **Yes** |
| P2-5 | A historical flapping count (cycles over the run, not just the last 60 min) | R1.20 is anchored on `as_of` | Abd and Adam | **Yes** |
| P2-6 | A "potentially non-actionable" context label | business-alignment §4 (proposed; MC-6, L-1) | Abd and Adam | **Yes** (not approved) |
| P2-7 | Cross-episode repetition summary per run (from the T8 key) | O-2 is proposed; BQ-4 display decision open | Abd | **Yes** |

Within approved scope and non-overlapping with Omar: **P2-1 and P2-2**. P2-3 is Omar's.

Done: P2-1 is `cmon.synthetic.generate_noise_dataset` (CLI option `--noise-cases`), with
tests in `tests/test_synthetic.py` (`test_p2_1_*`). P2-2 is `tests/test_noise_baseline.py`,
which pins this baseline's safety invariants, level-independence of groups and episodes, and
the hand-case counts in section 4. If a change moves these numbers, update this file and that
test together.
P2-4 to P2-7 need a rule decision first.
