#!/usr/bin/env bash
# Full rundown of what the improver changed in gen_N vs the previous gen baseline.
# Usage: bash ~/sia/rundown.sh [run_id] [gen]
RUN="${1:-104}"
GEN="${2:-2}"
PREV=$((GEN-1))
G1="$HOME/sia/runs/run_${RUN}/gen_${PREV}/pointer_overrides"
G2="$HOME/sia/runs/run_${RUN}/gen_${GEN}/pointer_overrides"

echo "############################################################"
echo "# Harness changes: run_${RUN} gen_${GEN} vs gen_${PREV} baseline"
echo "############################################################"
echo
for f in $(ls "$G2" 2>/dev/null); do
  if [ ! -f "$G1/$f" ]; then
    echo "### NEW FILE: $f ($(wc -l <"$G2/$f") lines)"
    continue
  fi
  if diff -q "$G1/$f" "$G2/$f" >/dev/null 2>&1; then
    echo "### unchanged: $f"
  else
    add=$(diff "$G1/$f" "$G2/$f" | grep -c '^>')
    del=$(diff "$G1/$f" "$G2/$f" | grep -c '^<')
    b1=$(wc -l <"$G1/$f"); b2=$(wc -l <"$G2/$f")
    echo "### MODIFIED: $f  (+${add} / -${del} lines;  ${b1} -> ${b2} lines)"
  fi
done

echo
echo "============================================================"
echo "  ADDED LINES (knowledge.py) — the new domain knowledge"
echo "============================================================"
diff "$G1/knowledge.py" "$G2/knowledge.py" 2>/dev/null | grep '^>' | sed 's/^> //' \
  | grep -vE '^\s*(s,|\),|\(|self\.add\(|""|"")\s*$' | grep -vE '^\s*$' | sed 's/^[[:space:]]*//' | cut -c1-200

echo
echo "============================================================"
echo "  ADDED LINES (prompts.py) — if any"
echo "============================================================"
if [ -f "$G1/prompts.py" ] && ! diff -q "$G1/prompts.py" "$G2/prompts.py" >/dev/null 2>&1; then
  diff "$G1/prompts.py" "$G2/prompts.py" | grep '^>' | sed 's/^> //' | grep -vE '^\s*$' | sed 's/^[[:space:]]*//' | cut -c1-200 | head -60
else
  echo "(prompts.py unchanged in content)"
fi
