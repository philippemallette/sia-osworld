#!/usr/bin/env python3
"""Idempotently prepare the osworld-pointer clone for SIA-driven runs.

The clone needs a few infrastructure edits so the **LLM API provider** is selectable at
runtime (the upstream hard-codes AWS Bedrock). These let us run the VMs on AWS while sending
model calls to **OpenRouter** (recommended — no throttling + prompt caching) or to the
Anthropic API directly. Select via ``POINTER_API_PROVIDER`` (``openrouter`` | ``anthropic`` |
``bedrock`` | ``vertex``).

The edits live in ``patches/pointer_openrouter.patch`` (a normal ``git`` diff) and touch:
  * ``mm_agents/pointer/sia_openrouter.py`` (new) — stdlib-only routing helpers.
  * ``utils.py`` — ``APIProvider.OPENROUTER``, model-slug routing, provider-aware key check.
  * ``llm_client.py`` — OpenRouter client + standard-Messages dispatch (no Anthropic-only
    betas/effort/thinking) with system-prompt ``cache_control``.
  * ``config.py`` — ``POINTER_API_PROVIDER`` selection.
  * ``__init__.py`` — provider-aware key validation.

Everything else is environment-only:
  * ``PARALLEL_API_KEY`` — the import-time check only tests presence, so a dummy value
    (e.g. ``disabled``) satisfies it; the web tools fail gracefully without a real key.
  * For OpenRouter: ``OPENROUTER_API_KEY``. For Anthropic/Bedrock: ``ANTHROPIC_API_KEY``.

Usage:
    python apply_pointer_patches.py [--repo /path/to/osworld-pointer] [--revert] [--check]

Idempotent. Reversible (``--revert`` restores tracked files + removes the new helper).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATCH = HERE / "patches" / "pointer_openrouter.patch"
NEW_FILE = "mm_agents/pointer/sia_openrouter.py"
MARKER_FILE = "mm_agents/pointer/utils.py"
MARKER = "OPENROUTER"  # presence in utils.py means the patch is applied


def _run(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=str(cwd), capture_output=True, text=True)


def _is_applied(repo: Path) -> bool:
    marker_path = repo / MARKER_FILE
    return (
        marker_path.is_file()
        and MARKER in marker_path.read_text(encoding="utf-8")
        and (repo / NEW_FILE).is_file()
    )


def patch(repo: Path) -> int:
    if not (repo / "mm_agents" / "pointer").is_dir():
        print(f"ERROR: Pointer package not found under {repo}. Is --repo correct?", file=sys.stderr)
        return 1
    if not PATCH.is_file():
        print(f"ERROR: patch file missing: {PATCH}", file=sys.stderr)
        return 1
    if _is_applied(repo):
        print("✓ OpenRouter patch already applied. Nothing to do.")
        return 0

    # Verify it applies cleanly first, then apply.
    check_res = _run(["git", "apply", "--check", str(PATCH)], repo)
    if check_res.returncode != 0:
        print("ERROR: patch does not apply cleanly (clone version may differ):", file=sys.stderr)
        print(check_res.stderr, file=sys.stderr)
        return 1
    applied = _run(["git", "apply", str(PATCH)], repo)
    if applied.returncode != 0:
        print("ERROR: git apply failed:", file=sys.stderr)
        print(applied.stderr, file=sys.stderr)
        return 1
    print(f"✓ Applied OpenRouter patch to {repo}.")
    print("  Set POINTER_API_PROVIDER=openrouter and OPENROUTER_API_KEY to use OpenRouter.")
    return 0


def revert(repo: Path) -> int:
    if not _is_applied(repo):
        print("✓ OpenRouter patch is not applied. Nothing to revert.")
        return 0
    # Restore tracked files and drop the new helper.
    _run(["git", "checkout", "--", "mm_agents/pointer"], repo)
    new_path = repo / NEW_FILE
    if new_path.is_file():
        new_path.unlink()
    print(f"✓ Reverted OpenRouter patch in {repo}.")
    return 0


def check(repo: Path) -> int:
    applied = _is_applied(repo)
    print(f"{'✓ applied' if applied else '✗ not applied'}: {repo}")
    return 0 if applied else 2


def main() -> int:
    default_repo = HERE.parent / "osworld-pointer"
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=default_repo, help="Path to the osworld-pointer clone.")
    p.add_argument("--revert", action="store_true", help="Undo the patch.")
    p.add_argument("--check", action="store_true", help="Report whether the patch is applied.")
    args = p.parse_args()
    repo = args.repo.resolve()
    if args.check:
        return check(repo)
    return revert(repo) if args.revert else patch(repo)


if __name__ == "__main__":
    sys.exit(main())
