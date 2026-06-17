#!/usr/bin/env bash
# Prepare the osworld-pointer clone for SIA-driven runs:
#   1) create its virtualenv and install OSWorld + Pointer dependencies,
#   2) apply the (idempotent) POINTER_API_PROVIDER patch.
#
# Usage:  bash osworld-sia/setup.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
REPO="${OSWORLD_REPO_DIR:-$ROOT/osworld-pointer}"

echo "==> OSWorld/Pointer clone: $REPO"
if [ ! -d "$REPO/mm_agents/pointer" ]; then
  echo "ERROR: clone not found at $REPO"
  echo "       git clone https://github.com/Pointer-so/OSWorld \"$REPO\""
  exit 1
fi

echo "==> Creating clone virtualenv + installing dependencies (this is large/slow)"
if [ ! -x "$REPO/.venv/bin/python" ]; then
  python3 -m venv "$REPO/.venv"
fi
"$REPO/.venv/bin/python" -m pip install --upgrade pip
"$REPO/.venv/bin/pip" install -r "$REPO/requirements.txt"

echo "==> Applying provider patch (idempotent)"
python3 "$HERE/apply_pointer_patches.py" --repo "$REPO"

cat <<EOF

==> Setup complete.

Next steps:
  1. cp osworld-sia/.env.example osworld-sia/.env   # then fill it in
     - set OSWORLD_PYTHON=$REPO/.venv/bin/python
     - set OSWORLD_REPO_DIR=$REPO
  2. Configure the OSWorld AWS provider (subnet/security group/credentials) — see
     $REPO/README.md and the OSWorld AWS guide.
  3. Smoke test offline (no keys):  python -m pytest osworld-sia/tests -q
  4. Live single-task smoke + run:  see osworld-sia/README.md
EOF
