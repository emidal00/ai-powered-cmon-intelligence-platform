#!/bin/bash
# Remainder of stage 6 and stage 7 on 8c42eed (historical "whole/7d/30d" deferred to the D-10 build).
set -u
S=${S:?scratch dir}; B=${B:?build dir}
Q=$(cd "$(dirname "$0")/../.." && pwd); D=$S/cycle1/data; R=$S/cycle1/results
export PYTHONPATH=$B/src; BO="$S/venv-qa/bin/python $Q/tests/qa_ops/bench_ops.py"; O=$R/perf-stage6b.jsonl
log() { echo "[$(date -u +%H:%M:%S)] $*" | tee -a "$R/cycle.log"; }
log "6b PA-1 history (route cold times), XA 0..30 days"
$BO oper $D/y365_s0.8 --countries XA --history 0.0833,1,7,30 --reps 2 --timeout 3600 --out $O
for x in d7_s0.8 d7_s0.9 d30_s0.7 d30_s0.8 d30_s0.9; do log "6b oper+hist24h $x"
  $BO oper $D/$x --countries XA,XF --history none --reps 2 --timeout 3600 --out $O
  $BO hist $D/$x --countries XA --windows 24h --timeout 1800 --out $O; done
log "6b concurrency"
$BO conc $D/d7_s0.8 --countries all --rounds 5 --out $O
$BO conc $D/d7_s0.8 --countries XA,XB,XF,XK --rounds 5 --out $O
$BO conc $D/pa3_storm --countries all --rounds 5 --out $O
$BO oper $D/pa3_storm --countries XA --history none --reps 2 --timeout 3600 --out $O
log "7 stress XA 100k"
$BO oper $D/stress_xa100k --countries XA --history none --reps 2 --timeout 7200 --out $O
$BO hist $D/stress_xa100k --countries XA --windows 24h --timeout 3600 --out $O
log "6b done"
