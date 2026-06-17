#!/usr/bin/env bash
# Usage: bash ~/sia/progress.sh [run_id]
# No arg => auto-pick the most recently active run.
if [ -n "$1" ]; then
  RUN="$1"
else
  RUN=$(ls -1dt "$HOME"/sia/runs/run_* 2>/dev/null | head -1 | sed 's#.*/run_##')
fi
RUNDIR="$HOME/sia/runs/run_${RUN}"
LOG="/tmp/sia_run${RUN}.log"

echo "================ run_${RUN} ================"
if pgrep -f "sia run" >/dev/null; then
  echo "status : RUNNING"
else
  echo "status : not running (finished or stopped)"
fi
echo "------------------------------------------"

for g in 1 2 3; do
  f="${RUNDIR}/gen_${g}/results.json"
  if [ -f "$f" ]; then
    python3 - "$f" "$g" <<'PY'
import json, sys
f, g = sys.argv[1], sys.argv[2]
d = json.load(open(f))
p, t = d.get("n_pass", "?"), d.get("n_total", "?")
r = d.get("success_rate")
r = " ({:.0%})".format(r) if isinstance(r, (int, float)) else ""
print("gen_{} : {}/{}{}".format(g, p, t, r))
PY
  else
    echo "gen_${g} : (in progress / not started)"
  fi
done

echo "------------------------------------------"
n=$(grep -c "Transient agent error" "$LOG" 2>/dev/null)
[ -z "$n" ] && n=0
echo "safety-net retries so far : ${n}"
echo "--- last 8 log lines ---"
tail -n 8 "$LOG" 2>/dev/null || echo "(no log yet at $LOG)"
