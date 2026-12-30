#!/usr/bin/env bash
# Nour QA v2: the full independent cycle on an integrated build (run only when the build is handed over).
#   tests/qa_ops/run_cycle.sh <build checkout> <work dir> [python]
# Stages: 1 regression, 2 browser e2e, 3 Abd scenarios v1+v2, 4 edge cases, 5 planted accuracy (old and
# unseen generators), 6 performance (Abd profile, Adam PA-1..PA-11, XA dominant), 7 single-country stress.
# Synthetic data only. Servers bind 127.0.0.1 and are stopped by PID. Results land in <work dir>/results.
set -u
B=$(cd "$1" && pwd); W=$2; PY=${3:-python3}
Q=$(cd "$(dirname "$0")/../.." && pwd)            # this QA checkout (scripts live here, not in the build)
R=$W/results; D=$W/data; mkdir -p "$R" "$D"
export PYTHONPATH=$B/src
port() { $PY -c "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1])"; }
log() { echo "[$(date -u +%H:%M:%S)] $*" | tee -a "$R/cycle.log"; }

log "1 regression"
( cd "$B" && $PY -m pytest -q -p no:cacheprovider tests/ > "$R/pytest.txt" 2>&1 ); tail -1 "$R/pytest.txt" | tee -a "$R/cycle.log"

log "2 browser e2e (desktop and phone)"
P=$(port); ( cd "$B" && exec $PY -m cmon.web --dataset mobile --country XA --snapshot T2 --port $P > "$R/srv.log" 2>&1 ) & SP=$!; sleep 8
for f in noise_flow gaps_flow portal_flow; do
  NODE_PATH=$(npm root -g) timeout 300 node "$B/tests/e2e/$f.js" "http://127.0.0.1:$P/portal" "$R/$f" > "$R/$f.out" 2>&1
  log "  $f exit $? $(tail -1 "$R/$f.out" | cut -c1-80)"; done
NODE_PATH=$(npm root -g) timeout 300 node "$Q/tests/e2e/qa_export_filter.js" "http://127.0.0.1:$P/portal" > "$R/export_filter.out" 2>&1
log "  qa_export_filter (D-9) $(tail -1 "$R/export_filter.out")"; kill $SP 2>/dev/null

log "3 Abd scenarios v1 and v2"
V=$B/docs/next-phase/sprint-2/validation
( cd "$B" && $PY "$Q/tests/qa_scale/run_abd.py" "$V/scenarios" --out "$R/abd-v1.json" ) > /dev/null 2>&1
$PY "$Q/tests/qa_scale/compare_abd.py" "$V/scenarios" "$R/abd-v1.json" > "$R/abd-v1-compare.txt"; tail -1 "$R/abd-v1-compare.txt" | tee -a "$R/cycle.log"
( cd "$B" && $PY "$Q/tests/qa_scale/run_abd.py" "$V/scenarios-v2" --out "$R/abd-v2.json" ) > "$R/abd-v2.log" 2>&1; log "  v2 exit $?"

log "4 edge cases (expectations pre-registered in edge_cases.py)"
$PY "$Q/tests/qa_ops/edge_cases.py" --out "$R/edge.json" | tee "$R/edge.txt" | cut -c1-90

log "5 planted accuracy"
for n in 1000 10000 100000; do
  [ -d "$D/qa$n" ] || $PY "$Q/tests/qa_scale/gen_scale.py" $n --out "$D/qa$n" > /dev/null
done
$PY "$Q/tests/qa_scale/evaluate.py" "$D/qa1000" --out "$R/acc1k.json" > /dev/null 2>&1
$PY "$Q/tests/qa_scale/evaluate.py" "$D/qa10000" --variants full,nokb --out "$R/acc10k.json" > /dev/null 2>&1
$PY "$Q/tests/qa_scale/evaluate.py" "$D/qa100000" --windows 15m,2h,24h --variants full,nokb --out "$R/acc100k.json" > /dev/null 2>&1
$PY "$Q/tests/qa_scale/accuracy.py" "$R/acc1k.json" "$R/acc10k.json" "$R/acc100k.json" > "$R/accuracy-old-generator.md"
[ -d "$D/unseen_w80" ] || $PY "$Q/tests/qa_ops/gen_ops.py" --days 7 --dominant 0.8 --seed 403 --plant XA,XF,XH,XK --plant-k 3 --out "$D/unseen_w80" > /dev/null
$PY "$Q/tests/qa_ops/score_ops.py" "$D/unseen_w80" --countries XA,XF,XH,XK --windows 15m,1h,2h,24h,whole --kb both \
  --out "$R/unseen.json" > "$R/unseen.txt" 2>&1; tail -4 "$R/unseen.txt" | tee -a "$R/cycle.log"

log "6 performance (Abd profile; XA dominant; PA-1..PA-11)"
for d in 1 7 30; do for s in 0.7 0.8 0.9; do
  [ -d "$D/d${d}_s$s" ] || $PY "$Q/tests/qa_ops/gen_ops.py" --days $d --dominant $s --seed $((100+d)) --out "$D/d${d}_s$s" > /dev/null
done; done
[ -d "$D/y365_s0.8" ] || $PY "$Q/tests/qa_ops/gen_ops.py" --days 365 --dominant 0.8 --seed 365 --out "$D/y365_s0.8" > /dev/null
[ -d "$D/pa3_storm" ] || $PY "$Q/tests/qa_ops/gen_ops.py" --days 1 --dominant 0.8 --storm-at-end 10000 --seed 402 --out "$D/pa3_storm" > /dev/null
BO="$PY $Q/tests/qa_ops/bench_ops.py"
# (a) PA-1/PA-5: the same last 2 h with 2 h, 1 d, 7 d, 30 d and 365 d stored (sliced from the year set)
$BO oper "$D/y365_s0.8" --countries XA,XK --history 0.0833,1,7,30,365 --reps 3 --timeout 7200 --out "$R/perf.jsonl"
# D/W/M at 70/80/90 %: operational views, and historical windows until impractical
for d in 1 7 30; do for s in 0.7 0.8 0.9; do
  $BO oper "$D/d${d}_s$s" --countries XA,XF --history none --reps 3 --timeout 3600 --out "$R/perf.jsonl"
  $BO hist "$D/d${d}_s$s" --countries XA --windows 24h,7d,30d,whole --timeout 1800 --out "$R/perf.jsonl"
done; done
$BO hist "$D/y365_s0.8" --countries XA --windows 24h,7d,30d,whole --timeout 3600 --out "$R/perf.jsonl"
# (c) PA-4: 12 country processes in parallel; XA plus 3 small; and while XA is in a 10,000-alert storm (PA-3)
$BO conc "$D/d7_s0.8" --countries all --rounds 5 --out "$R/perf.jsonl"
$BO conc "$D/d7_s0.8" --countries XA,XB,XF,XK --rounds 5 --out "$R/perf.jsonl"
$BO conc "$D/pa3_storm" --countries all --rounds 5 --out "$R/perf.jsonl"
$BO oper "$D/pa3_storm" --countries XA --history none --reps 3 --timeout 3600 --out "$R/perf.jsonl"

log "7 single-country stress: 100,000 alerts in XA"
[ -d "$D/stress_xa100k" ] || $PY "$Q/tests/qa_ops/gen_ops.py" --days 7 --only XA --daily 14286 --seed 401 --out "$D/stress_xa100k" > /dev/null
$BO oper "$D/stress_xa100k" --countries XA --history none --reps 3 --timeout 7200 --out "$R/perf.jsonl"
$BO hist "$D/stress_xa100k" --countries XA --windows 24h,whole --timeout 3600 --out "$R/perf.jsonl"
log "done: $R"
