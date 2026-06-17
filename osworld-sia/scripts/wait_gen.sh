#!/usr/bin/env bash
# Wait for a specific generation to finalize, then print its score + per-task breakdown.
# Usage: bash ~/sia/wait_gen.sh [run_id] [gen] [max_wait_seconds]
RUN="${1:-104}"
GEN="${2:-1}"
MAXW="${3:-2400}"
RUNDIR="$HOME/sia/runs/run_${RUN}"
RES="${RUNDIR}/gen_${GEN}/results.json"
STDOUT="${RUNDIR}/gen_${GEN}/target_agent_stdout.log"
LOG="/tmp/sia_run${RUN}.log"
DEADLINE=$(( $(date +%s) + MAXW ))

while [ ! -f "$RES" ]; do
  if [ "$(date +%s)" -ge "$DEADLINE" ]; then
    echo "RESULT: TIMEOUT — gen_${GEN}/results.json not present after ${MAXW}s"
    u=$(grep -oE "Logged result: [a-z_]+/[0-9a-f-]+" "$STDOUT" 2>/dev/null | sort -u | wc -l)
    echo "  unique tasks scored so far: ${u}"
    exit 0
  fi
  if ! pgrep -f "sia run" >/dev/null; then
    echo "RESULT: RUN PROCESS EXITED before gen_${GEN} finalized."
    echo "--- last 20 log lines ---"
    grep -vE "HTTP Request:.*200 OK" "$LOG" 2>/dev/null | tail -20 | cut -c1-140
    exit 0
  fi
  sleep 20
done

echo "RESULT: gen_${GEN} FINALIZED"
python3 - "$RES" "$GEN" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
gen = sys.argv[2]
p, t = d.get("n_pass", "?"), d.get("n_total", "?")
r = d.get("success_rate")
rate = " ({:.0%})".format(r) if isinstance(r, (int, float)) else ""
print("gen_{} score: {}/{}{}".format(gen, p, t, rate))
res = d.get("results") or d.get("task_results") or {}
if isinstance(res, dict) and res:
    print("per-task:")
    for k, v in sorted(res.items()):
        s = v.get("score") if isinstance(v, dict) else v
        mark = "PASS" if (isinstance(s, (int, float)) and s >= 1) else "FAIL"
        print("  [{}] {}  score={}".format(mark, k, s))
PY
echo "--- improver (gen_$((GEN+1))) phase starting; watch for harness edits ---"
