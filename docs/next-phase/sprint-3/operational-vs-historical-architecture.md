# Operational analysis versus historical analytics (architecture, 2026-12-24)

**Owner:** Adam (Lead AI Architect). **Profiling:** Omar.

**Status:** this is a proposal. Nothing is implemented. Data is synthetic only.
It adds no new packages, makes no network calls and changes no security
control.

**Owner direction:** the operator asking "what is wrong now?" must never wait
for the system to analyse 2.55 M alerts. Operational analysis and historical
analytics are therefore separate paths. History is optional for operational
analysis, and retention is a separate governance decision.

## 1. Volumes (Owner, synthetic test basis)

| Period | Total | JO at 70 / 80 / 90 % | One of the 11 other countries (average) |
|---|---|---|---|
| Day | 7,000 | 4,900 / 5,600 / 6,300 | 64–191 |
| 2 h (average) | ~580 | ~410–525 | ~5–16 |
| 2 h peak (3× average) or storm | — | ~1,600; storm up to ~10,000 | — |
| Year | ~2.55 M | ~1.8–2.3 M | — |

The operational window for JO therefore holds hundreds to a few thousand
alerts. The analysis itself is not large. What makes it slow is that its cost
grows with everything stored (§2).

## 2. Current state: verified in code (tala-ws1-noise worktree)

| # | Fact | Where | Effect at these volumes |
|---|---|---|---|
| C-1 | Windowed routes filter by timestamp **before** `analyse()`. That part is correct. | `server.py:177`–`195` (`windowed`), `window.py:107`, `:132` | The analysis is bounded by the window... |
| C-2 | ...but every request first scans all stored alerts: per country (`analysis_inputs`, `server.py:172`), then again for the window (`apply`) and the out-of-window recoveries (`:196`). | `server.py:172`, `:196` | Request cost grows with stored history (O(N stored)) |
| C-3 | At server start the store is built by running `analyse()` over the **whole** dataset. Uploaded mode re-analyses the whole range on each request. | `server.py:97`, `:114`, `:231` | Start-up time and memory grow with history |
| C-4 | **Lifecycle is quadratic.** For each episode, `_finish` loops over **all** drafts (`lifecycle.py:301`), all heartbeats (`:325`) and all alerts (`:336`, `:350`), across all countries. | `lifecycle.py:235`–`238`, `:285`–`350` | O(E × N). This is the most likely main cause of the 899 s for 100 k alerts. **Omar's profile must confirm it.** |
| C-5 | **Grouping keeps every group open.** Per key, each alert is compared with every group ever opened for that key. Groups whose anchor is outside the window are skipped only after the comparison loop has reached them. Recovery linking is similar. | `grouping.py:260`–`262`, `:310` | O(n × groups per key) for chatty resources (storms, flapping) |
| C-6 | The server is `ThreadingHTTPServer`, but one `App` lock wraps **every** request, including read-only analysis. | `server.py:280`, `:339` | Requests are serialised, so one slow 24 h analysis blocks the incident screens |
| C-7 | Everything is in memory. The ledger has no file I/O (`ledger.py:151`) and there is no history store. | — | 2.55 M Python `Alert` objects are roughly 3–5 GB. This is not viable in the operational process. |
| C-8 | One server process serves one `--country`. | `server.py:681` | Good. It is already the natural unit of partitioning and concurrency. The GIL means threads would not run analysis in parallel anyway. |

The coordinator's premise that "the stdlib http.server is single-threaded" is
not quite right. The server is threaded, but the App lock (C-6) has the same
effect.

## 3. Target design

```
                       ingestion (per alert: validate, country from the record)
                                     │
               ┌─────────────────────┴──────────────────────┐
               ▼                                            ▼
  OPERATIONAL (one process per country)        HISTORY STORE (local, optional)
  bounded buffer: last 24 h + margin           per-country SQLite (stdlib sqlite3),
  time-sorted, bisect for the window           daily partitions, WAL;
  analyse() on window alerts ONLY              retention = governance (drop partition)
  noise / alert-gaps / incidents                            │
  never reads raw history                                   ▼
               ▲                               HISTORICAL ANALYTICS (separate process,
               │  read-only, optional:         low priority, async / nightly)
               └── precomputed daily aggregates ◄── daily aggregates per country:
                   (baselines, recurrence)          counts by type/app/component/
                   "no history in scope" if none    source/severity, episodes, flaps,
                                                    per-rule firing, MTTR
                                                    monthly / yearly views read
                                                    aggregates, never raw alerts
```

**Rules:**
- **R-1 Operational cost depends only on the window.** The work is
  O(log N + k), where k is the number of in-window alerts. It does not
  depend on stored history.
  - Operational windows run from 15 m to 24 h, with 2 h as the default.
  - A longer range in an operational dataset is answered by historical
    analytics.
  - Uploaded datasets keep full-range analysis, as in §3.6.
- **R-2 Country separation is structural.** Each country has its own
  process, buffer and history file. A process never opens another country's
  file. This extends today's `--country` rule.
- **R-3 Bounded buffer.** The buffer holds `max_window` (24 h), plus the
  recovery-link horizon, plus the flap window.
  - The JO size is about 6.3 k alerts a day. A storm day can bring 30–60 k.
  - Expected memory is under 500 MB per process.
  - Older alerts leave the buffer for the history store, or are discarded
    when no store is configured. Discarding is a governance setting.
- **R-4 History never blocks operations.**
  - Historical analytics runs in its own process and never takes the
    operational lock.
  - Operations read only the precomputed aggregates, read-only, labelled
    DERIVED, with their coverage ("history in scope: N days").
  - With no aggregates, the output reads "no history in scope". Nothing
    fails.
- **R-5 Concurrency.**
  - Twelve country processes run side by side, so a JO storm cannot slow
    another country.
  - Within a process, read-only analysis runs outside the App lock, on an
    immutable snapshot of the buffer.
  - Results are cached by `(window, as_of, data_version)`.
  - Mutations (open, submit, approve) keep the lock.
- **R-6 Determinism.** The same alerts give the same groups, IDs and leads,
  whether they are served from the buffer, rebuilt from the history store or
  run in one batch.

## 4. Optimisations, in priority order (before adding any complexity)

| P | Change | Effort | Expected gain | Output change |
|---|---|---|---|---|
| **O1** | Index the `_finish` lookups: drafts by `(country, resource_id, category)`, heartbeats by resource, alerts by `(source, resource_id)` | S (1 day) | O(E × N) becomes about O(N). Probably most of the 899 s; Omar confirms | None: `--diff` 0 and golden hashes unchanged |
| **O2** | Grouping and recovery linking skip expired groups. Alerts arrive in time order, so keep an index of the first live group per key | S (1 day) | O(n × all groups) becomes O(n × live groups); large in storms | None, as above |
| **O3** | Per-country, time-sorted alert index with bisect for the window. It replaces the full scans in C-2 | S–M (2 days) | Request cost stops growing with history | None |
| **O4** | Read-only analysis outside the App lock, plus a result cache | S (1 day) | Portal polls stop blocking the incident screens; a repeated poll costs about 0 | None. Nour runs a concurrency test |
| **O5** | Bounded operational buffer (R-3). Start-up no longer analyses the full history | M (3 days) | Memory and start-up bounded by the window | Live mode only; uploaded mode unchanged |
| **O6** | Local history store: stdlib `sqlite3`, one file per country, daily partitions, indexes on `(ts)` and `(resource_id, ts)` | M (3 days) | Retained history is queryable and governed | Additive |
| **O7** | Daily aggregate job (`python -m cmon.history aggregate`), plus a monthly/yearly route that reads aggregates | M (3–4 days) | Monthly view < 1 s and yearly < 2 s, without reading raw alerts | Additive |
| O8 (only if §6 fails) | Streaming or incremental grouping, a multi-process worker pool | L | — | Deferred. It risks group-ID stability |

**Order:** O1 and O2 (Omar) come first, then re-measure. Then O3 and O4.
O5 to O7 come after Owner review. Each step is gated by `--diff` 0, plus
Nour's comparison of old and new output on 100 k alerts.

## 5. Contract changes (additive only)

- **Window echo** gains `"served_from": "buffer|history|dataset"`,
  `"compute_ms"` and `"data_version"`.
- **Operational datasets:** a window longer than 24 h returns 400 with
  "use historical analytics for ranges over 24 h".
  - This is new behaviour. It narrows §3.6 "no arbitrary limits" for
    **operational** datasets only, following the Owner's "up to 24 h".
  - Uploaded datasets are unaffected.
  - **The Owner should confirm the 24 h cap.**
- **New route** `GET /api/history/summary?country=&from=&to=&granularity=day|month`
  returns `cmon.history/1`.
  - It is built from aggregates only, labelled DERIVED, and carries
    `coverage: {days_present, days_missing}`.
  - It answers 404 when no history store is configured, and the
    capability is marked `unavailable`.
- **`capabilities`** gains history-based items (recurrence, baselines). They
  show `unavailable`, with the reason "no history store configured", rather
  than an empty list.
- Nothing changes in `/api/state`, `/api/situations`, `/api/progressive`,
  `index.html` or the golden hashes.

## 6. Acceptance numbers (Nour; synthetic; JO share 70 / 80 / 90 %)

| ID | Test | Target |
|---|---|---|
| PA-1 | 2 h JO view (noise and alert-gaps), peak hour (~1,600 alerts), **0 days and 1 year (2.55 M) stored** | p95 < 2 s each. With 1 year stored, at most 10 % slower than with 0 days |
| PA-2 | 24 h JO view (~6.3 k alerts; storm day ~30 k) | p95 < 5 s; storm day < 15 s |
| PA-3 | Storm: 10,000 JO alerts within 2 h | 2 h view < 5 s |
| PA-4 | 12 country processes, each polled every 30 s while JO is in a storm | Small-country p95 < 2 s and within 20 % of its no-storm baseline |
| PA-5 | Operational process memory (RSS) | < 500 MB, flat whether history is 0 days or 1 year |
| PA-6 | Ingestion at 50 alerts/s, sustained for 10 min | Total time from arrival to visible in the window < 5 s |
| PA-7 | Daily aggregate job for one JO day | < 60 s; operational p95 rises by at most 20 % while it runs |
| PA-8 | Monthly / yearly summary from aggregates | < 1 s / < 2 s |
| PA-9 | Core `analyse()` on 100 k alerts in one country (uploaded mode) after O1 and O2 | < 60 s (from 899 s). Output byte-identical to before |
| PA-10 | Determinism: the same window served from the buffer and rebuilt from the history store | Identical JSON |
| PA-11 | No history configured | Every operational route works. History items read "no history in scope" |

**What to measure:**
- wall time (p50 and p95);
- peak RSS;
- alerts in the window versus alerts stored;
- lock wait time;
- cache hit rate;
- the job's effect on operational p95.

Report every result as synthetic. Operational accuracy and timing are only
established in a pilot.

Adam (Lead AI Architect). *If it isn't in an ADR, it wasn't decided:* this
document is the ADR draft for ADR-010 (operational/historical split). It
waits for Owner review.
