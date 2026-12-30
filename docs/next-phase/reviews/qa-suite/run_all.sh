#!/usr/bin/env bash
# Lara (QA) one-command regression runner.  Usage: run_all.sh <branch-or-commit> [repo-url-or-path]
# FULL=1 runs the gate-size statistical checks (PI-2 at 200 seeds x 40 keys, held-out correlation at 60 seeds).
# Result rule per script: exit code 0 AND no output line starting with "FAIL", except lines matching known_failures.txt
# (each known failure names its defect ID; a known line that stops appearing is reported as "KNOWN-NOW-PASSING").
set -u
REF="${1:?usage: run_all.sh <branch-or-commit> [repo]}"; REPO="${2:-/home/user/ai-powered-cmon-intelligence-platform}"
SUITE="$(cd "$(dirname "$0")" && pwd)"; WORK="$(mktemp -d "${TMPDIR:-/tmp}/cmon-qa-XXXX")"
echo "work dir: $WORK"; cd "$WORK" || exit 2
git clone -q "$REPO" clone && git -C clone checkout -q "$REF" || { echo "FAIL clone/checkout $REF"; exit 2; }
echo "commit: $(git -C clone log --oneline -1)"
python3 -m venv venv && ./venv/bin/pip -q install -e "clone[test]" >pip.log 2>&1 || { echo "FAIL pip install (see $WORK/pip.log)"; exit 2; }
mkdir qa && cp "$SUITE"/*.py "$SUITE"/*.js qa/ ; PY="$WORK/venv/bin/python -I"; declare -a ROWS; FAILN=0
row() { ROWS+=("$1|$2|$3"); [ "$2" = FAIL ] && FAILN=$((FAILN+1)); }
# 1. pytest and demo (twice, plus byte comparison: determinism)
( cd clone && ../venv/bin/python -m pytest -q -p no:cacheprovider > ../pytest.out 2>&1 ); rc=$?
row pytest "$([ $rc = 0 ] && echo PASS || echo FAIL)" "$(tail -1 pytest.out)"
( cd clone && ../venv/bin/python -m cmon.demo > ../demo1.out 2>&1 && ../venv/bin/python -m cmon.demo > ../demo2.out 2>&1 ); rc=$?
row demo "$([ $rc = 0 ] && cmp -s demo1.out demo2.out && echo PASS || echo FAIL)" "exit $rc, $(wc -l < demo1.out) lines, identical runs: $(cmp -s demo1.out demo2.out && echo yes || echo no)"
# 2. Python scripts (cwd = clone, as written)
if [ "${FULL:-0}" = 1 ]; then PI2="200 40"; HC="60"; else PI2="200 40"; HC="20"; fi
SCRIPTS=("vack.py" "route_audit.py" "sec_pack.py" "r1215.py" "t_comparator_w10c.py" "prop_critical.py 20" "pi2_gate.py $PI2"
         "heldout_corr.py $HC plain" "heldout_corr.py $HC skew" "q7.py" "w7c.py" "crit_guard.py" "t_followup3.py" "each.py ../qa/t_sd3.py"
         "t_owner.py" "t_explain.py" "t_graph.py" "crit_ab.py" "r28g.py")
for s in "${SCRIPTS[@]}"; do
  name="${s// /_}"; name="${name//\//_}"; ( cd clone && timeout 1200 $PY ../qa/$s > ../$name.out 2>&1 ); rc=$?
  fl=$(grep -E '^FAIL ' "$name.out" | grep -v -F -f "$SUITE/known_failures.txt" | wc -l)
  kn=$(grep -E '^FAIL ' "$name.out" | grep -F -f "$SUITE/known_failures.txt" | wc -l)
  ps=$(grep -cE '^PASS ' "$name.out")
  case "$s" in heldout_corr*) grep -qE 'precision@1 ([0-9]+) of \1 .*recall 1.000 .*noise linked 0 \| non-deterministic \[\]' "$name.out" || fl=1; ps=$(grep -c '^precision@1 ' "$name.out");; esac
  if [ $rc != 0 ]; then row "$s" FAIL "exit $rc: $(tail -1 "$name.out" | cut -c1-120)"
  elif [ "$fl" -gt 0 ]; then row "$s" FAIL "$ps PASS, $fl new FAIL, $kn known"
  else row "$s" PASS "$ps PASS, $kn known FAIL"; fi
done
# 3. Browser checks (Playwright Chromium; servers on free ports, stopped by PID)
port() { python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])'; }
if command -v node >/dev/null && NODE_PATH=$(npm root -g) node -e 'require("playwright")' 2>/dev/null; then
  P1=$(port); ( cd clone && exec $PY -m cmon.web --dataset mobile --country XA --snapshot T1 --port $P1 > ../srv1.log 2>&1 ) & S1=$!
  P2=$(port); ( cd clone && exec $PY ../qa/kb_xss_server.py $P2 > ../srv2.log 2>&1 ) & S2=$!
  sleep 8
  NODE_PATH=$(npm root -g) timeout 300 node qa/ui_sec.js "http://127.0.0.1:$P1" > ui_sec.out 2>&1
  row ui_sec.js "$(grep -q 'XSS executed: 0 | img\[src=x\] in DOM: 0 | hostile text shown literally: true' ui_sec.out && grep -q 'external requests: 0' ui_sec.out && echo PASS || echo FAIL)" "$(grep 'XSS executed' ui_sec.out)"
  NODE_PATH=$(npm root -g) timeout 300 node qa/kb_xss.js "http://127.0.0.1:$P2" > kb_xss.out 2>&1
  row kb_xss.js "$(grep -q '^FAILS 0' kb_xss.out && echo PASS || echo FAIL)" "$(grep -c '^PASS' kb_xss.out) PASS"
  kill $S1 $S2 2>/dev/null
  # Nour (S1-36, S1-10): Lara's ISO-1 / REC-1 on three exports served from one origin. Open defects are reported, not counted.
  mkdir -p pv && for x in "T1 base mobile-xa-t1" "T1 V-IMPACT-HI mobile-xa-V-IMPACT-HI" "T2 base mobile-xa-t2"; do set -- $x
    ( cd clone && $PY -m cmon.web --dataset mobile --country XA --snapshot $1 --variant $2 --export ../pv/$3.html > /dev/null 2>&1 ); done
  P3=$(port); ( cd pv && exec python3 -m http.server $P3 --bind 127.0.0.1 > ../srv3.log 2>&1 ) & S3=$!; sleep 2
  NODE_PATH=$(npm root -g) timeout 300 node qa/preview_iso_rec.js "http://127.0.0.1:$P3" > preview_iso_rec.out 2>&1; kill $S3 2>/dev/null
  for id in "ISO-1" "REC-1 mobile-xa-t1" "REC-1 mobile-xa-t2"; do
    if grep -q "^PASS $id" preview_iso_rec.out; then row "$id" PASS "re-test and close the defect (qa-preview-iso-rec.md)"
    else row "$id" OPEN-DEFECT "$(grep "^FAIL $id" preview_iso_rec.out | cut -c1-90)"; fi; done
  # Nour: Tala's portal e2e (S1-1..S1-11, S1-33, S1-36), when the branch has them
  if [ -f clone/tests/e2e/storage_isolation.js ]; then
    NODE_PATH=$(npm root -g) timeout 300 node clone/tests/e2e/storage_isolation.js "file://$WORK/pv/mobile-xa-t1.html" \
      "file://$WORK/pv/mobile-xa-V-IMPACT-HI.html" > storage_isolation.out 2>&1
    row storage_isolation.js "$([ $? = 0 ] && echo PASS || echo FAIL)" "$(tail -1 storage_isolation.out | cut -c1-90)"; fi
  # Nour HASH-1: hostile URL hashes on the analyst export (Adam's condition for Tala's portal-hash block)
  NODE_PATH=$(npm root -g) timeout 300 node clone/tests/e2e/qa_hash_hostile.js "file://$WORK/pv/mobile-xa-t1.html" > hash_hostile.out 2>&1
  if grep -q "^HASH-1 PASS" hash_hostile.out; then row HASH-1 PASS "hostile hashes: no error, no injection, no external request"
  else row HASH-1 OPEN-DEFECT "$(grep -m1 '^FAIL' hash_hostile.out | cut -c1-90)"; fi
  if [ -f clone/tests/e2e/portal_flow.js ]; then
    P4=$(port); ( cd clone && exec $PY -m cmon.web --dataset mobile --country XA --snapshot T2 --port $P4 > ../srv4.log 2>&1 ) & S4=$!; sleep 8
    mkdir -p shots; NODE_PATH=$(npm root -g) timeout 300 node clone/tests/e2e/portal_flow.js "http://127.0.0.1:$P4/portal" "$WORK/shots/portal" > portal_flow.out 2>&1
    row portal_flow.js "$([ $? = 0 ] && echo PASS || echo FAIL)" "$(tail -1 portal_flow.out | cut -c1-90)"; kill $S4 2>/dev/null; fi
else row "browser checks" "NOT TESTED" "node or playwright not available"; fi
# 4. Known failures that no longer appear
while IFS= read -r k; do [ -z "$k" ] && continue; grep -qF -- "$k" ./*.out || row "known: ${k:0:60}" KNOWN-NOW-PASSING "re-test and close the defect"; done < "$SUITE/known_failures.txt"
echo; echo "=== SUMMARY ($(git -C clone log --oneline -1 | cut -c1-60)) ==="; printf '%-34s %-18s %s\n' CHECK RESULT DETAIL
for r in "${ROWS[@]}"; do IFS='|' read -r a b c <<< "$r"; printf '%-34s %-18s %s\n' "${a:0:34}" "$b" "$c"; done
echo "outputs: $WORK/*.out"; KN=$(cat ./*.out | grep -E '^FAIL ' | grep -cF -f "$SUITE/known_failures.txt")
[ $FAILN = 0 ] && { echo "OVERALL: NO NEW FAILURES. $KN known FAIL lines still open (see known_failures.txt for defect IDs); this is not 'all criteria PASS'."; exit 0; } || { echo "OVERALL FAIL ($FAILN new)"; exit 1; }
