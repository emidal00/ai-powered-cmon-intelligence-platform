# Offline ML feasibility on synthetic history (Omar, Sprint 2)

Assessment only. No ML is in `src/` or the product, and none goes in without the Owner's review.
Everything here runs offline with no network calls. Tiers follow Adam's
`sprint-1/capability-classification.md`: RULE-BASED (T1), STATISTICAL (T2), ML (T3).

**How to rerun.** `PYTHONPATH=src python docs/next-phase/sprint-2/ml-feasibility/run_experiments.py [--json]`.
It takes about 2 s and uses the standard library only.

**The history.**
- `generate_noise_dataset(cases_per_kind=20, seed)` gives about 20 days in JO and IQ, with planted
  duplicate, flapping, repetitive and cascade cases.
- Seeded background alerts are added (about 0.6 per hour per country, 30 resources, reworded titles).
- Each experiment then plants its own targets.
- Seeds 1–5 are used; the predictive experiment trains on seeds 1–5 and tests on unseen seeds 6–10.
- **Every figure is a synthetic test result.** Real data will be noisier.

| Technique | Candidate method | Data needed | Result (5 seeds) | Verdict |
|---|---|---|---|---|
| **Anomaly detection** (alert-volume bursts) | STATISTICAL: robust z-score of hourly problem-alert counts against the trailing 7-day median and MAD (`statistics`), flagged at z ≥ 4. Later on-premises option: scikit-learn `IsolationForest` over several features. | At least 7 days of history per country (2–4 weeks for weekly seasonality). No labels. | Planted bursts (12–20 alerts in 1 h, 6 per country per seed): **precision 0.91, recall 1.00** (60 TP, 6 FP, 0 FN). The 6 false positives are planted duplicate/cascade cases, which are real bursts that are already grouped. | **Feasible now, as statistics.** ML is not needed until several features are combined. |
| **Clustering** (differently worded titles, same condition) | (a) ML-lite: titles co-occurring in the same rule group, linked across history with union-find, support ≥ 2. (b) Baseline: token Jaccard ≥ 0.5. Later: local sentence embeddings (an on-premises `sentence-transformers` model) plus HDBSCAN, which needs D7 hosting. | Weeks of history in which the rule grouping has already merged variants. No labels; truth here is the generator's condition catalogue. | (a) **precision 1.00, recall 0.40**. (b) precision 0.77, recall 0.36. Stability: only 1 of 5 seeds learns the same pairs as seed 1, because coverage depends on which variants happen to co-occur. | **Useful as a proposal source for dictionary entries** (precise, low recall, unstable). It must never feed grouping directly; proposals go to the dictionary approval flow. |
| **Recurring pattern discovery** (across days) | STATISTICAL: per (resource, condition key), episodes on ≥ 3 distinct days with first-alert time-of-day standard deviation ≤ 60 min. The condition key is the exact title, or the cluster learned in row 2. | At least 2–3 weeks of history (more for weekly patterns). No labels. | Planted daily recurrences (8 per country, 3–6 days, ±25 min, reworded): exact-title key **P 0.81, R 0.54**; learned-cluster key **P 0.90, R 0.79**. | **Feasible.** Clustering and recurrence combine well. This is the strongest early candidate (it complements PI-1, which looks back only 60 min). |
| **Predictive analytics** (precursors) | STATISTICAL: rules "condition A, then condition B on another resource within 5 min", mined by support ≥ 10 and lift ≥ 3. Later: ML (gradient boosting) only if it beats these statistics on unseen data. | 8–12 weeks of archive (capability classification); confirmed outcomes to score against; topology or a resource identity that repeats. | Mined 3 rules, e.g. storage fs_full → database conn_pool (confidence 0.36, lift 8.2). On unseen seeds: **recall 1.00, precision 0.33** (1,212 false alarms against 600 hits). | **Not ready.** At condition level with no topology, background coincidences dominate. It needs resource-level history (the same components failing repeatedly) or catalogue edges, and logged, scored predictions before anything is shown. |

## Risks

| Risk | Where it bites | Mitigation |
|---|---|---|
| **False patterns** | Predictive (precision 0.33). Co-occurrence links between unrelated components. Recurrence on busy resources (the 7–10 false positives come from background resources that happen to hit the same hour). | Minimum support and lift. Always print the base rate. Evaluate on unseen data. Label findings as "proposed, not confirmed". |
| **Drift** | Baselines shift after changes, migrations and new monitoring. Clusters learned on old titles go stale. | Use trailing windows only. Show the model and data version on every finding. Re-measure each month on a planted-scenario suite (Nour's AI validation scenarios). |
| **Explainability** | Embeddings and HDBSCAN are opaque. | Prefer the statistical forms above, which print their numbers ("4 of 5 days at 03:10 ±20 min"). Any ML output must name its evidence alerts. |
| **Synthetic optimism** | Planted targets are clean. Real alerts have gaps and renamed tools. | No figure here is a pilot claim. The pilot must re-measure on an archive. |

## How every technique stays advisory

- **Output is a labelled finding**: STATISTICAL or ML, with confidence, evidence alert IDs, and the
  words "proposed, not confirmed". It goes in its own portal section, never inside an existing line.
- **It never changes** a group, group ID, lead alert, situation, recommendation, tier, trigger or
  customer impact. **CRITICAL is never hidden or downgraded**: Rule 1 stays deterministic, as in the
  `report_to_dict` byte-identity tests.
- **Proposals change nothing on their own.** Dictionary entries and relationships go through the
  existing approval flow (DRAFT, then approval by three roles) before any rule uses them. Nothing
  suppresses alerts or changes monitoring configuration.
- **Learning from approved decisions and PI-2 stay design-only**, until the Owner answers on Abd's
  safeguards.

## Recommended order (if the Owner approves)

1. Recurring patterns across days plus title clustering as dictionary proposals (STATISTICAL,
   standard library). Needs the alert archive (2–3 weeks).
2. Volume anomaly baseline (STATISTICAL, 7+ days).
3. Precursors only after resource-level archive history and confirmed outcomes exist. ML only if it
   beats these baselines on Nour's unseen scenarios.
4. Embedding clustering and IsolationForest only after D7 on-premises model hosting is approved.

*Omar (Dev-1).*
