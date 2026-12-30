# QA design input: validating AI discovery with independent, unseen scenarios

**Author:** Lara (QA). **Date:** 2026-12-23. **Status:** design input only. Nothing
in this file has been run. Every capability below is **NOT TESTED** under this
design until a sealed set has been scored.

**Owner direction (sponsor-decisions.md, 2026-12-23, item 3):** AI validation must
include independent, previously unseen test scenarios in addition to planted test
cases, to show that the system can discover new patterns and relationships.

**What this file does not cover.** It does not cover the AI techniques, model hosting,
training data or learning mechanisms. Those are in Adam's dedicated AI
implementation roadmap (`docs/next-phase/ai-capabilities/ai-implementation-roadmap.md`,
11eea9c), and this file refers to it without restating it. The roadmap's §6.2
and Abd's business reassessment §10.5 step 6 already set the frame: Lara
authors, Abd reviews 20% blind, developers never see the sets, sets are sealed
and used once, results are reported separately from planted results, there are
at least 20 scenarios per family, and the final figures are left to QA. This
file **adopts** that frame. It adds only what both leave to QA: the
independence rules, the scenario families, the pass floors, and the report
format. Where this file is stricter, the difference is marked "(QA addition)". Capability
labels (RULE, STAT, AI) and statuses (IMPLEMENTED, PROPOSED, DEFERRED) are taken
from `docs/next-phase/ai-capabilities/revised-architecture.md` and
`docs/next-phase/monitoring-intelligence/business-reassessment.md` §10.5.

---

## 1. Why planted cases are not enough

A planted case is produced by a generator whose design the developers know or can
read: the planted-history generator, the mobile-banking oracle, and my own
`pi2_gate.py` and `heldout_corr.py`. Planted cases show that a method finds what
it was built to find. They cannot show discovery, for three reasons:

1. **Shared assumptions.** If the generator and the method share a model (for
   example Poisson recurrence, or the L1–L3 correlation rule), a pass proves
   consistency between the two, not discovery.
2. **Tuning leakage.** Once a set has been seen, the method can be tuned to it,
   even without anyone intending to.
3. **Rule shadowing.** Something a deterministic rule already finds is not a
   discovery, even when the AI component also reports it.

My own record shows the problem. My held-out correlation set (W10c part 1:
P@1 60/60, link precision and recall 1.000) shows that the L1–L3 engine is
**correct**. It shows nothing about discovery, because my oracle follows the
same L2/L3 rule. I will continue to report results like that as rule
verification, not as AI validation.

## 2. Two kinds of evidence, always reported separately

| Kind | Purpose | Producer | Visible to developers | Reuse |
|---|---|---|---|---|
| **Planted** (P) | Shows a method finds what it was designed to find; regression guard | Generators in the repo, QA scripts | Yes | Unlimited; runs in `run_all.sh` |
| **Unseen** (U) | Shows discovery of relationships and patterns that nobody predefined | Independent author (§3), sealed | No, until scored | **One gating use per set**, then the set becomes planted |

A capability's discovery claim needs a U pass. A P pass alone is reported as
"works on designed cases".

## 3. Authoring and holding out unseen scenarios

### 3.1 Who writes them

- **Author: Lara (QA)** (roadmap §6.2).
- **Blind reviewer: Abd (requirements-analyst),** for 20% of the answer keys,
  drawn at random by Zain (BR §10.5 step 6; validation-scenarios §c). Abd does
  not author. A reviewer who had written the items could not review them
  blind. Disagreements are settled before the seal, and the count of changed
  answers is reported.
- **Excluded from authoring and from seeing sets before scoring:** Omar and Tala
  (builders) and Adam (architect). They design and tune the methods, so they
  cannot also write the exam. The patterns used are not described to them
  either (BR §10.5 step 6).
- **Custodian: Zain (coordinator).** Zain holds the sealed sets and records the
  seal and the reveal in `sponsor-decisions.md`. Zain does not author.

### 3.2 When

- A U set is written **after** the method's design is frozen for the gate (the
  roadmap milestone in Adam's roadmap), and **before** the code tag being
  scored exists. Authoring therefore cannot follow the code.
- Each capability gate gets a **fresh** set. A scored set is revealed, is
  added to the planted suite as regression, and is never used to gate again.

### 3.3 Sealing (no network, no external service)

1. The author writes the scenario bundle (alerts, heartbeats, reference data)
   and, as a separate file, the **answer key**. The answer key is written
   **before any run**, including any run of the author's own.
2. Both files are stored outside the repository, in an access-controlled
   location inside the controlled environment that is readable only by the
   authors and Zain. They are never written to a developer worktree or to the
   scratchpad, because the scratchpad is not durable and is shared.
3. The SHA-256 of each file goes to the QA-only location, as roadmap §6.2
   says. **(QA addition)** The same hashes, which reveal nothing about the
   content, are also committed to the repository (in
   `docs/next-phase/reviews/`) on the seal date. This gives a public,
   time-stamped commitment that anyone can later check against the revealed
   set.
4. **Scoring is done by QA**, on a clean clone of the tagged commit, with the
   method treated as a black box: input files in, the method's proposals out.
   Developers do not attend the run and do not see the set until the result is
   published.
5. **Reveal:** after scoring, both files are committed next to the result, so
   the result can be reproduced.

### 3.4 Synthetic only

Every U set is synthetic, under CLAUDE.md, with fictional countries (XA, XB,
plus a fresh third country per set, for example XC or XD), hosts, people and
applications. Country separation holds inside every set. A scenario that needs
two countries is two independent per-country sets.

### 3.5 "Not produced by the planted generator": independence rules

A U set must satisfy all of these. I record a check of each in the result.

- **I-1 Different producer.** No code from `synthetic.py`, `mobile_scenario`,
  the planted-history generator or my P scripts is used. Sets are handwritten,
  or built by a one-off script the author writes for that set, which is sealed
  with the set.
- **I-2 Different structure.** At least half of the true items in each family
  use a mechanism that no generator in the repo produces. Examples: a lag that
  drifts over the period; a pattern that only appears on weekdays; a chain
  running through a component missing from the catalogue; a renamed source; a
  cause that alternates between two components.
- **I-3 Out of range.** This extends the roadmap's distribution comparison
  (topology size, rates, vocabulary overlap). For every repo generator, at
  least one numeric property per family (rates, lags, cluster sizes, periods)
  lies outside the range that generator draws from. I state which property
  and the two ranges. Vocabulary overlap (titles, condition text) with the
  planted generators is reported as a share of tokens.
- **I-4 Rule-invisible truth.** Every true item counted towards discovery is
  confirmed **not** found when AI and STAT discovery are switched off (rules
  only). Items the rules find are scored separately as "rule-covered" and never
  count towards discovery. This is the incremental-recall principle of
  business-reassessment §10.5, step 2.
- **I-5 Decoys.** Each set contains decoys, written into the answer key: pairs
  that co-occur by coincidence or through a shared external cause (for example
  a maintenance window or a common upstream event that is announced), periodic
  noise, and look-alike text with a different meaning. Proposing a decoy is a
  false discovery.
- **I-6 Clean estates.** Each family also gets at least one estate with no true
  items, as a negative control.

## 4. Scenario families

"Status today" is copied from the source documents, not from my runs. A family
whose capability is DEFERRED stays NOT TESTED until the capability exists.

| Family | Capability | What a true item is (rule-invisible) | Decoys and controls | Status today |
|---|---|---|---|---|
| U-SR1-a | SR-1 hidden relationships | Stable lagged co-occurrence between two components with **no catalogue edge**, including a lag that drifts and a chain through an uncatalogued component | Coincident pairs under a shared announced change; pairs already linked by L1–L3 (rule-covered) | STAT miner PROPOSED |
| U-SR1-b | SR-1 alias discovery | The same component reported under two names by two sources, with no alias entry | Two genuinely different hosts with similar names | PROPOSED |
| U-SR3-a | SR-3 recurring patterns | A cross-resource sequence (A then B within a window) recurring irregularly; a weekday-only pattern; a pattern spread across components of one application | Random repeats at matching volume; flapping already marked by R1.20 (rule-covered) | Rules IMPLEMENTED (repeat grouping, T8, PI-1); mining PROPOSED |
| U-SR4-a | SR-4 prediction | A precursor alert type that precedes the target with a lead time **not** used by any repo generator; a regime change (the rate doubles after a planted change) | Precursors that occur equally often before non-events; a target with no precursor | PI-2 built, hidden (SDN-11); precursor rules PROPOSED |
| U-SR6-a | SR-6 similar case and probable root cause | A new incident whose true nearest past case shares the **failure mechanism** but not the title wording or the source | A past case with near-identical wording but a different cause | F1–F7 IMPLEMENTED (rule ranking); K1 similarity PROPOSED |
| U-AD1 | AD-1 learned monitoring profiles | A component that lacks a check its behavioural peers all have, where the peer group is **not** a defined role (so the §5 counted baseline cannot see it) | A component whose missing check is justified by a recorded exception | DEFERRED |
| U-AD2 | AD-2 hidden unmonitored dependency | As U-SR1-a, where the upstream component has **no** definition | An upstream component whose definition exists but is silent (covered by the rule checks) | STAT PROPOSED, AI DEFERRED |
| U-AD3 | AD-3 definition behaviour anomaly | A rule whose firing rate shifts abruptly after a planted change; a rule that goes silent while its component keeps failing on other signals | Seasonal changes in rate; a rate shift explained by an announced maintenance window | PROPOSED |
| U-AD4 | AD-4 semantic duplicates | Two rules in different tools, with different wording, that watch the same condition | Same wording, different metric or scope | DEFERRED |
| U-AD5 | AD-5 late detection | The first alert arrives long after the probable start shown by other signals | Incidents with no earlier signal at all | DEFERRED |
| U-AD6 | AD-6 threshold ranges | A threshold that is never crossed despite real failures, or is crossed on every normal day | Thresholds that differ by application but are justified (thresholds are dynamic and application-specific) | DEFERRED (needs SDN-7 metrics) |
| U-AD7 | AD-7 prioritising findings | A set of findings with sealed true value (later outcomes); the ranking should put high-value findings first | Findings with high counts and low value | DEFERRED (needs 3 months of MI feedback) |
| U-AD8 | AD-8 (proposed by Adam, pending Abd) | Anomalies in failure modes that no definition covers | Clean estates | NOT DEFINED until Abd confirms |

**Sample size.** At least **20 scenarios per family across at least 2
synthetic country profiles** (roadmap §6.2). **(QA addition)** Those scenarios
must also hold at least **200 true items per family** between them, plus decoys
equal in number to the true items, plus at least 5 clean estates. Without the
item count, a Wilson lower bound on 20 items is too wide to support a gate
(at n = 20, even 20 of 20 gives a lower bound of only 0.84). Writing 200 items
by hand is not realistic, so the author writes scenario **templates** by hand
and instantiates them with the sealed one-off script (I-1). The independence
rules apply to the templates.

## 5. Scoring

### 5.1 Metrics per family

- **Discovery recall** = rule-invisible true items found / rule-invisible true
  items (I-4).
- **Precision** = true proposals / all proposals, with decoy proposals counted
  as false.
- **False discovery on clean estates**: the number of proposals.
- **Ranking families (SR-6, AD-7):** top-1 and top-3 hit rates, both reported.
- **Prediction (SR-4):** Brier score against `naive_recent`, and calibration
  per 5-bin with at least 20 cases (the PI-2 gate of sprint-plan 9.10.7).
- **No regression:** rule-check and Alert Intelligence outputs are identical
  with discovery on and off (AID-B3, AC-MI-1).

### 5.2 Pass conditions (my SRQ-3 conditions, applied to U sets)

For every proportion I report the observed value **and** its Wilson 95% lower
bound. A target passes only if the lower bound clears the floor.

| Target as written | Floor on the Wilson 95% lower bound | Example pass marks (k of n) |
|---|---|---|
| 0.90 (AC-SR1-5, AC-SR3-6, AC-SR6-4, AC-OI-1/5) | ≥ 0.85 | 180/200, 92/100, 48/50 |
| Precision 0.80 (MI §10.5) | ≥ 0.75 | 163/200, 84/100 |
| Incremental recall 0.70 (MI §10.5) | ≥ 0.65 | 144/200, 75/100 |

- **Minimum n = 200 items and 20 scenarios per family.** Below that the result
  is reported as "indicative" and cannot pass a gate.
- **Decoys:** at most 0.05 of decoys proposed.
- **Clean estates:** zero false discoveries for AD-2 to AD-4 (the proposed
  allowance). Zero findings in n checks is reported with its rule-of-three
  upper bound of 3/n. Zero is not presented as a rate of 0.
- **Determinism:** two runs on the same set, and one run on shuffled input
  order, give identical proposals. For AI methods with any stochastic step,
  the seed is fixed and recorded, and a second seed is also reported.
- **Explainability (AID-B1, ADR-001):** every proposal shows its method label
  (STAT or AI) and the evidence (dependency, timing, counts). A proposal
  without evidence is scored as false, even if it is correct.
- **Human oversight:** a pass makes a capability **eligible** for shadow mode.
  It never lets the capability change a recommendation, tier, trigger or
  escalation rule. That stays with the deterministic rules (ADR-001; Owner
  direction 3).

### 5.3 What stays NOT TESTED

- Any family whose capability is DEFERRED or not yet built.
- Any family where independence rule I-1 to I-6 was not met. A set that fails
  independence is reported as P, not U.
- Real-world accuracy in general. Synthetic U sets show discovery on synthetic
  data only. Real performance comes from the pilot (owner feedback, counted, no
  claim below 30 records; business-reassessment §10.5, step 5).

## 6. How a pass is reported to the Owner

One page per gate, written by QA:

1. **Headline per family:** PASS, FAIL or NOT TESTED, labelled "synthetic test
   result, unseen set".
2. **Table:**

   | Family | Method label | n items / scenarios | Discovery recall (Wilson LB) | Precision (Wilson LB) | Decoys proposed | Clean-estate false discoveries (upper bound) | Rule-covered items (not counted) | Result |

3. **Seal record:** seal date, SHA-256 values, reveal date, authors, and the
   confirmation that the builders did not see the set before scoring.
4. **Independence check:** I-1 to I-6, one line each with the evidence (for
   example "I-3: lag 45–90 min; repo generator range 0–10 min").
5. **Five worked examples:** two discoveries, one miss, one decoy that was
   correctly rejected, and one false proposal if any. Each example shows the
   evidence that the operator would see.
6. **Planted results**, in a separate, lower section, so they are never read
   as discovery.
7. **Limits:** synthetic only, no claim of operational accuracy, and which
   families are NOT TESTED and why.

Failures go to cmon-builder (Tala for intelligence) as usual, with the
revealed set as the reproducible input. Unclear truth definitions go to Abd.

## 7. Open questions

| # | Question | For |
|---|---|---|
| AV-1 | Confirm Zain as custodian, and the random draw of Abd's 20% blind sample by Zain. | Owner |
| AV-2 | Where is the access-controlled store for sealed sets inside the controlled environment? (Not the repo, and not the scratchpad.) | Zain, Adam |
| AV-3 | Confirm the floors in §5.2. These are QA's final figures, as roadmap §6.2 and BR §10.5 ask: keep the proposed 0.70 recall and 0.80 precision as targets, and pass only if the Wilson 95% lower bounds reach at least 0.65 and 0.75 at n ≥ 200. | Owner, Abd |
| AV-4 | Confirm AD-8 as a family, or drop it. | Abd |
| AV-5 | Confirm the seal points: one fresh set before each Phase B gate, and a second fresh set before each Phase D gate (roadmap §3 phase table, which requires the unseen set at both). | Adam |

Lara (QA)
