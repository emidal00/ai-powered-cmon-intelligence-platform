# VD demonstration fixture (synthetic Mobile Banking funds-transfer incident)

This is a scratch fixture for `architecture-alignment.md` §4. It shows **today's** engine and
changes nothing in `src/` or `tests/`. All data is synthetic. IP addresses come only from the
documentation ranges 192.0.2.x, 198.51.100.x and 203.0.113.x.

Run it from the repository root:

```
PYTHONPATH=src python docs/next-phase/vision-alignment/demo/run_demo.py
```

The script prints the engine's actual output for each criterion, DM-1 to DM-9 and DM-G, then
for variant VD-V1. It asserts nothing, so its output is not an answer key; Lara's sealed key is.

| Path | Read by today's engine |
|---|---|
| `reference/GLOBAL/` (copied unchanged from `src/cmon/reference_data/GLOBAL/`) and `reference/XA/` | yes |
| `alerts.json` (26 alerts), `heartbeats.json` | yes |
| `variants/VD-V1.json` | applied by `run_demo.py` |
| `not_read_by_engine/*` (flows, relationship status, location mapping, Defined Alerts, inventory, history, CMON dictionary) | **no**: these are proposed features (NEEDS DEVELOPMENT) |

## Where §4.1 could not be written in today's schema

| §4.1 says | What the fixture does instead | Why |
|---|---|---|
| Condition IDs `COND-VMB-*` | `cond_vmb_stor_lat`, `cond_vmb_db_slow`, `cond_vmb_timeout`, `cond_vmb_5xx`. Each name keeps the spec ID. | Condition IDs must match `^[a-z][a-z0-9_]{2,60}$` |
| Class `performance` | STOR-LAT and DB-SLOW use `latency`; TIMEOUT and 5XX use `availability`. The spec's cause hints are set explicitly. | `performance` is not a valid condition class. Because the class default differs, the engine's F4 lines say "hint overridden". |
| Tokens "volume write latency" and "slow queries" | `filesystem write latency` and `latency queries` | The parser rejects synonym tokens (volume→filesystem, slow→latency) |
| Token "5xx error rate" | `xx error rate` | Tokens are `[a-z]+` only |
| Owner teams (only storage and Mobile Banking are named) | Other team names and on-call refs are invented, e.g. "XA Mobile Services Team" | Every component needs a team and an on-call ref |
