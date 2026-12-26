# Synthetic workload profile for performance testing

Author: Abd (Business Analyst), 2026-12-24. For Nour (performance testing).

All data is synthetic. Countries are XA..XL. XA stands in for the dominant
country, and no real country names, hosts or IPs appear. Hostnames are invented
(`xa-srv-0001` and similar). Any IP goes in the description only and comes from
192.0.2.0/24, 198.51.100.0/24 or 203.0.113.0/24. Use a fixed seed per dataset,
so every run is reproducible.

## 1. Volumes

| Set | Alerts | Use |
|---|---|---|
| D (day) | 7,000 (±15 % day to day) | operational 2h view and daily analysis |
| W (week) | 49,000 (±2 %) | weekday 7,700 each, weekend 5,250 each (factors 1.1 / 0.75) |
| M (month) | 210,000 (±2 %), 30 days | one monthly failure and one patch weekend (section 5) |
| Y (year) | about 2,555,000 (365 x 7,000) | historical analytics only; never a prerequisite for the 2h view |
| S (stress, kept) | 100,000 in XA only | single-country stress |

Run each of D, W and M at three dominant shares: 70, 80 and 90 % (for example
D-70, D-80, D-90). Run Y at 80 %.

Event alerts are part of these totals, and the baseline fills the rest. This
means a failure day can reach 9,000–10,000 alerts while the weekly and monthly
totals stay within ±2 %.

## 2. Split by country (uneven)

XA carries the dominant share. The other 11 countries share the remainder with
these fixed weights.

| Country | Weight of remainder | Day at 70 % | Day at 80 % | Day at 90 % |
|---|---|---|---|---|
| XA | (dominant) | 4,900 | 5,600 | 6,300 |
| XB | 22 % | 462 | 308 | 154 |
| XC | 16 % | 336 | 224 | 112 |
| XD | 12 % | 252 | 168 | 84 |
| XE | 10 % | 210 | 140 | 70 |
| XF | 9 % | 189 | 126 | 63 |
| XG | 8 % | 168 | 112 | 56 |
| XH | 7 % | 147 | 98 | 49 |
| XI | 6 % | 126 | 84 | 42 |
| XJ | 4 % | 84 | 56 | 28 |
| XK | 3 % | 63 | 42 | 21 |
| XL | 3 % | 63 | 42 | 21 |
| Total | | 7,000 | 7,000 | 7,000 |

Resource population:
- XA: 1,200 resources.
- XB–XD: 250–400 each.
- XE–XL: 60–200 each.

Alerts per resource follow a long tail: the top 5 % of resources produce about
40 % of a country's alerts.

## 3. Hourly shape (local time; % of the day's alerts)

| Hour | 00 | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 | 09 | 10 | 11 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| % | 2.5 | 2.5 | 4.0 | 4.0 | 2.0 | 1.5 | 2.0 | 3.5 | 6.0 | 7.0 | 7.0 | 6.5 |

| Hour | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| % | 5.0 | 6.0 | 6.5 | 6.0 | 5.0 | 4.0 | 3.5 | 3.0 | 3.0 | 4.0 | 3.0 | 2.5 |

The 24 values sum to 100 %.

How the shape behaves:
- **Business peak:** 08–16. Peak hour 09–11 is 7 % of the day, which is 490 alerts per hour in total and 392 per hour in XA at 80 %. Inside the peak hours, add two 10-minute spikes at 1.5 times the hourly rate.
- **Batch windows:** 02–04 (overnight batch) and 20–22 (end-of-day). These are mostly database, middleware and server alerts.
- **Overnight low:** 04–07.
- **Time zones:** XA is +03:00. Spread the other countries between +01:00 and +04:00, so their peaks do not align. The generator emits UTC.

Reference sizes for the operational window:
- The worst normal 2h holds about 14 % of the day: 980 alerts, of which 784 are XA at 80 %.
- The worst 2h of a monthly failure day holds about 2,500 alerts.
- The 2h view must stay responsive at these sizes regardless of how much history is stored.

## 4. Mix

The mix is the same in every country.

| Layer | Share | Sources (synthetic) |
|---|---|---|
| application | 25 % | apm-agent, svc-mon |
| server | 25 % | os-agent |
| database | 15 % | db-mon, apm-agent |
| network | 15 % | net-mon |
| middleware | 10 % | mw-mon |
| storage | 10 % | stor-mon |

Severity of problem alerts:

| Severity | Share |
|---|---|
| info | 10 % |
| warning | 35 % |
| minor | 25 % |
| major | 22 % |
| critical | 8 % |

**Cross-source:** 8 % of problem alerts are also reported by a second tool within 2 minutes.

**Re-notification:** 30 % of problem alerts repeat an open condition every 5 to 15 minutes.

**Recovery share.** About 33 % of all alerts are recovery messages (OK, CLEARED or RESOLVED); 31–34 % is acceptable. About two in three distinct problem conditions get a recovery, and re-notifications get none. That gives 0.7 × 2/3 ≈ 0.47 recoveries per problem alert, which is about 32 % of all alerts.
- *Correction, 2026-12-25:* my first figure of 40 % applied the recovery rate to re-notifications too, so it was unreachable with 30 % re-notification. I accept Nour's measured 33 %.
- How often each tool sends a recovery, as a share of distinct problem conditions. These rates are indicative; the 33 % total is what counts:
  - net-mon and os-agent: 95 % of problems;
  - db-mon: 70 %;
  - apm-agent: 50 %;
  - the other tools: 60 %.
- Time from problem to recovery:
  - within 10 minutes: 50 %;
  - 10 to 60 minutes: 30 %;
  - over 60 minutes, or never: 20 %.
- Orphans: 2 % of recoveries have no matching problem in the dataset.

**Flapping:** in XA, 8–12 resources per day with at least 3 cycles in 60 minutes and 6–20 alerts each. In each small country, 0–2 resources per day.

## 5. Events (counted inside the totals)

| Event | Per day | Per week | Per month | Size |
|---|---|---|---|---|
| Storm (20 or more alerts in 5 min, one country) | XA: 1–3 | small countries combined: about 1 | — | 20–60 alerts over 10–40 resources |
| Large storm | — | 1 in XA | — | 150–300 alerts in 15 min |
| Sudden infrastructure failure: core switch, DB cluster or storage path | — | 1 in XA | — | 40–120 alerts over 15–40 resources in 10 min |
| Major infrastructure failure: storage array or DC segment | — | — | 1 in XA, plus 1 in XB–XD | XA: 800–1,500 alerts over 150–300 resources in 45 min. Small country: 100–300 |
| Maintenance burst | — | 1 (Sat 22:00–24:00Z) | 1 patch weekend | weekly: XA 100–400 alerts, plus 20–80 in each of 2–3 small countries. Monthly: XA 1,000–2,000 over 4 h |

How the events are built:
- **Failures** are 10–20 % CRITICAL. The failing infrastructure alerts first, and its dependants follow over the next 1 to 10 minutes. Recoveries arrive in waves after 20 to 90 minutes.
- **Maintenance bursts** are mostly server and application alerts. 80 % of them recover within 15 minutes. No change calendar is supplied, except in one optional variant.
- **Storms** never mix countries.
- **Injected labels:** keep the ground truth of every injected event in a separate answer file, not in the alert data, so accuracy can be scored.

## 6. Runs to report

1. Each of D, W and M at 70, 80 and 90 %, on both modules. Use the default whole-dataset view, plus the 2h view at the worst hour.
2. All 12 countries analysed concurrently on the 2h window. Report the latency for each country and for the slowest country.
3. The 2h view with no history, then with W, M and Y stored. The 2h latency must not grow with stored history.
4. S: 100,000 alerts in XA.

For every run, report:
- the elapsed time (median of 3 runs);
- peak memory;
- the time for the first screen to render in the UI;
- the export time.

## Open question for the Owner

Proposed responsiveness targets, not yet approved: the 2h operational view at
or under 5 s, and a whole-dataset day at or under 15 s. Monthly and annual
figures are measured and reported only, with no pass/fail line until the
Owner sets one.
