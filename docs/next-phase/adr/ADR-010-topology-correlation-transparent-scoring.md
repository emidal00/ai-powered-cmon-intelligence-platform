# ADR-010: Cross-source correlation by catalogue topology and transparent scoring

**Status:** proposed by the Architect (v2). Pending independent BA and QA review, and sponsor sign-off on weights (D18).  
**Date:** 2026-12-22

## Context
The sponsor brought forward cross-source correlation and explainable recommendations. The demonstration must distinguish symptoms from probable root causes without a hardcoded answer. There is no labelled operational data to train or validate a learned model.

## Decision
- Link problem groups into *situations* when they are in the same country, mapped, at or above WARNING, within 10 minutes of each other, and on the same component or connected by a directed catalogue path of at most 2 hops.
- Rank candidate components with six printed, additive features: deepest affected (+3), explains others (+0–3), earliest (+2), condition-class hint (±1), corroborated (+1), highest severity (+1). Ties are broken deterministically.
- Always show alternatives, probable symptoms, conflicting evidence and missing information.
- Never state a cause as fact. The output is INFERRED with fixed confidence wording.

Details are in correlation-strategy.md.

## Alternatives considered
- **Time-only clustering**: simple, but merges unrelated concurrent noise and gives no direction. Rejected.
- **Bayesian or learned causal model**: potentially better, but opaque and unvalidated without labelled data. Deferred until approved feedback with confirmed root causes exists.
- **Topology without scoring** (deepest affected only): too brittle when the catalogue misses edges or a provider is silent. Rejected in favour of multiple printed signals.

## Consequences
Operators can recompute every ranking by hand. Quality depends on catalogue completeness, and the weights are hand-set. Both limits are made visible through missing information and the alternatives list, and are revisited after the pilot (D18).

---

## Amendment v3 (W5g, 2026-12-22): cross-tool resource aliases (C2) and edge classes (C1)

**Status:** proposed by the Architect. Covered by the Owner's direction of 2026-12-22, which made cross-source correlation a priority, for a synthetic-only build (Zain's reading, recorded in sprint-plan §9.10). Subject to independent BA and QA review, as every record is. Full rules: sprint-plan §9.10.1.

### Context
Topology linking works only when every monitoring tool reports a resource under its catalogue name. A second tool that calls `mb-db-01` `MBDB01` produces an unmapped alert (M1/M1s). That alert is never correlated, so the cross-source evidence that strengthens a ranking (F5) is lost. The catalogue already types every dependency (`calls`, `stores_in`, `runs_on` and so on), but that typing is not exposed in a form the UI can group by.

### Decision
1. **C2: aliases are country reference data.**
   - Each country has an optional `<COUNTRY>/aliases.json` (`cmon.aliases/1`). Entries map an exact `(source, name)` to a component of **that country's** catalogue.
   - The file is approved by three people like the catalogue (ADR-006, ADR-011), and only APPROVED files load.
   - The following are load errors: an alias pointing into another country, a duplicate pair, a name equal to a catalogue ID, or a source without a name.
2. **Resolution happens once, at the entry of the country analysis.**
   - It runs after the country partition and before grouping, over alerts and heartbeats.
   - A resolved alert keeps its `alert_id` and every field except `resource_id`. The name the tool reported, and the alias version used, are kept on the alert as the reserved attributes `cmon_observed_resource_id` and `cmon_alias_ref`, and the operator sees them in the group line. Underscores, because alert attribute names allow only `[a-z0-9_]`. An input alert that already carries a `cmon_` attribute is refused.
   - Downstream modules see one name by construction. No second lookup path exists that could drift.
   - A name that is not in the catalogue and not in the alias table stays unmapped. Matching is exact: no case folding, no fuzzy matching, no guessing.
3. **C1: edge classes are labels only.**
   - A fixed table, "edge classes v1", maps each dependency `type` to one of `runtime`, `data`, `hosting`, `storage`, `network` or `auth`.
   - The label is shown on graph edges. It changes no hop limit, window or score.
4. **Not decided here.** Per-class hop limits and windows, maintenance windows, and time-lag profiles (C3, F8) are deferred. Each needs evidence CMON does not yet collect: a labelled false merge, D20 CMDB data, or confirmed root causes (at least 30 per edge class).

### Invariants kept
- **Country separation.** An alias can only point inside its own country's catalogue, and resolution runs after the partition.
- **Evidence.** Every alert ID is still in exactly one group, and the original name is preserved.
- **Determinism.** Resolution is a pure function of the alert and the approved alias version.
- **Rules.** No recommendation, tier, trigger or class rule changes. Without an alias file, the output is unchanged.

### Alternatives considered
- **Resolve inside correlation only.** Fewer touched lines, but every module that asks "is this mapped?" would need its own lookup. That risks a component being mapped in the ranking and "not in catalogue" in the affected applications. Rejected.
- **Fuzzy or case-insensitive matching.** Finds more links, but the links are unexplainable and some are false. Rejected: an unmapped name stays visible through M1s and is fixed by an approved alias.
- **One alias per name across all sources.** Simpler, but the same name from two tools can mean two different things. Rejected.

### Consequences
- Group and situation IDs of aliased groups use the canonical name, so they change when the alias version changes. `situation_key` stays stable.
- An alias version change is a reference-data change. The follow-up comparator already explains it (sprint-plan §9.6.6, B′), so no new trigger is needed.
- Alias quality depends on owner upkeep. A missing alias shows up as an unmapped alert (M1/M1s), never as a wrong link.
- Synthetic demonstration: variant V-ALIAS. The base data is unchanged.
