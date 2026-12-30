# Sprint 1 acceptance criteria (Abd)

One line per criterion. Each is testable on synthetic data. Existing IDs are
reused where they apply. Nour tests every criterion; a criterion passes only
on Nour's own run. Business questions go to Abd.

## Goal 1: Intelligence overview (first screen)

- S1-1: The first screen shows one card per situation with, in this order:
  1. what happened;
  2. affected applications and services;
  3. probable root cause;
  4. customer impact;
  5. monitoring gaps;
  6. recommended action.

  The content comes from the existing report (R9.11).
- S1-2: Probable root cause shows the leading candidate, the R8.4 confidence
  wording, a method label "Rule-based", and the words "INFERRED, not a
  verified cause". With no candidate it shows "Unknown" and the reason.
- S1-3: Customer impact is "Observed" only with the field, value and threshold
  (R9.9). Otherwise it reads "Unknown", with what would resolve it. There is
  never any other wording.
- S1-4: Monitoring gaps show the situation's existing M2 and M3 items (R9.4),
  or "None detected". No other monitoring finding is claimed, because
  Monitoring Intelligence is not built.
- S1-5: Recommended action shows the Rule 1–4 recommendation and the
  suggested contacts (R9.2, R9.3). CALL is visually first.
- S1-6: No rule IDs, policy IDs, feature points, K-codes or M-codes appear on
  the card. One tap ("Evidence") opens the full R9.11 report with all of
  them.
- S1-7: Every statement keeps exactly one label (R3.6), shown in operator text
  ("Seen in alerts", "Calculated by rule", "Inferred, not confirmed",
  "Unknown").
- S1-8: Cards are ordered CALL, then MONITOR, then NO ACTION. Within each, by
  first alert time, then situation ID. The order is identical for shuffled
  input (R8.2).
- S1-9: A situation with a CRITICAL alert is always on the first screen and
  is never collapsed behind "show more".
- S1-10: A reconciliation line "n problem alerts → g groups → s situations"
  appears. It satisfies both of these:
  - total groups = problem groups + recovery groups;
  - CALL + MONITOR + NO ACTION = problem groups (recovery groups excluded,
    R9.1).
- S1-11: The portal works at 375 px width with no horizontal scroll. Tap
  targets are at least 44 px. The stdlib server is used and the page makes no
  external requests.

## Goal 2: Progressive analysis, with and without the Knowledge Base

- S1-12: With **no** catalogue and **no** dictionaries:
  - every alert ID is in exactly one group (R1.10);
  - duplicate, episode, flapping and recurrence (PI-1) counts equal Nour's
    hand count.
- S1-13: No knowledge: alerts close in time on different resources show as
  "Occurring at the same time, not linked (no knowledge)". They are never
  put in one situation, never ranked as each other's cause, and never given
  an affected application.
- S1-14: No knowledge: the card shows "Knowledge missing", listing what each
  absent source would add: application context, dependencies, root cause,
  impact.
- S1-15: No knowledge: Rule 1 still applies (CRITICAL gives CALL, R9.1).
  Missing criticality gives tier C at MAJOR or above, as today.
- S1-16: Removing only the catalogue leaves group IDs and lead alerts
  identical. Removing dictionaries may split or join groups only by
  condition, and each such difference is listed by group ID.
- S1-17: The same dataset with and without the KB gives a side-by-side
  comparison of situations, linked groups, ranked candidates, affected
  applications and missing-information items, as counts ("synthetic test
  result").
- S1-18: Every inferred line carries a method label: Rule-based or
  Statistical (AIR T1 or T2). Nothing is labelled ML or AI.
- S1-19: Both modes give identical output for shuffled input (R8.2).
- S1-20: No LLM, network or new third-party import in the core, briefing or
  web code. Existing pytest and e2e tests pass unchanged.

## Goal 3: Knowledge Base intake and browser

- S1-21: Intake applies a mapping (header, field mapping and value mapping;
  source-mapping-templates §2) to a CSV or JSON source.
- S1-22: A dry-run report lists rows read, rows refused with reasons,
  unmapped values and absent fields. The counts add up to rows read (MR-2).
- S1-23: The source-mapping-templates §4.1 (application dictionary) and §4.2
  (architecture) examples give exactly the stated results.
- S1-24: An interaction type the value map does not know (for example "SAML
  redirect") gives no edge. It is listed as MISSING, with the document
  section.
- S1-25: An unmapped criticality becomes UNKNOWN. A row missing a required
  key is refused, and the field is named (MR-1).
- S1-26: Intake output is a **draft proposal** only. A dry run changes no
  reference file (the hash is unchanged), and nothing is used before
  three-role approval (R7.2).
- S1-27: The mapping's country is fixed. A row from another country is
  refused (MR-6), giving 0 cross-country records.
- S1-28: Free text passes the personal-data check (MR-9). Samples are
  synthetic, using documentation-range IPs only.
- S1-29: The browser lists applications, components and dependencies. Each
  line shows its source and version.
- S1-30: Each edge shows exactly one status (business-alignment §1.4):
  - **DOCUMENTED:** an approved catalogue edge;
  - **INFERRED:** a proposal, marked "not used until approved";
  - **MISSING:** a component with no edges, or an alerting resource that is
    unmapped.
- S1-31: INFERRED edges are never used. The analysis report is
  byte-identical with and without them (RA K-3).
- S1-32: The browser is read-only. Any write attempt is refused, and nothing
  changes.

## Goal 4: Incident review and approval unchanged, reached by drill-down

- S1-33: One tap from a situation card opens the existing incident flow for
  that situation. "Back" returns to the overview.
- S1-34: Open, review, submit, approve and return behave exactly as built.
  The existing workflow tests and `tests/e2e/analyst_flow.js` pass unchanged.
- S1-35: Four-eyes (R2.9), tiers (R3.1–R3.4), the SD-10 limits, class review
  (R13, including R2.8 W6f) and the ledger (R2.x) are unchanged. The
  regression suite passes.
- S1-36: Scenario isolation: each scenario or preview uses its own storage
  key. An incident created in one never appears in another (Lara's finding),
  and a regression test covers this.

Out of scope for Sprint 1:
- Defined Alerts and Monitoring Intelligence findings beyond M2 and M3;
- alert-feed mappings;
- ML, SLM or LLM;
- any change to the incident workflow.

Abd (Business Analyst)
