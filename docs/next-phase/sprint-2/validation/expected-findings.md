# Business validation scenario pack: intent per scenario

Abd (Business Analyst), 2026-12-24.
- Expectations were written **before** any engine run. I have not seen engine output for these scenarios.
- All data is synthetic: countries XA and XB, documentation-range IPs only.
- Each file in `scenarios/` holds alerts, optional knowledge and `expected`.
- Where my business expectation differs from the current spec, both are given (`by_type_business` and `by_type_current_spec`), and the rule is labelled BR-Vn.

| File | Business intent (one line) |
|---|---|
| sc-01-db-outage-cascade | A CRITICAL DB outage with re-notifications and 3 dependent services forms one CALL situation. Duplicates are counted, but nothing in the CALL situation is a false positive. An unrelated transient CPU alert at the same time is the only FP candidate |
| sc-02-link-flap-overnight | A flapping uplink is reported once, as FLAPPING: not also REPETITIVE (BR-V1) and not FP (BR-V2). A single short drop elsewhere is a fair FP candidate. A 30m window must say flapping is LIMITED, not "none" |
| sc-03-storm-maintenance | 24 alerts in under 4 min are one STORM. Nothing is suppressed, labelled planned or labelled FP. The missing change calendar is stated as missing knowledge |
| sc-04-transient-cpu | Three self-recovering WARNING CPU spikes are true FP candidates (MEDIUM, 3 on one key). A self-recovering CRITICAL DB outage is never a candidate and stays CALL |
| sc-05-duplicate-renotification | Single- and cross-source re-notifications collapse. A different condition on the same queue manager stays separate and is not "repetitive" (BR-V3). An identical XA title never joins XB |
| sc-06-recovery-outside-window | A recovery whose problem is before the window reads "problem outside window", not SELF_RECOVERED. A wider window corrects this. An empty 15m window shows n/a, not 0 % |
| sc-07-monitoring-gaps | One finding per gap class, each with proof: blind spot, unmonitored component, telemetry-proven silent rule, conflicting rules, impossible threshold. Traps: partial telemetry, a healthy quiet rule, and an impossible rule counted as silent |
| sc-08-with-without-kb | Same shifts with knowledge removed. Noise still runs; links, impact and gap checks degrade to UNKNOWN or UNAVAILABLE with reasons. Outage symptoms must not become FP candidates (BR-V5) |

**New business rules proposed by this pack** (for Omar and Adam; Owner if contested):
- **BR-V1:** a FLAPPING episode gets no per-episode REPETITIVE finding.
- **BR-V2:** a FLAPPING episode is never a FALSE_POSITIVE_CANDIDATE.
- **BR-V3:** per-episode REPETITIVE needs at least 2 groups with the same condition key.
- **BR-V4:** protected SELF_RECOVERED findings (CRITICAL or in a CALL situation) read "incident evidence, not noise" and are excluded from the noise headline.
- **BR-V5:** without a KB, a non-CRITICAL episode overlapping a CRITICAL or CALL episode in the same country within 10 min is not an FP candidate. Without this, N-5 fails on sc-08.

**Engine assumptions Nour should record:**
- Episodes are per resource (sc-05).
- Recoveries without heartbeats read "recovery reported, not confirmed".
- The Defined Alerts mapping needs a `Tool` → `source` column (sc-07).
