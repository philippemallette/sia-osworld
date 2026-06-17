#!/usr/bin/env python3
"""Offline mock of ``run_multienv_pointer.py`` for testing the SIA↔OSWorld bridge.

It mimics the real runner's CLI and output layout
(``<result_dir>/<action_space>/<obs_type>/<model>/<domain>/<task_id>/{result.txt,traj.jsonl}``)
without booting any VM or calling any model — so the wrapper, the result parsing, and
``evaluate.py`` can be exercised end-to-end with no keys or AWS.

Scoring is deterministic so tests are stable. Override which tasks "pass" with the
``OSWORLD_MOCK_PASS_IDS`` env var (comma-separated task ids); anything else is derived
from a stable hash of the task id.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path


def _passes(task_id: str) -> bool:
    forced = {x.strip() for x in os.environ.get("OSWORLD_MOCK_PASS_IDS", "").split(",") if x.strip()}
    if forced:
        return task_id in forced
    # Stable pseudo-random: ~half pass.
    return int(hashlib.sha256(task_id.encode()).hexdigest(), 16) % 2 == 0


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--test_all_meta_path", required=True)
    p.add_argument("--result_dir", required=True)
    p.add_argument("--model", default="mock-model")
    p.add_argument("--action_space", default="pyautogui")
    p.add_argument("--observation_type", default="screenshot")
    # Accept and ignore everything else the real runner takes.
    args, _unknown = p.parse_known_args()

    with open(args.test_all_meta_path, encoding="utf-8") as f:
        meta = json.load(f)

    base = Path(args.result_dir) / args.action_space / args.observation_type / args.model
    n = 0
    for domain, task_ids in meta.items():
        for task_id in task_ids:
            ex_dir = base / domain / task_id
            ex_dir.mkdir(parents=True, exist_ok=True)
            score = 1.0 if _passes(task_id) else 0.0
            (ex_dir / "result.txt").write_text(f"{score}\n", encoding="utf-8")
            with open(ex_dir / "traj.jsonl", "w", encoding="utf-8") as tf:
                for step in range(1, 3):
                    tf.write(
                        json.dumps(
                            {
                                "step_num": step,
                                "action": "pyautogui.click(100, 100)" if step == 1 else "DONE",
                                "response": f"[mock] {domain}/{task_id} step {step}",
                                "reward": 0,
                                "done": step == 2,
                                "screenshot_file": f"step_{step}.png",
                            }
                        )
                        + "\n"
                    )
            n += 1
            print(f"[mock] wrote {domain}/{task_id} score={score}", flush=True)

    print(f"[mock] completed {n} task(s). Average score: "
          f"{sum(1.0 if _passes(t) else 0.0 for d in meta.values() for t in d) / n if n else 0}")


if __name__ == "__main__":
    main()
