#!/usr/bin/env python3
"""Aggregate the OSWorld/Pointer run into SIA's ``results.json``.

The target agent writes ``<gen_dir>/osworld_scores.json`` (per-task pass/fail). SIA calls
this as ``python evaluate.py --gen-dir <gen_dir>``; we turn those scores into the metrics
the feedback agent optimizes — chiefly ``success_rate``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path


def evaluate(gen_dir: Path) -> dict:
    """Build the metrics dict from a generation directory's OSWorld scores."""
    scores_path = gen_dir / "osworld_scores.json"
    if not scores_path.is_file():
        return {
            "success_rate": 0.0,
            "n_pass": 0,
            "n_total": 0,
            "error": f"osworld_scores.json not found in {gen_dir}",
        }

    with open(scores_path, encoding="utf-8") as f:
        data = json.load(f)

    tasks = data.get("tasks", [])
    n_total = len(tasks)
    n_pass = sum(1 for t in tasks if t.get("passed"))
    success_rate = (n_pass / n_total) if n_total else 0.0

    per_domain: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # domain -> [passed, total]
    for t in tasks:
        d = per_domain[t.get("domain", "unknown")]
        d[1] += 1
        if t.get("passed"):
            d[0] += 1

    return {
        "success_rate": success_rate,
        "n_pass": n_pass,
        "n_total": n_total,
        "per_domain": {k: {"passed": v[0], "total": v[1]} for k, v in sorted(per_domain.items())},
        "failed_tasks": [
            f"{t.get('domain')}/{t.get('task_id')}" for t in tasks if not t.get("passed")
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gen-dir", type=Path, required=True)
    args = parser.parse_args()

    results = evaluate(args.gen_dir)

    results_path = args.gen_dir / "results.json"
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(f"Saved: {results_path}")
    if "error" in results:
        print(f"WARNING: {results['error']}")
    print(
        f"success_rate={results['success_rate']:.3f} "
        f"({results['n_pass']}/{results['n_total']} tasks passed)"
    )
    if results.get("failed_tasks"):
        print("Failed:", ", ".join(results["failed_tasks"]))


if __name__ == "__main__":
    sys.exit(main())
