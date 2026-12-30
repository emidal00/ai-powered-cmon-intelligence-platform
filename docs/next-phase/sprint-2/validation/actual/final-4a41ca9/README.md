Raw QA results for qa-report-v2.md (synthetic data only).
- Functional retests (pytest, e2e, store_flow, D-9, S-1/S-2, D-11, Overview order, Abd v1/v2, edge cases): tala-ui-v2 4a41ca9.
- buffer-final.jsonl, hist.jsonl rows 25+ (100k and year sets), oper.jsonl, conc.jsonl, unseen, critical: 4a41ca9.
- buffer.jsonl and hist.jsonl rows 1-24 (weekly/monthly historical): team db02436, whose engine differs from 4a41ca9 only by D-11 (gaps silence rule) and D-12 (sample enrichment), which do not touch these noise timings.
- pa1.jsonl: db02436 store mode (same buffer code as 4a41ca9).
