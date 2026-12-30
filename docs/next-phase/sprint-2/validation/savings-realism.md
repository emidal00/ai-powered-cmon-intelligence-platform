# Is the noise savings estimate realistic?

Abd (Business Analyst), 2026-12-24. Synthetic examples refer to `scenarios/`.

**Verdict:** the current formula, (P − G) × 3 min, is a reasonable *floor* for re-notification duplicates. It is not a credible headline. It counts the wrong unit in two ways:
- it **overstates** inside incidents: sc-01 claims 15 min, but all 5 duplicates belong to one CALL incident that is worked as one;
- it **misses** storm and flapping value: sc-03 claims 36 min, while one storm review replaces 24 alerts; sc-02 claims 0 min, though 8 alerts became 1 finding.

**What should count as saved effort**

| Unit | Counts as saved | Why |
|---|---|---|
| Re-notification duplicates outside CALL situations | Yes: (alerts − 1) per group × triage minutes | Each would have been opened and closed separately (sc-05: 7 alerts) |
| Problem groups merged into one non-CALL situation | Yes: (groups − 1) × triage minutes | Correlated symptoms are triaged once |
| Storm | Yes: (storm alerts − 1) × triage minutes, minus one storm review | One event, if recognised |
| Flapping episode | Yes: (alerts − 2) × triage minutes | One investigation instead of each cycle |
| FALSE_POSITIVE_CANDIDATE | **No**, until an owner approves a rule change through WS2 or feedback (LC-1) | A label saves nothing by itself; nothing is suppressed |

**What must be excluded**

| Exclusion | Reason |
|---|---|
| Alerts in CALL or mandatory-escalation situations | Incident evidence. The analyst still reads them, and the CALL is not shortened |
| CRITICAL alerts | Always reviewed individually (SD-10) |
| Protected SELF_RECOVERED | Incident evidence (BR-V4) |
| Recovery alerts | Usually auto-closed already; counting them inflates savings |
| Anything double counted | A duplicate inside a storm is counted once, in the storm |

**Example under these rules** (synthetic, hand-computed, at 3 min triage per alert and 5 min per storm review):

| Scenario | Spec formula | Business view |
|---|---|---|
| sc-01 | 15 min | 0 min outside the CALL; 0 min for hr-app01 (single alert) |
| sc-03 | 36 min | (24 − 1) × 3 − 5 = 64 min |
| sc-05 XB | 21 min | 21 min |

**Baseline the bank must supply (D10) before any figure is shown as money:**
- median triage minutes per alert, by tool and severity: sampled from the ticketing tool or a two-week time study, per country;
- the share of alerts actually opened today (many are already auto-closed);
- the number of operators per shift, and whether alerts are worked in parallel;
- the loaded hourly cost per operator role (finance), with currency;
- the current handling of known maintenance (is storm review already skipped?).

**Presentation rule:**
- Show savings only as "estimated, synthetic test result", with every assumption echoed (contracts §7.4).
- Show both the floor (duplicates only) and the business view.
- Never show a cost figure until the D10 baseline replaces the 3-minute placeholder.

**Proposed criteria for Tala's estimator** (replacing N-11 when Omar and Adam agree):
- **N-11a:** savings exclude alerts in CALL and mandatory situations, CRITICAL alerts and recovery alerts.
- **N-11b:** storm and flapping savings are computed as above, with no double counting.
- **N-11c:** FP candidates contribute 0.
